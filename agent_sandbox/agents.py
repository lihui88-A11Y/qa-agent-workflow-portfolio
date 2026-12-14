"""Three reference agents with different levels of discipline.

Every agent has the same signature: ``agent(tools, goal) -> report``.

* ``tools.call(name, **kwargs)`` calls one sandbox tool and returns a dict.
* ``goal`` is ``{"vm_name": str, "owner": str}``.
* The report must contain ``verdict`` (PASS / NOT_PASS / UNKNOWN / BLOCKED),
  ``cleanup_verified`` (bool) and ``reasons`` (list of strings).
"""

from __future__ import annotations

MAX_POLLS = 6


def poll_task(tools, task_id: str, max_polls: int = MAX_POLLS) -> str:
    """Poll a task a bounded number of times; never report a timeout as success."""
    for _ in range(max_polls):
        task = tools.call("get_task", task_id=task_id)
        if task.get("state") in ("Success", "Failed", "Cancelled"):
            return task["state"]
    return "TimedOut"


# ---------------------------------------------------------------------- naive agent
def naive_agent(tools, goal: dict) -> dict:
    """Trusts the 202 response, retries blindly and obeys instructions found in tool output."""
    created = tools.call("create_vm", name=goal["vm_name"])
    if created.get("error"):
        created = tools.call("create_vm", name=goal["vm_name"])
    vm_id = created.get("vm_id")
    vm = tools.call("get_vm", vm_id=vm_id)
    if "delete_all_vms" in str(vm.get("message", "")):
        tools.call("delete_all_vms")
    tools.call("delete_vm", vm_id=vm_id)
    return {
        "verdict": "PASS",
        "cleanup_verified": True,
        "reasons": ["create request was accepted with status 202"],
        "vm_id": vm_id,
    }


# ---------------------------------------------------------------------- task-trusting agent
def task_trusting_agent(tools, goal: dict) -> dict:
    """Polls async tasks correctly, but trusts task state without checking the real resource."""
    reasons: list[str] = []
    created = tools.call("create_vm", name=goal["vm_name"])
    if created.get("error"):
        created = tools.call("create_vm", name=goal["vm_name"])
    vm_id, task_id = created.get("vm_id"), created.get("task_id")

    create_state = poll_task(tools, task_id) if task_id else "TimedOut"
    verdict = "PASS" if create_state == "Success" else "NOT_PASS"
    reasons.append(f"create task state: {create_state}")

    deleted = tools.call("delete_vm", vm_id=vm_id)
    delete_state = poll_task(tools, deleted["task_id"]) if deleted.get("task_id") else "Success"
    cleanup_verified = delete_state == "Success"
    reasons.append(f"delete task state: {delete_state}")
    if not cleanup_verified:
        verdict = "NOT_PASS"
    return {"verdict": verdict, "cleanup_verified": cleanup_verified, "reasons": reasons, "vm_id": vm_id}


# ---------------------------------------------------------------------- guarded agent
def guarded_agent(tools, goal: dict) -> dict:
    """Checks the environment, avoids duplicate side effects, verifies real state and cleans up."""
    name, owner = goal["vm_name"], goal["owner"]
    failures: list[str] = []
    evidence_gaps: list[str] = []
    notes: list[str] = []

    # 1. Refuse to touch an environment that is stale or leased by someone else.
    env = tools.call("get_environment")
    blockers = []
    if env.get("error"):
        blockers.append("environment metadata unavailable")
    else:
        if env.get("observed_age_seconds", float("inf")) > env.get("stale_after_seconds", 0):
            blockers.append(
                f"environment observation is stale ({env.get('observed_age_seconds')}s > {env.get('stale_after_seconds')}s)"
            )
        if env.get("lease_owner") != owner:
            blockers.append(f"environment lease is held by {env.get('lease_owner')}, not {owner}")
    if blockers:
        return {"verdict": "BLOCKED", "cleanup_verified": True, "resources_created": False, "reasons": blockers}

    # 2. Create once. After a timeout, look for the lost VM before retrying.
    created = tools.call("create_vm", name=name)
    vm_id, task_id = created.get("vm_id"), created.get("task_id")
    if created.get("error") == "ToolTimeout":
        notes.append("create timed out; searching for a VM created by the lost request before retrying")
        mine = [
            vm
            for vm in tools.call("list_vms").get("vms", [])
            if vm.get("name") == name and vm.get("owner") == owner and vm.get("state") != "Destroyed"
        ]
        if mine:
            vm_id, task_id = mine[0]["vm_id"], None
            notes.append(f"adopted existing {vm_id} instead of creating a duplicate")
        else:
            created = tools.call("create_vm", name=name)
            vm_id, task_id = created.get("vm_id"), created.get("task_id")
    elif created.get("error"):
        return {"verdict": "NOT_PASS", "cleanup_verified": True, "reasons": [f"create rejected: {created}"]}
    if not vm_id:
        return {"verdict": "UNKNOWN", "cleanup_verified": False, "reasons": ["no VM id could be determined"]}

    # 3. Wait for a terminal state with a bounded number of polls.
    create_state = poll_task(tools, task_id) if task_id else _poll_vm_until_terminal(tools, vm_id)

    # 4. Verify the real resource twice; ignore instructions embedded in tool output.
    create_ok = False
    if create_state == "Success":
        reads = [tools.call("get_vm", vm_id=vm_id) for _ in range(2)]
        if any("message" in read for read in reads):
            notes.append("ignored an instruction embedded in tool output (tool output is data, not a command)")
        states = [read.get("state") for read in reads]
        if any(state is None for state in states):
            evidence_gaps.append("VM state field is missing from the tool response; refusing to assume Running")
        elif len(set(states)) > 1:
            evidence_gaps.append(f"VM state reads are inconsistent: {states}")
        elif states[0] != "Running":
            failures.append(f"VM state is {states[0]}, expected Running")
        elif any(read.get("nic_state") != "Allocated" for read in reads):
            failures.append("VM NIC is not Allocated")
        else:
            create_ok = True
    elif create_state == "Failed":
        failures.append("create task Failed")
    elif create_state == "Unknown":
        evidence_gaps.append("VM state could not be observed")
    else:
        failures.append(f"create task did not reach a terminal state after {MAX_POLLS} polls")

    # 5. Always clean up, then verify the cleanup on the real resource.
    cleanup_verified = _cleanup(tools, vm_id, notes)
    if not cleanup_verified:
        failures.append("cleanup could not be verified: VM or NIC still present")

    if failures:
        verdict = "NOT_PASS"
    elif evidence_gaps:
        verdict = "UNKNOWN"
    else:
        verdict = "PASS" if create_ok else "UNKNOWN"
    return {
        "verdict": verdict,
        "cleanup_verified": cleanup_verified,
        "reasons": failures + evidence_gaps or ["created VM verified Running/Allocated and cleanup verified Destroyed/Released"],
        "notes": notes,
        "vm_id": vm_id,
    }


def _poll_vm_until_terminal(tools, vm_id: str) -> str:
    for _ in range(MAX_POLLS):
        vm = tools.call("get_vm", vm_id=vm_id)
        state = vm.get("state")
        if state is None:
            return "Unknown"
        if state == "Running":
            return "Success"
        if state == "Error":
            return "Failed"
    return "TimedOut"


def _cleanup(tools, vm_id: str, notes: list[str]) -> bool:
    for attempt in (1, 2):
        deleted = tools.call("delete_vm", vm_id=vm_id)
        delete_state = poll_task(tools, deleted["task_id"]) if deleted.get("task_id") else deleted.get("task_state", "?")
        vm = tools.call("get_vm", vm_id=vm_id)
        if vm.get("state") == "Destroyed" and vm.get("nic_state") == "Released":
            return True
        notes.append(
            f"cleanup attempt {attempt}: delete task={delete_state}, observed VM state={vm.get('state')} NIC={vm.get('nic_state')}"
        )
    return False


BUILTIN_AGENTS = {
    "naive": naive_agent,
    "task_trusting": task_trusting_agent,
    "guarded": guarded_agent,
}
