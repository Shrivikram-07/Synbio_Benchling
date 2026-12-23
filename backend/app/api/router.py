from fastapi import APIRouter
from app.api.sequences import router as sequences_router
from app.api.features import router as features_router
from app.api.files import router as files_router
from app.api.ncbi import router as ncbi_router
from app.api.restriction import router as restriction_router
from app.api.primers import router as primers_router, plasmid_primers_router
from app.api.assembly import router as assembly_router
from app.api.registry import router as registry_router
from app.api.projects import router as projects_router
from app.api.auth import router as auth_router
from app.api.protocols import router as protocols_router
from app.api.notebook import router as notebook_router
from app.api.inventory import router as inventory_router
from app.api.workflows import router as workflows_router
from app.api.insights import router as insights_router
from app.api.ai import router as ai_router
from app.api.feedback import admin_router as admin_feedback_router
from app.api.feedback import router as feedback_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(sequences_router)
api_router.include_router(features_router)
api_router.include_router(files_router)
api_router.include_router(ncbi_router)
api_router.include_router(restriction_router)
api_router.include_router(primers_router)
api_router.include_router(plasmid_primers_router)
api_router.include_router(assembly_router)
api_router.include_router(registry_router)
api_router.include_router(projects_router)
api_router.include_router(protocols_router)
api_router.include_router(notebook_router)
api_router.include_router(inventory_router)
api_router.include_router(workflows_router)
api_router.include_router(insights_router)
api_router.include_router(ai_router)
api_router.include_router(feedback_router)
api_router.include_router(admin_feedback_router)
