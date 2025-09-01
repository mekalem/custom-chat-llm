from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql://user:password@localhost/chatbot_platform"
    
    # Keycloak
    KEYCLOAK_SERVER_URL: str = "http://localhost:8080"
    KEYCLOAK_CLIENT_ID: str = "chatbot-platform"
    KEYCLOAK_CLIENT_SECRET: str = "your-client-secret"
    KEYCLOAK_REALM: str = "chatbot-realm"
    # OAUTH_CALLBACK_URL : str = "https://lab-omnibox.tools.support/auth/oauth/keycloak/callback"

    OAUTH_CALLBACK_URL: str = "http://localhost:3001/auth/callback" 

    # Security
    SECRET_KEY: str = "your-secret-key-change-this"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # CORS
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:3001"]
    
    # OpenAI
    OPENAI_API_KEY: str = "your-openai-api-key"

    OPENAI_API_VERSION: str = "your-openai-api-version"

    OPENAI_AZURE_ENDPOINT : str = "your-openai-azure-endpoint"


    OLLAMA_HOST: str = "your-ollama-host-url"

    
    # Redis
    REDIS_URL: str = "redis://localhost:6379"
    
    # File Upload
    MAX_FILE_SIZE: int = 50 * 1024 * 1024  # 50MB
    UPLOAD_DIR: str = "uploads"
    
    class Config:
        env_file = ".env"

settings = Settings()

# from pydantic_settings import BaseSettings
# from pydantic import Field
# from typing import List

# class Settings(BaseSettings):
#     DATABASE_URL: str = Field(..., env="DATABASE_URL")
#     KEYCLOAK_SERVER_URL: str = Field(..., env="KEYCLOAK_SERVER_URL")
#     KEYCLOAK_CLIENT_ID: str = Field(..., env="KEYCLOAK_CLIENT_ID")
#     KEYCLOAK_CLIENT_SECRET: str = Field(..., env="KEYCLOAK_CLIENT_SECRET")
#     KEYCLOAK_REALM: str = Field(..., env="KEYCLOAK_REALM")
#     SECRET_KEY: str = Field(..., env="SECRET_KEY")
#     ALGORITHM: str = Field(default="HS256", env="ALGORITHM")
#     ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, env="ACCESS_TOKEN_EXPIRE_MINUTES")
#     ALLOWED_ORIGINS: List[str] = Field(default_factory=list, env="ALLOWED_ORIGINS")
#     OPENAI_API_KEY: str = Field(..., env="OPENAI_API_KEY")
#     REDIS_URL: str = Field(..., env="REDIS_URL")
#     MAX_FILE_SIZE: int = Field(default=52428800, env="MAX_FILE_SIZE")  # 50MB
#     UPLOAD_DIR: str = Field(default="uploads", env="UPLOAD_DIR")

#     class Config:
#         env_file = ".env"

# settings = Settings()
