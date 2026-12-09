#!/usr/bin/env sh
# macOS and Linux: import every tool and agent in this folder into your active
# watsonx Orchestrate environment, with your initials appended to each name.
#
#   ./import.sh              # asks for your initials, then imports
#   ./import.sh --dry-run    # shows what would be imported, imports nothing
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

printf "Your initials (2-4 letters): "
read -r INITIALS
"$PY" import_assets.py --initials "$INITIALS" "$@"
