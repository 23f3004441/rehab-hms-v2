"""
Single-Command Backend Runner
Starts Uvicorn server with auto-reload. 
Tables and default centre data will automatically initialize on startup.

Usage:
    python run.py
"""
import sys
import uvicorn
from app.core.config import settings

if __name__ == "__main__":
    print("\n" + "=" * 60)
    print(f"🚀 Starting {settings.PROJECT_NAME} v{settings.VERSION}")
    print(f"📡 Environment : {settings.APP_ENV.upper()}")
    print(f"🔗 API URL     : http://{settings.HOST}:{settings.PORT}")
    print(f"📚 Docs URL    : http://{settings.HOST}:{settings.PORT}/api/docs")
    print(f"💾 Database    : {settings.DATABASE_URL or 'Default SQLite'}")
    print("=" * 60 + "\n")

    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=not settings.is_production,
    )

