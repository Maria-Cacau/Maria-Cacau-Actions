#!/usr/bin/env bats
# actions/ui-snapshot-commands/build_commands.sh
#
# Scenario map
#   valid inputs         -> setup/test/generate written to GITHUB_OUTPUT, byte for byte
#   install              -> empty omits `pip install`; filled adds it; every forbidden char refused
#   fonts-command        -> empty omits the font check; filled is the last setup line; forbidden refused
#   tests                -> empty refused; forbidden refused; several paths accepted
#   marker / report      -> empty refused; forbidden refused
#   qt-platform          -> empty is offscreen; windows exports it without the font folder; any other value refused
#   enabled              -> every path exists: true; one missing: false + notice; all missing: false
#   refusal              -> exit 1, `::error::` naming the input, nothing written to GITHUB_OUTPUT

load ../helpers/common

setup() {
  common_setup
  export UI_INSTALL="." UI_FONTS="" UI_TESTS="tests/ui/test_snapshots.py"
  export UI_MARKER="snapshot" UI_REPORT="snapshot-report.json"
  mkdir -p tests/ui
  touch tests/ui/test_snapshots.py
}

build() {
  run -"${1:-0}" bash "$ACTIONS_DIR/ui-snapshot-commands/build_commands.sh"
}

# Every character the inputs must never carry: they end up in a command line that gets evaluated.
FORBIDDEN=(';' '&' '|' '$(id)' '`id`' '"' "'" $'\n')

assert_refused_for() {
  local input="$1" name="$2" value
  for value in "${FORBIDDEN[@]}"; do
    printf -v "$input" 'ab%scd' "$value"
    export "${input?}"
    run -1 bash "$ACTIONS_DIR/ui-snapshot-commands/build_commands.sh"
    assert_failure 1
    assert_output --partial "::error::Input '$name' is empty or has characters that are not allowed"
    assert_equal "$(cat "$GITHUB_OUTPUT")" ""
  done
}

@test "valid inputs write the exact setup, test and generate commands" {
  # Given
  export UI_INSTALL=".[test]" UI_FONTS="fc-list : family Inter"
  # When
  build
  # Then
  assert_success
  local env_prefix='export QT_QPA_PLATFORM=offscreen QT_SCALE_FACTOR=1 QT_ENABLE_HIGHDPI_SCALING=0 QT_FONT_DPI=96 PYTHONHASHSEED=0
if [ "${OS:-}" = Windows_NT ]; then export QT_QPA_FONTDIR=C:/Windows/Fonts; fi'
  local pytest_base='pytest -m "snapshot" tests/ui/test_snapshots.py'
  local tail='--basetemp=snapshot-tmp -p no:cacheprovider'
  local expected
  expected="setup<<EOF_CMD
$env_prefix
pip install -e \".[test]\"
fc-list : family Inter
EOF_CMD
test<<EOF_CMD
$env_prefix
$pytest_base $tail --snapshot-report=snapshot-report.json \${SNAPSHOT_IDS:+--snapshot-ids=\"\$SNAPSHOT_IDS\"}
EOF_CMD
generate<<EOF_CMD
$env_prefix
if [ \"\$SNAPSHOT_MODE\" = ids ]; then
  $pytest_base --snapshot-ids=\"\$SNAPSHOT_IDS\" --regen-all $tail
else
  $pytest_base --regen-all $tail
fi
EOF_CMD
enabled=true"
  assert_equal "$(cat "$GITHUB_OUTPUT")" "$expected"
}

@test "empty fonts-command omits the font check" {
  # Given
  export UI_FONTS=""
  # When
  build
  # Then
  assert_success
  run grep -c 'fc-list' "$GITHUB_OUTPUT"
  assert_output "0"
  assert_file_contains "$GITHUB_OUTPUT" '^pip install -e "\."$'
}

@test "fonts-command goes after the install in the setup" {
  # Given
  export UI_FONTS="fc-list Inter"
  # When
  build
  # Then
  assert_success
  assert_file_contains "$GITHUB_OUTPUT" '^pip install -e "\."$'
  run sed -n '/^setup<</,/^EOF_CMD$/p' "$GITHUB_OUTPUT"
  assert_line --index 4 "fc-list Inter"
}

@test "empty install omits pip install" {
  # Given
  export UI_INSTALL=""
  # When
  build
  # Then
  assert_success
  run grep -c 'pip install' "$GITHUB_OUTPUT"
  assert_output "0"
}

@test "install accepts extras and version specifiers" {
  # Given
  export UI_INSTALL=".[test,ui]>=1.0~2"
  # When
  build
  # Then
  assert_success
  assert_file_contains "$GITHUB_OUTPUT" '^pip install -e "\.\[test,ui\]>=1\.0~2"$'
}

@test "install refuses every forbidden character" {
  # Given / When / Then
  assert_refused_for UI_INSTALL install
}

@test "fonts-command refuses every forbidden character" {
  # Given / When / Then
  assert_refused_for UI_FONTS fonts-command
}

@test "tests refuses every forbidden character" {
  # Given / When / Then
  assert_refused_for UI_TESTS tests
}

@test "marker refuses every forbidden character" {
  # Given / When / Then
  assert_refused_for UI_MARKER marker
}

@test "report refuses every forbidden character" {
  # Given / When / Then
  assert_refused_for UI_REPORT report
}

@test "empty tests is refused" {
  # Given
  export UI_TESTS=""
  # When
  build 1
  # Then
  assert_failure 1
  assert_output --partial "::error::Input 'tests' is empty or has characters that are not allowed"
}

@test "empty marker is refused" {
  # Given
  export UI_MARKER=""
  # When
  build 1
  # Then
  assert_failure 1
  assert_output --partial "::error::Input 'marker' is empty or has characters that are not allowed"
}

@test "empty report is refused" {
  # Given
  export UI_REPORT=""
  # When
  build 1
  # Then
  assert_failure 1
  assert_output --partial "::error::Input 'report' is empty or has characters that are not allowed"
}

@test "tests path present sets enabled true with no notice" {
  # Given the default fixture: tests/ui/test_snapshots.py exists
  # When
  build
  # Then
  assert_success
  refute_output --partial "::notice::"
  assert_file_contains "$GITHUB_OUTPUT" '^enabled=true$'
}

@test "tests path missing sets enabled false and prints a notice" {
  # Given
  rm tests/ui/test_snapshots.py
  # When
  build
  # Then
  assert_success
  assert_output --partial "::notice::No snapshot tests at 'tests/ui/test_snapshots.py' yet: compare skipped"
  assert_file_contains "$GITHUB_OUTPUT" '^enabled=false$'
}

@test "multiple tests paths all present sets enabled true and are passed to pytest" {
  # Given
  touch tests/ui/test_other.py
  export UI_TESTS="tests/ui/test_snapshots.py tests/ui/test_other.py"
  # When
  build
  # Then
  assert_success
  assert_file_contains "$GITHUB_OUTPUT" '^enabled=true$'
  assert_file_contains "$GITHUB_OUTPUT" 'pytest -m "snapshot" tests/ui/test_snapshots.py tests/ui/test_other.py --basetemp'
}

@test "multiple tests paths with one missing sets enabled false" {
  # Given
  export UI_TESTS="tests/ui/test_snapshots.py tests/ui/missing.py"
  # When
  build
  # Then
  assert_success
  assert_output --partial "::notice::"
  assert_file_contains "$GITHUB_OUTPUT" '^enabled=false$'
}

@test "qt-platform windows uses the native platform and leaves the fonts to it" {
  # Given
  export UI_QT_PLATFORM="windows"
  # When
  build
  # Then
  assert_success
  run grep -c "QT_QPA_PLATFORM=windows" "$GITHUB_OUTPUT"
  assert_output "3"
  run grep -c "QT_QPA_FONTDIR" "$GITHUB_OUTPUT"
  assert_output "0"
}

@test "qt-platform empty keeps offscreen with the Windows font folder" {
  # Given
  export UI_QT_PLATFORM=""
  # When
  build
  # Then
  assert_success
  run grep -c "QT_QPA_PLATFORM=offscreen" "$GITHUB_OUTPUT"
  assert_output "3"
  run grep -c "QT_QPA_FONTDIR" "$GITHUB_OUTPUT"
  assert_output "3"
}

@test "qt-platform other than offscreen or windows is refused" {
  for value in xcb minimal 'windows;id' offscreen2; do
    export UI_QT_PLATFORM="$value"
    run -1 bash "$ACTIONS_DIR/ui-snapshot-commands/build_commands.sh"
    assert_output --partial "::error::Input 'qt-platform' is empty or has characters that are not allowed"
    assert_equal "$(cat "$GITHUB_OUTPUT")" ""
  done
}
