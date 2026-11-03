"""
Database Module Proxy (Backward Compatibility)
Re-exports database engine and session factory from app.core.database.
"""
from .core.database import make_engine, factory, init_db

__all__ = ["make_engine", "factory", "init_db"]
