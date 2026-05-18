"""
API routes for device data handling and recording control.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime, timezone
import asyncio
import csv
import logging
from pathlib import Path

from .ws import manager
from .config import RECORDS_DIR, SAMPLE_RATE, DATABASE_URL, DB_FILE
from . import models
from .models import MeasurementRecord, User, get_session, init_db
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/api", tags=["Device API"])


async def ensure_db_ready() -> None:
    if models.async_session_local is None:
        logger.info(f"DB init requested at {DB_FILE}")
        await init_db(DATABASE_URL)


# Data models
class DevicePushPayload(BaseModel):
    """
    PPG data payload from simulator/device.
    
    Fields:
        target_user_id: The user ID this data belongs to
        timestamp: Timestamp in milliseconds (Unix time * 1000)
        data: Array of PPG signal samples (floats)
    """
    target_user_id: int = Field(..., description="Target user ID")
    timestamp: int = Field(..., description="Unix timestamp in milliseconds")
    sample_rate: Optional[int] = Field(None, description="Sampling rate in Hz")
    data: List[float] = Field(..., description="PPG signal samples")
    
    class Config:
        json_schema_extra = {
            "example": {
                "target_user_id": 1,
                "timestamp": 1714643200000,
                "sample_rate": 50,
                "data": [99.5, 100.2, 101.1, 100.8, 99.9]
            }
        }


class PushResponse(BaseModel):
    """Response for successful device push."""
    status: str = "success"
    message: str
    samples_received: int


class RecordingRequest(BaseModel):
    """Request to start/stop recording."""
    user_id: int = Field(..., description="User ID")
    
    class Config:
        json_schema_extra = {
            "example": {
                "user_id": 1
            }
        }


class RecordingResponse(BaseModel):
    """Response for recording control."""
    status: str = "success"
    message: str
    user_id: int


class RecordResponse(BaseModel):
    """Response for record data."""
    id: int
    user_id: int
    start_ts_ms: int
    end_ts_ms: int
    sample_rate: int
    point_count: int
    file_path: str
    created_at: str


class RecordListResponse(BaseModel):
    """List of records for a user."""
    status: str = "success"
    user_id: int
    records: List[RecordResponse]


@router.post("/device/push", response_model=PushResponse)
async def device_push(payload: DevicePushPayload):
    """
    Receive PPG data from device/simulator and broadcast via WebSocket.
    
    The received data is immediately forwarded to all connected WebSocket clients
    for the specified user_id.
    
    Args:
        payload: Device data payload containing target_user_id, timestamp, and signal samples
        
    Returns:
        PushResponse: Confirmation of receipt
        
    Example:
        POST /api/device/push
        {
            "target_user_id": 1,
            "timestamp": 1714643200000,
            "data": [99.5, 100.2, 101.1, 100.8, 99.9, ...]
        }
    """
    try:
        # Validate payload
        if not payload.data:
            raise HTTPException(status_code=400, detail="Data array is empty")
        
        if len(payload.data) > 1000:
            logger.warning(f"Large data batch received: {len(payload.data)} samples")
        
        # Prepare broadcast message
        broadcast_message = {
            "type": "ppg_data",
            "user_id": payload.target_user_id,
            "timestamp": payload.timestamp,
            "sample_rate": payload.sample_rate,
            "samples": payload.data,
            "sample_count": len(payload.data)
        }
        
        # Broadcast to all connected clients for this user
        await manager.broadcast_to_user(payload.target_user_id, broadcast_message)
        
        logger.debug(
            f"Received {len(payload.data)} samples for user_id={payload.target_user_id} "
            f"at timestamp {payload.timestamp}ms"
        )
        
        return PushResponse(
            status="success",
            message=f"Data received and broadcasted to {len(payload.data)} samples",
            samples_received=len(payload.data)
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing device push: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/record/start", response_model=RecordingResponse)
async def start_recording(request: RecordingRequest):
    """
    Start recording PPG data for a user.
    
    Args:
        request: Recording request with user_id
        
    Returns:
        RecordingResponse: Confirmation that recording started
        
    Example:
        POST /api/record/start
        {
            "user_id": 1
        }
    """
    try:
        user_id = request.user_id
        timestamp_ms = int(datetime.now().timestamp() * 1000)
        
        manager.start_recording(user_id, timestamp_ms)
        
        return RecordingResponse(
            status="success",
            message=f"Recording started for user_id={user_id}",
            user_id=user_id
        )
    
    except Exception as e:
        logger.error(f"Error starting recording: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/record/stop", response_model=RecordingResponse)
async def stop_recording(request: RecordingRequest):
    """
    Stop recording PPG data for a user and save to CSV + database.
    
    Args:
        request: Recording request with user_id
        
    Returns:
        RecordingResponse: Confirmation that recording stopped
        
    Example:
        POST /api/record/stop
        {
            "user_id": 1
        }
    """
    try:
        user_id = request.user_id
        data_points, start_ts, end_ts = manager.stop_recording(user_id)
        
        if data_points is None:
            raise HTTPException(status_code=400, detail=f"No active recording for user_id={user_id}")
        
        # Generate CSV filename
        filename = f"record_{user_id}_{start_ts}.csv"
        filepath = RECORDS_DIR / filename
        
        # Write CSV to file (use asyncio.to_thread to avoid blocking)
        def write_csv():
            with open(filepath, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['timestamp_ms', 'value'])
                # Simple approximation: evenly space timestamps
                time_step = (end_ts - start_ts) / len(data_points) if data_points else 0
                for i, value in enumerate(data_points):
                    ts = start_ts + int(i * time_step)
                    writer.writerow([ts, value])
        
        await asyncio.to_thread(write_csv)
        logger.info(f"Recorded data saved to {filepath}")
        
        # Save record metadata to database
        await ensure_db_ready()
        if models.async_session_local:
            async with models.async_session_local() as session:
                # Ensure user exists
                result = await session.execute(select(User).where(User.id == user_id))
                user = result.scalar_one_or_none()
                
                if not user:
                    user = User(id=user_id, name=f"User {user_id}")
                    session.add(user)
                    await session.flush()
                
                # Create measurement record
                record = MeasurementRecord(
                    user_id=user_id,
                    start_ts_ms=start_ts,
                    end_ts_ms=end_ts,
                    sample_rate=SAMPLE_RATE,
                    point_count=len(data_points),
                    file_path=str(filepath)
                )
                session.add(record)
                await session.commit()
                logger.info(f"Recorded metadata saved to database for user_id={user_id}")
        
        return RecordingResponse(
            status="success",
            message=f"Recording stopped and saved for user_id={user_id}. {len(data_points)} samples recorded.",
            user_id=user_id
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error stopping recording: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/record/list/{user_id}", response_model=RecordListResponse)
async def list_records(user_id: int):
    """
    List all records for a user.
    
    Args:
        user_id (int): Target user ID
        
    Returns:
        RecordListResponse: List of records with metadata
        
    Example:
        GET /api/record/list/1
    """
    try:
        await ensure_db_ready()
        if models.async_session_local is None:
            raise HTTPException(status_code=500, detail="Database not initialized")

        if not DB_FILE.exists():
            logger.warning(f"DB file missing: {DB_FILE}")

        records = []
        async with models.async_session_local() as session:
            result = await session.execute(
                select(MeasurementRecord)
                .where(MeasurementRecord.user_id == user_id)
                .order_by(MeasurementRecord.created_at.desc())
            )
            db_records = result.scalars().all()

            for rec in db_records:
                created_at = rec.created_at
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)

                records.append(RecordResponse(
                    id=rec.id,
                    user_id=rec.user_id,
                    start_ts_ms=rec.start_ts_ms,
                    end_ts_ms=rec.end_ts_ms,
                    sample_rate=rec.sample_rate,
                    point_count=rec.point_count,
                    file_path=rec.file_path,
                    created_at=created_at.isoformat()
                ))

        return RecordListResponse(
            status="success",
            user_id=user_id,
            records=records
        )

    except OperationalError:
        logger.exception("Database operation failed; reinitializing and retrying list_records")
        await init_db(DATABASE_URL)
        return await list_records(user_id)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error listing records")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/record/export/{record_id}")
async def export_record_csv(record_id: int):
    """
    Export a specific record as CSV file for download.
    
    Args:
        record_id (int): Record ID
        
    Returns:
        FileResponse: CSV file with header and data
        
    Example:
        GET /api/record/export/1
    """
    from fastapi.responses import StreamingResponse
    import io
    
    try:
        await ensure_db_ready()
        if models.async_session_local is None:
            raise HTTPException(status_code=500, detail="Database not initialized")

        async with models.async_session_local() as session:
            result = await session.execute(
                select(MeasurementRecord)
                .where(MeasurementRecord.id == record_id)
            )
            record = result.scalar_one_or_none()

            if not record:
                raise HTTPException(status_code=404, detail=f"Record {record_id} not found")

            filepath = Path(record.file_path)
            if not filepath.exists():
                raise HTTPException(status_code=404, detail=f"CSV file not found for record {record_id}")

            # Read and enhance CSV with metadata
            def generate_csv():
                output = io.StringIO()
                writer = csv.writer(output)
                
                # Write metadata header
                writer.writerow(["# PPG Measurement Record"])
                writer.writerow([f"# Record ID: {record.id}"])
                writer.writerow([f"# User ID: {record.user_id}"])
                writer.writerow([f"# Start Time: {datetime.fromtimestamp(record.start_ts_ms/1000, tz=timezone.utc).isoformat()}"])
                writer.writerow([f"# Duration: {(record.end_ts_ms - record.start_ts_ms) / 1000:.1f} seconds"])
                writer.writerow([f"# Sample Rate: {record.sample_rate} Hz"])
                writer.writerow([f"# Point Count: {record.point_count}"])
                writer.writerow([])
                
                # Write data header
                writer.writerow(["timestamp_ms", "value"])
                
                yield output.getvalue()
                output.truncate(0)
                output.seek(0)
                
                # Append data from CSV file
                with open(filepath, 'r') as f:
                    reader = csv.reader(f)
                    next(reader)  # Skip original header
                    for row in reader:
                        writer.writerow(row)
                        yield output.getvalue()
                        output.truncate(0)
                        output.seek(0)

            filename = f"ppg_record_{record.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            
            return StreamingResponse(
                generate_csv(),
                media_type="text/csv",
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error exporting record {record_id}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/record/data/{record_id}")
async def get_record_data(record_id: int):
    """
    Get CSV data for a specific record.
    
    Args:
        record_id (int): Record ID
        
    Returns:
        dict: Record data and metadata
        
    Example:
        GET /api/record/data/1
    """
    try:
        await ensure_db_ready()
        if models.async_session_local is None:
            raise HTTPException(status_code=500, detail="Database not initialized")

        if not DB_FILE.exists():
            logger.warning(f"DB file missing: {DB_FILE}")

        async with models.async_session_local() as session:
            result = await session.execute(
                select(MeasurementRecord)
                .where(MeasurementRecord.id == record_id)
            )
            record = result.scalar_one_or_none()

            if not record:
                raise HTTPException(status_code=404, detail=f"Record {record_id} not found")

            # Read CSV data
            def read_csv():
                filepath = Path(record.file_path)
                if not filepath.exists():
                    return None

                data = []
                with open(filepath, 'r') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        data.append({
                            'timestamp_ms': int(row['timestamp_ms']),
                            'value': float(row['value'])
                        })
                return data

            data = await asyncio.to_thread(read_csv)

            if data is None:
                raise HTTPException(status_code=404, detail=f"CSV file not found for record {record_id}")

            return {
                "status": "success",
                "record_id": record.id,
                "user_id": record.user_id,
                "start_ts_ms": record.start_ts_ms,
                "end_ts_ms": record.end_ts_ms,
                "sample_rate": record.sample_rate,
                "point_count": record.point_count,
                "data": data
            }

    except OperationalError:
        logger.exception("Database operation failed; reinitializing and retrying get_record_data")
        await init_db(DATABASE_URL)
        return await get_record_data(record_id)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error retrieving record data")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


# Include router in main app
def include_routes(app):
    """Helper to include router in FastAPI app."""
    app.include_router(router)
