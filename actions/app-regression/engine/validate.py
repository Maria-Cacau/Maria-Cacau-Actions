"""Validate (no LLM): expected values vs what UI Automation read, images vs references, unexpected dialogs.

Copies the regression folders into the evidence dir, adds ref-NN.png/diff-NN.png where an image differs from
its reference, and writes results.json: the data of the report, with every label in the language of the screen.
The exit code is always 0 here; verdict.py turns results into red/green."""

import json
import pathlib
import shutil

import compare
import expected
import layout


def check_expectations(scenario: dict, run: dict, vocabulary: dict) -> tuple[list[dict], list[str]]:
    """One row per expected value: covered and equal, wrong, or covered by no check (a failure)."""
    parsed = expected.parse(scenario['text'], vocabulary)
    rows, problems = [], []
    steps = run['steps']
    if len(steps) != len(parsed['lines']):
        problems.append(f'o cenário tem {len(parsed["lines"])} linhas mas a execução registrou {len(steps)} passos')
    for item in parsed['expectations']:
        reads = steps[item['line']].get('reads', {}) if item['line'] < len(steps) else {}
        label = expected.label(item['key'], vocabulary)
        if item['key'] not in reads:
            row = {**item, 'label': label, 'read': None, 'status': 'nenhuma verificação cobre este valor'}
        elif reads[item['key']] == item['value']:
            row = {**item, 'label': label, 'read': reads[item['key']], 'status': 'ok'}
        else:
            row = {**item, 'label': label, 'read': reads[item['key']], 'status': 'valor lido diferente do esperado'}
        rows.append(row)
        if row['status'] != 'ok':
            problems.append(f'esperado {label} = {item["value"]!r}: {row["status"]} (lido {row["read"]!r})')
    for index in parsed['unparsed']:
        problems.append(f'a linha {index + 1} ({parsed["lines"][index]["text"]!r}) promete algo, mas nenhum valor esperado foi reconhecido nela')
    return rows, problems


def check_steps(scenario_id: str, run: dict, references: pathlib.Path, folder: pathlib.Path, vocabulary: dict) -> list[dict]:
    rows = []
    for step in run['steps']:
        shot = folder / step['shot']
        reference = references / scenario_id / step['shot']
        result = compare.compare_files(reference, shot, step.get('masks', []), folder / f'diff-{step["shot"]}')
        if not result['identical'] and reference.is_file():
            shutil.copy(reference, folder / f'ref-{step["shot"]}')
        problems = []
        if not step['ok']:
            problems.append(f'o passo falhou durante a execução: {step.get("error", "")}')
        if not result['ok']:
            problems.append(f'imagem: {result["why"]}')
        promised = step.get('expected_dialog', '')
        unexpected = [d for d in step.get('dialogs', []) if not promised or promised not in d]
        if unexpected:
            problems.append(f'diálogo inesperado: {unexpected}')
        if promised and not any(promised in d for d in step.get('dialogs', [])):
            problems.append(f'o diálogo com "{promised}" não estava aberto')
        reads = [{'label': expected.label(key, vocabulary), 'value': value} for key, value in step.get('reads', {}).items()]
        rows.append({'n': step['n'], 'keyword': step['keyword'], 'text': step['text'], 'shot': step['shot'], 'reads': reads,
                     'image': result, 'dialogs': step.get('dialogs', []), 'ok': not problems, 'problems': problems,
                     'seconds': step.get('seconds', 0)})
    return rows


def validate_scenario(entry: dict, scenario: dict, regression: pathlib.Path, references: pathlib.Path, evidence: pathlib.Path, vocabulary: dict | None = None) -> dict:
    vocabulary = vocabulary or {}
    result = {'id': entry['id'], 'title': scenario['title'], 'test': entry['test'], 'text': scenario['text'], 'ok': False, 'problems': [],
              'expectations': [], 'steps': []}
    source = regression / entry['id']
    if not (source / 'scenario.json').is_file():
        result['problems'].append('o job Regression não gerou evidência para este cenário')
        return result
    folder = evidence / entry['id']
    shutil.copytree(source, folder, dirs_exist_ok=True)
    run = json.loads((folder / 'scenario.json').read_text(encoding='utf-8'))
    result['seconds'] = run.get('seconds', 0)
    result['session'] = run.get('session', '')
    result['has_gif'] = (folder / 'run.gif').is_file()
    if run.get('text_hash') != scenario['text_hash']:
        result['problems'].append('a execução usou um texto de cenário diferente do validado')
    result['expectations'], expectation_problems = check_expectations(scenario, run, vocabulary)
    result['problems'] += expectation_problems
    result['steps'] = check_steps(entry['id'], run, references, folder, vocabulary)
    result['problems'] += [f'passo {s["n"]}: {p}' for s in result['steps'] for p in s['problems']]
    result['ok'] = not result['problems']
    return result


def validate_all(scenarios: dict, coverage: dict, regression: pathlib.Path, tests: pathlib.Path, evidence: pathlib.Path, version: str, env: dict) -> dict:
    vocabulary = layout.vocabulary(tests)
    by_id = {s['id']: s for s in scenarios['scenarios']}
    evidence.mkdir(parents=True, exist_ok=True)
    installer_file = regression / 'installer.json'
    installer = json.loads(installer_file.read_text(encoding='utf-8')) if installer_file.is_file() else None
    if installer:
        shutil.copy(installer_file, evidence / 'installer.json')
    results = [validate_scenario(entry, by_id[entry['id']], regression, tests / 'references', evidence, vocabulary) for entry in coverage['covered']]
    summary = {'version': version, 'commit': env.get('HEAD_SHA', ''), 'run_id': env.get('GITHUB_RUN_ID', ''),
               'source': scenarios['source'], 'generated': scenarios.get('generated', ''), 'installer': installer,
               'results': results, 'missing': coverage['missing'], 'problems': coverage['problems'], 'orphans': coverage.get('orphans', []),
               'allow_missing': coverage['allow_missing'], 'ok': all(r['ok'] for r in results) and bool(results) and installer is not None}
    (evidence / 'results.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for r in results:
        print('PASS' if r['ok'] else 'FAIL', r['id'], r['title'])
        for p in r['problems']:
            print('   -', p)
    return summary
