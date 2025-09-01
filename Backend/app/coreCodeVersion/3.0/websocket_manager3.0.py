import asyncio
import json
import uuid
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from fastapi import WebSocket
from collections import defaultdict
import logging
import weakref
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)

class ChatSession:
    """Thread-safe in-memory chat session"""
    def __init__(self, session_id: str, chatbot_id: str, user_id: str):
        self.session_id = session_id
        self.chatbot_id = chatbot_id
        self.user_id = user_id
        self.messages: List[Dict[str, Any]] = []
        self.created_at = datetime.utcnow()
        self.last_activity = datetime.utcnow()
        self.metadata: Dict[str, Any] = {}
        self._lock = asyncio.Lock()  # Per-session lock
        self._active_connections = 0  # Track active connections to this session

    async def add_message(self, content: str, is_user: bool, attachments: List[dict] = None):
        """Thread-safe message addition"""
        async with self._lock:
            message = {
                "id": str(uuid.uuid4()),
                "content": content,
                "is_user": is_user,
                "timestamp": datetime.utcnow().isoformat(),
                "attachments": attachments or []
            }
            self.messages.append(message)
            self.last_activity = datetime.utcnow()
            
            # Limit message history to prevent memory bloat
            if len(self.messages) > 1000:  # Keep last 1000 messages
                self.messages = self.messages[-1000:]
            
            return message
    
    async def get_message_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Thread-safe message history retrieval"""
        async with self._lock:
            return self.messages[-limit:] if self.messages else []
    
    def increment_connections(self):
        """Track active connections to this session"""
        self._active_connections += 1
    
    def decrement_connections(self):
        """Track active connections to this session"""
        self._active_connections = max(0, self._active_connections - 1)
    
    def has_active_connections(self) -> bool:
        """Check if session has active connections"""
        return self._active_connections > 0
    
    async def to_dict(self) -> Dict[str, Any]:
        """Convert session to dictionary"""
        async with self._lock:
            return {
                "session_id": self.session_id,
                "chatbot_id": self.chatbot_id,
                "user_id": self.user_id,
                "created_at": self.created_at.isoformat(),
                "last_activity": self.last_activity.isoformat(),
                "message_count": len(self.messages),
                "active_connections": self._active_connections,
                "metadata": self.metadata
            }

class WebSocketManager:
    """Enhanced WebSocket manager with better concurrency support"""
    
    def __init__(self):
        # Active WebSocket connections: {chatbot_id: {user_id: List[websocket]}}
        # Support multiple tabs per user
        self.active_connections: Dict[str, Dict[str, List[WebSocket]]] = defaultdict(lambda: defaultdict(list))
        
        # Active chat sessions: {session_id: ChatSession}
        self.active_sessions: Dict[str, ChatSession] = {}
        
        # User session mapping: {user_id: {chatbot_id: session_id}}
        self.user_sessions: Dict[str, Dict[str, str]] = defaultdict(dict)
        
        # Global lock for manager operations
        self._manager_lock = asyncio.Lock()
        
        # Connection cleanup task
        self._cleanup_task = None
        self._start_cleanup_task()
    
    def _start_cleanup_task(self):
        """Start periodic cleanup task"""
        async def cleanup_loop():
            while True:
                try:
                    await asyncio.sleep(300)  # Clean up every 5 minutes
                    await self.cleanup_inactive_sessions()
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Error in cleanup task: {e}")
        
        self._cleanup_task = asyncio.create_task(cleanup_loop())
    
    async def connect(self, websocket: WebSocket, chatbot_id: str, user_id: str) -> str:
        """Connect a WebSocket and create or resume session"""
        await websocket.accept()
        
        async with self._manager_lock:
            # Add connection to list (supporting multiple tabs)
            self.active_connections[chatbot_id][user_id].append(websocket)
            
            # Get or create session
            session_id = self.user_sessions[user_id].get(chatbot_id)
            if session_id and session_id in self.active_sessions:
                # Resume existing session
                session = self.active_sessions[session_id]
                session.last_activity = datetime.utcnow()
                session.increment_connections()
                logger.info(f"Resumed session {session_id} for user {user_id} on chatbot {chatbot_id}")
            else:
                # Create new session
                session_id = str(uuid.uuid4())
                session = ChatSession(session_id, chatbot_id, user_id)
                session.increment_connections()
                self.active_sessions[session_id] = session
                self.user_sessions[user_id][chatbot_id] = session_id
                logger.info(f"Created new session {session_id} for user {user_id} on chatbot {chatbot_id}")
            
            # Send session info to client
            await self.send_to_user(chatbot_id, user_id, {
                "type": "session_connected",
                "session_id": session_id,
                "session_info": await session.to_dict()
            })
            
            return session_id
    
    def disconnect(self, websocket: WebSocket, chatbot_id: str, user_id: str):
        """Disconnect a WebSocket but keep session alive if other tabs open"""
        try:
            if chatbot_id in self.active_connections:
                if user_id in self.active_connections[chatbot_id]:
                    connections = self.active_connections[chatbot_id][user_id]
                    if websocket in connections:
                        connections.remove(websocket)
                        
                        # Update session connection count
                        session_id = self.user_sessions[user_id].get(chatbot_id)
                        if session_id and session_id in self.active_sessions:
                            self.active_sessions[session_id].decrement_connections()
                        
                        logger.info(f"Disconnected one tab for user {user_id} from chatbot {chatbot_id}")
                    
                    # Clean up empty user entries
                    if not connections:
                        del self.active_connections[chatbot_id][user_id]
                        logger.info(f"All tabs disconnected for user {user_id} from chatbot {chatbot_id}")
                
                # Clean up empty chatbot entries
                if not self.active_connections[chatbot_id]:
                    del self.active_connections[chatbot_id]
        except Exception as e:
            logger.error(f"Error during disconnect: {e}")
    
    async def send_to_user(self, chatbot_id: str, user_id: str, message: Dict[str, Any]):
        """Send message to all tabs/connections for a user"""
        if chatbot_id in self.active_connections:
            if user_id in self.active_connections[chatbot_id]:
                connections = self.active_connections[chatbot_id][user_id].copy()
                dead_connections = []
                
                for websocket in connections:
                    try:
                        await websocket.send_json({
                            "type": message.get("type", "message"),
                            "timestamp": message.get("timestamp", datetime.utcnow().isoformat()),
                            "data": message
                        })
                    except Exception as e:
                        logger.error(f"Error sending message to user {user_id}: {e}")
                        dead_connections.append(websocket)
                
                # Remove dead connections
                for dead_conn in dead_connections:
                    self.disconnect(dead_conn, chatbot_id, user_id)
    
    async def broadcast_to_chatbot(self, chatbot_id: str, message: Dict[str, Any]):
        """Broadcast message to all users connected to a chatbot"""
        if chatbot_id in self.active_connections:
            for user_id in list(self.active_connections[chatbot_id].keys()):
                await self.send_to_user(chatbot_id, user_id, message)
    
    def get_session(self, session_id: str) -> Optional[ChatSession]:
        """Get session by ID"""
        return self.active_sessions.get(session_id)
    
    def get_user_session(self, chatbot_id: str, user_id: str) -> Optional[ChatSession]:
        """Get user's session for a specific chatbot"""
        session_id = self.user_sessions[user_id].get(chatbot_id)
        if session_id:
            return self.active_sessions.get(session_id)
        return None

    def get_user_session_id(self, chatbot_id: str, user_id: str) -> Optional[str]:
        """Get user's session ID for a specific chatbot"""
        return self.user_sessions[user_id].get(chatbot_id)
    
    async def add_message_to_session(self, session_id: str, content: str, is_user: bool, attachments: List[dict] = None) -> Optional[Dict[str, Any]]:
        """Add message to session (thread-safe)"""
        session = self.active_sessions.get(session_id)
        if session:
            return await session.add_message(content, is_user, attachments)
        return None
    
    async def get_session_history(self, session_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get session message history (thread-safe)"""
        session = self.active_sessions.get(session_id)
        if session:
            return await session.get_message_history(limit)
        return []
    
    async def cleanup_session(self, session_id: str):
        """Remove session and clean up references"""
        async with self._manager_lock:
            if session_id in self.active_sessions:
                session = self.active_sessions[session_id]
                
                # Remove from user sessions mapping
                if session.user_id in self.user_sessions:
                    if session.chatbot_id in self.user_sessions[session.user_id]:
                        del self.user_sessions[session.user_id][session.chatbot_id]
                    
                    # Clean up empty user entries
                    if not self.user_sessions[session.user_id]:
                        del self.user_sessions[session.user_id]
                
                # Remove session
                del self.active_sessions[session_id]
                logger.info(f"Cleaned up session {session_id}")
    
    def get_active_connections_count(self) -> int:
        """Get total number of active connections"""
        count = 0
        for chatbot_connections in self.active_connections.values():
            for user_connections in chatbot_connections.values():
                count += len(user_connections)
        return count
    
    def get_active_sessions_count(self) -> int:
        """Get total number of active sessions"""
        return len(self.active_sessions)
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get manager statistics"""
        sessions_by_chatbot = {}
        for chatbot_id in self.active_connections.keys():
            sessions_by_chatbot[chatbot_id] = len([
                s for s in self.active_sessions.values() 
                if s.chatbot_id == chatbot_id
            ])
        
        return {
            "active_connections": self.get_active_connections_count(),
            "active_sessions": self.get_active_sessions_count(),
            "chatbots_with_connections": len(self.active_connections),
            "sessions_by_chatbot": sessions_by_chatbot,
            "memory_usage": {
                "total_messages": sum(len(s.messages) for s in self.active_sessions.values()),
                "average_messages_per_session": (
                    sum(len(s.messages) for s in self.active_sessions.values()) / len(self.active_sessions)
                    if self.active_sessions else 0
                )
            }
        }
    
    async def cleanup_inactive_sessions(self, max_age_hours: int = 24):
        """Clean up inactive sessions and sessions without connections"""
        current_time = datetime.utcnow()
        inactive_sessions = []
        
        for session_id, session in self.active_sessions.items():
            # Clean up if inactive for too long OR no active connections
            if (current_time - session.last_activity > timedelta(hours=max_age_hours) or 
                not session.has_active_connections()):
                inactive_sessions.append(session_id)
        
        for session_id in inactive_sessions:
            await self.cleanup_session(session_id)
            logger.info(f"Cleaned up inactive session {session_id}")
        
        return len(inactive_sessions)
    
    async def shutdown(self):
        """Graceful shutdown"""
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
        
        # Close all connections
        for chatbot_connections in self.active_connections.values():
            for user_connections in chatbot_connections.values():
                for websocket in user_connections:
                    try:
                        await websocket.close()
                    except:
                        pass
        
        # Clear all data
        self.active_connections.clear()
        self.active_sessions.clear()
        self.user_sessions.clear()
        
        logger.info("WebSocket manager shutdown complete")