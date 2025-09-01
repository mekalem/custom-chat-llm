from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from contextlib import asynccontextmanager
import uvicorn
import logging
from typing import List, Dict, Any
import json

from .core.config import settings
from .core.auth import verify_token
from .routers import auth, chatbots
from .services.websocket_manager import WebSocketManager
from .services.chatbot_service import ChatbotService

# WebSocket manager
websocket_manager = WebSocketManager()
chatbot_service = ChatbotService(websocket_manager)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logging.info("Starting up...")
    
    # Start background task for cleaning up inactive sessions
    import asyncio
    async def cleanup_sessions():
        while True:
            await asyncio.sleep(3600)  # Run every hour
            cleaned = await websocket_manager.cleanup_inactive_sessions(max_age_hours=24)
            if cleaned > 0:
                logging.info(f"Cleaned up {cleaned} inactive sessions")
    
    cleanup_task = asyncio.create_task(cleanup_sessions())
    
    yield
    
    # Shutdown
    logging.info("Shutting down...")
    cleanup_task.cancel()

app = FastAPI(
    title="Multi-Chatbot Platform API",
    description="Decoupled chatbot platform with multiple AI agents",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(chatbots.router, prefix="/chatbots", tags=["Chatbots"])

@app.get("/")
async def root():
    return {"message": "Multi-Chatbot Platform API", "version": "1.0.0"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "websocket_stats": websocket_manager.get_stats()}

@app.post("/logout/{user_id}")
async def logout_user(user_id: str):
    """Clean up all sessions for a user on logout"""
    websocket_manager.logout_user(user_id)
    return {"message": f"User {user_id} logged out successfully"}

@app.websocket("/debug-ws")
async def debug_ws(websocket: WebSocket):
    await websocket.accept()
    await websocket.send_text("WebSocket is working")
    await websocket.close()

@app.websocket("/ws/{chatbot_id}")
async def websocket_endpoint(websocket: WebSocket, chatbot_id: str):
    token = websocket.query_params.get("token")
    user_id = None

    # Token validation
    if not token:
        await websocket.close(code=1008, reason="Token required")
        return
    
    try:
        # Uncomment this when you want to use real token validation
        # user_info = verify_token(token)
        # user_id = user_info.get("sub")
        
        # For now, using test user - remove this in production
        user_id = "test-user"
        
        if not user_id:
            await websocket.close(code=1008, reason="Invalid token")
            return
            
    except Exception as e:
        logging.error(f"Token validation error: {e}")
        await websocket.close(code=1008, reason="Invalid token")
        return

    # Connect to WebSocket manager
    session_id = await websocket_manager.connect(websocket, chatbot_id, user_id)
    
    try:
        while True:
            try:
                data = await websocket.receive_json()
                
                # Validate incoming message
                if not data.get("message"):
                    await websocket_manager.send_message(chatbot_id, user_id, {
                        "type": "error",
                        "error": "Message cannot be empty",
                        "timestamp": datetime.utcnow().isoformat()
                    })
                    continue
                
                # Check for duplicate message processing
                message_content = data.get("message", "").strip()
                if not message_content:
                    continue
                
                # Process the message
                response = await chatbot_service.process_message(
                    chatbot_id=chatbot_id,
                    user_id=user_id,
                    message=message_content,
                    session_id=session_id,
                    attachments=data.get("attachments", [])
                )
                
                # Send response back to client
                if response:
                    await websocket_manager.send_message(chatbot_id, user_id, response)
                
            except json.JSONDecodeError:
                await websocket_manager.send_message(chatbot_id, user_id, {
                    "type": "error",
                    "error": "Invalid JSON format",
                    "timestamp": datetime.utcnow().isoformat()
                })
            except Exception as e:
                logging.error(f"Error processing message: {e}")
                await websocket_manager.send_message(chatbot_id, user_id, {
                    "type": "error",
                    "error": "Internal server error",
                    "timestamp": datetime.utcnow().isoformat()
                })

    except WebSocketDisconnect:
        logging.info(f"WebSocket disconnected for user {user_id} on chatbot {chatbot_id}")
    except Exception as e:
        logging.error(f"WebSocket error: {e}")
    finally:
        # Clean up connection
        websocket_manager.disconnect(websocket, chatbot_id, user_id)

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)