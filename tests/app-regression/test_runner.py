import json
import pathlib
import sys
import tempfile
import unittest

import support  # noqa: F401
import fake_app
import runner
import validate
import layout

TESTS = support.FIXTURES / 'app-tests'
SCENARIOS = {s['id']: s for s in json.loads((support.FIXTURES / 'scenarios.json').read_text(encoding='utf-8'))['scenarios']}
VOCABULARY = layout.vocabulary(TESTS)


class FakeDriver:
    App = fake_app.App

    @staticmethod
    def install(path): pass


class DecideTests(unittest.TestCase):
    def test_first_scenario_launches(self):
        self.assertEqual(runner.decide(False, True, 'products-empty')[0], 'launch')

    def test_a_scenario_that_needs_a_fresh_launch_restarts(self):
        self.assertEqual(runner.decide(True, True, 'launch')[0], 'launch')

    def test_an_unclean_previous_scenario_restarts(self):
        self.assertEqual(runner.decide(True, False, 'products-empty')[0], 'launch')

    def test_same_state_after_a_clean_scenario_resets_instead_of_restarting(self):
        self.assertEqual(runner.decide(True, True, 'products-empty'), ('reset', 'aproveitou o app aberto, de volta a products-empty'))


class InstallerRecordTests(unittest.TestCase):
    def make(self, tmp, names=('MC Consultas-6.0.0-setup.exe',)):
        for name in names:
            (pathlib.Path(tmp) / name).write_bytes(b'installer')
        return pathlib.Path(tmp)

    def test_matching_sha_gives_the_record(self):
        sha = '1' * 64
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.make(tmp)
            sha = runner.file_sha256(next(folder.glob('*.exe')))
            path, record = runner.installer_record(folder, sha.upper(), {'VERSION': '6.0.0', 'INSTALLER_ARTIFACT': 'installer', 'GITHUB_RUN_ID': '7'})
            self.assertEqual((path.name, record['sha256'], record['version'], record['artifact'], record['run_id']), (path.name, sha, '6.0.0', 'installer', '7'))

    def test_a_different_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(runner.RunError, 'not the built file'):
                runner.installer_record(self.make(tmp), 'a' * 64, {})

    def test_no_reported_sha_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(runner.RunError, 'reported no installer sha256'):
                runner.installer_record(self.make(tmp), '', {})

    def test_zero_or_two_installers_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(runner.RunError):
                runner.installer_record(pathlib.Path(tmp), 'a', {})
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(runner.RunError):
                runner.installer_record(self.make(tmp, ('a.exe', 'b.exe')), 'a', {})


class RunWithFakeAppTests(unittest.TestCase):
    """The real fixture scenario tests and the real runner against a fake app, then the real validation."""

    def run_all(self, tmp, ids, scenarios=SCENARIOS):
        fake_app.LAUNCHES.clear()
        fake_app.CLICKS.clear()
        registry = layout.registry(TESTS)
        covered = [{'id': i, 'test': registry[i]['test']} for i in ids]
        out = pathlib.Path(tmp) / 'regression'
        status = runner.run_all(FakeDriver, pathlib.Path('x.exe'), {'scenarios': list(scenarios.values())}, covered, runner.load_tests(TESTS), VOCABULARY, out)
        return status, out

    def references(self, out, tmp):
        refs = pathlib.Path(tmp) / 'refs'
        for folder in out.iterdir():
            (refs / folder.name).mkdir(parents=True)
            for png in folder.glob('*.png'):
                (refs / folder.name / png.name).write_bytes(png.read_bytes())
        return refs

    def test_three_scenarios_run_validate_and_reuse_the_open_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            status, out = self.run_all(tmp, ['MCBDD-1', 'MCBDD-2', 'MCBDD-3'])
            self.assertEqual(status, 0)
            self.assertEqual(len(fake_app.LAUNCHES), 1)  # only MCBDD-1 needs a launch; the other two reset the open app
            sessions = [json.loads((out / i / 'scenario.json').read_text(encoding='utf-8'))['session'] for i in ('MCBDD-1', 'MCBDD-2', 'MCBDD-3')]
            self.assertEqual([s.split(':')[0] for s in sessions], ['app aberto', 'aproveitou o app aberto, de volta a products-empty', 'aproveitou o app aberto, de volta a products-empty'])
            refs = self.references(out, tmp)
            for scenario_id in ('MCBDD-1', 'MCBDD-2', 'MCBDD-3'):
                entry = {'id': scenario_id, 'test': 't'}
                result = validate.validate_scenario(entry, SCENARIOS[scenario_id], out, refs, pathlib.Path(tmp) / 'ev', VOCABULARY)
                self.assertEqual(result['problems'], [], scenario_id)
            record = json.loads((out / 'MCBDD-2' / 'scenario.json').read_text(encoding='utf-8'))
            self.assertEqual(record['steps'][2]['reads'], {'orders': 3, 'items': 80, 'products': 3})
            self.assertEqual(record['steps'][0]['reads'], {'date_start': '07/12/2026', 'date_end': '13/12/2026'})
            self.assertTrue((out / 'MCBDD-2' / 'run.gif').is_file())

    def test_clicks_go_through_the_app_so_the_recorder_can_draw_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_all(tmp, ['MCBDD-2'])
            self.assertIn('products.query', fake_app.CLICKS)

    def test_a_failed_reset_restarts_the_app(self):
        with tempfile.TemporaryDirectory():
            functions, states = runner.load_tests(TESTS)
            fake_app.LAUNCHES.clear()
            states['products-empty'] = lambda app: 1 / 0
            session = runner.Session(FakeDriver, states)
            self.assertTrue(session.prepare('launch').startswith('app aberto'))
            session.finish(True)
            how = session.prepare('products-empty')
            self.assertIn('não voltou', how)
            self.assertEqual(len(fake_app.LAUNCHES), 2)

    def test_a_scenario_that_changes_settings_is_followed_by_a_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            functions, states = runner.load_tests(TESTS)
            functions['test_query_by_click_updates_cards'].changes_settings = True
            try:
                registry = layout.registry(TESTS)
                out = pathlib.Path(tmp) / 'r'
                session = runner.Session(FakeDriver, states)
                fake_app.LAUNCHES.clear()
                for i in ('MCBDD-2', 'MCBDD-3'):
                    runner.run_scenario({'id': i, 'test': registry[i]['test']}, SCENARIOS[i], functions[registry[i]['test']], VOCABULARY, out, session)
                self.assertEqual(len(fake_app.LAUNCHES), 2)
            finally:
                functions['test_query_by_click_updates_cards'].changes_settings = False

    def test_a_scenario_with_its_own_environment_launches_the_app_with_it(self):
        functions, states = runner.load_tests(TESTS)
        fake_app.LAUNCHES.clear()
        session = runner.Session(FakeDriver, states)
        session.prepare('launch')
        session.finish(True)
        how = session.prepare('products-empty', lambda: ({'A': '1'}, 'Credenciais não configuradas'))
        self.assertIn('o cenário prepara o próprio ambiente', how)
        self.assertEqual(fake_app.LAUNCHES, [(None, None), ({'A': '1'}, 'Credenciais não configuradas')])

    def test_a_dialog_the_line_promises_is_not_a_problem_and_another_one_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / 'regression'
            self.run_all(tmp, ['MCBDD-2'], SCENARIOS)
            record = json.loads((out / 'MCBDD-2' / 'scenario.json').read_text(encoding='utf-8'))
            refs = self.references(out, tmp)
            entry = {'id': 'MCBDD-2', 'test': 't'}

            def problems(dialogs, promised):
                record['steps'][0]['dialogs'], record['steps'][0]['expected_dialog'] = dialogs, promised
                (out / 'MCBDD-2' / 'scenario.json').write_text(json.dumps(record), encoding='utf-8')
                return validate.validate_scenario(entry, SCENARIOS['MCBDD-2'], out, refs, pathlib.Path(tmp) / f'ev{len(dialogs)}{bool(promised)}', VOCABULARY)['problems']

            self.assertEqual(problems(['Erro DS06 | Falha'], 'Erro DS06'), [])
            self.assertTrue(any('inesperado' in p for p in problems(['Outro'], 'Erro DS06')))
            self.assertTrue(any('não estava aberto' in p for p in problems([], 'Erro DS06')))
            self.assertTrue(any('inesperado' in p for p in problems(['Erro DS06'], '')))

    def test_a_mask_can_be_a_function_and_the_vocabulary_masks_every_step(self):
        app = fake_app.App()
        parsed = {'lines': [{'keyword': 'Dado', 'text': 't'}], 'expectations': []}
        ctx = runner.Context(app, {'id': 'MCBDD-X'}, parsed, pathlib.Path(tempfile.mkdtemp()), ('?products.screen_marker',))
        ctx.step(lambda a: ctx.photo('antes'), (lambda a: [5, 6, 7, 8], lambda a: None, lambda a: [[1, 1, 2, 2], [3, 3, 4, 4]]))
        self.assertEqual(ctx.steps[0]['masks'], [[5, 6, 7, 8], [1, 1, 2, 2], [3, 3, 4, 4], [1, 2, 30, 20]])
        self.assertEqual([(p['shot'], p['masks']) for p in ctx.steps[0]['photos']], [('01-antes.png', [[1, 2, 30, 20]])])
        self.assertTrue((ctx.folder / '01-antes.png').is_file())

    def test_what_the_world_of_the_scenario_checks_after_the_run_can_fail_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            functions, states = runner.load_tests(TESTS)
            registry = layout.registry(TESTS)

            class World:
                def __call__(self):
                    return {}, 'ready'

                def check(self):
                    raise RuntimeError('a request nobody answered')

            function = functions['test_query_by_click_updates_cards']
            function.environment = World()
            try:
                out = pathlib.Path(tmp) / 'r'
                runner.run_scenario({'id': 'MCBDD-2', 'test': registry['MCBDD-2']['test']}, SCENARIOS['MCBDD-2'], function, VOCABULARY, out, runner.Session(FakeDriver, states))
                record = json.loads((out / 'MCBDD-2' / 'scenario.json').read_text(encoding='utf-8'))
                self.assertIn('a request nobody answered', record['fatal'])
                self.assertFalse(record['steps'][-1]['ok'])
            finally:
                function.environment = None

    def test_an_optional_mask_is_applied_only_when_the_control_is_on_the_screen(self):
        app = fake_app.App()
        ctx = runner.Context(app, {'id': 'MCBDD-X'}, {'lines': [{'keyword': 'Dado', 'text': 't'}], 'expectations': []}, pathlib.Path(tempfile.mkdtemp()))
        ctx.step(lambda a: None, ('?products.screen_marker', '?products.not_there', 'products.screen_marker'))
        self.assertEqual(ctx.steps[0]['masks'], [[1, 2, 30, 20], [1, 2, 30, 20]])
        self.assertTrue(ctx.steps[0]['ok'])

    def test_an_undeclared_start_state_fails_the_scenario_with_a_message(self):
        session = runner.Session(FakeDriver, {})
        with self.assertRaisesRegex(runner.RunError, 'declares no reset'):
            session.prepare('somewhere')

    def test_a_wrong_expected_value_in_the_scenario_text_fails_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            wrong = dict(SCENARIOS['MCBDD-2'], text=SCENARIOS['MCBDD-2']['text'].replace('3 pedidos', '4 pedidos'))
            _, out = self.run_all(tmp, ['MCBDD-2'], {'MCBDD-2': wrong})
            refs = self.references(out, tmp)
            result = validate.validate_scenario({'id': 'MCBDD-2', 'test': 't'}, wrong, out, refs, pathlib.Path(tmp) / 'ev', VOCABULARY)
            self.assertFalse(result['ok'])
            self.assertIn('Pedidos', str(result['problems']))

    def test_the_whole_chain_ends_in_a_green_verdict_with_the_installer_in_the_evidence(self):
        import evidence
        import verdict
        with tempfile.TemporaryDirectory() as tmp:
            _, out = self.run_all(tmp, ['MCBDD-1', 'MCBDD-2'])
            (out / 'installer.json').write_text(json.dumps({'file': 'setup.exe', 'sha256': 'ab' * 32, 'artifact': 'installer', 'run_id': '1'}))
            tests = pathlib.Path(tmp) / 'tests'
            tests.mkdir()
            (tests / 'vocabulary.json').write_text(json.dumps(VOCABULARY))
            self.references(out, tmp).rename(tests / 'references')
            coverage = {'covered': [{'id': 'MCBDD-1', 'test': 't'}, {'id': 'MCBDD-2', 'test': 't'}], 'missing': [{'id': 'MCBDD-4', 'title': 'x', 'hash': 'h'}],
                        'problems': [], 'orphans': [], 'allowed_missing': ['MCBDD-4']}
            ev = pathlib.Path(tmp) / 'evidence'
            summary = validate.validate_all({'source': 'notion-api', 'scenarios': list(SCENARIOS.values())}, coverage, out, tests, ev, '6.0.0', {})
            evidence.report(ev)
            evidence.sums(ev)
            self.assertEqual(summary['installer']['sha256'], 'ab' * 32)
            self.assertTrue((ev / 'installer.json').is_file() and (ev / 'index.html').is_file() and (ev / 'MCBDD-1.html').is_file() and (ev / 'MCBDD-2.html').is_file())
            self.assertTrue(verdict.verdict(verdict.read_results(ev))[0])
            self.assertIn('installer.json', (ev / 'SHA256SUMS').read_text())


class ModuleBoundaryTests(unittest.TestCase):
    def test_the_windows_driver_is_not_imported_by_the_pure_modules(self):
        self.assertNotIn('winapp', sys.modules)


if __name__ == '__main__':
    unittest.main()
