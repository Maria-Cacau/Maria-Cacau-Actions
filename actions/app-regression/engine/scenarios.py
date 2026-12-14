"""Scenarios step 1: reads the essential scenarios live from Notion and saves them as scenarios.json.

There is no fallback: a base the integration cannot read fails the job with a message that says so."""

import datetime
import json
import pathlib

import notion


def read(token: str, data_source: str, call=None) -> dict:
    if not token.strip():
        raise notion.NotionError('the notion-token secret is empty: pass the Notion integration token that can read the scenarios database')
    if not data_source.strip():
        raise notion.NotionError('the notion-data-source input is empty')
    scenarios = notion.read_all(call or notion.api_call(token.strip()), data_source.strip())
    if not scenarios:
        raise notion.NotionError('the scenarios database returned no essential, active scenario: check the Essencial and Ativo boxes')
    return {'source': 'notion-api', 'scenarios': scenarios}


def write(out: pathlib.Path, data: dict) -> None:
    data = {**data, 'generated': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(data["scenarios"])} essential scenarios from {data["source"]} -> {out}')
