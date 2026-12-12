#!/usr/bin/env bats
# actions/assets-generate/catalog.sh
#
# Scenario map
#   generator supports --json    -> catalog written to $RUNNER_TEMP/assets.json, path in GITHUB_OUTPUT
#   generator rejects --json     -> no output, no leftover file (a stale one is removed)
#   generator file missing       -> python never called, no output
# pip is faked in every test to prove the catalog step never installs anything.

load ../helpers/common

catalog() {
  run -0 bash "$ACTIONS_DIR/assets-generate/catalog.sh"
}

setup() {
  common_setup
  export GENERATOR="scripts/generate.py"
  mkdir scripts
  touch "$GENERATOR"
  fake_returns pip
}

@test "generator with --json writes the catalog and exports its path" {
  # Given
  fake_returns python --stdout '{"images":["logo"]}'
  # When
  catalog
  # Then
  assert_success
  fake_assert_called python "scripts/generate.py --json"
  assert_equal "$(cat "$RUNNER_TEMP/assets.json")" '{"images":["logo"]}'
  assert_equal "$(cat "$GITHUB_OUTPUT")" "path=$RUNNER_TEMP/assets.json"
  fake_assert_not_called pip
}

@test "generator without --json leaves the catalog empty" {
  # Given
  fake_returns python --stderr "unrecognized arguments: --json" --exit 2
  # When
  catalog
  # Then
  assert_success
  fake_assert_called python "scripts/generate.py --json"
  assert_equal "$(cat "$GITHUB_OUTPUT")" ""
  assert_file_not_exists "$RUNNER_TEMP/assets.json"
}

@test "generator without --json removes a stale catalog" {
  # Given
  echo old > "$RUNNER_TEMP/assets.json"
  fake_returns python --exit 2
  # When
  catalog
  # Then
  assert_success
  assert_file_not_exists "$RUNNER_TEMP/assets.json"
  assert_equal "$(cat "$GITHUB_OUTPUT")" ""
}

@test "missing generator file skips the call and leaves the catalog empty" {
  # Given
  rm "$GENERATOR"
  fake_returns python
  # When
  catalog
  # Then
  assert_success
  fake_assert_not_called python
  assert_equal "$(cat "$GITHUB_OUTPUT")" ""
  assert_file_not_exists "$RUNNER_TEMP/assets.json"
}
