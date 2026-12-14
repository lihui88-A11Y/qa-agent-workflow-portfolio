"""Run asynchronous VM provisioning scenarios against a local synthetic IaaS API."""

import argparse
import copy
import json
from threading import Thread
from urllib.request import Request, urlopen

from demo.fake_iaas import FakeCloud
from qa_agent.gate import evaluate, evidence_digest


def call(base, path, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = Request(base + path, method=method, data=data)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    with urlopen(request, timeout=3) as response:
        return response.status, json.load(response)


def poll_task(base, task_id, max_polls=3):
    """Return terminal state or an observer timeout; never call a timeout Success."""
    for _ in range(max_polls):
        _, task = call(base, "/tasks/" + task_id)
        if task["state"] in ("Success", "Failed"):
            return task["state"]
    return "TimedOut"


def vm_run(base, name, mode):
    status, created = call(base, "/vms", "POST", {"mode": mode})
    vm_id = created["uuid"]
    create_task_state = poll_task(base, created["taskUuid"])
    _, vm = call(base, "/vms/" + vm_id)
    _, cleanup = call(base, "/vms/" + vm_id, "DELETE")
    cleanup_task_state = poll_task(base, cleanup["taskUuid"])
    cleanup_attempts = 1
    uncertain_cleanup_observation = None
    if mode == "cleanup_recovered" and cleanup_task_state == "TimedOut":
        _, uncertain = call(base, "/vms/" + vm_id)
        uncertain_cleanup_observation = {"vm_state": uncertain["state"], "nic_state": uncertain["nicState"]}
        _, retry = call(base, "/vms/" + vm_id, "DELETE")
        cleanup_task_state = poll_task(base, retry["taskUuid"])
        cleanup_attempts = 2
    _, after_cleanup = call(base, "/vms/" + vm_id)
    evidence = {
        "create_http_status": status,
        "create_task_state": create_task_state,
        "vm_state": vm["state"],
        "nic_state": vm["nicState"],
        "cleanup_task_state": cleanup_task_state,
        "cleanup_state": after_cleanup["state"],
        "cleanup_nic_state": after_cleanup["nicState"],
        "cleanup_attempts": cleanup_attempts,
        "uncertain_cleanup_observation": uncertain_cleanup_observation,
        "observations": ["create response", "create task polls", "VM query", "NIC query", "cleanup task polls", "cleanup query"],
    }
    return {
        "run_id": name,
        "status": "review_ready",
        "evidence": evidence,
        "review": {"run_id": name, "evidence_sha256": evidence_digest(evidence), "decision": "accepted"},
    }


def scenarios():
    cloud = FakeCloud()
    worker = Thread(target=cloud.serve_forever, daemon=True)
    worker.start()
    try:
        base = "http://127.0.0.1:" + str(cloud.server_port)
        good = vm_run(base, "running-vm", "running")
        pending = vm_run(base, "http-202-but-pending", "pending")
        failed = vm_run(base, "async-create-failed", "failed")
        cleanup_stuck = vm_run(base, "cleanup-interrupted", "cleanup_stuck")
        recovered = vm_run(base, "cleanup-recovered-after-retry", "cleanup_recovered")
        stale = copy.deepcopy(good)
        stale["run_id"] = "stale-review"
        stale["review"]["run_id"] = "stale-review"
        stale["evidence"]["observations"].append("evidence changed after review")
        blocked = {"run_id": "host-unavailable", "status": "blocked", "evidence": {}, "review": {}}
        return {run["run_id"]: evaluate(run) for run in (good, pending, failed, cleanup_stuck, recovered, stale, blocked)}
    finally:
        cloud.shutdown()
        cloud.server_close()
        worker.join(timeout=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args()
    results = scenarios()
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for name, result in results.items():
            why = "; ".join(result["reasons"]) or "all evidence checks passed"
            print(f"{name}: {result['verdict']} — {why}")


if __name__ == "__main__":
    main()
