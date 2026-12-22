"""FastAPI routes for Phase 5 Scientific Insights, Unified Search & Provenance Explorer."""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.db_models import UserRecord
from app.schemas.insights import (
    InsightsAnalyticsDTO,
    InsightsDashboardDTO,
    ProvenanceGraphDTO,
    UnifiedSearchResponseDTO,
)
from app.services import insights_service

router = APIRouter(prefix="/insights", tags=["Scientific Insights & Search"])


@router.get("/dashboard", response_model=InsightsDashboardDTO)
async def api_insights_dashboard(
    project_id: Optional[str] = Query(None, description="Optional project ID filter"),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return project-scoped counts across Registry, DNA sequences, ELN, Inventory, and Workflows."""
    return await insights_service.get_dashboard(db, current_user.id, project_id=project_id)


@router.get("/analytics", response_model=InsightsAnalyticsDTO)
async def api_insights_analytics(
    project_id: Optional[str] = Query(None, description="Optional project ID filter"),
    days: int = Query(14, ge=7, le=90, description="Activity window in days"),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return experiment, workflow, registry, inventory, and revision analytics from real records."""
    return await insights_service.get_analytics(db, current_user.id, project_id=project_id, days=days)


@router.get("/search", response_model=UnifiedSearchResponseDTO)
async def api_insights_search(
    q: str = Query("", description="Search keyword or record code"),
    project_id: Optional[str] = Query(None, description="Optional project ID filter"),
    types: Optional[List[str]] = Query(None, description="Filter by record_type"),
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Unified authorized search across Registry, Sequences, Samples, Notebook, Protocols, and Workflows."""
    return await insights_service.unified_search(
        db,
        current_user.id,
        query=q,
        project_id=project_id,
        record_types=types,
        status_filter=status,
        limit=limit,
        offset=offset,
    )


@router.get("/provenance/{record_type}/{identifier}", response_model=ProvenanceGraphDTO)
async def api_insights_provenance(
    record_type: str,
    identifier: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Explore recorded provenance relationships rooted at any authorized SynDatax record."""
    return await insights_service.get_provenance_graph(db, current_user.id, record_type, identifier)
