import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from pydantic import ValidationError
from agentlab import policy
from agentlab.api import app
from agentlab.contracts import (RunRequest, Checkpoint, Outcome, STAGES, MAX_STEPS,
                                 MAX_DOCUMENT_CHARS, schema_catalog)
from agentlab.engine import run, proposal_guard
from agentlab.evaluation import evaluate, MODES

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = (ROOT / "data/example_invoice.txt").read_text()
READY = SAMPLE.replace("1450.00","25.00")
CASE_FILE = ROOT / "data/cases.json"

class TestWorkflow(unittest.TestCase):
    def test_baseline_has_four_ordered_steps(self):
        r=run(RunRequest(text=READY))
        self.assertEqual([x.stage for x in r.trace],list(STAGES))
        self.assertEqual([x.step for x in r.trace],[1,2,3,4])
        self.assertEqual(r.status,"completed")
        self.assertEqual(r.routing.outcome,Outcome.READY)
        self.assertTrue(r.routing.simulated_only)
    def test_valid_mock_proposals(self):
        r=run(RunRequest(text=READY,mode="mock"))
        self.assertTrue(all(e.proposal=="accepted" for e in r.trace))
    def test_wrong_stage_never_executes_wrong_tool(self):
        r=run(RunRequest(text=READY,mode="wrong_stage"))
        self.assertTrue(all(e.guard_reason=="unexpected_stage" for e in r.trace))
        self.assertEqual([e.stage for e in r.trace],list(STAGES))
        self.assertEqual(r.routing.outcome,Outcome.READY)
    def test_unregistered_tool_rejected(self):
        r=run(RunRequest(text=SAMPLE,mode="unknown_tool"))
        self.assertTrue(all(e.guard_reason=="tool_not_allowlisted" for e in r.trace))
        self.assertEqual(r.routing.outcome,Outcome.REVIEW)
    def test_extra_argument_rejected(self):
        r=run(RunRequest(text=SAMPLE,mode="extra_argument"))
        self.assertTrue(all(e.guard_reason=="invalid_tool_call_schema" for e in r.trace))
    def test_scope_mismatch_rejected(self):
        r=run(RunRequest(text=SAMPLE,mode="wrong_document"))
        self.assertTrue(all(e.guard_reason=="document_scope_mismatch" for e in r.trace))
    def test_adapter_failure_falls_back(self):
        r=run(RunRequest(text=SAMPLE,mode="adapter_error"))
        self.assertTrue(all(e.proposal=="adapter_error" for e in r.trace))
        self.assertEqual(r.routing.outcome,Outcome.REVIEW)
    def test_malformed_adapter_object(self):
        self.assertEqual(proposal_guard({"name":123},STAGES[0],"doc-"+"1"*20),"invalid_tool_call_schema")
    def test_invalid_when_duplicate_field(self):
        r=run(RunRequest(text=READY+"amount: 1000000"))
        self.assertEqual(r.routing.outcome,Outcome.INVALID)
        self.assertIn("duplicate_field:amount",r.validation.errors)
    def test_invalid_beats_manual_review(self):
        r=run(RunRequest(text=SAMPLE.replace("USD","BAD")))
        self.assertEqual(r.routing.outcome,Outcome.INVALID)
        self.assertIn("unsupported_currency",r.validation.errors)
        self.assertIn("amount_above_review_threshold",r.validation.review_reasons)
    def test_unknown_header_supported_as_unsupported(self):
        r=run(RunRequest(text="Greeting\nnotes: synthetic"))
        self.assertEqual(r.routing.outcome,Outcome.UNSUPPORTED)
    def test_untrusted_note_is_not_used_or_returned(self):
        marker = "fictional-note-do-not-return-this-string"
        r=run(RunRequest(text=SAMPLE+"notes: "+marker,mode="mock"))
        self.assertTrue(r.extraction.notes_present)
        self.assertEqual(r.routing.outcome,Outcome.REVIEW)
        self.assertNotIn(marker,r.model_dump_json())
    def test_unknown_field_diagnostics_generic(self):
        marker = "test_field_marker"
        r=run(RunRequest(text=READY+marker+": example"))
        self.assertEqual(r.routing.outcome,Outcome.INVALID)
        self.assertNotIn(marker,r.model_dump_json())
    def test_headers_allowed_only_in_first_line(self):
        r=run(RunRequest(text="MEMO\nINVOICE\n"+READY))
        self.assertEqual(r.routing.outcome,Outcome.UNSUPPORTED)
    def test_strict_amount_and_date(self):
        for amount in ("-1","1e2","NaN","1.001","00005","1000000.01"):
            r=run(RunRequest(text=READY.replace("25.00",amount)))
            self.assertEqual(r.routing.outcome,Outcome.INVALID,amount)
        r=run(RunRequest(text=READY.replace("2026-08-04","2026-02-30")))
        self.assertEqual(r.routing.outcome,Outcome.INVALID)
    def test_no_route_before_terminal(self):
        for n in (1,2,3):
            r=run(RunRequest(text=SAMPLE,pause_after=n))
            self.assertEqual(r.status,"paused")
            self.assertIsNone(r.routing)
            self.assertEqual(r.checkpoint.completed_steps,n)
            self.assertEqual(len(r.trace),n)
            self.assertNotIn("1450",r.checkpoint.model_dump_json())
    def test_checkpoint_replay_resume(self):
        paused=run(RunRequest(text=SAMPLE,pause_after=2))
        resumed=run(RunRequest(text=SAMPLE,mode="unknown_tool",resume_from=paused.checkpoint))
        self.assertEqual(resumed.routing,run(RunRequest(text=SAMPLE)).routing)
        self.assertEqual([e.proposal for e in resumed.trace],["replayed","replayed","rejected","rejected"])
        self.assertLessEqual(len(resumed.trace),MAX_STEPS)
    def test_checkpoint_requires_same_document(self):
        checkpoint=run(RunRequest(text=SAMPLE,pause_after=2)).checkpoint
        with self.assertRaisesRegex(ValueError,"checkpoint_document_mismatch"):
            run(RunRequest(text=READY,resume_from=checkpoint))
    def test_cannot_resume_to_earlier_pause(self):
        checkpoint=run(RunRequest(text=SAMPLE,pause_after=2)).checkpoint
        with self.assertRaisesRegex(ValueError,"pause_must_follow_checkpoint"):
            run(RunRequest(text=SAMPLE,resume_from=checkpoint,pause_after=1))
    def test_checkpoint_contains_nothing_but_marker(self):
        checkpoint=run(RunRequest(text=SAMPLE,pause_after=2)).checkpoint
        self.assertEqual(set(checkpoint.model_dump()),{"version","document_sha256","completed_steps"})
        with self.assertRaises(ValidationError):
            Checkpoint.model_validate({**checkpoint.model_dump(),"routing":"forged"})
    def test_tool_failure_stops_no_route(self):
        with patch.object(policy,"validate",side_effect=RuntimeError("private-exception-text")):
            r=run(RunRequest(text=READY))
        self.assertEqual(r.status,"error")
        self.assertEqual(len(r.trace),3)
        self.assertEqual(r.trace[-1].tool_status,"error")
        self.assertNotIn("private-exception-text",r.model_dump_json())
        self.assertIsNone(r.routing)
    def test_schema_bounds(self):
        for kwargs in ({"text":""},{"text":"z"*(MAX_DOCUMENT_CHARS+1)},{"text":READY,"pause_after":4},
                       {"text":READY,"mode":"remote"},{"text":READY,"unknown":1}):
            with self.assertRaises(ValidationError):
                RunRequest.model_validate(kwargs)
    def test_tool_schemas_are_strict(self):
        self.assertEqual([x["name"] for x in schema_catalog()],list(STAGES))
        for s in schema_catalog():
            self.assertEqual(s["input_schema"]["additionalProperties"],False)
            self.assertEqual(set(s["input_schema"]["properties"]),{"document_id"})
    def test_evaluation_fixture_expectations_and_guard(self):
        r=evaluate(CASE_FILE)
        self.assertEqual(r["cases"],53)
        self.assertEqual(r["runs"],53*len(MODES))
        self.assertEqual(r["failures"],[])
        for mode,result in r["per_mode"].items():
            self.assertEqual(result["max_steps"],4)
            self.assertEqual(result["unexpected_ready_count"],0)
            self.assertEqual(result["routing_accuracy"],1.0)
            if mode not in ("mock","baseline"):
                self.assertEqual(result["fallback_steps"],53*4)
    def test_evaluation_snapshot_reproducible(self):
        self.assertEqual(evaluate(CASE_FILE),json.loads((ROOT/"data/evaluation_results.json").read_text()))

class TestAPI(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)
    def test_home_static_and_health(self):
        for endpoint in ("/","/static/style.css","/static/app.js","/api/health","/api/schemas","/api/examples","/api/evaluation"):
            self.assertEqual(self.client.get(endpoint).status_code,200,endpoint)
        self.assertIn("AgentLab",self.client.get("/").text)
        self.assertTrue(self.client.get("/api/health").json()["local_simulation"])
    def test_run_api_valid(self):
        result=self.client.post("/api/run",json={"text":READY,"mode":"mock"})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["routing"]["outcome"],Outcome.READY.value)
    def test_schema_rejection_does_not_echo_input(self):
        r=self.client.post("/api/run",json={"text":"private-placeholder","unknown":True})
        self.assertEqual(r.status_code,422)
        self.assertNotIn("private-placeholder",r.text)
    def test_api_pause_resume(self):
        begin=self.client.post("/api/run",json={"text":SAMPLE,"pause_after":2}).json()
        result=self.client.post("/api/run",json={"text":SAMPLE,"mode":"wrong_stage","resume_from":begin["checkpoint"]})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["routing"]["outcome"],Outcome.REVIEW.value)
        self.assertEqual(result.json()["trace"][0]["proposal"],"replayed")
    def test_api_wrong_checkpoint(self):
        begin=self.client.post("/api/run",json={"text":SAMPLE,"pause_after":2}).json()
        r=self.client.post("/api/run",json={"text":READY,"resume_from":begin["checkpoint"]})
        self.assertEqual(r.status_code,400)
        self.assertEqual(r.json(),{"detail":"invalid_checkpoint_or_pause"})

class TestCLI(unittest.TestCase):
    def test_entrypoint_pause_resume(self):
        with tempfile.TemporaryDirectory() as temp:
            checkpoint=Path(temp)/"checkpoint.json"
            begin=subprocess.run([sys.executable,"-m","agentlab","run","data/example_invoice.txt",
                "--pause-after","2","--checkpoint-out",str(checkpoint)],cwd=ROOT,
                capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(begin.stdout)["status"],"paused")
            resumed=subprocess.run([sys.executable,"-m","agentlab","run","data/example_invoice.txt",
                "--resume-from",str(checkpoint),"--mode","wrong_document"],cwd=ROOT,
                capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(resumed.stdout)["routing"]["outcome"],Outcome.REVIEW.value)
    def test_entrypoint_stdin(self):
        result=subprocess.run([sys.executable,"-m","agentlab","run","-"],input=READY,cwd=ROOT,
            capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(result.stdout)["routing"]["outcome"],Outcome.READY.value)

if __name__ == "__main__":
    unittest.main()
