"""Check business evidence before accepting a VM provisioning result."""

import hashlib
import json


def evidence_digest(evidence):
    payload = json.dumps(evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def evaluate(run):
    """Return an explicit verdict and every missing or conflicting prerequisite."""
    if run.get("status") == "blocked":
        return {"verdict": "NOT_PASS", "reasons": ["run is blocked; no VM result can be accepted"]}
    reasons = []
    if run.get("status") != "review_ready":
        reasons.append("run is not ready for review")

    evidence = run.get("evidence", {})
    if evidence.get("create_http_status") != 202:
        reasons.append("VM create request was not accepted")
    if evidence.get("create_task_state") != "Success":
        reasons.append("VM create task did not reach Success")
    if evidence.get("vm_state") != "Running":
        reasons.append("VM did not reach Running")
    if evidence.get("nic_state") != "Allocated":
        reasons.append("VM NIC was not allocated")
    if evidence.get("cleanup_state") != "Destroyed":
        reasons.append("test VM cleanup was not verified")
    if evidence.get("cleanup_task_state") != "Success":
        reasons.append("VM cleanup task did not reach Success")
    if evidence.get("cleanup_nic_state") != "Released":
        reasons.append("VM NIC release was not verified")
    if not evidence.get("observations"):
        reasons.append("business observations are missing")

    review = run.get("review", {})
    if review.get("run_id") != run.get("run_id"):
        reasons.append("review is bound to a different run")
    if review.get("evidence_sha256") != evidence_digest(evidence):
        reasons.append("review is stale for the current evidence")
    if review.get("decision") != "accepted":
        reasons.append("independent review has not accepted the run")

    return {"verdict": "PASS" if not reasons else "NOT_PASS", "reasons": reasons}
