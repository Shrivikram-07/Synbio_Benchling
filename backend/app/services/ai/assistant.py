"""Orchestrator for the Phase 5 Grounded Scientific AI Assistant."""
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.ai import AiAskResponse, AiCitationDTO
from app.services.ai.provider import generate_grounded_answer, get_ai_status
from app.services.ai.retrieval import retrieve_grounded_records


def _build_retrieval_only_answer(question: str, citations: List[AiCitationDTO]) -> str:
    """Deterministic, zero-hallucination summary assembled directly from verified DB records."""
    if not citations:
        return (
            "The available SynDatax records in your authorized project scope do not contain "
            "sufficient evidence to answer this question. Try specifying a record code (e.g. PLS-00001, "
            "SMP-00001, NB-00001, WFR-00001) or broadening the search keywords."
        )
    grouped: dict[str, List[AiCitationDTO]] = {}
    for c in citations:
        grouped.setdefault(c.record_type, []).append(c)

    lines = [
        f"Found {len(citations)} authorized SynDatax record(s) relevant to your query:"
    ]
    for rtype, items in grouped.items():
        label = rtype.replace("_", " ").title()
        lines.append(f"\n**{label} ({len(items)})**")
        for item in items:
            code_str = f"`{item.code}` — " if item.code else ""
            status_str = f" [{item.status}]" if item.status else ""
            lines.append(f"- [{item.citation_key}] {code_str}{item.title}{status_str}: {item.excerpt}")

    lines.append(
        "\n_Note: Generated in retrieval-only mode directly from authorized database records. "
        "Select any citation below to inspect the source record._"
    )
    return "\n".join(lines)


async def ask_assistant(
    db: AsyncSession,
    user_id: str,
    question: str,
    project_id: Optional[str] = None,
    max_records: int = 15,
) -> AiAskResponse:
    st = get_ai_status()
    scope, citations = await retrieve_grounded_records(
        db=db,
        user_id=user_id,
        question=question,
        project_id=project_id,
        max_records=max_records,
    )

    if not citations:
        return AiAskResponse(
            question=question,
            answer=(
                "The available SynDatax records in your authorized scope do not support a reliable answer "
                "to this question. No matching Registry entities, sequences, samples, notebook entries, "
                "protocols, or workflow runs were found."
            ),
            mode="retrieval_only",
            provider=st.provider,
            model=None,
            insufficient_evidence=True,
            project_scope=scope,
            citations=[],
            retrieved_count=0,
            warning=None if st.enabled else st.message,
        )

    llm_answer, warning = await generate_grounded_answer(question, citations)
    if llm_answer:
        return AiAskResponse(
            question=question,
            answer=llm_answer,
            mode="llm_grounded",
            provider=st.provider,
            model=st.model,
            insufficient_evidence=False,
            project_scope=scope,
            citations=citations,
            retrieved_count=len(citations),
            warning=warning,
        )

    return AiAskResponse(
        question=question,
        answer=_build_retrieval_only_answer(question, citations),
        mode="retrieval_only",
        provider=st.provider,
        model=None,
        insufficient_evidence=False,
        project_scope=scope,
        citations=citations,
        retrieved_count=len(citations),
        warning=warning or (None if st.enabled else st.message),
    )
