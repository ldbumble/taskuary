"""A FROZEN COPY OF A HOME, to look at with the real app (taskuary/frozen.py) and never touch the original.

    python tools/frozen_copy.py [--src ~/.taskuary] [--out %TEMP%/tq-audit/home] [--no-files]

The database is copied with SQLite's backup API from the source opened read-only (`mode=ro`), so the live app goes on writing under it; its
attachments and artifacts are copied beside it, and every path in the copy that named the source home names the copy's instead. Then every
way out is taken from the copy: connectors' secrets and keys, the browser's saved sign-ins and their one-time tokens, an AI card's keys,
and settings that hold a key - so even a bug in a frozen run has nothing to reach an account with. Prints what it made as JSON."""
import argparse, json, os, re, shutil, sqlite3, sys, tempfile, time
from pathlib import Path

SECRET = re.compile(r'secret|token|passw|api_?key|apikey|auth|cookie|bearer|credential|refresh|private', re.I)
FILES = ('attachments', 'artifacts', 'scratch/outputs')      # ...the files a task's agent made are drawn from scratch/outputs
RECENT = {'scratch/outputs': 30}
BIG = 25e6                                                   # bytes: a file past this is a data extract, never what a page draws
DRAWN = re.compile(r'\.(png|jpe?g|gif|webp|svg|pdf|html?|md|txt|csv|json)$', re.I)    # ...and in an agent's outputs, only what a card draws
def _big(d, names):
    p = lambda n: os.path.join(d, n)
    return [n for n in names if n in ('.git', 'node_modules', '.venv') or os.path.isfile(p(n)) and (os.path.getsize(p(n)) > BIG or 'outputs' in d and not DRAWN.search(n))]                             # days: only the folders of tasks worked lately (the whole is gigabytes)


def scrub(o, sensitive=False):
    "A config with every value under a secret-looking key blanked, whatever its depth."
    if isinstance(o, dict): return {k: scrub(v, sensitive or bool(SECRET.search(str(k)))) for k, v in o.items()}
    if isinstance(o, list): return [scrub(v, sensitive) for v in o]
    return '' if sensitive and o is not None else o


def _json_cols(cx, table, key, col):
    for k, v in cx.execute(f'SELECT {key}, {col} FROM {table}').fetchall():
        try: d = json.loads(v or '{}')
        except ValueError: d = None
        cx.execute(f'UPDATE {table} SET {col}=? WHERE {key}=?', (json.dumps(scrub(d)) if d is not None else '', k))


def strip(cx) -> dict:
    "Every secret the copy holds, taken out; how many of each."
    has = lambda t: cx.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()
    n = {}
    if has('connector'):
        n['connectors'] = cx.execute("UPDATE connector SET Secret='', Active=0").rowcount; _json_cols(cx, 'connector', 'ConnectorId', 'ConfigJson')
    if has('agent'): n['agents'] = len(cx.execute('SELECT 1 FROM agent').fetchall()); _json_cols(cx, 'agent', 'AgentId', 'Config')
    for t in ('signin_vault', 'signin_token'):
        if has(t): n[t] = cx.execute(f'DELETE FROM {t}').rowcount
    if has('setting'):
        n['settings'] = cx.execute("UPDATE setting SET Value='' WHERE " + ' OR '.join(f"Name LIKE '%{w}%'" for w in
                                   ('secret', 'token', 'passw', 'apikey', 'api_key', 'cookie', 'credential', 'refresh'))).rowcount
    return n


def ordinary_tables(cx) -> list:
    "Tables a path can be rewritten in: never a virtual table or one of its shadow tables (an index's own pages)."
    rows = cx.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
    virtual = [n for n, s in rows if (s or '').upper().startswith('CREATE VIRTUAL')]
    return [n for n, _ in rows if n not in virtual and not any(n.startswith(v + '_') for v in virtual)]


def rehome(cx, src: Path, out: Path) -> int:
    "Every text that named the source home names the copy's: a file the page opens is the copy's file."
    forms = [(str(src).replace('\\', '\\\\'), str(out).replace('\\', '\\\\')), (str(src), str(out)), (src.as_posix(), out.as_posix())]
    n = 0
    for t in ordinary_tables(cx):
        for col in [r[1] for r in cx.execute(f'PRAGMA table_info("{t}")') if (r[2] or '').upper() in ('TEXT', '')]:
            for a, b in dict(forms).items():
                n += cx.execute(f'UPDATE "{t}" SET "{col}"=replace("{col}", ?, ?) WHERE instr("{col}", ?) > 0', (a, b, a)).rowcount
    return n


def copy(src: Path, out: Path, files=True, keep=False) -> dict:
    "`keep`: its secrets kept - a captured walk's copy (tools/real_walk.py), which signs in as he does and is deleted when it ends."
    src, out = src.resolve(), out.resolve()
    if out == src or src in out.parents or out in src.parents: raise SystemExit(f'the copy must be outside the source home: {out}')
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob('taskuary.db*'): f.unlink()
    live = sqlite3.connect(f'file:{(src / "taskuary.db").as_posix()}?mode=ro', uri=True)
    cx = sqlite3.connect(out / 'taskuary.db')
    try: live.backup(cx)
    finally: live.close()
    got = {'home': str(out), 'db_mb': round((out / 'taskuary.db').stat().st_size / 1e6)}
    # ...STRIPPED BEFORE ANY FILE IS COPIED: a folder a live agent held (WinError 5) stopped the copy after the database and before the strip,
    # and left a copy with every secret and connection live in it (the overnight audit, 2026-12-16)
    with cx: got['paths'], got['stripped'] = rehome(cx, src, out), ({} if keep else strip(cx))
    cx.close()
    if files:
        for d in FILES:
            if not (src / d).is_dir(): continue
            since = time.time() - RECENT[d] * 86400 if d in RECENT else 0
            for f in (src / d).iterdir():
                if f.stat().st_mtime < since: continue
                # ...and a file or folder that cannot be read (held open) is left out, said, never the end of the copy
                try:
                    if f.is_dir(): shutil.copytree(f, out / d / f.name, dirs_exist_ok=True, ignore=_big)
                    elif f.stat().st_size <= BIG: (out / d).mkdir(parents=True, exist_ok=True); shutil.copy2(f, out / d / f.name)
                except OSError as e: got.setdefault('skipped', []).append(f'{f}: {e}')
    return got


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--src', default=str(Path.home() / '.taskuary'))
    ap.add_argument('--out', default=str(Path(tempfile.gettempdir()) / 'tq-audit' / 'home'))
    ap.add_argument('--no-files', action='store_true')
    a = ap.parse_args()
    print(json.dumps(copy(Path(a.src), Path(a.out), not a.no_files)))
