from fastapi import APIRouter, HTTPException, UploadFile, File, Response, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.services.genbank_service import GenBankService
from app.services.db_service import DbService
from app.models.sequence import PlasmidDocumentDTO

router = APIRouter(prefix="/files", tags=["File Import & Export"])

class RawContentImportRequest(BaseModel):
    content: str
    format: str = "genbank"  # "genbank" or "fasta"

@router.post("/import/text", response_model=PlasmidDocumentDTO)
async def import_text(req: RawContentImportRequest, db: AsyncSession = Depends(get_db)):
    """Imports raw GenBank or FASTA text string and saves into database."""
    try:
        if req.format.lower() in ["genbank", "gb", "gbk"]:
            doc = GenBankService.parse_genbank(req.content)
        else:
            doc = GenBankService.parse_fasta(req.content)
        return await DbService.save_plasmid(db, doc)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse sequence file: {str(e)}")

@router.post("/import/file", response_model=PlasmidDocumentDTO)
async def import_file(file: UploadFile = File(...), db: AsyncSession = Depends(get_db)):
    """Uploads, parses a .gb, .gbk, .fa, or .fasta file, and persists to database."""
    content_bytes = await file.read()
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
async def export_genbank(plasmid_id: str, db: AsyncSession = Depends(get_db)):
    """Exports plasmid from database as standard GenBank (.gb) format."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    try:
        gb_text = GenBankService.export_genbank(doc)
        return Response(
            content=gb_text,
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{doc.name}.gb"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"GenBank export failed: {str(e)}")

@router.get("/export/fasta/{plasmid_id}")
async def export_fasta(plasmid_id: str, db: AsyncSession = Depends(get_db)):
    """Exports plasmid from database as standard FASTA (.fasta) format."""
    doc = await DbService.get_plasmid(db, plasmid_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Plasmid not found.")
    try:
        fasta_text = GenBankService.export_fasta(doc)
        return Response(
            content=fasta_text,
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{doc.name}.fasta"'}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"FASTA export failed: {str(e)}")
