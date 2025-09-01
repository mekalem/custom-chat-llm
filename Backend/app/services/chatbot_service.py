import asyncio
import ollama
import openai
import os
import time
import logging
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel
from sqlalchemy.orm import Session
from datetime import datetime
import uuid

# Assuming these are your existing imports
from ..components.logging_utils import log_event, logger
from ..components.tokens import count_tokens
# from ..components.config import load_config
from ..database import get_db
from ..models.chatbot import Chatbot, ChatSession, ChatMessage
from ..core.config import settings

# Model configurations - same as your Streamlit version
MODEL_CONFIGS = {
    "Gemma 3 - multimodal": {"model": "gemma3:27b", "type": "ollama"},
    "GPT 4.1 mini - multimodal": {"model": "gpt-4.1-mini", "type": "openai"},
    "GPT 4.1 - multimodal": {"model": "gpt-4.1", "type": "openai"},
    "o3 mini - reasoning model": {"model": "o3-mini", "type": "openai"},
    "llama3.2:latest": {"model": "llama3.2:latest", "type": "ollama"}
}
chatModels = {
   'o3-mini': 'o3 mini - reasoning model' ,
   'gpt-4.1': 'GPT 4.1 - multimodal' ,
   'gpt-4.1-mini': 'GPT 4.1 mini - multimodal' ,
   'gemma3:27b': 'Gemma 3 - multimodal' ,
   'llama3.2:latest': 'llama3.2' ,
}

class ChatbotService:
    def __init__(self, websocket_manager):
        self.websocket_manager = websocket_manager
        # self.config = load_config()
        self.ollama_client = None
        self.openai_client = None
        self._initialize_clients()

    def _initialize_clients(self):
        """Initialize both Ollama and OpenAI clients."""
        try:
            self.ollama_client = ollama.AsyncClient(
                host=settings.OLLAMA_HOST
            )
        except Exception as e:
            logger.error(f"Ollama config error: {str(e)}")
            self.ollama_client = None

        try:
            # print(f"PRINTING OPENAI SETTING: ", settings.OPENAI_API_KEY, settings.OPENAI_API_VERSION,settings.OPENAI_AZURE_ENDPOINT)
            openai_api_key = settings.OPENAI_API_KEY
            self.openai_client = openai.AsyncAzureOpenAI(
                api_key=openai_api_key,
                api_version=settings.OPENAI_API_VERSION,
                azure_endpoint=settings.OPENAI_AZURE_ENDPOINT,
            )
        except Exception as e:
            logger.error(f"OpenAI config error: {str(e)}")
            self.openai_client = None

    async def process_message(
        self,
        chatbot_id: str,
        user_id: str,
        message: str,
        session_id: str,
        attachments: Optional[List[dict]] = None
    ) -> Dict[str, Any]:
        """
        Process a chat message and return the response.
        
        Args:
            chatbot_id: ID of the chatbot
            user_id: ID of the user
            message: User's message
            session_id: Optional existing session ID
            attachments: Optional file attachments
            db: Database session
            
        Returns:
            Dictionary with response data
        """
        # if db is None:
        #     db = next(get_db())
        
        # print(f"inside chatbot service process message function, " , message)
        try:
            # print("inside try catch, ")
            # Validate inputs
            # if not message.strip():
            #     print("GOT HERE, ")
            #     return {
            #         "type": "error",
            #         "error": "Message cannot be empty",
            #         "timestamp": datetime.utcnow().isoformat()
            #     }

            # Get session from WebSocket manager
            session = self.websocket_manager.get_user_session(chatbot_id, "test-user")
            if not session:
                return {
                    "type": "error",
                    "error": f"Session {session_id} not found",
                    "timestamp": datetime.utcnow().isoformat()
                }
            # print("GOT SESSION, ", session)
            session_id = self.websocket_manager.get_user_session_id(chatbot_id, "test-user")
            # Add user message to session
            user_message = self.websocket_manager.add_message_to_session(
                session_id, message, is_user=True, attachments=attachments
            )
            # # Get or create session
            # if session_id:
            #     session = db.query(ChatSession).filter(
            #         ChatSession.id == session_id,
            #         ChatSession.user_id == user_id,
            #         ChatSession.chatbot_id == chatbot_id
            #     ).first()
            #     if not session:
            #         session = self._create_session(db, chatbot_id, user_id)
            # else:
            #     session = self._create_session(db, chatbot_id, user_id)

            # # Get chatbot configuration
            # chatbot = db.query(Chatbot).filter(Chatbot.id == chatbot_id).first()
            # if not chatbot:
            #     raise ValueError(f"Chatbot {chatbot_id} not found")

            # # Save user message
            # user_message = ChatMessage(
            #     id=str(uuid.uuid4()),
            #     session_id=session.id,
            #     content=message,
            #     is_user=True,
            #     timestamp=datetime.utcnow(),
            #     attachments=attachments or []
            # )
            # db.add(user_message)
            # db.commit()

            # Get message history
            # message_history = self._build_message_history(db, session.id, chatbot)

            # Get model configuration from chatbot features
            # model_name = "llama3.2:latest"
            # Find the display name from chatModels list
            model_name = chatModels.get(chatbot_id)
            # model_name = chatbot.features.get("model", "GPT 4.1 mini - multimodal")
            model_config = MODEL_CONFIGS.get(model_name)
            # print(f"MODEL CONFIG: ", model_config)
            if not model_config:
                raise ValueError(f"Unknown model: {model_name}")

            chatbot = model_config

            # Build message history from session
            # message_history = self._build_message_history(session, user_message, chatbot)
            message_history = self._build_message_history(session, chatbot)


            # Count tokens for the prompt
            prompt_token_estimate = count_tokens(str(message_history))

            # prompt_token_estimate = 3080
            # session = "hwptioPgY1acmhQoPEzook3L1H9RcKOWqS-5dVJuJ6g&session_state=432465d4-21dd-4ae8-8de1-5d0747d1e9ce&code=b6fc2b1f-5975-4a62-9b6a-acfdcf47ed6c.432465d4-21dd-4ae8-8de1-5d0747d1e9ce.1e4c6751-c308-4d29-8149-59c555a19c6a"
            # Call the appropriate model
            try:
                response_content, completion_tokens = await self._call_model(
                    message_history=message_history,
                    message=message,
                    model_config=model_config,
                    session_id=session_id,
                    prompt_token_estimate=prompt_token_estimate
                )
                # print(f"GOT RESPONE: ", response_content)
            except Exception as e:
                logger.error(f"Model call failed: {str(e)}")
                return {
                    "type": "error",
                    "error": f"Model call failed: {str(e)}",
                    "timestamp": datetime.utcnow().isoformat()
                }

            # Add bot response to session
            bot_message = self.websocket_manager.add_message_to_session(
                session_id, response_content, is_user=False
            )

            return {
                "type": "message_response",
                "session_id": session_id,
                "message_id": bot_message["id"],
                "content": response_content,
                "timestamp": bot_message["timestamp"],
                "chatbot_id": chatbot_id,
                "token_count": completion_tokens,
                "user_message_id": user_message["id"]
            }

            # return {
            #     "session_id": session,
            #     "message": response_content,
            #     "timestamp": bot_message.timestamp.isoformat(),
            #     "chatbot_id": chatbot_id,
            #     "token_count": completion_tokens
            # }

        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")
            return {
                "type": "error",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            }

    def _create_session(self, db: Session, chatbot_id: str, user_id: str) -> ChatSession:
        """Create a new chat session."""
        session = ChatSession(
            id=str(uuid.uuid4()),
            chatbot_id=chatbot_id,
            user_id=user_id,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(session)
        db.commit()
        return session


    def _build_message_history(self, session, chatbot: Chatbot) -> List[Dict[str, str]]:
        """Build message history for the model call."""
        message_history = []
        
        # Add system prompt from chatbot configuration
        # system_prompt = chatbot.features.get("system_prompt", "You are a helpful assistant.")
        # if system_prompt:
        #     message_history.append({"role": "system", "content": system_prompt})

        # Add conversation history from session (limit to last 20 messages for context)
        session_messages = session.get_message_history(limit=20)
        for msg in session_messages:
            role = "user" if msg["is_user"] else "assistant"
            message_history.append({"role": role, "content": msg["content"]})

        return message_history


    async def _call_model(
        self,
        message_history: List[Dict[str, str]],
        message: str,
        model_config: Dict[str, str],
        session_id: str,
        prompt_token_estimate: int
    ) -> Tuple[str, int]:
        """Call the appropriate model based on configuration."""
        model_type = model_config["type"]
        model_name = model_config["model"]

        # print("inside call model")
        if model_type == "ollama":
            return await self._call_ollama(
                message_history,message, 
                model_name, session_id, prompt_token_estimate
            )
        elif model_type == "openai":
            return await self._call_openai(
                message_history, 
                model_name, session_id, prompt_token_estimate
            )
        else:
            raise ValueError(f"Unknown model type: {model_type}")

    async def _call_ollama(
        self,
        message_history: List[Dict[str, str]],
        message: str,
        model: str,
        session_id: str,
        prompt_token_estimate: int
    ) -> Tuple[str, int]:
        """Call Ollama model."""
        if not self.ollama_client:
            raise RuntimeError("Ollama client not initialized")

        processing_start_time = time.time()
        try:
            log_event(session_id, "model_call_start", {
                "model": model,
                "model_type": "ollama",
                "prompt_tokens": prompt_token_estimate
            })

            response = await self.ollama_client.chat(
                model=model,
                messages=message_history,
                stream=False,
            )

            full_response = response['message']['content']
            completion_token_estimate = count_tokens(full_response)
            total_tokens = prompt_token_estimate + completion_token_estimate
            processing_time = time.time() - processing_start_time

            log_event(session_id, "model_call_complete", {
                "model": model,
                "model_type": "ollama",
                "prompt_tokens": prompt_token_estimate,
                "completion_tokens": completion_token_estimate,
                "total_tokens": total_tokens,
                "processing_time_seconds": processing_time,
                "response_length": len(full_response)
            })

            return full_response, completion_token_estimate

        except Exception as e:
            logger.error(f"Ollama model error: {str(e)}")
            log_event(session_id, "model_call_error", {
                "model": model,
                "model_type": "ollama",
                "error": str(e),
                "prompt_tokens": prompt_token_estimate
            })
            raise RuntimeError(f"Error with Ollama model: {str(e)}")

    async def _call_openai(
        self,
        message_history: List[Dict[str, str]],
        model: str,
        session_id: str,
        prompt_token_estimate: int
    ) -> Tuple[str, int]:
        """Call OpenAI model."""
        if not self.openai_client:
            raise RuntimeError("OpenAI client not initialized")
        # print(f"PRINTING OPENAI SETTING: ", settings.OPENAI_API_KEY, settings.OPENAI_API_VERSION,settings.OPENAI_AZURE_ENDPOINT)

        processing_start_time = time.time()
        try:
            log_event(session_id, "model_call_start", {
                "model": model,
                "model_type": "openai",
                "prompt_tokens": prompt_token_estimate
            })

            response = await self.openai_client.chat.completions.create(
                model=model,
                # messages='{"role": "user", "content": "hi"}',
                messages=message_history,
                temperature=0,  # You can make this configurable
                stream=False
            )

            content = response.choices[0].message.content
            prompt_tokens = response.usage.prompt_tokens
            completion_tokens = response.usage.completion_tokens
            total_tokens = response.usage.total_tokens
            processing_time = time.time() - processing_start_time

            log_event(session_id, "model_call_complete", {
                "model": model,
                "model_type": "openai",
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "processing_time_seconds": processing_time,
                "response_length": len(content)
            })

            return content, completion_tokens

        except Exception as e:
            logger.error(f"OpenAI model error: {str(e)}")
            log_event(session_id, "model_call_error", {
                "model": model,
                "model_type": "openai",
                "error": str(e),
                "prompt_tokens": prompt_token_estimate
            })
            raise RuntimeError(f"Error with OpenAI model: {str(e)}")

    def get_available_models(self) -> Dict[str, Dict[str, str]]:
        """Get list of available models."""
        return MODEL_CONFIGS.copy()

    async def health_check(self) -> Dict[str, bool]:
        """Check if model services are available."""
        status = {
            "ollama": False,
            "openai": False
        }

        # Check Ollama
        if self.ollama_client:
            try:
                await self.ollama_client.list()
                status["ollama"] = True
            except Exception as e:
                logger.warning(f"Ollama health check failed: {str(e)}")

        # Check OpenAI
        if self.openai_client:
            try:
                # Simple test call
                await self.openai_client.chat.completions.create(
                    model="gpt-4.1-mini",
                    messages=[{"role": "user", "content": "test"}],
                    max_tokens=1
                )
                status["openai"] = True
            except Exception as e:
                logger.warning(f"OpenAI health check failed: {str(e)}")

        return status