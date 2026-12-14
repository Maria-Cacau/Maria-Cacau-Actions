"""Decides whether the heavy jobs run: only for a pull request whose head branch is a release branch."""

import re

VERSION = re.compile(r'\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?')  # X.Y.Z, or a SemVer pre-release such as 6.0.0-rc.1


class ScopeError(ValueError):
    pass


def decide(head_ref: str, prefix: str) -> dict:
    """{'release': bool, 'version': str}. The version is the part of the branch name after the prefix."""
    if not prefix or not head_ref.startswith(prefix):
        return {'release': False, 'version': ''}
    version = head_ref[len(prefix):]
    if not VERSION.fullmatch(version):
        raise ScopeError(f'release branch {head_ref!r} must end in X.Y.Z or X.Y.Z-label (e.g. {prefix}6.0.0); got {version!r}')
    return {'release': True, 'version': version}
