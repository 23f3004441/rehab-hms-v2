"""
Application Configuration
Centralizes environment variables and application constants.
"""
import os
from typing import List

class Settings:
    PROJECT_NAME: str = "Restore Rehabilitation HMS"
    VERSION: str = "0.5.0"
    
    # Environment: 'development', 'test', 'production'
    APP_ENV: str = os.getenv("APP_ENV", "development").lower()
    
    # Database URL
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", 
        "sqlite:///./restore.db" if APP_ENV != "production" else ""
    )
    
    # JWT Authentication
    JWT_SECRET: str = os.getenv("JWT_SECRET", "dev-secret-key-please-change-in-production-1234567890")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_SECONDS: int = 8 * 3600  # 8 hours
    
    # CORS Origins for frontend clients
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    
    # Server host and port
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8000"))

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"

    @property
    def is_test(self) -> bool:
        return self.APP_ENV == "test"

settings = Settings()

