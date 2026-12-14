import contextlib
import io
import json
import pathlib
import tempfile
import unittest

import support  # noqa: F401
import cli


def run_dir(root: pathlib.Path) -> pathlib.Path:
    run = root / 'run'
    for scenario in ('MCBDD-1', 'MCBDD-2'):
        (run / scenario).mkdir(parents=True)
        (run / scenario / 'scenario.json').write_text(json.dumps({'id': scenario}))
        (run / scenario / '01.png').write_bytes(scenario.encode())
        (run / scenario / 'run.gif').write_bytes(b'gif')
    (run / 'installer.json').write_text('{}')
    return run


def accept(root: pathlib.Path, **env) -> tuple[int, str]:
    out = io.StringIO()
    base = {'HEAD_REF': 'release/6.0.0', 'RUN_DIR': str(run_dir(root)), 'TESTS_DIR': str(root / 'tests')}
    with contextlib.redirect_stdout(out):
        code = cli.main(['cli.py', 'accept'], {**base, **env})
    return code, out.getvalue()


class AcceptJobTests(unittest.TestCase):
    def test_copies_only_the_step_images_of_every_scenario_into_the_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            code, _ = accept(root)
            self.assertEqual(code, 0)
            self.assertEqual((root / 'tests' / 'references' / 'MCBDD-2' / '01.png').read_bytes(), b'MCBDD-2')
            self.assertFalse((root / 'tests' / 'references' / 'MCBDD-1' / 'run.gif').exists())

    def test_ids_limit_the_scenarios(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(accept(root, IDS='MCBDD-2')[0], 0)
            self.assertFalse((root / 'tests' / 'references' / 'MCBDD-1').exists())
            self.assertTrue((root / 'tests' / 'references' / 'MCBDD-2').exists())

    def test_a_branch_that_is_not_a_release_is_refused_and_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            code, text = accept(root, HEAD_REF='develop')
            self.assertEqual(code, 1)
            self.assertIn('not a release branch', text)
            self.assertFalse((root / 'tests').exists())

    def test_an_artifact_without_scenarios_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / 'run').mkdir()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(['cli.py', 'accept'], {'HEAD_REF': 'release/6.0.0', 'RUN_DIR': str(root / 'run'), 'TESTS_DIR': str(root / 'tests')})
            self.assertEqual(code, 1)


if __name__ == '__main__':
    unittest.main()
