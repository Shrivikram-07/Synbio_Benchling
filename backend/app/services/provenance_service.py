"""
Provenance and biological lineage traversal service.

Operates on `entity_relationships` and `registry_entities` using breadth-first
traversal with cycle guards to return ancestors, descendants, and related
scientific records without N+1 queries.
"""
from collections import deque
from typing import Dict, List, Set, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db_models import (
    EntityRelationshipRecord,
    RegistryEntityRecord,
    SequenceFeatureRecord,
    SequenceRecord,
    SequenceVersionRecord,
)
from app.schemas.registry import (
    EntityRelationshipDTO,
    LineageEdgeDTO,
    LineageNodeDTO,
    LineageResponseDTO,
    LinkedSequenceSummary,
    RelatedRecordsResponseDTO,
)

# Directional lineage semantics:
# For `derived_from` / `cloned_into` / `used_primer` / `experiment_input`,
#   source -> target reads as "child derived_from parent", so upstream = target.
# For `parent_of` / `has_sample` / `encodes` / `experiment_output`,
#   source -> target reads as "parent has child", so downstream = target.
UPSTREAM_OUTGOING_TYPES = {"derived_from", "cloned_into", "used_primer", "experiment_input"}
DOWNSTREAM_OUTGOING_TYPES = {"parent_of", "has_sample", "encodes", "experiment_output"}


async def _load_entities_map(
    db: AsyncSession, entity_ids: Set[str]
) -> Dict[str, RegistryEntityRecord]:
    if not entity_ids:
        return {}
    stmt = select(RegistryEntityRecord).where(RegistryEntityRecord.id.in_(entity_ids))
    res = await db.execute(stmt)
    return {row.id: row for row in res.scalars().all()}


def _serialize_relationship(
    rel: EntityRelationshipRecord,
    entities: Dict[str, RegistryEntityRecord],
) -> EntityRelationshipDTO:
    src = entities[rel.source_entity_id]
    tgt = entities[rel.target_entity_id]
    return EntityRelationshipDTO(
        id=rel.id,
        source_entity_id=src.id,
        source_registry_id=src.registry_id,
        source_name=src.name,
        source_type=src.entity_type,
        target_entity_id=tgt.id,
        target_registry_id=tgt.registry_id,
        target_name=tgt.name,
        target_type=tgt.entity_type,
        relationship_type=rel.relationship_type,
        label=rel.label,
        relationship_metadata=rel.relationship_metadata or {},
        created_by=rel.created_by,
        created_at=rel.created_at,
    )


async def build_lineage_graph(
    db: AsyncSession,
    focus_entity: RegistryEntityRecord,
    max_depth: int = 4,
) -> LineageResponseDTO:
    """
    Traverse upstream/downstream biological lineage around `focus_entity` up to
    `max_depth` hops, using BFS with cycle protection and bulk edge/node loading.
    """
    max_depth = max(1, min(8, int(max_depth)))

    # Assign semantic depth: 0 = focus, negative = upstream/parent, positive = downstream/child
    depths: Dict[str, int] = {focus_entity.id: 0}
    collected_edges: Dict[str, EntityRelationshipRecord] = {}
    frontier: deque[Tuple[str, int]] = deque([(focus_entity.id, 0)])
    visited_hop: Set[str] = {focus_entity.id}

    while frontier:
        # Process level-by-level to keep DB query count proportional to depth, not node count
        level_size = len(frontier)
        level_ids: List[str] = []
        level_depth_map: Dict[str, int] = {}
        for _ in range(level_size):
            eid, hop = frontier.popleft()
            if hop >= max_depth:
                continue
            level_ids.append(eid)
            level_depth_map[eid] = hop

        if not level_ids:
            break

        edge_stmt = select(EntityRelationshipRecord).where(
            EntityRelationshipRecord.source_entity_id.in_(level_ids)
            | EntityRelationshipRecord.target_entity_id.in_(level_ids)
        )
        edges = (await db.execute(edge_stmt)).scalars().all()

        for edge in edges:
            collected_edges[edge.id] = edge
            src_id, tgt_id, rtype = edge.source_entity_id, edge.target_entity_id, edge.relationship_type

            if src_id in level_depth_map:
                parent_depth = depths.get(src_id, 0)
                next_hop = level_depth_map[src_id] + 1
                delta = -1 if rtype in UPSTREAM_OUTGOING_TYPES else 1
                if tgt_id not in depths:
                    depths[tgt_id] = parent_depth + delta
                if tgt_id not in visited_hop and next_hop <= max_depth:
                    visited_hop.add(tgt_id)
                    frontier.append((tgt_id, next_hop))

            if tgt_id in level_depth_map:
                child_depth = depths.get(tgt_id, 0)
                next_hop = level_depth_map[tgt_id] + 1
                # Reverse direction of semantic delta
                delta = 1 if rtype in UPSTREAM_OUTGOING_TYPES else -1
                if src_id not in depths:
                    depths[src_id] = child_depth + delta
                if src_id not in visited_hop and next_hop <= max_depth:
                    visited_hop.add(src_id)
                    frontier.append((src_id, next_hop))

    all_node_ids = set(depths.keys())
    entities_map = await _load_entities_map(db, all_node_ids)

    nodes = [
        LineageNodeDTO(
            id=ent.id,
            registry_id=ent.registry_id,
            name=ent.name,
            entity_type=ent.entity_type,
            status=ent.status,
            depth=depths.get(ent.id, 0),
            sequence_id=ent.sequence_id,
            sequence_version_number=ent.sequence_version_number,
            is_focus=(ent.id == focus_entity.id),
        )
        for ent in sorted(
            entities_map.values(),
            key=lambda e: (depths.get(e.id, 0), e.entity_type, e.registry_id),
        )
    ]

    edge_dtos = [
        LineageEdgeDTO(
            id=e.id,
            source=e.source_entity_id,
            target=e.target_entity_id,
            source_registry_id=entities_map[e.source_entity_id].registry_id,
            target_registry_id=entities_map[e.target_entity_id].registry_id,
            relationship_type=e.relationship_type,
            label=e.label,
        )
        for e in collected_edges.values()
        if e.source_entity_id in entities_map and e.target_entity_id in entities_map
    ]

    return LineageResponseDTO(
        focus_entity_id=focus_entity.id,
        focus_registry_id=focus_entity.registry_id,
        max_depth=max_depth,
        nodes=nodes,
        edges=edge_dtos,
    )


async def get_related_records(
    db: AsyncSession,
    entity: RegistryEntityRecord,
) -> RelatedRecordsResponseDTO:
    """Return canonical sequence info, version history, and direct relationships for an entity."""
    out_edges = (
        await db.execute(
            select(EntityRelationshipRecord).where(
                EntityRelationshipRecord.source_entity_id == entity.id
            )
        )
    ).scalars().all()
    in_edges = (
        await db.execute(
            select(EntityRelationshipRecord).where(
                EntityRelationshipRecord.target_entity_id == entity.id
            )
        )
    ).scalars().all()

    peer_ids: Set[str] = {entity.id}
    for e in out_edges:
        peer_ids.add(e.target_entity_id)
    for e in in_edges:
        peer_ids.add(e.source_entity_id)
    entities_map = await _load_entities_map(db, peer_ids)

    seq_summary = None
    versions_list: List[Dict] = []
    if entity.sequence_id:
        seq = await db.get(SequenceRecord, entity.sequence_id)
        if seq:
            from sqlalchemy import func

            feat_cnt = int(
                (
                    await db.execute(
                        select(func.count(SequenceFeatureRecord.id)).where(
                            SequenceFeatureRecord.sequence_id == seq.id
                        )
                    )
                ).scalar()
                or 0
            )
            vers = (
                await db.execute(
                    select(SequenceVersionRecord)
                    .where(SequenceVersionRecord.sequence_id == seq.id)
                    .order_by(SequenceVersionRecord.version_number.desc())
                )
            ).scalars().all()
            latest_ver = vers[0].version_number if vers else None
            seq_summary = LinkedSequenceSummary(
                id=seq.id,
                name=seq.name,
                length=int(seq.length or len(seq.nucleotide_sequence or "")),
                topology=seq.topology,
                molecule_type=seq.molecule_type or "DNA",
                source_format=seq.source_format,
                checksum=seq.checksum,
                feature_count=feat_cnt,
                latest_version_number=latest_ver,
            )
            versions_list = [
                {
                    "id": v.id,
                    "version_number": v.version_number,
                    "length": len(v.sequence_snapshot or ""),
                    "operation_description": v.operation_description or "Sequence revision",
                    "created_at": v.created_at.isoformat() if v.created_at else None,
                    "is_pinned": (v.id == entity.sequence_version_id),
                }
                for v in vers
            ]

    # Populate linked Phase 2 ELN notebook entries (gracefully empty if table unavailable)
    notebook_entries: List[Dict] = []
    try:
        from app.services.scientific_record_link_service import ScientificRecordLinkService

        notebook_entries = await ScientificRecordLinkService.list_entries_for_entity(
            db, entity.id, sequence_id=entity.sequence_id
        )
    except Exception:
        notebook_entries = []

    # Populate linked Phase 3 physical samples (gracefully empty if table unavailable)
    samples: List[Dict] = []
    try:
        from app.services.sample_service import SampleService

        samples = await SampleService.list_samples_for_entity(db, entity.id)
    except Exception:
        samples = []

    return RelatedRecordsResponseDTO(
        entity_id=entity.id,
        registry_id=entity.registry_id,
        sequence=seq_summary,
        sequence_versions=versions_list,
        outgoing_relationships=[_serialize_relationship(e, entities_map) for e in out_edges],
        incoming_relationships=[_serialize_relationship(e, entities_map) for e in in_edges],
        notebook_entries=notebook_entries,
        samples=samples,
    )


async def would_create_lineage_cycle(
    db: AsyncSession,
    source_id: str,
    target_id: str,
    relationship_type: str,
) -> bool:
    """
    Detect whether adding a directed ancestry edge (`derived_from` or `parent_of`)
    would introduce a cycle in the lineage DAG.
    """
    if relationship_type not in ("derived_from", "parent_of"):
        return False
    if source_id == target_id:
        return True

    # Walk forward along same relationship_type from target_id looking for source_id
    seen: Set[str] = set()
    queue: deque[str] = deque([target_id])
    while queue:
        curr = queue.popleft()
        if curr == source_id:
            return True
        if curr in seen:
            continue
        seen.add(curr)
        next_nodes = (
            await db.execute(
                select(EntityRelationshipRecord.target_entity_id).where(
                    EntityRelationshipRecord.source_entity_id == curr,
                    EntityRelationshipRecord.relationship_type == relationship_type,
                )
            )
        ).scalars().all()
        for n in next_nodes:
            if n not in seen:
                queue.append(n)
    return False
