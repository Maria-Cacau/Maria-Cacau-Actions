#!/usr/bin/env bash
# Runs the custom command when given, otherwise the generator for the language. Inputs come from the environment.
set -euo pipefail

if [ -n "$COMMAND" ]; then
  bash -c "$COMMAND"
else
  python "$GENERATOR" --language "$LANGUAGE"
fi
