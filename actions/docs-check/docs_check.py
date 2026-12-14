"""Help-docs check of an app pull request.

Three parts, picked by the first argument:
  rule     the label rule: a PR labelled `enhancement` needs a help change
  build    builds the help site from the wiki folder in DOCS_WIKI
  recheck  re-runs the job when a label edit changes the verdict of `rule`

A help change is the branch `pr-<number>` in the app's wiki repository. An epic PR gets its help through
the smaller PRs merged into the epic, so it passes when the published wiki has the merge commit of one.
Labels, branch names and the pull request come from the API and the environment, never from a command line.
"""

import base64
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from collections import deque
from pathlib import Path

# What the pipeline calls them. tests/docs-check checks both against app-pipeline.yml, so renaming
# the job or the step there without renaming it here fails the tests.
DOCS_JOB = "Docs"
RULE_STEP = "Docs label rule"

ENHANCEMENT = "enhancement"
NO_DOCS = "no-docs"
EPIC_PREFIX = "epic/"
BRANCH_PREFIX = "pr-"
MERGE_SUBJECT = re.compile(r"Merge wiki for #(\d+)")
EPIC_PAGES = 3  # of 100 closed PRs each: bounds the lookup of the PRs merged into an epic
TAIL_LINES = 10
POLL_SECONDS = 15
TITLE = "Ajuda do PR"
SITE_TITLE = "Site da ajuda"
SITE_PACKAGE = Path("tools/docs_site")


class ApiError(Exception):
    pass


class WikiError(Exception):
    pass


def gh_api(path: str):
    result = subprocess.run(["gh", "api", "-X", "GET", path], capture_output=True, text=True)
    if result.returncode != 0:
        raise ApiError(f"GET {path}: {(result.stderr or result.stdout).strip()}")
    return json.loads(result.stdout) if result.stdout.strip() else {}


def gh_rerun(repository: str, job_id: int) -> None:
    result = subprocess.run(
        ["gh", "api", "-X", "POST", f"repos/{repository}/actions/jobs/{job_id}/rerun"], capture_output=True, text=True
    )
    if result.returncode != 0:
        raise ApiError(f"rerun of job {job_id}: {(result.stderr or result.stdout).strip()}")


def escape(text: str) -> str:
    """Workflow-command data: a newline would end the annotation."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def error(title: str, message: str) -> None:
    print(f"::error title={title}::{escape(message)}")


def notice(title: str, message: str) -> None:
    print(f"::notice title={title}::{escape(message)}")


def auth_env(token: str) -> dict[str, str]:
    """Hands the token to git through the environment: argv and the remote URL stay free of it."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        print(f"::add-mask::{basic}")
        env.update(
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="http.extraheader",
            GIT_CONFIG_VALUE_0=f"Authorization: Basic {basic}",
        )
    return env


class Wiki:
    """Read-only view of `<repository>.wiki.git`."""

    def __init__(self, repository: str, token: str, server: str = "https://github.com"):
        self.url = f"{server}/{repository}.wiki.git"
        self.env = auth_env(token)

    def git(self, args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], env=self.env, capture_output=True, text=True)

    def has_branch(self, name: str) -> bool:
        listing = self.git(["ls-remote", "--heads", self.url, f"refs/heads/{name}"])
        if listing.returncode != 0:
            raise WikiError(listing.stderr.strip())
        return bool(listing.stdout.strip())

    def merged_prs(self) -> set[int]:
        """Numbers of the PRs whose wiki was published: the subjects the wiki merge writes."""
        with tempfile.TemporaryDirectory() as work:
            clone = self.git(["clone", "--bare", "--quiet", self.url, work])
            if clone.returncode != 0:
                raise WikiError(clone.stderr.strip())
            log = subprocess.run(
                ["git", "-C", work, "log", "--format=%s", "--grep=^Merge wiki for #"],
                capture_output=True,
                text=True,
            )
        if log.returncode != 0:
            raise WikiError(log.stderr.strip())
        found = (MERGE_SUBJECT.fullmatch(line) for line in log.stdout.splitlines())
        return {int(match.group(1)) for match in found if match}


def pull_facts(pull: dict) -> dict:
    """What the rule reads from a pull request of the API."""
    head_repo = (pull["head"].get("repo") or {}).get("full_name")
    return {
        "number": pull["number"],
        "labels": {label["name"] for label in pull["labels"]},
        "head_ref": pull["head"]["ref"],
        "base_ref": pull["base"]["ref"],
        "same_repo": head_repo == pull["base"]["repo"]["full_name"],
    }


def epic_prs(repository: str, epic: str, api=gh_api) -> set[int]:
    """Numbers of the PRs merged into the epic branch: a bounded number of pages, the newest first."""
    numbers: set[int] = set()
    for page in range(1, EPIC_PAGES + 1):
        query = urllib.parse.urlencode(
            {"state": "closed", "base": epic, "sort": "updated", "direction": "desc", "per_page": 100, "page": page}
        )
        closed = api(f"repos/{repository}/pulls?{query}")
        numbers |= {pull["number"] for pull in closed if pull.get("merged_at")}
        if len(closed) < 100:
            break
    return numbers


def missing_message(number: int, epic: bool) -> str:
    first = f"falta a branch `pr-{number}` na wiki"
    if epic:
        first += " e nenhum PR mergeado na épica tem a ajuda publicada"
    return (
        f"PR `enhancement` sem mudança na ajuda: {first}. "
        f"Saídas: preparar o texto na branch `pr-{number}` da wiki, ou pôr a label `no-docs`."
    )


def decide(facts: dict, wiki, repository: str, api=gh_api) -> tuple[bool, str]:
    """(passes, message in Portuguese). Raises nothing: an unreachable wiki or API is a failure."""
    labels, number = facts["labels"], facts["number"]
    if NO_DOCS in labels:
        return True, "Label `no-docs`: sem exigência de ajuda."
    if ENHANCEMENT not in labels:
        return True, "Sem label `enhancement`: nenhuma mudança de ajuda exigida."
    epic = facts["same_repo"] and facts["head_ref"].startswith(EPIC_PREFIX)
    try:
        if wiki.has_branch(f"{BRANCH_PREFIX}{number}"):
            return True, f"Ajuda do PR na branch `pr-{number}` da wiki."
        if epic:
            published = wiki.merged_prs() & epic_prs(repository, facts["head_ref"], api)
            if published:
                return True, f"Ajuda da épica chegou pelos PRs: {', '.join(f'#{n}' for n in sorted(published))}."
    except WikiError as problem:
        return False, f"Wiki inacessível, não deu para conferir a ajuda (a wiki está ativa?): {problem}"
    except ApiError as problem:
        return False, f"Não consegui listar os PRs mergeados na épica: {problem}"
    return False, missing_message(number, epic)


def load_facts(repository: str, number: str) -> dict:
    return pull_facts(gh_api(f"repos/{repository}/pulls/{number}"))


def run_rule(env: dict) -> int:
    repository = env["REPOSITORY"]
    facts = load_facts(repository, env["PR_NUMBER"])
    passes, message = decide(facts, Wiki(repository, env.get("GH_TOKEN", ""), env.get("GITHUB_SERVER_URL") or "https://github.com"), repository)
    if passes:
        notice(TITLE, message)
        return 0
    error(TITLE, message)
    return 1


def run_command(command: list[str], cwd: Path, tail: deque) -> int:
    with subprocess.Popen(
        command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace"
    ) as process:
        for line in process.stdout:
            print(line, end="")
            if line.strip():
                tail.append(line.rstrip())
    return process.returncode


def run_build(env: dict) -> int:
    root = Path(env.get("GITHUB_WORKSPACE") or ".")
    if not (root / SITE_PACKAGE).is_dir():
        notice(SITE_TITLE, f"Sem `{SITE_PACKAGE}` neste checkout: site da ajuda não montado.")
        return 0
    if not env.get("DOCS_WIKI"):
        error(SITE_TITLE, "A pasta da wiki (DOCS_WIKI) não foi definida.")
        return 1
    requirements = SITE_PACKAGE / "requirements.txt"
    steps = []
    if (root / requirements).is_file():
        steps.append(("Falha ao instalar as dependências do site da ajuda", [sys.executable, "-m", "pip", "install", "-r", str(requirements)]))
    steps.append(("Falha ao montar o site da ajuda", [sys.executable, "-m", "tools.docs_site"]))
    for failure, command in steps:
        tail: deque = deque(maxlen=TAIL_LINES)
        if run_command(command, root, tail) != 0:
            error(SITE_TITLE, "\n".join([failure, *tail]))
            return 1
    return 0


def latest_run(repository: str, workflow: str, sha: str) -> dict | None:
    """Newest pull_request run of the workflow for the head commit; cancelled runs are superseded ones."""
    query = urllib.parse.urlencode({"head_sha": sha, "event": "pull_request", "per_page": 30})
    runs = gh_api(f"repos/{repository}/actions/workflows/{urllib.parse.quote(workflow)}/runs?{query}")["workflow_runs"]
    live = [run for run in runs if run.get("conclusion") != "cancelled"]
    return max(live, key=lambda run: run["created_at"], default=None)


def wait_for_run(repository: str, run: dict, wait_seconds: int, sleep=time.sleep) -> dict | None:
    """The run once it has completed; None when it is still going after `wait_seconds`."""
    waited = 0
    while run["status"] != "completed":
        if waited >= wait_seconds:
            return None
        sleep(POLL_SECONDS)
        waited += POLL_SECONDS
        run = gh_api(f"repos/{repository}/actions/runs/{run['id']}")
    return run


def docs_job(repository: str, run_id: int) -> dict | None:
    """The Docs job of the latest attempt. Inside a called workflow its name is `<caller job> / Docs`."""
    jobs = gh_api(f"repos/{repository}/actions/runs/{run_id}/jobs?filter=latest&per_page=100")["jobs"]
    return next((job for job in jobs if job["name"].split(" / ")[-1] == DOCS_JOB), None)


def rule_conclusion(job: dict) -> str | None:
    return next((step["conclusion"] for step in job.get("steps", []) if step["name"] == RULE_STEP), None)


def run_recheck(config: dict, event: dict, wiki=None, sleep=time.sleep) -> str:
    """Returns what it did, for the log. Raises ApiError on an API failure."""
    pull, repository = event["pull_request"], config["repository"]
    label = (event.get("label") or {}).get("name")
    if event.get("action") not in ("labeled", "unlabeled") or label not in (ENHANCEMENT, NO_DOCS):
        return "skipped: not a change of the enhancement or no-docs label"
    if (pull["head"].get("repo") or {}).get("full_name") != repository:
        return "skipped: fork pull request (its token cannot re-run workflows)"

    run = latest_run(repository, config["workflow"], pull["head"]["sha"])
    if run is None:
        return f"skipped: no run of {config['workflow']} for {pull['head']['sha'][:7]}"
    run = wait_for_run(repository, run, config["wait_seconds"], sleep)
    if run is None:
        return f"skipped: the run did not finish in {config['wait_seconds']}s; it reads the live labels itself"

    job = docs_job(repository, run["id"])
    concluded = rule_conclusion(job) if job else None
    if concluded not in ("success", "failure"):
        return f"skipped: the {RULE_STEP} step of the run has no verdict ({concluded or 'no such job or step'})"

    # Read after the wait: the labels can change again while the run is going.
    facts = load_facts(repository, str(pull["number"]))
    # Without the token: the recheck job has no `contents` permission, which its other callers don't grant,
    # and a token without it is refused where an anonymous read of a public wiki is not.
    wiki = wiki or Wiki(repository, "", config["server"])
    passes, _ = decide(facts, wiki, repository)
    if passes == (concluded == "success"):
        return f"nothing to do: the verdict is still {'pass' if passes else 'fail'} for run {run['id']}"

    gh_rerun(repository, job["id"])
    return f"re-ran {DOCS_JOB} of run {run['id']}: the verdict is now {'pass' if passes else 'fail'}"


def workflow_file(value: str) -> str:
    """File name of a workflow given as `pr.yml`, `.github/workflows/pr.yml` or a `...@ref` reference."""
    return posixpath.basename(value.split("@")[0])


def main() -> None:
    env = os.environ
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if part == "rule":
            sys.exit(run_rule(env))
        if part == "build":
            sys.exit(run_build(env))
        if part == "recheck":
            config = {
                "repository": env["REPOSITORY"],
                "workflow": workflow_file(env["WORKFLOW"]),
                "wait_seconds": int(env.get("WAIT_SECONDS") or 0),
                "server": env.get("GITHUB_SERVER_URL") or "https://github.com",
            }
            with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as handle:
                print(f"::notice title=docs-recheck::{run_recheck(config, json.load(handle))}")
            return
    except ApiError as problem:
        error(TITLE, f"Falha na API do GitHub: {problem}")
        sys.exit(1)
    print(f"unknown part '{part}' (rule, build or recheck)", file=sys.stderr)
    sys.exit(2)


if __name__ == "__main__":
    main()
