"""Tests for Skill governance approval, lock verification, and tamper detection."""

import tempfile
import unittest
from pathlib import Path

from governance_demo.skill_lock import approve_and_lock, create_candidate, install_from_lock


class GovernanceDemoTests(unittest.TestCase):
    def test_requires_human_approval_and_blocks_tampered_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cand_dir = root / "candidates"
            src_dir = root / "skills" / "demo-skill"
            src_dir.mkdir(parents=True)
            (src_dir / "SKILL.md").write_text("# Demo Skill v1\n", encoding="utf-8")
            lock_path = root / "manifest.lock.json"
            install_root = root / "installed"

            cand = create_candidate(cand_dir, "demo-skill", "reusable gate check")
            with self.assertRaises(PermissionError):
                approve_and_lock(cand, src_dir, lock_path, approved_by_human=False)

            approve_and_lock(cand, src_dir, lock_path, approved_by_human=True)
            res = install_from_lock(lock_path, "demo-skill", install_root)
            self.assertEqual(res["files"], ["SKILL.md"])

            # Mutating source after locking must fail closed during install.
            (src_dir / "SKILL.md").write_text("# Demo Skill tampered\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                install_from_lock(lock_path, "demo-skill", install_root)
