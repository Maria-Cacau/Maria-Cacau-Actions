"""Sets the primary display to the wanted size (default 1920x1080) or the largest offered mode; fails if it did not change."""

import ctypes
import sys
from ctypes import wintypes


class DEVMODE(ctypes.Structure):
    _fields_ = [('dmDeviceName', ctypes.c_wchar * 32), ('dmSpecVersion', wintypes.WORD), ('dmDriverVersion', wintypes.WORD),
                ('dmSize', wintypes.WORD), ('dmDriverExtra', wintypes.WORD), ('dmFields', wintypes.DWORD),
                ('dmPositionX', ctypes.c_long), ('dmPositionY', ctypes.c_long), ('dmDisplayOrientation', wintypes.DWORD),
                ('dmDisplayFixedOutput', wintypes.DWORD), ('dmColor', ctypes.c_short), ('dmDuplex', ctypes.c_short),
                ('dmYResolution', ctypes.c_short), ('dmTTOption', ctypes.c_short), ('dmCollate', ctypes.c_short),
                ('dmFormName', ctypes.c_wchar * 32), ('dmLogPixels', wintypes.WORD), ('dmBitsPerPel', wintypes.DWORD),
                ('dmPelsWidth', wintypes.DWORD), ('dmPelsHeight', wintypes.DWORD), ('dmDisplayFlags', wintypes.DWORD),
                ('dmDisplayFrequency', wintypes.DWORD), ('dmICMMethod', wintypes.DWORD), ('dmICMIntent', wintypes.DWORD),
                ('dmMediaType', wintypes.DWORD), ('dmDitherType', wintypes.DWORD), ('dmReserved1', wintypes.DWORD),
                ('dmReserved2', wintypes.DWORD), ('dmPanningWidth', wintypes.DWORD), ('dmPanningHeight', wintypes.DWORD)]


user32 = ctypes.windll.user32
user32.SetProcessDPIAware()


def size() -> tuple[int, int]:
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def modes() -> list[tuple[int, int]]:
    found, i = set(), 0
    mode = DEVMODE()
    mode.dmSize = ctypes.sizeof(DEVMODE)
    while user32.EnumDisplaySettingsW(None, i, ctypes.byref(mode)):
        found.add((mode.dmPelsWidth, mode.dmPelsHeight))
        i += 1
    return sorted(found)


def main() -> int:
    print('before', size(), flush=True)
    offered = modes()
    print('modes', offered, flush=True)
    target = (1920, 1080) if (1920, 1080) in offered else max(offered)
    mode = DEVMODE()
    mode.dmSize = ctypes.sizeof(DEVMODE)
    user32.EnumDisplaySettingsW(None, -1, ctypes.byref(mode))
    mode.dmPelsWidth, mode.dmPelsHeight = target
    mode.dmFields = 0x80000 | 0x100000
    result = user32.ChangeDisplaySettingsExW(None, ctypes.byref(mode), None, 0, None)
    print('ChangeDisplaySettingsEx result', result, flush=True)
    after = size()
    print('after', after, flush=True)
    if after != target:
        print(f'FAIL: wanted {target}, got {after}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
