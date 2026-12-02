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
    
    # Database URL: Standardized permanently on persistent SQLite storage
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", 
        "sqlite:///c:/Users/vanga/Downloads/Rehab-HMS/restore.db"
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

    def sqlite_foreign_keys_enabled(self, db_url: str | None = None) -> bool:
        """Enable SQLite PRAGMA foreign_keys by default for new/test DBs, OFF for existing restore.db until P11."""
        raw = os.getenv("SQLITE_FOREIGN_KEYS", "").strip().lower()
        if raw in ("1", "true", "yes", "on"):
            return True
        if raw in ("0", "false", "no", "off"):
            return False
        target = (db_url or self.DATABASE_URL or "").strip()
        if not target.startswith("sqlite"):
            return True
        path_part = target.split(":///", 1)[1] if ":///" in target else target.replace("sqlite://", "", 1)
        path_part = path_part.split("?", 1)[0]
        if path_part and path_part != ":memory:":
            if Path(path_part).name.lower() == "restore.db":
                return False
        return True

settings = Settings()

