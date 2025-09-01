"""
WebSocket manager for handling concurrent chat sessions with improved session management
Save this as: app/services/websocket_manager.py
"""

import asyncio
import json
import uuid
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from fastapi import WebSocket
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)

class ChatSession:
    """In-memory chat session"""
    def __init__(self, session_id: str, chatbot_id: str, user_id: str):
        self.session_id = session_id
        self.chatbot_id = chatbot_id
        self.user_id = user_id
        self.messages: List[Dict[str, Any]] = []
        self.created_at = datetime.utcnow()
        self.last_activity = datetime.utcnow()
        self.metadata: Dict[str, Any] = {}
        self.message_ids: set = set()  # Track message IDs to prevent duplicates

    def add_message(self, content: str, is_user: bool, attachments: List[dict] = None) -> Dict[str, Any]:
        """Add a message to the session with duplicate prevention"""
        message_id = str(uuid.uuid4())
        
        # Ensure unique message ID
        while message_id in self.message_ids:
            message_id = str(uuid.uuid4())
        
        message = {
            "id": message_id,
            "content": content,
            "is_user": is_user,
            "timestamp": datetime.utcnow().isoformat(),
            "attachments": attachments or []
        }
        
        self.messages.append(message)
        self.message_ids.add(message_id)
        self.last_activity = datetime.utcnow()
        
        # Keep only last 100 messages in memory to prevent memory bloat
        if len(self.messages) > 100:
            removed_message = self.messages.pop(0)
            self.message_ids.discard(removed_message["id"])
        
        return message
    
    def get_message_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent message history"""
        return self.messages[-limit:] if self.messages else []
    
    def clear_messages(self):
        """Clear all messages from session"""
        self.messages.clear()
        self.message_ids.clear()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert session to dictionary"""
        return {
            "session_id": self.session_id,
            "chatbot_id": self.chatbot_id,
            "user_id": self.user_id,
            "created_at": self.created_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "message_count": len(self.messages),
            "metadata": self.metadata
        }

class WebSocketManager:
    """Manages WebSocket connections and chat sessions"""
    
    def __init__(self):
        # Active WebSocket connections: {chatbot_id: {user_id: websocket}}
        self.active_connections: Dict[str, Dict[str, WebSocket]] = defaultdict(dict)
        
        # Active chat sessions: {session_id: ChatSession}
        self.active_sessions: Dict[str, ChatSession] = {}
        
        # User session mapping: {user_id: {chatbot_id: session_id}}
        self.user_sessions: Dict[str, Dict[str, str]] = defaultdict(dict)
        
        # Connection locks for thread safety
        self.connection_locks: Dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        
        # Track processing messages to prevent duplicates
        self.processing_messages: Dict[str, set] = defaultdict(set)
    
    async def send_message(self, chatbot_id: str, user_id: str, message: Dict):
        """Send message to specific user via WebSocket"""
        connection = self.active_connections.get(chatbot_id, {}).get(user_id)
        if connection:
            try:
                await connection.send_json({
                    "type": message.get("type", "message"),
                    "timestamp": message.get("timestamp", datetime.utcnow().isoformat()),
                    "data": message
                })
            except Exception as e:
                logger.error(f"Error sending message to user {user_id}: {e}")
                # Remove broken connection
                self.disconnect(connection, chatbot_id, user_id)
        
    async def connect(self, websocket: WebSocket, chatbot_id: str, user_id: str) -> str:
        """Connect a WebSocket and create or resume session"""
        await websocket.accept()
        
        async with self.connection_locks[f"{chatbot_id}_{user_id}"]:
            # Store the connection
            self.active_connections[chatbot_id][user_id] = websocket
            
            # Get or create session
            session_id = self.user_sessions[user_id].get(chatbot_id)
            if session_id and session_id in self.active_sessions:
                # Resume existing session
                session = self.active_sessions[session_id]
                session.last_activity = datetime.utcnow()
                logger.info(f"Resumed session {session_id} for user {user_id} on chatbot {chatbot_id}")
            else:
                # Create new session
                session_id = str(uuid.uuid4())
                session = ChatSession(session_id, chatbot_id, user_id)
                self.active_sessions[session_id] = session
                self.user_sessions[user_id][chatbot_id] = session_id
                logger.info(f"Created new session {session_id} for user {user_id} on chatbot {chatbot_id}")
            
            # Send session info and message history to client
            await self.send_to_user(chatbot_id, user_id, {
                "type": "session_connected",
                "session_id": session_id,
                "session_info": session.to_dict(),
                "message_history": session.get_message_history()
            })
            
            return session_id
    
    def disconnect(self, websocket: WebSocket, chatbot_id: str, user_id: str):
        """Disconnect a WebSocket but keep session alive for a while"""
        try:
            if chatbot_id in self.active_connections:
                if user_id in self.active_connections[chatbot_id]:
                    del self.active_connections[chatbot_id][user_id]
                    logger.info(f"Disconnected user {user_id} from chatbot {chatbot_id}")
                
                # Clean up empty chatbot entries
                if not self.active_connections[chatbot_id]:
                    del self.active_connections[chatbot_id]
                    
            # Clean up processing messages for this user
            if user_id in self.processing_messages:
                del self.processing_messages[user_id]
                
        except Exception as e:
            logger.error(f"Error during disconnect: {e}")
    
    async def send_to_user(self, chatbot_id: str, user_id: str, message: Dict[str, Any]):
        """Send message to specific user"""
        if chatbot_id in self.active_connections:
            if user_id in self.active_connections[chatbot_id]:
                websocket = self.active_connections[chatbot_id][user_id]
                try:
                    await websocket.send_json(message)
                except Exception as e:
                    logger.error(f"Error sending message to user {user_id}: {e}")
                    # Remove broken connection
                    self.disconnect(websocket, chatbot_id, user_id)
    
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
    
    def add_message_to_session(self, session_id: str, content: str, is_user: bool, attachments: List[dict] = None) -> Optional[Dict[str, Any]]:
        """Add message to session with duplicate prevention"""
        session = self.active_sessions.get(session_id)
        if session:
            # Create a unique message identifier to prevent duplicates
            message_hash = f"{session_id}_{content}_{is_user}_{datetime.utcnow().timestamp()}"
            
            # Check if we're already processing this message
            if message_hash in self.processing_messages.get(session.user_id, set()):
                logger.warning(f"Duplicate message detected: {message_hash}")
                return None
            
            # Mark as processing
            self.processing_messages[session.user_id].add(message_hash)
            
            try:
                message = session.add_message(content, is_user, attachments)
                return message
            finally:
                # Clean up processing marker
                self.processing_messages[session.user_id].discard(message_hash)
        
        return None
    
    def get_session_history(self, session_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Get session message history"""
        session = self.active_sessions.get(session_id)
        if session:
            return session.get_message_history(limit)
        return []
    
    def cleanup_session(self, session_id: str):
        """Remove session and clean up references"""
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
    
    def logout_user(self, user_id: str):
        """Clean up all sessions for a user (call this on logout)"""
        if user_id in self.user_sessions:
            session_ids = list(self.user_sessions[user_id].values())
            for session_id in session_ids:
                self.cleanup_session(session_id)
            logger.info(f"Logged out user {user_id}, cleaned up {len(session_ids)} sessions")
    
    async def cleanup_inactive_sessions(self, max_age_hours: int = 24):
        """Clean up inactive sessions (call this periodically)"""
        current_time = datetime.utcnow()
        inactive_sessions = []
        
        for session_id, session in self.active_sessions.items():
            if current_time - session.last_activity > timedelta(hours=max_age_hours):
                inactive_sessions.append(session_id)
        
        for session_id in inactive_sessions:
            self.cleanup_session(session_id)
            logger.info(f"Cleaned up inactive session {session_id}")
        
        return len(inactive_sessions)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get manager statistics"""
        return {
            "active_connections": sum(len(conns) for conns in self.active_connections.values()),
            "active_sessions": len(self.active_sessions),
            "chatbots_with_connections": len(self.active_connections),
            "sessions_by_chatbot": {
                chatbot_id: len([s for s in self.active_sessions.values() if s.chatbot_id == chatbot_id])
                for chatbot_id in self.active_connections.keys()
            }
        }