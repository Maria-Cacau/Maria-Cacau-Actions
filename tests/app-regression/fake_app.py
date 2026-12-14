"""Stand-in for winapp.py so the runner and the scenario tests run on any machine."""

import types

import numpy as np
from PIL import Image

DATA = {('07/12/2026', '13/12/2026'): ({'orders': 3, 'items': 80, 'unique': 3}, {'Bombom': 30, 'Pirulito': 25, 'Trufa': 25})}
LAUNCHES: list[int] = []
CLICKS: list[str] = []


class Element:
    def __init__(self, app, auto_id):
        self.app, self.auto_id = app, auto_id

    def window_text(self):
        return self.app.text_of(self.auto_id)

    def descendants(self, control_type=None):
        rows = DATA[(self.app.dates['products.date_start.field'], self.app.dates['products.date_end.field'])][1]
        return [types.SimpleNamespace(window_text=lambda v=v: v) for name, units in rows.items() for v in (name, f'{units} un')]


class App:
    def __init__(self):
        self.dates = {'products.date_start.field': '14/12/2026', 'products.date_end.field': '20/12/2026'}
        self.queried = False
        self.recorder = None
        self.killed = False

    def launch(self, env=None, ready=None): LAUNCHES.append((env, ready))
    def close_dialogs(self): self.dialogs_closed = True
    def kill(self): self.killed = True
    def bounds(self): return (0, 0, 120, 80)
    def window_size(self): return (120, 80)
    def grab(self): return Image.fromarray(np.full((80, 120, 3), 240, np.uint8))
    def dialogs(self): return list(getattr(self, 'open_dialogs', []))
    def until(self, condition, seconds=20): return bool(condition())
    def find(self, auto_id): return Element(self, auto_id)
    def rect_of(self, auto_id): return [1, 2, 30, 20]
    def read_date(self, auto_id): return self.dates[auto_id]

    def click(self, auto_id):
        CLICKS.append(auto_id)
        if self.recorder:
            self.recorder.click(self.rect_of(auto_id))
        if auto_id == 'products.query':
            self.queried = True
        if auto_id == 'products.clear':
            self.queried = False

    def set_date(self, auto_id, value):
        self.dates[auto_id] = value
        return value

    def ids(self):
        return {'products.screen_marker'} | (set() if self.queried else {'products.empty_state'})

    def screen_ids(self, key): return {i for i in self.ids() if i.startswith(key)}

    def text_of(self, auto_id):
        if auto_id == 'status_bar.text':
            return 'Credenciais: configuradas     Planilha selecionada: Planilha de teste'
        cards = DATA[(self.dates['products.date_start.field'], self.dates['products.date_end.field'])][0]
        return str(cards[{'products.stat_orders.value': 'orders', 'products.stat_items.value': 'items', 'products.stat_unique.value': 'unique'}[auto_id]])

    def shot(self, path):
        Image.fromarray(np.full((80, 120, 3), 240, np.uint8)).save(path)
        return (120, 80)


def install(path): pass
