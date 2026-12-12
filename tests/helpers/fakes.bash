#!/bin/bash
# Fakes, the mocks of a script: tests/fakes/fake installed under a tool's name, first on PATH.
# Only the tools a test installs are faked; everything else (bash, grep, printf) stays real.
#
#   fake_returns <tool> [--stdout text] [--stderr text] [--exit N]   install and set the answer
#   fake_calls <tool>                       one line per call, the arguments
#   fake_assert_called <tool> [args]        called at least once (with exactly these args, if given)
#   fake_assert_not_called <tool>

FAKES_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../fakes" && pwd)"

fake_install() {
  mkdir -p "$FAKE_BIN"
  ln -sf "$FAKES_DIR/fake" "$FAKE_BIN/$1"
}

fake_returns() {
  local tool="$1"
  shift
  fake_install "$tool"
  mkdir -p "$FAKE_LOG"
  while [ $# -gt 0 ]; do
    case "$1" in
      --stdout) printf '%s\n' "$2" > "$FAKE_LOG/$tool.stdout" ;;
      --stderr) printf '%s\n' "$2" > "$FAKE_LOG/$tool.stderr" ;;
      --exit) printf '%s\n' "$2" > "$FAKE_LOG/$tool.exit" ;;
      *)
        printf 'fake_returns: unknown option %s\n' "$1" >&2
        return 1
        ;;
    esac
    shift 2
  done
}

fake_calls() {
  [ -f "$FAKE_LOG/$1.calls" ] && cat "$FAKE_LOG/$1.calls"
  return 0
}

fake_assert_called() {
  if [ ! -s "$FAKE_LOG/$1.calls" ]; then
    printf '%s was not called\n' "$1" >&2
    return 1
  fi
  [ $# -lt 2 ] && return 0
  if ! grep -qxF -- "$2" "$FAKE_LOG/$1.calls"; then
    printf '%s was not called with: %s\ncalls:\n%s\n' "$1" "$2" "$(cat "$FAKE_LOG/$1.calls")" >&2
    return 1
  fi
}

fake_assert_not_called() {
  if [ -s "$FAKE_LOG/$1.calls" ]; then
    printf '%s was called:\n%s\n' "$1" "$(cat "$FAKE_LOG/$1.calls")" >&2
    return 1
  fi
}
