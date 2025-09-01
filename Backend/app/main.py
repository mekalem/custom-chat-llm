from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from contextlib import asynccontextmanager
import uvicorn
import logging
from typing import List, Dict, Any

# from .database import engine, Base
# from .routers import auth, chatbots, sessions, users, admin
# from routers import chatbots
from .core.config import settings
from .core.auth import verify_token
from .routers import auth, chatbots
from .services.websocket_manager import WebSocketManager
from .services.chatbot_service import ChatbotService

# Create tables
# Base.metadata.create_all(bind=engine)

# WebSocket manager
websocket_manager = WebSocketManager()
chatbot_service = ChatbotService(websocket_manager)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logging.info("Starting up...")
    yield
    # Shutdown
    logging.info("Shutting down...")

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
# app.include_router(sessions.router, prefix="/api/sessions", tags=["Sessions"])
# app.include_router(users.router, prefix="/api/users", tags=["Users"])
# app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])

@app.get("/")
async def root():
    return {"message": "Multi-Chatbot Platform API", "version": "1.0.0"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "database": "connected"}

@app.websocket("/debug-ws")
async def debug_ws(websocket: WebSocket):
    await websocket.accept()
    await websocket.send_text("WebSocket is working")
    await websocket.close()

# @app.websocket("/ws/{chatbot_id}")
# async def websocket_endpoint(websocket: WebSocket, chatbot_id: str):
#     token = websocket.query_params.get("token")
#     await websocket.accept()
#     await websocket.send_text("WebSocket is working")
#     await websocket.close()

@app.websocket("/ws/{chatbot_id}")
async def websocket_endpoint(websocket: WebSocket, chatbot_id: str):
    token = websocket.query_params.get("token")

    if not token:
        await websocket.close(code=1008, reason="Token required")
        return
    
    # try:
    #     user_info = verify_token(token)
    #     user_id = user_info.get("sub")
    #     print(f"got vreify token wokring,", user_id)
    # except Exception:
    #     print(f"NOT GOT token wokring,")
    #     await websocket.close(code=1008, reason="Invalid token")
    #     return

    user_id = "test-user"  # Fallback for debugging
    await websocket_manager.connect(websocket, chatbot_id, user_id)

    try:
        while True:
            data = await websocket.receive_json()

            # Create an instance of ChatbotService
            # chatbot_instance = ChatbotService()

            response = await chatbot_service.process_message(
                chatbot_id=chatbot_id,
                user_id=user_id,
                message=data.get("message"),
                session_id=data.get("session_id"),
                attachments=data.get("attachments", [])
            )

            print(f"INSIDE MAIN, RESPONSE: ", response)
            await websocket_manager.send_message(chatbot_id, user_id, response)

    except WebSocketDisconnect:
        websocket_manager.disconnect(websocket, chatbot_id, user_id)


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)