"""The optional packages: the ones the desktop build SHIPS, and the button that adds the rest.

Taskuary ships thin. boto3, pyodbc, sqlalchemy, openpyxl, pypdf and the rest are each wanted by
one card or one file type, and most installs want none of them - so "not installed" is a normal
thing to meet, not a broken install. What was not normal was the answer. "Run pip install boto3"
sends the owner off to find a terminal and work out WHICH Python the app is running in: the
packaged exe has none, a venv is usually not the one on PATH, and an editable checkout is a third
answer again. The app knows all of that already. So it offers a button.

Two things make that true on a double-clicked Taskuary.exe, where it was not:

  BUNDLE      the packages a desktop download arrives with. An exe cannot be asked to go and
              find a Python, so the cards that matter must simply work on it - taskuary.spec
              collects each of these into the build (owner, 2026-09-02: "you can't install
              boto3 on the desktop app since it's packaged already??").
  packages/   ...and the rest still get the button. pip is bundled too and run IN THIS PROCESS
              (a frozen exe has no interpreter to shell out to - sys.executable IS Taskuary.exe)
              installing into ~/.taskuary/packages, which is on sys.path from startup. Beside
              the owner's data, not inside the exe: one-file PyInstaller unpacks itself into a
              temp directory it deletes on exit, so anything written there lasts one run.

The list is closed on purpose. This runs pip, and pip runs arbitrary setup code: an open field
here would be "install anything on this machine" wearing a connector's clothes. That is also why
POST /api/deps/install is on guard.DENIED - it is the owner's button, never an agent's.
"""
import importlib, importlib.util, sys
from pathlib import Path

from loguru import logger

from . import spawn

# import name -> what to ask pip for. The pins follow pyproject's extras. A name that is not here
# cannot be installed from the UI, and install() says so rather than pretending.
OPTIONAL = {
    'boto3': 'boto3>=1.28',                  # the AWS card
    'pyodbc': 'pyodbc>=5.3',                 # SQL Server (5.3 reads sql_variant)
    'sqlalchemy': 'sqlalchemy>=2',           # the 'any database' card (plus its engine driver)
    'psycopg2': 'psycopg2-binary',           # ...Postgres
    'pymysql': 'pymysql',                    # ...MySQL
    'openpyxl': 'openpyxl>=3',               # reading .xlsx attachments
    'pypdf': 'pypdf',                        # reading .pdf into the knowledge base
    'faster_whisper': 'faster-whisper>=1.0',  # local speech to text
    'wasmtime': 'wasmtime>=40',              # TinyASR's library, run sealed (tinyasr.py)
    'av': 'av>=12',                          # ...and what reads a clip for it
    'winpty': 'pywinpty',                    # the interactive terminal on Windows
    'paramiko': 'paramiko>=2.11',            # the SFTP card (files.py)
    'pymongo': 'pymongo>=4',                 # the MongoDB card (nosql.py)
    'redis': 'redis>=5',                     # the Redis card
    'neo4j': 'neo4j>=5',                     # the Neo4j card
    'google.auth': 'google-auth>=2',         # the Google Cloud card's service-account key (apireads.py)
    'jwt': 'PyJWT[crypto]>=2',               # Epic and Cerner: the SMART backend-services JWT (apireads.py)
    'lancedb': 'lancedb>=0.20',              # the Knowledge base card's local vector store (kbstores.py)
}

# What Taskuary.exe ships with, read by taskuary.spec at build time so the list lives in ONE
# place. faster_whisper is deliberately out: 200MB of runtime that then downloads models, wanted
# by a fraction of installs, and the button below covers it. winpty is collected by the spec
# already - it needs its binaries, not just its package.
BUNDLE = ('boto3', 'pyodbc', 'sqlalchemy', 'psycopg2', 'pymysql', 'openpyxl', 'pypdf', 'paramiko')


class Missing(RuntimeError):
    """An optional package is not here. Carries the import name, so a card that catches this can
    offer the button instead of printing a command (channels.test_connector)."""
    def __init__(self, pkg: str, message: str = ''):
        self.package = pkg
        super().__init__(message or f'{pkg} is not installed')


def missing(e: BaseException, card: str = '') -> 'Missing | None':
    """An import that failed on one of the packages the button installs, as the kind a card acts on - a bare ModuleNotFoundError
    reached Test as "No module named 'pyodbc'", a line with no button (mssql.test). None for anything else."""
    if isinstance(e, Missing): return e
    name = getattr(e, 'name', None) if isinstance(e, ImportError) else None
    pkg = next((p for p in OPTIONAL if name and (name == p or name.startswith(p + '.'))), None)
    return Missing(pkg, f"{pip_name(pkg)} is not installed - {f'the {card} card' if card else 'this card'} needs it. Install it from the card") if pkg else None


def pip_name(pkg: str) -> str:
    """What the owner should see: 'pywinpty', not 'winpty>=0'."""
    return str(OPTIONAL.get(pkg) or pkg).split('>')[0].split('=')[0].split('[')[0]


def installed(pkg: str) -> bool:
    try: return importlib.util.find_spec(pkg) is not None
    except (ImportError, ValueError): return False


def packages_dir() -> Path:
    from .config import home
    return home() / 'packages'


def use_packages() -> str:
    """Put the installed-here packages on the import path. Idempotent, and LAST on sys.path so a
    copy inside the build always wins over one the button added. Called at server startup,
    before anything can import an optional package."""
    p = str(packages_dir())
    if p not in sys.path:
        sys.path.append(p)
        importlib.invalidate_caches()
    return p


def frozen() -> bool: return bool(getattr(sys, 'frozen', False))


def can_install() -> tuple:
    """(may we, why not). The pip build installs into its own interpreter; the packaged build
    into ~/.taskuary/packages, with the pip it carries. Only a build without that pip has to
    say no - and then it says which install can."""
    if frozen() and not installed('pip'):
        return False, ('this packaged Taskuary.exe was built without pip inside it, so it can only '
                       'use what it already ships - the pip or source install can add the package, '
                       'or download a newer Taskuary.exe')
    return True, ''


def _pip_here(req: str) -> tuple:
    """pip, in THIS process, into the packages directory.

    A frozen exe cannot shell out to pip: `sys.executable -m pip` would start a second copy of
    the app. --only-binary because there is no compiler and no interpreter here to build a source
    distribution with, so a wheel is the only thing that could work anyway - and a package with
    no wheel for this Python says so in the output, which is a fixable answer."""
    import contextlib, io
    from pip._internal.cli.main import main as pip_main
    dst = packages_dir()
    dst.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = pip_main(['install', '--no-input', '--disable-pip-version-check', '--no-warn-script-location',
                       '--only-binary', ':all:', '--upgrade', '--target', str(dst), req])
    return int(rc or 0), buf.getvalue().strip()


def _pip(req: str) -> list:
    """This interpreter's pip install of `req`: its own pip, else uv's for it - a venv uv made has no pip (his live app, 2026-12-08: "No module
    named 'pyodbc'", and the button's `-m pip` had no pip to run) - else the pip ensurepip puts in first."""
    import shutil
    if not installed('pip'):
        if (uv := shutil.which('uv')): return [uv, 'pip', 'install', '--python', sys.executable, req]
        spawn.run([sys.executable, '-m', 'ensurepip'], capture_output=True, timeout=300)
    return [sys.executable, '-m', 'pip', 'install', '--no-input', req]


# What each card needs to import, by its type - the clock (keptlists) has every connected card's installed, in THIS interpreter, before
# its first use (the owner's live app, 2026-12-08: a press installed pyodbc into another Python and said "the next run has it")
CARDS = {'mssql': ('pyodbc',), 'aws': ('boto3',), 'sftp': ('paramiko',), 'postgresql': ('sqlalchemy', 'psycopg2'), 'mysql': ('sqlalchemy', 'pymysql'),
         'database': ('sqlalchemy',), 'mongodb': ('pymongo',), 'redis': ('redis',), 'neo4j': ('neo4j',), 'gcp': ('google.auth',),
         'epic': ('jwt',), 'cerner': ('jwt',), 'tinyasr': ('wasmtime', 'av'),
         'knowledge': lambda c: __import__('taskuary.kbstores', fromlist=['packages']).packages(c)}   # ...what ITS store needs: LanceDB, or nothing
WAIT = 300              # seconds a card's use waits for its package's install under way
_FETCHING, FAILED = {}, {}      # package -> its background install's thread (one a run); package -> why its install failed


def fetch(pkg: str):
    "A package this Python lacks, installed in the background like a normal app, once a run -> its install's thread (None: nothing to do here)."
    if pkg not in OPTIONAL or installed(pkg) or not can_install()[0]: return None
    if (t := _FETCHING.get(pkg)): return t
    import threading
    def go():
        try: install(pkg); FAILED.pop(pkg, None)
        except Exception as e:
            FAILED[pkg] = str(e)[:300]; logger.warning(f'{pip_name(pkg)} could not be installed in the background - {FAILED[pkg]}')
    t = _FETCHING[pkg] = threading.Thread(target=go, name=f'install-{pkg}', daemon=True); t.start()
    return t


def ensure(store) -> None:
    "Every connected card's packages, in the background where this Python lacks them - on the kept lists' clock, at start and on Connect."
    from .readonce import connectors
    for c in connectors(store):
        if c.get('Active'):
            for pkg in (n(c) if callable(n := CARDS.get(c.get('Type'), ())) else n): fetch(pkg)


def state(pkg: str) -> dict:
    "A read: {'state': ready | installing | failed | missing, 'why'} - never installs."
    if installed(pkg): return {'state': 'ready', 'why': ''}
    if (t := _FETCHING.get(pkg)) and t.is_alive(): return {'state': 'installing', 'why': f'{pip_name(pkg)} is being installed'}
    if pkg in FAILED: return {'state': 'failed', 'why': f'{pip_name(pkg)} could not be installed: {FAILED[pkg]}'}
    return {'state': 'missing', 'why': f'{pip_name(pkg)} is not installed'}


def need(pkg: str, card: str = ''):
    """`pkg` imported for a card's USE: an install of it under way is waited for (WAIT s), a missing one installed first; one that could not be
    installed -> Missing, saying why and the way on (the card's Install). Never on a read: those say state()."""
    for again in (True, False):
        try: return importlib.import_module(pkg)
        except ImportError: pass
        if not again or not (t := fetch(pkg)): break
        t.join(WAIT); importlib.invalidate_caches()
    st, on = state(pkg), f"the {card} card" if card else 'this card'
    raise Missing(pkg, f"{st['why']} - {on} needs it" + (' - it is still installing, try again in a minute' if st['state'] == 'installing'
                                                         else f' - install it from {on}'))


def install(pkg: str, timeout: int = 900) -> dict:
    """pip install one of OPTIONAL where THIS Taskuary will import it from - which is the whole
    point of the button: the owner never has to work out which Python that is."""
    ok, why = can_install()
    if not ok: raise RuntimeError(why)
    req = OPTIONAL.get(pkg)
    if not req:
        raise ValueError(f'{pkg} is not one of the packages Taskuary installs '
                         f'({", ".join(sorted(OPTIONAL))})')
    if frozen():
        where = use_packages()
        rc, out = _pip_here(req)
    else:
        where = sys.executable
        r = spawn.run(_pip(req), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        rc, out = r.returncode, ((r.stdout or '') + (r.stderr or '')).strip()
    if rc != 0:
        raise RuntimeError(f'pip could not install {req}: ' + out[-400:])
    # a package installed into a RUNNING interpreter is invisible until the finders are told
    importlib.invalidate_caches()
    logger.info(f'installed {req} into {where}')
    return {'ok': True, 'package': pkg, 'name': pip_name(pkg), 'python': sys.executable, 'where': where,
            'ready': installed(pkg), 'pip': out[-400:]}
