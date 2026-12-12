#!/usr/bin/env bats
# actions/assets-generate/generate.sh
#
# Scenario map
#   no command   -> `python <generator> --language <language>`
#   command      -> runs the command through bash, the generator is not called
#   failure      -> a failing generator or command fails the script (exit code kept)
# The requirements install is requirements.sh (requirements.bats).

load ../helpers/common

generate() {
  run -"${1:-0}" bash "$ACTIONS_DIR/assets-generate/generate.sh"
}

@test "default command runs the generator with the language" {
  # Given
  fake_returns python
  export COMMAND="" GENERATOR="scripts/generate.py" LANGUAGE="swift"
  # When
  generate
  # Then
  assert_success
  fake_assert_called python "scripts/generate.py --language swift"
  assert_equal "$(fake_calls python | wc -l | tr -d ' ')" 1
}

@test "custom command replaces the default and the generator is not called" {
  # Given
  fake_returns python
  fake_returns make
  export COMMAND="make assets LANG=python" GENERATOR="scripts/generate.py" LANGUAGE="python"
  # When
  generate
  # Then
  assert_success
  fake_assert_called make "assets LANG=python"
  fake_assert_not_called python
}

@test "custom command runs from the current directory with its own shell syntax" {
  # Given
  fake_returns python
  export COMMAND="cd sub && python gen.py --language python" GENERATOR="x" LANGUAGE="python"
  mkdir sub
  # When
  generate
  # Then
  assert_success
  fake_assert_called python "gen.py --language python"
}

@test "failing generator fails the script with its exit code" {
  # Given
  fake_returns python --stderr "catalog error" --exit 3
  export COMMAND="" GENERATOR="scripts/generate.py" LANGUAGE="python"
  # When
  generate 3
  # Then
  assert_failure 3
  assert_output --partial "catalog error"
}

@test "failing custom command fails the script" {
  # Given
  export COMMAND="exit 7" GENERATOR="scripts/generate.py" LANGUAGE="python"
  # When
  generate 7
  # Then
  assert_failure 7
}
