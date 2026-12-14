"""Meaningful failure cases for the public VM evidence gate."""

import copy
import unittest
from threading import Thread

from demo.fake_iaas import FakeCloud
from demo.run_demo import call, scenarios, vm_run
from qa_agent.gate import evaluate, evidence_digest


class GateTests(unittest.TestCase):
    def test_asynchronous_scenarios(self):
        results = scenarios()
        self.assertEqual(results["running-vm"]["verdict"], "PASS")
        self.assertEqual(results["http-202-but-pending"]["verdict"], "NOT_PASS")
        self.assertIn("VM create task did not reach Success", results["http-202-but-pending"]["reasons"])
        self.assertIn("VM did not reach Running", results["http-202-but-pending"]["reasons"])
        self.assertIn("VM create task did not reach Success", results["async-create-failed"]["reasons"])
        self.assertIn("VM cleanup task did not reach Success", results["cleanup-interrupted"]["reasons"])
        self.assertIn("VM NIC release was not verified", results["cleanup-interrupted"]["reasons"])
        self.assertEqual(results["cleanup-recovered-after-retry"]["verdict"], "PASS")
        self.assertIn("review is stale for the current evidence", results["stale-review"]["reasons"])
        self.assertEqual(results["host-unavailable"]["verdict"], "NOT_PASS")

    def test_review_cannot_be_reused_after_business_evidence_changes(self):
        evidence = {"create_http_status": 202, "create_task_state": "Success", "vm_state": "Running", "nic_state": "Allocated", "cleanup_task_state": "Success", "cleanup_state": "Destroyed", "cleanup_nic_state": "Released", "observations": ["verified"]}
        run = {"run_id": "sample", "status": "review_ready", "evidence": copy.deepcopy(evidence), "review": {"run_id": "sample", "evidence_sha256": evidence_digest(evidence), "decision": "accepted"}}
        self.assertEqual(evaluate(run)["verdict"], "PASS")
        run["evidence"]["nic_state"] = "Unallocated"
        result = evaluate(run)
        self.assertIn("VM NIC was not allocated", result["reasons"])
        self.assertIn("review is stale for the current evidence", result["reasons"])

    def test_recovery_observes_real_state_before_retry(self):
        cloud = FakeCloud()
        worker = Thread(target=cloud.serve_forever, daemon=True)
        worker.start()
        try:
            base = "http://127.0.0.1:" + str(cloud.server_port)
            run = vm_run(base, "recovered", "cleanup_recovered")
            evidence = run["evidence"]
            self.assertEqual(evidence["uncertain_cleanup_observation"], {"vm_state": "Destroying", "nic_state": "Allocated"})
            self.assertEqual(evidence["cleanup_attempts"], 2)
            self.assertEqual(evidence["cleanup_nic_state"], "Released")
            self.assertEqual(evaluate(run)["verdict"], "PASS")
            vm_id = next(iter(cloud.vms))
            status, response = call(base, "/vms/" + vm_id, "DELETE")
            self.assertEqual((status, response["taskState"]), (200, "AlreadyDestroyed"))
            self.assertEqual(cloud.vms[vm_id]["state"], "Destroyed")
        finally:
            cloud.shutdown()
            cloud.server_close()
            worker.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
