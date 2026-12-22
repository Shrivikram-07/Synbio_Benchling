"""
Comprehensive automated tests for Phase 2:
- Auth (PBKDF2 + HS256 JWT), unauthenticated/invalid token rejection, RBAC & project scoping
- Protocols CRUD, versioning, duplication, archiving, historical snapshot preservation
- Notebook entries CRUD, lifecycle status transitions, optimistic concurrency (409)
- Entry immutable revision history & restore-as-new-revision
- Scientific provenance: pinning exact sequence revision even after canonical sequence edits
- Structured experiment results & delete lifecycle guards
- Secure attachments: upload, magic-byte check, extension block, path traversal guard, auth download
- Registry -> Notebook cross-module related records integration

Uses an isolated temporary SQLite database and temporary upload directory.
"""
import asyncio
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.router import api_router
from app.config import settings
from app.database import Base, get_db
from app.models.db_models import ProjectMemberRecord, ProjectRecord
from app.models.sequence import PlasmidDocumentDTO
from app.schemas.registry import RegistryEntityCreate
from app.services.db_service import DbService
from app.services.reference_data import PUC19_SEQ
from app.services.registry_service import RegistryService
from app.services.sequence_service import SequenceService

VALID_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"


def _make_env():
    tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_db.close()
    tmp_uploads = tempfile.mkdtemp(prefix="syndatax_eln_test_")
    url = f"sqlite+aiosqlite:///{tmp_db.name.replace(os.sep, '/')}"
    engine = create_async_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    return tmp_db.name, tmp_uploads, engine, session_factory


class TestNotebookPhase2(unittest.TestCase):
    def setUp(self):
        self.db_path, self.upload_dir, self.engine, self.session_factory = _make_env()
        self.orig_upload_dir = settings.ELN_UPLOAD_DIR
        self.orig_max_bytes = settings.ELN_MAX_UPLOAD_BYTES
        settings.ELN_UPLOAD_DIR = self.upload_dir
        settings.ELN_MAX_UPLOAD_BYTES = 1024 * 1024  # 1 MB for tests

        async def _setup():
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with self.session_factory() as db:
                await DbService.ensure_default_project(db)
                dto = PlasmidDocumentDTO(
                    id="pUC19",
                    name="pUC19",
                    description="Reference vector",
                    topology="circular",
                    sequence=PUC19_SEQ,
                    length=len(PUC19_SEQ),
                    features=[],
                    stats=SequenceService.calculate_stats(PUC19_SEQ, "circular"),
                )
                await DbService.save_plasmid(db, dto, source_format="NCBI GenBank Reference")
                await RegistryService.create_entity(
                    db,
                    RegistryEntityCreate(
                        name="pUC19 Master",
                        entity_type="plasmid",
                        sequence_id="pUC19",
                        status="registered",
                    ),
                )
                # Create a second isolated project that default users do NOT belong to
                db.add(
                    ProjectRecord(
                        id="private_proj",
                        organization_id="default_org",
                        name="Private Lab Project",
                        owner_id="someone_else",
                    )
                )
                await db.commit()

        asyncio.run(_setup())

        self.app = FastAPI()
        self.app.include_router(api_router, prefix="/api")

        async def _override_db():
            async with self.session_factory() as session:
                yield session

        self.app.dependency_overrides[get_db] = _override_db
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        settings.ELN_UPLOAD_DIR = self.orig_upload_dir
        settings.ELN_MAX_UPLOAD_BYTES = self.orig_max_bytes
        asyncio.run(self.engine.dispose())
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except OSError:
                pass
        shutil.rmtree(self.upload_dir, ignore_errors=True)

    def _register_and_auth(self, email: str, name: str, password: str = "StrongPass123!"):
        r = self.client.post(
            "/api/auth/register",
            json={"email": email, "display_name": name, "password": password},
        )
        self.assertEqual(r.status_code, 201, r.text)
        data = r.json()
        return data["user"], {"Authorization": f"Bearer {data['access_token']}"}

    def test_auth_and_project_rbac(self):
        # Unauthenticated requests must be rejected
        self.assertEqual(self.client.get("/api/notebook/entries").status_code, 401)
        self.assertEqual(self.client.get("/api/notebook/protocols").status_code, 401)
        # Invalid token must be rejected
        self.assertEqual(
            self.client.get("/api/notebook/entries", headers={"Authorization": "Bearer forged.jwt.token"}).status_code,
            401,
        )

        user, headers = self._register_and_auth("alice@lab.test", "Dr. Alice")

        # Confirm /me works
        me = self.client.get("/api/auth/me", headers=headers)
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["id"], user["id"])

        # Cannot access or create entry in private project
        self.assertEqual(
            self.client.get("/api/notebook/entries", params={"project_id": "private_proj"}, headers=headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/notebook/entries",
                json={"project_id": "private_proj", "title": "Unauthorized"},
                headers=headers,
            ).status_code,
            403,
        )

        # Forged author_id in request body is ignored; server uses authenticated user.id
        created = self.client.post(
            "/api/notebook/entries",
            json={"project_id": "default_project", "title": "My Real Entry", "author_id": "forged_admin"},
            headers=headers,
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["author_id"], user["id"])
        entry_id = created.json()["entry_code"]

        # Downgrade a second user to viewer and confirm read-only enforcement
        viewer, v_headers = self._register_and_auth("viewer@lab.test", "Viewer Bob")

        async def _make_viewer():
            async with self.session_factory() as db:
                from sqlalchemy import select
                mem = (
                    await db.execute(
                        select(ProjectMemberRecord).where(
                            ProjectMemberRecord.project_id == "default_project",
                            ProjectMemberRecord.user_id == viewer["id"],
                        )
                    )
                ).scalar_one()
                mem.role = "viewer"
                await db.commit()

        asyncio.run(_make_viewer())
        self.assertEqual(self.client.get(f"/api/notebook/entries/{entry_id}", headers=v_headers).status_code, 200)
        self.assertEqual(
            self.client.put(f"/api/notebook/entries/{entry_id}", json={"title": "Hacked"}, headers=v_headers).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/notebook/entries",
                json={"project_id": "default_project", "title": "Viewer Write"},
                headers=v_headers,
            ).status_code,
            403,
        )

    def test_protocol_versioning_and_historical_preservation(self):
        _, headers = self._register_and_auth("proto@lab.test", "Dr. Proto")

        # Create protocol v1
        p1 = self.client.post(
            "/api/notebook/protocols",
            json={
                "name": "PCR Validation Protocol",
                "category": "PCR",
                "project_id": "default_project",
                "status": "active",
                "content": {"steps": ["Denature 95C 30s", "Anneal 60C 30s"]},
            },
            headers=headers,
        )
        self.assertEqual(p1.status_code, 201, p1.text)
        p_code = p1.json()["protocol_code"]
        self.assertEqual(p1.json()["version_number"], 1)

        # Create notebook entry executing protocol v1
        entry = self.client.post(
            "/api/notebook/entries",
            json={
                "project_id": "default_project",
                "title": "PCR Run 1",
                "entry_type": "protocol_execution",
                "protocol_id": p_code,
            },
            headers=headers,
        )
        self.assertEqual(entry.status_code, 201, entry.text)
        e_code = entry.json()["entry_code"]
        self.assertEqual(entry.json()["protocol"]["version_used"], 1)

        # Update protocol to v2
        p2 = self.client.put(
            f"/api/notebook/protocols/{p_code}",
            json={"content": {"steps": ["Denature 98C 10s", "Anneal 62C 20s"]}, "change_description": "Q5 timing"},
            headers=headers,
        )
        self.assertEqual(p2.status_code, 200)
        self.assertEqual(p2.json()["version_number"], 2)

        # Historical entry MUST still reference protocol v1 with v1 steps!
        entry_after = self.client.get(f"/api/notebook/entries/{e_code}", headers=headers).json()
        self.assertEqual(entry_after["protocol"]["version_used"], 1)
        self.assertEqual(entry_after["protocol"]["current_version"], 2)
        self.assertEqual(entry_after["protocol"]["content_snapshot"]["steps"][0], "Denature 95C 30s")

        # Duplicate & archive
        dup = self.client.post(f"/api/notebook/protocols/{p_code}/duplicate", headers=headers)
        self.assertEqual(dup.status_code, 201)
        self.assertEqual(dup.json()["status"], "draft")
        self.assertEqual(dup.json()["version_number"], 1)

        arch = self.client.post(f"/api/notebook/protocols/{p_code}/archive", headers=headers)
        self.assertEqual(arch.status_code, 200)
        self.assertEqual(arch.json()["status"], "archived")
        self.assertEqual(
            self.client.put(f"/api/notebook/protocols/{p_code}", json={"name": "Nope"}, headers=headers).status_code,
            409,
        )

    def test_notebook_provenance_revision_pinning_concurrency_and_attachments(self):
        _, headers = self._register_and_auth("sci@lab.test", "Dr. Scientist")

        # Create entry linked directly to PLS-00001 (pins pUC19 revision v1)
        create = self.client.post(
            "/api/notebook/entries",
            json={
                "project_id": "default_project",
                "title": "PCR Validation of PLS-00001",
                "entry_type": "validation_record",
                "summary": "Initial validation",
                "initial_entity_id": "PLS-00001",
            },
            headers=headers,
        )
        self.assertEqual(create.status_code, 201, create.text)
        e_code = create.json()["entry_code"]
        lock_v = create.json()["lock_version"]
        self.assertEqual(create.json()["links"][0]["sequence_revision_number"], 1)

        # Edit canonical pUC19 sequence -> becomes v2!
        edit_seq = self.client.post(
            "/api/plasmids/pUC19/edit/insert",
            json={"position": 10, "insert_sequence": "ATGCATGC"},
            headers=headers,
        )
        self.assertEqual(edit_seq.status_code, 200)
        self.assertEqual(edit_seq.json()["length"], 2686 + 8)

        # Confirm notebook entry STILL pins v1 while exposing latest=2
        reloaded = self.client.get(f"/api/notebook/entries/{e_code}", headers=headers).json()
        link = reloaded["links"][0]
        self.assertEqual(link["sequence_revision_number"], 1)
        self.assertEqual(link["latest_sequence_version"], 2)

        # Confirm DNA Studio historical revision endpoint returns exact v1 length (2686 bp)
        rev1_doc = self.client.get("/api/plasmids/pUC19/versions/1", headers=headers)
        self.assertEqual(rev1_doc.status_code, 200)
        self.assertEqual(rev1_doc.json()["length"], 2686)

        # Optimistic concurrency conflict (stale lock_version -> 409)
        upd_ok = self.client.put(
            f"/api/notebook/entries/{e_code}",
            json={
                "summary": "Updated summary",
                "expected_lock_version": lock_v,
                "create_version": True,
                "change_description": "Checkpoint before gel",
            },
            headers=headers,
        )
        self.assertEqual(upd_ok.status_code, 200)
        upd_stale = self.client.put(
            f"/api/notebook/entries/{e_code}",
            json={"summary": "Stale overwrite", "expected_lock_version": lock_v},
            headers=headers,
        )
        self.assertEqual(upd_stale.status_code, 409)

        # Restore revision v1 as a NEW revision v3 (does not overwrite v1 or v2)
        restored = self.client.post(f"/api/notebook/entries/{e_code}/restore/1", headers=headers)
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.json()["summary"], "Initial validation")
        self.assertEqual(len(restored.json()["versions"]), 3)

        # Structured results CRUD
        res = self.client.post(
            f"/api/notebook/entries/{e_code}/results",
            json={
                "result_type": "numeric",
                "name": "Amplicon Size",
                "data": {"value": 420},
                "unit": "bp",
                "source_reference": "Lane 2",
            },
            headers=headers,
        )
        self.assertEqual(res.status_code, 201)
        res_id = res.json()["id"]

        # Attachment validation: reject bad extension, reject spoofed PNG, accept real PNG & CSV
        self.assertEqual(
            self.client.post(
                f"/api/notebook/entries/{e_code}/attachments",
                files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
                headers=headers,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                f"/api/notebook/entries/{e_code}/attachments",
                files={"file": ("fake.png", b"not-a-png", "image/png")},
                headers=headers,
            ).status_code,
            400,
        )
        up = self.client.post(
            f"/api/notebook/entries/{e_code}/attachments",
            files={"file": ("../../gel_lane1.png", VALID_PNG, "image/png")},
            data={"description": "1% agarose gel"},
            headers=headers,
        )
        self.assertEqual(up.status_code, 201, up.text)
        att_id = up.json()["id"]
        self.assertNotIn("..", up.json()["original_filename"])

        # Authenticated download succeeds; unauthenticated download rejected
        self.assertEqual(
            self.client.get(f"/api/notebook/entries/{e_code}/attachments/{att_id}/download").status_code,
            401,
        )
        dl = self.client.get(
            f"/api/notebook/entries/{e_code}/attachments/{att_id}/download",
            headers=headers,
        )
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(dl.content, VALID_PNG)

        # Cross-module Registry -> Notebook integration
        related = self.client.get("/api/registry/entities/PLS-00001/related", headers=headers)
        self.assertEqual(related.status_code, 200)
        nb_list = related.json()["notebook_entries"]
        self.assertTrue(any(n["entry_code"] == e_code for n in nb_list))
        self.assertEqual(nb_list[0]["sequence_revision_number"], 1)

        # Complete entry -> deleting result or attachment must now be blocked (409)
        comp = self.client.post(f"/api/notebook/entries/{e_code}/complete", headers=headers)
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.json()["status"], "completed")
        self.assertEqual(self.client.delete(f"/api/notebook/results/{res_id}", headers=headers).status_code, 409)
        self.assertEqual(
            self.client.delete(f"/api/notebook/entries/{e_code}/attachments/{att_id}", headers=headers).status_code,
            409,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
