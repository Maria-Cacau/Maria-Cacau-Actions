"""The files around results.json: the checksum list, the job summary table and the human report."""

import hashlib
import json
import pathlib

TEMPLATE = pathlib.Path(__file__).resolve().parent / 'report-template' / 'report.html'
PLACEHOLDER = '__RESULTS__'


def sums(root: pathlib.Path) -> int:
    """Writes SHA256SUMS for every file of the evidence dir; returns the number of files."""
    files = sorted(p for p in root.rglob('*') if p.is_file() and p.name != 'SHA256SUMS')
    lines = ''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root).as_posix()}\n' for p in files)
    (root / 'SHA256SUMS').write_text(lines, encoding='utf-8')
    return len(files)


def summary(results: dict) -> str:
    rows = ['| Cenário | Resultado | Passos | Maior diferença (px) | Problemas |', '|---|---|---|---|---|']
    for r in results['results']:
        worst = max([s['image']['changed'] for s in r['steps']] or [0])
        rows.append(f'| {r["id"]} — {r["title"]} | {"APROVADO" if r["ok"] else "REPROVADO"} | {len(r["steps"])} | {worst} | {len(r["problems"])} |')
    passed = sum(r['ok'] for r in results['results'])
    rule = 'permitido por allow-missing' if results['allow_missing'] else 'reprova'
    rows += ['', f'{passed} de {len(results["results"])} cenários aprovados; {len(results["missing"])} essenciais sem teste ({rule}). Cenários lidos de: {results["source"]}.']
    if results.get('installer'):
        rows.append(f'Instalador: {results["installer"]["file"]} (sha256 {results["installer"]["sha256"]}).')
    if results['missing']:
        rows += ['', 'Sem teste (não cobertos):'] + [f'- {m["id"]} — {m["title"]}' for m in results['missing']]
    rows += [f'- {r["id"]}: {p}' for r in results['results'] for p in r['problems']]
    return '\n'.join(rows)


def report(root: pathlib.Path, template: pathlib.Path = TEMPLATE) -> pathlib.Path:
    """report.html = the template with results.json placed in it. The template holds the whole look and does all the
    rendering, so replacing it changes the report without touching the engine."""
    data = json.dumps(json.loads((root / 'results.json').read_text(encoding='utf-8')), ensure_ascii=False).replace('</', '<\\/')
    page = template.read_text(encoding='utf-8')
    if PLACEHOLDER not in page:
        raise ValueError(f'the report template {template} has no {PLACEHOLDER} placeholder')
    out = root / 'report.html'
    out.write_text(page.replace(PLACEHOLDER, data), encoding='utf-8')
    return out
