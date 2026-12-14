"""Accepts new reference images: copies the PNGs of a Regression run into the app's references folder.

    gh run download <run id> -n regression -D /tmp/regression-run
    python cli.py accept /tmp/regression-run <references dir> [MCBDD-2 ...]

Then commit on a branch and open a PR: a person reviews the image diff there. References must come from the CI
machine (the run's own artifact), never from a developer PC. Without ids, every scenario folder is accepted."""

import pathlib
import shutil


def accept(run: pathlib.Path, references: pathlib.Path, ids: list[str]) -> list[str]:
    folders = sorted(p for p in run.iterdir() if p.is_dir() and (p / 'scenario.json').is_file() and (not ids or p.name in ids))
    for folder in folders:
        target = references / folder.name
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        for png in sorted(folder.glob('[0-9][0-9].png')):
            shutil.copy(png, target / png.name)
    return [p.name for p in folders]
