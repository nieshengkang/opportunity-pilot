"""Resumable LangGraph ``sales_review`` skeleton (T17: start -> interrupt -> resume).

Topology (``docs/04-api/03-P3-workflow.md`` §3.1, T17 skeleton before T18 ``Send`` fan-out):

    START -> load_round_context -> collect_forms_and_wait (interrupt)
          -> finalize_round_projection -> END

Iron rules:
- ``SalesReviewGraphState`` carries only IDs, revisions, hashes and status summaries
  (validated through ``pilot.domain.workflow.validate_sales_review_state``).
- ``collect_forms_and_wait`` executes ZERO non-idempotent side effects before ``interrupt(...)``
  because LangGraph replays the node from its entry point on ``Command(resume=...)``.
- ``finalize_round_projection`` re-reads authoritative terminal ``review_rounds.status`` via
  an injected read-only loader and never mutates ``review_decisions`` or pricing rows.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Interrupt, interrupt

from pilot.domain.states import ReviewRoundStatus
from pilot.domain.workflow import (
    WorkflowContractError,
    merge_prepared_task_ids,
    validate_sales_review_state,
)

RoundOutcomeLoader = Callable[[str, str], str]

_TERMINAL_OUTCOMES = frozenset(
    {
        ReviewRoundStatus.APPROVED.value,
        ReviewRoundStatus.REJECTED.value,
        ReviewRoundStatus.EXPIRED.value,
    }
)


class SalesReviewGraphState(TypedDict):
    """LangGraph state schema aligned 1:1 with ``pilot.domain.workflow.SalesReviewState``."""

    schema_version: str
    tenant_id: str
    run_id: str
    thread_id: str
    graph_version: str
    opportunity_id: str
    quote_id: str
    quote_rev: int
    round_id: str
    round_no: int
    content_hash: str
    release_id: str | None
    price_book_id: str
    required_roles: list[str]
    task_ids: list[str]
    prepared_task_ids: Annotated[list[str], merge_prepared_task_ids]
    resolved_round_id: str | None
    outcome: str | None


def extract_interrupt_ids(raw_interrupts: Sequence[Any] | None) -> tuple[str, ...]:
    """Extract non-empty interrupt IDs from LangGraph ``__interrupt__`` or ``StateSnapshot``."""
    if not raw_interrupts:
        return ()
    ids: list[str] = []
    for item in raw_interrupts:
        if isinstance(item, Interrupt):
            intr_id = getattr(item, "id", None)
        else:
            intr_id = getattr(item, "id", None)
        if isinstance(intr_id, str) and intr_id:
            ids.append(intr_id)
    return tuple(ids)


def build_sales_review_graph(
    *,
    checkpointer: BaseCheckpointSaver[Any],
    round_outcome_loader: RoundOutcomeLoader,
) -> Any:
    """Compile a persistent ``sales_review`` graph bound to ``checkpointer``."""

    def load_round_context(state: SalesReviewGraphState) -> dict[str, Any]:
        validated = validate_sales_review_state(state)
        return {
            "required_roles": list(validated["required_roles"]),
            "task_ids": sorted(validated["task_ids"]),
        }

    def collect_forms_and_wait(state: SalesReviewGraphState) -> dict[str, Any]:
        # Strictly side-effect free before interrupt(): resumed runs replay from line 1.
        resume_payload = interrupt(
            {
                "round_id": state["round_id"],
                "task_ids": list(state["task_ids"]),
                "required_roles": list(state["required_roles"]),
                "graph_version": state["graph_version"],
            }
        )
        if not isinstance(resume_payload, Mapping) or (
            resume_payload.get("round_id") != state["round_id"]
        ):
            raise WorkflowContractError("C6", "interrupt_mismatch", "resume round_id mismatch")
        return {"resolved_round_id": state["round_id"]}

    def finalize_round_projection(state: SalesReviewGraphState) -> dict[str, Any]:
        authoritative_status = round_outcome_loader(state["tenant_id"], state["round_id"])
        if authoritative_status not in _TERMINAL_OUTCOMES:
            raise WorkflowContractError("C6", "round_not_resolved", authoritative_status)
        return {
            "resolved_round_id": state["round_id"],
            "outcome": authoritative_status,
        }

    builder: StateGraph[SalesReviewGraphState] = StateGraph(SalesReviewGraphState)
    builder.add_node("load_round_context", load_round_context)
    builder.add_node("collect_forms_and_wait", collect_forms_and_wait)
    builder.add_node("finalize_round_projection", finalize_round_projection)
    builder.add_edge(START, "load_round_context")
    builder.add_edge("load_round_context", "collect_forms_and_wait")
    builder.add_edge("collect_forms_and_wait", "finalize_round_projection")
    builder.add_edge("finalize_round_projection", END)
    return builder.compile(checkpointer=checkpointer)
