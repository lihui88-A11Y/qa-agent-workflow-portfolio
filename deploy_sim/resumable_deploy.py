"""Resumable synthetic deployment engine with preflight device-safety guard."""

import json
from pathlib import Path

STAGES = ("P00_PREFLIGHT", "P01_ALLOCATE_NETWORK", "P02_PROVISION_VM", "P03_ATTACH_DEVICE", "P04_SMOKE_VERIFY")


def preflight_device_check(devices: list[dict], target_device_id: str) -> dict:
    """Block provisioning if target device/disk is missing, in use, or non-empty."""
    match = next((d for d in devices if d.get("id") == target_device_id), None)
    if not match:
        raise ValueError(f"target device not found: {target_device_id}")
    if match.get("in_use"):
        raise RuntimeError(f"unsafe device {target_device_id}: currently in use by {match.get('owner', 'unknown')}")
    if match.get("has_existing_data"):
        raise RuntimeError(f"unsafe device {target_device_id}: contains existing data; wipe refused")
    return {"device_id": target_device_id, "safe": True}


def run_resumable_deploy(state_path: Path, devices: list[dict], target_device_id: str, fail_at_stage: str | None = None) -> dict:
    """Execute staged deployment, persisting checkpoints so resume never recreates completed stages."""
    state = (
        json.loads(state_path.read_text(encoding="utf-8"))
        if state_path.exists()
        else {"completed_stages": [], "created_resources": [], "status": "pending"}
    )

    preflight_device_check(devices, target_device_id)

    for stage in STAGES:
        if stage in state["completed_stages"]:
            continue
        if fail_at_stage == stage:
            state["status"] = f"interrupted_at:{stage}"
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            raise RuntimeError(f"simulated failure at {stage}")

        if stage == "P01_ALLOCATE_NETWORK":
            state["created_resources"].append("net-sim-01")
        elif stage == "P02_PROVISION_VM":
            state["created_resources"].append("vm-sim-01")
        elif stage == "P03_ATTACH_DEVICE":
            state["created_resources"].append(f"attach:{target_device_id}")

        state["completed_stages"].append(stage)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    state["status"] = "completed"
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return state
