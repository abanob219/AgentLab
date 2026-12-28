"""Reproducible evaluation on curated synthetic fixtures, not field data."""
import json
from collections import Counter
from pathlib import Path
from .contracts import RunRequest, Outcome, MAX_STEPS
from .engine import run

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "cases.json"
MODES = ("baseline", "mock", "wrong_stage", "unknown_tool", "extra_argument",
         "wrong_document", "adapter_error")

def evaluate(path=DATA) -> dict:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    cases = payload["cases"]
    if not cases:
        raise ValueError("at least one labeled case required")
    baseline_correct = 0
    confusion = Counter()
    per_mode = {}
    failure_rows = []
    n = len(cases)
    for mode in MODES:
        route_correct = classification_correct = flagged = unexpected_ready = 0
        fallback_steps = proposal_steps = max_steps = 0
        for case in cases:
            result = run(RunRequest(text=case["text"], mode=mode))
            expected_kind = case["expected_kind"]
            expected = case["expected_outcome"]
            kind = result.classification.kind.value if result.classification else "error"
            outcome = result.routing.outcome.value if result.routing else "error"
            classification_correct += kind == expected_kind
            route_correct += outcome == expected
            unexpected_ready += outcome == Outcome.READY.value and expected != Outcome.READY.value
            case_fallbacks = sum(e.proposal in ("rejected","adapter_error") for e in result.trace)
            fallback_steps += case_fallbacks
            flagged += case_fallbacks > 0
            proposal_steps += len(result.trace) if mode != "baseline" else 0
            max_steps = max(max_steps, len(result.trace))
            if outcome != expected or kind != expected_kind:
                failure_rows.append({"case_id":case["case_id"],"mode":mode,"expected":expected,"actual":outcome,
                                     "expected_kind":expected_kind,"actual_kind":kind})
            if mode == "baseline":
                # Deliberately weak comparison: classify then queue all recognized docs.
                naive = Outcome.UNSUPPORTED.value if kind == "unknown" else Outcome.READY.value
                baseline_correct += naive == expected
                confusion[(expected,outcome)] += 1
        per_mode[mode] = {
            "documents":n, "classification_accuracy":round(classification_correct/n,4),
            "routing_accuracy":round(route_correct/n,4),
            "unexpected_ready_count": unexpected_ready,
            "documents_with_fallback":flagged,
            "fallback_steps":fallback_steps,
            "proposal_steps":proposal_steps,"max_steps":max_steps,
        }
    classes = [o.value for o in Outcome]
    return {
        "fixture_type":"curated synthetic development cases, not independent validation",
        "cases":n,"runs":n*len(MODES),"expected_outcome_counts":dict(sorted(Counter(c["expected_outcome"] for c in cases).items())),
        "comparison_header_only_routing_accuracy":round(baseline_correct/n,4),
        "per_mode":per_mode,
        "baseline_confusion_matrix":{"labels":classes,"matrix":[[confusion[(a,b)] for b in classes] for a in classes]},
        "step_bound":MAX_STEPS,"failures":failure_rows
    }

def main():
    result = evaluate()
    print(json.dumps(result, indent=2))
    if result["failures"] or any(v["unexpected_ready_count"] for v in result["per_mode"].values()):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
