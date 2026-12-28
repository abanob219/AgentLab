"""Versioned interfaces shared by the orchestrator, adapters, CLI and API."""
from enum import Enum
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

class DocumentKind(str, Enum):
    INVOICE = "invoice"
    PURCHASE_ORDER = "purchase_order"
    SERVICE_REQUEST = "service_request"
    UNKNOWN = "unknown"

class Outcome(str, Enum):
    READY = "ready_for_demo_queue"
    REVIEW = "manual_review"
    INVALID = "reject_invalid"
    UNSUPPORTED = "unsupported"

STAGES = ("classify_document", "extract_fields", "validate_record", "route_record")
MAX_STEPS = len(STAGES)
CONTRACT_VERSION = 1
MAX_DOCUMENT_CHARS = 8_000

class ToolArguments(StrictModel):
    document_id: str = Field(pattern=r"^doc-[a-f0-9]{20}$")

class ToolCall(StrictModel):
    # Any string is accepted at this boundary, then checked against the allowlist.
    name: str = Field(min_length=1, max_length=80)
    arguments: ToolArguments

class Classification(StrictModel):
    kind: DocumentKind
    reason: str = Field(max_length=120)

class Extraction(StrictModel):
    fields: dict[str, str]
    duplicate_fields: tuple[str, ...]
    unknown_fields: tuple[str, ...]
    malformed_lines: int = Field(ge=0)
    notes_present: bool

class Validation(StrictModel):
    errors: tuple[str, ...] = ()
    review_reasons: tuple[str, ...] = ()

class Routing(StrictModel):
    outcome: Outcome
    reasons: tuple[str, ...]
    simulated_only: Literal[True] = True

class TraceEvent(StrictModel):
    step: int = Field(ge=1, le=MAX_STEPS)
    stage: str
    proposal: Literal["baseline", "accepted", "rejected", "adapter_error", "replayed"]
    guard_reason: str | None = None
    tool_status: Literal["ok", "error"]
    duration_ms: float = Field(ge=0)
    result_summary: str

class Checkpoint(StrictModel):
    version: Literal[1] = CONTRACT_VERSION
    document_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    completed_steps: int = Field(ge=1, le=MAX_STEPS-1)

class RunResult(StrictModel):
    document_id: str
    status: Literal["completed", "paused", "error"]
    classification: Classification | None = None
    extraction: Extraction | None = None
    validation: Validation | None = None
    routing: Routing | None = None
    trace: tuple[TraceEvent, ...]
    checkpoint: Checkpoint | None = None

class RunRequest(StrictModel):
    text: str = Field(min_length=1, max_length=MAX_DOCUMENT_CHARS)
    mode: Literal["baseline", "mock", "wrong_stage", "unknown_tool", "extra_argument", "wrong_document", "adapter_error"] = "baseline"
    pause_after: int | None = Field(default=None, ge=1, le=MAX_STEPS-1)
    resume_from: Checkpoint | None = None

def schema_catalog() -> tuple[dict, ...]:
    """Each tool has the same narrow argument shape; outputs differ by stage."""
    outputs = (Classification, Extraction, Validation, Routing)
    descriptions = (
        "Recognize the canonical fictional document header.",
        "Parse only fields recognized for the document type.",
        "Apply deterministic field and policy checks, without external queries.",
        "Choose a simulated outcome; never perform an external operation.",
    )
    return tuple({"name": name, "description": desc,
                  "input_schema": ToolArguments.model_json_schema(),
                  "output_schema": output.model_json_schema()}
                 for name, desc, output in zip(STAGES, descriptions, outputs))
