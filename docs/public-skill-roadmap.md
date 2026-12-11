# Public QA Skill and Tool Roadmap

This portfolio uses synthetic IaaS data. The items below are independent public implementations to build, not copies of employer skills or integrations.

| Priority | Public skill or tool | Runnable demonstration | Failure case that must be caught |
| --- | --- | --- | --- |
| 1 | Async IaaS result checker | Extend the existing local VM/NIC demo with a CLI that records request, task, resource, and cleanup observations | HTTP 202 while VM remains Pending; success response while NIC remains allocated |
| 2 | CI first-failure analyzer | Parse synthetic GitLab/Jenkins style logs; emit first failing signal, category, cited lines, and confidence | A later report-upload error must not hide an earlier product-test failure |
| 3 | Change-to-regression mapper | Read a sample diff and a small feature-to-test map; output focused API/UI/CLI regression suggestions | A documentation-only edit must not imply a database migration |
| 4 | Visual bug evidence reporter | Render synthetic requests, task history, screenshots, expected/actual behavior into one self-contained HTML report | Missing terminal resource state must remain Partial/Unknown |
| 5 | Pairwise scenario designer | Produce a constrained test matrix for VM state, device state, account authorization, and host availability | Invalid combinations must not appear as executable cases |
| 6 | UI exploratory charter | Run Playwright against a local demo UI and produce steps, screenshots, and reproducible findings | A screenshot without a verified resulting state must not become a confirmed bug |

## Publish bar

Each item needs a short `SKILL.md`, a runnable script or application, synthetic sample inputs, one successful and one failing example, automated checks, and a README command that works without company systems or credentials. A Skill prompt alone is not a finished tool.

Build the first item by extending this repository's existing `demo/`, `qa_agent/`, and `tests/`. Keep the currently working async task example as the baseline; add direct observation recording and a derived status view. The public demo should show that an observation can be recorded without implying release approval.

Do not publish copied company source, internal URLs or IPs, real logs, customer or Jira content, credentials, deployment procedures, or company-specific API schemas. Recreate the behavior with fictional resources and clearly label it as a synthetic model.
