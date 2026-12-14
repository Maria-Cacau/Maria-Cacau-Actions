"""Validate verdict, and the final Result of the whole run."""

import json
import pathlib


def verdict(results: dict) -> tuple[bool, str]:
    failed = [r['id'] for r in results['results'] if not r['ok']]
    if not results.get('installer'):
        return False, 'Validate FAILED: the evidence has no installer record (file and sha256)'
    if failed:
        return False, f'Validate FAILED: {failed}'
    if not results['results']:
        return False, 'Validate FAILED: no scenario validated'
    if results.get('problems'):
        return False, f'Validate FAILED: scenarios with problems {[p["id"] for p in results["problems"]]}'
    unaccepted = [m['id'] for m in results['missing'] if m['id'] not in results['allowed_missing']]
    if unaccepted:
        return False, f'Validate FAILED: essential scenarios without a test that are not on the allowed-missing list: {unaccepted}'
    if results.get('orphans'):
        return False, f'Validate FAILED: registry entries of scenarios that are not essential any more: {results["orphans"]}'
    return True, f'Validate passed: {len(results["results"])} scenarios'


def result(needs: dict) -> tuple[bool, str]:
    """The Result job. `needs` is the `needs` context: {job: {result, outputs}}.

    Not a release pull request: green (the heavy jobs were skipped on purpose). Release: every job succeeded."""
    if needs['scenarios']['result'] != 'success':
        return False, f'Scenarios did not succeed ({needs["scenarios"]["result"]})'
    release = needs['scenarios'].get('outputs', {}).get('release')
    if release not in ('true', 'false'):
        return False, f'Scenarios did not say whether this is a release pull request (release={release!r})'
    if release != 'true':
        broken = {name: job['result'] for name, job in needs.items() if job['result'] in ('failure', 'cancelled')}
        return (False, f'jobs broke on a non-release pull request: {broken}') if broken else (True, 'not a release pull request: nothing to regress')
    bad = {name: job['result'] for name, job in needs.items() if job['result'] != 'success'}
    return (False, f'Regression is not green: {bad}') if bad else (True, 'Regression is green')


def read_results(evidence: pathlib.Path) -> dict:
    return json.loads((evidence / 'results.json').read_text(encoding='utf-8'))
