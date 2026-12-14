"""Test registry: scenario id -> test -> text hash the test was written for.

An essential scenario with no test, or whose text changed after the test was written, is a problem."""

import ast
import pathlib


def defined_tests(source: str) -> set[str]:
    return {node.name for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')}


def find_tests(files: list[pathlib.Path]) -> tuple[dict[str, str], list[str]]:
    """({test name: file name}, names defined in more than one file). Files are read, never imported."""
    found: dict[str, str] = {}
    duplicated: list[str] = []
    for path in files:
        for name in sorted(defined_tests(path.read_text(encoding='utf-8'))):
            if name in found:
                duplicated.append(name)
            found[name] = path.name
    return found, sorted(set(duplicated))


def check(scenarios: list[dict], registry: dict, tests: dict[str, str], allowed_missing: list[str], duplicated: list[str] = ()) -> dict:
    """Classifies every essential scenario. `failing` is what makes the job red: a problem, a scenario without a test that is not
    on the explicit list of ids accepted as missing, or a registry entry whose scenario is no longer essential."""
    covered, problems, missing = [], [], []
    ids = {s['id'] for s in scenarios}
    for scenario in scenarios:
        entry = registry.get(scenario['id'])
        if entry is None:
            missing.append({'id': scenario['id'], 'title': scenario['title'], 'hash': scenario['text_hash']})
        elif entry['test'] not in tests:
            problems.append({'id': scenario['id'], 'title': scenario['title'], 'why': f'registered test {entry["test"]} does not exist'})
        elif entry['test'] in duplicated:
            problems.append({'id': scenario['id'], 'title': scenario['title'], 'why': f'test {entry["test"]} is defined in more than one file'})
        elif entry['hash'] != scenario['text_hash']:
            problems.append({'id': scenario['id'], 'title': scenario['title'],
                             'why': f'the scenario text changed after its test was written (registered {entry["hash"]}, now {scenario["text_hash"]})'})
        else:
            covered.append({'id': scenario['id'], 'title': scenario['title'], 'test': entry['test']})
    orphans = sorted(set(registry) - ids)
    unaccepted = [m['id'] for m in missing if m['id'] not in allowed_missing]
    failing = bool(problems) or bool(unaccepted) or bool(orphans)
    return {'covered': covered, 'problems': problems, 'missing': missing, 'orphans': orphans,
            'allowed_missing': sorted(allowed_missing), 'unaccepted': unaccepted, 'failing': failing}


def markdown(report: dict) -> str:
    """The job summary: what is covered, what is not, and a registry line ready to paste for each uncovered scenario."""
    rows = [f'### Scenarios: {len(report["covered"])} covered, {len(report["missing"])} not covered, {len(report["problems"])} problems', '']
    for problem in report['problems']:
        rows.append(f'- PROBLEM {problem["id"]} ({problem["title"]}): {problem["why"]}')
    if report['missing']:
        rows.append(f'- {len(report["missing"])} essential scenarios have no test ({len(report["unaccepted"])} not on the allowed-missing list, which fails):')
        rows += [f'  - {m["id"]}: {m["title"]}{"" if m["id"] in report["allowed_missing"] else "  <- NOT ACCEPTED"}' for m in report['missing']]
    for orphan in report['orphans']:
        rows.append(f'- FAILS: registry entry {orphan} is not an essential scenario any more')
    return '\n'.join(rows) + '\n'


def stub(entry: dict) -> str:
    """The registry.json line of an uncovered scenario, for the person who writes its test."""
    return f'"{entry["id"]}": {{"test": "test_<name>", "hash": "{entry["hash"]}"}}'
