import pathlib
import tempfile
import unittest

import numpy as np
from PIL import Image

import support  # noqa: F401
import compare


def flat(width=200, height=100, colour=(250, 250, 250)):
    return np.full((height, width, 3), colour, np.uint8)


class ComparerTests(unittest.TestCase):
    def test_identical_arrays_pass(self):
        self.assertTrue(compare.metrics(flat(), flat(), [])['ok'])

    def test_a_block_of_changed_pixels_fails(self):
        other = flat()
        other[10:30, 10:60] = (0, 0, 0)
        result = compare.metrics(flat(), other, [])
        self.assertFalse(result['ok'])
        self.assertEqual(result['changed'], 20 * 50)

    def test_the_same_change_inside_a_mask_is_ignored(self):
        other = flat()
        other[10:30, 10:60] = (0, 0, 0)
        self.assertTrue(compare.metrics(flat(), other, [[0, 0, 100, 50]])['ok'])

    def test_small_channel_noise_is_within_tolerance(self):
        self.assertTrue(compare.metrics(flat(), flat(colour=(255, 255, 255)), [])['ok'])

    def test_a_few_stray_pixels_fit_the_budget_but_not_a_lot(self):
        few, many = flat(), flat()
        few[0, :10] = 0
        many[0:5, :40] = 0
        self.assertTrue(compare.metrics(flat(), few, [])['ok'])
        self.assertFalse(compare.metrics(flat(), many, [])['ok'])

    def test_different_sizes_fail_with_a_reason(self):
        result = compare.metrics(flat(200, 100), flat(210, 100), [])
        self.assertFalse(result['ok'])
        self.assertIn('size differs', result['why'])

    def test_files_missing_reference_equal_bytes_and_diff_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            Image.fromarray(flat()).save(root / 'ref.png')
            Image.fromarray(flat()).save(root / 'same.png')
            changed = flat()
            changed[10:30, 10:60] = 0
            Image.fromarray(changed).save(root / 'changed.png')
            self.assertFalse(compare.compare_files(root / 'nope.png', root / 'same.png', [])['ok'])
            self.assertTrue(compare.compare_files(root / 'ref.png', root / 'same.png', [])['identical'])
            result = compare.compare_files(root / 'ref.png', root / 'changed.png', [], root / 'diff.png')
            self.assertFalse(result['ok'])
            self.assertTrue((root / 'diff.png').is_file())
            self.assertNotIn('_changed', result)


if __name__ == '__main__':
    unittest.main()
