"""Reads the essential scenarios from the Notion test-case database, live, with the public API (stdlib only)."""

import hashlib
import json
import re
import time
import urllib.error
import urllib.request

API = 'https://api.notion.com'
VERSION = '2025-09-03'
SECTION = 'Cenário'
FILTER = {'and': [{'property': 'Essencial', 'checkbox': {'equals': True}},
                  {'property': 'Ativo', 'checkbox': {'equals': True}}]}
RETRY_CODES = (429, 500, 502, 503)


class NotionError(RuntimeError):
    """A failure whose message is already written for the person reading the job log."""


def normalize(text: str) -> str:
    """One line per step, inner whitespace collapsed, so cosmetic edits do not change the hash."""
    lines = (re.sub(r'\s+', ' ', line).strip() for line in text.splitlines())
    return '\n'.join(line for line in lines if line)


def text_hash(text: str) -> str:
    return 'sha256:' + hashlib.sha256(normalize(text).encode('utf-8')).hexdigest()


def plain(rich_text: list[dict]) -> str:
    return ''.join(part.get('plain_text', '') for part in rich_text)


def scenario_text(blocks: list[dict]) -> str:
    """The paragraphs under the heading "Cenário", up to the next heading."""
    lines: list[str] = []
    inside = False
    for block in blocks:
        kind = block['type']
        if kind.startswith('heading_'):
            inside = plain(block[kind].get('rich_text', [])).strip() == SECTION
            continue
        if inside and 'rich_text' in block.get(kind, {}):
            lines.append(plain(block[kind]['rich_text']))
    return normalize('\n'.join(lines))


def scenario_from_page(page: dict, blocks: list[dict]) -> dict:
    props = page['properties']
    unique = props['ID']['unique_id']
    text = scenario_text(blocks)
    return {'id': f'{unique["prefix"]}-{unique["number"]}', 'title': plain(props['Cenário']['title']),
            'text': text, 'text_hash': text_hash(text), 'last_edited': page['last_edited_time']}


def order_key(scenario: dict) -> int:
    return int(scenario['id'].rsplit('-', 1)[1])


def read_all(call, data_source: str) -> list[dict]:
    """`call(method, path, body)` returns the parsed JSON answer; follows pagination."""
    pages, cursor = [], None
    while True:
        body = {'page_size': 100, 'filter': FILTER, **({'start_cursor': cursor} if cursor else {})}
        answer = call('POST', f'/v1/data_sources/{data_source}/query', body)
        pages += answer['results']
        if not answer.get('has_more'):
            break
        cursor = answer['next_cursor']
    scenarios = []
    for page in pages:
        blocks, cursor = [], None
        while True:
            query = f'?page_size=100{f"&start_cursor={cursor}" if cursor else ""}'
            answer = call('GET', f'/v1/blocks/{page["id"]}/children{query}', None)
            blocks += answer['results']
            if not answer.get('has_more'):
                break
            cursor = answer['next_cursor']
        scenarios.append(scenario_from_page(page, blocks))
    return sorted(scenarios, key=order_key)


def explain(code: int, what: str) -> str:
    """The message for an HTTP failure; the answer body is never printed."""
    if code == 401:
        return 'Notion rejected the token (401): the notion-token secret is empty, wrong or revoked'
    if code in (403, 404):
        return (f'Notion cannot read {what} ({code}): the scenarios database must be shared with the integration '
                f'that owns the notion-token secret (Notion: the database menu, Connections, add the integration)')
    return f'Notion API failed reading {what}: HTTP {code}'


def api_call(token: str, opener=urllib.request.urlopen, sleep=time.sleep):
    def call(method: str, path: str, body):
        what = 'the scenarios database' if '/data_sources/' in path else 'a scenario page'
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(API + path, data=data, method=method, headers={
            'Authorization': f'Bearer {token}', 'Notion-Version': VERSION, 'Content-Type': 'application/json'})
        for attempt in range(5):
            try:
                with opener(request, timeout=60) as answer:
                    return json.load(answer)
            except urllib.error.HTTPError as error:
                if error.code not in RETRY_CODES or attempt == 4:
                    raise NotionError(explain(error.code, what)) from None
            except urllib.error.URLError as error:
                if attempt == 4:
                    raise NotionError(f'Notion API is unreachable: {error.reason}') from None
            sleep(2 ** attempt)
    return call
