from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel
from datetime import datetime

from ..database import get_db
from ..models.chatbot import Chatbot, ChatSession, ChatMessage
from ..core.auth import get_current_user
from ..services.chatbot_service import ChatbotService

router = APIRouter()

class ChatbotResponse(BaseModel):
    id: str
    name: str
    description: str
    color: str
    icon: str
    features: dict
    custom_fields: list
    is_active: bool

class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    attachments: Optional[List[dict]] = []

class ChatResponse(BaseModel):
    session_id: str
    message: str
    timestamp: str
    chatbot_id: str
    token_count: Optional[int] = None

class SessionResponse(BaseModel):
    id: str
    chatbot_id: str
    user_id: str
    created_at: datetime
    updated_at: datetime

class MessageResponse(BaseModel):
    id: str
    session_id: str
    content: str
    is_user: bool
    timestamp: datetime
    token_count: Optional[int] = None
    attachments: Optional[List[dict]] = []

class ModelHealthResponse(BaseModel):
    ollama: bool
    openai: bool

@router.get("/", response_model=List[ChatbotResponse])
async def get_chatbots(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Get all active chatbots"""
    chatbots = db.query(Chatbot).filter(Chatbot.is_active == True).all()
    return chatbots

@router.get("/{chatbot_id}", response_model=ChatbotResponse)
async def get_chatbot(
    chatbot_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Get specific chatbot"""
    chatbot = db.query(Chatbot).filter(Chatbot.id == chatbot_id).first()
    if not chatbot:
        raise HTTPException(status_code=404, detail="Chatbot not found")
    return chatbot

@router.post("/chat/{chatbot_id}", response_model=ChatResponse)
async def chat_with_bot(
    chatbot_id: str,
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Send message to chatbot"""
    user_id = current_user.get("sub")
    
    try:
        service = ChatbotService()
        response = await service.process_message(
            chatbot_id=chatbot_id,
            user_id=user_id,
            message=request.message,
            session_id=request.session_id,
            attachments=request.attachments,
            db=db
        )
        
        return ChatResponse(**response)
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=f"Model service unavailable: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@router.get("/{chatbot_id}/sessions", response_model=List[SessionResponse])
async def get_user_sessions(
    chatbot_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
    limit: int = Query(20, le=100)
):
    """Get user's chat sessions for a chatbot"""
    user_id = current_user.get("sub")
    
    sessions = db.query(ChatSession).filter(
        ChatSession.chatbot_id == chatbot_id,
        ChatSession.user_id == user_id
    ).order_by(ChatSession.updated_at.desc()).limit(limit).all()
    
    return sessions

@router.get("/{chatbot_id}/sessions/{session_id}/messages", response_model=List[MessageResponse])
async def get_session_messages(
    chatbot_id: str,
    session_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Get messages for a specific session"""
    user_id = current_user.get("sub")
    
    # Verify session belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == user_id,
        ChatSession.chatbot_id == chatbot_id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    messages = db.query(ChatMessage).filter(
        ChatMessage.session_id == session_id
    ).order_by(ChatMessage.timestamp).all()
    
    return messages

@router.delete("/{chatbot_id}/sessions/{session_id}")
async def delete_session(
    chatbot_id: str,
    session_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Delete a chat session"""
    user_id = current_user.get("sub")
    
    # Verify session belongs to user
    session = db.query(ChatSession).filter(
        ChatSession.id == session_id,
        ChatSession.user_id == user_id,
        ChatSession.chatbot_id == chatbot_id
    ).first()
    
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # Delete all messages in the session
    db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    
    # Delete the session
    db.delete(session)
    db.commit()
    
    return {"message": "Session deleted successfully"}

@router.get("/{chatbot_id}/models")
async def get_available_models(
    chatbot_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get available models for a chatbot"""
    service = ChatbotService()
    models = service.get_available_models()
    return {"models": models}

@router.get("/{chatbot_id}/health", response_model=ModelHealthResponse)
async def check_model_health(
    chatbot_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Check if model services are available"""
    service = ChatbotService()
    health_status = await service.health_check()
    return ModelHealthResponse(**health_status)

@router.put("/{chatbot_id}/model")
async def update_chatbot_model(
    chatbot_id: str,
    model_name: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Update the model used by a chatbot"""
    service = ChatbotService()
    available_models = service.get_available_models()
    
    if model_name not in available_models:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid model. Available models: {list(available_models.keys())}"
        )
    
    chatbot = db.query(Chatbot).filter(Chatbot.id == chatbot_id).first()
    if not chatbot:
        raise HTTPException(status_code=404, detail="Chatbot not found")
    
    # Update the model in chatbot features
    chatbot.features["model"] = model_name
    db.commit()
    
    return {"message": f"Model updated to {model_name}"}

# Additional endpoint for streaming responses (if needed)
@router.post("/{chatbot_id}/chat/stream")
async def stream_chat_with_bot(
    chatbot_id: str,
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Stream chat response (placeholder for future implementation)"""
    # This would be implemented if you want streaming responses
    # For now, return a message indicating it's not implemented
    return {"message": "Streaming not implemented yet. Use the regular chat endpoint."}

# Endpoint to get chatbot statistics
@router.get("/{chatbot_id}/stats")
async def get_chatbot_stats(
    chatbot_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Get chatbot usage statistics"""
    user_id = current_user.get("sub")
    
    # Get session count
    session_count = db.query(ChatSession).filter(
        ChatSession.chatbot_id == chatbot_id,
        ChatSession.user_id == user_id
    ).count()
    
    # Get message count
    message_count = db.query(ChatMessage).join(ChatSession).filter(
        ChatSession.chatbot_id == chatbot_id,
        ChatSession.user_id == user_id
    ).count()
    
    # Get total tokens used
    total_tokens = db.query(ChatMessage).join(ChatSession).filter(
        ChatSession.chatbot_id == chatbot_id,
        ChatSession.user_id == user_id,
        ChatMessage.token_count.isnot(None)
    ).with_entities(ChatMessage.token_count).all()
    
    total_token_count = sum(token[0] for token in total_tokens if token[0])
    
    return {
        "session_count": session_count,
        "message_count": message_count,
        "total_tokens": total_token_count
    }