"""Parses the expected values out of a scenario's Given/When/Then text (Portuguese keywords).

Every value the scenario promises becomes an expectation with a key. Validation later demands that the
run read each key through UI Automation; a promise that nothing reads fails. The words that name a
value (counts, flags) and the labels shown in the report belong to the app and come from its vocabulary."""

import re

KEYWORDS = ('Dado', 'Quando', 'Então', 'E')
DATE = r'\d{2}/\d{2}/\d{4}'
DEFAULT_LABELS = {'date_start': 'Data inicial', 'date_end': 'Data final', 'total': 'Total geral'}


def lines(text: str) -> list[tuple[str, str, str]]:
    """(keyword, effective keyword, text without keyword): "E" inherits the previous keyword."""
    result, current = [], 'Dado'
    for raw in text.splitlines():
        word, _, rest = raw.strip().partition(' ')
        if word not in KEYWORDS:
            raise ValueError(f'line does not start with Dado/Quando/Então/E: {raw!r}')
        if word != 'E':
            current = word
        result.append((word, current, rest))
    return result


def line_expectations(effective: str, text: str, vocabulary: dict) -> list[tuple[str, object]]:
    found: list[tuple[str, object]] = []
    period = re.search(rf'({DATE}) a ({DATE})', text)
    if period:
        found += [('date_start', period.group(1)), ('date_end', period.group(2))]
    if effective != 'Então':
        return found
    counts = vocabulary.get('counts', {})  # noun prefix (singular or plural) -> key
    for number, noun in re.findall(r'(\d+) (\w+)', text):
        key = next((key for prefix, key in counts.items() if noun.startswith(prefix)), None)
        if key:
            found.append((key, int(number)))
    total = re.search(r'total geral é (\d+)', text)
    if total:
        found.append(('total', int(total.group(1))))
    table = re.search(r'tabela mostra (.+)$', text)
    if table:
        for part in re.split(r',| e ', table.group(1)):
            name, number = re.fullmatch(r'\s*(.+?)\s+(\d+)\s*', part).groups()
            found.append((f'product:{name}', int(number)))
    for phrase, key in vocabulary.get('flags', []):
        if phrase in text:
            found.append((key, True))
    return found


def parse(text: str, vocabulary: dict | None = None) -> dict:
    """{'lines': [...], 'expectations': [{key, value, line}], 'unparsed': [line index of Então lines with no value]}."""
    vocabulary = vocabulary or {}
    parsed = lines(text)
    expectations, unparsed, seen = [], [], set()
    for index, (_keyword, effective, rest) in enumerate(parsed):
        values = line_expectations(effective, rest, vocabulary)
        for key, value in values:
            if key not in seen:
                seen.add(key)
                expectations.append({'key': key, 'value': value, 'line': index})
        if effective == 'Então' and not values:
            unparsed.append(index)
    return {'lines': [{'keyword': k, 'effective': e, 'text': t} for k, e, t in parsed],
            'expectations': expectations, 'unparsed': unparsed}


def label(key: str, vocabulary: dict | None = None) -> str:
    """The name the screen uses for a key; a product row is its own name, an unknown key stays as it is."""
    names = {**DEFAULT_LABELS, **(vocabulary or {}).get('labels', {})}
    if key in names:
        return names[key]
    return key.split(':', 1)[1] if key.startswith('product:') else key
