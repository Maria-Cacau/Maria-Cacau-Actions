"""Waits for the pre-merge check of the pull request head (its pipeline Result), bounded."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request


class PremergeError(RuntimeError):
    pass


def judge(runs: list[dict]) -> tuple[str, str]:
    """('pending'|'success'|'failed', message) for the check runs found under one name; a re-run replaces the older one."""
    if not runs:
        return 'pending', 'the check has not started yet'
    latest = max(runs, key=lambda run: run['id'])
    if latest.get('status') != 'completed':
        return 'pending', f'the check is {latest.get("status")}'
    if latest.get('conclusion') == 'success':
        return 'success', 'the check passed'
    return 'failed', f'the check ended as {latest.get("conclusion")}'


def wait(fetch, name: str, timeout: float, interval: float, sleep=time.sleep, clock=time.monotonic) -> None:
    """Returns when the check passed; raises PremergeError when it failed or did not finish within `timeout` seconds."""
    deadline = clock() + timeout
    while True:
        verdict, why = judge(fetch())
        print(f'{name}: {why}', flush=True)
        if verdict == 'success':
            return
        if verdict == 'failed':
            raise PremergeError(f'{name} did not pass ({why}): fix the pull request first, the regression runs on a green pipeline')
        if clock() + interval > deadline:
            raise PremergeError(f'{name} did not finish within {int(timeout // 60)} minutes ({why})')
        sleep(interval)


def github_fetch(token: str, repository: str, sha: str, name: str, opener=urllib.request.urlopen):
    """The check runs named `name` on a commit, through the GitHub REST API (needs checks: read)."""
    query = urllib.parse.urlencode({'check_name': name, 'per_page': 100})
    request = urllib.request.Request(f'https://api.github.com/repos/{repository}/commits/{sha}/check-runs?{query}',
                                     headers={'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
                                              'X-GitHub-Api-Version': '2022-11-28'})

    def fetch() -> list[dict]:
        try:
            with opener(request, timeout=30) as answer:
                return json.load(answer)['check_runs']
        except urllib.error.HTTPError as error:
            if error.code >= 500:
                return []  # a hiccup of GitHub counts as "not there yet"; the deadline still ends the wait
            raise PremergeError(f'GitHub refused the check lookup (HTTP {error.code}): the caller needs checks: read') from None
        except urllib.error.URLError:
            return []
    return fetch
