"""Where the app-specific part lives, under the tests folder of the calling repository.

  registry.json    scenario id -> {test, hash}
  vocabulary.json  {counts, flags, labels}: how scenario text names a value and what the report calls it
  scenarios/       one or more files with the `test_*` functions
  states.py        STATES: start state name -> reset function (optional)
  references/      <scenario id>/NN.png, the accepted images
"""

import json
import pathlib


def read_json(path: pathlib.Path, default=None):
    if not path.is_file():
        if default is None:
            raise FileNotFoundError(f'{path} does not exist')
        return default
    return json.loads(path.read_text(encoding='utf-8'))


def registry(tests: pathlib.Path) -> dict:
    return read_json(tests / 'registry.json')


def vocabulary(tests: pathlib.Path) -> dict:
    return read_json(tests / 'vocabulary.json', {})


def scenario_files(tests: pathlib.Path) -> list[pathlib.Path]:
    return sorted(p for p in (tests / 'scenarios').glob('*.py') if not p.name.startswith('_'))
