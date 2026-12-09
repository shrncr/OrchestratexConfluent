#!/usr/bin/env bash
# macOS and Linux: run the test payloads through the imported late order agent and validate the
# final JSON block. The work is done by run_agent_cases.py (see it for details).
#
#   INITIALS=sj bash tests/late_order_cases/run_agent_cases.sh                  # all cases
#   INITIALS=sj bash tests/late_order_cases/run_agent_cases.sh tc1_expedite tc5_escalate_high
#
# Env overrides: INITIALS, AGENT (full agent name), PYTHON, ORCHESTRATE (CLI command), OUT_DIR (raw outputs).
# Exit code is the number of failed cases (0 = all passed).
cd "$(dirname "$0")" || exit 99
if [ -z "${PYTHON:-}" ]; then
  if command -v python3 >/dev/null 2>&1; then PYTHON=python3; else PYTHON=python; fi
fi
exec "$PYTHON" run_agent_cases.py "$@"
