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
UNREACHABLE = docs_check.CheckError("Wiki inacessível, não deu para conferir a ajuda (a wiki está ativa?): not found")


def pull(labels=(), number=7, head_ref="feature/x", head_repo=REPOSITORY):
    return {
        "number": number,
        "labels": [{"name": name} for name in labels],
        "head": {"ref": head_ref, "repo": {"full_name": head_repo} if head_repo else None},
    }


def merged(*numbers):
    return [{"number": n, "merged_at": "2026-01-01T00:00:00Z"} for n in numbers]


def decide(pr, branches=(), published=(), pages=(), unreachable=False):
    """Runs the rule against a fake wiki and a fake pulls listing (each call returns the next page)."""
    wiki = mock.Mock(side_effect=UNREACHABLE) if unreachable else None
    has_branch = wiki or mock.Mock(side_effect=lambda url, name, env: name in branches)
    merged_prs = wiki or mock.Mock(return_value=set(published))
    api = mock.Mock(side_effect=list(pages))
    with mock.patch.object(docs_check, "git_env", return_value={}), \
            mock.patch.object(docs_check, "wiki_has_branch", has_branch), \
            mock.patch.object(docs_check, "wiki_merged_prs", merged_prs), \
            mock.patch.object(docs_check, "gh_api", api):
        result = docs_check.decide(pr, REPOSITORY, "token")
    return result, has_branch, api


class LabelRuleTests(unittest.TestCase):
    def test_enhancement_with_the_wiki_branch_passes(self):
        (passes, message), *_ = decide(pull(["enhancement"]), branches=["pr-7"])
        self.assertTrue(passes)
        self.assertIn("pr-7", message)

    def test_enhancement_without_the_wiki_branch_fails_and_names_both_ways_out(self):
        (passes, message), *_ = decide(pull(["enhancement"]), branches=["pr-8"])
        self.assertFalse(passes)
        self.assertIn("`pr-7`", message)
        self.assertIn("`no-docs`", message)

    def test_no_docs_releases_enhancement_without_reading_the_wiki(self):
        (passes, _), has_branch, _ = decide(pull(["enhancement", "no-docs"]))
        self.assertTrue(passes)
        has_branch.assert_not_called()

    def test_labels_that_ask_for_no_change_pass_without_reading_the_wiki(self):
        for labels in ([], ["bug"], ["tests", "CI-CD"], ["gitflow-sync", "documentation"], ["bug", "tests", "documentation"]):
            with self.subTest(labels=labels):
                (passes, _), has_branch, _ = decide(pull(labels), unreachable=True)
                self.assertTrue(passes)
                has_branch.assert_not_called()

    def test_several_labels_enhancement_still_asks_for_the_change(self):
        labels = ["bug", "documentation", "enhancement"]
        self.assertFalse(decide(pull(labels))[0][0])
        self.assertTrue(decide(pull(labels), branches=["pr-7"])[0][0])

    def test_labels_are_matched_exactly(self):
        self.assertTrue(decide(pull(["Enhancement", "enhancement-x"]))[0][0])
        self.assertFalse(decide(pull(["enhancement", "no-docs-yet"]))[0][0])

    def test_unreachable_wiki_raises_a_clear_message(self):
        with self.assertRaisesRegex(docs_check.CheckError, "Wiki inacessível"):
            decide(pull(["enhancement"]), unreachable=True)

    def test_unreachable_wiki_does_not_matter_when_no_docs_releases(self):
        self.assertTrue(decide(pull(["enhancement", "no-docs"]), unreachable=True)[0][0])

    def test_fork_pull_request_follows_the_same_rule(self):
        fork = pull(["enhancement"], head_repo="someone/Maria-Cacau-App")
        self.assertTrue(decide(fork, branches=["pr-7"])[0][0])
        self.assertFalse(decide(fork)[0][0])


class EpicTests(unittest.TestCase):
    def epic(self, **kw):
        return pull(["enhancement"], head_ref="epic/site-de-ajuda", **kw)

    def test_epic_passes_when_a_merged_pr_has_its_wiki_published(self):
        (passes, message), _, api = decide(self.epic(), published={12, 99}, pages=[merged(11, 12)])
        self.assertTrue(passes)
        self.assertIn("#12", message)
        self.assertIn("base=epic%2Fsite-de-ajuda", api.call_args_list[0].args[0])

    def test_epic_fails_when_none_of_the_merged_prs_was_published(self):
        (passes, message), *_ = decide(self.epic(), published={99}, pages=[merged(11, 12)])
        self.assertFalse(passes)
        self.assertIn("épica", message)
        self.assertIn("`no-docs`", message)

    def test_epic_ignores_closed_prs_that_were_not_merged(self):
        closed = [{"number": 12, "merged_at": None}]
        self.assertFalse(decide(self.epic(), published={12}, pages=[closed])[0][0])

    def test_epic_with_its_own_wiki_branch_passes_without_listing_prs(self):
        (passes, _), _, api = decide(self.epic(), branches=["pr-7"])
        self.assertTrue(passes)
        api.assert_not_called()

    def test_epic_label_no_docs_passes(self):
        self.assertTrue(decide(pull(["enhancement", "no-docs"], head_ref="epic/x"))[0][0])

    def test_epic_lookup_is_bounded_to_three_pages(self):
        full = [{"number": n, "merged_at": None} for n in range(100)]
        _, _, api = decide(self.epic(), pages=[full] * 4)
        self.assertEqual(api.call_count, 3)

    def test_epic_lookup_stops_at_a_short_page(self):
        _, _, api = decide(self.epic(), pages=[merged(1), merged(2)])
        self.assertEqual(api.call_count, 1)

    def test_fork_branch_named_epic_is_not_an_epic(self):
        (passes, _), _, api = decide(self.epic(head_repo="someone/App"), published={12}, pages=[merged(12)])
        self.assertFalse(passes)
        api.assert_not_called()

    def test_deleted_fork_is_not_an_epic(self):
        self.assertFalse(decide(self.epic(head_repo=None), published={12}, pages=[merged(12)])[0][0])

    def test_epic_with_unreachable_wiki_raises(self):
        with self.assertRaisesRegex(docs_check.CheckError, "Wiki inacessível"):
            decide(self.epic(), unreachable=True)

    def test_epic_with_api_failure_raises_with_the_api_message(self):
        api = mock.Mock(side_effect=docs_check.CheckError("Falha na API do GitHub: HTTP 502"))
        with mock.patch.object(docs_check, "git_env", return_value={}), \
                mock.patch.object(docs_check, "wiki_has_branch", return_value=False), \
                mock.patch.object(docs_check, "wiki_merged_prs", return_value={1}), \
                mock.patch.object(docs_check, "gh_api", api):
            with self.assertRaisesRegex(docs_check.CheckError, "HTTP 502"):
                docs_check.decide(self.epic(), REPOSITORY, "token")


class RuleRunTests(unittest.TestCase):
    def run_main(self, part, pr=None, error=None, env=None):
        out = io.StringIO()
        api = mock.Mock(side_effect=error) if error else mock.Mock(return_value=pr)
        environ = {"REPOSITORY": REPOSITORY, "PR_NUMBER": "7", "GH_TOKEN": "t", **(env or {})}
        with mock.patch.object(docs_check, "gh_api", api), mock.patch.object(docs_check, "git_env", return_value={}), \
                mock.patch.object(docs_check, "wiki_has_branch", return_value=False), \
                mock.patch.object(docs_check.os, "environ", environ), mock.patch.object(sys, "argv", ["x", part]), \
                redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            docs_check.main()
        return stop.exception.code, out.getvalue()

    def test_failure_is_an_error_annotation(self):
        code, out = self.run_main("rule", pull(["enhancement"]))
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("::error title=Ajuda do PR::"))
        self.assertEqual(out.count("\n"), 1)

    def test_pass_is_a_notice(self):
        code, out = self.run_main("rule", pull(["bug"]))
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("::notice title=Ajuda do PR::"))

    def test_api_failure_is_an_error_annotation(self):
        code, out = self.run_main("rule", error=docs_check.CheckError("Falha na API do GitHub: HTTP 502"))
        self.assertEqual(code, 1)
        self.assertIn("::error title=Ajuda do PR::Falha na API do GitHub: HTTP 502", out)

    def test_unknown_part_exits_with_a_message(self):
        with mock.patch.object(sys, "argv", ["x", "recheck"]), self.assertRaises(SystemExit) as stop:
            docs_check.main()
        self.assertIn("unknown part", str(stop.exception.code))


class WikiTests(unittest.TestCase):
    URL = "https://github.com/o/r.wiki.git"

    def completed(self, code=0, out="", err=""):
        return mock.Mock(returncode=code, stdout=out, stderr=err)

    def test_token_reaches_git_through_the_environment_only(self):
        with redirect_stdout(io.StringIO()) as out:
            env = docs_check.git_env("s3cret")
        self.assertIn("::add-mask::", out.getvalue())
        self.assertEqual(env["GIT_CONFIG_KEY_0"], "http.extraheader")
        with mock.patch.object(docs_check.subprocess, "run", return_value=self.completed()) as run:
            docs_check.wiki_has_branch(self.URL, "pr-7", env)
        argv = run.call_args.args[0]
        self.assertNotIn("s3cret", " ".join(argv))
        self.assertNotIn("s3cret", self.URL)
        self.assertIs(run.call_args.kwargs["env"], env)

    def test_branch_lookup_reads_ls_remote(self):
        with mock.patch.object(docs_check.subprocess, "run", return_value=self.completed(out="abc\trefs/heads/pr-7\n")):
            self.assertTrue(docs_check.wiki_has_branch(self.URL, "pr-7", {}))
        with mock.patch.object(docs_check.subprocess, "run", return_value=self.completed(out="")):
            self.assertFalse(docs_check.wiki_has_branch(self.URL, "pr-7", {}))

    def test_branch_lookup_failure_raises(self):
        with mock.patch.object(docs_check.subprocess, "run", return_value=self.completed(128, err="fatal: not found")):
            with self.assertRaisesRegex(docs_check.CheckError, "Wiki inacessível.*fatal: not found"):
                docs_check.wiki_has_branch(self.URL, "pr-7", {})

    def test_published_merges_come_from_the_exact_subject_the_wiki_merge_writes(self):
        log = "Merge wiki for #12\nMerge wiki for #3\nMerge wiki for #x\nMerge wiki for #5 again\nCreate Home\n"
        with mock.patch.object(docs_check.subprocess, "run", side_effect=[self.completed(), self.completed(out=log)]):
            self.assertEqual(docs_check.wiki_merged_prs(self.URL, {}), {12, 3})

    def test_clone_failure_raises(self):
        with mock.patch.object(docs_check.subprocess, "run", return_value=self.completed(128, err="boom")):
            with self.assertRaisesRegex(docs_check.CheckError, "Wiki inacessível"):
                docs_check.wiki_merged_prs(self.URL, {})


class BuildTests(unittest.TestCase):
    def run_build(self, root, results, wiki="/w"):
        """`results` maps the last word of a command to (exit code, output)."""
        calls = []

        def fake(command, **kwargs):
            calls.append(command[-1])
            code, output = results.get(command[-1], (0, ""))
            return mock.Mock(returncode=code, stdout=output)

        out = io.StringIO()
        with mock.patch.object(docs_check.subprocess, "run", side_effect=fake), redirect_stdout(out):
            try:
                code = docs_check.run_build({"GITHUB_WORKSPACE": str(root), "DOCS_WIKI": wiki})
            except docs_check.CheckError as problem:
                code = problem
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

    def test_build_failure_keeps_the_last_ten_lines_without_blanks(self):
        output = "".join(f"linha {n}\n\n" for n in range(15))
        problem, _, _ = self.run_build(self.checkout(), {"tools.docs_site": (1, output)})
        self.assertEqual(str(problem).split("\n"), ["Falha ao montar o site da ajuda", *[f"linha {n}" for n in range(5, 15)]])

    def test_install_failure_stops_before_the_build(self):
        problem, _, calls = self.run_build(self.checkout(), {"tools/docs_site/requirements.txt": (1, "sem rede\n")})
        self.assertEqual(calls, ["tools/docs_site/requirements.txt"])
        self.assertRegex(str(problem), "dependências.*\nsem rede")

    def test_missing_wiki_folder_fails_before_running_anything(self):
        problem, _, calls = self.run_build(self.checkout(), {}, wiki="")
        self.assertIn("DOCS_WIKI", str(problem))
        self.assertEqual(calls, [])

    def test_build_failure_is_an_error_annotation_of_the_site(self):
        out = io.StringIO()
        with mock.patch.object(docs_check, "run_build", side_effect=docs_check.CheckError("a\nb")), \
                mock.patch.object(sys, "argv", ["x", "build"]), redirect_stdout(out), self.assertRaises(SystemExit):
            docs_check.main()
        self.assertEqual(out.getvalue(), "::error title=Site da ajuda::a%0Ab\n")


class WorkflowWiringTests(unittest.TestCase):
    """What the workflows share with each other and with this script."""

    def read(self, path):
        return (ROOT / path).read_text(encoding="utf-8")

    def test_docs_job_runs_only_for_pull_requests_into_develop(self):
        job = self.read(".github/workflows/app-pipeline.yml").split("  docs:\n")[1].split("\n  result:")[0]
        self.assertIn("name: Docs\n", job)
        self.assertIn("needs: verify", job)
        self.assertIn("runs-on: ubuntu-latest", job)
        self.assertIn("github.event_name == 'pull_request' && github.base_ref == 'develop'", job)

    def test_result_waits_for_docs_and_accepts_its_skip(self):
        result = self.read(".github/workflows/app-pipeline.yml").split("  result:\n")[1]
        self.assertIn("needs: [verify, lint, tests, docs, evidence]", result)
        self.assertIn("allow-skipped: docs, evidence", result)

    def test_lint_blocks_the_tests_and_nothing_else(self):
        text = self.read(".github/workflows/app-pipeline.yml")
        lint = text.split("  lint:\n")[1].split("\n  # Cheapest first")[0]
        self.assertIn("name: Lint\n", lint)
        self.assertIn("needs: verify", lint)
        self.assertIn("hashFiles('pylintrc.toml')", lint)
        self.assertIn('pylint --rcfile pylintrc.toml "$PACKAGE"', lint)
        self.assertIn("needs: [verify, lint]", text.split("    name: Tests\n")[1].split("\n    runs-on")[0])
        self.assertIn("needs: verify\n", text.split("  evidence:\n")[1].split("\n  docs:")[0])
        self.assertIn("needs: verify\n", text.split("  docs:\n")[1].split("\n  result:")[0])

    def test_module_lint_blocks_the_tests_and_the_result(self):
        text = self.read(".github/workflows/module-pipeline.yml")
        verify = text.split("  verify:\n")[1].split("\n  # Code checks")[0]
        self.assertNotIn("ruff", verify)
        lint = text.split("  lint:\n")[1].split("\n  tests:\n")[0]
        self.assertIn("name: Lint\n", lint)
        self.assertIn("needs: verify", lint)
        self.assertIn("run: ruff check .", lint)
        self.assertIn("run: ruff format --check .", lint)
        self.assertIn("hashFiles('pylintrc.toml')", lint)
        self.assertIn('pylint --rcfile pylintrc.toml --recursive=y "$TARGET"', lint)
        self.assertIn("needs: [verify, lint]", text.split("    name: Tests\n")[1].split("\n    runs-on")[0])
        result = text.split("  result:\n")[1]
        self.assertIn("needs: [verify, lint, tests, snapshot, site, evidence]", result)
        self.assertIn("allow-skipped: snapshot, site, evidence", result)

    def test_site_build_never_gets_the_token(self):
        self.assertIn("GH_TOKEN: ${{ inputs.part != 'build' && inputs.token || '' }}", self.read("actions/docs-check/action.yml"))

    def test_recheck_reruns_the_job_the_pipeline_names_docs_on_the_two_labels_only(self):
        recheck = self.read(".github/workflows/recheck.yml")
        self.assertIn("github.event.action == 'edited'", recheck.split("  docs:")[0])
        docs = recheck.split("  docs:")[1]
        for needle in ("'labeled'", "'unlabeled'", "'enhancement'", "'no-docs'", "actions/job-rerun@v2", "job: Docs"):
            self.assertIn(needle, docs)

    def test_the_recheck_asks_for_nothing_the_existing_callers_do_not_grant(self):
        # A called workflow that asks for more than its caller grants fails to start, for every caller.
        text = self.read(".github/workflows/recheck.yml")
        self.assertNotIn("contents:", text)


class RealBuildTests(unittest.TestCase):
    """Runs the real command on a tiny generator: a fake `subprocess.run` accepts arguments the real one refuses."""

    def build(self, body: str) -> int:
        with tempfile.TemporaryDirectory() as root:
            package = Path(root, "tools", "docs_site")
            package.mkdir(parents=True)
            (package / "__main__.py").write_text(body, encoding="utf-8")
            return docs_check.run_build({"GITHUB_WORKSPACE": root, "DOCS_WIKI": root})

    def test_a_generator_that_succeeds_passes(self):
        self.assertEqual(self.build("print('ok')"), 0)

    def test_a_failure_carries_the_last_lines_of_both_outputs(self):
        with self.assertRaises(docs_check.CheckError) as caught:
            self.build("import sys; print('primeira'); sys.exit('Código DS23 sem explicação na ajuda: docs/erros.yml')")
        self.assertIn("Código DS23 sem explicação na ajuda", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
