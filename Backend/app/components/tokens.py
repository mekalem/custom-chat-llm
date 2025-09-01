import os
from typing import Dict, List, Any, Optional
from transformers import AutoTokenizer
from contextvars import ContextVar
from dataclasses import dataclass

# Disable tokenizer parallelism warning
os.environ["TOKENIZERS_PARALLELISM"] = "false"

# Initialize tokenizer
try:
    tokenizer = AutoTokenizer.from_pretrained("gpt2")
    has_tokenizer = True
except Exception as e:
    has_tokenizer = False
    print(f"Warning: Could not load tokenizer: {str(e)}. Will use estimation instead.")

@dataclass
class TokenCounts:
    """Data class for token counts"""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

# Context variable for session-scoped token counts
session_token_counts: ContextVar[TokenCounts] = ContextVar('session_token_counts', default=TokenCounts())

class TokenCounter:
    """Token counter class for FastAPI"""
    
    def __init__(self):
        self.reset_counts()
    
    def reset_counts(self):
        """Reset all token counters to zero"""
        session_token_counts.set(TokenCounts())
    
    def get_token_counts(self) -> Dict[str, int]:
        """Return dictionary with current token counts"""
        counts = session_token_counts.get()
        return {
            "prompt_tokens": counts.prompt_tokens,
            "completion_tokens": counts.completion_tokens,
            "total_tokens": counts.total_tokens
        }
    
    def update_token_counts(self, prompt_tokens: int, completion_tokens: int) -> Dict[str, int]:
        """Update token counts with new tokens and return updated counts"""
        current_counts = session_token_counts.get()
        
        new_counts = TokenCounts(
            prompt_tokens=current_counts.prompt_tokens + prompt_tokens,
            completion_tokens=current_counts.completion_tokens + completion_tokens,
            total_tokens=current_counts.total_tokens + prompt_tokens + completion_tokens
        )
        
        session_token_counts.set(new_counts)
        
        return {
            "prompt_tokens": new_counts.prompt_tokens,
            "completion_tokens": new_counts.completion_tokens,
            "total_tokens": new_counts.total_tokens
        }
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text using tokenizer or fallback to estimation"""
        if has_tokenizer and tokenizer:
            try:
                tokens = tokenizer.encode(text)
                return len(tokens)
            except Exception:
                # Fall back to estimation if tokenization fails
                pass
        
        # Estimation: ~1.3 tokens per word on average
        words = len(text.split())
        return int(words * 1.3)
    
    def count_message_history_tokens(self, message_history: List[Dict[str, Any]]) -> int:
        """Count tokens for the entire message history including system prompt"""
        total_tokens = 0
        
        for message in message_history:
            content = message.get("content", "")
            
            if isinstance(content, str):
                total_tokens += self.count_tokens(content)
            elif isinstance(content, list):
                # Handle OpenAI format with text/image parts
                for part in content:
                    if part.get("type") == "text":
                        total_tokens += self.count_tokens(part.get("text", ""))
        
        return total_tokens

# Global token counter instance
token_counter = TokenCounter()

# Convenience functions for backward compatibility
def initialize_token_counters():
    """Reset all token counters to zero"""
    token_counter.reset_counts()

def get_token_counts() -> Dict[str, int]:
    """Return dictionary with current token counts"""
    return token_counter.get_token_counts()

def update_token_counts(prompt_tokens: int, completion_tokens: int) -> Dict[str, int]:
    """Update token counts with new tokens and return updated counts"""
    return token_counter.update_token_counts(prompt_tokens, completion_tokens)

def count_tokens(text: str) -> int:
    """Count tokens in text using tokenizer or fallback to estimation"""
    return token_counter.count_tokens(text)

def count_message_history_tokens(message_history: List[Dict[str, Any]]) -> int:
    """Count tokens for the entire message history including system prompt"""
    return token_counter.count_message_history_tokens(message_history)

# Dependency function for FastAPI
def get_token_counter() -> TokenCounter:
    """FastAPI dependency to get token counter instance"""
    return token_counter