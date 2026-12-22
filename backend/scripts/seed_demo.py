"""
Idempotent, isolated synthetic demo dataset seeder for SynDatax screen-recorded walkthroughs.

Never overwrites or deletes existing researcher projects. All demo records live inside a
dedicated demo account (`demo@syndatax.lab`) and a dedicated project
(`SynDatax Demo — GFP Expression Suite`).

Usage (from D:\\SYNDATAX\\backend):
    venv\\Scripts\\python.exe scripts/seed_demo.py
    venv\\Scripts\\python.exe scripts/seed_demo.py --api-url http://127.0.0.1:8000
"""
import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import httpx

DEMO_EMAIL = os.getenv("SYNDATAX_DEMO_EMAIL", "demo@syndatax.lab")
DEMO_PASSWORD = os.getenv("SYNDATAX_DEMO_PASSWORD", "SynDataxDemo!2026")
DEMO_NAME = "Dr. Alex Rivera (Demo)"
DEMO_PROJECT_NAME = "SynDatax Demo — GFP Expression Suite"

# Valid circular synthetic plasmid sequences derived from authentic motifs (EcoRI, BamHI, HindIII, CDS)
_BASE_VECTOR_SEQ = (
    "GAATTCATGAAACCCGGGTTTAGAATTCTTTTTGGGGCCCCAAAACCCGGGTTTGGATCC"
    "ATGAGTAAAGGAGAAGAACTTTTCACTGGAGTTGTCCCAATTCTTGTTGAATTAGATGGT"
    "GATGTTAATGGGCACAAATTTTCTGTCAGTGGAGAGGGTGAAGGTGATGCAACATACGGA"
    "AAACTTACCCTTAAATTTATTTGCACTACTGGAAAACTACCTGTTCCATGGCCAACACTT"
    "GTCACTACTTTCACTTATGGTGTTCAATGCTTTTCAAGATACCCAGATCATATGAAGCGG"
    "AAGCTTTAGGCGCGCC" + "ACGT" * 60
)


async def seed_with_client(client: httpx.AsyncClient) -> None:
    # 1. Register or sign in dedicated demo account
    reg = await client.post(
        "/api/auth/register",
        json={"email": DEMO_EMAIL, "display_name": DEMO_NAME, "password": DEMO_PASSWORD},
    )
    if reg.status_code == 201:
        token = reg.json()["access_token"]
        print(f"[DEMO] Created demo account: {DEMO_EMAIL}")
    elif reg.status_code == 409:
        login = await client.post(
            "/api/auth/login",
            json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        )
        login.raise_for_status()
        token = login.json()["access_token"]
        print(f"[DEMO] Signed in existing demo account: {DEMO_EMAIL}")
    else:
        reg.raise_for_status()
        return

    headers = {"Authorization": f"Bearer {token}"}

    # 2. Ensure isolated demo project (idempotent check)
    projects = (await client.get("/api/projects", headers=headers)).json()
    demo_proj = next((p for p in projects if p["name"] == DEMO_PROJECT_NAME), None)
    if demo_proj:
        print(f"[DEMO] Demo project already exists ({demo_proj['id']}). Skipping duplicate seed.")
        return

    proj_resp = await client.post(
        "/api/projects",
        headers=headers,
        json={
            "name": DEMO_PROJECT_NAME,
            "description": "Fictional synthetic dataset prepared for SynDatax end-to-end walkthroughs.",
        },
    )
    proj_resp.raise_for_status()
    project_id = proj_resp.json()["id"]
    print(f"[DEMO] Created demo project: {DEMO_PROJECT_NAME} ({project_id})")

    # 3. Create canonical DNA sequences with two revisions (for revision diff & pinning demos)
    vec_id = "demo_pvec_backbone"
    gfp_id = "demo_pgfp_express"
    (await client.post(
        "/api/plasmids",
        headers=headers,
        json={
            "id": vec_id,
            "name": "pDEMO-Backbone",
            "description": "Synthetic cloning backbone (v1) with EcoRI/BamHI/HindIII sites",
            "sequence": _BASE_VECTOR_SEQ,
            "is_circular": True,
            "project_id": project_id,
            "features": [
                {"id": "demo_mcs", "name": "MCS", "type": "misc_feature", "start": 0, "end": 60, "strand": 1, "color": "#ec4899"},
                {"id": "demo_amp", "name": "AmpR", "type": "CDS", "start": 320, "end": 540, "strand": -1, "color": "#f59e0b"},
            ],
        },
    )).raise_for_status()

    # Revision 2 on backbone (insert 12 bp spacer)
    (await client.put(
        f"/api/plasmids/{vec_id}",
        headers=headers,
        json={
            "id": vec_id,
            "name": "pDEMO-Backbone",
            "description": "Synthetic cloning backbone (v2 — added 12 bp Kozak spacer)",
            "sequence": _BASE_VECTOR_SEQ[:60] + "GCCACCATGGCG" + _BASE_VECTOR_SEQ[60:],
            "is_circular": True,
            "project_id": project_id,
            "features": [
                {"id": "demo_mcs", "name": "MCS", "type": "misc_feature", "start": 0, "end": 60, "strand": 1, "color": "#ec4899"},
                {"id": "demo_kozak", "name": "Kozak", "type": "regulatory", "start": 60, "end": 72, "strand": 1, "color": "#6366f1"},
                {"id": "demo_amp", "name": "AmpR", "type": "CDS", "start": 332, "end": 552, "strand": -1, "color": "#f59e0b"},
            ],
        },
    )).raise_for_status()

    (await client.post(
        "/api/plasmids",
        headers=headers,
        json={
            "id": gfp_id,
            "name": "pDEMO-GFP-Express",
            "description": "Derived synthetic eGFP reporter construct for demo walkthrough",
            "sequence": _BASE_VECTOR_SEQ[:60] + "GCCACCATGGCG" + _BASE_VECTOR_SEQ[60:] + "TAATGACTAGCTAG",
            "is_circular": True,
            "project_id": project_id,
            "features": [
                {"id": "demo_gfp", "name": "eGFP", "type": "CDS", "start": 72, "end": 312, "strand": 1, "color": "#22c55e"},
                {"id": "demo_amp2", "name": "AmpR", "type": "CDS", "start": 332, "end": 552, "strand": -1, "color": "#f59e0b"},
            ],
        },
    )).raise_for_status()

    # 4. Register biological entities & lineage relationships
    parent_ent = (await client.post(
        "/api/registry/entities",
        headers=headers,
        json={
            "name": "pDEMO-Backbone Vector",
            "entity_type": "plasmid",
            "status": "verified",
            "project_id": project_id,
            "sequence_id": vec_id,
            "description": "Synthetic parent cloning vector for GFP reporter demo.",
            "entity_metadata": {"resistance_marker": "AmpR", "copy_number": "high", "host_organism": "E. coli DH5a"},
            "tags": ["demo", "backbone"],
        },
    )).json()
    derived_ent = (await client.post(
        "/api/registry/entities",
        headers=headers,
        json={
            "name": "pDEMO-GFP-Express Construct",
            "entity_type": "plasmid",
            "status": "registered",
            "project_id": project_id,
            "sequence_id": gfp_id,
            "description": "Derived synthetic eGFP reporter plasmid validated in demo workflow.",
            "entity_metadata": {"resistance_marker": "AmpR", "copy_number": "high", "primary_promoter": "T7"},
            "tags": ["demo", "reporter", "gfp"],
        },
    )).json()
    primer_f = (await client.post(
        "/api/registry/entities",
        headers=headers,
        json={
            "name": "oDEMO-GFP-Fwd",
            "entity_type": "primer",
            "status": "verified",
            "project_id": project_id,
            "description": "Synthetic forward validation primer (demo).",
            "tags": ["demo", "primer"],
        },
    )).json()

    await client.post(
        "/api/registry/relationships",
        headers=headers,
        json={
            "source_entity_id": derived_ent["id"],
            "target_entity_id": parent_ent["id"],
            "relationship_type": "derived_from",
            "label": "Gibson assembly backbone",
        },
    )
    await client.post(
        "/api/registry/relationships",
        headers=headers,
        json={
            "source_entity_id": derived_ent["id"],
            "target_entity_id": primer_f["id"],
            "relationship_type": "used_primer",
            "label": "Colony PCR forward",
        },
    )

    # 5. Versioned protocol (v1 -> v2)
    proto_resp = await client.post(
        "/api/notebook/protocols",
        headers=headers,
        json={
            "name": "DEMO Colony PCR Validation Protocol",
            "category": "PCR",
            "description": "Synthetic SOP for validating assembled GFP constructs.",
            "project_id": project_id,
            "status": "active",
            "content": {"steps": ["Pick single colony", "Run 30x PCR cycles at 58°C Ta", "Verify 550 bp band on 1% agarose gel"]},
        },
    )
    proto_resp.raise_for_status()
    proto = proto_resp.json()
    proto_v2_resp = await client.put(
        f"/api/notebook/protocols/{proto['protocol_code']}",
        headers=headers,
        json={
            "change_description": "Optimized annealing temperature from 58°C to 60°C",
            "bump_version": True,
            "content": {"steps": ["Pick single colony", "Run 30x PCR cycles at 60°C Ta", "Verify band on 1% agarose gel"]},
        },
    )
    proto_v2_resp.raise_for_status()

    # 6. Electronic Lab Notebook entry with pinned sequence link & structured results
    entry = (await client.post(
        "/api/notebook/entries",
        headers=headers,
        json={
            "title": "DEMO PCR Validation of pDEMO-GFP-Express",
            "entry_type": "validation_record",
            "project_id": project_id,
            "protocol_id": proto["id"],
            "summary": "Synthetic colony PCR confirms expected insert size on pDEMO-GFP-Express.",
            "content": {
                "objectives": "Verify insertion of eGFP cassette downstream of Kozak spacer.",
                "methods": "Used oDEMO-GFP-Fwd with vector reverse primer at 60°C annealing.",
                "observations": "Clear single amplicon band at expected molecular weight across clones 1–3.",
                "conclusions": "Construct ready for glycerol stock banking and sequencing confirmation.",
            },
        },
    )).json()
    await client.post(
        f"/api/notebook/entries/{entry['entry_code']}/links",
        headers=headers,
        json={"registry_entity_id": derived_ent["id"], "relationship_type": "construct"},
    )
    await client.post(
        f"/api/notebook/entries/{entry['entry_code']}/results",
        headers=headers,
        json={
            "result_type": "numeric",
            "name": "Amplicon Concentration (Clone 1)",
            "data": {"value": 148.5},
            "unit": "ng/µL",
            "notes": "Synthetic NanoDrop measurement",
        },
    )
    await client.patch(
        f"/api/notebook/entries/{entry['entry_code']}/status",
        headers=headers,
        json={"status": "in_progress"},
    )
    await client.patch(
        f"/api/notebook/entries/{entry['entry_code']}/status",
        headers=headers,
        json={"status": "completed"},
    )

    # 7. Physical Inventory hierarchy + parent sample + aliquot + consumption ledger
    lab = (await client.post(
        "/api/inventory/locations",
        headers=headers,
        json={"name": "DEMO Main Lab", "location_type": "laboratory", "project_id": project_id},
    )).json()
    freezer = (await client.post(
        "/api/inventory/locations",
        headers=headers,
        json={"name": "DEMO Freezer -20°C", "location_type": "freezer", "parent_location_id": lab["id"], "project_id": project_id, "temperature_c": -20},
    )).json()
    box = (await client.post(
        "/api/inventory/locations",
        headers=headers,
        json={"name": "DEMO Box A1", "location_type": "box", "parent_location_id": freezer["id"], "project_id": project_id},
    )).json()
    sample = (await client.post(
        "/api/inventory/samples",
        headers=headers,
        json={
            "name": "pDEMO-GFP-Express Miniprep Stock",
            "sample_type": "plasmid",
            "project_id": project_id,
            "registry_entity_id": derived_ent["id"],
            "current_location_id": freezer["id"],
            "quantity": 100.0,
            "quantity_unit": "µL",
            "concentration": 148.5,
            "concentration_unit": "ng/µL",
            "description": "Synthetic parent plasmid prep for demo walkthrough.",
        },
    )).json()
    await client.post(
        f"/api/inventory/samples/{sample['sample_code']}/aliquot",
        headers=headers,
        json={
            "aliquot_quantity": 25.0,
            "aliquot_name": "pDEMO-GFP-Express Working Aliquot A",
            "destination_location_id": box["id"],
            "notes": "Demo working aliquot",
            "related_notebook_entry_id": entry["id"],
        },
    )
    await client.post(
        f"/api/inventory/samples/{sample['sample_code']}/consume",
        headers=headers,
        json={
            "quantity": 10.0,
            "notes": "Used for demo validation PCR",
            "related_notebook_entry_id": entry["id"],
        },
    )

    # 8. Seed & run a demo workflow (templates seeded lazily by listing templates)
    tpls = (await client.get("/api/workflows/templates", headers=headers)).json()
    if tpls:
        wf_run = (await client.post(
            "/api/workflows/runs",
            headers=headers,
            json={
                "project_id": project_id,
                "workflow_template_id": tpls[0]["workflow_code"],
                "name": "DEMO Construct Validation Run",
                "auto_start": True,
            },
        )).json()
        tasks = (await client.get(f"/api/workflows/runs/{wf_run['run_code']}/tasks", headers=headers)).json()
        if tasks:
            t0 = tasks[0]
            await client.post(f"/api/workflows/tasks/{t0['id']}/start", headers=headers)
            await client.post(
                f"/api/workflows/tasks/{t0['id']}/links",
                headers=headers,
                json={"registry_entity_id": derived_ent["id"], "relationship_type": "subject"},
            )
            await client.post(
                f"/api/workflows/tasks/{t0['id']}/complete",
                headers=headers,
                json={"completion_notes": "Demo initial sequence design verified."},
            )
            print(f"[DEMO] Seeded workflow run: {wf_run['run_code']}")

    print(
        f"[DEMO] COMPLETE — login with {DEMO_EMAIL} / {DEMO_PASSWORD} "
        f"| Registry: {parent_ent['registry_id']} -> {derived_ent['registry_id']} "
        f"| ELN: {entry['entry_code']} | Sample: {sample['sample_code']}"
    )


async def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic SynDatax demo workspace.")
    parser.add_argument("--api-url", default="", help="Optional running API base URL (e.g. http://127.0.0.1:8000)")
    args = parser.parse_args()

    if args.api_url:
        async with httpx.AsyncClient(base_url=args.api_url, timeout=30.0) as client:
            await seed_with_client(client)
    else:
        from app.database import init_db
        from app.main import app

        await init_db()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://demo.local", timeout=30.0) as client:
            await seed_with_client(client)


if __name__ == "__main__":
    asyncio.run(main())
