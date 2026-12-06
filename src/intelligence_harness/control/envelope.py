"""Envelopes between the controller and workers (docs/13 §2).

There is no JSON Schema for these in spec/schemas, so they are defined here.
Both forbid unknown fields: a worker cannot add graph edges, next tasks or an
``accepted`` flag (I1, I2). The only channel for new work is
``proposed_obligations``, which the controller queues for human approval (I10).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from intelligence_harness.core.models.common_schema import Locator, Scope

ResultKind = Literal["candidate", "contrary_evidence", "missing_input", "failure", "abstain"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProposedObligation(_Strict):
    predicate: str = Field(min_length=1)
    parameters: dict[str, Any]
    scope: Scope
    acceptance_policy: str | None = None
    target_node: str | None = Field(
        default=None, description="Bind to one node when several nodes share the predicate (e.g. dossier lanes)."
    )


class ResultEnvelope(_Strict):
    """What a worker returns. Validated before anything is committed."""

    task_id: str
    lease_token: int = Field(ge=1)
    kind: ResultKind
    result: dict[str, Any]
    locators: list[Locator] = Field(default_factory=list)
    proposed_obligations: list[ProposedObligation] = Field(default_factory=list)
    scope_note: str | None = None
    notes: str | None = Field(default=None, max_length=500)


class InputRef(_Strict):
    name: str  # "input:<name>" or an upstream node id
    task_id: str | None
    digest: str


class TaskEnvelope(_Strict):
    """What the controller hands a worker: everything the task may read, by digest."""

    run_id: str
    task_id: str
    lease_token: int
    node_id: str
    kind: str
    role_id: str | None
    predicate: str | None
    package_id: str
    package_digest: str
    context_policy: str
    obligation: dict[str, Any] | None
    inputs: list[InputRef]
    max_cost_usd_micros: int
    max_wall_seconds: int
