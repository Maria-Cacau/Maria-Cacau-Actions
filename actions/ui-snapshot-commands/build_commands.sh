#!/usr/bin/env bash
# Validates the snapshot inputs (they become command lines the KingsActions workflow evals) and builds
# the setup/test/generate commands. Inputs arrive only through the environment.
set -euo pipefail

fail() { echo "::error::Input '$1' is empty or has characters that are not allowed"; exit 1; }
[[ "$UI_INSTALL" =~ ^[][A-Za-z0-9_./,=\<\>~-]*$ ]] || fail install
[[ "$UI_FONTS" =~ ^[A-Za-z0-9_./:=,\ -]*$ ]] || fail fonts-command
[[ "$UI_TESTS" =~ ^[A-Za-z0-9_./:=,\ -]+$ ]] || fail tests
[[ "$UI_MARKER" =~ ^[A-Za-z0-9_\ ]+$ ]] || fail marker
[[ "$UI_REPORT" =~ ^[A-Za-z0-9_./-]+$ ]] || fail report
platform="${UI_QT_PLATFORM:-offscreen}"
[[ "$platform" =~ ^(offscreen|windows)$ ]] || fail qt-platform

# Until the module has snapshot tests the compare has nothing to run: callers skip it instead of failing.
enabled=true
for path in $UI_TESTS; do
  [ -e "$path" ] || enabled=false
done
[ "$enabled" = true ] || echo "::notice::No snapshot tests at '$UI_TESTS' yet: compare skipped"

# Same rendering on every run: the baselines are compared pixel by pixel.
# offscreen draws without a window and without the native style; windows draws with the native style,
# whose item margins are what make a widget lose pixels in a table cell.
env_prefix="export QT_QPA_PLATFORM=$platform QT_SCALE_FACTOR=1 QT_ENABLE_HIGHDPI_SCALING=0 QT_FONT_DPI=96 PYTHONHASHSEED=0"
# The offscreen platform ships its own empty font database: on Windows point it at the system fonts,
# or system families such as Segoe UI Variable are never found. The native platform reads them itself.
if [ "$platform" = offscreen ]; then
  env_prefix+=$'\nif [ "${OS:-}" = Windows_NT ]; then export QT_QPA_FONTDIR=C:/Windows/Fonts; fi'
fi
pytest_base="pytest -m \"$UI_MARKER\" $UI_TESTS"
pytest_tail='--basetemp=snapshot-tmp -p no:cacheprovider'

setup="$env_prefix"
[ -z "$UI_INSTALL" ] || setup+=$'\n'"pip install -e \"$UI_INSTALL\""
[ -z "$UI_FONTS" ] || setup+=$'\n'"$UI_FONTS"

# SNAPSHOT_IDS and SNAPSHOT_MODE stay literal: the KingsActions workflow sets them when it evals.
test="$env_prefix
$pytest_base $pytest_tail --snapshot-report=$UI_REPORT \${SNAPSHOT_IDS:+--snapshot-ids=\"\$SNAPSHOT_IDS\"}"
generate="$env_prefix
if [ \"\$SNAPSHOT_MODE\" = ids ]; then
  $pytest_base --snapshot-ids=\"\$SNAPSHOT_IDS\" --regen-all $pytest_tail
else
  $pytest_base --regen-all $pytest_tail
fi"

out() { printf '%s<<EOF_CMD\n%s\nEOF_CMD\n' "$1" "$2" >> "$GITHUB_OUTPUT"; }
out setup "$setup"
out test "$test"
out generate "$generate"
echo "enabled=$enabled" >> "$GITHUB_OUTPUT"
