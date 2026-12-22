import urllib.request
import urllib.parse
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.security import get_current_user, require_project_access
from app.database import get_db
from app.models.db_models import UserRecord
from app.services.genbank_service import GenBankService
from app.services.db_service import DbService
from app.models.sequence import PlasmidDocumentDTO

router = APIRouter(prefix="/ncbi", tags=["NCBI On-Demand Accession Fetcher"])

class NcbiFetchRequest(BaseModel):
    accession: str

@router.post("/fetch", response_model=PlasmidDocumentDTO)
async def fetch_ncbi_accession(
    req: NcbiFetchRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    On-Demand NCBI GenBank E-utilities Fetcher.
    Retrieves record by accession, parses with Biopython, persists to PostgreSQL/SQLite,
    and caches in the external_references table.
    """
    await require_project_access(db, current_user.id, "default_project", min_role="researcher")
    accession = req.accession.strip()
    if not accession:
        raise HTTPException(status_code=400, detail="Accession number cannot be empty.")

    # Check if already present in our database
    existing = await DbService.get_plasmid(db, accession)
    if existing:
        return existing

    # Query official NCBI E-utilities API
    # https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=nuccore&id=ACCESSION&rettype=gb&retmode=text
    base_url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
    params = {
        "db": "nuccore",
        "id": accession,
        "rettype": "gb",
        "retmode": "text",
        "tool": "SynDatax-DNA-Studio",
        "email": "dev@syndatax.bio"
    }
    url = f"{base_url}?{urllib.parse.urlencode(params)}"

    try:
        req_headers = {"User-Agent": "SynDatax-Molecular-Bio/1.0 (dev@syndatax.bio)"}
        request = urllib.request.Request(url, headers=req_headers)
        with urllib.request.urlopen(request, timeout=12) as response:
            gb_content = response.read().decode("utf-8", errors="replace")

        if not gb_content or "Nothing has been found" in gb_content or "Error" in gb_content[:40]:
            raise HTTPException(status_code=404, detail=f"NCBI did not find a record for accession '{accession}'.")

        # Parse with Biopython
        doc = GenBankService.parse_genbank(gb_content)
        # Retain original accession as ID
        doc.id = accession
        if doc.name in ["Unnamed_Plasmid", "PLASMID", ""]:
            doc.name = accession

        # Persist to database tables
        saved = await DbService.save_plasmid(db, doc, source_format="NCBI GenBank On-Demand")
        
        # Cache in external_references table
        await DbService.save_external_reference(db, accession, {
            "name": doc.name,
            "length": doc.length,
            "topology": doc.topology,
            "feature_count": len(doc.features)
        })

        return saved
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach NCBI E-utilities API ({str(e)}). Please verify internet connection or upload a local GenBank file."
        )

@router.get("/fetch/{accession}", response_model=PlasmidDocumentDTO)
async def fetch_ncbi_accession_get(
    accession: str,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """GET variant of on-demand NCBI accession fetch."""
    return await fetch_ncbi_accession(NcbiFetchRequest(accession=accession), current_user=current_user, db=db)
