"""
Database Connection & Auto-Initialization Layer
Manages SQLAlchemy engine, session maker, and startup database seeding.
"""
from datetime import date, timedelta
from sqlalchemy import create_engine, event, text, select
from sqlalchemy.orm import sessionmaker
from .config import settings
from ..models import Base, Settings as CentreSettings, Bed, User, InventoryItem, Exercise, now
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
    5. Seeds default inventory items if missing.
    Idempotent: safe to run multiple times without duplicating or corrupting data.
    """
    Base.metadata.create_all(engine)

    # For SQLite environments, ensure any newly added optional columns on existing tables are present
    if engine.dialect.name == "sqlite":
        with engine.connect() as conn:
            for table in Base.metadata.sorted_tables:
                existing_cols = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table.name})").fetchall()}
                for col in table.columns:
                    if col.name not in existing_cols:
                        type_str = col.type.compile(engine.dialect)
                        conn.exec_driver_sql(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {type_str}")
            conn.commit()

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
                password_hash=hasher.hash("admin123"),
                active=True,
                must_change_password=False
            )
            db.add(default_admin)

        # 4. Seed Default Inventory Items if missing
        has_items = db.scalar(select(InventoryItem.id).limit(1))
        if not has_items:
            today_d = date.today()
            items = [
                InventoryItem(
                    id="itm-0001",
                    name="Ultrasound Gel (5L Canister)",
                    category="Consumable",
                    serial_number="UG-2026-A",
                    quantity=3,
                    reorder_level=5,
                    unit_cost=120000,
                    supplier="MedSupply Direct",
                    last_service=None,
                    next_service_due=None,
                    status="Low stock",
                    data={"item_id": "ITM-0001"}
                ),
                InventoryItem(
                    id="itm-0002",
                    name="Resistance Bands (Colour Pack)",
                    category="Consumable",
                    serial_number="RB-500",
                    quantity=18,
                    reorder_level=6,
                    unit_cost=45000,
                    supplier="TheraBand India",
                    last_service=None,
                    next_service_due=None,
                    status="In stock",
                    data={"item_id": "ITM-0002"}
                ),
                InventoryItem(
                    id="itm-0003",
                    name="Interferential Therapy (IFT) Unit",
                    category="Equipment",
                    serial_number="IFT-SN-9981",
                    quantity=3,
                    reorder_level=1,
                    unit_cost=6500000,
                    supplier="ElectroMed Technologies",
                    last_service=(today_d - timedelta(days=175)).isoformat(),
                    next_service_due=(today_d + timedelta(days=5)).isoformat(),
                    status="Service due",
                    data={"item_id": "ITM-0003"}
                ),
                InventoryItem(
                    id="itm-0004",
                    name="Traction Table (Cervical / Lumbar)",
                    category="Equipment",
                    serial_number="TRX-4420",
                    quantity=2,
                    reorder_level=1,
                    unit_cost=12500000,
                    supplier="PhysioCare Global",
                    last_service=(today_d - timedelta(days=60)).isoformat(),
                    next_service_due=(today_d + timedelta(days=120)).isoformat(),
                    status="In stock",
                    data={"item_id": "ITM-0004"}
                )
            ]
            db.add_all(items)
        # 6. Seed Default Exercises if empty
        has_exercises = db.scalar(select(Exercise.id).limit(1))
        if not has_exercises:
            exercises = [
                Exercise(
                    id="ex-0001",
                    name="McKenzie Lumbar Extension in Prone",
                    body_area="Lumbar Spine",
                    instructions="Lie prone on elbows or hands. Gently press upper torso upward while keeping pelvis flat on the mat. Hold for 3 seconds and lower down.",
                    media_url=None,
                    default_sets=3,
                    default_reps="10 reps",
                    data={"difficulty": "Gentle", "tags": ["Extension", "Disc", "Lumbar"]}
                ),
                Exercise(
                    id="ex-0002",
                    name="Supine Bridging with Core Bracing",
                    body_area="Core & Hip",
                    instructions="Lie supine with knees bent at 90 degrees. Engage deep abdominal core and lift hips until thighs align with torso. Hold 5 seconds.",
                    media_url=None,
                    default_sets=3,
                    default_reps="12 reps",
                    data={"difficulty": "Moderate", "tags": ["Glutes", "Core", "Pelvic"]}
                ),
                Exercise(
                    id="ex-0003",
                    name="Scapular Retraction with Resistance Band",
                    body_area="Shoulder & Upper Back",
                    instructions="Hold band at chest level with elbows slightly bent. Pull hands apart by squeezing shoulder blades together without shrugging.",
                    media_url=None,
                    default_sets=3,
                    default_reps="15 reps",
                    data={"difficulty": "Moderate", "tags": ["Postural", "Scapula", "Rotator Cuff"]}
                ),
                Exercise(
                    id="ex-0004",
                    name="Wall Squat with Swiss Ball Support",
                    body_area="Knee & Quadriceps",
                    instructions="Place Swiss ball between lower back and wall. Slowly descend into squat until knees reach 60-90 degrees flexion. Hold 3 seconds and stand.",
                    media_url=None,
                    default_sets=3,
                    default_reps="10 reps",
                    data={"difficulty": "Progressive", "tags": ["Quadriceps", "Balance", "Knee"]}
                ),
                Exercise(
                    id="ex-0005",
                    name="Cervical Retraction (Chin Tucks)",
                    body_area="Cervical Spine",
                    instructions="Sit upright with neutral spine. Gently draw chin straight backward without tilting head down. Feel stretch at base of neck. Hold 5 seconds.",
                    media_url=None,
                    default_sets=3,
                    default_reps="10 reps",
                    data={"difficulty": "Gentle", "tags": ["Neck", "Cervical", "Headache"]}
                ),
                Exercise(
                    id="ex-0006",
                    name="Standing Eccentric Calf Raises",
                    body_area="Ankle & Calf",
                    instructions="Stand on edge of step with heels hanging off. Push up onto toes on both feet, then slowly lower heels below step level over 4 seconds.",
                    media_url=None,
                    default_sets=3,
                    default_reps="15 reps",
                    data={"difficulty": "Moderate", "tags": ["Achilles", "Ankle", "Gait"]}
                )
            ]
            db.add_all(exercises)

        # 7. Sync existing staff Users into unified HrmsEmployee directory
        from ..hrms_services import sync_users_to_hrms_employees
        sync_users_to_hrms_employees(db)

