"""
Authorized read-only retrieval layer for the Grounded Scientific AI Assistant.

Every query is strictly constrained by the authenticated user's accessible project IDs
(and organization scope for non-project protocols). Retrieved text is treated as
untrusted data and sanitized when embedded in prompts.
"""
import re
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import list_accessible_project_ids, require_project_access
from app.models.db_models import (
    EntityRelationshipRecord,
    ProjectRecord,
    RegistryEntityRecord,
    SequenceRecord,
    SequenceVersionRecord,
)
from app.models.experiment_result import ExperimentResultRecord
from app.models.notebook import NotebookEntityLinkRecord, NotebookEntryRecord
from app.models.protocol import ProtocolRecord
from app.models.sample import SampleRecord
from app.models.workflow import (
    WorkflowEntityLinkRecord,
    WorkflowRunRecord,
    WorkflowTaskRecord,
)
from app.schemas.ai import AiCitationDTO

_STOPWORDS = {
    "what", "which", "show", "tell", "list", "give", "find", "that", "this", "these",
    "those", "have", "been", "were", "with", "from", "into", "about", "there", "their",
    "your", "project", "summarize", "summary", "latest", "recent", "currently", "used",
    "does", "will", "would", "could", "should", "where", "when", "who", "how", "are",
    "the", "and", "for", "not", "all", "can", "was", "has", "had", "our", "any", "did",
}

_CODE_PATTERN = re.compile(
    r"\b(?:(?:PLS|DNA|RNA|PRT|PRM|SMP|NB|WFR|WFT|SEQ|CLN|PCR)-[A-Za-z0-9_]+|[A-Z]{2,8}-[A-Z0-9_]*\d[A-Z0-9_]*)\b",
    re.IGNORECASE,
)


def _sanitize_untrusted(text: Optional[str], max_len: int = 360) -> str:
    """Flatten control sequences and truncate untrusted user/document text."""
    if not text:
        return ""
    cleaned = str(text).replace("</record_data>", "[/record_data]").replace("<record_data>", "[record_data]")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_len] + ("..." if len(cleaned) > max_len else "")


def _extract_search_terms(question: str) -> Tuple[List[str], List[str]]:
    codes = [m.group(0).upper() for m in _CODE_PATTERN.finditer(question)]
    raw_words = re.findall(r"[A-Za-z0-9_]{3,}", question.lower())
    keywords = [w for w in raw_words if w not in _STOPWORDS]
    # Deduplicate preserving order
    seen = set()
    uniq_codes = [c for c in codes if not (c in seen or seen.add(c))]
    seen_k = set()
    uniq_keywords = [k for k in keywords if not (k in seen_k or seen_k.add(k))]
    return uniq_codes, uniq_keywords[:8]


async def resolve_ai_scope(
    db: AsyncSession,
    user_id: str,
    project_id: Optional[str],
) -> List[str]:
    if project_id:
        await require_project_access(db, user_id, project_id, min_role="viewer")
        return [project_id]
    return await list_accessible_project_ids(db, user_id)


async def retrieve_grounded_records(
    db: AsyncSession,
    user_id: str,
    question: str,
    project_id: Optional[str] = None,
    max_records: int = 15,
) -> Tuple[List[str], List[AiCitationDTO]]:
    """
    Execute read-only, project-scoped retrieval across SynDatax tables.
    Returns (project_scope, citations) with real DB IDs and sanitized excerpts.
    """
    scope = await resolve_ai_scope(db, user_id, project_id)
    if not scope:
        return [], []

    q_lower = question.lower()
    codes, keywords = _extract_search_terms(question)

    want_constructs = any(w in q_lower for w in ("construct", "plasmid", "registry", "registered", "entity", "entities", "primer", "protein", "provenance", "lineage"))
    want_sequences = any(w in q_lower for w in ("sequence", "revision", "version", "bp", "dna", "rna", "provenance"))
    want_samples = any(w in q_lower for w in ("sample", "aliquot", "inventory", "available", "freezer", "location", "derived", "quantity", "stock"))
    want_notebook = any(w in q_lower for w in ("experiment", "notebook", "eln", "entry", "entries", "result", "completed", "summary", "summarize", "observation", "validation"))
    want_protocols = any(w in q_lower for w in ("protocol", "procedure", "version", "template"))
    want_workflows = any(w in q_lower for w in ("workflow", "run", "task", "failed", "failure", "blocked", "validation", "pipeline"))

    # If the question has no clear domain intent, search across all core domains
    broad_search = not any((want_constructs, want_sequences, want_samples, want_notebook, want_protocols, want_workflows))
    if broad_search:
        want_constructs = want_sequences = want_samples = want_notebook = want_protocols = want_workflows = True

    scored: List[Tuple[int, AiCitationDTO]] = []
    seen_keys = set()

    def push(score: int, record_type: str, record_id: str, code: Optional[str], title: str, status: Optional[str], pid: Optional[str], excerpt: str, metadata: Dict):
        dedup = (record_type, record_id)
        if dedup in seen_keys:
            return
        seen_keys.add(dedup)
        scored.append((
            score,
            AiCitationDTO(
                citation_key="",
                record_type=record_type,
                record_id=record_id,
                code=code,
                title=_sanitize_untrusted(title, 180),
                status=status,
                project_id=pid,
                excerpt=_sanitize_untrusted(excerpt, 360),
                metadata=metadata,
            ),
        ))

    def match_score(blob: str) -> int:
        b_upper = blob.upper()
        b_lower = blob.lower()
        s = 0
        for c in codes:
            if c in b_upper:
                s += 10
        for k in keywords:
            if k in b_lower:
                s += 2
        return s

    # 1. Registry entities (+ provenance relationships if requested)
    if want_constructs or codes:
        rows = (
            await db.execute(
                select(RegistryEntityRecord)
                .where(RegistryEntityRecord.project_id.in_(scope))
                .order_by(RegistryEntityRecord.updated_at.desc())
                .limit(50)
            )
        ).scalars().all()
        for r in rows:
            blob = f"{r.registry_id} {r.name} {r.description or ''} {r.entity_type} {r.status}"
            s = match_score(blob)
            if s == 0 and not (want_constructs and not codes):
                continue
            if want_constructs:
                s += 1
            excerpt = f"Type: {r.entity_type}; Status: {r.status}"
            if r.sequence_id:
                excerpt += f"; Sequence ID: {r.sequence_id}"
            if r.sequence_version_number is not None:
                excerpt += f" (pinned rev v{r.sequence_version_number})"
            if r.description:
                excerpt += f"; Description: {r.description}"
            push(
                s,
                "registry_entity",
                r.id,
                r.registry_id,
                r.name,
                r.status,
                r.project_id,
                excerpt,
                {
                    "entity_type": r.entity_type,
                    "sequence_id": r.sequence_id,
                    "sequence_version_number": r.sequence_version_number,
                },
            )
            # If code explicitly matches, pull related samples & lineage
            if codes and r.registry_id.upper() in codes:
                rels = (
                    await db.execute(
                        select(EntityRelationshipRecord).where(
                            or_(
                                EntityRelationshipRecord.source_entity_id == r.id,
                                EntityRelationshipRecord.target_entity_id == r.id,
                            )
                        )
                    )
                ).scalars().all()
                for rel in rels:
                    other_id = rel.target_entity_id if rel.source_entity_id == r.id else rel.source_entity_id
                    other = await db.get(RegistryEntityRecord, other_id)
                    if other and other.project_id in scope:
                        push(
                            9,
                            "registry_entity",
                            other.id,
                            other.registry_id,
                            other.name,
                            other.status,
                            other.project_id,
                            f"Lineage edge '{rel.relationship_type}' with {r.registry_id}; Type: {other.entity_type}; Status: {other.status}",
                            {"relationship_type": rel.relationship_type, "entity_type": other.entity_type},
                        )
                rel_samples = (
                    await db.execute(
                        select(SampleRecord).where(
                            SampleRecord.registry_entity_id == r.id,
                            SampleRecord.project_id.in_(scope),
                        )
                    )
                ).scalars().all()
                for smp in rel_samples:
                    push(
                        9,
                        "sample",
                        smp.id,
                        smp.sample_code,
                        smp.name,
                        smp.status,
                        smp.project_id,
                        f"Derived from {r.registry_id}; Type: {smp.sample_type}; Quantity: {smp.quantity} {smp.quantity_unit}; Status: {smp.status}",
                        {"registry_entity_id": r.id, "sequence_revision_number": smp.sequence_revision_number},
                    )
                rel_links = (
                    await db.execute(
                        select(NotebookEntityLinkRecord).where(
                            NotebookEntityLinkRecord.registry_entity_id == r.id
                        )
                    )
                ).scalars().all()
                for lnk in rel_links:
                    nb = await db.get(NotebookEntryRecord, lnk.entry_id)
                    if nb and nb.project_id in scope:
                        rev_txt = f" (pinned rev v{lnk.sequence_revision_number})" if lnk.sequence_revision_number else ""
                        push(
                            9,
                            "notebook_entry",
                            nb.id,
                            nb.entry_code,
                            nb.title,
                            nb.status,
                            nb.project_id,
                            f"Linked to {r.registry_id} as {lnk.relationship_type}{rev_txt}; Entry status: {nb.status}; Summary: {nb.summary or 'N/A'}",
                            {"entry_type": nb.entry_type, "sequence_revision_number": lnk.sequence_revision_number},
                        )

    # 2. Sequences & recent revisions
    if want_sequences or codes:
        seqs = (
            await db.execute(
                select(SequenceRecord)
                .where(SequenceRecord.project_id.in_(scope))
                .order_by(SequenceRecord.updated_at.desc())
                .limit(30)
            )
        ).scalars().all()
        for seq in seqs:
            blob = f"{seq.id} {seq.name} {seq.description or ''} {seq.topology}"
            s = match_score(blob)
            if s == 0 and not (want_sequences and not codes):
                continue
            if want_sequences:
                s += 1
            latest_ver = (
                await db.execute(
                    select(SequenceVersionRecord)
                    .where(SequenceVersionRecord.sequence_id == seq.id)
                    .order_by(SequenceVersionRecord.version_number.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            excerpt = f"Length: {seq.length} bp; Topology: {seq.topology}; Format: {seq.source_format}"
            if latest_ver:
                excerpt += f"; Latest revision: v{latest_ver.version_number} ({latest_ver.operation_description or 'revision'})"
            push(
                s,
                "sequence",
                seq.id,
                seq.id,
                seq.name,
                None,
                seq.project_id,
                excerpt,
                {"length": seq.length, "topology": seq.topology, "latest_version": latest_ver.version_number if latest_ver else None},
            )
            if latest_ver and ("revision" in q_lower or "version" in q_lower):
                push(
                    s,
                    "sequence_revision",
                    latest_ver.id,
                    f"v{latest_ver.version_number}",
                    f"{seq.name} Revision {latest_ver.version_number}",
                    None,
                    seq.project_id,
                    f"Sequence: {seq.name} ({seq.id}); Version: v{latest_ver.version_number}; Snapshot length: {len(latest_ver.sequence_snapshot or '')} bp; Operation: {latest_ver.operation_description or 'N/A'}",
                    {"sequence_id": seq.id, "version_number": latest_ver.version_number},
                )

    # 3. Physical Samples
    if want_samples or codes:
        stmt = select(SampleRecord).where(SampleRecord.project_id.in_(scope))
        if "available" in q_lower:
            stmt = stmt.where(SampleRecord.status == "available")
        elif "depleted" in q_lower:
            stmt = stmt.where(SampleRecord.status == "depleted")
        elif "reserved" in q_lower:
            stmt = stmt.where(SampleRecord.status == "reserved")
        rows = (await db.execute(stmt.order_by(SampleRecord.updated_at.desc()).limit(50))).scalars().all()
        for smp in rows:
            blob = f"{smp.sample_code} {smp.name} {smp.description or ''} {smp.sample_type} {smp.status}"
            s = match_score(blob)
            if s == 0 and not (want_samples and not codes):
                continue
            if want_samples:
                s += 1
            excerpt = f"Type: {smp.sample_type}; Status: {smp.status}; Quantity: {smp.quantity} {smp.quantity_unit}"
            if smp.concentration is not None:
                excerpt += f"; Conc: {smp.concentration} {smp.concentration_unit or ''}"
            if smp.sequence_revision_number is not None:
                excerpt += f"; Pinned seq rev: v{smp.sequence_revision_number}"
            if smp.description:
                excerpt += f"; Notes: {smp.description}"
            push(
                s,
                "sample",
                smp.id,
                smp.sample_code,
                smp.name,
                smp.status,
                smp.project_id,
                excerpt,
                {
                    "sample_type": smp.sample_type,
                    "registry_entity_id": smp.registry_entity_id,
                    "sequence_revision_number": smp.sequence_revision_number,
                },
            )

    # 4. Notebook Entries & Experiment Results
    if want_notebook or codes:
        stmt = select(NotebookEntryRecord).where(NotebookEntryRecord.project_id.in_(scope))
        if "completed" in q_lower:
            stmt = stmt.where(NotebookEntryRecord.status.in_(("completed", "reviewed")))
        rows = (await db.execute(stmt.order_by(NotebookEntryRecord.updated_at.desc()).limit(50))).scalars().all()
        for nb in rows:
            blob = f"{nb.entry_code} {nb.title} {nb.summary or ''} {nb.entry_type} {nb.status}"
            s = match_score(blob)
            if s == 0 and not (want_notebook and not codes):
                continue
            if want_notebook:
                s += 1
            excerpt = f"Type: {nb.entry_type}; Status: {nb.status}"
            if nb.protocol_id:
                excerpt += f"; Protocol ID: {nb.protocol_id}"
                if nb.protocol_version is not None:
                    excerpt += f" (v{nb.protocol_version})"
            if nb.summary:
                excerpt += f"; Summary: {nb.summary}"
            push(
                s,
                "notebook_entry",
                nb.id,
                nb.entry_code,
                nb.title,
                nb.status,
                nb.project_id,
                excerpt,
                {
                    "entry_type": nb.entry_type,
                    "protocol_id": nb.protocol_id,
                    "protocol_version": nb.protocol_version,
                },
            )
            if s >= 3 or "result" in q_lower:
                res_rows = (
                    await db.execute(
                        select(ExperimentResultRecord)
                        .where(ExperimentResultRecord.entry_id == nb.id)
                        .order_by(ExperimentResultRecord.created_at.desc())
                        .limit(5)
                    )
                ).scalars().all()
                for res in res_rows:
                    push(
                        s,
                        "experiment_result",
                        res.id,
                        nb.entry_code,
                        f"{res.name} (from {nb.entry_code})",
                        nb.status,
                        nb.project_id,
                        f"Result type: {res.result_type}; Unit: {res.unit or 'N/A'}; Notes: {res.notes or 'N/A'}",
                        {"entry_id": nb.id, "result_type": res.result_type},
                    )
            if codes and nb.entry_code.upper() in codes:
                nb_links = (
                    await db.execute(
                        select(NotebookEntityLinkRecord).where(NotebookEntityLinkRecord.entry_id == nb.id)
                    )
                ).scalars().all()
                for lnk in nb_links:
                    if lnk.registry_entity_id:
                        ent = await db.get(RegistryEntityRecord, lnk.registry_entity_id)
                        if ent and ent.project_id in scope:
                            rev_txt = f" (pinned rev v{lnk.sequence_revision_number})" if lnk.sequence_revision_number else ""
                            push(
                                8,
                                "registry_entity",
                                ent.id,
                                ent.registry_id,
                                ent.name,
                                ent.status,
                                ent.project_id,
                                f"Linked to {nb.entry_code} as {lnk.relationship_type}{rev_txt}",
                                {"sequence_revision_number": lnk.sequence_revision_number},
                            )

    # 5. Protocols (strictly project- or accessible-org-scoped)
    if want_protocols or codes:
        org_ids = set(
            (
                await db.execute(
                    select(ProjectRecord.organization_id).where(
                        ProjectRecord.id.in_(scope),
                        ProjectRecord.organization_id.is_not(None),
                    )
                )
            ).scalars().all()
        )
        proto_cond = ProtocolRecord.project_id.in_(scope)
        if not project_id:
            global_cond = ProtocolRecord.project_id.is_(None) & (
                ProtocolRecord.organization_id.is_(None)
                if not org_ids
                else or_(ProtocolRecord.organization_id.is_(None), ProtocolRecord.organization_id.in_(list(org_ids)))
            )
            proto_cond = or_(proto_cond, global_cond)
        rows = (
            await db.execute(select(ProtocolRecord).where(proto_cond).order_by(ProtocolRecord.updated_at.desc()).limit(30))
        ).scalars().all()
        for p in rows:
            blob = f"{p.protocol_code} {p.name} {p.description or ''} {p.category or ''} {p.status}"
            s = match_score(blob)
            if s == 0 and not (want_protocols and not codes):
                continue
            if want_protocols:
                s += 1
            excerpt = f"Version: v{p.version_number}; Status: {p.status}; Category: {p.category or 'general'}"
            if p.description:
                excerpt += f"; Description: {p.description}"
            push(
                s,
                "protocol",
                p.id,
                p.protocol_code,
                p.name,
                p.status,
                p.project_id,
                excerpt,
                {"version_number": p.version_number, "category": p.category},
            )

    # 6. Workflow Runs & Tasks
    if want_workflows or codes:
        stmt = select(WorkflowRunRecord).where(WorkflowRunRecord.project_id.in_(scope))
        if "fail" in q_lower:
            stmt = stmt.where(WorkflowRunRecord.status == "failed")
        elif "completed" in q_lower:
            stmt = stmt.where(WorkflowRunRecord.status == "completed")
        rows = (await db.execute(stmt.order_by(WorkflowRunRecord.updated_at.desc()).limit(40))).scalars().all()
        for w in rows:
            blob = f"{w.run_code} {w.name} {w.description or ''} {w.status}"
            s = match_score(blob)
            if s == 0 and not (want_workflows and not codes):
                continue
            if want_workflows:
                s += 1
            excerpt = f"Status: {w.status}; Template version: v{w.workflow_template_version or '?'}"
            if w.description:
                excerpt += f"; Description: {w.description}"
            push(
                s,
                "workflow_run",
                w.id,
                w.run_code,
                w.name,
                w.status,
                w.project_id,
                excerpt,
                {"workflow_template_version": w.workflow_template_version},
            )
            if "fail" in q_lower or "task" in q_lower or "validation" in q_lower or (codes and w.run_code.upper() in codes):
                t_stmt = select(WorkflowTaskRecord).where(WorkflowTaskRecord.workflow_run_id == w.id)
                if "fail" in q_lower:
                    t_stmt = t_stmt.where(WorkflowTaskRecord.status.in_(("failed", "blocked")))
                tasks = (await db.execute(t_stmt.order_by(WorkflowTaskRecord.position.asc()).limit(10))).scalars().all()
                for t in tasks:
                    t_excerpt = f"Run: {w.run_code}; Type: {t.task_type}; Status: {t.status}"
                    if t.failure_reason:
                        t_excerpt += f"; Failure reason: {t.failure_reason}"
                    push(
                        s + (3 if t.status == "failed" else 0),
                        "workflow_task",
                        t.id,
                        t.task_code,
                        t.name,
                        t.status,
                        w.project_id,
                        t_excerpt,
                        {"workflow_run_id": w.id, "task_type": t.task_type},
                    )
                wf_links = (
                    await db.execute(
                        select(WorkflowEntityLinkRecord).where(WorkflowEntityLinkRecord.workflow_run_id == w.id)
                    )
                ).scalars().all()
                for lnk in wf_links:
                    if lnk.sequence_revision_number is not None and lnk.sequence_id:
                        seq = await db.get(SequenceRecord, lnk.sequence_id)
                        if seq and seq.project_id in scope:
                            push(
                                s,
                                "sequence",
                                seq.id,
                                seq.id,
                                seq.name,
                                None,
                                seq.project_id,
                                f"Linked to workflow {w.run_code} ({lnk.relationship_type}) at pinned rev v{lnk.sequence_revision_number}",
                                {"workflow_run_id": w.id, "sequence_revision_number": lnk.sequence_revision_number},
                            )

    # Sort descending by relevance score and cap
    scored.sort(key=lambda pair: pair[0], reverse=True)
    # If the user asked for a specific code that doesn't exist in authorized scope, return empty
    # so the assistant honestly reports insufficient evidence instead of dumping unrelated records.
    if codes and scored and scored[0][0] < 8:
        return scope, []

    citations: List[AiCitationDTO] = []
    for idx, (_, cit) in enumerate(scored[:max_records], start=1):
        cit.citation_key = f"CIT-{idx}"
        citations.append(cit)
    return scope, citations
