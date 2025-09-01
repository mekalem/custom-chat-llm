import asyncio
import ollama
import openai
import os
import time
import logging
from typing import List, Dict, Any, Optional, Tuple
from pydantic import BaseModel
from datetime import datetime
import uuid
from contextlib import asynccontextmanager

# Assuming these are your existing imports
from ..components.logging_utils import log_event, logger
from ..components.tokens import count_tokens
from ..core.config import settings

# Model configurations
MODEL_CONFIGS = {
    "Gemma 3 - multimodal": {"model": "gemma3:27b", "type": "ollama"},
    "GPT 4.1 mini - multimodal": {"model": "gpt-4.1-mini", "type": "openai"},
    "GPT 4.1 - multimodal": {"model": "gpt-4.1", "type": "openai"},
    "o3 mini - reasoning model": {"model": "o3-mini", "type": "openai"},
    "llama3.2:latest": {"model": "llama3.2:latest", "type": "ollama"}
}

chatModels = {
    'o3-mini': 'o3 mini - reasoning model',
    'gpt-4.1': 'GPT 4.1 - multimodal',
    'gpt-4.1-mini': 'GPT 4.1 mini - multimodal',
    'gemma3:27b': 'Gemma 3 - multimodal',
    'llama3.2:latest': 'llama3.2:latest',
}

class ChatbotService:
    def __init__(self, websocket_manager):
        self.websocket_manager = websocket_manager
        self.ollama_client = None
        self.openai_client = None
        self._initialize_clients()
        
        # Rate limiting and concurrency control
        self.model_semaphores = {
            "ollama": asyncio.Semaphore(5),  # Max 5 concurrent Ollama requests
            "openai": asyncio.Semaphore(10)  # Max 10 concurrent OpenAI requests
        }
        
        # Processing locks per session to prevent race conditions
        self.session_locks = {}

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
            self.openai_client = openai.AsyncAzureOpenAI(
                api_key=settings.OPENAI_API_KEY,
                api_version=settings.OPENAI_API_VERSION,
                azure_endpoint=settings.OPENAI_AZURE_ENDPOINT,
            )
            logger.info("OpenAI client initialized successfully")
        except Exception as e:
            logger.error(f"OpenAI config error: {str(e)}")
            self.openai_client = None

    @asynccontextmanager
    async def get_session_lock(self, session_id: str):
        """Get or create a lock for a session to prevent concurrent processing"""
        if session_id not in self.session_locks:
            self.session_locks[session_id] = asyncio.Lock()
        
        async with self.session_locks[session_id]:
            yield
        
        # Clean up old locks periodically
        if len(self.session_locks) > 1000:  # Prevent memory leak
            # Keep only recent locks
            recent_locks = dict(list(self.session_locks.items())[-500:])
            self.session_locks = recent_locks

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
        Thread-safe and handles concurrent requests per session.
        """
        
        # Validate inputs
        if not message.strip():
            return {
                "type": "error",
                "error": "Message cannot be empty",
                "timestamp": datetime.utcnow().isoformat()
            }

        # Get session from WebSocket manager
        session = self.websocket_manager.get_user_session(chatbot_id, user_id)
        if not session:
            return {
                "type": "error",
                "error": f"Session not found for user {user_id} on chatbot {chatbot_id}",
                "timestamp": datetime.utcnow().isoformat()
            }

        session_id = self.websocket_manager.get_user_session_id(chatbot_id, user_id)
        
        # Use session lock to prevent concurrent processing of messages for same session
        async with self.get_session_lock(session_id):
            try:
                # Add user message to session
                user_message = await self.websocket_manager.add_message_to_session(
                    session_id, message, is_user=True, attachments=attachments
                )
                
                # Send typing indicator to all user's connections
                await self.websocket_manager.send_to_user(chatbot_id, user_id, {
                    "type": "typing_start",
                    "session_id": session_id
                })

                # Get model configuration
                model_name = chatModels.get(chatbot_id)
                model_config = MODEL_CONFIGS.get(model_name)
                
                if not model_config:
                    raise ValueError(f"Unknown model: {model_name}")

                # Build message history from session
                message_history = await self._build_message_history(session, model_config)

                # Count tokens for the prompt
                prompt_token_estimate = count_tokens(str(message_history))

                # Call the appropriate model with rate limiting
                try:
                    response_content, completion_tokens = await self._call_model(
                        message_history=message_history,
                        message=message,
                        model_config=model_config,
                        session_id=session_id,
                        prompt_token_estimate=prompt_token_estimate
                    )
                    
                    logger.info(f"Generated response for session {session_id}: {len(response_content)} characters")
                    
                except Exception as e:
                    logger.error(f"Model call failed for session {session_id}: {str(e)}")
                    
                    # Send error to user
                    await self.websocket_manager.send_to_user(chatbot_id, user_id, {
                        "type": "typing_stop",
                        "session_id": session_id
                    })
                    
                    return {
                        "type": "error",
                        "error": f"Model call failed: {str(e)}",
                        "timestamp": datetime.utcnow().isoformat()
                    }

                # Add bot response to session
                bot_message = await self.websocket_manager.add_message_to_session(
                    session_id, response_content, is_user=False
                )

                # Send typing stop and response to all user's connections
                await self.websocket_manager.send_to_user(chatbot_id, user_id, {
                    "type": "typing_stop",
                    "session_id": session_id
                })

                response_data = {
                    "type": "message_response",
                    "session_id": session_id,
                    "message_id": bot_message["id"],
                    "content": response_content,
                    "timestamp": bot_message["timestamp"],
                    "chatbot_id": chatbot_id,
                    "token_count": completion_tokens,
                    "user_message_id": user_message["id"]
                }

                # Send response to all user's connections
                await self.websocket_manager.send_to_user(chatbot_id, user_id, response_data)

                return response_data

            except Exception as e:
                logger.error(f"Error processing message for session {session_id}: {str(e)}")
                
                # Send error to user
                await self.websocket_manager.send_to_user(chatbot_id, user_id, {
                    "type": "typing_stop",
                    "session_id": session_id
                })
                
                return {
                    "type": "error",
                    "error": str(e),
                    "timestamp": datetime.utcnow().isoformat()
                }

    async def _build_message_history(self, session, model_config: Dict[str, str]) -> List[Dict[str, str]]:
        """Build message history for the model call."""
        message_history = []
        
        # Add system prompt if available
        # system_prompt = model_config.get("system_prompt", "You are a helpful assistant.")
        # if system_prompt:
        #     message_history.append({"role": "system", "content": system_prompt})

        # Add conversation history from session (limit to last 20 messages for context)
        session_messages = await session.get_message_history(limit=20)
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
        """Call the appropriate model based on configuration with rate limiting."""
        model_type = model_config["type"]
        model_name = model_config["model"]

        # Use semaphore for rate limiting
        async with self.model_semaphores[model_type]:
            if model_type == "ollama":
                return await self._call_ollama(
                    message_history, message, 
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
        """Call Ollama model with proper error handling."""
        if not self.ollama_client:
            raise RuntimeError("Ollama client not initialized")

        processing_start_time = time.time()
        try:
            log_event(session_id, "model_call_start", {
                "model": model,
                "model_type": "ollama",
                "prompt_tokens": prompt_token_estimate
            })

            # Set timeout for Ollama calls
            response = await asyncio.wait_for(
                self.ollama_client.chat(
                    model=model,
                    messages=message_history,
                    stream=False,
                ),
                timeout=300.0  # 5 minute timeout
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

        except asyncio.TimeoutError:
            logger.error(f"Ollama model timeout for session {session_id}")
            log_event(session_id, "model_call_timeout", {
                "model": model,
                "model_type": "ollama",
                "prompt_tokens": prompt_token_estimate
            })
            raise RuntimeError("Model request timed out")
        except Exception as e:
            logger.error(f"Ollama model error for session {session_id}: {str(e)}")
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
        """Call OpenAI model with proper error handling."""
        if not self.openai_client:
            raise RuntimeError("OpenAI client not initialized")

        processing_start_time = time.time()
        try:
            log_event(session_id, "model_call_start", {
                "model": model,
                "model_type": "openai",
                "prompt_tokens": prompt_token_estimate
            })

            # Set timeout for OpenAI calls
            response = await asyncio.wait_for(
                self.openai_client.chat.completions.create(
                    model=model,
                    messages=message_history,
                    temperature=0.7,  # Configurable
                    stream=False
                ),
                timeout=120.0  # 2 minute timeout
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

        except asyncio.TimeoutError:
            logger.error(f"OpenAI model timeout for session {session_id}")
            log_event(session_id, "model_call_timeout", {
                "model": model,
                "model_type": "openai",
                "prompt_tokens": prompt_token_estimate
            })
            raise RuntimeError("Model request timed out")
        except Exception as e:
            logger.error(f"OpenAI model error for session {session_id}: {str(e)}")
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
                await asyncio.wait_for(self.ollama_client.list(), timeout=10.0)
                status["ollama"] = True
            except Exception as e:
                logger.warning(f"OpenAI health check failed: {str(e)}")

        return status