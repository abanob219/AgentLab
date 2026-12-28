"""Local only API and dashboard. No external network calls or persistent logs."""
from pathlib import Path
import json
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from .contracts import RunRequest, RunResult, MAX_STEPS, schema_catalog
from .engine import run

ROOT = Path(__file__).resolve().parent.parent
app = FastAPI(title="AgentLab", version="1.0.0",
    description="Fictional document intake, policy execution, and controlled planner evaluation. No external actions.")

@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc):
    # Standard errors may echo input; return a bounded category instead.
    return JSONResponse(status_code=422, content={"detail":"invalid_request_schema"})

@app.get("/api/health")
def health():
    return {"status":"ok","max_steps":MAX_STEPS,"local_simulation":True}

@app.post("/api/run", response_model=RunResult)
def execute(request: RunRequest):
    try:
        return run(request)
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid_checkpoint_or_pause") from None

@app.get("/api/schemas")
def schemas():
    return schema_catalog()

@app.get("/api/examples")
def examples():
    selected = { "invoice-amount-999.99", "invoice-review-despite-note", "invoice-duplicate-field",
                "order-bad-department", "request-priority-HIGH", "unsupported-memo" }
    cases = json.loads((ROOT / "data" / "cases.json").read_text(encoding="utf-8"))["cases"]
    return [c for c in cases if c["case_id"] in selected]

@app.get("/api/evaluation")
def evaluation_snapshot():
    return json.loads((ROOT / "data" / "evaluation_results.json").read_text(encoding="utf-8"))

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "static/index.html", media_type="text/html")

app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
