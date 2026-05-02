"""
API routes for device data handling.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List
import logging

from .ws import manager

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/api", tags=["Device API"])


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
    data: List[float] = Field(..., description="PPG signal samples")
    
    class Config:
        json_schema_extra = {
            "example": {
                "target_user_id": 1,
                "timestamp": 1714643200000,
                "data": [99.5, 100.2, 101.1, 100.8, 99.9]
            }
        }


class PushResponse(BaseModel):
    """Response for successful device push."""
    status: str = "success"
    message: str
    samples_received: int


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


# Include router in main app
def include_routes(app):
    """Helper to include router in FastAPI app."""
    app.include_router(router)
