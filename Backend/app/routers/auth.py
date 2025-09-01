# from fastapi import APIRouter, Depends, HTTPException, Request
# from fastapi.security import OAuth2PasswordRequestForm, HTTPAuthorizationCredentials
# from fastapi.responses import RedirectResponse
# from pydantic import BaseModel
# from typing import Dict, Optional
# import secrets
# import urllib.parse

# from ..core.auth import verify_token, get_current_user, get_admin_user
# from ..core.config import settings

# router = APIRouter()

# class TokenInfo(BaseModel):
#     user_id: str
#     email: str
#     roles: list
#     access_token: str

# class LoginResponse(BaseModel):
#     auth_url: str
#     state: str

# class TokenRequest(BaseModel):
#     code: str
#     state: str

# # Store state values temporarily (in production, use Redis or database)
# # For now, using a simple in-memory dict
# active_states = {}

# @router.get("/login", response_model=LoginResponse)  # Remove /auth prefix here
# async def login():
#     """Generate Keycloak login URL"""
#     # Generate a random state for CSRF protection
#     state = secrets.token_urlsafe(32)
    
#     # Store state temporarily (you should use Redis or database in production)
#     active_states[state] = True
    
#     # Build the authorization URL
#     auth_url = (
#         f"{settings.KEYCLOAK_SERVER_URL}/realms/{settings.KEYCLOAK_REALM}"
#         f"/protocol/openid-connect/auth"
#         f"?client_id={settings.KEYCLOAK_CLIENT_ID}"
#         f"&response_type=code"
#         f"&redirect_uri={urllib.parse.quote(settings.OAUTH_CALLBACK_URL)}"
#         f"&scope=openid profile email"
#         f"&state={state}"
#     )
    
#     return LoginResponse(auth_url=auth_url, state=state)

# @router.get("/login/redirect")  # Remove /auth prefix here
# async def login_redirect():
#     """Direct redirect to Keycloak (alternative approach)"""
#     state = secrets.token_urlsafe(32)
#     active_states[state] = True
    
#     auth_url = (
#         f"{settings.KEYCLOAK_SERVER_URL}/realms/{settings.KEYCLOAK_REALM}"
#         f"/protocol/openid-connect/auth"
#         f"?client_id={settings.KEYCLOAK_CLIENT_ID}"
#         f"&response_type=code"
#         f"&redirect_uri={urllib.parse.quote(settings.OAUTH_CALLBACK_URL)}"
#         f"&scope=openid profile email"
#         f"&state={state}"
#     )
    
#     return RedirectResponse(url=auth_url)

# @router.post("/callback")
# async def auth_callback(token_request: TokenRequest):
#     """Handle the callback from Keycloak"""
#     # Verify state to prevent CSRF attacks
#     if token_request.state not in active_states:
#         raise HTTPException(status_code=400, detail="Invalid state parameter")
    
#     # Remove used state
#     del active_states[token_request.state]
    
#     try:
#         # Exchange authorization code for tokens
#         from keycloak import KeycloakOpenID
        
#         keycloak_openid = KeycloakOpenID(
#             server_url=settings.KEYCLOAK_SERVER_URL,
#             client_id=settings.KEYCLOAK_CLIENT_ID,
#             realm_name=settings.KEYCLOAK_REALM,
#             client_secret_key=settings.KEYCLOAK_CLIENT_SECRET
#         )
        
#         # Get token using the authorization code
#         token_response = keycloak_openid.token(
#             grant_type="authorization_code",
#             code=token_request.code,
#             redirect_uri=settings.OAUTH_CALLBACK_URL
#         )
        
#         # Extract user info from token
#         access_token = token_response["access_token"]
#         user_info = keycloak_openid.userinfo(access_token)
        
#         return {
#             "access_token": access_token,
#             "refresh_token": token_response.get("refresh_token"),
#             "user_info": user_info,
#             "token_type": "Bearer",
#             "expires_in": token_response.get("expires_in")
#         }
        
#     except Exception as e:
#         raise HTTPException(status_code=400, detail=f"Token exchange failed: {str(e)}")

# @router.get("/logout")
# async def logout(current_user: dict = Depends(get_current_user)):
#     """Logout user from Keycloak"""
#     logout_url = (
#         f"{settings.KEYCLOAK_SERVER_URL}/realms/{settings.KEYCLOAK_REALM}"
#         f"/protocol/openid-connect/logout"
#         f"?client_id={settings.KEYCLOAK_CLIENT_ID}"
#         f"&post_logout_redirect_uri={settings.OAUTH_CALLBACK_URL}"
#     )
    
#     return {"logout_url": logout_url}

# @router.get("/me", response_model=TokenInfo)
# async def get_profile(current_user: dict = Depends(get_current_user)):
#     """Get current user's profile from token"""
#     return TokenInfo(
#         user_id=current_user.get("sub"),
#         email=current_user.get("email"),
#         roles=current_user.get("realm_access", {}).get("roles", []),
#         access_token=current_user.get("access_token", "")
#     )

# @router.get("/admin/check")
# async def check_admin(current_user: dict = Depends(get_admin_user)):
#     """Check if user has admin role"""
#     return {"message": "You have admin access", "user": current_user.get("email")}

# @router.post("/verify-token")
# async def verify_token_endpoint(credentials: HTTPAuthorizationCredentials):
#     """Verify token manually and return payload"""
#     token = credentials.credentials
#     try:
#         payload = verify_token(token)
#         return {"valid": True, "payload": payload}
#     except Exception:
#         raise HTTPException(status_code=401, detail="Invalid token")

# # Add a simple test endpoint to verify the router is working
# @router.get("/test")
# async def test_endpoint():
#     """Test endpoint to verify router is working"""
#     return {"message": "Auth router is working!", "keycloak_url": settings.KEYCLOAK_SERVER_URL}

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm, HTTPAuthorizationCredentials
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from typing import Dict, Optional
import secrets
import urllib.parse

from ..core.auth import verify_token, get_current_user, get_admin_user
from ..core.config import settings

router = APIRouter()

class TokenInfo(BaseModel):
    user_id: str
    email: str
    roles: list
    access_token: str

class LoginResponse(BaseModel):
    auth_url: str
    state: str

class TokenRequest(BaseModel):
    code: str
    state: str

# Store state values temporarily (in production, use Redis or database)
active_states = {}

@router.get("/login", response_model=LoginResponse)
async def login():
    """Generate Keycloak login URL"""
    # Generate a random state for CSRF protection
    state = secrets.token_urlsafe(32)
    
    # Store state temporarily
    active_states[state] = True
    
    # Build the authorization URL - INCLUDE THE STATE PARAMETER
    auth_url = (
        f"{settings.KEYCLOAK_SERVER_URL}/realms/{settings.KEYCLOAK_REALM}"
        f"/protocol/openid-connect/auth"
        f"?client_id={settings.KEYCLOAK_CLIENT_ID}"
        f"&response_type=code"
        f"&redirect_uri={urllib.parse.quote(settings.OAUTH_CALLBACK_URL)}"
        f"&scope=openid profile email"
        f"&state={state}"  # This is crucial!
    )
    
    return LoginResponse(auth_url=auth_url, state=state)

@router.get("/login/redirect")
async def login_redirect():
    """Direct redirect to Keycloak (alternative approach)"""
    state = secrets.token_urlsafe(32)
    active_states[state] = True
    
    auth_url = (
        f"{settings.KEYCLOAK_SERVER_URL}/realms/{settings.KEYCLOAK_REALM}"
        f"/protocol/openid-connect/auth"
        f"?client_id={settings.KEYCLOAK_CLIENT_ID}"
        f"&response_type=code"
        f"&redirect_uri={urllib.parse.quote(settings.OAUTH_CALLBACK_URL)}"
        f"&scope=openid profile email"
        f"&state={state}"  # Include state here too
    )
    
    return RedirectResponse(url=auth_url)

@router.post("/callback")
async def auth_callback(token_request: TokenRequest):
    """Handle the callback from Keycloak"""
    # Verify state to prevent CSRF attacks
    if token_request.state not in active_states:
        raise HTTPException(status_code=400, detail="Invalid state parameter")
    
    # Remove used state
    del active_states[token_request.state]
    
    try:
        # Exchange authorization code for tokens
        from keycloak import KeycloakOpenID
        
        keycloak_openid = KeycloakOpenID(
            server_url=settings.KEYCLOAK_SERVER_URL,
            client_id=settings.KEYCLOAK_CLIENT_ID,
            realm_name=settings.KEYCLOAK_REALM,
            client_secret_key=settings.KEYCLOAK_CLIENT_SECRET
        )
        
        # Get token using the authorization code
        token_response = keycloak_openid.token(
            grant_type="authorization_code",
            code=token_request.code,
            redirect_uri=settings.OAUTH_CALLBACK_URL
        )
        
        # Extract user info from token
        access_token = token_response["access_token"]
        user_info = keycloak_openid.userinfo(access_token)
        
        return {
            "access_token": access_token,
            "refresh_token": token_response.get("refresh_token"),
            "user_info": user_info,
            "token_type": "Bearer",
            "expires_in": token_response.get("expires_in")
        }
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Token exchange failed: {str(e)}")

@router.get("/logout")
async def logout(current_user: dict = Depends(get_current_user)):
    """Logout user from Keycloak"""
    logout_url = (
        f"{settings.KEYCLOAK_SERVER_URL}/realms/{settings.KEYCLOAK_REALM}"
        f"/protocol/openid-connect/logout"
        f"?client_id={settings.KEYCLOAK_CLIENT_ID}"
        f"&post_logout_redirect_uri={settings.OAUTH_CALLBACK_URL}"
    )
    
    return {"logout_url": logout_url}

@router.get("/me", response_model=TokenInfo)
async def get_profile(current_user: dict = Depends(get_current_user)):
    """Get current user's profile from token"""
    return TokenInfo(
        user_id=current_user.get("sub"),
        email=current_user.get("email"),
        roles=current_user.get("realm_access", {}).get("roles", []),
        access_token=current_user.get("access_token", "")
    )

@router.get("/admin/check")
async def check_admin(current_user: dict = Depends(get_admin_user)):
    """Check if user has admin role"""
    return {"message": "You have admin access", "user": current_user.get("email")}

@router.post("/verify-token")
async def verify_token_endpoint(credentials: HTTPAuthorizationCredentials):
    """Verify token manually and return payload"""
    token = credentials.credentials
    try:
        payload = verify_token(token)
        return {"valid": True, "payload": payload}
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid token")

@router.get("/test")
async def test_endpoint():
    """Test endpoint to verify router is working"""
    return {"message": "Auth router is working!", "keycloak_url": settings.KEYCLOAK_SERVER_URL}