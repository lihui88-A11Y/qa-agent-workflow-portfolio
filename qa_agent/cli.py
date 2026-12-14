"""Command-line interface for evaluating run gates and recording direct QA observations."""

import argparse
import json
import sys
from pathlib import Path

from qa_agent.gate import evaluate
from qa_agent.ledger import record_observation, summarize_ledger


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="qa-agent", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    eval_p = sub.add_parser("evaluate", help="Evaluate a run JSON file against the business evidence gate.")
    eval_p.add_argument("run_file", type=Path)

    rec_p = sub.add_parser("record", help="Record a direct execution observation into an append-only ledger.")
    rec_p.add_argument("--workspace", type=Path, default=Path("."))
    rec_p.add_argument("--ledger", type=Path, required=True)
    rec_p.add_argument("--input", type=Path, required=True)
    rec_p.add_argument("--apply", action="store_true")

    sum_p = sub.add_parser("summary", help="Summarize direct observations vs reviewed release projections.")
    sum_p.add_argument("--ledger", type=Path, required=True)

    args = parser.parse_args(argv)

    if args.command == "evaluate":
        run = json.loads(args.run_file.read_text(encoding="utf-8"))
        result = evaluate(run)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["verdict"] == "PASS" else 2

    if args.command == "record":
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        try:
            result = record_observation(args.workspace, args.ledger, payload, apply=args.apply)
        except (ValueError, OSError) as exc:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 2
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.command == "summary":
        result = summarize_ledger(args.ledger)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
