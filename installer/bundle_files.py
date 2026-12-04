"""Write the one-folder build's list of files into its own bundle, for the installer to check before it swaps the build in.

    python installer/bundle_files.py dist/onedir/Taskuary

writes dist/onedir/Taskuary/_internal/taskuary-files.txt: every file of the build, relative to its folder, with Windows separators.
installer/taskuary.iss lays the new build beside the running one, checks each listed file is there, and only then swaps it in - so an
install that could not lay every file down leaves the working app as it was (an update left an install without its python312.dll,
2026-12-04). Run after the build and its signing, before ISCC; the publish workflow does.
"""
import sys
from pathlib import Path

NAME = 'taskuary-files.txt'


def listed(build: Path) -> list:
    """Every file of the build, relative to it, '\\' separated, sorted - the list itself left out, and a name outside ASCII too: the
    installer reads the list as ANSI, and a name it misread would hold every update back (it is still installed, only not checked)."""
    return sorted(n for p in build.rglob('*') if p.is_file() and p.name != NAME
                  and (n := str(p.relative_to(build)).replace('/', '\\')).isascii())


def write(build: Path) -> Path:
    build = Path(build)
    names = listed(build)
    if not (build / 'Taskuary.exe').is_file(): raise SystemExit(f'{build} holds no Taskuary.exe - is it the one-folder build?')
    if not any(n.lower().startswith('_internal\\python3') and n.lower().endswith('.dll') for n in names):
        raise SystemExit(f'{build}\\_internal holds no python3*.dll - the build is incomplete')
    out = build / '_internal' / NAME
    out.write_text('\r\n'.join(names) + '\r\n', encoding='utf-8')
    return out


if __name__ == '__main__':
    if len(sys.argv) != 2: raise SystemExit(__doc__)
    print(f'{write(Path(sys.argv[1]))}: {len(listed(Path(sys.argv[1])))} files')
