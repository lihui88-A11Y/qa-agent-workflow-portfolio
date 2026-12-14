# Evidence-Gated QA Agent Workflow

[![CI](https://github.com/lihui88-A11Y/qa-agent-workflow-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/lihui88-A11Y/qa-agent-workflow-portfolio/actions/workflows/ci.yml)

An AI-assisted QA engineering workflow and verification gate for coordinating long-running IaaS tests across requirements, execution runs, evidence contracts, independent review, and release decisions.

## Why it exists

Chat context is not a reliable system of record for multi-day testing. Without hard engineering gates, an agent can mistake an HTTP 202 response for a created VM, leak test NICs after interrupted cleanup, reuse a stale review after evidence changes, or treat an unreviewed daily note as release approval.

This repository demonstrates how those failure modes are blocked in code.

## Architecture

```text
requirement intake -> plan & environment binding -> isolated execution run
 -> business postcondition & cleanup checks -> evidence digest + independent review
 -> conclusion gate (PASS / NOT_PASS) -> reviewed projection vs direct_recorded ledger
```

## Quickstart (30 seconds, zero external dependencies)

Requires Python 3.10+. No cloud account, API key, or third-party package is needed.

```bash
python3 -m unittest discover -s tests -v
python3 -m demo.run_demo
python3 benchmarks/eval_gate.py --strict
bash skills/async-iaas-gate/verify.sh
```

## What the synthetic IaaS demo proves

The local server in `demo/fake_iaas.py` binds to `127.0.0.1` on an ephemeral port and runs seven asynchronous VM/NIC lifecycle cases:

| Case | Expected verdict | Why |
| --- | --- | --- |
| `running-vm` | PASS | Create task `Success`, VM `Running`, NIC `Allocated`, cleanup `Destroyed` / `Released`, fresh review |
| `http-202-but-pending` | NOT_PASS | API returned HTTP 202, but async create timed out and VM stayed `Pending` |
| `async-create-failed` | NOT_PASS | Async create task failed even though cleanup succeeded |
| `cleanup-interrupted` | NOT_PASS | Create succeeded, but cleanup timed out with NIC still `Allocated` |
| `cleanup-recovered-after-retry` | PASS | First cleanup timed out (`Destroying`/`Allocated`); retry verified `Destroyed` and `Released` |
| `stale-review` | NOT_PASS | Evidence changed after review (SHA-256 digest mismatch) |
| `host-unavailable` | NOT_PASS | Blocked run cannot produce a passing verdict |

## CLI & Direct-Recording Ledger

Daily execution observations (`direct_recorded`) are stored in an append-only ledger with evidence SHA-256 deduplication and conflict preservation, **without** authorising release:

```bash
python3 -m qa_agent.cli evaluate examples/pass-running-vm.json
python3 -m qa_agent.cli evaluate examples/fail-http202-pending.json
python3 -m qa_agent.cli record --workspace . --ledger /tmp/ledger.json --input examples/direct-recorded-not-release-ready.json --apply
python3 -m qa_agent.cli summary --ledger /tmp/ledger.json
```

## Repository layout

```text
.github/workflows/ci.yml      # Automated unit tests, demo, benchmark, and skill checks
qa_agent/                     # Gate evaluator, append-only observation ledger, and CLI
demo/                         # Local synthetic async IaaS API and end-to-end runner
examples/                     # Runnable pass, fail, stale-review, and direct-record samples
benchmarks/                   # Adversarial false-pass benchmark dataset and strict evaluator
skills/async-iaas-gate/       # Skill contract + executable verify.sh
tests/                        # Unit and CLI integration tests
docs/                         # Architecture, evidence contract, and public roadmap
```

## Portfolio scope

This public edition uses an independently written synthetic IaaS model. It intentionally excludes employer source code, internal service URLs, customer data, credentials, and organization-specific deployment procedures.
