# Evidence and Conclusion Contract

## Success evidence

An API response code alone does not prove a test passed. A successful case should name the required business postcondition, resulting resource state, asynchronous terminal state, and cleanup result. The validator should reject missing assertions instead of filling gaps with agent-generated text.

## Failure evidence

A failed operation should include enough information to classify it as product behavior, environment, dependency, test script, or unknown. A raw error message by itself should not create a product defect.

## Review binding

A review decision should reference the exact run, evidence manifest, target build, environment snapshot, and reviewed facts. If any of those change, invalidate or repeat the review.

## Conclusion guard

High-impact conclusions such as `qa_pass`, `bug_verified`, `jira_closure_ready`, and `release_ready` require explicit prerequisites. Missing, stale, conflicting, or unreviewed facts should block the conclusion and explain what is missing.

## Concurrency

Parallel runs write only to their own namespaces. Aggregation must preserve disagreements and require an explicit supersession relationship; it should never silently use “latest result wins.”

