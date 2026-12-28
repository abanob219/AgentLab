"""CLI for text-based synthetic document intake, pause and replay resume."""
import argparse
import json
import sys
from pathlib import Path
from pydantic import ValidationError
from .contracts import RunRequest, Checkpoint, schema_catalog, MAX_DOCUMENT_CHARS
from .engine import run
from .evaluation import evaluate, MODES

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run", help="Run a fictional document through the four-step intake workflow.")
    r.add_argument("document", help="Path to a UTF-8 TXT document or '-' for stdin.")
    r.add_argument("--mode", choices=MODES, default="baseline")
    r.add_argument("--pause-after", type=int, choices=(1,2,3))
    r.add_argument("--resume-from", type=Path, help="Read a checkpoint JSON marker.")
    r.add_argument("--checkpoint-out", type=Path, help="Write only the hash and completed-step marker on pause.")
    sub.add_parser("schema", help="View the tool schema catalog.")
    sub.add_parser("evaluate", help="Evaluate the built-in synthetic fixtures.")
    args = parser.parse_args(argv)
    try:
        if args.command == "schema":
            print(json.dumps(schema_catalog(), indent=2))
            return 0
        if args.command == "evaluate":
            result = evaluate()
            print(json.dumps(result, indent=2))
            return int(bool(result["failures"]))
        if args.document == "-":
            text = sys.stdin.read(MAX_DOCUMENT_CHARS + 1)
        else:
            with open(args.document, encoding="utf-8") as f:
                text = f.read(MAX_DOCUMENT_CHARS + 1)
        checkpoint = None
        if args.resume_from is not None:
            checkpoint = Checkpoint.model_validate_json(args.resume_from.read_text(encoding="utf-8"))
        result = run(RunRequest(text=text, mode=args.mode, pause_after=args.pause_after, resume_from=checkpoint))
        if args.checkpoint_out is not None:
            if result.checkpoint is None:
                parser.error("--checkpoint-out requires a paused run")
            args.checkpoint_out.write_text(result.checkpoint.model_dump_json(indent=2)+"\n", encoding="utf-8")
        print(result.model_dump_json(indent=2))
        return int(result.status == "error")
    except (OSError, UnicodeError):
        print("agentlab: cannot read or write requested local file", file=sys.stderr)
        return 2
    except (ValidationError, ValueError) as exc:
        # Never echo untrusted field values in errors.
        print("agentlab: invalid request or checkpoint", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
