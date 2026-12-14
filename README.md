# Evidence-Gated QA Agent Workflow

An AI-assisted workflow for coordinating long-running QA work across requirements, environments, execution runs, evidence, independent review, and release decisions.

## Why it exists

Chat context is not a reliable system of record for multi-day testing. An agent can lose the selected environment, reuse stale evidence, mistake an HTTP success for a business success, or declare a defect fixed before the required retest is reviewed. This project makes those facts explicit and limits which conclusions may be promoted.

## Core ideas

- **Durable requirement workspace:** keep the test plan, environment registry, status, and release gate together.
- **Isolated execution runs:** each environment or parallel test batch records its own plan version, scope, results, and artifacts.
- **Evidence obligations:** successful API calls require proof of business effects and terminal state; failures require classification and supporting evidence.
- **Independent review:** review a stable evidence pack tied to the exact run facts and context.
- **Conclusion guard:** allow a QA or bug-closure conclusion only when its prerequisites are satisfied.
- **Reviewed aggregation:** merge accepted run results into the requirement-level view while retaining conflicts and history.

## Workflow

```text
requirement intake -> plan and environment binding -> isolated execution run
 -> evidence validation -> independent review -> conclusion gate
 -> reviewed aggregation -> release decision
```

## Portfolio scope

This repository presents a generalized design and examples for AI-assisted QA orchestration. It intentionally excludes employer source code, internal service URLs, customer data, credentials, and organization-specific deployment procedures.

## Current maturity

This public edition includes an independently written, synthetic IaaS example. It runs entirely on localhost with Python's standard library. It is a small demonstration of the evidence contract, not a real cloud deployment or the internal implementation.

## Run the IaaS demonstration

Requires Python 3.10 or newer. No account, API key, IB card, VM, cloud environment, or third-party package is needed.

```bash
python3 -m demo.run_demo
python3 -m unittest discover -s tests -v
```

The demo starts a local VM API on `127.0.0.1` using a temporary port and shuts it down afterward. The API returns HTTP 202 and a task ID, then the client polls that task with a fixed limit. It also polls the cleanup task and checks that the NIC was released. It exercises seven cases:

| Case | Expected verdict | Why |
| --- | --- | --- |
| `running-vm` | PASS | Create task Success, VM Running, NIC Allocated, cleanup task Success, NIC Released, current review |
| `http-202-but-pending` | NOT_PASS | The API accepted a request, but the create task timed out and the VM stayed Pending |
| `async-create-failed` | NOT_PASS | The asynchronous create task failed, although cleanup later succeeded |
| `cleanup-interrupted` | NOT_PASS | Create succeeded, but cleanup timed out with the NIC still allocated |
| `cleanup-recovered-after-retry` | PASS | First cleanup timed out; the client observed Destroying/Allocated, retried, then verified task Success, VM Destroyed and NIC Released |
| `stale-review` | NOT_PASS | Evidence changed after review |
| `host-unavailable` | NOT_PASS | The run was blocked before the VM could be created |

Use `python3 -m demo.run_demo --json` for structured output. Polling is deterministic and bounded by observation count so the demo runs quickly. This is not a wall-clock timeout or production recovery implementation. Real systems also need durable task state, concurrency control, authorization, and reconciliation after an unknown result.

## Suggested demo

Extend this synthetic IaaS service and its test runs to demonstrate:

1. A run cannot be marked passing with only an HTTP 200 response.
2. A stale review cannot authorize a changed evidence pack.
3. A blocked run cannot be merged into the release summary.
4. A failed bug retest remains visible after a newer, unrelated run passes.

