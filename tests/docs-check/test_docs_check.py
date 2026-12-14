import importlib.util
import io
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("docs_check", ROOT / "actions/docs-check/docs_check.py")
docs_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs_check)

REPOSITORY = "Maria-Cacau/Maria-Cacau-App"


def facts(labels=(), number=7, head_ref="feature/x", same_repo=True):
    return {"number": number, "labels": set(labels), "head_ref": head_ref, "base_ref": "develop", "same_repo": same_repo}


class FakeWiki:
    def __init__(self, branches=(), merged=(), unreachable=False):
        self.branches, self.merged, self.unreachable = set(branches), set(merged), unreachable
        self.calls = []

    def has_branch(self, name):
        self.calls.append(("has_branch", name))
        if self.unreachable:
            raise docs_check.WikiError("repository not found")
        return name in self.branches

    def merged_prs(self):
        self.calls.append(("merged_prs",))
        if self.unreachable:
            raise docs_check.WikiError("repository not found")
        return self.merged


def api_with(prs_by_page):
    """A gh_api stand-in: each call to the pulls list returns the next page."""
    pages = iter(prs_by_page)
    calls = []

    def api(path):
        calls.append(path)
        return next(pages)

    api.calls = calls
    return api


def merged(*numbers):
    return [{"number": n, "merged_at": "2026-01-01T00:00:00Z"} for n in numbers]


def decide(f, wiki, api=None):
    return docs_check.decide(f, wiki, REPOSITORY, api or api_with([[]]))


class LabelRuleTests(unittest.TestCase):
    def test_enhancement_with_the_wiki_branch_passes(self):
        passes, message = decide(facts(["enhancement"]), FakeWiki(branches=["pr-7"]))
        self.assertTrue(passes)
        self.assertIn("pr-7", message)

    def test_enhancement_without_the_wiki_branch_fails_and_names_both_ways_out(self):
        passes, message = decide(facts(["enhancement"]), FakeWiki(branches=["pr-8"]))
        self.assertFalse(passes)
        self.assertIn("`pr-7`", message)
        self.assertIn("`no-docs`", message)

    def test_no_docs_releases_enhancement_without_reading_the_wiki(self):
        wiki = FakeWiki()
        passes, _ = decide(facts(["enhancement", "no-docs"]), wiki)
        self.assertTrue(passes)
        self.assertEqual(wiki.calls, [])

    def test_labels_that_ask_for_no_change_pass(self):
        for label in ("bug", "tests", "CI-CD", "gitflow-sync", "documentation"):
            with self.subTest(label=label):
                wiki = FakeWiki()
                self.assertTrue(decide(facts([label]), wiki)[0])
                self.assertEqual(wiki.calls, [])

    def test_no_label_passes(self):
        self.assertTrue(decide(facts([]), FakeWiki())[0])

    def test_several_labels_enhancement_still_asks_for_the_change(self):
        self.assertFalse(decide(facts(["bug", "documentation", "enhancement"]), FakeWiki())[0])
        self.assertTrue(decide(facts(["bug", "documentation", "enhancement"]), FakeWiki(branches=["pr-7"]))[0])

    def test_several_labels_without_enhancement_pass(self):
        self.assertTrue(decide(facts(["bug", "tests", "documentation"]), FakeWiki())[0])

    def test_labels_are_matched_exactly(self):
        self.assertTrue(decide(facts(["Enhancement", "enhancement-x"]), FakeWiki())[0])
        self.assertFalse(decide(facts(["enhancement", "no-docs-yet"]), FakeWiki())[0])

    def test_unreachable_wiki_fails_with_a_clear_message(self):
        passes, message = decide(facts(["enhancement"]), FakeWiki(unreachable=True))
        self.assertFalse(passes)
        self.assertIn("Wiki inacessível", message)

    def test_unreachable_wiki_does_not_matter_when_no_docs_releases(self):
        self.assertTrue(decide(facts(["enhancement", "no-docs"]), FakeWiki(unreachable=True))[0])

    def test_unreachable_wiki_does_not_matter_for_other_labels(self):
        self.assertTrue(decide(facts(["bug"]), FakeWiki(unreachable=True))[0])

    def test_fork_pull_request_follows_the_same_rule(self):
        self.assertTrue(decide(facts(["enhancement"], same_repo=False), FakeWiki(branches=["pr-7"]))[0])
        self.assertFalse(decide(facts(["enhancement"], same_repo=False), FakeWiki())[0])


class EpicTests(unittest.TestCase):
    def epic(self, **kw):
        return facts(["enhancement"], head_ref="epic/site-de-ajuda", **kw)

    def test_epic_passes_when_a_merged_pr_has_its_wiki_published(self):
        api = api_with([merged(11, 12)])
        passes, message = decide(self.epic(), FakeWiki(merged={12, 99}), api)
        self.assertTrue(passes)
        self.assertIn("#12", message)
        self.assertIn("base=epic%2Fsite-de-ajuda", api.calls[0])

    def test_epic_fails_when_none_of_the_merged_prs_was_published(self):
        passes, message = decide(self.epic(), FakeWiki(merged={99}), api_with([merged(11, 12)]))
        self.assertFalse(passes)
        self.assertIn("épica", message)
        self.assertIn("`no-docs`", message)

    def test_epic_ignores_closed_prs_that_were_not_merged(self):
        closed = [{"number": 12, "merged_at": None}]
        self.assertFalse(decide(self.epic(), FakeWiki(merged={12}), api_with([closed]))[0])

    def test_epic_with_its_own_wiki_branch_passes_without_listing_prs(self):
        api = api_with([])
        self.assertTrue(decide(self.epic(), FakeWiki(branches=["pr-7"]), api)[0])
        self.assertEqual(api.calls, [])

    def test_epic_label_no_docs_passes(self):
        f = facts(["enhancement", "no-docs"], head_ref="epic/x")
        self.assertTrue(decide(f, FakeWiki())[0])

    def test_epic_lookup_is_bounded_to_three_pages(self):
        full = [{"number": n, "merged_at": None} for n in range(100)]
        api = api_with([full, full, full, full])
        decide(self.epic(), FakeWiki(), api)
        self.assertEqual(len(api.calls), 3)

    def test_epic_lookup_stops_at_a_short_page(self):
        api = api_with([merged(1), merged(2)])
        decide(self.epic(), FakeWiki(), api)
        self.assertEqual(len(api.calls), 1)

    def test_fork_branch_named_epic_is_not_an_epic(self):
        api = api_with([merged(12)])
        passes, _ = decide(self.epic(same_repo=False), FakeWiki(merged={12}), api)
        self.assertFalse(passes)
        self.assertEqual(api.calls, [])

    def test_epic_with_unreachable_wiki_fails(self):
        passes, message = decide(self.epic(), FakeWiki(unreachable=True), api_with([merged(1)]))
        self.assertFalse(passes)
        self.assertIn("Wiki inacessível", message)

    def test_epic_with_api_failure_fails(self):
        def api(path):
            raise docs_check.ApiError("HTTP 502")

        passes, message = decide(self.epic(), FakeWiki(merged={1}), api)
        self.assertFalse(passes)
        self.assertIn("HTTP 502", message)


class PullFactsTests(unittest.TestCase):
    def pull(self, head_repo="Maria-Cacau/Maria-Cacau-App"):
        return {
            "number": 5,
            "labels": [{"name": "bug"}, {"name": "enhancement"}],
            "head": {"ref": "epic/x", "repo": {"full_name": head_repo} if head_repo else None},
            "base": {"ref": "develop", "repo": {"full_name": REPOSITORY}},
        }

    def test_reads_labels_and_refs(self):
        result = docs_check.pull_facts(self.pull())
        self.assertEqual(result["labels"], {"bug", "enhancement"})
        self.assertEqual(result["head_ref"], "epic/x")
        self.assertTrue(result["same_repo"])

    def test_fork_and_deleted_fork_are_not_the_same_repo(self):
        self.assertFalse(docs_check.pull_facts(self.pull("someone/Maria-Cacau-App"))["same_repo"])
        self.assertFalse(docs_check.pull_facts(self.pull(None))["same_repo"])


class RuleRunTests(unittest.TestCase):
    def run_rule(self, wiki, labels):
        pull = {
            "number": 7,
            "labels": [{"name": name} for name in labels],
            "head": {"ref": "feature/x", "repo": {"full_name": REPOSITORY}},
            "base": {"ref": "develop", "repo": {"full_name": REPOSITORY}},
        }
        out = io.StringIO()
        with mock.patch.object(docs_check, "gh_api", return_value=pull), mock.patch.object(docs_check, "Wiki", return_value=wiki), redirect_stdout(out):
            code = docs_check.run_rule({"REPOSITORY": REPOSITORY, "PR_NUMBER": "7"})
        return code, out.getvalue()

    def test_failure_is_an_error_annotation(self):
        code, out = self.run_rule(FakeWiki(), ["enhancement"])
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("::error title=Ajuda do PR::"))

    def test_pass_is_a_notice(self):
        code, out = self.run_rule(FakeWiki(), ["bug"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("::notice title=Ajuda do PR::"))


class WikiTests(unittest.TestCase):
    def wiki(self, runs):
        wiki = docs_check.Wiki(REPOSITORY, "")
        wiki.git = mock.Mock(side_effect=runs)
        return wiki

    def completed(self, code=0, out="", err=""):
        return mock.Mock(returncode=code, stdout=out, stderr=err)

    def test_branch_lookup_reads_ls_remote(self):
        self.assertTrue(self.wiki([self.completed(out="abc\trefs/heads/pr-7\n")]).has_branch("pr-7"))
        self.assertFalse(self.wiki([self.completed(out="")]).has_branch("pr-7"))

    def test_branch_lookup_failure_raises(self):
        with self.assertRaises(docs_check.WikiError):
            self.wiki([self.completed(code=128, err="fatal: not found")]).has_branch("pr-7")

    def test_published_merges_come_from_the_exact_subject_the_wiki_merge_writes(self):
        log = "Merge wiki for #12\nMerge wiki for #3\nMerge wiki for #x\nMerge wiki for #5 again\nCreate Home\n"
        with mock.patch.object(docs_check.subprocess, "run", return_value=self.completed(out=log)):
            self.assertEqual(self.wiki([self.completed()]).merged_prs(), {12, 3})

    def test_clone_failure_raises(self):
        with self.assertRaises(docs_check.WikiError):
            self.wiki([self.completed(code=128, err="boom")]).merged_prs()

    def test_subject_matches_what_wiki_merge_writes(self):
        self.assertTrue(docs_check.MERGE_SUBJECT.fullmatch("Merge wiki for #42"))


class BuildTests(unittest.TestCase):
    def run_build(self, root, commands, env=None):
        calls = []

        def fake(command, cwd, tail):
            calls.append(command[-1])
            code, lines = commands.get(command[-1], (0, []))
            tail.extend(lines)
            return code

        out = io.StringIO()
        with mock.patch.object(docs_check, "run_command", side_effect=fake), redirect_stdout(out):
            code = docs_check.run_build({"GITHUB_WORKSPACE": str(root), "DOCS_WIKI": "/w", **(env or {})})
        return code, out.getvalue(), calls

    def checkout(self, with_requirements=True):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        package = tmp / "tools/docs_site"
        package.mkdir(parents=True)
        if with_requirements:
            (package / "requirements.txt").write_text("jinja2\n")
        return tmp

    def test_skips_with_a_notice_without_the_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, calls = self.run_build(tmp, {})
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertTrue(out.startswith("::notice"))

    def test_installs_then_builds(self):
        code, _, calls = self.run_build(self.checkout(), {})
        self.assertEqual(code, 0)
        self.assertEqual(calls, ["tools/docs_site/requirements.txt", "tools.docs_site"])

    def test_without_requirements_it_only_builds(self):
        _, _, calls = self.run_build(self.checkout(with_requirements=False), {})
        self.assertEqual(calls, ["tools.docs_site"])

    def test_build_failure_annotates_the_last_lines(self):
        lines = [f"linha {n}" for n in range(3)]
        code, out, calls = self.run_build(self.checkout(), {"tools.docs_site": (1, lines)})
        self.assertEqual(code, 1)
        self.assertIn("::error title=Site da ajuda::Falha ao montar o site da ajuda%0Alinha 0%0Alinha 1%0Alinha 2", out)

    def test_install_failure_stops_before_the_build(self):
        code, out, calls = self.run_build(self.checkout(), {"tools/docs_site/requirements.txt": (1, ["sem rede"])})
        self.assertEqual(code, 1)
        self.assertEqual(calls, ["tools/docs_site/requirements.txt"])
        self.assertIn("dependências", out)

    def test_missing_wiki_folder_fails(self):
        code, out, calls = self.run_build(self.checkout(), {}, env={"DOCS_WIKI": ""})
        self.assertEqual(code, 1)
        self.assertEqual(calls, [])

    def test_tail_keeps_only_the_last_lines_and_skips_blanks(self):
        tail = docs_check.deque(maxlen=docs_check.TAIL_LINES)
        script = "for n in range(15): print(n); print()\nimport sys; sys.exit(3)"
        with redirect_stdout(io.StringIO()):
            code = docs_check.run_command([sys.executable, "-c", script], Path("."), tail)
        self.assertEqual(code, 3)
        self.assertEqual(list(tail), [str(n) for n in range(5, 15)])


class RecheckTests(unittest.TestCase):
    CONFIG = {"repository": REPOSITORY, "workflow": "pr.yml", "wait_seconds": 30, "server": "https://github.com"}

    def event(self, action="labeled", label="no-docs", head_repo=REPOSITORY):
        return {
            "action": action,
            "label": {"name": label},
            "pull_request": {"number": 7, "head": {"sha": "abcdef123", "repo": {"full_name": head_repo}}},
        }

    def pull(self, labels):
        return {
            "number": 7,
            "labels": [{"name": n} for n in labels],
            "head": {"ref": "feature/x", "repo": {"full_name": REPOSITORY}},
            "base": {"ref": "develop", "repo": {"full_name": REPOSITORY}},
        }

    def run_recheck(self, event, labels=("enhancement",), concluded="failure", wiki=None, run_status="completed", job=True):
        run = {"id": 1, "status": run_status, "created_at": "2026-01-01", "conclusion": "failure"}
        jobs = {"jobs": [{"id": 9, "name": "pipeline / Docs", "steps": [{"name": docs_check.RULE_STEP, "conclusion": concluded}]}]} if job else {"jobs": []}

        def api(path):
            if "/workflows/" in path:
                return {"workflow_runs": [run]}
            if path.endswith(f"/runs/{run['id']}"):
                return {**run, "status": "completed"}
            if "/jobs?" in path:
                return jobs
            return self.pull(labels)

        with mock.patch.object(docs_check, "gh_api", side_effect=api), mock.patch.object(docs_check, "gh_rerun") as rerun:
            outcome = docs_check.run_recheck(self.CONFIG, event, wiki or FakeWiki(), sleep=lambda _: None)
        return outcome, rerun

    def test_adding_no_docs_after_a_red_run_reruns_the_job(self):
        outcome, rerun = self.run_recheck(self.event(), labels=["enhancement", "no-docs"])
        rerun.assert_called_once_with(REPOSITORY, 9)
        self.assertIn("pass", outcome)

    def test_removing_no_docs_after_a_green_run_reruns_the_job(self):
        outcome, rerun = self.run_recheck(self.event("unlabeled"), labels=["enhancement"], concluded="success")
        rerun.assert_called_once_with(REPOSITORY, 9)
        self.assertIn("fail", outcome)

    def test_adding_enhancement_with_help_changes_nothing(self):
        outcome, rerun = self.run_recheck(self.event(label="enhancement"), labels=["enhancement"], concluded="success", wiki=FakeWiki(branches=["pr-7"]))
        rerun.assert_not_called()
        self.assertIn("nothing to do", outcome)

    def test_unchanged_verdict_does_nothing(self):
        outcome, rerun = self.run_recheck(self.event(), labels=["enhancement"], concluded="failure")
        rerun.assert_not_called()
        self.assertIn("nothing to do", outcome)

    def test_other_labels_are_skipped(self):
        outcome, rerun = self.run_recheck(self.event(label="bug"))
        rerun.assert_not_called()
        self.assertIn("skipped", outcome)

    def test_other_actions_are_skipped(self):
        outcome, rerun = self.run_recheck(self.event(action="edited"))
        rerun.assert_not_called()
        self.assertIn("skipped", outcome)

    def test_fork_pull_request_is_skipped(self):
        outcome, rerun = self.run_recheck(self.event(head_repo="someone/Maria-Cacau-App"))
        rerun.assert_not_called()
        self.assertIn("fork", outcome)

    def test_run_without_a_docs_job_is_skipped(self):
        outcome, rerun = self.run_recheck(self.event(), job=False)
        rerun.assert_not_called()
        self.assertIn("no such job", outcome)

    def test_skipped_rule_step_is_skipped(self):
        outcome, rerun = self.run_recheck(self.event(), concluded="skipped")
        rerun.assert_not_called()

    def test_run_in_progress_is_waited_for(self):
        outcome, rerun = self.run_recheck(self.event(), labels=["enhancement", "no-docs"], run_status="in_progress")
        rerun.assert_called_once()

    def test_run_that_never_finishes_is_skipped(self):
        run = {"id": 1, "status": "in_progress", "created_at": "2026-01-01"}

        def api(path):
            return {"workflow_runs": [run]} if "/workflows/" in path else run

        with mock.patch.object(docs_check, "gh_api", side_effect=api):
            outcome = docs_check.run_recheck(self.CONFIG, self.event(), FakeWiki(), sleep=lambda _: None)
        self.assertIn("did not finish", outcome)


class WorkflowWiringTests(unittest.TestCase):
    """The names and rules this script shares with the workflows."""

    def read(self, name):
        return (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")

    def test_pipeline_job_and_step_names_match_the_script(self):
        pipeline = self.read("app-pipeline.yml")
        self.assertIn(f"    name: {docs_check.DOCS_JOB}\n", pipeline)
        self.assertIn(f"name: {docs_check.RULE_STEP}\n", pipeline)

    def test_docs_job_runs_only_for_pull_requests_into_develop(self):
        job = self.read("app-pipeline.yml").split("  docs:\n")[1].split("\n  result:")[0]
        self.assertIn("needs: verify", job)
        self.assertIn("runs-on: ubuntu-latest", job)
        self.assertIn("github.event_name == 'pull_request' && github.base_ref == 'develop'", job)

    def test_result_waits_for_docs_and_accepts_its_skip(self):
        result = self.read("app-pipeline.yml").split("  result:\n")[1]
        self.assertIn("needs: [verify, tests, docs, evidence]", result)
        self.assertIn("allow-skipped: docs, evidence", result)

    def test_site_build_never_gets_the_token(self):
        action = (ROOT / "actions/docs-check/action.yml").read_text(encoding="utf-8")
        self.assertIn("GH_TOKEN: ${{ inputs.part != 'build' && inputs.token || '' }}", action)

    def test_recheck_wires_the_label_events_to_the_docs_job_only(self):
        recheck = self.read("recheck.yml")
        self.assertIn("github.event.action == 'edited'", recheck.split("  docs:")[0])
        docs = recheck.split("  docs:")[1]
        for needle in ("'labeled'", "'unlabeled'", "'enhancement'", "'no-docs'", "part: recheck"):
            self.assertIn(needle, docs)


class CallerPermissionsTests(unittest.TestCase):
    def test_the_recheck_asks_for_nothing_the_existing_callers_do_not_grant(self):
        # A called workflow that asks for more than its caller grants fails to start, for every caller.
        text = (Path(__file__).resolve().parents[2] / ".github/workflows/recheck.yml").read_text(encoding="utf-8")
        self.assertNotIn("contents:", text)


if __name__ == "__main__":
    unittest.main()
