"""`Taskuary.exe -m taskuary.uninstall`: what Taskuary put outside its install folder, taken back - the uninstaller's step (installer/taskuary.iss).

An uninstall that said every component was removed left the agents' Windows user and its ACEs on his folders, Taskuary's hooks in his own
Claude, Codex, Devin and Copilot (Claude's browser gate blocking his Bash, Read and Write once its fallback file was gone), and its bin folder
on his PATH (a fresh-machine walk, 2026-12-21). Each part is tried on its own; one that fails is printed and the others still run. His data
folders are the uninstaller's to delete, after it asked him - this process could hold a file in them.
"""
import os, sys
from loguru import logger


def wall_args() -> str:
    """What takes the agents' Windows user, its profile and its ACEs back - Taskuary.exe's arguments, run elevated - or '' where there is none.
    THE UNINSTALLER ASKS FOR THAT ADMIN YES ITSELF, from its own window (installer/taskuary.iss): asked from this hidden process, Windows only
    blinked the prompt in the taskbar and the uninstall stood at "Uninstalling Taskuary..." for good (a fresh-machine uninstall, 2026-12-21)."""
    from subprocess import list2cmdline
    from . import sandbox_win
    if not sandbox_win.sid(sandbox_win.user_name()): return ''
    from . import config, sandbox
    return list2cmdline(['-m', 'taskuary.sandbox_win', 'uninstall', '--user', os.environ.get('USERNAME') or os.getlogin(),
                         '--profile', os.path.expanduser('~'), '--home', str(config.home()), '--agent-home', str(sandbox.agent_home())])


def path() -> str:
    "Taskuary's bin folder off his user PATH (cliinstall.persist_windows put it there) -> '' when it is not on it any more."
    import winreg
    from .cliinstall import bin_dir
    d = os.path.normcase(str(bin_dir()))
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
        try: cur, kind = winreg.QueryValueEx(k, 'Path')
        except FileNotFoundError: return ''
        kept = [p for p in str(cur).split(os.pathsep) if p and os.path.normcase(os.path.expandvars(p)).rstrip('\\') != d.rstrip('\\')]
        if os.pathsep.join(kept) != str(cur).strip(os.pathsep): winreg.SetValueEx(k, 'Path', 0, kind, os.pathsep.join(kept))
    return ''


def main(argv=()) -> int:
    """Hooks and PATH taken back here, as him; `--wall-args <file>`: the elevated step's arguments written there for the uninstaller ('' none)."""
    from . import hooks
    for name, step in (('hooks', lambda: hooks.remove_user() and ''), ('PATH', path)):
        try: why = step() or ''
        except Exception as e: why = str(e)
        print(f'{name}: ' + (f'not removed - {why}' if why else 'removed'))
        if why: logger.warning(f'uninstall: {name} not removed - {why}')
    try: w = wall_args()
    except Exception as e: w = ''; logger.warning(f'uninstall: the agents\' wall could not be looked at - {e}')
    argv = list(argv)
    if '--wall-args' in argv: open(argv[argv.index('--wall-args') + 1], 'w', encoding='utf-8').write(w)
    else: print(f'agent wall: {w or "none"}')
    return 0


if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if os.name == 'nt' else 'the uninstaller is Windows only')
