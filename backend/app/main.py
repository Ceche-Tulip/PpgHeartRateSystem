"""
FastAPI main application.
Handles HTTP endpoints and WebSocket routing with CORS support.
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
import logging

from .ws import manager
from . import api
from .config import DATABASE_URL
from .models import init_db, close_db

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="PPG Heart Rate System Backend",
    description="Real-time PPG signal processing and WebSocket broadcasting",
    version="0.1.0"
)

# CORS configuration
CONNECTION_ORIGINS = [
    "http://localhost:3000",       # Standard dev port
    "http://localhost:5173",       # Vite dev port
    "http://localhost:8000",       # Local development
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:8000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CONNECTION_ORIGINS,
    allow_origin_regex=r"^https?://.*$|^null$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(api.router)

logger.info("FastAPI application initialized with CORS support")


@app.on_event("startup")
async def startup_event():
    """Initialize database and log startup."""
    await init_db(DATABASE_URL)
    logger.info("FastAPI application started")


@app.on_event("shutdown")
async def shutdown_event():
    """Close database and log shutdown."""
    await close_db()
    logger.info("FastAPI application shutting down")


@app.get("/", tags=["Health"])
async def root():
    """Health check endpoint."""
    return {
        "status": "ok",
        "message": "PPG Heart Rate System Backend is running"
    }


@app.get("/health", tags=["Health"])
async def health():
    """Detailed health check."""
    return {
        "status": "healthy",
        "service": "PPG Backend",
        "active_users": len(manager.active_connections),
        "version": "0.1.0"
    }


@app.websocket("/ws/realtime/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: int):
    """
    WebSocket endpoint for real-time PPG data streaming.
    
    Path Parameters:
        user_id (int): Target user ID
        
    Expected connection URL:
        ws://localhost:8000/ws/realtime/1
    
    The server will broadcast incoming device data to all connected clients
    for the specified user_id via this WebSocket.
    """
    await manager.connect(user_id, websocket)
    logger.info(f"WebSocket connection established for user_id={user_id}")
    
    try:
        while True:
            # Keep the connection alive and listen for any incoming messages
            # (though we don't expect the client to send data on this endpoint)
            data = await websocket.receive_text()
            logger.debug(f"Received message from user_id={user_id}: {data}")
    
    except WebSocketDisconnect:
        await manager.disconnect(user_id, websocket)
        logger.info(f"WebSocket disconnected for user_id={user_id}")
    
    except Exception as e:
        logger.error(f"WebSocket error for user_id={user_id}: {e}")
        await manager.disconnect(user_id, websocket)
