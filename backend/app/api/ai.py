"""FastAPI routes for Phase 5 Grounded Scientific AI Assistant."""
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.db_models import UserRecord
from app.schemas.ai import AiAskRequest, AiAskResponse, AiStatusDTO
from app.services.ai.assistant import ask_assistant
from app.services.ai.provider import get_ai_status

router = APIRouter(prefix="/ai", tags=["Grounded Scientific AI"])


@router.get("/status", response_model=AiStatusDTO)
async def api_ai_status(
    current_user: UserRecord = Depends(get_current_user),
):
    """Return whether an optional external LLM provider is configured."""
    return get_ai_status()


@router.post("/ask", response_model=AiAskResponse)
async def api_ai_ask(
    req: AiAskRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Answer a scientific data question grounded strictly in authorized SynDatax records."""
    return await ask_assistant(
        db=db,
        user_id=current_user.id,
        question=req.question,
        project_id=req.project_id,
        max_records=req.max_records,
    )
