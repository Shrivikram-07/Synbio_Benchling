# SynDatax DNA Engineering Suite

A high-functionality, molecular biology desktop application inspired by SnapGene.

## Architecture

- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Zustand, D3.js / SVG
- **Backend**: Python 3.10+, FastAPI, Biopython, Primer3-py, pydna, SQLAlchemy
- **Database**: PostgreSQL (configured via `DATABASE_URL`) with seamless SQLite development fallback
- **File Formats**: Full native support for GenBank (`.gb`, `.gbk`) and FASTA (`.fa`, `.fasta`) import and export

---

## Quick Start

### 1. Start the Backend API Server
```powershell
# In PowerShell:
Set-Location backend
.\venv\Scripts\python -m uvicorn app.main:app --port 8000 --reload
```
The FastAPI documentation will be available at: `http://localhost:8000/docs`

### 2. Start the Frontend Application
```powershell
# In a second terminal:
Set-Location frontend
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Running Automated Tests

```powershell
Set-Location backend
.\venv\Scripts\python tests/test_api_endpoints.py
.\venv\Scripts\python -c "import sys; sys.path.insert(0, '.'); import tests.test_sequence_service as t1; import tests.test_genbank_service as t2; t1.test_sequence_stats(); t1.test_reverse_complement(); t1.test_complement(); t1.test_insert_sequence_shifts_features(); t1.test_insert_sequence_inside_feature_expands(); t1.test_delete_sequence_adjusts_features(); t1.test_search_sequence_with_iupac_and_circular(); t2.test_parse_and_export_genbank(); t2.test_reference_plasmids(); print('ALL 9 TESTS PASSED!')"
```

Frontend build check:
```powershell
Set-Location frontend
npm run build
```
