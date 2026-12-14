---
name: async-iaas-gate
description: Evaluate asynchronous IaaS VM provisioning runs and record direct execution observations without promoting unreviewed facts to release approval.
---

# Async IaaS Evidence Gate

## When to Use

- Checking whether an asynchronous VM create/cleanup run has verified business postconditions (`Running`, `Allocated`, `Destroyed`, `Released`) rather than only an HTTP 202 acceptance code.
- Recording daily execution observations (`direct_recorded`) into an append-only ledger while keeping `release_ready: false` until independent review accepts the exact evidence digest.

## Contract

- Inputs: run JSON (`run_id`, `status`, `evidence`, `review`) or observation JSON (`run_id`, `case_id`, `outcome`, `environment_id`, `build_key`, `evidence_refs`).
- Refusal conditions (exit code `2`):
  - `status == "blocked"` or `status != "review_ready"`
  - Missing terminal async task state (`Success`) or unverified business/cleanup state
  - Review digest mismatch (`stale review`) or cross-run review mismatch
  - Secret-like metadata or external/symlink `evidence_refs`

## Verification

```bash
bash skills/async-iaas-gate/verify.sh
```
