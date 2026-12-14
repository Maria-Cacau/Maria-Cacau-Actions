import json
import pathlib
import tempfile
import unittest

import numpy as np
from PIL import Image

import support  # noqa: F401
import evidence
import validate
import verdict

TEXT = 'Dado que a\nQuando b\nEntão vejo 3 pedidos e 80 itens'
VOCABULARY = {'counts': {'pedido': 'orders', 'iten': 'items'}, 'labels': {'orders': 'Pedidos', 'items': 'Itens a expedir'}}


def write_run(root, reads_then, image_value=250, ok=True, dialogs=()):
    folder = root / 'reg' / 'MCBDD-9'
    folder.mkdir(parents=True)
    steps = []
    for n, (keyword, text) in enumerate([('Dado', 'que a'), ('Quando', 'b'), ('Então', 'vejo 3 pedidos e 80 itens')], 1):
        Image.fromarray(np.full((40, 60, 3), image_value if n == 3 else 250, np.uint8)).save(folder / f'{n:02d}.png')
        steps.append({'n': n, 'keyword': keyword, 'text': text, 'shot': f'{n:02d}.png', 'ok': ok, 'error': '', 'reads': reads_then if n == 3 else {},
                      'masks': [], 'dialogs': list(dialogs) if n == 3 else []})
    (folder / 'scenario.json').write_text(json.dumps({'text_hash': 'h', 'steps': steps, 'session': 'launched'}))
    refs = root / 'refs' / 'MCBDD-9'
    refs.mkdir(parents=True)
    for n in (1, 2, 3):
        Image.fromarray(np.full((40, 60, 3), 250, np.uint8)).save(refs / f'{n:02d}.png')


def run(root):
    entry = {'id': 'MCBDD-9', 'test': 'test_x'}
    return validate.validate_scenario(entry, {'title': 't', 'text': TEXT, 'text_hash': 'h'}, root / 'reg', root / 'refs', root / 'ev', VOCABULARY)


class ValidateTests(unittest.TestCase):
    def check(self, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write_run(root, **kwargs)
            return run(root)

    def test_everything_matches(self):
        self.assertTrue(self.check(reads_then={'orders': 3, 'items': 80})['ok'])

    def test_rows_use_the_labels_of_the_screen(self):
        result = self.check(reads_then={'orders': 3, 'items': 80})
        self.assertEqual([e['label'] for e in result['expectations']], ['Pedidos', 'Itens a expedir'])
        self.assertEqual([r['label'] for r in result['steps'][2]['reads']], ['Pedidos', 'Itens a expedir'])

    def test_wrong_read_value_fails(self):
        result = self.check(reads_then={'orders': 4, 'items': 80})
        self.assertFalse(result['ok'])
        self.assertIn('valor lido diferente', str(result['problems']))

    def test_expected_value_no_check_covers_fails(self):
        result = self.check(reads_then={'orders': 3})
        self.assertFalse(result['ok'])
        self.assertIn('nenhuma verificação cobre', str(result['problems']))

    def test_altered_image_fails_and_leaves_reference_and_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write_run(root, reads_then={'orders': 3, 'items': 80}, image_value=0)
            self.assertFalse(run(root)['ok'])
            self.assertTrue((root / 'ev' / 'MCBDD-9' / 'ref-03.png').is_file())
            self.assertTrue((root / 'ev' / 'MCBDD-9' / 'diff-03.png').is_file())
            self.assertFalse((root / 'ev' / 'MCBDD-9' / 'ref-01.png').exists())

    def test_missing_reference_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            write_run(root, reads_then={'orders': 3, 'items': 80})
            (root / 'refs' / 'MCBDD-9' / '02.png').unlink()
            self.assertIn('sem imagem de referência', str(run(root)['problems']))

    def test_unexpected_dialog_fails(self):
        self.assertFalse(self.check(reads_then={'orders': 3, 'items': 80}, dialogs=['Erro | falhou'])['ok'])

    def test_a_step_that_failed_while_running_fails(self):
        self.assertFalse(self.check(reads_then={'orders': 3, 'items': 80}, ok=False)['ok'])

    def test_missing_run_folder_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            result = validate.validate_scenario({'id': 'MCBDD-9', 'test': 't'}, {'title': 't', 'text': TEXT, 'text_hash': 'h'}, root / 'reg', root / 'refs', root / 'ev')
            self.assertFalse(result['ok'])


def results(ok=True, installer=True, missing=(), allow=True, problems=()):
    return {'results': [{'id': 'A', 'title': 'a', 'ok': ok, 'steps': [], 'problems': []}], 'installer': {'file': 'x.exe', 'sha256': 'abc'} if installer else None,
            'missing': list(missing), 'allow_missing': allow, 'problems': list(problems)}


class VerdictTests(unittest.TestCase):
    def test_green_when_all_scenarios_pass(self):
        self.assertTrue(verdict.verdict(results())[0])

    def test_a_failed_scenario_is_red(self):
        self.assertFalse(verdict.verdict(results(ok=False))[0])

    def test_no_scenario_is_red(self):
        self.assertFalse(verdict.verdict({**results(), 'results': []})[0])

    def test_no_installer_record_is_red(self):
        self.assertIn('installer', verdict.verdict(results(installer=False))[1])

    def test_uncovered_scenarios_pass_only_with_allow_missing(self):
        missing = [{'id': 'B', 'title': 'b'}]
        self.assertTrue(verdict.verdict(results(missing=missing, allow=True))[0])
        self.assertFalse(verdict.verdict(results(missing=missing, allow=False))[0])

    def test_a_registry_problem_is_red_even_with_allow_missing(self):
        self.assertFalse(verdict.verdict(results(problems=[{'id': 'B'}]))[0])


def needs(**overrides):
    base = {name: {'result': 'success', 'outputs': {}} for name in ('scenarios', 'build', 'regression', 'validate', 'approval')}
    base['scenarios']['outputs'] = {'release': 'true'}
    for name, value in overrides.items():
        base[name] = {**base[name], **({'result': value} if isinstance(value, str) else value)}
    return base


class ResultTests(unittest.TestCase):
    def test_release_with_everything_green(self):
        self.assertTrue(verdict.result(needs())[0])

    def test_release_with_a_skipped_job_is_red(self):
        self.assertFalse(verdict.result(needs(approval='skipped'))[0])

    def test_release_with_a_failed_job_is_red(self):
        self.assertFalse(verdict.result(needs(validate='failure', approval='skipped'))[0])

    def test_not_a_release_finishes_green_with_everything_skipped(self):
        skipped = {name: {'result': 'skipped', 'outputs': {}} for name in ('build', 'regression', 'validate', 'approval')}
        self.assertTrue(verdict.result({'scenarios': {'result': 'success', 'outputs': {'release': 'false'}}, **skipped})[0])

    def test_a_scenarios_job_that_does_not_say_release_or_not_is_red_never_a_silent_green(self):
        self.assertFalse(verdict.result({**needs(), 'scenarios': {'result': 'success', 'outputs': {}}})[0])

    def test_scenarios_failing_is_always_red(self):
        self.assertFalse(verdict.result(needs(scenarios={'result': 'failure', 'outputs': {}}))[0])


class EvidenceTests(unittest.TestCase):
    def test_sums_list_every_file_but_themselves(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / 'a.txt').write_text('a')
            (root / 'sub').mkdir()
            (root / 'sub' / 'b.txt').write_text('b')
            self.assertEqual(evidence.sums(root), 2)
            self.assertEqual(sorted(line.split('  ')[1] for line in (root / 'SHA256SUMS').read_text().splitlines()), ['a.txt', 'sub/b.txt'])
            self.assertEqual(evidence.sums(root), 2)

    def evidence_dir(self, root, **data):
        folder = root / 'A'
        folder.mkdir()
        Image.fromarray(np.full((4, 6, 3), 200, np.uint8)).save(folder / '01.png')
        Image.fromarray(np.full((4, 6, 3), 90, np.uint8)).save(folder / 'run.gif')
        step = {'n': 1, 'keyword': 'Dado', 'text': 'a', 'shot': '01.png', 'reads': [], 'image': {'identical': True, 'changed': 0, 'tile': 0}, 'ok': True, 'problems': [], 'seconds': 1}
        base = results()
        base['results'][0].update(steps=[step], expectations=[], text='Dado a', test='t', seconds=2, has_gif=True)
        (root / 'results.json').write_text(json.dumps({**base, 'version': '6.0.0', 'source': 'notion-api', 'generated': 't', 'commit': 'abc', **data}))

    def test_report_is_an_index_plus_one_self_contained_page_per_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.evidence_dir(root, missing=[{'id': 'MCBDD-9', 'title': 'x</script>'}])
            index = evidence.report(root)
            page = index.read_text(encoding='utf-8')
            self.assertEqual(index.name, 'index.html')
            self.assertIn('MCBDD-9', page)
            self.assertNotIn('x</script>', page)  # the data cannot close the script tag
            self.assertIn('Essenciais sem teste', page)
            self.assertIn('${esc(r.id)}.html', page)  # the index links each scenario page
            scenario = (root / 'A.html').read_text(encoding='utf-8')
            self.assertIn('data:image/gif;base64,', scenario)
            self.assertIn('data:image/png;base64,', scenario)
            self.assertNotIn('src="01.png"', scenario)
            self.assertFalse((root / 'report.html').exists())
            for placeholder in ('__RESULTS__', '__ASSETS__'):
                self.assertNotIn(placeholder, scenario + page)

    def test_replacement_templates_change_the_look_without_the_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self.evidence_dir(root)
            templates = root / 'other'
            templates.mkdir()
            (templates / 'index.html').write_text('<p>other index</p><script>__RESULTS__</script>')
            (templates / 'scenario.html').write_text('<p>other scenario</p><script>__RESULTS__ __ASSETS__</script>')
            evidence.report(root, templates)
            self.assertIn('other index', (root / 'index.html').read_text())
            self.assertIn('other scenario', (root / 'A.html').read_text())
            (templates / 'scenario.html').write_text('no placeholder')
            with self.assertRaises(ValueError):
                evidence.report(root, templates)

    def test_summary_lists_uncovered_scenarios_and_the_installer_hash(self):
        text = evidence.summary({**results(missing=[{'id': 'B', 'title': 'bee'}]), 'source': 'notion-api'})
        self.assertIn('B — bee', text)
        self.assertIn('sha256 abc', text)


if __name__ == '__main__':
    unittest.main()
