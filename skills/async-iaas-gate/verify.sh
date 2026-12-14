#!/usr/bin/env bash
set -euo pipefail

python3 -m qa_agent.cli evaluate examples/pass-running-vm.json >/dev/null

set +e
python3 -m qa_agent.cli evaluate examples/fail-http202-pending.json >/dev/null
status=$?
set -e
if [ "$status" -ne 2 ]; then
  echo "expected exit code 2 for fail-http202-pending.json, got $status" >&2
  exit 1
fi

set +e
python3 -m qa_agent.cli evaluate examples/fail-stale-review.json >/dev/null
status=$?
set -e
if [ "$status" -ne 2 ]; then
  echo "expected exit code 2 for fail-stale-review.json, got $status" >&2
  exit 1
fi

echo "async-iaas-gate contract verified"
