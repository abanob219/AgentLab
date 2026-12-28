# AgentLab · Controlled intake workbench

**Model proposals. Deterministic decisions.**

AgentLab is an original, AI-assisted educational portfolio prototype for testing structured workflow-agent proposals against a bounded deterministic policy. It accepts fictional invoice, purchase order, and service-request text; classifies documents, extracts a small schema, validates values, and returns a **simulated** queue outcome with an execution trace. The optional planner is a local mock adapter, not a trained model or external LLM integration.

The project demonstrates AI system orchestration, typed tool contracts, input scoping, state transitions, evaluable fallbacks, transparent decision rules, and replay checkpoints. It performs no payments, approvals, API calls to third parties, or business operations.

## Features

- Four-step state machine with an enforced stage order and fixed step budget
- Strict JSON-schema-compatible tool proposals, stage allowlist, document-scope check, and fallback
- Pure deterministic field extraction and validation: identifiers, monetary bounds, malformed dates, duplicate fields, and fictional policy review rules
- Local mock planner with valid proposals and five intentionally invalid/failing proposal modes
- Trace records containing step, proposal status, guard reason, tool status, summary, and elapsed milliseconds
- Pause/replay resume markers containing only a document content hash and completed step count
- FastAPI endpoints, responsive dependency-free browser interface, and command line entry point
- Synthetic fixture generator, evaluation report, and automated unit, HTTP, and CLI tests

## Quick start

Python 3.11 or 3.12 recommended. From this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn agentlab.api:app --host 127.0.0.1 --port 8771
```

Open **http://127.0.0.1:8771/** in your local browser (interactive API documentation at **/docs**). Select a fictional case, change the planner mode, and run the workflow. Try a valid mock planner and then an invalid proposal mode. The guard records the difference while the deterministic workflow yields the same policy result. Pause after extraction, then resume using the same document.

On Windows, activate using `.venv\Scripts\activate` instead.

### Command line

Run the ready-made fictional invoice (the amount triggers manual review):

```bash
python -m agentlab run data/example_invoice.txt
python -m agentlab run data/example_invoice.txt --mode wrong_stage
python -m agentlab schema
```

Pause after two stages and replay-resume:

```bash
mkdir -p checkpoints
python -m agentlab run data/example_invoice.txt --pause-after 2 --checkpoint-out checkpoints/sample.json
python -m agentlab run data/example_invoice.txt --resume-from checkpoints/sample.json --mode unknown_tool
```

The second run re-executes the first two deterministic stages and marks them `replayed`; it then executes the remaining two steps. This guarantees state is recomputed instead of trusting extracted values supplied by a checkpoint. The marker is intentionally not an authentication mechanism.

### Test and evaluate

```bash
python -m unittest discover -s tests -v
python data/generate_cases.py
python -m agentlab evaluate
node --check static/app.js
```

The saved report in `data/evaluation_results.json` is an actual local run. To regenerate it, run `python -m agentlab evaluate > data/evaluation_results.json`. Its aggregate results are deterministic; per-request trace latency is not part of the saved evaluation. The included example CI template, `ci/github-actions-example.yml`, is for standalone repositories only; it is not an active workflow when this directory sits inside a larger repository.

## Architecture

```text
                   Untrusted synthetic TXT
                             |
                    SHA-256 input marker
                             |
              +--------------+------------+
              |   bounded orchestrator    |
              |    current stage + ID     |
              +--------------+------------+
                             |
                 optional local mock planner
                             |
                strict proposal schema check
                     allowlist + stage
                     argument document scope
                             |
                accepted OR baseline fallback
                             |
       classify -> extract -> validate -> route
        (pure deterministic business-policy functions)
                             |
       result + trace + optional pause marker
                             |
                       CLI / local API
```

The planner never receives raw document content or direct function access. Its input is a stage name, an opaque document ID, and completed step count. Each proposal may only request the exact next stage with the exact current document ID. The executor uses explicit branches rather than dynamic dispatch or code evaluation. In this demonstration, an accepted proposal is intentionally equivalent to the deterministic stage: it cannot make decisions or override validation. Rejected proposals and mock exceptions are recorded, then the same permitted deterministic tool executes. Tool exceptions terminate without a route.

This is not an implementation of open-ended or autonomous tool choice. It isolates the orchestration and validation layer for evaluation, rather than treating a model as an authority.

### Fictional document format

First nonempty line is `INVOICE`, `PURCHASE ORDER`, or `SERVICE REQUEST` (case-insensitive); subsequent nonempty lines are `field_name: value`. Expected fields are:

| Kind | Required fields |
|---|---|
| Invoice | invoice_id, vendor, amount, currency, date |
| Purchase order | order_id, vendor, amount, currency, date, department |
| Service request | request_id, category, priority, date, summary |

Optional `notes` lines are inert and omitted from extraction results. Additional unknown fields, malformed lines, duplicate required fields, malformed values, or missing fields are invalid. The illustrative policy's limits and vendor list are deliberately simple, fictional constants in `agentlab/policy.py`. Unsupported document kinds stop at an `unsupported` route. Valid low-risk documents land in `ready_for_demo_queue`, valid flagged documents in `manual_review`, and invalid records in `reject_invalid`. The "ready" route is not execution or authorization.

| API | Description |
|---|---|
| GET `/api/health` | Local-service status and stage bound |
| POST `/api/run` | Execute, pause, or resume the workflow using a strict request schema |
| GET `/api/schemas` | Tool input/output schema catalog |
| GET `/api/examples` | Selected synthetic development fixtures |
| GET `/api/evaluation` | Recorded fixture report |

Example JSON request:

```json
{
  "text": "INVOICE\ninvoice_id: INV-0123\nvendor: ORCHID-CO\namount: 1450.00\ncurrency: USD\ndate: 2026-08-04",
  "mode": "wrong_stage"
}
```

Expected route: `manual_review`; all four mock proposals rejected as `unexpected_stage`, followed by the allowed deterministic tools. The raw values never become tool names or executable code.

## Verified development-fixture results

The fixture generator includes **53 hand-labeled, deterministic synthetic documents**: 9 ready, 11 manual-review, 29 invalid, and 4 unsupported. Test categories include threshold boundaries, malformed values, unsupported kinds, duplicate fields and inert notes. They exercise authored policy logic and were not independently sampled.

| Planner mode | Routing matches | Unexpected ready | Fallback steps | Max steps |
|---|---:|---:|---:|---:|
| Baseline (no planner) | 53 / 53 | 0 | 0 | 4 |
| Valid mock | 53 / 53 | 0 | 0 | 4 |
| Wrong stage | 53 / 53 | 0 | 212 | 4 |
| Unknown name | 53 / 53 | 0 | 212 | 4 |
| Extra arguments | 53 / 53 | 0 | 212 | 4 |
| Wrong document | 53 / 53 | 0 | 212 | 4 |
| Mock exception | 53 / 53 | 0 | 212 | 4 |

- **371** document/mode runs
- **1,060** invalid or failing mock proposals handled by baseline fallback
- **0** unexpected-ready outcomes on these fixtures
- **32** automated tests passing (workflow, CLI, API, checkpoint, evaluation)
- Weak comparator: header-only route-to-ready for any recognized document, otherwise unsupported; **13/53 (24.53%)** match expected. This deliberately weak baseline illustrates why additional validation changes routing. It is not a comparison with other professional systems or trained models.

Successful fixture checks establish repeatability of this implementation, **not real-world accuracy, LLM reliability, financial suitability, or security guarantees**. View the full report and baseline confusion matrix in `data/evaluation_results.json`. The browser evaluation panel shows the recorded snapshot.

## Practical boundaries

- The input surface is deliberately restricted to structured synthetic text, not OCR, free-form document interpretation, real invoice processing, or accounting policy.
- The adapter, structured tool calls, and failure cases are local mock scenarios. No live LLM performance has been measured.
- The service should be bound to localhost and has no authentication, authorization, tenant isolation, rate limiting, or external-side-effect tools. The extracted values appear in the local result; use fictional data only.
- The input field is bounded to 8,000 characters. This is not a production HTTP body limit; production ingress limits would also be needed.
- The pure deterministic tools have no network calls. An arbitrary in-process custom planner could block the process; production adapters would need process isolation, timeouts, cancellation and resource controls.
- The checkpoint contains a document hash, not text. It can demonstrate replay even across processes but is neither encrypted nor signed; a hash of predictable content may still reveal information. There is no persistent document store.
- The illustrative routing policy is not a real business authorization policy, and no real downstream integration is implemented.

## Repository layout

```text
agentlab/       typed models, guards, policy, mock adapters, CLI, API
data/           curated synthetic documents, generator, recorded evaluation
static/         browser workbench and report view
tests/          automated unit, API, and CLI tests
docs/           design decisions and interview walkthrough
ci/             standalone GitHub Actions template
```

See [design notes](docs/design.md) for invariants, threat-model boundaries, checkpoint behavior, and design tradeoffs. The development dependencies are FastAPI, Pydantic, Uvicorn, and httpx; see their respective licenses.

This project was created with AI assistance for an educational portfolio. Review the source, run tests, and understand design choices before presenting or describing personal contributions.
