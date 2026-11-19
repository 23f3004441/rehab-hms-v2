"""
Application Configuration
Centralizes environment variables and application constants.
"""
from pathlib import Path
import os
try:
    from dotenv import load_dotenv
    # Automatically load .env from project root
    env_file = Path(__file__).resolve().parents[3] / ".env"
    if env_file.exists():
        load_dotenv(env_file)
    else:
        load_dotenv()
except ImportError:
    pass


class Settings:
    PROJECT_NAME: str = "Restore Rehabilitation HMS"
    VERSION: str = "0.5.0"
    
    # Environment: 'development', 'test', 'production'
    APP_ENV: str = os.getenv("APP_ENV", "development").lower()
    
    # Database URL: Standardized strictly on PostgreSQL 16
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", 
        "postgresql+psycopg://restore:7f151e640b9b2c2b790e233fbd5c3505@127.0.0.1:5435/restore"
    )
    
    # Server host and port
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8000"))

    # Read live so the environment chosen when an app instance is created wins
    # (e.g. cookie Secure flag), not only the value seen at import time.
    @property
    def env(self) -> str:
        return os.getenv("APP_ENV", "development").lower()

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def is_development(self) -> bool:
        return self.env == "development"

    @property
    def is_test(self) -> bool:
        return self.env == "test"

settings = Settings()

