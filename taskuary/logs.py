"""Logging: INFO on the console (DEBUG with --debug), always-DEBUG rotating file at
~/.taskuary/taskuary.log - so 'it crashed / nothing happened' is always diagnosable
after the fact. Every API request, report run, connector test and ingest logs here.
"""
import _thread, faulthandler, logging, os, sys, tempfile, threading
from datetime import datetime
from pathlib import Path
from loguru import logger

from . import config

FMT = '{time:YYYY-MM-DD HH:mm:ss} {level: <7} {name}:{line} {message}'
# WHERE THE LOG IS WRITTEN, said by everything that names it (2026-11-17: a computer whose log had moved to the temp folder was sent to the data
# folder's, two months stale - "the log has no data for 2 months"): the file setup() opened, else the data folder's
FILE = None
def where() -> str: return str(FILE or config.home() / 'taskuary.log')


class _ToLog(logging.Handler):
    "uvicorn's and asyncio's own errors - an app that stops on one, a transport's failed write - into this log, not only the terminal."
    def emit(self, r): logger.opt(exception=r.exc_info).log(r.levelname if r.levelname in ('WARNING', 'ERROR', 'CRITICAL') else 'INFO', f'{r.name}: {r.getMessage()}')


def _hooks():
    "What Python prints to the terminal alone when it gives up on something - an uncaught exception, one it ignored in a cleanup - into the log too."
    was_sys, was_thread, was_unraisable = sys.excepthook, threading.excepthook, sys.unraisablehook
    def on_sys(t, e, tb): logger.opt(exception=(t, e, tb)).critical('uncaught - the app stops'); was_sys(t, e, tb)
    def on_thread(a): logger.opt(exception=(a.exc_type, a.exc_value, a.exc_traceback)).error(f'uncaught in thread {getattr(a.thread, "name", "?")}'); was_thread(a)
    def on_unraisable(u): logger.warning(f'Python ignored {u.exc_type.__name__}: {u.exc_value} - in {u.err_msg or "a cleanup"} of {u.object!r:.200}'); was_unraisable(u)
    if not getattr(sys.excepthook, 'logs', False):
        on_sys.logs = True; sys.excepthook, threading.excepthook, sys.unraisablehook = on_sys, on_thread, on_unraisable
    for n in ('uvicorn.error', 'asyncio'):
        if not any(isinstance(h, _ToLog) for h in logging.getLogger(n).handlers): logging.getLogger(n).addHandler(_ToLog(logging.WARNING))


def setup(debug: bool = False):
    logger.remove()
    logger.add(sys.stderr, level='DEBUG' if debug else 'INFO',
               format='<green>{time:HH:mm:ss}</green> <level>{level: <7}</level> {message}')
    f, why = config.home() / 'taskuary.log', ''
    # A log file never stops the app. On one Windows computer the data folder existed, yet loguru's os.makedirs refused it
    # ("Cannot create a file when that file already exists") and the desktop app died before its window: Python 3.12's
    # os.path.isdir can say no to a folder that Path.is_dir (and config.home's own mkdir) accepts.
    try: logger.add(f, level='DEBUG', rotation='5 MB', retention=3, enqueue=True, format=FMT)
    except OSError as e:
        why, f = str(e), Path(tempfile.gettempdir()) / 'taskuary.log'
        logger.add(f, level='DEBUG', rotation='5 MB', retention=3, enqueue=True, format=FMT)
    global FILE
    FILE = f
    logger.info(f"log file: {f}" + (' (debug console)' if debug else ''))
    if why: logger.warning(f'the log file could not go in the data folder, so it is in the temp folder - {why}')
    _hooks()


# A RUN THAT ENDS SAYS WHY (his live log, 2026-12-08: twice the app was gone with no line - "memoryview has 1 exported buffer" in his terminal,
# then the prompt). An orderly stop says its reason here (ending, then disarm). A native crash, a kill or a closed window says nothing itself,
# so from the moment a run takes its folder (instance.claim) RUN says it is live, and faulthandler writes a native crash's stacks into it -
# a file of its own, written straight to disk past the log's queue, and never held open across the log's own rotation. An orderly stop takes
# it away; the next start that finds it says how the last run ended, with whatever the crash left, here.
RUN = 'last-run.txt'
_RUN, _WHY = [], []
def ending(why: str) -> None:
    "Why this run is stopping, said once it has (disarm) - the first reason given wins."
    if not _WHY: _WHY.append(why)


def arm(home) -> None:
    p = Path(home) / RUN
    try: left = p.read_text(encoding='utf-8', errors='replace').strip()
    except OSError: left = None
    if left is not None:
        head, _, stack = left.partition('\n')
        logger.warning(f"the last run ({head or 'unknown'}) ended without an orderly stop - "
                       + ((f'it froze, every thread where it stood:\n{stack[-60000:]}' if stack.lstrip().startswith('Timeout') else f'a native crash, its stacks:\n{stack[-8000:]}') if stack.strip() else 'killed, its window closed, or a crash that left no stack'))
    _calm()
    if _RUN: _RUN[0].close()                         # ...one run per process: a second folder taken (tests) takes the marker over
    try:
        f = open(p, 'w', encoding='utf-8')
        f.write(f"pid {os.getpid()}, started {datetime.now():%Y-%m-%d %H:%M:%S}, Python {sys.version.split()[0]} at {sys.executable}\n"); f.flush()
        _RUN[:] = [f, p, faulthandler.is_enabled()]; faulthandler.enable(file=f, all_threads=True)
        stop = threading.Event(); _BEATS.append(stop); _thread.start_new_thread(_beat, (f, stop))          # ...not one of the app's own workers: its start-up counts those
    except OSError as e: logger.debug(f'the run marker was not written - {e}')


# A FREEZE SAYS WHERE (the owner, 2026-12-30: "something is a uncaugt error that is not logged"): every thread stuck writes no line and raises nothing.
# faulthandler's own timer needs no Python to fire: put off every BEAT while the app runs, it writes each thread's place into RUN once nothing has for FROZEN
BEAT, FROZEN = 5, 45
_BEATS: list = []
def _calm() -> None:
    while _BEATS: _BEATS.pop().set()
    faulthandler.cancel_dump_traceback_later()
def _beat(f, stop) -> None:
    while not stop.is_set():
        try: faulthandler.dump_traceback_later(FROZEN, file=f)
        except (ValueError, OSError, RuntimeError): return
        stop.wait(BEAT)


def disarm(home) -> None:
    logger.info(f"Taskuary stops - {_WHY[0] if _WHY else 'the server stopped'}")
    _WHY.clear()
    if not _RUN or _RUN[1] != Path(home) / RUN: return
    f, p, was = _RUN; _RUN.clear()
    _calm(); faulthandler.disable()
    if was: faulthandler.enable()                    # ...the terminal's own, where it was asked for (-X faulthandler)
    f.close()
    try: p.unlink()
    except OSError: pass
