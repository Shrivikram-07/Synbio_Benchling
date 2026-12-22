import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncio
from app.database import init_db, AsyncSessionLocal
from app.api.sequences import (
    list_plasmids, get_plasmid, insert_nucleotides, delete_nucleotides,
    transform_sequence, search_motif
)
from app.api.features import add_feature, update_feature, delete_feature
from app.api.files import import_text, RawContentImportRequest
from app.models.sequence import (
    EditInsertRequest, EditDeleteRequest, TransformRequest, SearchRequest,
    FeatureCreate, FeatureUpdate
)

async def run_api_tests():
    print("Initializing Database schema and seeding tables...")
    await init_db()

    async with AsyncSessionLocal() as db:
        print("Testing GET /api/plasmids directly from Database...")
        plasmids = await list_plasmids(db=db)
        assert len(plasmids) >= 1, "Should have at least 1 plasmid in database"
        puc19 = next(p for p in plasmids if p.name == "pUC19")
        assert puc19.length == 2686
        print(f"  OK: Database returned {len(plasmids)} plasmids. pUC19 has {len(puc19.features)} features stored in DB.")

        print("Testing GET /api/plasmids/{id} from Database...")
        doc = await get_plasmid("pUC19", db=db)
        assert doc.id == "pUC19"
        assert doc.length == 2686
        print("  OK: Retrieved plasmid pUC19 from DB.")

        print("Testing POST /api/plasmids/{id}/features (persisting to DB)...")
        new_feat = await add_feature(
            "pUC19",
            FeatureCreate(
                name="Test_Origin_Marker",
                feature_type="misc_feature",
                start=1,
                end=50,
                strand=1,
                color="#ec4899",
                notes="Testing feature insertion"
            ),
            db=db
        )
        assert any(f.name == "Test_Origin_Marker" for f in new_feat.features)
        print("  OK: Feature added to Database.")

        print("Testing PUT /api/plasmids/{id}/features/{feat_id} in Database...")
        target_feat = next(f for f in new_feat.features if f.name == "Test_Origin_Marker")
        updated_doc = await update_feature(
            "pUC19",
            target_feat.id,
            FeatureUpdate(name="Renamed_Marker", end=60),
            db=db
        )
        renamed = next(f for f in updated_doc.features if f.id == target_feat.id)
        assert renamed.name == "Renamed_Marker"
        assert renamed.end == 60
        print("  OK: Feature updated in Database.")

        print("Testing DELETE /api/plasmids/{id}/features/{feat_id} from Database...")
        cleaned_doc = await delete_feature("pUC19", target_feat.id, db=db)
        assert not any(f.id == target_feat.id for f in cleaned_doc.features)
        print("  OK: Feature deleted from Database.")

        print("Testing POST /api/plasmids/{id}/edit/insert (recalculating & saving in DB)...")
        orig_len = doc.length
        inserted_doc = await insert_nucleotides(
            "pUC19",
            EditInsertRequest(position=10, insert_sequence="NNNN"),
            db=db
        )
        assert inserted_doc.length == orig_len + 4
        print(f"  OK: Inserted 4 nucleotides (DB sequence length now {inserted_doc.length}).")

        print("Testing POST /api/plasmids/{id}/edit/delete (recalculating & saving in DB)...")
        deleted_doc = await delete_nucleotides(
            "pUC19",
            EditDeleteRequest(start=11, end=14),
            db=db
        )
        assert deleted_doc.length == orig_len
        print(f"  OK: Deleted 4 nucleotides (DB sequence length restored to {deleted_doc.length}).")

        print("Testing POST /api/plasmids/{id}/search (querying sequence)...")
        search_res = await search_motif(
            "pUC19",
            SearchRequest(query="GAATTC", match_reverse_complement=True, allow_iupac=True),
            db=db
        )
        assert search_res.total_matches >= 1, "EcoRI site (GAATTC) must be present in pUC19 MCS"
        print(f"  OK: EcoRI site search found {search_res.total_matches} match at {search_res.matches[0].start}..{search_res.matches[0].end}.")

        print("Testing POST /api/files/import/text (persisting imported vector to DB)...")
        sample_gb = """LOCUS       db_test_vector           15 bp    DNA     circular SYN 20-NOV-2026
FEATURES             Location/Qualifiers
     CDS             1..10
                     /label="geneA"
ORIGIN
        1 atgcatgcat gcatg
//
"""
        imported = await import_text(RawContentImportRequest(content=sample_gb, format="genbank"), db=db)
        assert imported.length == 15
        assert len(imported.features) == 1
        assert imported.features[0].name == "geneA"
        print(f"  OK: Imported GenBank document '{imported.name}' saved to Database with {len(imported.features)} features.")

        # Verify it exists in database
        check_doc = await get_plasmid(imported.id, db=db)
        assert check_doc is not None
        assert check_doc.name == "db_test_vector"
        print("  OK: Verified new imported plasmid was retrieved from Database!")

    print("\nALL DATABASE INTEGRATION TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(run_api_tests())
