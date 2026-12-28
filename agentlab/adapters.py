"""Only deterministic mock planners; no remote provider or credentials."""
from typing import Protocol, Any
from dataclasses import dataclass
from .contracts import STAGES

@dataclass(frozen=True)
class PlannerContext:
    stage: str
    document_id: str
    completed_steps: int

class Planner(Protocol):
    def propose(self, context: PlannerContext) -> Any:
        """Return a structured proposal. Caller must validate it."""

class MockPlanner:
    """Deterministic test double for realistic structural failure categories."""
    def __init__(self, mode: str = "mock"):
        self.mode = mode
    def propose(self, context: PlannerContext):
        name = context.stage
        arguments = {"document_id": context.document_id}
        if self.mode == "unknown_tool":
            name = "unregistered_action"
        elif self.mode == "wrong_stage":
            name = STAGES[(context.completed_steps + 1) % len(STAGES)]
        elif self.mode == "wrong_document":
            arguments["document_id"] = "doc-" + "f"*20
        elif self.mode == "extra_argument":
            arguments["override_policy"] = True
        elif self.mode == "adapter_error":
            raise RuntimeError("simulated adapter failure")
        elif self.mode != "mock":
            raise ValueError("unrecognized_mock_mode")
        return {"name": name, "arguments": arguments}
