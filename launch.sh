#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ ! -x .venv/bin/python ]]; then
  echo 'Run the setup steps in README.md first.'
  exit 1
fi
exec .venv/bin/python -m deckdrive "$@"
