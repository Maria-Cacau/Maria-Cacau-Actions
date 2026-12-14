"""Regression: runs every covered scenario's test against the installed app and writes one folder per scenario.

MCBDD-n/ gets scenario.json, one PNG per step (app window only, never marked) and run.gif (window, a ring
at each click and the current step text). installer.json records which installer file was installed."""

import hashlib
import importlib
import importlib.util
import json
import pathlib
import sys
import threading
import time

import expected
import layout
import overlay

SAMPLE_SECONDS = 0.15


class RunError(RuntimeError):
    pass


def load_driver():
    return importlib.import_module('winapp')


def file_sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def installer_record(folder: pathlib.Path, expected_sha: str, env: dict) -> tuple[pathlib.Path, dict]:
    """The single installer of the folder, checked against the sha256 the Build job reported."""
    files = sorted(folder.glob('*.exe'))
    if len(files) != 1:
        raise RunError(f'expected exactly one installer .exe in {folder}, found {len(files)}')
    if not expected_sha:
        raise RunError('the Build job reported no installer sha256, so the installed file cannot be proven to be the built one')
    actual = file_sha256(files[0])
    if actual != expected_sha.lower():
        raise RunError(f'installer sha256 is {actual}, Build reported {expected_sha}: the artifact is not the built file')
    return files[0], {'file': files[0].name, 'sha256': actual, 'size': files[0].stat().st_size, 'version': env.get('VERSION', ''),
                      'artifact': env.get('INSTALLER_ARTIFACT', ''), 'run_id': env.get('GITHUB_RUN_ID', ''),
                      'repository': env.get('GITHUB_REPOSITORY', ''), 'commit': env.get('HEAD_SHA', '')}


def decide(open_app: bool, previous_clean: bool, start: str) -> tuple[str, str]:
    """('launch' | 'reset', why): restart the app only when the scenario cannot begin from the open one."""
    if not open_app:
        return 'launch', 'primeiro cenário'
    if start == 'launch':
        return 'launch', 'o cenário começa com o app recém-aberto'
    if not previous_clean:
        return 'launch', 'o cenário anterior deixou o app em estado desconhecido'
    return 'reset', f'aproveitou o app aberto, de volta a {start}'


def load_tests(tests_dir: pathlib.Path) -> tuple[dict, dict]:
    """({test name: function}, STATES). Test files are imported here, on the Windows runner only."""
    sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent), str(tests_dir.resolve())]  # `regression_api`, and the app's own helper modules
    functions: dict = {}
    for path in layout.scenario_files(tests_dir):
        spec = importlib.util.spec_from_file_location(f'regression_scenarios_{path.stem}', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        functions.update({name: fn for name, fn in vars(module).items() if name.startswith('test_') and callable(fn)})
    states = {}
    if (tests_dir / 'states.py').is_file():
        spec = importlib.util.spec_from_file_location('regression_states', tests_dir / 'states.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        states = module.STATES
    return functions, states


def resolve_masks(app, items) -> list[list[int]]:
    """Rectangles to hide in the capture. An item is a control id; `?id` (only when the control is on the screen); or a function
    of the app that returns one rectangle, a list of them, or None (what moves by itself, like a date inside a sentence)."""
    present = app.ids() if any(isinstance(i, str) and i.startswith('?') for i in items) else set()
    rects: list[list[int]] = []
    for item in items:
        if callable(item):
            found = item(app)
            rects += [] if not found else (found if isinstance(found[0], (list, tuple)) else [found])
        elif not item.startswith('?') or item[1:] in present:
            rects.append(app.rect_of(item.removeprefix('?')))
    return rects


class Context:
    """What a test sees: the app, the expected values of its scenario, and `step`, called once per scenario line."""

    def __init__(self, app, scenario: dict, parsed: dict, folder: pathlib.Path, always: tuple = ()) -> None:
        self.app, self.parsed, self.folder, self.scenario, self.always = app, parsed, folder, scenario, tuple(always)
        self.steps: list[dict] = []
        self.photos: list[dict] = []

    def value(self, key: str):
        return next(e['value'] for e in self.parsed['expectations'] if e['key'] == key)

    def photo(self, name: str, mask_ids: tuple = ()) -> None:
        """An extra image inside the running step, for a moment the end of the step no longer shows. It is compared with its
        reference like the step's own image."""
        file = f'{len(self.steps) + 1:02d}-{name}.png'
        masks = resolve_masks(self.app, tuple(mask_ids) + self.always)
        self.photos.append({'shot': file, 'masks': masks, 'size': list(self.app.shot(self.folder / file))})

    def step(self, action, mask_ids: tuple = (), dialog: str = '') -> None:
        """Runs `action(app)` (returns the dict of values read through UI Automation), then captures the window.
        `dialog` is the text of a dialog the line promises: it must be open at the capture, and is the only one allowed.
        See `resolve_masks` for what a mask can be."""
        index = len(self.steps)
        line = self.parsed['lines'][index]
        if self.app.recorder:
            self.app.recorder.caption = f'{line["keyword"]} {line["text"]}'
        started, reads, error = time.time(), {}, ''
        self.photos = []
        try:
            reads = action(self.app) or {}
        except Exception as exc:
            error = repr(exc)[:400]
        try:
            masks = resolve_masks(self.app, tuple(mask_ids) + self.always)
        except Exception as exc:
            masks, error = [], error or f'mask: {exc!r}'[:400]
        name = f'{index + 1:02d}.png'
        size = self.app.shot(self.folder / name)
        self.steps.append({'n': index + 1, 'keyword': line['keyword'], 'text': line['text'], 'shot': name, 'ok': not error, 'error': error,
                           'seconds': round(time.time() - started, 2), 'reads': reads, 'masks': masks, 'size': list(size),
                           'dialogs': self.app.dialogs(), 'expected_dialog': dialog, 'photos': self.photos})
        print('PASS' if not error else 'FAIL', self.scenario['id'], line['keyword'], line['text'], reads, error, flush=True)


class Sampler:
    """Runs the overlay recorder on a thread, one sample every fraction of a second."""

    def __init__(self, recorder: overlay.Recorder) -> None:
        self.recorder, self.stop_flag = recorder, threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self.thread.start()

    def _run(self) -> None:
        while not self.stop_flag.is_set():
            try:
                self.recorder.tick()
            except Exception:
                pass
            time.sleep(SAMPLE_SECONDS)

    def finish(self, path: pathlib.Path) -> None:
        self.stop_flag.set()
        self.thread.join(10)
        self.recorder.save(path, time.time())


class Session:
    """Owns the open app across scenarios: launches it, or resets it to the state a scenario declares."""

    def __init__(self, driver, states: dict) -> None:
        self.driver, self.states = driver, states
        self.app = None
        self.previous_clean = False

    def prepare(self, start: str, environment=None) -> str:
        if start != 'launch' and start not in self.states:
            raise RunError(f'the scenario starts from {start!r}, but states.py declares no reset for it')
        action, why = decide(self.app is not None, self.previous_clean, start)
        if environment is not None:
            action, why = 'launch', 'o cenário prepara o próprio ambiente'
        if action == 'reset':
            try:
                self.states[start](self.app)
                return why
            except Exception as exc:
                action, why = 'launch', f'não voltou a {start} ({exc!r:.200}): app reaberto'
        if self.app is not None:
            self.app.kill()
        env, ready = environment() if environment else (None, None)
        self.app = self.driver.App()
        self.app.launch(env, ready)
        return f'app aberto: {why}'

    def finish(self, clean: bool) -> None:
        self.previous_clean = clean

    def close(self) -> None:
        if self.app is not None:
            self.app.kill()


def run_scenario(entry: dict, scenario: dict, function, vocabulary: dict, out: pathlib.Path, session: Session) -> None:
    folder = out / entry['id']
    folder.mkdir(parents=True, exist_ok=True)
    parsed = expected.parse(scenario['text'], vocabulary)
    start = getattr(function, 'start', 'launch')
    changes = bool(getattr(function, 'changes_settings', False))
    started = time.time()
    sampler, ctx, fatal, how = None, None, '', ''
    try:
        how = session.prepare(start, getattr(function, 'environment', None))
        app = session.app
        recorder = overlay.Recorder(app.grab, app.window_size, time.time)
        app.recorder = recorder
        sampler = Sampler(recorder)
        sampler.start()
        ctx = Context(app, scenario, parsed, folder, vocabulary.get('masks', []))
        function(ctx)
        check = getattr(getattr(function, 'environment', None), 'check', None)
        if check:
            check()  # what the scenario's world says about the run (for instance a request nobody answered)
        if len(ctx.steps) != len(parsed['lines']):
            fatal = f'the test recorded {len(ctx.steps)} steps for {len(parsed["lines"])} scenario lines'
    except Exception as exc:
        fatal = repr(exc)[:400]
        print('ERROR', entry['id'], fatal, flush=True)
    finally:
        if sampler:
            sampler.finish(folder / 'run.gif')
        if session.app is not None:
            session.app.recorder = None
            session.app.close_dialogs()
    steps = ctx.steps if ctx else []
    if fatal and steps:
        steps[-1]['ok'], steps[-1]['error'] = False, steps[-1]['error'] or fatal
    session.finish(not fatal and all(s['ok'] for s in steps) and not changes)
    record = {'id': entry['id'], 'title': scenario['title'], 'test': entry['test'], 'text': scenario['text'], 'text_hash': scenario['text_hash'],
              'start': start, 'session': how, 'seconds': round(time.time() - started, 1), 'fatal': fatal, 'steps': steps}
    (folder / 'scenario.json').write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')


def run_all(driver, installer: pathlib.Path, scenarios: dict, covered: list[dict], tests: tuple[dict, dict], vocabulary: dict, out: pathlib.Path) -> int:
    functions, states = tests
    by_id = {s['id']: s for s in scenarios['scenarios']}
    driver.install(installer)
    session = Session(driver, states)
    try:
        for entry in covered:
            run_scenario(entry, by_id[entry['id']], functions[entry['test']], vocabulary, out, session)
    finally:
        session.close()
    done = list(out.glob('*/scenario.json'))
    print(f'{len(done)} of {len(covered)} scenarios produced evidence')
    return 0 if len(done) == len(covered) else 1


def job(env: dict) -> int:
    root = pathlib.Path('.')
    tests_dir = pathlib.Path(env['TESTS_DIR'])
    out = root / 'regression'
    out.mkdir(exist_ok=True)
    installer, record = installer_record(root / 'installer', env.get('INSTALLER_SHA256', ''), env)
    (out / 'installer.json').write_text(json.dumps(record, indent=1) + '\n', encoding='utf-8')
    driver = load_driver()
    scenarios = layout.read_json(root / 'scenarios' / 'scenarios.json')
    covered = layout.read_json(root / 'scenarios' / 'coverage.json')['covered']
    return run_all(driver, installer, scenarios, covered, load_tests(tests_dir), layout.vocabulary(tests_dir), out)
