"""Append-only execution ledger separating daily observations from reviewed release state."""

import hashlib
import json
import re
from pathlib import Path

VALID_OUTCOMES = {"passed", "failed", "partial", "blocked"}
SECRET_RE = re.compile(
    r"(?i)(?:bearer\s+[A-Za-z0-9._-]{8,}|://[^\s/\":]+:[^\s/@]+@|(?:password|passwd|api_key|token)\s*[=:]\s*[^\s*<]+)"
)


def _safe_relative_file(root: Path, relative: str) -> Path:
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"evidence path must stay inside workspace: {relative}")
    curr = root
    for part in rel.parts:
        curr = curr / part
        if curr.is_symlink():
            raise ValueError(f"symlink evidence path is not allowed: {relative}")
    target = curr.resolve()
    root_resolved = root.resolve()
    if not target.is_relative_to(root_resolved):
        raise ValueError(f"external evidence path is not allowed: {relative}")
    if not target.is_file():
        raise ValueError(f"missing evidence file: {relative}")
    return target


def _load_ledger(ledger_path: Path) -> dict:
    if not ledger_path.exists():
        return {"facts": [], "reviewed_projection": []}
    return json.loads(ledger_path.read_text(encoding="utf-8"))


def record_observation(workspace_root: Path, ledger_path: Path, payload: dict, apply: bool = False) -> dict:
    """Validate and append a direct execution observation without granting review/release approval."""
    for field in ("run_id", "case_id", "outcome", "environment_id", "build_key"):
        val = payload.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"missing required field: {field}")

    outcome = payload["outcome"].strip().lower()
    if outcome not in VALID_OUTCOMES:
        raise ValueError(f"invalid outcome {outcome!r}; expected one of {sorted(VALID_OUTCOMES)}")

    refs = payload.get("evidence_refs")
    if not isinstance(refs, list) or not refs or not all(isinstance(x, str) and x.strip() for x in refs):
        raise ValueError("evidence_refs must be a non-empty list of workspace-relative paths")

    if SECRET_RE.search(json.dumps(payload, ensure_ascii=False)):
        raise ValueError("credential-like values are not allowed in observation metadata")

    evidence_hashes = {}
    for ref in sorted(set(refs)):
        target = _safe_relative_file(workspace_root, ref)
        evidence_hashes[ref] = hashlib.sha256(target.read_bytes()).hexdigest()

    identity = {
        "run_id": payload["run_id"].strip(),
        "case_id": payload["case_id"].strip(),
        "scenario_id": str(payload.get("scenario_id", "")).strip(),
        "environment_id": payload["environment_id"].strip(),
        "build_key": payload["build_key"].strip(),
        "outcome": outcome,
        "notes": str(payload.get("notes", "")).strip(),
        "evidence": evidence_hashes,
    }
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    fact_id = f"direct-{digest[:16]}"

    ledger = _load_ledger(ledger_path)
    facts = ledger.setdefault("facts", [])
    duplicate = any(f.get("fact_id") == fact_id for f in facts)
    conflicts = [
        f["fact_id"]
        for f in facts
        if f.get("case_id") == identity["case_id"]
        and f.get("scenario_id", "") == identity["scenario_id"]
        and f.get("environment_id") == identity["environment_id"]
        and f.get("build_key") == identity["build_key"]
        and f.get("outcome") != outcome
    ]

    fact = {
        "fact_id": fact_id,
        "run_id": identity["run_id"],
        "case_id": identity["case_id"],
        "scenario_id": identity["scenario_id"],
        "environment_id": identity["environment_id"],
        "build_key": identity["build_key"],
        "outcome": outcome,
        "notes": identity["notes"],
        "evidence_refs": sorted(evidence_hashes),
        "evidence_sha256": hashlib.sha256(
            json.dumps(evidence_hashes, sort_keys=True).encode("utf-8")
        ).hexdigest(),
        "trust": "direct_recorded",
        "reviewer_approved": False,
        "release_authorized": False,
    }

    if apply and not duplicate:
        facts.append(fact)
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "status": ("already_recorded" if duplicate else "recorded") if apply else "dry_run",
        "fact_id": fact_id,
        "conflicting_fact_ids": conflicts,
        "reviewer_approved": False,
        "release_authorized": False,
    }


def summarize_ledger(ledger_path: Path) -> dict:
    """Return separate counts for informational direct observations and reviewed conclusions."""
    ledger = _load_ledger(ledger_path)
    facts = ledger.get("facts", [])
    reviewed = ledger.get("reviewed_projection", [])
    by_outcome: dict[str, int] = {}
    for item in facts:
        key = item.get("outcome", "unknown")
        by_outcome[key] = by_outcome.get(key, 0) + 1
    return {
        "total_observations": len(facts),
        "by_outcome": by_outcome,
        "unreviewed_observations": sum(1 for item in facts if not item.get("reviewer_approved")),
        "reviewed_conclusions": len(reviewed),
        "release_ready": bool(reviewed) and all(item.get("outcome") == "passed" for item in reviewed),
    }
