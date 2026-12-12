#!/bin/bash
# Shared by every .bats file: a throwaway workspace per test (also the working directory, as in a
# checkout), the runner variables the actions read, an empty fake bin folder first on PATH and the
# bats libraries. A file with its own setup calls common_setup first.

bats_require_minimum_version 1.5.0
bats_load_library bats-support
bats_load_library bats-assert
bats_load_library bats-file

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$TESTS_DIR/.." && pwd)"
ACTIONS_DIR="$REPO_ROOT/actions"
export TESTS_DIR REPO_ROOT ACTIONS_DIR

. "$TESTS_DIR/helpers/fakes.bash"

common_setup() {
  export WORKSPACE="$BATS_TEST_TMPDIR/workspace"
  export RUNNER_TEMP="$BATS_TEST_TMPDIR/runner-temp"
  export GITHUB_OUTPUT="$BATS_TEST_TMPDIR/github-output"
  export FAKE_LOG="$BATS_TEST_TMPDIR/fake-log"
  export FAKE_BIN="$BATS_TEST_TMPDIR/fake-bin"
  export PATH="$FAKE_BIN:$PATH"
  mkdir -p "$WORKSPACE" "$RUNNER_TEMP" "$FAKE_BIN"
  : > "$GITHUB_OUTPUT"
  cd "$WORKSPACE"
}

# Clean fakes for the next test, whatever this one left behind.
common_teardown() {
  rm -rf "$FAKE_LOG" "$FAKE_BIN"
}

setup() {
  common_setup
}

teardown() {
  common_teardown
}
