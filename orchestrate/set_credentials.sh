#!/usr/bin/env sh
# macOS and Linux: set or change the credentials of every connection (Slack, for
# notify_sales_rep and escalate_to_human) without re-importing anything. Answer N to switch one off again.
set -e
cd "$(dirname "$0")"

# import_assets.py needs PyYAML (the ADK installs it). Use the first Python that has it; PYTHON overrides.
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import yaml" >/dev/null 2>&1; then PY=$c; break; fi
  done
fi
if [ -z "$PY" ]; then
  echo "No Python with PyYAML found. Install it into the Python that has the ADK: pip install pyyaml"
  exit 1
fi

if ! command -v orchestrate >/dev/null 2>&1; then
  echo "The orchestrate CLI is not on your PATH."
  echo "Install the ADK first: pip install ibm-watsonx-orchestrate"
  exit 1
fi

printf "Your initials (the same ones you imported with): "
read -r INITIALS
"$PY" import_assets.py --initials "$INITIALS" --credentials-only "$@"
