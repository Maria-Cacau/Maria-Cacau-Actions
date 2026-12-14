import pathlib
import tempfile
import unittest

import numpy as np
from PIL import Image

import support  # noqa: F401
import overlay

WHITE = np.full((100, 200, 3), 255, np.uint8)


def red_pixels(image, box=None):
    pixels = np.asarray(image.convert('RGB')).astype(int)
    if box:
        x0, y0, x1, y1 = box
        pixels = pixels[y0:y1, x0:x1]
    return int(((pixels[..., 0] > 200) & (pixels[..., 1] < 120) & (pixels[..., 2] < 120)).sum())


class ComposeTests(unittest.TestCase):
    def test_the_mark_is_a_small_translucent_dot_on_the_click_only(self):
        window = Image.fromarray(WHITE)
        with_ring = overlay.compose(window, '', (100, 50))
        red, green, blue = with_ring.getpixel((100, 50))  # 40% red over white
        self.assertTrue(abs(red - 241) <= 2 and abs(green - 168) <= 2 and green == blue, (red, green, blue))
        self.assertEqual(with_ring.getpixel((100 + overlay.RING_SIZE // 2 + 1, 50)), (255, 255, 255))
        self.assertEqual(red_pixels(overlay.compose(window, '', None)), 0)

    def test_the_gif_palette_keeps_the_mark_red_and_the_window_white(self):
        click = (100, 50)
        frame = overlay.to_palette(overlay.compose(Image.fromarray(WHITE), 'Quando clico', click), click).convert('RGB')
        red, green, _ = frame.getpixel(click)
        self.assertGreater(red - green, 60)
        self.assertGreaterEqual(min(frame.getpixel((5, 5))), 250)

    def test_the_bar_goes_under_the_window_and_holds_the_text(self):
        frame = overlay.compose(Image.fromarray(WHITE), 'Dado que estou em Produtos', None)
        self.assertEqual(frame.size, (200, 100 + overlay.BAR_HEIGHT))
        bar = np.asarray(frame)[100:]
        self.assertTrue((bar == 255).all(axis=2).any())  # white text on the dark bar
        self.assertTrue((np.asarray(frame)[:100] == 255).all())  # the window itself is untouched

    def test_long_text_wraps_into_two_lines_with_an_ellipsis(self):
        lines = overlay.wrap('palavra ' * 30, lambda s: len(s) * 10, 300)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith('…'))
        self.assertTrue(all(len(line) * 10 <= 300 for line in lines))

    def test_short_text_stays_on_one_line(self):
        self.assertEqual(overlay.wrap('Quando clico', lambda s: len(s) * 10, 300), ['Quando clico'])

    def test_click_center_is_scaled_to_the_gif(self):
        self.assertEqual(overlay.scaled_center([100, 200, 300, 400], (1920, 1080)), (100, 150))


class RecorderTests(unittest.TestCase):
    def make(self):
        self.now = 0.0
        self.window = Image.fromarray(np.full((50, 100, 3), 200, np.uint8))
        return overlay.Recorder(lambda: self.window, lambda: (100, 50), lambda: self.now)

    def test_equal_samples_collapse_into_one_frame(self):
        recorder = self.make()
        self.assertTrue(recorder.tick())
        self.now = 0.3
        self.assertFalse(recorder.tick())
        self.assertEqual(len(recorder.frames), 1)

    def test_the_ring_lasts_half_a_second(self):
        recorder = self.make()
        recorder.tick()
        self.now = 1.0
        recorder.click([40, 10, 60, 30])
        self.now = 1.1
        self.assertTrue(recorder.tick())  # ring appears
        self.now = 1.4
        self.assertFalse(recorder.tick())  # still the same ring
        self.now = 1.6
        self.assertTrue(recorder.tick())  # ring gone
        self.assertEqual(len(recorder.frames), 3)
        self.assertIsNone(recorder.active_click(1.6))
        self.assertIsNotNone(recorder.active_click(1.49))

    def test_a_new_caption_makes_a_new_frame(self):
        recorder = self.make()
        recorder.tick()
        recorder.caption = 'Quando clico em Consultar'
        self.now = 0.2
        self.assertTrue(recorder.tick())

    def test_the_gif_keeps_each_frame_for_the_time_it_was_shown(self):
        recorder = self.make()
        recorder.tick()
        recorder.caption = 'x'
        self.now = 1.0
        recorder.tick()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / 'run.gif'
            recorder.save(path, 1.5)
            gif = Image.open(path)
            self.assertEqual(gif.n_frames, 2)
            self.assertEqual(gif.info['duration'], 1000)
            self.assertEqual(gif.size, (overlay.GIF_WIDTH, overlay.GIF_WIDTH // 2 + overlay.BAR_HEIGHT))


if __name__ == '__main__':
    unittest.main()
