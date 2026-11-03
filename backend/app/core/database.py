"""
Database Connection & Auto-Initialization Layer
Manages SQLAlchemy engine, session maker, and startup database seeding.
"""
from sqlalchemy import create_engine, event, text, select
from sqlalchemy.orm import sessionmaker
from .config import settings
from ..models import Base, Settings as CentreSettings, Bed, User, now
from .security import hasher

def make_engine(url: str | None = None):
    """Creates and configures the SQLAlchemy engine."""
    db_url = url or settings.DATABASE_URL
    if not db_url:
        if settings.is_production:
            raise RuntimeError("DATABASE_URL must be set in production mode.")
        db_url = "sqlite:///./restore.db"
        
    if not db_url.startswith("postgresql") and settings.is_production:
        raise RuntimeError("Production requires PostgreSQL database.")
        
    is_sqlite = db_url.startswith("sqlite")
    engine = create_engine(
        db_url,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False} if is_sqlite else {}
    )
    
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(conn, _):
            cursor = conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
            
    return engine

def factory(engine):
    """Creates a thread-safe sessionmaker factory."""
    return sessionmaker(bind=engine, expire_on_commit=False)

def init_db(engine) -> None:
    """
    Auto-initialization hook (called on FastAPI startup).
    1. Creates all tables if missing.
    2. Seeds default centre settings if missing.
    3. Seeds 20 ward beds (B-01 through B-20) if missing.
    4. Seeds default accounts for smooth initial startup.
    Idempotent: safe to run multiple times without duplicating or corrupting data.
    """
    Base.metadata.create_all(engine)
    session_factory = factory(engine)
    
    with session_factory() as db, db.begin():
        # 1. Initialize Centre Settings
        if not db.get(CentreSettings, 1):
            db.add(CentreSettings(
                id=1,
                data={
                    "name": "Restore Physiotherapy & Rehab",
                    "address": "Configure centre address",
                    "phone": "Configure contact number",
                    "bedType": "Inpatient beds",
                    "bedPolicyConfirmed": True
                }
            ))

        # 2. Initialize 20 Inpatient Ward Beds
        for i in range(1, 21):
            bed_id = f"B-{i:02d}"
            if not db.get(Bed, bed_id):
                db.add(Bed(
                    id=bed_id,
                    room="Rehab ward A" if i <= 10 else "Rehab ward B",
                    status="Ready"
                ))

        # 3. Seed Default Admin User if no users exist
        has_user = db.scalar(select(User.id).limit(1))
        if not has_user:
            default_admin = User(
                id="admin",
                username="admin",
                name="System Administrator",
                role="admin",
                password_hash=hasher.hash("Admin@123456"),
                active=True,
                must_change_password=False
            )
            db.add(default_admin)

