"""The files around results.json: the checksum list, the job summary table and the human report."""

import base64
import hashlib
import json
import pathlib

TEMPLATES = pathlib.Path(__file__).resolve().parent / 'report-template'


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
    rule = 'todos na lista de aceitos' if not [m for m in results['missing'] if m['id'] not in results['allowed_missing']] else 'há ids fora da lista, reprova'
    rows += ['', f'{passed} de {len(results["results"])} cenários aprovados; {len(results["missing"])} essenciais sem teste ({rule}). Cenários lidos de: {results["source"]}.']
    if results.get('installer'):
        rows.append(f'Instalador: {results["installer"]["file"]} (sha256 {results["installer"]["sha256"]}).')
    if results['missing']:
        rows += ['', 'Sem teste (não cobertos):'] + [f'- {m["id"]} — {m["title"]}' for m in results['missing']]
    rows += [f'- {r["id"]}: {p}' for r in results['results'] for p in r['problems']]
    return '\n'.join(rows)


def data_uri(path: pathlib.Path) -> str:
    kind = {'.png': 'image/png', '.gif': 'image/gif'}[path.suffix]
    return f'data:{kind};base64,{base64.b64encode(path.read_bytes()).decode("ascii")}'


def script_json(value) -> str:
    """JSON that can sit inside a <script> tag: the data cannot close it."""
    return json.dumps(value, ensure_ascii=False).replace('</', '<\\/')


def fill(template: pathlib.Path, **parts: str) -> str:
    page = template.read_text(encoding='utf-8')
    for key, text in parts.items():
        placeholder = f'__{key.upper()}__'
        if placeholder not in page:
            raise ValueError(f'the report template {template} has no {placeholder} placeholder')
        page = page.replace(placeholder, text)
    return page


def report(root: pathlib.Path, templates: pathlib.Path = TEMPLATES) -> pathlib.Path:
    """The human report: index.html (totals, the scenarios, what is uncovered) and one self-contained
    <id>.html per scenario (GIF, scenario text, expected x read, steps; images embedded, so a double click opens it).
    The templates hold the whole look and do all the rendering from results.json, so replacing them changes the
    report without touching the engine. The index gets results.json; a scenario page gets the same JSON reduced to
    its scenario, and the images of that scenario by file name."""
    results = json.loads((root / 'results.json').read_text(encoding='utf-8'))
    for result in results['results']:
        folder = root / result['id']
        names = ['run.gif'] + [prefix + step['shot'] for step in result['steps'] for prefix in ('', 'ref-', 'diff-')]
        assets = {name: data_uri(folder / name) for name in names if (folder / name).is_file()}
        page = fill(templates / 'scenario.html', results=script_json({**results, 'results': [result]}), assets=script_json(assets))
        (root / f'{result["id"]}.html').write_text(page, encoding='utf-8')
    out = root / 'index.html'
    out.write_text(fill(templates / 'index.html', results=script_json(results)), encoding='utf-8')
    return out
