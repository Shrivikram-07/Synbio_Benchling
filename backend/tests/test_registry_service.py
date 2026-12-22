"""
Automated tests for Phase 1: Organizations, project membership, Biological Registry,
lineage provenance graph, sequence linking (no duplication), and delete guards.

Uses an isolated temporary SQLite database so developer data is never modified.
"""
import asyncio
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.router import api_router
from app.database import Base, get_db
from app.models.db_models import (
    OrganizationRecord,
    ProjectMemberRecord,
    ProjectRecord,
    RegistryEntityRecord,
    SequenceRecord,
)
from app.schemas.registry import (
    EntityRelationshipCreate,
    OrganizationCreate,
    ProjectCreate,
    ProjectMemberCreate,
    RegistryEntityCreate,
    RegistryEntityUpdate,
)
from app.services.db_service import DbService, SequenceInUseError
from app.services.reference_data import PUC19_SEQ
from app.services.registry_service import (
    RegistryConflictError,
    RegistryError,
    RegistryNotFoundError,
    RegistryService,
)
from app.models.sequence import PlasmidDocumentDTO
from app.services.sequence_service import SequenceService


def _make_temp_engine():
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db_url = f"sqlite+aiosqlite:///{tmp.name.replace(os.sep, '/')}"
    engine = create_async_engine(db_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine.sync_engine, "connect")
    def _fk_on(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    return tmp.name, engine, session_factory


async def _init_schema(engine):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def _seed_puc19(session: AsyncSession) -> PlasmidDocumentDTO:
    await DbService.ensure_default_project(session)
    dto = PlasmidDocumentDTO(
        id="pUC19",
        name="pUC19",
        description="Reference cloning vector",
        topology="circular",
        sequence=PUC19_SEQ,
        length=len(PUC19_SEQ),
        features=[],
        stats=SequenceService.calculate_stats(PUC19_SEQ, "circular"),
    )
    return await DbService.save_plasmid(session, dto, source_format="NCBI GenBank Reference")


class TestRegistryService(unittest.TestCase):
    def setUp(self):
        self.db_path, self.engine, self.session_factory = _make_temp_engine()
        asyncio.run(_init_schema(self.engine))

    def tearDown(self):
        asyncio.run(self.engine.dispose())
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except OSError:
                pass

    def test_organization_project_and_membership_foundation(self):
        async def _run():
            async with self.session_factory() as db:
                org = await RegistryService.create_organization(
                    db,
                    OrganizationCreate(name="Alpha Bio", slug="alpha-bio", description="Test org"),
                )
                self.assertEqual(org.slug, "alpha-bio")

                with self.assertRaises(RegistryConflictError):
                    await RegistryService.create_organization(
                        db,
                        OrganizationCreate(name="Alpha Bio 2", slug="alpha-bio"),
                    )

                proj = await RegistryService.create_project(
                    db,
                    ProjectCreate(name="Vector Engineering", organization_id=org.id),
                )
                self.assertEqual(proj.organization_id, org.id)
                self.assertEqual(proj.member_count, 1)

                member = await RegistryService.add_project_member(
                    db,
                    proj.id,
                    ProjectMemberCreate(user_id="alice", email="alice@lab.test", role="editor"),
                )
                self.assertEqual(member.role, "editor")

                with self.assertRaises(RegistryConflictError):
                    await RegistryService.add_project_member(
                        db,
                        proj.id,
                        ProjectMemberCreate(user_id="alice", role="viewer"),
                    )

                projects = await RegistryService.list_projects(db)
                match = next(p for p in projects if p.id == proj.id)
                self.assertEqual(match.member_count, 2)

        asyncio.run(_run())

    def test_entity_crud_duplicate_id_metadata_validation_and_no_seq_duplication(self):
        async def _run():
            async with self.session_factory() as db:
                await _seed_puc19(db)

                # Confirm ORM table has NO nucleotide sequence column
                col_names = {c.name for c in RegistryEntityRecord.__table__.columns}
                self.assertNotIn("nucleotide_sequence", col_names)
                self.assertIn("sequence_id", col_names)
                self.assertIn("sequence_version_id", col_names)

                # Create plasmid entity linked to canonical pUC19
                ent = await RegistryService.create_entity(
                    db,
                    RegistryEntityCreate(
                        name="pUC19 Master",
                        entity_type="plasmid",
                        schema_name="plasmid_v1",
                        status="registered",
                        sequence_id="pUC19",
                        entity_metadata={
                            "backbone": "pUC19",
                            "resistance_marker": "AmpR",
                            "copy_number": "high",
                            "host_organism": "E. coli",
                        },
                        tags=["reference", "vector"],
                    ),
                )
                self.assertEqual(ent.registry_id, "PLS-00001")
                self.assertEqual(ent.sequence_id, "pUC19")
                self.assertEqual(ent.sequence_version_number, 1)
                self.assertIsNotNone(ent.sequence)
                self.assertEqual(ent.sequence.length, 2686)

                # Duplicate human-readable ID rejection
                with self.assertRaises(RegistryConflictError):
                    await RegistryService.create_entity(
                        db,
                        RegistryEntityCreate(
                            registry_id="pls-00001",  # case-insensitive check
                            name="Duplicate ID Test",
                            entity_type="plasmid",
                        ),
                    )

                # Metadata schema validation failure (invalid select value)
                with self.assertRaises(RegistryError):
                    await RegistryService.create_entity(
                        db,
                        RegistryEntityCreate(
                            name="Bad Copy Number",
                            entity_type="plasmid",
                            schema_name="plasmid_v1",
                            entity_metadata={"copy_number": "ultra-mega"},
                        ),
                    )

                # Metadata schema validation failure (wrong number type)
                with self.assertRaises(RegistryError):
                    await RegistryService.create_entity(
                        db,
                        RegistryEntityCreate(
                            name="Bad Primer Tm",
                            entity_type="primer",
                            schema_name="primer_v1",
                            entity_metadata={"tm_c": "sixty"},
                        ),
                    )

                # Invalid canonical sequence reference
                with self.assertRaises(RegistryNotFoundError):
                    await RegistryService.create_entity(
                        db,
                        RegistryEntityCreate(
                            name="Orphan Seq Ref",
                            entity_type="plasmid",
                            sequence_id="nonexistent_seq",
                        ),
                    )

                # Lookup by human-readable registry ID works case-insensitively
                fetched = await RegistryService.get_entity(db, "pls-00001")
                self.assertEqual(fetched.id, ent.id)

                # Update metadata & status
                updated = await RegistryService.update_entity(
                    db,
                    ent.registry_id,
                    RegistryEntityUpdate(
                        status="verified",
                        tags=["reference", "verified"],
                    ),
                )
                self.assertEqual(updated.status, "verified")
                self.assertEqual(updated.tags, ["reference", "verified"])

                # Delete protection on verified entity
                with self.assertRaises(RegistryConflictError):
                    await RegistryService.delete_entity(db, ent.registry_id)

                # Delete protection on canonical sequence referenced by registry
                with self.assertRaises(SequenceInUseError):
                    await DbService.delete_plasmid(db, "pUC19")

        asyncio.run(_run())

    def test_lineage_relationships_cycle_prevention_and_delete_rules(self):
        async def _run():
            async with self.session_factory() as db:
                await _seed_puc19(db)

                parent = await RegistryService.create_entity(
                    db,
                    RegistryEntityCreate(name="pUC19 Parent", entity_type="plasmid", sequence_id="pUC19"),
                )
                derived = await RegistryService.create_entity(
                    db,
                    RegistryEntityCreate(name="pUC19-GFP", entity_type="recombinant_construct"),
                )
                sample = await RegistryService.create_entity(
                    db,
                    RegistryEntityCreate(name="Glycerol Stock A1", entity_type="sample"),
                )
                primer = await RegistryService.create_entity(
                    db,
                    RegistryEntityCreate(
                        name="M13-Fwd",
                        entity_type="primer",
                        entity_metadata={"oligo_sequence": "GTAAAACGACGGCCAGT", "orientation": "forward"},
                    ),
                )

                # Self-loop rejected
                with self.assertRaises(RegistryError):
                    await RegistryService.create_relationship(
                        db,
                        EntityRelationshipCreate(
                            source_entity_id=parent.registry_id,
                            target_entity_id=parent.registry_id,
                            relationship_type="derived_from",
                        ),
                    )

                # Build lineage: derived -> derived_from -> parent, parent -> has_sample -> sample, derived -> used_primer -> primer
                r1 = await RegistryService.create_relationship(
                    db,
                    EntityRelationshipCreate(
                        source_entity_id=derived.registry_id,
                        target_entity_id=parent.registry_id,
                        relationship_type="derived_from",
                        label="Gibson Assembly",
                    ),
                )
                await RegistryService.create_relationship(
                    db,
                    EntityRelationshipCreate(
                        source_entity_id=parent.registry_id,
                        target_entity_id=sample.registry_id,
                        relationship_type="has_sample",
                    ),
                )
                await RegistryService.create_relationship(
                    db,
                    EntityRelationshipCreate(
                        source_entity_id=derived.registry_id,
                        target_entity_id=primer.registry_id,
                        relationship_type="used_primer",
                    ),
                )

                # Duplicate relationship rejected
                with self.assertRaises(RegistryConflictError):
                    await RegistryService.create_relationship(
                        db,
                        EntityRelationshipCreate(
                            source_entity_id=derived.registry_id,
                            target_entity_id=parent.registry_id,
                            relationship_type="derived_from",
                        ),
                    )

                # Cycle rejected: parent derived_from derived creates a 2-cycle
                with self.assertRaises(RegistryConflictError):
                    await RegistryService.create_relationship(
                        db,
                        EntityRelationshipCreate(
                            source_entity_id=parent.registry_id,
                            target_entity_id=derived.registry_id,
                            relationship_type="derived_from",
                        ),
                    )

                # Lineage traversal around derived construct
                lineage = await RegistryService.get_lineage(db, derived.registry_id, max_depth=3)
                node_rids = {n.registry_id for n in lineage.nodes}
                self.assertIn(parent.registry_id, node_rids)
                self.assertIn(derived.registry_id, node_rids)
                self.assertIn(primer.registry_id, node_rids)
                self.assertIn(sample.registry_id, node_rids)
                self.assertEqual(len(lineage.edges), 3)

                # Related records include linked canonical sequence version history on parent
                related = await RegistryService.get_related(db, parent.registry_id)
                self.assertIsNotNone(related.sequence)
                self.assertEqual(related.sequence.id, "pUC19")
                self.assertEqual(len(related.sequence_versions), 1)
                self.assertEqual(len(related.incoming_relationships), 1)
                self.assertEqual(len(related.outgoing_relationships), 1)

                # Cannot delete parent while derived depends on it
                with self.assertRaises(RegistryConflictError):
                    await RegistryService.delete_entity(db, parent.registry_id)

                # Removing relationship allows deleting derived cleanly
                await RegistryService.delete_relationship(db, r1.id)
                res = await RegistryService.delete_entity(db, derived.registry_id)
                self.assertEqual(res["status"], "deleted")

        asyncio.run(_run())

    def test_registry_http_api_and_sequence_integration(self):
        async def _seed():
            async with self.session_factory() as db:
                await _seed_puc19(db)

        asyncio.run(_seed())

        test_app = FastAPI()
        test_app.include_router(api_router, prefix="/api")

        async def _override_db():
            async with self.session_factory() as session:
                yield session

        test_app.dependency_overrides[get_db] = _override_db

        with TestClient(test_app) as client:
            # Register authenticated researcher for now-protected legacy routes
            reg = client.post(
                "/api/auth/register",
                json={"email": "reg_test@lab.test", "display_name": "Registry Tester", "password": "StrongPassword123!"},
            )
            self.assertEqual(reg.status_code, 201, reg.text)
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

            # Unauthenticated call must be rejected
            self.assertEqual(client.get("/api/registry/entities").status_code, 401)

            # Schemas endpoint
            s_resp = client.get("/api/registry/schemas", headers=headers)
            self.assertEqual(s_resp.status_code, 200)
            schema_names = {s["schema_name"] for s in s_resp.json()}
            self.assertIn("plasmid_v1", schema_names)
            self.assertIn("primer_v1", schema_names)

            # Register plasmid linked to canonical pUC19
            c_resp = client.post(
                "/api/registry/entities",
                json={
                    "name": "pUC19 Lab Stock",
                    "entity_type": "plasmid",
                    "schema_name": "plasmid_v1",
                    "sequence_id": "pUC19",
                    "entity_metadata": {"resistance_marker": "AmpR", "copy_number": "high"},
                    "tags": ["lab"],
                },
                headers=headers,
            )
            self.assertEqual(c_resp.status_code, 201, c_resp.text)
            created = c_resp.json()
            rid = created["registry_id"]
            self.assertEqual(rid, "PLS-00001")
            self.assertEqual(created["sequence"]["id"], "pUC19")

            # Duplicate ID -> 409
            dup = client.post(
                "/api/registry/entities",
                json={"registry_id": rid, "name": "Dup", "entity_type": "plasmid"},
                headers=headers,
            )
            self.assertEqual(dup.status_code, 409)

            # Search & filter list endpoint
            l_resp = client.get("/api/registry/entities", params={"q": "PLS-00001", "entity_type": "plasmid"}, headers=headers)
            self.assertEqual(l_resp.status_code, 200)
            self.assertEqual(l_resp.json()["total"], 1)

            # Trying to delete pUC19 sequence while registered -> 409 (editor+ needed for DELETE)
            del_seq = client.delete("/api/plasmids/pUC19", headers=headers)
            self.assertIn(del_seq.status_code, (403, 409))

            # Opening sequence directly via existing plasmids API still works
            seq_resp = client.get(f"/api/plasmids/{created['sequence_id']}", headers=headers)
            self.assertEqual(seq_resp.status_code, 200)
            self.assertEqual(seq_resp.json()["length"], 2686)

            # Lineage & related endpoints
            lin = client.get(f"/api/registry/entities/{rid}/lineage", headers=headers)
            self.assertEqual(lin.status_code, 200)
            self.assertEqual(len(lin.json()["nodes"]), 1)

            rel = client.get(f"/api/registry/entities/{rid}/related", headers=headers)
            self.assertEqual(rel.status_code, 200)
            self.assertEqual(rel.json()["sequence"]["id"], "pUC19")

            # Projects endpoint returns counts
            proj_resp = client.get("/api/projects", headers=headers)
            self.assertEqual(proj_resp.status_code, 200)
            self.assertGreaterEqual(len(proj_resp.json()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
