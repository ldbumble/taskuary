"""A PATH ON HIS COMPUTER, NAMED IN AN AGENT'S WORDS, IS THE THING ITSELF (the owner, 2026-12-03: an agent wrote "Saved and verified both
scripts in Downloads\\x" as plain text and he wanted to click it). The chat asks here whether a path it read exists; one that does is a link,
and his click opens it in Explorer, Finder or the file manager with the file selected - a read-only act on his own screen, no card.

Only what is his: a path under his home, or a folder the task already worked in (its scratch, its outputs, its checkout) - never an
arbitrary system path, whatever the words said. A path written relative to nothing ("Downloads\\x") is read against his home, as he would.
"""
import os
import platform
import re
import tempfile
from pathlib import Path

DRIVE = re.compile(r'^[A-Za-z]:[\\/]')
QUOTES = '`"\'“”‘’'


def home() -> Path:
    "His home folder - in the demo, a folder of the demo's own, so a visitor's real files are never what it links."
    from . import config, demo
    return (config.home() / 'home') if demo.enabled() else Path.home()


def roots(store=None, tid: int = 0) -> list:
    "Where a path may be: his home, Taskuary's scratch and temp folders, and the folders this task worked in."
    from . import config
    out = [home(), config.home() / 'scratch', Path(tempfile.gettempdir())]
    if tid:
        from . import outputs
        out.append(outputs.folder(int(tid)))
        if store is not None:
            from . import agentchannels
            try: c = agentchannels.cwd_of(store, int(tid))
            except Exception: c = ''
            if c: out.append(Path(c))
    got = []
    for r in out:
        try: got.append(Path(r).resolve())
        except (OSError, ValueError): pass
    return got


def candidate(raw: str) -> str:
    "The path as written, without the quotes, backticks or closing stop the sentence put around it."
    s = str(raw or '').strip().strip(QUOTES).strip()
    s = re.sub(r'^file:/+(?=[A-Za-z]:)', '', s)
    s = re.sub(r'^file://', '', s)
    return s.rstrip('.,;:!?)').rstrip(QUOTES) if len(s) > 1 else s


def _real(r) -> Path:
    try: return Path(r).resolve()
    except (OSError, ValueError, RuntimeError): return Path(r)


def resolve(raw: str, allowed: list, windows: bool = None) -> Path | None:
    """The existing file or folder `raw` names, resolved - None where it is not there, or not under one of `allowed`."""
    from . import sandbox
    s = candidate(raw)
    if not s or '\n' in s or '\x00' in s: return None
    windows = (os.name == 'nt') if windows is None else windows
    parts = [p for p in re.split(r'[\\/]+', s) if p]
    try:
        if DRIVE.match(s):
            if not windows: return None                 # a drive letter names nothing on this computer
            p = Path(s)
        elif s.startswith(('\\\\', '//')): return None   # a share on another machine is not his computer's
        elif s.startswith(('/', '\\')): p = Path('/').joinpath(*parts) if not windows else None
        elif parts and parts[0] == '~': p = home().joinpath(*parts[1:])
        else: p = home().joinpath(*parts)               # "Downloads\x": read against his home
        if p is None: return None
        p = sandbox.on_disk(p).resolve()
    except (OSError, ValueError, RuntimeError): return None
    # ...each root as the file system names it: Windows hands the temp folder out by its 8.3 short name (its 8.3 form, a ~1 at the end of a folder name) and
    # resolve() spells the path long, so a file in it was never "under" its root - his path drawn as words, no link (walk, 2026-12-05)
    if not any(p == r or p.is_relative_to(r) for r in (_real(x) for x in allowed)): return None
    return p if p.exists() else None


def described(p: Path) -> dict:
    "What the chat draws for a path that is there."
    return {'path': str(p), 'name': p.name or str(p), 'folder': p.is_dir()}


def open_argv(p: Path, system: str = None) -> list:
    "The command that shows `p` in his file manager: a file selected in its folder, a folder opened."
    system = system or platform.system()
    folder = Path(p).is_dir()
    if system == 'Windows': return ['explorer', str(p)] if folder else ['explorer', f'/select,{p}']
    if system == 'Darwin': return ['open', str(p)] if folder else ['open', '-R', str(p)]
    return ['xdg-open', str(p if folder else Path(p).parent)]


def reveal(p: Path) -> None:
    "Open `p` in his file manager; RAISES where none could be started."
    import subprocess
    from . import spawn
    spawn.popen(open_argv(p), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
