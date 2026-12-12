#!/usr/bin/env bash
# Installs the generator requirements. An empty input would override an input default, so the default pin lives here.
set -euo pipefail

printf '%s\n' "${REQUIREMENTS:-fonttools==4.69.1}" > "$RUNNER_TEMP/assets-requirements.txt"
python -m pip install -r "$RUNNER_TEMP/assets-requirements.txt"
