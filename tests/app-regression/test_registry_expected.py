import pathlib
import tempfile
import unittest

import support  # noqa: F401
import expected
import registry

SCENARIOS = [{'id': 'MCBDD-1', 'title': 'a', 'text_hash': 'sha256:1'}, {'id': 'MCBDD-2', 'title': 'b', 'text_hash': 'sha256:2'},
             {'id': 'MCBDD-3', 'title': 'c', 'text_hash': 'sha256:3'}]
TESTS = {'test_one': 'a.py', 'test_two': 'b.py'}
VOCABULARY = {'counts': {'pedido': 'orders', 'item': 'items', 'iten': 'items', 'produto': 'products'},
              'flags': [['autenticada', 'authenticated'], ['planilha ativa', 'sheet_active'], ['estado vazio', 'empty_state']],
              'glue': ['janela', 'aparece', 'está', 'produtos', 'vejo', 'cards', 'mostram'],
              'labels': {'orders': 'Pedidos', 'items': 'Itens a expedir', 'products': 'SKUs únicos'}}


class RegistryTests(unittest.TestCase):
    def test_all_covered(self):
        report = registry.check(SCENARIOS[:2], {'MCBDD-1': {'test': 'test_one', 'hash': 'sha256:1'}, 'MCBDD-2': {'test': 'test_two', 'hash': 'sha256:2'}}, TESTS, [])
        self.assertEqual([c['id'] for c in report['covered']], ['MCBDD-1', 'MCBDD-2'])
        self.assertFalse(report['failing'])

    def test_missing_fails_unless_allowed_and_is_always_listed(self):
        entries = {'MCBDD-1': {'test': 'test_one', 'hash': 'sha256:1'}}
        self.assertTrue(registry.check(SCENARIOS[:2], entries, TESTS, [])['failing'])
        self.assertTrue(registry.check(SCENARIOS[:2], entries, TESTS, ['MCBDD-9'])['failing'])
        allowed = registry.check(SCENARIOS[:2], entries, TESTS, ['MCBDD-2'])
        self.assertFalse(allowed['failing'])
        self.assertEqual([m['id'] for m in allowed['missing']], ['MCBDD-2'])
        self.assertIn('MCBDD-2: b', registry.markdown(allowed))
        self.assertIn('"MCBDD-2": {"test": "test_<name>", "hash": "sha256:2"}', registry.stub(allowed['missing'][0]))

    def test_changed_hash_is_a_problem_even_when_missing_is_allowed(self):
        report = registry.check(SCENARIOS[:1], {'MCBDD-1': {'test': 'test_one', 'hash': 'sha256:old'}}, TESTS, [])
        self.assertTrue(report['failing'])
        self.assertIn('changed', report['problems'][0]['why'])
        self.assertIn('sha256:1', report['problems'][0]['why'])

    def test_registered_test_that_does_not_exist_is_a_problem(self):
        self.assertTrue(registry.check(SCENARIOS[:1], {'MCBDD-1': {'test': 'test_gone', 'hash': 'sha256:1'}}, TESTS, [])['failing'])

    def test_a_test_defined_twice_is_a_problem(self):
        report = registry.check(SCENARIOS[:1], {'MCBDD-1': {'test': 'test_one', 'hash': 'sha256:1'}}, TESTS, [], ['test_one'])
        self.assertIn('more than one file', report['problems'][0]['why'])

    def test_an_orphan_entry_fails(self):
        report = registry.check(SCENARIOS[:1], {'MCBDD-1': {'test': 'test_one', 'hash': 'sha256:1'}, 'MCBDD-9': {'test': 'test_one', 'hash': 'x'}}, TESTS, [])
        self.assertEqual(report['orphans'], ['MCBDD-9'])
        self.assertTrue(report['failing'])

    def test_tests_are_found_by_reading_the_files_without_importing(self):
        source = 'import not_installed\n\n@scenario()\ndef test_a(ctx):\n    pass\n\ndef helper():\n    pass\n\nclass T:\n    def test_nested(self): pass\n'
        self.assertEqual(registry.defined_tests(source), {'test_a'})
        with tempfile.TemporaryDirectory() as tmp:
            one, two = pathlib.Path(tmp, 'one.py'), pathlib.Path(tmp, 'two.py')
            one.write_text(source)
            two.write_text('def test_a(ctx): pass\ndef test_b(ctx): pass\n')
            found, duplicated = registry.find_tests([one, two])
            self.assertEqual((sorted(found), duplicated), (['test_a', 'test_b'], ['test_a']))


MCBDD_2 = ('Dado que estou em Produtos, com o período de 07/12/2026 a 13/12/2026\nQuando clico em Consultar\n'
           'Então os cards mostram 3 pedidos, 80 itens e 3 produtos')
MCBDD_3 = ('Dado que pedidos diferentes do período têm Pirulito (20 e 5) e Trufa (10 e 15)\nQuando consulto de 07/12/2026 a 13/12/2026\n'
           'Então a tabela mostra Bombom 30, Pirulito 25 e Trufa 25\nE o total geral é 80')


def pairs(text, vocabulary=VOCABULARY):
    return [(e['key'], e['value'], e['line']) for e in expected.parse(text, vocabulary)['expectations']]


class ExpectedValuesTests(unittest.TestCase):
    def test_period_and_counts(self):
        self.assertEqual(pairs(MCBDD_2), [('date_start', '07/12/2026', 0), ('date_end', '13/12/2026', 0), ('orders', 3, 2), ('items', 80, 2), ('products', 3, 2)])

    def test_table_rows_and_total(self):
        self.assertEqual(pairs(MCBDD_3), [('date_start', '07/12/2026', 1), ('date_end', '13/12/2026', 1),
                                          ('product:Bombom', 30, 2), ('product:Pirulito', 25, 2), ('product:Trufa', 25, 2), ('total', 80, 3)])

    def test_flags(self):
        text = 'Dado que x\nQuando abro o app\nEntão a janela aparece autenticada, com a planilha ativa\nE Produtos está no estado vazio'
        self.assertEqual(pairs(text), [('authenticated', True, 2), ('sheet_active', True, 2), ('empty_state', True, 3)])

    def test_singular_nouns(self):
        self.assertEqual(pairs('Dado a\nQuando b\nEntão vejo 1 pedido, 1 item e 1 produto'), [('orders', 1, 2), ('items', 1, 2), ('products', 1, 2)])

    def test_the_vocabulary_decides_what_a_count_is(self):
        self.assertEqual(pairs('Dado a\nQuando b\nEntão vejo 3 pedidos', {}), [])
        self.assertEqual(pairs('Dado a\nQuando b\nEntão vejo 3 caixas', {'counts': {'caixa': 'boxes'}}), [('boxes', 3, 2)])

    def test_a_flag_is_a_whole_phrase_not_the_start_of_a_longer_number(self):
        vocabulary = {'flags': [['o total de entregas é 2', 'total_2']]}
        parsed = expected.parse('Dado a\nQuando b\nEntão o total de entregas é 25', vocabulary)
        self.assertEqual((parsed['expectations'], parsed['unparsed']), ([], [2]))
        self.assertEqual(expected.parse('Dado a\nQuando b\nEntão o total de entregas é 2', vocabulary)['leftover'], {})

    def test_a_second_promise_in_a_line_that_no_value_covers_is_reported(self):
        vocabulary = {'flags': [['a Meta recebe um envio', 'meta_one']]}
        parsed = expected.parse('Dado a\nQuando b\nEntão a Meta recebe um envio e o pedido some da planilha', vocabulary)
        self.assertEqual([(e['key']) for e in parsed['expectations']], ['meta_one'])
        self.assertEqual(parsed['leftover'], {2: 'pedido some planilha'})

    def test_a_count_with_a_noun_the_vocabulary_does_not_know_is_reported(self):
        parsed = expected.parse('Dado a\nQuando b\nEntão vejo 3 pedidos, 80 itens e 7 caixas', VOCABULARY)
        self.assertEqual(parsed['leftover'], {2: '7 caixas'})

    def test_the_same_key_with_two_values_is_a_conflict(self):
        parsed = expected.parse('Dado a\nQuando b\nEntão vejo 3 pedidos\nE vejo 9 pedidos', VOCABULARY)
        self.assertEqual(parsed['conflicts'], ['orders'])
        self.assertEqual(expected.parse('Dado a\nQuando b\nEntão vejo 3 pedidos\nE vejo 3 pedidos', VOCABULARY)['conflicts'], [])

    def test_e_inherits_the_previous_keyword(self):
        parsed = expected.parse('Dado a\nE b\nQuando c\nEntão d\nE e')
        self.assertEqual([x['effective'] for x in parsed['lines']], ['Dado', 'Dado', 'Quando', 'Então', 'Então'])

    def test_then_line_without_a_recognized_value_is_reported(self):
        parsed = expected.parse('Dado a\nQuando b\nEntão nenhum aviso aparece', VOCABULARY)
        self.assertEqual((parsed['expectations'], parsed['unparsed']), ([], [2]))

    def test_counts_in_a_given_line_are_not_expectations(self):
        self.assertEqual(pairs('Dado que há 5 pedidos\nQuando abro\nEntão vejo 2 pedidos'), [('orders', 2, 2)])

    def test_line_without_keyword_is_rejected(self):
        with self.assertRaises(ValueError):
            expected.parse('Dado a\nalguma coisa')

    def test_labels_use_the_words_of_the_screen(self):
        names = [expected.label(k, VOCABULARY) for k in ('orders', 'items', 'products', 'date_start', 'date_end')]
        self.assertEqual(names, ['Pedidos', 'Itens a expedir', 'SKUs únicos', 'Data inicial', 'Data final'])
        self.assertEqual(expected.label('product:Bombom'), 'Bombom')
        self.assertEqual(expected.label('unknown'), 'unknown')


if __name__ == '__main__':
    unittest.main()
