"""CLI integration tests for evaluation exit codes and ledger commands."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from qa_agent.cli import main


class CliTests(unittest.TestCase):
    def test_evaluate_exit_codes_for_examples(self):
        root = Path(__file__).resolve().parent.parent
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["evaluate", str(root / "examples" / "pass-running-vm.json")]), 0)
            self.assertEqual(main(["evaluate", str(root / "examples" / "fail-http202-pending.json")]), 2)
            self.assertEqual(main(["evaluate", str(root / "examples" / "fail-stale-review.json")]), 2)

    def test_record_and_summary_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ev.json").write_text('{"state": "Running"}\n', encoding="utf-8")
            obs = root / "obs.json"
            obs.write_text(
                json.dumps(
                    {
                        "run_id": "r-10",
                        "case_id": "CASE-10",
                        "outcome": "partial",
                        "environment_id": "sim-1",
                        "build_key": "b-1",
                        "evidence_refs": ["ev.json"],
                    }
                ),
                encoding="utf-8",
            )
            ledger = root / "ledger.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(["record", "--workspace", str(root), "--ledger", str(ledger), "--input", str(obs), "--apply"]),
                    0,
                )
                self.assertEqual(main(["summary", "--ledger", str(ledger)]), 0)
            self.assertTrue(ledger.exists())
