"""Minimal closed-loop Skill governance simulator: candidate -> review -> approve -> lock -> install."""

import hashlib
import json
from pathlib import Path


def directory_digest(directory: Path) -> str:
    """Compute a deterministic SHA-256 digest over all regular files in a skill directory."""
    if not directory.is_dir():
        raise ValueError(f"missing skill directory: {directory}")
    items = []
    for path in sorted(p for p in directory.rglob("*") if p.is_file()):
        rel = path.relative_to(directory).as_posix()
        file_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        items.append({"path": rel, "sha256": file_sha})
    payload = json.dumps(items, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def create_candidate(store_dir: Path, name: str, summary: str) -> Path:
    """Record an unapproved experience candidate; never auto-install."""
    store_dir.mkdir(parents=True, exist_ok=True)
    path = store_dir / f"{name}.json"
    path.write_text(
        json.dumps({"name": name, "status": "candidate", "summary": summary}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def approve_and_lock(candidate_path: Path, source_dir: Path, lock_path: Path, approved_by_human: bool) -> dict:
    """Approve a candidate only with explicit human decision and lock exact source digest."""
    if not approved_by_human:
        raise PermissionError("candidate cannot become active without explicit human approval")
    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
    candidate["status"] = "active"
    candidate_path.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    digest = directory_digest(source_dir)
    lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {"assets": {}}
    lock["assets"][candidate["name"]] = {
        "status": "active",
        "source_dir": str(source_dir),
        "digest": digest,
    }
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return lock["assets"][candidate["name"]]


def install_from_lock(lock_path: Path, name: str, target_root: Path) -> dict:
    """Install a locked active skill only if the source directory matches its locked SHA-256."""
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    entry = lock.get("assets", {}).get(name)
    if not entry:
        raise KeyError(f"asset not found in lock: {name}")
    if entry.get("status") != "active":
        raise PermissionError(f"asset is not active: {name}")

    source_dir = Path(entry["source_dir"])
    actual_digest = directory_digest(source_dir)
    if actual_digest != entry["digest"]:
        raise ValueError(f"lock digest mismatch for {name}: expected {entry['digest']}, got {actual_digest}")

    dest_dir = target_root / name
    dest_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for src in sorted(p for p in source_dir.rglob("*") if p.is_file()):
        rel = src.relative_to(source_dir)
        dst = dest_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        copied.append(rel.as_posix())
    return {"installed": name, "digest": actual_digest, "files": copied}
