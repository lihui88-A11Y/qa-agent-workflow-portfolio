"""Evaluate curated false-pass and stale-review adversarial cases against the gate."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qa_agent.gate import evaluate


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="exit non-zero on any verdict mismatch")
    args = parser.parse_args(argv)

    cases = json.loads((ROOT / "benchmarks" / "false_pass_cases.json").read_text(encoding="utf-8"))
    passed = 0
    mismatches = []
    for case in cases:
        actual = evaluate(case["run"])["verdict"]
        expected = case["expected_verdict"]
        if actual == expected:
            passed += 1
        else:
            mismatches.append({"id": case["id"], "expected": expected, "actual": actual})

    report = {
        "total": len(cases),
        "matched": passed,
        "accuracy": round(passed / len(cases), 4) if cases else 0.0,
        "mismatches": mismatches,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict and mismatches:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
