"""Windows driver for the INSTALLED app: install, launch with fake data, capture the window, read it through UI Automation."""

import ctypes
import os
import pathlib
import re
import subprocess
import time
from collections.abc import Callable
from contextlib import contextmanager
from ctypes import wintypes

import psutil
from PIL import ImageGrab
from pywinauto import Desktop, keyboard, mouse

user32 = ctypes.windll.user32
user32.SetProcessDPIAware()

NAME = os.environ.get('APP_NAME') or 'MC Consultas'
EXE = pathlib.Path(os.environ.get('LOCALAPPDATA', '.')) / 'Programs' / NAME / f'{NAME}.exe'
DWMWA_EXTENDED_FRAME_BOUNDS = 9
SW_MAXIMIZE = 3
SLOW_SECONDS = 1.0


@contextmanager
def timed(label: str):
    """Prints any operation slower than a second, so the log shows where a step spends its time."""
    start = time.time()
    try:
        yield
    finally:
        if time.time() - start >= SLOW_SECONDS:
            print(f'SLOW {label}: {time.time() - start:.1f} s', flush=True)


def kill_app() -> None:
    subprocess.run(['taskkill', '/F', '/IM', f'{NAME}.exe'], capture_output=True)
    until(lambda: not any(p.info['name'] == f'{NAME}.exe' for p in psutil.process_iter(['name'])), 15)


def until(condition: Callable[[], object], seconds: float = 20, step: float = 0.5) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        try:
            if condition():
                return True
        except Exception:
            pass
        time.sleep(step)
    return False


def install(installer: pathlib.Path) -> None:
    """Silent per-user install; the installer starts the app at the end, which is killed."""
    subprocess.run([str(installer), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'], timeout=300, check=True)
    until(lambda: EXE.is_file(), 15, 0.5)
    kill_app()
    if not EXE.is_file():
        raise RuntimeError(f'installer finished but {EXE} does not exist')


class App:
    def __init__(self) -> None:
        self.window = None
        self.pid = 0
        self.recorder = None

    def launch(self, env: dict | None = None, ready: str | None = None) -> None:
        """Starts the installed app. By default it runs in the test environment (fake data); a scenario that prepares its
        own world gives the environment variables of the process and the status bar text that says the app is ready."""
        kill_app()
        process = subprocess.Popen([str(EXE)], env=dict(os.environ, MC_ENVIRONMENT='test') if env is None else env)
        self.pid = process.pid

        def attach() -> bool:
            for candidate in Desktop(backend='uia').windows():
                if candidate.element_info.process_id == self.pid and candidate.window_text():
                    self.window = Desktop(backend='uia').window(handle=candidate.handle)
                    return True
            return False

        if not until(attach, 60):
            raise RuntimeError('the app window did not appear in 60 s')
        user32.ShowWindow(self.window.handle, SW_MAXIMIZE)
        time.sleep(3)
        ready = ready or 'Planilha selecionada'
        if not until(lambda: ready in self.text_of('status_bar.text'), 60):
            raise RuntimeError(f'the status bar never showed {ready!r}: {self.text_of("status_bar.text")!r}')

    def bounds(self) -> tuple[int, int, int, int]:
        """Visible rectangle of the app window (no invisible resize border, no taskbar), clamped to the screen."""
        rect = wintypes.RECT()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(self.window.handle), DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect))
        width, height = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        return max(rect.left, 0), max(rect.top, 0), min(rect.right, width), min(rect.bottom, height)

    def window_size(self) -> tuple[int, int]:
        left, top, right, bottom = self.bounds()
        return right - left, bottom - top

    def grab(self):
        return ImageGrab.grab(bbox=self.bounds())

    def park_mouse(self) -> None:
        """Moves the pointer to the title bar so no control shows a hover state in the capture."""
        left, top, right, _ = self.bounds()
        user32.SetCursorPos((left + right) // 2, top + 12)
        time.sleep(0.4)

    def shot(self, path: pathlib.Path) -> tuple[int, int]:
        try:
            user32.SetForegroundWindow(self.window.handle)
        except Exception:
            pass
        self.park_mouse()
        image = self.grab()
        image.save(path)
        return image.size

    def find(self, auto_id: str, timeout: float = 15):
        element = self.window.child_window(auto_id=auto_id)
        element.wait('exists', timeout=timeout)
        return element

    def click(self, auto_id: str) -> None:
        """Clicks a control and tells the recorder, which draws a ring there in the GIF."""
        element = self.find(auto_id)
        if self.recorder:
            self.recorder.click(self.rect_of(auto_id))
        element.click_input()

    def text_of(self, auto_id: str) -> str:
        return self.find(auto_id).window_text()

    def ids(self) -> set[str]:
        return {e.element_info.automation_id for e in self.window.descendants()}

    def screen_ids(self, key: str) -> set[str]:
        return {i for i in self.ids() if i.startswith(f'{key}.')}

    def elements(self, prefix: str) -> list:
        return [e for e in self.window.descendants() if e.element_info.automation_id.startswith(prefix)]

    def rect_of(self, auto_id: str) -> list[int]:
        """Rectangle of a control relative to the captured window image, for masks."""
        left, top, _, _ = self.bounds()
        r = self.find(auto_id).rectangle()
        return [r.left - left, r.top - top, r.right - left, r.bottom - top]

    def owned_windows(self) -> list:
        """Windows that belong to the main window (the app's own dialogs and the Windows file dialogs are children of it in UI
        Automation) plus every other top-level window of the process."""
        others = [top for top in Desktop(backend='uia').windows() if top.element_info.process_id == self.pid and top.handle != self.window.handle]
        return others + self.window.descendants(control_type='Window')

    def dialogs(self) -> list[str]:
        """Text of every open dialog: its title, then the texts of its controls."""
        found = []
        for dialog in self.owned_windows():
            texts = [e.window_text() for e in dialog.descendants()]
            found.append(' | '.join(filter(None, [dialog.window_text()] + texts[:40])))
        return found

    def close_dialogs(self) -> None:
        """Closes every open dialog, so one a scenario left open does not reach the next."""
        for _ in range(3):
            windows = self.owned_windows()
            if not windows:
                return
            for dialog in windows:
                try:
                    dialog.close()
                except Exception:
                    pass
            try:
                user32.SetForegroundWindow(self.window.handle)
                keyboard.send_keys('{ESC}')
            except Exception:
                pass
            time.sleep(0.5)

    def read_date(self, auto_id: str) -> str:
        """The date a date field shows. The cheap reading (window text) is tried first; the slow ones
        (value pattern, legacy properties, descendants) run only while nothing has matched."""
        field = self.find(auto_id)
        getters = (lambda: field.window_text(), lambda: field.get_value(), lambda: field.iface_value.CurrentValue,
                   lambda: field.legacy_properties().get('Value', ''), lambda: ' '.join(e.window_text() for e in field.descendants()))
        seen = []
        for getter in getters:
            try:
                text = str(getter())
            except Exception:
                continue
            seen.append(text)
            match = re.search(r'\d{2}/\d{2}/\d{4}', text)
            if match:
                return match.group(0)
        raise RuntimeError(f'cannot read a date from {auto_id}: {seen}')

    def blur(self) -> None:
        """Clicks an empty spot of the page so no field keeps focus (no blinking caret in the capture)."""
        left, top, _, _ = self.bounds()
        mouse.click(coords=(left + 1000, top + 100))

    def set_date(self, auto_id: str, value: str) -> str:
        """Pastes a dd/mm/yyyy date into a date field (typing only edits the clicked section), waits until the
        field shows it and returns what it shows. No fixed sleeps: it waits for the value, not for time."""
        with timed(f'set_date {auto_id}'):
            subprocess.run(['clip'], input=value.encode('ascii'), check=True)
            self.click(auto_id)
            keyboard.send_keys('^a^v')
            self.blur()
            shown = ''

            def reads_value() -> bool:
                nonlocal shown
                shown = self.read_date(auto_id)
                return shown == value

            if not until(reads_value, 5, 0.05):
                raise RuntimeError(f'{auto_id} shows {shown or "nothing"} after pasting {value}')
            return shown

    def until(self, condition: Callable[[], object], seconds: float = 20) -> bool:
        return until(condition, seconds)

    def kill(self) -> None:
        kill_app()
