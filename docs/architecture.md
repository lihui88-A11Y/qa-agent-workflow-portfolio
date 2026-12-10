# Architecture

## Components

1. **Requirement workspace** stores the requirement-level status, plan, environment registry, and release criteria.
2. **Execution run** stores one bounded attempt: target build, environment snapshot, case scope, result facts, and evidence references.
3. **Evidence validator** checks artifact presence, target freshness, required assertions, and business postconditions.
4. **Review pack** presents immutable run facts and evidence metadata to an independent reviewer.
5. **Conclusion guard** evaluates whether the requested conclusion is allowed by the reviewed state.
6. **Aggregator** promotes only validated and reviewed facts, preserving conflicting and superseded results.

## Trust boundaries

- Chat messages are requests and hints, not authoritative execution facts.
- Run-local results are provisional until validated and reviewed.
- Requirement-level status is a projection of accepted runs, not a free-form agent summary.
- A conclusion is a capability granted by state and evidence, not an instruction the agent can self-approve.

## State transitions

```text
planned -> running -> evidence-pending | blocked | review-ready
review-ready -> accepted | rejected | needs-retest
accepted -> eligible-for-aggregation
eligible-for-aggregation -> aggregated
```

The exact states and transitions should be implemented as a versioned contract and validated before writing aggregate state.

