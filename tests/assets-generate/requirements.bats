#!/usr/bin/env bats
# actions/assets-generate/requirements.sh
#
# Scenario map
#   requirements given   -> written one per line to the requirements file, installed with pip -r
#   requirements empty   -> the default pin (fonttools) is installed
#   pip fails            -> the script fails with pip's exit code
# python is a fake: nothing is ever installed.

load ../helpers/common

install() {
  run -"${1:-0}" bash "$ACTIONS_DIR/assets-generate/requirements.sh"
}

@test "given requirements are written to the file and installed" {
  # Given
  fake_returns python
  export REQUIREMENTS=$'fonttools==4.60.0\nPillow==11.0.0'
  # When
  install
  # Then
  assert_success
  fake_assert_called python "-m pip install -r $RUNNER_TEMP/assets-requirements.txt"
  assert_equal "$(cat "$RUNNER_TEMP/assets-requirements.txt")" $'fonttools==4.60.0\nPillow==11.0.0'
}

@test "empty requirements install the default fonttools pin" {
  # Given
  fake_returns python
  export REQUIREMENTS=""
  # When
  install
  # Then
  assert_success
  fake_assert_called python "-m pip install -r $RUNNER_TEMP/assets-requirements.txt"
  assert_equal "$(cat "$RUNNER_TEMP/assets-requirements.txt")" "fonttools==4.69.1"
}

@test "unset requirements install the default fonttools pin" {
  # Given
  fake_returns python
  unset REQUIREMENTS
  # When
  install
  # Then
  assert_success
  assert_equal "$(cat "$RUNNER_TEMP/assets-requirements.txt")" "fonttools==4.69.1"
}

@test "pip failure fails the script" {
  # Given
  fake_returns python --stderr "no matching distribution" --exit 1
  export REQUIREMENTS="nope==0"
  # When
  install 1
  # Then
  assert_failure 1
  assert_output --partial "no matching distribution"
}
