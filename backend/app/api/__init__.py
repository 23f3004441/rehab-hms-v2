"""
Central API Router Registry
Assembles all domain routers under the /api prefix.
"""
from fastapi import APIRouter
from .routes.health import router as health_router
from .routes.auth import router as auth_router
from .routes.state import router as state_router
from .routes.actions import router as actions_router
from .routes.audit import router as audit_router
from .routes.document_ai import router as document_ai_router
from .routes.patient_qr import router as patient_qr_router
from .routes.outcomes import router as outcomes_router
from .routes.whatsapp import router as whatsapp_router
from .routes.storage import router as storage_router
from .routes.paginated import router as paginated_router
from .routes.backup import router as backup_router

api_router = APIRouter(prefix="/api")
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(state_router)
api_router.include_router(actions_router)
api_router.include_router(audit_router)
api_router.include_router(document_ai_router)
api_router.include_router(patient_qr_router)
api_router.include_router(outcomes_router)
api_router.include_router(whatsapp_router)
api_router.include_router(storage_router)
api_router.include_router(paginated_router)
api_router.include_router(backup_router)

