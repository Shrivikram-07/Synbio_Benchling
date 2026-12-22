from fastapi import APIRouter
from app.api.sequences import router as sequences_router
from app.api.features import router as features_router
from app.api.files import router as files_router
from app.api.ncbi import router as ncbi_router
from app.api.restriction import router as restriction_router
from app.api.primers import router as primers_router, plasmid_primers_router
from app.api.assembly import router as assembly_router

api_router = APIRouter()
api_router.include_router(sequences_router)
api_router.include_router(features_router)
api_router.include_router(files_router)
api_router.include_router(ncbi_router)
api_router.include_router(restriction_router)
api_router.include_router(primers_router)
api_router.include_router(plasmid_primers_router)
api_router.include_router(assembly_router)
