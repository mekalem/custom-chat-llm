import logging
import json
import uuid
from datetime import datetime
from typing import Optional, Dict, Any
from pythonjsonlogger import jsonlogger
from fastapi import Request
from contextvars import ContextVar

# Context variables for request-scoped data
current_request: ContextVar[Optional[Request]] = ContextVar('current_request', default=None)
current_user: ContextVar[Optional[Dict[str, Any]]] = ContextVar('current_user', default=None)
current_session_id: ContextVar[Optional[str]] = ContextVar('current_session_id', default=None)

class _CustomJsonFormatter(jsonlogger.JsonFormatter):
    
    def add_fields(self, log_record, record, message_dict):
        super(_CustomJsonFormatter, self).add_fields(log_record, record, message_dict)
        
        # Add timestamp
        if not log_record.get('datetime'):
            log_record['datetime'] = datetime.now().isoformat()
        
        # Add log level
        if log_record.get('level'):
            log_record['level'] = log_record['level'].upper()
        else:
            log_record['level'] = record.levelname
            
        # Add session ID if available
        try:
            session_id = current_session_id.get()
            log_record['session_id'] = session_id or "None"
        except Exception:
            log_record['session_id'] = "None"
            
        # Add user info if available
        try:
            user_data = current_user.get()
            if user_data:
                log_record['username'] = user_data.get("name", "Anonymous")
                log_record['email'] = user_data.get("email", "")
            else:
                log_record['username'] = "Anonymous"
                log_record['email'] = ""
        except Exception:
            log_record['username'] = "Anonymous"
            log_record['email'] = ""
            
        return True

def setup_logger():
    """Setup logger with JSON formatting"""
    logger = logging.getLogger()
    
    # Clear any existing handlers to avoid duplicate logs
    if logger.hasHandlers():
        logger.handlers.clear()
    
    # Create stream handler for console/stdout logging
    log_handler = logging.StreamHandler()
    formatter = _CustomJsonFormatter('%(level)s %(datetime)s %(session_id)s %(username)s %(email)s %(message)s')
    log_handler.setFormatter(formatter)
    
    logger.addHandler(log_handler)
    logger.setLevel(logging.INFO)
    
    return logger

# Initialize the logger ONCE at module level
logger = setup_logger()

def generate_session_id() -> str:
    """Generate a new session ID"""
    return str(uuid.uuid4())

def set_request_context(request: Request, user_data: Optional[Dict[str, Any]] = None, session_id: Optional[str] = None):
    """Set the current request context for logging"""
    current_request.set(request)
    current_user.set(user_data)
    current_session_id.set(session_id or generate_session_id())

def get_session_id() -> str:
    """Get the current session ID"""
    return current_session_id.get() or "None"

def log_event(session_id: str, event_type: str, event_data: Optional[Dict[str, Any]] = None):
    """Log events with consistent format"""
    if event_data is None:
        event_data = {}
        
    try:
        # Get user data if available
        user_data = current_user.get() or {}
        
        # Use name instead of preferred_username for consistency
        username = user_data.get("name", "anonymous")
        email = user_data.get("email", "no-email")
        
        # Basic event information
        event_info = {
            "timestamp": datetime.now().isoformat(),
            "session_id": session_id,
            "event_type": event_type,
            "username": username,
            "email": email
        }
        
        # Add event-specific data
        event_info.update(event_data)
        
        # Add to PostgreSQL log (commented out for now)
        # try:
        #     save_event_to_db(event_info)
        # except Exception as e:
        #     logger.warning(f"Failed to save event to database: {str(e)}")
        
        # Also log to logger
        logger.info(f"EVENT: {json.dumps(event_info)}")
        
    except Exception as e:
        logger.error(f"Error logging event: {str(e)}")

# Middleware function to set context
async def logging_middleware(request: Request, call_next):
    """Middleware to set logging context for each request"""
    session_id = request.headers.get('x-session-id', generate_session_id())
    
    # You can extract user data from JWT token here if needed
    user_data = None
    
    # Set context
    set_request_context(request, user_data, session_id)
    
    # Process request
    response = await call_next(request)
    
    # Add session ID to response headers
    response.headers['x-session-id'] = session_id
    
    return response