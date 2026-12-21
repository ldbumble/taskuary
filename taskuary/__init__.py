"""Taskuary - your AI work partner. Mail, chats and tickets become one list in the right order; your agents do the work,
and nothing goes out until you approve. Free, open source, runs on your computer."""
# ONE place holds the version and it is pyproject.toml, because that is the one the git tag has
# to match (RELEASING.md). A second copy here said 0.2.0 through the whole of 0.2.1: the CLI
# banner, the API and the header pill all reported it, and the header's own tooltip told the
# owner to restart - which could never have helped, because restarting reloads the same
# hardcoded string.
import os
from pathlib import Path

# A FOLDER WINDOWS WILL NOT FOLLOW IS READ AS WRITTEN (a fresh install, 2026-12-21): a vendor's bin on PATH was a junction
# Windows refuses to traverse (WinError 448, an untrusted mount point), realpath raised on it where it raises on nothing
# else it cannot follow, and every child Taskuary starts - an install, a sign-in, an agent - looks at PATH first: nothing
# started. Non-strict realpath (and Path.resolve, which calls it) gives the path back as written there, as it does for a
# folder that is not there; strict still raises.
if os.name == 'nt':
    import ntpath
    _realpath = ntpath.realpath
    def _followed(path, *, strict=False):
        try: return _realpath(path, strict=strict)
        except OSError as e:
            if strict or getattr(e, 'winerror', None) != 448: raise
            return ntpath.abspath(path)
    ntpath.realpath = _followed
    # ...and Path.exists / is_dir / is_file read such a folder as not there, as they read every other path they cannot reach - they raised on
    # it, and the search for an installed CLI looks in a vendor's bin folder by exactly these
    import pathlib
    if isinstance(getattr(pathlib, '_IGNORED_WINERRORS', None), tuple) and 448 not in pathlib._IGNORED_WINERRORS:
        pathlib._IGNORED_WINERRORS += (448,)


def _version() -> str:
    # pyproject FIRST, and only a source checkout has one sitting next to the package. It is the
    # file the number lives in, so it is right the moment you pull - whereas installed metadata
    # is frozen at `pip install` time: an editable install made at 0.2.0 keeps reporting 0.2.0
    # through every later pull, which is the exact confusion this whole function exists to end.
    try:
        for line in (Path(__file__).parent.parent / 'pyproject.toml').read_text(encoding='utf-8').splitlines():
            if line.startswith('version'): return line.split('=', 1)[1].strip().strip('"\'')
    except OSError: pass
    try:                                  # a real wheel: no pyproject beside it, metadata is the truth
        from importlib.metadata import PackageNotFoundError, version
        try: return version('taskuary')
        except PackageNotFoundError: pass
    except ImportError: pass
    return '0.0.0+unknown'                # never a stale number pretending to be a real one


__version__ = _version()
