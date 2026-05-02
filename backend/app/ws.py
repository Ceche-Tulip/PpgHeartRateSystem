"""
WebSocket connection manager for real-time PPG data broadcasting.
"""

from typing import Dict, List
from fastapi import WebSocket
import logging

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections grouped by user_id.
    
    Structure: Dict[int, List[WebSocket]]
      - Key: user_id (integer)
      - Value: list of connected WebSocket clients for that user
    """
    
    def __init__(self):
        """Initialize connection manager."""
        self.active_connections: Dict[int, List[WebSocket]] = {}
    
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


# Global connection manager instance
manager = ConnectionManager()
