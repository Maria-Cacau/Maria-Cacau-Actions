"""What the GIF adds to the captured window: a ring where a click happened and a bar with the current step text.

Only the GIF frames carry these. The step PNGs, which are compared with the references, never do."""

import pathlib

from PIL import Image, ImageDraw, ImageFont

GIF_WIDTH = 960
RING_SECONDS = 0.5
RING_SIZE = 20
RING_COLOR = (220, 38, 38)
RING_OPACITY = 0.4
BAR_HEIGHT = 64
BAR_COLOR = (24, 24, 28)
TEXT_COLOR = (255, 255, 255)
FONT_SIZE = 22
FONT_FILES = ('segoeui.ttf', 'C:/Windows/Fonts/segoeui.ttf', 'DejaVuSans.ttf', '/System/Library/Fonts/Supplemental/Arial.ttf')


def font(size: int = FONT_SIZE) -> ImageFont.ImageFont:
    for name in FONT_FILES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def scaled_center(rect: list[int], window_size: tuple[int, int], width: int = GIF_WIDTH) -> tuple[int, int]:
    """Center of a control rectangle (left, top, right, bottom, in window pixels) in the resized GIF frame."""
    factor = width / window_size[0]
    return round((rect[0] + rect[2]) / 2 * factor), round((rect[1] + rect[3]) / 2 * factor)


def wrap(text: str, measure, max_width: int, max_lines: int = 2) -> list[str]:
    """Greedy word wrap by measured width; what does not fit in `max_lines` ends with an ellipsis."""
    lines: list[str] = []
    current = ''
    for word in text.split():
        trial = f'{current} {word}'.strip()
        if current and measure(trial) > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    lines.append(current)
    if len(lines) > max_lines:
        last = ' '.join(lines[max_lines - 1:])
        while last and measure(last + '…') > max_width:
            last = last[:-1]
        lines = lines[:max_lines - 1] + [last.rstrip() + '…']
    return [line for line in lines if line]


def caption_bar(width: int, text: str) -> Image.Image:
    bar = Image.new('RGB', (width, BAR_HEIGHT), BAR_COLOR)
    draw = ImageDraw.Draw(bar)
    face = font()
    lines = wrap(text, lambda s: draw.textlength(s, font=face), width - 24)
    step = FONT_SIZE + 4
    top = (BAR_HEIGHT - step * len(lines)) // 2
    for index, line in enumerate(lines):
        draw.text((12, top + index * step), line, font=face, fill=TEXT_COLOR)
    return bar


def mark_click(frame: Image.Image, click: tuple[int, int]) -> Image.Image:
    """A small translucent dot, so what was clicked stays readable under it. Drawn 4x and reduced: smooth edge."""
    side, scale = RING_SIZE, 4
    mask = Image.new('L', (side * scale, side * scale), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, side * scale - 1, side * scale - 1), fill=round(255 * RING_OPACITY))
    marked = frame.copy()
    marked.paste(RING_COLOR, (click[0] - side // 2, click[1] - side // 2), mask.resize((side, side), Image.LANCZOS))
    return marked


def compose(window: Image.Image, caption: str, click: tuple[int, int] | None) -> Image.Image:
    """The window with the ring (when `click` is set) and the caption bar under it."""
    frame = Image.new('RGB', (window.width, window.height + BAR_HEIGHT), BAR_COLOR)
    frame.paste(window.convert('RGB'), (0, 0))
    if click:
        frame = mark_click(frame, click)
    if caption:
        frame.paste(caption_bar(window.width, caption), (0, window.height))
    return frame


def to_palette(frame: Image.Image, click: tuple[int, int] | None = None) -> Image.Image:
    """GIF colours. The click mark is too few pixels to earn its own colours and would come out brown, so an
    enlarged copy of it takes part in the choice of the palette."""
    sample = frame
    if click:
        x, y = click[0] - RING_SIZE // 2, click[1] - RING_SIZE // 2
        patch = frame.crop((x, y, x + RING_SIZE, y + RING_SIZE))
        sample = frame.copy()
        sample.paste(patch.resize((frame.width, frame.height // 3), Image.NEAREST), (0, frame.height - frame.height // 3))
    palette = sample.quantize(colors=256, dither=Image.Dither.NONE)
    return frame.quantize(palette=palette, dither=Image.Dither.NONE)


def resize(image: Image.Image, width: int = GIF_WIDTH) -> Image.Image:
    return image.resize((width, image.height * width // image.width), Image.LANCZOS)


class Recorder:
    """Samples the app window into a GIF. `grab()` returns the window image; frames only change when the
    picture, the caption or the ring change, and each keeps the time it was on screen."""

    def __init__(self, grab, window_size, clock) -> None:
        self.grab, self.window_size, self.clock = grab, window_size, clock
        self.caption = ''
        self.clicks: list[tuple[float, tuple[int, int]]] = []
        self.frames: list[Image.Image] = []
        self.times: list[float] = []
        self.last: tuple | None = None

    def click(self, rect: list[int]) -> None:
        """Registers a click on a control, given its rectangle in window pixels."""
        self.clicks.append((self.clock(), scaled_center(rect, self.window_size())))

    def active_click(self, now: float) -> tuple[int, int] | None:
        recent = [point for moment, point in self.clicks if 0 <= now - moment < RING_SECONDS]
        return recent[-1] if recent else None

    def tick(self) -> bool:
        """One sample; True when it produced a new frame."""
        now = self.clock()
        window = resize(self.grab())
        ring = self.active_click(now)
        key = (window.tobytes(), self.caption, ring)
        if key == self.last:
            return False
        self.last = key
        self.frames.append(to_palette(compose(window, self.caption, ring), ring))
        self.times.append(now)
        return True

    def save(self, path: pathlib.Path, end: float) -> None:
        if not self.frames:
            return
        ends = self.times[1:] + [end]
        durations = [max(int(min(stop - start, 2.0) * 1000), 20) for start, stop in zip(self.times, ends)]
        self.frames[0].save(path, save_all=True, append_images=self.frames[1:], duration=durations, loop=0)
