# Design notes

## Decision log

| Decision | Rationale | Tradeoff |
|---|---|---|
| Explicit four-stage state machine | Inspectable, bounded, predictable stages | Does not demonstrate free-form agent planning |
| Mock-only planner | Reproducible, no credentials or network dependency | No claims about live LLM behavior |
| Strict Pydantic contracts | Reject unknown keys and incorrect document scope | Schemas require explicit versioning as the project evolves |
| Pure policy functions | Testable and no externally observable consequences | No integrations with actual payment or business services |
| Replay-only checkpoint marker | Reconstruct state from the unchanged input rather than trusting extracted checkpoint data | Repeats earlier computation; suitable only because tools are pure |
| Recorded aggregate fixture metrics | Stable results and inspectable failure categories | Curated fixtures are authored development tests, not an independent benchmark |
| No persistence or raw note values in trace | Keep synthetic inputs local and diagnostics bounded | No audit history between sessions |

## Invariants

1. There are at most four execution events. Their order is fixed.
2. A planner proposal never selects an unregistered action, other document, or another stage. Explicit deterministic branches perform the actual work.
3. Invalid or paused runs produce no executed external action; in fact all routes, including "ready," are purely simulated.
4. A malformed record cannot produce the ready outcome; error flags take precedence over review flags.
5. Unknown document types receive the unsupported outcome.
6. Resume markers are versioned, stage-bounded, and rejected if the document hash changes. Prior work is replayed by pure tools. Checkpoint data cannot carry a precomputed route.
7. Notes cannot override policy; unknown field names are not echoed in trace diagnostics.

## Test categories

- Schema boundaries, allowed stages, mock exceptions, wrong scope, extra fields, wrong-stage proposals
- Amount boundaries, malformed amounts, invalid dates, unknown currency, missing identifiers, duplicate field diagnostics
- Pausing at any intermediate stage; same-document replay and mismatch rejection
- API response and static asset smoke tests, generic request rejection, actual CLI subprocess entry point
- Expected outcomes and unchanged aggregate report across regenerated synthetic fixtures

## Future production work

A real deployment would require independent human-labeled evaluation, richer parsers and data provenance, a separately authenticated model provider interface, timeouts and monitored resource controls, secure storage with retention policies, access-control boundaries, permission-scoped connectors, human approval for consequential external effects, trace redaction and replay safety for any side-effecting tools. Those features are outside this offline demonstration.

## Interview walkthrough

1. Run the supplied invoice and describe how the amount threshold drives manual review.
2. Switch to the wrong-stage mode. Explain how structural validation distinguishes a proposed action from executing the allowed stage; show the trace.
3. Pause and resume with the same input. Change one character, then observe the mismatch rejection.
4. Compare the deliberately weak header-only classifier to the full pipeline. Explain why a high curated-fixture score does not establish external validity.
5. Describe how to replace a mock model adapter with a bounded, tested, separately authorized interface without granting it business-policy authority.
