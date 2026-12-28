"""Bounded orchestrator. A proposal may select only the predetermined next tool.

Raw document content is not sent to a planner. Only the deterministic policy
functions see text; the mock planner receives stage and opaque document ID.
"""
from dataclasses import dataclass
from hashlib import sha256
from time import perf_counter
from typing import Any
from pydantic import ValidationError
from . import policy
from .adapters import Planner, PlannerContext, MockPlanner
from .contracts import (Classification, Extraction, Validation, Routing, RunResult,
    TraceEvent, ToolCall, Checkpoint, RunRequest, STAGES, MAX_STEPS)

@dataclass
class State:
    classification: Classification | None = None
    extraction: Extraction | None = None
    validation: Validation | None = None
    routing: Routing | None = None

def proposal_guard(proposal: Any, stage: str, document_id: str) -> str | None:
    try:
        call = ToolCall.model_validate(proposal)
    except (ValidationError, TypeError, ValueError):
        return "invalid_tool_call_schema"
    if call.name not in STAGES:
        return "tool_not_allowlisted"
    if call.name != stage:
        return "unexpected_stage"
    if call.arguments.document_id != document_id:
        return "document_scope_mismatch"
    return None

def _execute(stage: str, text: str, state: State) -> str:
    # Hard-coded stage transitions; no dynamic function lookup.
    if stage == STAGES[0]:
        state.classification = policy.classify(text)
        return state.classification.kind.value
    if stage == STAGES[1] and state.classification is not None:
        state.extraction = policy.extract(text, state.classification.kind)
        return f"{len(state.extraction.fields)}_fields"
    if stage == STAGES[2] and state.classification is not None and state.extraction is not None:
        state.validation = policy.validate(state.classification.kind, state.extraction)
        return f"{len(state.validation.errors)}_errors_{len(state.validation.review_reasons)}_review_flags"
    if stage == STAGES[3] and state.classification is not None and state.validation is not None:
        state.routing = policy.route(state.classification.kind, state.validation)
        return state.routing.outcome.value
    raise RuntimeError("invalid_stage_transition")

def run(request: RunRequest, planner: Planner | None = None) -> RunResult:
    text = request.text
    document_hash = sha256(text.encode("utf-8")).hexdigest()
    doc_id = "doc-" + document_hash[:20]
    replay_steps = 0
    if request.resume_from is not None:
        if request.resume_from.document_sha256 != document_hash:
            raise ValueError("checkpoint_document_mismatch")
        replay_steps = request.resume_from.completed_steps
    if request.pause_after is not None and request.pause_after <= replay_steps:
        raise ValueError("pause_must_follow_checkpoint")
    if planner is None and request.mode != "baseline":
        planner = MockPlanner(request.mode)
    state = State()
    trace = []
    checkpoint = None
    status = "completed"
    for index, stage in enumerate(STAGES):
        start = perf_counter()
        reason = None
        if index < replay_steps:
            proposal_type = "replayed"
        elif planner is None:
            proposal_type = "baseline"
        else:
            try:
                proposal = planner.propose(PlannerContext(stage, doc_id, index))
                reason = proposal_guard(proposal, stage, doc_id)
                proposal_type = "rejected" if reason else "accepted"
            except Exception:
                # Exception text could contain untrusted data. Do not return it.
                proposal_type = "adapter_error"
                reason = "planner_exception"
        try:
            summary = _execute(stage, text, state)
            tool_status = "ok"
        except Exception:
            summary = "tool_failed_closed"
            reason = "deterministic_tool_exception"
            tool_status = "error"
            status = "error"
        duration = round((perf_counter() - start) * 1000, 4)
        trace.append(TraceEvent(step=index+1, stage=stage,
            proposal=proposal_type, guard_reason=reason, tool_status=tool_status,
            duration_ms=duration, result_summary=summary))
        if status == "error":
            break
        if request.pause_after == index + 1:
            checkpoint = Checkpoint(document_sha256=document_hash, completed_steps=index+1)
            status = "paused"
            break
    # No terminal routing result can be exposed for incomplete or failed runs.
    routing = state.routing if status == "completed" else None
    return RunResult(document_id=doc_id, status=status, classification=state.classification,
        extraction=state.extraction, validation=state.validation, routing=routing,
        trace=tuple(trace), checkpoint=checkpoint)
