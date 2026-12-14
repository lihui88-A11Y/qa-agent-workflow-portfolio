"""Tests for the append-only direct observation ledger."""

import json
import tempfile
import unittest
from pathlib import Path

from qa_agent.ledger import record_observation, summarize_ledger


class LedgerTests(unittest.TestCase):
    def test_direct_recording_is_idempotent_and_never_authorizes_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence = root / "evidence" / "obs.json"
            evidence.parent.mkdir(parents=True)
            evidence.write_text('{"vm": "Running"}\n', encoding="utf-8")
            ledger = root / "result-facts.json"
            payload = {
                "run_id": "run-001",
                "case_id": "VM-001",
                "scenario_id": "S1",
                "outcome": "passed",
                "environment_id": "lab-a",
                "build_key": "build-100",
                "evidence_refs": ["evidence/obs.json"],
            }

            preview = record_observation(root, ledger, payload, apply=False)
            self.assertEqual(preview["status"], "dry_run")
            self.assertFalse(ledger.exists())

            first = record_observation(root, ledger, payload, apply=True)
            second = record_observation(root, ledger, payload, apply=True)
            self.assertEqual(first["status"], "recorded")
            self.assertEqual(second["status"], "already_recorded")
            self.assertFalse(first["reviewer_approved"])
            self.assertFalse(first["release_authorized"])

            summary = summarize_ledger(ledger)
            self.assertEqual(summary["total_observations"], 1)
            self.assertEqual(summary["unreviewed_observations"], 1)
            self.assertFalse(summary["release_ready"])

    def test_conflicting_outcomes_are_preserved_and_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ev1 = root / "e1.json"
            ev2 = root / "e2.json"
            ev1.write_text("ok", encoding="utf-8")
            ev2.write_text("fail", encoding="utf-8")
            ledger = root / "facts.json"

            first = record_observation(
                root,
                ledger,
                {
                    "run_id": "run-1",
                    "case_id": "VM-002",
                    "outcome": "passed",
                    "environment_id": "lab-a",
                    "build_key": "build-100",
                    "evidence_refs": ["e1.json"],
                },
                apply=True,
            )
            second = record_observation(
                root,
                ledger,
                {
                    "run_id": "run-2",
                    "case_id": "VM-002",
                    "outcome": "failed",
                    "environment_id": "lab-a",
                    "build_key": "build-100",
                    "evidence_refs": ["e2.json"],
                },
                apply=True,
            )
            self.assertEqual(second["conflicting_fact_ids"], [first["fact_id"]])
            stored = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertEqual(len(stored["facts"]), 2)

    def test_rejects_path_traversal_and_secret_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "obs.txt").write_text("ok", encoding="utf-8")
            ledger = root / "facts.json"

            with self.assertRaises(ValueError):
                record_observation(
                    root,
                    ledger,
                    {
                        "run_id": "run-3",
                        "case_id": "VM-003",
                        "outcome": "passed",
                        "environment_id": "lab-a",
                        "build_key": "build-100",
                        "evidence_refs": ["../etc/passwd"],
                    },
                    apply=True,
                )

            with self.assertRaises(ValueError):
                record_observation(
                    root,
                    ledger,
                    {
                        "run_id": "run-3",
                        "case_id": "VM-003",
                        "outcome": "passed",
                        "environment_id": "lab-a",
                        "build_key": "build-100",
                        "notes": "token=secret_123456",
                        "evidence_refs": ["obs.txt"],
                    },
                    apply=True,
                )
