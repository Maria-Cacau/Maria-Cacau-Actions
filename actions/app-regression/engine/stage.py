"""The Scenarios job as one sequence: scope, wait for the pre-merge, read Notion live, check the registry."""

import json
import os
import pathlib

import layout
import notion
import premerge
import registry
import scenarios
import scope


def write_outputs(path: str | None, values: dict) -> None:
    if path:
        with open(path, 'a', encoding='utf-8') as out:
            out.writelines(f'{key}={value}\n' for key, value in values.items())


def append_summary(path: str | None, text: str) -> None:
    if path:
        with open(path, 'a', encoding='utf-8') as out:
            out.write(text)


def job(env: dict, fetch=None, call=None) -> int:
    """Returns the exit code. `fetch` and `call` replace the GitHub and Notion transports in tests."""
    decision = scope.decide(env.get('HEAD_REF', ''), env.get('RELEASE_PREFIX', 'release/'))
    print(f'head={env.get("HEAD_REF", "")!r} prefix={env.get("RELEASE_PREFIX", "release/")!r} -> release={decision["release"]} version={decision["version"]!r}')
    write_outputs(env.get('GITHUB_OUTPUT'), {'release': str(decision['release']).lower(), 'version': decision['version']})
    if not decision['release']:
        return 0
    name = env.get('PREMERGE_CHECK', 'pipeline / Result')
    fetch = fetch or premerge.github_fetch(env['GH_TOKEN'], env['GITHUB_REPOSITORY'], env['HEAD_SHA'], name)
    premerge.wait(fetch, name, float(env.get('PREMERGE_TIMEOUT_MINUTES', '45')) * 60, float(env.get('PREMERGE_INTERVAL_SECONDS', '15')))

    tests = pathlib.Path(env['TESTS_DIR'])
    out = pathlib.Path('scenarios')
    data = scenarios.read(env.get('NOTION_TOKEN', ''), env.get('NOTION_DATA_SOURCE', ''), call)
    scenarios.write(out / 'scenarios.json', data)
    tests_by_name, duplicated = registry.find_tests(layout.scenario_files(tests))
    report = registry.check(data['scenarios'], layout.registry(tests), tests_by_name, env.get('ALLOWED_MISSING', '').replace(',', ' ').split(), duplicated)
    only = env.get('ONLY', '').replace(',', ' ').split()
    if only:  # a run of a few scenarios while the tests are written: the others are neither run nor reported
        report['covered'] = [c for c in report['covered'] if c['id'] in only]
    (out / 'coverage.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    text = registry.markdown(report)
    print(text)
    if report['missing']:
        print('::group::registry.json lines for the uncovered scenarios')
        print('\n'.join(registry.stub(m) for m in report['missing']))
        print('::endgroup::')
    append_summary(env.get('GITHUB_STEP_SUMMARY'), text)
    return 1 if report['failing'] else 0


def run(env: dict | None = None) -> int:
    env = dict(os.environ if env is None else env)
    try:
        return job(env)
    except (scope.ScopeError, premerge.PremergeError, notion.NotionError) as error:
        print(f'::error::{error}')
        return 1
