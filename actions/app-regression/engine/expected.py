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


GLUE = {'e', 'a', 'o', 'os', 'as', 'de', 'do', 'da', 'um', 'uma', 'com', 'no', 'na', 'nos', 'nas', 'em', 'que'}  # words that promise nothing


def line_expectations(effective: str, text: str, vocabulary: dict) -> tuple[list[tuple[str, object]], str]:
    """(promised values, the text of the line that no value accounts for). Only an Então line has to be accounted for entirely."""
    found: list[tuple[str, object]] = []
    rest = text
    period = re.search(rf'({DATE}) a ({DATE})', rest)
    if period:
        found += [('date_start', period.group(1)), ('date_end', period.group(2))]
        rest = rest.replace(period.group(0), ' ')
    if effective != 'Então':
        return found, ''
    flagged: list[tuple[int, str]] = []
    for phrase, key in sorted(vocabulary.get('flags', []), key=lambda f: -len(f[0])):  # a flag is a whole phrase: "é 2" is not "é 25"
        pattern = rf'(?<!\w){re.escape(phrase)}(?!\w)'
        match = re.search(pattern, rest)
        if match:
            flagged.append((match.start(), key))
            rest = re.sub(pattern, lambda m: ' ' * len(m.group(0)), rest)  # same length, so the other phrases keep their place
    found += [(key, True) for _, key in sorted(flagged)]
    counts = vocabulary.get('counts', {})  # noun prefix (singular or plural) -> key

    def count(match: re.Match) -> str:
        key = next((key for prefix, key in counts.items() if match.group(2).startswith(prefix)), None)
        if key:
            found.append((key, int(match.group(1))))
        return ' ' if key else match.group(0)

    table = re.search(r'tabela mostra (.+)$', rest)
    if table:
        for part in re.split(r',| e ', table.group(1)):
            name, number = re.fullmatch(r'\s*(.+?)\s+(\d+)\s*', part).groups()
            found.append((f'product:{name}', int(number)))
        rest = rest.replace(table.group(0), ' ')
    total = re.search(r'total geral é (\d+)', rest)
    if total:
        found.append(('total', int(total.group(1))))
        rest = rest.replace(total.group(0), ' ')
    rest = re.sub(r'(\d+) (\w+)', count, rest)
    glue = GLUE | {g.lower() for g in vocabulary.get('glue', [])}
    return found, ' '.join(w for w in re.findall(r'\w+', rest) if w.lower() not in glue)


def parse(text: str, vocabulary: dict | None = None) -> dict:
    """{'lines', 'expectations': [{key, value, line}], 'unparsed': [Então lines with no value], 'leftover': {line: text no value accounts for},
    'conflicts': [keys promised with two different values]}."""
    vocabulary = vocabulary or {}
    parsed = lines(text)
    expectations, unparsed, leftover, conflicts, seen = [], [], {}, [], {}
    for index, (_keyword, effective, rest) in enumerate(parsed):
        values, extra = line_expectations(effective, rest, vocabulary)
        for key, value in values:
            if key not in seen:
                seen[key] = value
                expectations.append({'key': key, 'value': value, 'line': index})
            elif seen[key] != value and key not in conflicts:
                conflicts.append(key)
        if effective == 'Então' and not values:
            unparsed.append(index)
        if extra:
            leftover[index] = extra
    return {'lines': [{'keyword': k, 'effective': e, 'text': t} for k, e, t in parsed],
            'expectations': expectations, 'unparsed': unparsed, 'leftover': leftover, 'conflicts': conflicts}


def label(key: str, vocabulary: dict | None = None) -> str:
    """The name the screen uses for a key; a product row is its own name, an unknown key stays as it is."""
    names = {**DEFAULT_LABELS, **(vocabulary or {}).get('labels', {})}
    if key in names:
        return names[key]
    return key.split(':', 1)[1] if key.startswith('product:') else key
