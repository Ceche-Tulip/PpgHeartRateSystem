"""
WebSocket connection manager for real-time PPG data broadcasting.
Includes recording state and data buffering support.
"""

from typing import Dict, List
from fastapi import WebSocket
from collections import deque
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections grouped by user_id.
    Also manages per-user recording state and data buffering.
    
    Structure: Dict[int, List[WebSocket]]
      - Key: user_id (integer)
      - Value: list of connected WebSocket clients for that user
    """
    
    def __init__(self, max_buffer_size: int = 180000):
        """
        Initialize connection manager.
        
        Args:
            max_buffer_size: Maximum size of recording buffer per user (default: 180000 ~ 1 hour @ 50Hz)
        """
        self.active_connections: Dict[int, List[WebSocket]] = {}
        self.recording_state: Dict[int, bool] = {}  # Track recording on/off per user
        self.recording_buffers: Dict[int, deque] = {}  # Data buffer for each user during recording
        self.recording_start_ts: Dict[int, int] = {}  # Recording start timestamp (ms)
        self.max_buffer_size = max_buffer_size
    
    async def connect(self, user_id: int, websocket: WebSocket):
        """
        Register a new WebSocket connection.
        
        Args:
            user_id (int): Target user ID.
            websocket (WebSocket): The WebSocket connection object.
        """
        await websocket.accept()
        
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        
        self.active_connections[user_id].append(websocket)
        logger.info(f"Client connected for user_id={user_id}. "
                   f"Total connections for this user: {len(self.active_connections[user_id])}")
    
    async def disconnect(self, user_id: int, websocket: WebSocket):
        """
        Unregister a WebSocket connection.
        
        Args:
            user_id (int): User ID of the disconnecting client.
            websocket (WebSocket): The WebSocket connection object.
        """
        if user_id in self.active_connections:
            self.active_connections[user_id].remove(websocket)
            logger.info(f"Client disconnected for user_id={user_id}. "
                       f"Remaining connections: {len(self.active_connections[user_id])}")
            
            # Clean up empty user entries
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
                logger.info(f"No more connections for user_id={user_id}, removed from pool.")
    
    async def broadcast_to_user(self, user_id: int, message: dict):
        """
        Broadcast a message to all connected clients of a specific user.
        
        Args:
            user_id (int): Target user ID.
            message (dict): The message to broadcast (will be sent as JSON).
        """
        if user_id not in self.active_connections:
            logger.debug(f"No active connections for user_id={user_id}, skipping broadcast.")
            return
        
        # Create a copy of the list to avoid issues if a client disconnects during broadcast
        connections_copy = self.active_connections[user_id].copy()
        disconnected = []
        
        for websocket in connections_copy:
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.error(f"Error sending message to user_id={user_id}: {e}")
                disconnected.append(websocket)
        
        # Clean up disconnected clients
        for websocket in disconnected:
            try:
                await self.disconnect(user_id, websocket)
            except Exception as e:
                logger.error(f"Error disconnecting websocket: {e}")
        
        # If recording, append samples to buffer
        if self.recording_state.get(user_id, False):
            if "samples" in message and user_id in self.recording_buffers:
                for sample in message["samples"]:
                    self.recording_buffers[user_id].append(sample)
    
    def start_recording(self, user_id: int, timestamp_ms: int = None):
        """
        Start recording data for a user.
        
        Args:
            user_id (int): Target user ID.
            timestamp_ms (int): Recording start timestamp in ms (default: now).
        """
        if timestamp_ms is None:
            timestamp_ms = int(datetime.now().timestamp() * 1000)
        
        self.recording_state[user_id] = True
        self.recording_buffers[user_id] = deque(maxlen=self.max_buffer_size)
        self.recording_start_ts[user_id] = timestamp_ms
        logger.info(f"Started recording for user_id={user_id} at {timestamp_ms}ms")
    
    def stop_recording(self, user_id: int) -> tuple:
        """
        Stop recording data for a user.
        
        Args:
            user_id (int): Target user ID.
            
        Returns:
            tuple: (data_points, start_ts, end_ts) or (None, None, None) if not recording
        """
        if not self.recording_state.get(user_id, False):
            logger.warning(f"No active recording for user_id={user_id}")
            return None, None, None
        
        self.recording_state[user_id] = False
        data_buffer = self.recording_buffers.get(user_id, deque())
        start_ts = self.recording_start_ts.get(user_id)
        end_ts = int(datetime.now().timestamp() * 1000)
        
        logger.info(f"Stopped recording for user_id={user_id}. "
                   f"Collected {len(data_buffer)} samples from {start_ts}ms to {end_ts}ms")
        
        return list(data_buffer), start_ts, end_ts
    
    def is_recording(self, user_id: int) -> bool:
        """
        Check if recording is active for a user.
        
        Args:
            user_id (int): Target user ID.
            
        Returns:
            bool: True if recording, False otherwise.
        """
        return self.recording_state.get(user_id, False)


# Global connection manager instance
manager = ConnectionManager()
