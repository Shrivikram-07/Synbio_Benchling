# SynDatax Deployment, PostgreSQL Verification & Backup Guide

## 1. Local Docker Compose Deployment (PostgreSQL 16 + FastAPI + Nginx/React)

1. Copy `.env.example` to `.env` and fill in strong values:
   - `POSTGRES_PASSWORD`
   - `JWT_SECRET` (at least 32 random chars: `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
   - `CORS_ORIGINS` (comma-separated allowed origins)
2. Start the stack:
   ```bash
   docker compose -f docker-compose.postgres.yml up --build -d
   ```
3. Verify health and database readiness:
   ```bash
   curl http://localhost:8080/health
   curl http://localhost:8080/ready
   ```

## 2. Running Repeatable PostgreSQL Verification

With a clean test PostgreSQL database running:

```bash
export DATABASE_URL="postgresql+asyncpg://syndatax:YOUR_PASSWORD@127.0.0.1:5432/syndatax_test"
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python backend/scripts/verify_postgres.py
```

This checks Alembic `0001 -> 0005 -> downgrade 0004 -> downgrade base -> upgrade 0005`, verifies JSONB column types (`information_schema.columns`), and verifies foreign-key constraint counts.

## 3. Backup & Restore

### PostgreSQL
```bash
# Backup
docker compose -f docker-compose.postgres.yml exec -T postgres \
  pg_dump -U syndatax -Fc syndatax > syndatax_$(date +%Y%m%d_%H%M%S).dump

# Restore (into empty target database)
docker compose -f docker-compose.postgres.yml exec -T postgres \
  pg_restore -U syndatax -d syndatax --clean --if-exists < syndatax_backup.dump
```

### ELN Attachment Volume
```bash
docker run --rm -v syndatax_syndatax_uploads:/data -v $(pwd):/backup alpine \
  tar czf /backup/syndatax_uploads_$(date +%Y%m%d).tar.gz -C /data .
```

### SQLite (Local Development Only)
```powershell
Copy-Item D:\SYNDATAX\backend\syndatax.db D:\SYNDATAX\backend\syndatax.backup.db
```

## 4. Security & Operations Checklist
- Never commit `.env`, `syndatax.db`, uploaded attachments, or API keys.
- Run behind HTTPS/TLS termination (reverse proxy or managed load balancer).
- Set `ALLOW_SELF_REGISTER_DEFAULT_PROJECT=false` in multi-team production deployments.
- Replace max+1 human-readable code generators (`PLS-*`, `SMP-*`, `NB-*`, `WFR-*`) with PostgreSQL `SEQUENCE` objects before scaling beyond a single backend worker.
- Keep `AI_API_KEY` server-side only; when omitted, SynDatax operates in grounded `retrieval_only` mode.
