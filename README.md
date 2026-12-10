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

The design is based on a locally implemented workflow with Python command-line utilities, structured YAML state, and automated tests. This public portfolio edition is a sanitized presentation of the concepts; it does not include the internal implementation. Any future public code should be independently reimplemented and tested against these contracts.

## Suggested demo

Use a toy service and synthetic test runs to demonstrate:

1. A run cannot be marked passing with only an HTTP 200 response.
2. A stale review cannot authorize a changed evidence pack.
3. A blocked run cannot be merged into the release summary.
4. A failed bug retest remains visible after a newer, unrelated run passes.

