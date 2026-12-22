import re
from fastapi import APIRouter, HTTPException, UploadFile, File, Response, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.core.security import get_current_user, require_project_access, require_sequence_access
from app.database import get_db
from app.models.db_models import UserRecord
from app.services.genbank_service import GenBankService
from app.services.db_service import DbService
from app.models.sequence import PlasmidDocumentDTO

router = APIRouter(prefix="/files", tags=["File Import & Export"])


def _safe_filename(name: str, ext: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "sequence").strip())
    cleaned = re.sub(r"\.{2,}", "_", cleaned).strip("._")
    cleaned = cleaned[:80] or "sequence"
    return f"{cleaned}.{ext}"

class RawContentImportRequest(BaseModel):
    content: str
    format: str = "genbank"  # "genbank" or "fasta"

@router.post("/import/text", response_model=PlasmidDocumentDTO)
async def import_text(
    req: RawContentImportRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Imports raw GenBank or FASTA text string and saves into database."""
    await require_project_access(db, current_user.id, "default_project", min_role="researcher")
    if len(req.content.encode("utf-8")) > settings.ELN_MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Imported sequence text exceeds maximum allowed size.")
    try:
        if req.format.lower() in ["genbank", "gb", "gbk"]:
            doc = GenBankService.parse_genbank(req.content)
        else:
            doc = GenBankService.parse_fasta(req.content)
        return await DbService.save_plasmid(db, doc)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse sequence file: {str(e)}")

@router.post("/import/file", response_model=PlasmidDocumentDTO)
async def import_file(
    file: UploadFile = File(...),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Uploads, parses a .gb, .gbk, .fa, or .fasta file, and persists to database."""
    await require_project_access(db, current_user.id, "default_project", min_role="researcher")
    content_bytes = await file.read(settings.ELN_MAX_UPLOAD_BYTES + 1)
    if len(content_bytes) > settings.ELN_MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds maximum allowed size.")
    content_str = content_bytes.decode("utf-8", errors="replace")
    filename = (file.filename or "").lower()

    try:
        if filename.endswith(".fa") or filename.endswith(".fasta"):
            doc = GenBankService.parse_fasta(content_str)
        else:
            doc = GenBankService.parse_genbank(content_str)
        
        if file.filename:
            base = file.filename.rsplit(".", 1)[0]
            if doc.name in ["Unnamed_Plasmid", "PLASMID", ""]:
                doc.name = base

        return await DbService.save_plasmid(db, doc)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"File import error: {str(e)}")

@router.get("/export/genbank/{plasmid_id}")
async def export_genbank(
    plasmid_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Exports plasmid from database as standard GenBank (.gb) format."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    try:
        gb_text = GenBankService.export_genbank(doc)
        return Response(
            content=gb_text,
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(doc.name, "gb")}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"GenBank export failed: {str(e)}")

@router.get("/export/fasta/{plasmid_id}")
async def export_fasta(
    plasmid_id: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Exports plasmid from database as standard FASTA (.fasta) format."""
    await require_sequence_access(db, current_user.id, plasmid_id, min_role="viewer")
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    try:
        fasta_text = GenBankService.export_fasta(doc)
        return Response(
            content=fasta_text,
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{_safe_filename(doc.name, "fasta")}"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"FASTA export failed: {str(e)}")
