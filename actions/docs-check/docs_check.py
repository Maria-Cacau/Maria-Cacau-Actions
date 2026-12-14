"""Help-docs check of an app pull request: `rule` (a PR labelled `enhancement` needs a help change unless it
carries `no-docs`) or `build` (the help site, from the wiki folder in DOCS_WIKI).

A help change is the branch `pr-<number>` in the app's wiki repository. An epic PR gets its help through the
smaller PRs merged into the epic, so it passes when the published wiki has the merge commit of one. Labels come
from the API, never from the event, and every value reaches the script through the environment.
"""

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

TITLE = "Ajuda do PR"
SITE_TITLE = "Site da ajuda"
SITE_PACKAGE = Path("tools/docs_site")
MERGE_SUBJECT = re.compile(r"Merge wiki for #(\d+)")
EPIC_PAGES = 3  # of 100 closed PRs each: bounds the lookup of the PRs merged into an epic
TAIL_LINES = 10


class CheckError(Exception):
    """A problem to report as the annotation of a failed check; the message is the annotation."""


def annotate(level: str, title: str, message: str) -> None:
    # A newline would end the workflow command.
    print(f"::{level} title={title}::{message.replace('%', '%25').replace(chr(13), '%0D').replace(chr(10), '%0A')}")


def gh_api(path: str):
    result = subprocess.run(["gh", "api", "-X", "GET", path], capture_output=True, text=True)
    if result.returncode != 0:
        raise CheckError(f"Falha na API do GitHub: GET {path}: {(result.stderr or result.stdout).strip()}")
    return json.loads(result.stdout)


def git_env(token: str) -> dict[str, str]:
    """Hands the token to git through the environment: argv and the remote URL stay free of it."""
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    print(f"::add-mask::{basic}")
    return {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.extraheader",
        "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
    }


def wiki_git(args: list[str], env: dict[str, str]) -> str:
    result = subprocess.run(["git", *args], env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise CheckError(f"Wiki inacessível, não deu para conferir a ajuda (a wiki está ativa?): {result.stderr.strip()}")
    return result.stdout


def wiki_has_branch(url: str, name: str, env: dict[str, str]) -> bool:
    return bool(wiki_git(["ls-remote", "--heads", url, f"refs/heads/{name}"], env).strip())


def wiki_merged_prs(url: str, env: dict[str, str]) -> set[int]:
    """Numbers of the PRs whose wiki was published: the subjects the wiki merge writes."""
    with tempfile.TemporaryDirectory() as work:
        wiki_git(["clone", "--bare", "--quiet", url, work], env)
        log = wiki_git(["-C", work, "log", "--format=%s", "--grep=^Merge wiki for #"], env)
    found = (MERGE_SUBJECT.fullmatch(line) for line in log.splitlines())
    return {int(match.group(1)) for match in found if match}


def epic_merged_prs(repository: str, epic: str) -> set[int]:
    """Numbers of the PRs merged into the epic branch: a bounded number of pages, the newest first."""
    numbers: set[int] = set()
    for page in range(1, EPIC_PAGES + 1):
        query = urllib.parse.urlencode(
            {"state": "closed", "base": epic, "sort": "updated", "direction": "desc", "per_page": 100, "page": page}
        )
        closed = gh_api(f"repos/{repository}/pulls?{query}")
        numbers |= {pull["number"] for pull in closed if pull.get("merged_at")}
        if len(closed) < 100:
            break
    return numbers


def decide(pull: dict, repository: str, token: str) -> tuple[bool, str]:
    """(passes, message in Portuguese) for a pull request of the API. Raises CheckError on an API or wiki failure."""
    labels, number = {label["name"] for label in pull["labels"]}, pull["number"]
    if "no-docs" in labels:
        return True, "Label `no-docs`: sem exigência de ajuda."
    if "enhancement" not in labels:
        return True, "Sem label `enhancement`: nenhuma mudança de ajuda exigida."

    url, env = f"https://github.com/{repository}.wiki.git", git_env(token)
    if wiki_has_branch(url, f"pr-{number}", env):
        return True, f"Ajuda do PR na branch `pr-{number}` da wiki."

    # A fork cannot name a branch after an epic: its head repository is not this one.
    epic = (pull["head"].get("repo") or {}).get("full_name") == repository and pull["head"]["ref"].startswith("epic/")
    if epic:
        published = wiki_merged_prs(url, env) & epic_merged_prs(repository, pull["head"]["ref"])
        if published:
            return True, f"Ajuda da épica chegou pelos PRs: {', '.join(f'#{n}' for n in sorted(published))}."
    reason = f"falta a branch `pr-{number}` na wiki" + (" e nenhum PR mergeado na épica tem a ajuda publicada" if epic else "")
    return False, (
        f"PR `enhancement` sem mudança na ajuda: {reason}. "
        f"Saídas: preparar o texto na branch `pr-{number}` da wiki, ou pôr a label `no-docs`."
    )


def run_rule(env: dict) -> int:
    repository = env["REPOSITORY"]
    pull = gh_api(f"repos/{repository}/pulls/{env['PR_NUMBER']}")
    passes, message = decide(pull, repository, env["GH_TOKEN"])
    annotate("notice" if passes else "error", TITLE, message)
    return 0 if passes else 1


def run_build(env: dict) -> int:
    root = Path(env.get("GITHUB_WORKSPACE") or ".")
    if not (root / SITE_PACKAGE).is_dir():
        annotate("notice", SITE_TITLE, f"Sem `{SITE_PACKAGE}` neste checkout: site da ajuda não montado.")
        return 0
    if not env.get("DOCS_WIKI"):
        raise CheckError("A pasta da wiki (DOCS_WIKI) não foi definida.")
    requirements = SITE_PACKAGE / "requirements.txt"
    steps = [("Falha ao montar o site da ajuda", [sys.executable, "-m", "tools.docs_site"])]
    if (root / requirements).is_file():
        steps.insert(0, ("Falha ao instalar as dependências do site da ajuda", [sys.executable, "-m", "pip", "install", "-r", str(requirements)]))
    for failure, command in steps:
        result = subprocess.run(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        print(result.stdout, end="")
        if result.returncode != 0:
            tail = [line for line in result.stdout.splitlines() if line.strip()][-TAIL_LINES:]
            raise CheckError("\n".join([failure, *tail]))
    return 0


def main() -> None:
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    parts = {"rule": run_rule, "build": run_build}
    if part not in parts:
        sys.exit(f"unknown part '{part}' (rule or build)")
    try:
        sys.exit(parts[part](os.environ))
    except CheckError as problem:
        annotate("error", SITE_TITLE if part == "build" else TITLE, str(problem))
        sys.exit(1)


if __name__ == "__main__":
    main()
