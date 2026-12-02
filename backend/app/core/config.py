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


_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_SQLITE_URL = f"sqlite:///{(_REPO_ROOT / 'hospai.db').as_posix()}"


class Settings:
    PROJECT_NAME: str = "Restore Rehabilitation HMS"
    VERSION: str = "0.5.0"

    # Environment: 'dev' or 'prod' (also accepts 'development', 'production', 'test')
    APP_ENV: str = (os.getenv("APP_ENV") or "dev").strip().lower()

    # Database URL: Defaults to hospai.db (configurable via DATABASE_URL; restore.db stays untouched archive)
    DATABASE_URL: str = os.getenv("DATABASE_URL") or _DEFAULT_SQLITE_URL

    # Server host and port
    HOST: str = os.getenv("HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PORT", "8000"))

    # Read live so the environment chosen when an app instance is created wins
    # (e.g. cookie Secure flag), not only the value seen at import time.
    @property
    def env(self) -> str:
        val = (os.getenv("APP_ENV") or "dev").strip().lower()
        if val in ("dev", "development"):
            return "dev"
        if val in ("prod", "production"):
            return "prod"
        return val

    @property
    def is_production(self) -> bool:
        return self.env == "prod"

    @property
    def is_development(self) -> bool:
        return self.env == "dev"

    @property
    def is_test(self) -> bool:
        return self.env == "test"

    def sqlite_foreign_keys_enabled(self, db_url: str | None = None) -> bool:
        """Enable SQLite PRAGMA foreign_keys by default for hospai.db and new/test DBs; OFF for restore.db archive."""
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
