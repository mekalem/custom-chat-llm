"""
Updated chatbot service with proper error handling and response formatting
"""

import asyncio
import ollama
import openai
import os
import time
import logging
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import uuid
from sqlalchemy import select

# Assuming these are your existing imports
from ..components.logging_utils import log_event, logger
from ..components.tokens import count_tokens
from ..database import get_db_async
from ..models.chatbot import Chatbot
from ..core.config import settings

# Model configurations
MODEL_CONFIGS = {
    "Gemma 3 - multimodal": {"model": "gemma3:27b", "type": "ollama"},
    "GPT 4.1 mini - multimodal": {"model": "gpt-4o-mini", "type": "openai"},
    "GPT 4.1 - multimodal": {"model": "gpt-4o", "type": "openai"},
    "o3 mini - reasoning model": {"model": "o3-mini", "type": "openai"},
    "llama3.2:latest": {"model": "llama3.2:latest", "type": "ollama"}
}

class ChatbotService:
    def __init__(self, websocket_manager=None):
        self.websocket_manager = websocket_manager
        self.ollama_client = None
        self.openai_client = None
        self._initialize_clients()

    def _initialize_clients(self):
        """Initialize both Ollama and OpenAI clients."""
        try:
            self.ollama_client = ollama.AsyncClient(
                host=settings.OLLAMA_HOST
            )
            logger.info("Ollama client initialized successfully")
        except Exception as e:
            logger.error(f"Ollama config error: {str(e)}")
            self.ollama_client = None

        try:
            openai_api_key = settings.OPENAI_API_KEY
            if openai_api_key:
                self.openai_client = openai.AsyncOpenAI(
                    api_key=openai_api_key,
                )
                logger.info("OpenAI client initialized successfully")
            else:
                logger.warning("No OpenAI API key provided")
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
        """
        try:
            # Validate inputs
            if not message.strip():
                return {
                    "type": "error",
                    "error": "Message cannot be empty",
                    "timestamp": datetime.utcnow().isoformat()
                }

            # Get session from WebSocket manager
            session = self.websocket_manager.get_session(session_id)
            if not session:
                return {
                    "type": "error",
                    "error": f"Session {session_id} not found",
                    "timestamp": datetime.utcnow().isoformat()
                }
            
            # Add user message to session
            user_message = self.websocket_manager.add_message_to_session(
                session_id, message, is_user=True, attachments=attachments
            )
            
            # Get chatbot configuration from database
            async with get_db_async() as db:
                stmt = select(Chatbot).where(Chatbot.id == chatbot_id)
                result = await db.execute(stmt)
                chatbot = result.scalar_one_or_none()
                
                if not chatbot:
                    return {
                        "type": "error",
                        "error": f"Chatbot {chatbot_id} not found",
                        "timestamp": datetime.utcnow().isoformat()
                    }
                
                if not chatbot.is_active:
                    return {
                        "type": "error",
                        "error": "Chatbot is not active",
                        "timestamp": datetime.utcnow().isoformat()
                    }
            
            # Build message history from session
            message_history = self._build_message_history(session, chatbot)
            
            # Get model configuration from chatbot features
            model_name = chatbot.features.get("model", "GPT 4.1 mini - multimodal")
            model_config = MODEL_CONFIGS.get(model_name)
            
            if not model_config:
                return {
                    "type": "error",
                    "error": f"Unknown model: {model_name}",
                    "timestamp": datetime.utcnow().isoformat()
                }

            # Count tokens for the prompt
            prompt_token_estimate = count_tokens(str(message_history))

            # Call the appropriate model
            try:
                response_content, completion_tokens = await self._call_model(
                    message_history=message_history,
                    model_config=model_config,
                    session_id=session_id,
                    prompt_token_estimate=prompt_token_estimate
                )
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

        except Exception as e:
            logger.error(f"Error processing message: {str(e)}")
            return {
                "type": "error",
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            }

    def _build_message_history(self, session, chatbot: Chatbot) -> List[Dict[str, str]]:
        """Build message history for the model call."""
        message_history = []
        
        # Add system prompt from chatbot configuration
        system_prompt = chatbot.features.get("system_prompt", "You are a helpful assistant.")
        if system_prompt:
            message_history.append({"role": "system", "content": system_prompt})

        # Add conversation history from session (limit to last 20 messages for context)
        session_messages = session.get_message_history(limit=20)
        for msg in session_messages:
            role = "user" if msg["is_user"] else "assistant"
            message_history.append({"role": role, "content": msg["content"]})

        return message_history

    async def _call_model(
        self,
        message_history: List[Dict[str, str]],
        model_config: Dict[str, str],
        session_id: str,
        prompt_token_estimate: int
    ) -> Tuple[str, int]:
        """Call the appropriate model based on configuration."""
        model_type = model_config["type"]
        model_name = model_config["model"]

        if model_type == "ollama":
            return await self._call_ollama(
                message_history, model_name, session_id, prompt_token_estimate
            )
        elif model_type == "openai":
            return await self._call_openai(
                message_history, model_name, session_id, prompt_token_estimate
            )
        else:
            raise ValueError(f"Unknown model type: {model_type}")

    async def _call_ollama(
        self,
        message_history: List[Dict[str, str]],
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
            raise RuntimeError(f"Ollama model error: {str(e)}")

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

        processing_start_time = time.time()
        try:
            log_event(session_id, "model_call_start", {
                "model": model,
                "model_type": "openai",
                "prompt_tokens": prompt_token_estimate
            })

            response = await self.openai_client.chat.completions.create(
                model=model,
                messages=message_history,
                temperature=0.7,
                max_tokens=2000,  # Set reasonable limit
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
            raise RuntimeError(f"OpenAI model error: {str(e)}")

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
                await self.openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[{"role": "user", "content": "test"}],
                    max_tokens=1
                )
                status["openai"] = True
            except Exception as e:
                logger.warning(f"OpenAI health check failed: {str(e)}")

        return status