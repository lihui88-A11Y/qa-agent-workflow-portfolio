"""Tests for preflight device safety and resumable deployment checkpoints."""

import tempfile
import unittest
from pathlib import Path

from deploy_sim.resumable_deploy import run_resumable_deploy


class DeploySimTests(unittest.TestCase):
    def test_preflight_blocks_dirty_or_in_use_device(self):
        devices = [
            {"id": "nvme0n1", "in_use": True, "owner": "prod-db", "has_existing_data": True},
            {"id": "nvme1n1", "in_use": False, "has_existing_data": True},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "deploy.json"
            with self.assertRaises(RuntimeError):
                run_resumable_deploy(state, devices, "nvme0n1")
            with self.assertRaises(RuntimeError):
                run_resumable_deploy(state, devices, "nvme1n1")
            self.assertFalse(state.exists())

    def test_resume_after_failure_never_recreates_completed_resources(self):
        devices = [{"id": "nvme2n1", "in_use": False, "has_existing_data": False}]
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "deploy.json"
            with self.assertRaises(RuntimeError):
                run_resumable_deploy(state, devices, "nvme2n1", fail_at_stage="P02_PROVISION_VM")

            final = run_resumable_deploy(state, devices, "nvme2n1", fail_at_stage=None)
            self.assertEqual(final["status"], "completed")
            self.assertEqual(final["created_resources"], ["net-sim-01", "vm-sim-01", "attach:nvme2n1"])
            self.assertEqual(final["created_resources"].count("net-sim-01"), 1)
