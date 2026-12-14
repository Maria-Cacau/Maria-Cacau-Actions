"""Entry point of the app-regression action: `python cli.py <command>`. Inputs come from environment variables.

  scenarios   Scenarios job: scope, pre-merge wait, Notion read, registry check
  resolution  sets the display size (Windows)
  run         Regression job: installs and drives the app (Windows)
  validate    Validate job, part 1: results.json, index.html and one page per scenario, SHA256SUMS, job summary
  verdict     Validate job, part 2: red when the evidence is not good
  result      Result job
  accept      python cli.py accept <run dir> <references dir> [ids...]   (by hand)
              python cli.py accept                                        (Accept references job: RUN_DIR, TESTS_DIR, IDS, HEAD_REF)"""

import json
import os
import pathlib
import sys

COMMANDS = ('scenarios', 'resolution', 'run', 'validate', 'verdict', 'result', 'accept')


def validate_job(env: dict) -> int:
    import evidence
    import layout
    import validate

    root = pathlib.Path('.')
    tests = pathlib.Path(env['TESTS_DIR'])
    summary = validate.validate_all(layout.read_json(root / 'scenarios' / 'scenarios.json'), layout.read_json(root / 'scenarios' / 'coverage.json'),
                                    root / 'regression', tests, root / 'evidence', env.get('VERSION', ''), env)
    evidence.report(root / 'evidence')
    print(f'SHA256SUMS: {evidence.sums(root / "evidence")} files')
    text = evidence.summary(summary)
    print(text)
    if env.get('GITHUB_STEP_SUMMARY'):
        with open(env['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as out:
            out.write(text + '\n')
    return 0


def verdict_job(env: dict) -> int:
    import verdict

    ok, message = verdict.verdict(verdict.read_results(pathlib.Path('evidence')))
    print(message)
    return 0 if ok else 1


def result_job(env: dict) -> int:
    import verdict

    ok, message = verdict.result(json.loads(env['NEEDS']))
    print(message)
    return 0 if ok else 1


def accept_job(env: dict) -> int:
    """Accept references job: only on a release branch, so a stray dispatch cannot rewrite the references of another branch."""
    import accept
    import scope

    decision = scope.decide(env.get('HEAD_REF', ''), env.get('RELEASE_PREFIX', 'release/'))
    if not decision['release']:
        print(f'::error::{env.get("HEAD_REF", "")!r} is not a release branch: run this workflow on the release branch whose pull request is under review')
        return 1
    ids = env.get('IDS', '').replace(',', ' ').split()
    try:
        done = accept.accept(pathlib.Path(env['RUN_DIR']), pathlib.Path(env['TESTS_DIR']) / 'references', ids)
    except accept.AcceptError as error:
        print(f'::error::{error}')
        return 1
    print(f'accepted {len(done)} scenarios: {", ".join(done)}' if done else '::error::no scenario folder to accept in the run artifact')
    return 0 if done else 1


def main(argv: list[str], env: dict | None = None) -> int:
    env = dict(os.environ if env is None else env)
    if len(argv) < 2 or argv[1] not in COMMANDS:
        print(__doc__)
        return 2
    command = argv[1]
    if command == 'scenarios':
        import stage
        return stage.run(env)
    if command == 'resolution':
        import resolution
        return resolution.main()
    if command == 'run':
        import runner
        return runner.job(env)
    if command == 'validate':
        return validate_job(env)
    if command == 'verdict':
        return verdict_job(env)
    if command == 'result':
        return result_job(env)
    if len(argv) < 4:
        return accept_job(env)
    import accept
    done = accept.accept(pathlib.Path(argv[2]), pathlib.Path(argv[3]), argv[4:])
    print(f'accepted {len(done)} scenarios: {", ".join(done)}' if done else 'nothing to accept')
    return 0 if done else 1


if __name__ == '__main__':
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    sys.exit(main(sys.argv))
