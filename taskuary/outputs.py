"""The files an agent makes FOR the owner on a task - a spreadsheet, a PDF, a chart - and how the task page reaches them.

A chat's CLI works in Taskuary's scratch folder (llm._build_llm), and nothing told it where a finished file should go. A Codex
researcher saved a workbook under scratch/outputs/TQ-0017/ by its own habit, cited it with its own `:codex-file-citation{...}`
marker - printed raw in the chat - and, asked to send it, made up http://127.0.0.1:7787/outputs/TQ-0017/... : a route this server
never had. Session artifacts (session_artifacts.py) are only files Taskuary itself copied in under ~/.taskuary/artifacts, so a
file the agent wrote was on disk and unreachable from the page.

Now the folder is named: <home>/scratch/outputs/TQ-nnnn/ for task nnnn - the very one the agent picked - it is said in the brief
(brief), and GET /api/task-outputs/<tid>/<file> serves a file in THAT task's folder and nothing else (resolve)."""
import functools, json, mimetypes, os, re, shutil
from functools import lru_cache
from datetime import datetime
from pathlib import Path

from . import config
from .store import task_ref

MAX_FILES, MAX_DEPTH = 200, 4
ROWS, COLS, CELL, SHEETS, GRID = 200, 40, 300, 30, 2000         # what a preview carries: enough to recognise the sheet, never the whole book
TYPES = {'.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', '.xlsm': 'application/vnd.ms-excel.sheet.macroEnabled.12',
         '.csv': 'text/csv', '.tsv': 'text/tab-separated-values', '.md': 'text/markdown', '.txt': 'text/plain', '.json': 'application/json',
         '.log': 'text/plain', '.pdf': 'application/pdf', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
         '.gif': 'image/gif', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.html': 'text/html', '.htm': 'text/html',
         '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
         '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
         '.mp4': 'video/mp4', '.m4v': 'video/mp4', '.webm': 'video/webm', '.mov': 'video/quicktime',
         '.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.m4a': 'audio/mp4', '.ogg': 'audio/ogg'}
# how the page previews each kind; anything not here is Download only. A video or a sound PLAYS in place (Gabi, 2026-11-08: "we need to
# be able to play/interact/edit things taskuary generates right on screen" - an MP4 opened as its raw bytes)
PREVIEW = {'.xlsx': 'sheet', '.xlsm': 'sheet', '.csv': 'table', '.pdf': 'pdf', '.png': 'picture', '.jpg': 'picture', '.jpeg': 'picture',
           '.gif': 'picture', '.webp': 'picture', '.md': 'text', '.txt': 'text', '.json': 'text', '.log': 'text', '.tsv': 'text',
           '.svg': 'page', '.html': 'page', '.htm': 'page', '.docx': 'document', '.pptx': 'document',
           '.mp4': 'video', '.m4v': 'video', '.webm': 'video', '.mov': 'video', '.mp3': 'audio', '.wav': 'audio', '.m4a': 'audio', '.ogg': 'audio'}


def folder(tid: int) -> Path: return config.home() / 'scratch' / 'outputs' / task_ref(tid)
# ...AND A FOLDER TO WORK IN OF ITS OWN (walk 9, 2026-11-23: every general agent ran in the one shared scratch folder - a Glob for the file
# attached to its ask listed another task's deck, report and charts): its scratch work beside its outputs, never another task's
def work_folder(tid: int, *, create=True) -> Path:
    d = config.home() / 'scratch' / 'work' / task_ref(tid)
    if create: d.mkdir(parents=True, exist_ok=True)
    return d
def content_type(name: str) -> str: return TYPES.get(Path(name).suffix.lower()) or mimetypes.guess_type(name)[0] or 'application/octet-stream'


@lru_cache(maxsize=1)
def can_sheet() -> bool:
    """openpyxl ships in the desktop exe (deps.BUNDLE); a plain pip install may not have it - then a workbook is Download only. Asked once:
    a failed import is searched for again every time, and a task's read asked it per file (a tenth of an open, 2026-12-14)."""
    try: import openpyxl  # noqa: F401
    except ImportError: return False
    return True


def _base_ok(base: Path) -> bool:
    """The folder itself is ours too: a scratch/outputs that is a link to somewhere else serves nothing. Once per page read (readonce): a
    move's read of its task asked it for every file of every turn, a tenth of each Next on a long task (2026-12-14)."""
    from .readonce import kept
    return kept(('base_ok', str(base)), lambda: not any(q.is_symlink() for q in (base.parent, base))
                and base.resolve().is_relative_to((config.home() / 'scratch').resolve()))


_DRIVE = re.compile(r'^[A-Za-z]:|^[\\/]{2}')

# A FILE THE OWNER ATTACHES IN THE CHAT IS THE TASK'S (the owner, 2026-11-09): a PDF dropped in the box stayed under attachments/prompt/, and
# sign_form and the propose tools - which take a file in the task folder only - refused it, so the agent had to copy it over first
_STAMPED = re.compile(r'^\d{8}-\d{6}-[0-9a-f]{6}-')       # the upload's own prefix (server.prompt_file), not the owner's name for it
# ...AND ONLY WHAT HE UPLOADED IS HIS FILE (the attach stress round, 2026-11-18): any other path a request names - Taskuary's own config with
# its tokens - went to the agent as "read these files", and to an API brain as a picture; one already in the task's folder is his already
def take_in(tid: int, paths) -> list:
    "`paths` as files in task `tid`'s folder: each one this server saved under attachments/ copied in under its own name; one there already kept; no other."
    root, out = (config.home() / 'attachments').resolve(), []
    for raw in paths or []:
        try:
            p = Path(str(raw)).resolve()
            if not p.is_file(): continue
            if p.parent == folder(tid).resolve(): out.append(str(p)); continue
            if not p.is_relative_to(root): continue
            out.append(str(_copy_in(tid, p)))
        except (OSError, ValueError, StopIteration): continue
    return list(dict.fromkeys(out))


def _copy_in(tid: int, p: Path, name: str = '') -> Path:
    "`p` copied into task `tid`'s folder under its own name (an upload's stamp off; or `name`) - the same bytes there already are that copy, never a second"
    d = folder(tid); d.mkdir(parents=True, exist_ok=True)
    stem, ext = Path(Path(name).name or _STAMPED.sub('', p.name) or p.name).stem, p.suffix
    q = next(d / f'{stem}{f"-{i}" if i else ""}{ext}' for i in range(1000) if not (d / f'{stem}{f"-{i}" if i else ""}{ext}').exists()
             or (d / f'{stem}{f"-{i}" if i else ""}{ext}').read_bytes() == p.read_bytes())
    if not q.exists(): shutil.copyfile(p, q)
    return q


# A FILE ON A CARD IS TAKEN FROM WHEREVER ITS AGENT MAY READ (his live app, 2026-11-25: a Codex agent's picture sat in its work folder and in
# Codex's own generated_images, and a post card takes only the task's folder - where an agent saved a file decided whether it rode on the card).
# One road for every card that carries a file: the task's folder as before; else any file the read gate lets this task read (readgate.judge -
# never Taskuary's own data or a sign-in place), a bare name read against its work folder - copied into the task's folder, and that copy carried
def take(store, tid: int, raw):
    "The file `raw` names for a card on task `tid`, in its folder - copied there from where the agent may read it - or None."
    if f := named(tid, raw): return f
    from . import readgate
    raw = str(raw or '').strip().strip('"\'')
    try:
        # ...AND BY THE HANDLE ITS OWN TOOL GAVE IT (walk 23, 2026-11-25: draw_image answered only `shown:1`, propose refused that as "no picture
        # this task may read", and every post card went up without its picture): a file the agent showed or drew is its task's by that too
        if (m := re.fullmatch(r'shown:(\d+)', raw)) and (a := store.get_task_artifact(int(m[1]))) and a.get('TaskId') == int(tid) and a.get('Kind') == 'shown':
            return _copy_in(int(tid), Path(a['Path']), str(a.get('Name') or ''))
        p = at(store, tid, raw)
        if not raw or not p.is_file() or any(readgate.judge(store, tid, [str(p)])): return None
        return _copy_in(int(tid), p)
    except (OSError, ValueError, StopIteration): return None
# ...A NAME WITHOUT ITS FOLDER IS READ WHERE ITS AGENT WORKS, AND A FILE NOT TAKEN SAYS THE CAUSE THAT IS SO (the owner, 2026-12-09: "It says it
# can't do something but it can" - a guessed relative path was refused round after round in a wall's words, "no file this task may read", when
# nothing was there; its full path then went): one reader of the path (at) and one sayer of why not (not_taken), for every road that takes a file
def at(store, tid, raw) -> Path:
    "Where `raw` leads: as given where it is whole, else in the first of task `tid`'s folders that holds it - where its agent works, its work folder."
    q = Path(str(raw or '').strip().strip('"\'')).expanduser()
    if q.is_absolute(): from .sandbox import on_disk; return on_disk(q).resolve()
    from .general import workdir
    bases = [Path(workdir(store, int(tid))), work_folder(int(tid))]
    return next((b / q for b in bases if (b / q).exists()), bases[0] / q).resolve()
def not_taken(store, tid, raw) -> str:
    "Why take (or a folder's read) had nothing for `raw`, as it is: nothing is there, and where that was looked for - or the read gate's own reason."
    from . import readgate
    try: p = at(store, tid, raw)
    except (OSError, ValueError): return f'{raw} is no path that can be read - give the full path of a file'
    if not str(raw or '').strip() or not p.exists(): return f"there is no file at {p} - give the full path of the file as it was saved"
    held, never = readgate.judge(store, tid, [str(p)])
    return never or next((f"{h['what']} was not done - {h['why']}" for h in held), f'{p} is a folder, not a file')


def take_in_text(tid: int, text: str) -> str:
    "`text` with every file this server saved under attachments/ that it names copied into task `tid`'s folder and named there (take_in)."
    if not text: return text
    root = str((config.home() / 'attachments').resolve())
    return re.sub(re.escape(root) + r'[^\r\n]*', lambda m: (take_in(tid, [m.group(0)]) or [m.group(0)])[0], str(text), flags=re.I)


def take_in_ask(store, tid: int, actor: str) -> list:
    "The files of task `tid`'s ask (its Files field) taken into its folder (take_in) - kept as the task's, and returned."
    from .store import files_of
    was = files_of(store.get_task(tid))
    if (now := take_in(tid, was) if was else []) != was: store.update_task(tid, {'Files': now}, actor)
    return now


def resolve(tid: int, rel: str, base: Path = None):
    """The file `rel` names inside task `tid`'s outputs folder (or `base`, a turn's kept copies - turn_folder), or None. A name only: never
    absolute, never a drive or a share, no `..` or empty step, no `:` (an NTFS stream), no link anywhere on the way - and after resolving,
    still under the folder."""
    rel = str(rel or '')
    if not rel or '\x00' in rel or _DRIVE.match(rel) or rel[0] in '/\\': return None
    parts = rel.replace('\\', '/').split('/')
    if any(p in ('', '.', '..') or ':' in p for p in parts): return None
    base = base or folder(tid)
    try:
        if not _base_ok(base): return None
        p, cur = base.joinpath(*parts), base
        for part in parts:
            cur = cur / part
            if cur.is_symlink(): return None
        p = p.resolve()
        return p if p.is_relative_to(base.resolve()) and p.is_file() else None
    except (OSError, ValueError):
        return None



def named(tid: int, raw: str):
    "A file an agent names by its name in the folder or by its full path - resolve's rules either way, so a path out of the folder is None."
    raw = str(raw or '').strip().strip('"\'')
    if raw and (Path(raw).is_absolute() or _DRIVE.match(raw)):
        try: raw = Path(raw).resolve().relative_to(folder(tid).resolve()).as_posix()
        except (OSError, ValueError): return None
    return resolve(tid, raw)

def rel(tid: int, p: Path) -> str:
    "`p`'s name in the folder. Both sides resolved: a home given by its 8.3 short form (C:/Users/ABCDEF~1) resolves to the long one."
    return Path(p).resolve().relative_to(folder(tid).resolve()).as_posix()

# WHAT IT MADE IS READ WHERE IT IS (the owner, 2026-11-15: he asked for a query to review, the agent saved it as a file, and the chat held only
# "it is ready for you to review"): a file of a kind with no viewer of its own - a query, a script, a config - that is plain text reads as text.
# By its bytes, never its name: no list of extensions decides what can be read
def as_it_stands(read):
    """WHAT A FILE'S BYTES SAY IS READ ONCE PER FILE AS IT STANDS (its size and stamp in the key): a list a page polls, and a task opened again,
    never reads the same file twice (the real-data replay, 2026-12-09: every reopen of a task waited on a read of each picture and page shown in
    it) - its row is drawn from a stat alone; one written since is read again."""
    kept = lru_cache(maxsize=2048)(lambda p, size, mtime: read(p))
    @functools.wraps(read)
    def once(p):
        try: st = os.stat(p)
        except OSError: return read(p)
        return kept(str(p), st.st_size, st.st_mtime_ns)
    return once

@as_it_stands
def reads_as_text(p) -> bool:
    try:
        with open(p, 'rb') as f: head = f.read(4096)
    except OSError: return False
    if not head or b'\0' in head: return False
    try: head.decode('utf-8')
    except UnicodeDecodeError as e: return e.start >= len(head) - 3          # a character cut by the read, not bytes that are no text
    return True


# ONE ROAD TO A PREVIEW (the owner, 2026-11-16: "it should be the same code both in the agent and on the email"): a file an agent made and a
# file that came on a mail are told how they preview here, and read for it below - `name` where the file on disk carries a stamp, not its name
def preview_of(p: Path, name: str = ''):
    "How the page previews `p` - by its kind, else plain text by its bytes; None is Download only (a workbook too, on an install with no openpyxl)."
    how = PREVIEW.get(Path(name or p.name).suffix.lower()) or ('text' if reads_as_text(p) else None)
    return None if how == 'sheet' and not can_sheet() else how


# A PICTURE DRAWS AT ITS OWN SHAPE (the owner, 2026-11-18: "images should be able to render however the agent wants it or make sense to
# show"): the page reserves its real width and height before it loads, so nothing jumps - read here off the file's header, no imaging library
@as_it_stands
def pixels(p) -> list | None:
    """[width, height] of a PNG, GIF, JPEG, WebP or BMP picture, or of an MP4, MOV or WebM video, read off its header - None for anything else
    or a header it cannot read. A VIDEO TOO (the owner, 2026-11-23: an upright clip stood in a 16:9 frame the chat's whole width): its shape
    reserves its room as a picture's does (taskOutputs.mediaFit)."""
    import struct
    try:
        with open(p, 'rb') as f:
            b = f.read(64 * 1024)
            if b[4:8] in (b'ftyp', b'moov', b'mdat', b'wide', b'free'): return _track(f)
        if b[:4] == b'\x1aE\xdf\xa3':                     # ...a WebM: its first video track's PixelWidth (B0) and PixelHeight (BA)
            m = re.search(rb'\xb0([\x81\x82])', b)
            if not m: return None
            n = m[1][0] - 0x80; w = int.from_bytes(b[m.end():m.end() + n], 'big')
            m = re.compile(rb'\xba([\x81\x82])').search(b, m.end() + n)
            h = int.from_bytes(b[m.end():m.end() + m[1][0] - 0x80], 'big') if m else 0
        elif b[:8] == b'\x89PNG\r\n\x1a\n': w, h = struct.unpack('>II', b[16:24])
        elif b[:6] in (b'GIF87a', b'GIF89a'): w, h = struct.unpack('<HH', b[6:10])
        elif b[:2] == b'BM': w, h = struct.unpack('<ii', b[18:26]); h = abs(h)
        elif b[:4] == b'RIFF' and b[8:12] == b'WEBP':
            k = b[12:16]
            if k == b'VP8X': w, h = 1 + int.from_bytes(b[24:27], 'little'), 1 + int.from_bytes(b[27:30], 'little')
            elif k == b'VP8L': v = int.from_bytes(b[21:25], 'little'); w, h = 1 + (v & 0x3FFF), 1 + ((v >> 14) & 0x3FFF)
            else: w, h = (x & 0x3FFF for x in struct.unpack('<HH', b[26:30]))
        elif b[:2] == b'\xff\xd8':
            i = 2
            while i + 9 < len(b):
                if b[i] != 0xFF: i += 1; continue
                m, n = b[i + 1], int.from_bytes(b[i + 2:i + 4], 'big')
                if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC): h, w = struct.unpack('>HH', b[i + 5:i + 9]); break
                i += 2 + n
            else: return None
        else: return None
        return [int(w), int(h)] if w > 0 and h > 0 else None
    except (OSError, struct.error, ValueError): return None


def _track(f) -> list | None:
    "[width, height] of an MP4/MOV's first video track, off its track header (tkhd), turned as its matrix turns it (a phone's upright clip)."
    import struct
    def boxes(at, end):
        while at + 8 <= end:
            f.seek(at); n, k = struct.unpack('>I4s', f.read(8)); h = 8
            if n == 1: n, h = struct.unpack('>Q', f.read(8))[0], 16
            elif n == 0: n = end - at
            if n < h: return
            yield k, at + h, at + n
            at += n
    for k, a, z in boxes(0, f.seek(0, 2)):
        if k != b'moov': continue
        for t in (x for x in boxes(a, z) if x[0] == b'trak'):
            for k3, a3, _ in boxes(t[1], t[2]):
                if k3 != b'tkhd': continue
                f.seek(a3); v = f.read(1)[0]; f.seek(a3 + 4 + (32 if v == 1 else 20) + 16)
                m = struct.unpack('>9i', f.read(36)); w, h = (x >> 16 for x in struct.unpack('>II', f.read(8)))
                if w > 0 and h > 0: return [int(h), int(w)] if m[0] == 0 and m[1] != 0 else [int(w), int(h)]
    return None


# A TABLE OR A PAGE OF WORDS AT ITS OWN HEIGHT (round 36: a 4-row CSV stood in the turn's fixed 360px file body, 221px of it blank): the page
# reserves its lines' room before it loads (taskOutputs.linesFit). Counted off the file's first 64 KB - its box is capped far below that
# ...A WORKBOOK TOO (a recorded walk, 2026-12-07: a 4-row sheet stood in that fixed body, the rest of it blank): the rows its preview draws
LINES_READ = 64 * 1024
@as_it_stands
def lines(p) -> int | None:
    """How many lines the preview of `p` draws, counted in its first 64 KB: a CSV's or a markdown file's lines, a workbook's first sheet's rows
    (and its row of tabs, where it has several sheets) - None for any other kind, or one that cannot be read."""
    name = Path(p).name
    if PREVIEW.get(Path(name).suffix.lower()) == 'sheet': return _sheet_lines(p)
    if not re.search(r'csv|markdown', content_type(name)): return None
    try:
        with open(p, 'rb') as f: b = f.read(LINES_READ)
    except OSError: return None
    return b.count(b'\n') + (1 if b and not b.endswith(b'\n') else 0)

def _sheet_lines(p) -> int | None:
    "...a workbook's, off the head of its first sheet's own XML - no book is loaded: the last row it names, capped as its preview is (ROWS)."
    import zipfile
    tags = lambda b, tag: [dict(re.findall(rb'([\w:]+)="([^"]*)"', t)) for t in re.findall(rb'<' + tag + rb'\b[^>]*>', b)]
    try:
        with zipfile.ZipFile(p) as z:
            head = lambda n: z.open(n).read(LINES_READ)
            sheets = [s[b'r:id'] for s in tags(head('xl/workbook.xml'), b'sheet')]
            at = next(r[b'Target'] for r in tags(head('xl/_rels/workbook.xml.rels'), b'Relationship') if r[b'Id'] == sheets[0]).decode()
            rows = tags(head(at.lstrip('/') if at.startswith('/') else f'xl/{at}'), b'row')
        n = max(len(rows), int(rows[-1].get(b'r', 0))) if rows else 1          # ...an empty sheet says so in one line
        return min(n, ROWS) + (len(sheets) > 1)
    except (OSError, KeyError, IndexError, ValueError, StopIteration, zipfile.BadZipFile): return None


# ...AND A SHORT TEXT FILE CARRIES ITS WORDS (a recorded walk, 2026-12-06: a two-line post shown as a file stood 291 px tall while its words
# were fetched, then 111 - a card keeps the size it was first drawn at): the page draws it whole at once, with nothing to wait for
TEXT_INLINE = 8 * 1024
def words(p, kind: str, size: int, how: str = '') -> str | None:
    """The words of text file `p` where it is short (TEXT_INLINE) and reads as UTF-8 - None for any other. A query or a script too (`how`: it previews
    as text, PublishedPages.isText): a two-line .sql stood 354 px while it was fetched, then 329."""
    return _words(p) if (kind.startswith('text/plain') or how == 'text' and 'markdown' not in kind) and size <= TEXT_INLINE else None

@as_it_stands
def _words(p) -> str | None:
    try: return Path(p).read_bytes().decode('utf-8')
    except (OSError, ValueError): return None


def _named(tid: int, rel: str, size: int, mtime: float) -> dict:
    """One file by its name and its stat alone, never opened (`light`): what a list of a task's files needs. A folder of a few hundred was a
    17.6 s Next (2026-12-23): each one opened to see how it would preview, for a chat that draws two of them."""
    from urllib.parse import quote
    name = rel.rsplit('/', 1)[-1]; how = PREVIEW.get(Path(name).suffix.lower()); shut = how == 'sheet' and not can_sheet()
    return {'id': f'output:{rel}', 'name': name, 'path': rel, 'kind': 'output', 'content_type': content_type(name), 'size': size, 'light': True,
            'at': datetime.fromtimestamp(mtime).strftime('%Y-%m-%d %H:%M:%S'), 'preview': None if shut else how,
            'url': f'/api/task-outputs/{int(tid)}/{quote(rel)}',
            **({'note': 'No preview on this install - Download opens it in your spreadsheet app.'} if shut else {})}


def row(tid: int, p: Path, rel: str) -> dict:
    "One file as the page draws it, its bytes read for how - the same shape as a shown page (page_row), so one list draws both."
    st = p.stat(); r = _named(tid, rel, st.st_size, st.st_mtime); r.pop('light')
    kind, how = r['content_type'], preview_of(p)
    return {**r, 'preview': how,
            **({'dims': d} if kind.startswith(('image/', 'video/')) and (d := pixels(p)) else {}),
            **({'lines': n} if (n := lines(p)) is not None else {}),
            **({'text': t} if (t := words(p, kind, st.st_size, how)) is not None else {})}


# EACH TURN KEEPS THE FILE AS IT MADE IT (the owner, 2026-11-07: "same file with revisions"): an agent improves one file in place,
# so a turn that named it drew the NEWEST version - turn 1's words about three tools over the four-tool table a later turn wrote. The turn that
# writes a file keeps its version: a copy when it is small, else only its name and stamp, read as "changed later" once a newer turn writes it.
# The newest turn and the file itself are the latest; the copies live beside the outputs folder, never in it (listing, deliverables)
TURN_COPY_MAX = 5_000_000
def turns_folder(tid: int) -> Path: return config.home() / 'scratch' / 'output-turns' / task_ref(tid)
def turn_folder(tid: int, turn: int) -> Path: return turns_folder(tid) / str(int(turn))


def _same(a, b) -> bool:
    "Do the two files say the same - compared once per pair as they stand (their sizes and stamps in the key), never again on a reopen."
    try: return bool(a and b) and _same_as_they_stand(str(a), *_stamp(a), str(b), *_stamp(b))
    except OSError: return False
def _stamp(p): st = os.stat(p); return st.st_size, st.st_mtime_ns
@lru_cache(maxsize=2048)
def _same_as_they_stand(a, sa, ta, b, sb, tb) -> bool:
    import filecmp
    return sa == sb and filecmp.cmp(a, b, shallow=False)


def _hash(p) -> str:
    import hashlib
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def keep_turn(store, tid: int, turn: int, since: float) -> list:
    """The files turn `turn` (its answer's CommentId) wrote, kept as it left them: [{path, size, mtime, kept}], and ONE ROW EACH (task_file) -
    the stored fact of which turn made a file, read by every surface (turns_made). A file is the turn's where WHAT IT SAYS differs from what
    the last turn to write it left (its row's Hash) - never by when it was last touched: touched later, or WRITTEN BACK AS IT WAS (the walk,
    2026-11-18: an agent saved its posts file again each turn, word for word, and the chat drew the whole file under every answer), it stays
    its turn's. One no turn ever recorded is this turn's only if written since its start (`since`)."""
    got, was = [], {k['path']: (t, k) for t, ks in turns_made(store, tid) if t != int(turn) for k in ks}
    for r in listing(tid):
        if not (p := resolve(tid, r['path'])): continue
        st, (t, k) = p.stat(), was.get(r['path'], (None, None))
        if k and (k['size'], k['mtime']) == (st.st_size, st.st_mtime): continue
        if not k and st.st_mtime < since: continue
        h = _hash(p)
        # ...an older build's record carries no Hash: its kept copy says whether the file changed
        if k and (k['hash'] == h if k.get('hash') else _same(resolve(tid, r['path'], turn_folder(tid, t)) if k.get('kept') else None, p)):
            store._exec('UPDATE task_file SET Size=?, Mtime=?, Hash=? WHERE TaskId=? AND Path=? AND Turn=?', (st.st_size, st.st_mtime, h, int(tid), r['path'], t))
            continue
        kept = st.st_size <= TURN_COPY_MAX
        if kept:
            (dest := turn_folder(tid, turn).joinpath(*r['path'].split('/'))).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
        store._exec('INSERT OR REPLACE INTO task_file (TaskId, Path, Turn, Size, Mtime, Hash, Kept) VALUES (?,?,?,?,?,?,?)',
                    (int(tid), r['path'], int(turn), st.st_size, st.st_mtime, h, int(kept)))
        got.append({'path': r['path'], 'size': st.st_size, 'mtime': st.st_mtime, 'kept': kept})
    return got


# A FILE A CARD CARRIES IS DRAWN ON THAT CARD ONLY (the owner, 2026-11-10: "it should have drafted email not show me the file and the privew of
# the file. don't need preview need the email acion card"): the file the agent attached to its reply stood under its answer as a preview card
# of its own, read there as the thing it made. `show` still draws what the agent chose to show (agenttools.show_files) - never a card's file
# ...AND A POST'S PICTURE (the owner's live task, 2026-11-24: the comparison image stood under the answer as a file of its own) - on its card once
def on_cards(store, tid: int) -> set:
    "The names of the files a draft or card of task `tid` carries (its delivery envelope's attachments, an act's picture)."
    out = set()
    for r in store._rows("SELECT Kind, Deliver, DraftText FROM review WHERE TaskId=? AND (IFNULL(Deliver,'')<>'' OR Kind='action')", (int(tid),)):
        try: d = json.loads(r['Deliver'] or '{}') or {}
        except (TypeError, ValueError): d = {}
        out |= {str(a['name']) for a in (d.get('attachments') or []) if isinstance(a, dict) and a.get('name')} if isinstance(d, dict) else set()
        try: p = json.loads(r['DraftText'] or '{}') if r['Kind'] == 'action' else {}
        except (TypeError, ValueError): p = {}
        if isinstance(p, dict) and isinstance(p.get('image'), str) and p['image'].strip(): out.add(Path(p['image']).name)
    return out


# ...NOR A FILE HE SENT (the attach stress round, 2026-11-18): what he attaches is copied in here (take_in), and his picture stood under the answer
# of the turn at work when he sent it, as the thing it made - until an agent writes it again, it is his
def sent(store, tid: int) -> set:
    "The files of task `tid`'s folder that a line of his sent, as he sent them: {path in the folder}. One written since is the agent's."
    from . import general
    from .conversation import ep
    base, out = folder(tid).resolve(), set()
    for c in store.list_comments(int(tid), internal=True):
        if c.get('ActorType') not in (general.WAITING_TYPE, general.UNSENT_TYPE, general.USER_TYPE) or general.is_brief(c): continue
        for f in general.his_line(c)['files']:
            try:
                p = Path(f).resolve()
                if p.is_relative_to(base) and p.is_file() and p.stat().st_mtime <= ep(c['CreatedAt']) + 2: out.add(p.relative_to(base).as_posix())
            except (OSError, ValueError): continue
    return out


def turns_made(store, tid: int) -> list:
    "[(turn, [{path, size, mtime, hash, kept}])], oldest turn first, off the task's task_file rows - [] for a task no turn wrote a file for."
    out = {}
    for r in store._rows('SELECT * FROM task_file WHERE TaskId=? ORDER BY Turn, Path', (int(tid),)) or _from_before(store, tid):
        out.setdefault(r['Turn'], []).append({'path': r['Path'], 'size': r['Size'], 'mtime': r['Mtime'], 'hash': r['Hash'], 'kept': bool(r['Kept'])})
    return list(out.items())
def _from_before(store, tid: int) -> list:
    "An older build kept each turn's files in a <turn>.json beside its copies: read once into the task's rows, and the files gone."
    base = turns_folder(tid)
    try: fs = sorted((f for f in base.glob('*.json') if f.stem.isdigit()), key=lambda f: int(f.stem)) if base.is_dir() else []
    except OSError: return []
    for f in fs:
        try: ks = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError): ks = []
        for k in ks if isinstance(ks, list) else []:
            store._exec('INSERT OR IGNORE INTO task_file (TaskId, Path, Turn, Size, Mtime, Kept) VALUES (?,?,?,?,?,?)',
                        (int(tid), k['path'], int(f.stem), k.get('size'), k.get('mtime'), int(bool(k.get('kept')))))
        f.unlink(missing_ok=True)
    return store._rows('SELECT * FROM task_file WHERE TaskId=? ORDER BY Turn, Path', (int(tid),)) if fs else []


def made_by(store, tid: int) -> dict:
    "Each file's newest turn that wrote it: {path: 'comment-<id>'} - the turn the file as it is now belongs to."
    return {k['path']: f'comment-{turn}' for turn, made in turns_made(store, tid) for k in made}


def shown_paths(store, tid: int) -> set:
    """The files of its folder task `tid`'s chat draws: each path a `show` handed over (agenttools.FILES_MARK, as viewSpec.filesOf reads it)."""
    from .agenttools import FILES_MARK
    out = set()
    for r in store._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Kind='step' AND instr(Body, ?)>0", (int(tid), FILES_MARK)):
        try: rows = json.JSONDecoder(strict=False).raw_decode(str(json.loads(r['Body']).get('output') or '').partition(FILES_MARK)[2].replace(' ⏎ ', '\n').lstrip())[0]
        except (ValueError, AttributeError): continue
        out |= {x['path'] for x in rows if isinstance(x, dict) and x.get('kind') == 'output' and isinstance(x.get('path'), str)} if isinstance(rows, list) else set()
    return out


def turn_versions(store, tid: int, shown=()) -> list:
    """Each turn's own version of a file a LATER turn changed, as `row` draws it, `turn` its answer ('comment-<id>'): its copy (`url` with
    ?turn=; opened only where its chat draws it, `shown`), else - too big to copy - the file as it is now, marked `later`. A file no turn changed since is its turn's version: no row."""
    from urllib.parse import quote
    made_ = turns_made(store, tid)
    if not made_: return []
    # ...OFF THE FOLDER'S ONE LISTING (the owner's live app, 2026-12-09: a reopen resolved every file's path twice for every turn and compared each
    # kept copy whole, 5-24 s): a file listing found is resolve's answer already (a walk that never follows a link), so it is a stat; a turn's
    # copy is looked for only where the file changed since that turn, and each comparison is kept while both files stand as they are (_same)
    now, out, base = {r['path']: r for r in listing(tid)}, [], folder(tid)
    for turn, made in made_:
        for k in made:
            cur = now.get(k['path']); p = base.joinpath(*k['path'].split('/')) if cur else None
            try: st = p.stat() if p else None
            except OSError: st = p = None
            if st and (st.st_mtime, st.st_size) == (k['mtime'], k['size']): continue
            c = resolve(tid, k['path'], turn_folder(tid, turn)) if k.get('kept') else None
            # ...nor one written back since as it was (keep_turn): the file as it is now IS this turn's
            if cur and p and _same(c, p): continue
            mine = {'id': f"output:{k['path']}@{turn}", 'turn': f'comment-{turn}', 'by': f'comment-{turn}'}
            if c:
                sz, ns = _stamp(c)
                out.append({**(_row(tid, str(c), k['path'], sz, ns) if k['path'] in shown else _named(tid, k['path'], sz, ns / 1e9)), **mine, 'url': f"/api/task-outputs/{int(tid)}/{quote(k['path'])}?turn={turn}"})
            elif cur: out.append({**cur, **mine, 'later': True, 'note': 'Changed later - this opens its newest version.'})
    return out


def his(store, tid: int) -> set:
    """The files in task `tid`'s folder the owner attached, as he attached them: what a line of his sent (sent), and what the task's own
    ask names (New's, the task's Files field) - one written since is the agent's."""
    from .conversation import ep
    from .store import files_of
    t, out = store.get_task(tid) or {}, sent(store, tid)
    for f in files_of(t):
        try:
            q = folder(tid) / rel(tid, Path(f))
            if q.is_file() and q.stat().st_mtime <= ep(t.get('CreatedAt')) + 2: out.add(rel(tid, Path(f)))
        except (OSError, ValueError): continue
    return out


def made(store, tid: int, shown=()) -> list:
    """listing(tid) without what the owner attached (his) - unless a turn wrote it since (made_by): the files the work made. Those its chat
    draws (`shown`) are read for how they draw - their shape, their lines, a short one's words - so each has its room from its first frame."""
    mine, wrote, base = his(store, tid), made_by(store, tid), folder(tid)
    def drawn(r):
        try: p = base.joinpath(*r['path'].split('/')); return _row(tid, str(p), r['path'], *_stamp(p))
        except OSError: return r
    return [drawn(r) if r['path'] in shown else r for r in listing(tid) if r['path'] not in mine or r['path'] in wrote]


def listing(tid: int) -> list:
    """Every file in the task's outputs folder, newest first. Lock files and hidden files are not outputs; links are never followed. Walked once
    for a whole page read (readonce: a chat's read walked it twice a poll), and no file opened: each row is its name and its stat (_named)."""
    from .readonce import kept
    return kept(('outputs', int(tid)), lambda: _listing(tid))
def _listing(tid: int) -> list:
    base = folder(tid)
    try:
        if not base.is_dir() or not _base_ok(base): return []
    except (OSError, ValueError): return []
    # ...ONE DIRECTORY READ A FOLDER, NO PATH RESOLVED A FILE (the owner's live app, 2026-12-05: a pull request's clone in its task's folder, and
    # every read of the task - its open 15.5 s - resolved each file's whole path again, ~2 ms a file on Windows). A walk that never steps into a
    # link or a junction (a reparse point) and starts in a folder that is ours (_base_ok) only finds files that are in it: resolve's answer
    out, stack = [], [(str(base), '', 0)]
    while stack and len(out) < MAX_FILES:
        d, pre, depth = stack.pop()
        try:
            with os.scandir(d) as it: kids = sorted(it, key=lambda e: os.path.normcase(e.name))
        except OSError: continue
        for e in kids:
            try:
                if e.name.startswith(('.', '~$')) or ':' in e.name or e.is_symlink() or _reparse(e): continue
                rel = pre + e.name
                if e.is_dir(follow_symlinks=False):
                    if depth < MAX_DEPTH: stack.append((e.path, rel + '/', depth + 1))
                elif e.is_file(follow_symlinks=False):
                    st = e.stat(follow_symlinks=False); out.append((st.st_mtime, _named(tid, rel, st.st_size, st.st_mtime)))
            except OSError: continue
    return [r for _, r in sorted(out, key=lambda x: -x[0])][:MAX_FILES]
# ...A FILE'S ROW IS DRAWN ONCE AS IT STANDS (his profile, 2026-12-09: every poll of a chat drew every file's row again, four stats each): its size
# and stamp in the key, so one written since is drawn again
@lru_cache(maxsize=4096)
def _row(tid: int, path: str, rel: str, size: int, mtime_ns: int) -> dict: return row(tid, Path(path), rel)
def _reparse(e) -> bool: return bool(getattr(e.stat(follow_symlinks=False), 'st_file_attributes', 0) & 0x400)   # a junction: is_symlink misses it


# ONE OF EACH THING IT MADE (the owner, 2026-10-28: "it looks like it created a million attachments. Agents should not create lists of
# lists of attachments unless specifically asked"). A workbook saved as v1..v9 listed nine rows, with the helper script and its log
# between them. A FAMILY is one name with its version marks taken off (v2, _final, (1), a timestamp); only its newest is the deliverable,
# the rest are its earlier versions, kept and reachable behind it.
# ...AND NOTHING AN AGENT MADE IS HIDDEN (the owner, 2026-11-15, of a query saved as a file and folded away as the agent's own scratch: "this has
# nothing to do with sql, anything an agent creates should not be hidden of course"): no list of extensions, folder names or file names
# says what he may see - a helper script stands in the list with the workbook it built. taskOutputs.deliverables is the same rule for
# the page: keep the two alike.
_VER = re.compile(r'(?:[ _.-]+(?:v|ver|version|rev)[ _.-]?\d+|[ _.-]+(?:final|draft|copy|old|new|latest|updated|edited|revised)'
                  r'|[ _.-]*\(\d+\)|[ _.-]+\d{8}(?:[ _T-]?\d{4,6})?|[ _.-]+\d{4}-\d\d-\d\d(?:[ _T-]?\d\d[-.]?\d\d(?:[-.]?\d\d)?)?)+$', re.I)


def family(name: str) -> str:
    "A file's name without its version marks: 'Vendor pricing v9.xlsx', 'vendor pricing (2).xlsx' and 'vendor_pricing_final.xlsx' are one."
    p = Path(str(name or '').replace('\\', '/').rsplit('/', 1)[-1].lower())
    stem = _VER.sub('', p.stem).strip(' _.-') or p.stem
    return re.sub(r'[ _.-]+', ' ', stem) + p.suffix


def deliverables(rows: list) -> list:
    "Each family once - its newest row, the older ones on it as `earlier` - newest first. Every file is in it: none is left out for its kind."
    made, by = [], {}
    for r in sorted(rows or [], key=lambda r: str(r.get('at') or r.get('created_at') or ''), reverse=True):
        k = family(r.get('name') or r.get('path'))
        if k in by: by[k].setdefault('earlier', []).append(r)
        else: by[k] = dict(r); made.append(by[k])
    return made



def task_files(store, tid: int, agent: bool = False) -> list:
    """WHICH FILES A TASK HAS, one list for every surface: what CAME with it - its messages' attachments, once each, in message order,
    `attachment` the id the agent and a Send name it by - then what its agent MADE (deliverables, newest first). The phone's Send files
    read the outputs folder alone and never offered the contract the task came with; the agent's turn read the attachments alone.
    `chrome`: a picture inline in a mail - a signature's logo, which the page draws as chrome (Attachments.jsx), not a file sent. `agent`: as
    its agent is handed them - a message withheld from it until he trusts its sender brings none of its files (origin.heard)."""
    from . import mailfiles, origin
    came, seen, ms = [], set(), (store.task_detail(int(tid)) or {}).get('messages') or []
    for m in (origin.heard(store, tid, ms) if agent else ms):
        for a in store.list_attachments(m['MessageId']) or []:
            k = str(a.get('Path') or '').strip() or f"attachment:{a.get('AttachmentId')}"
            if k in seen: continue
            seen.add(k)
            came.append({'id': f"attachment:{a['AttachmentId']}", 'name': a.get('Name') or 'a file', 'path': a.get('Path') or '', 'kind': 'attachment',
                         'attachment': a['AttachmentId'], 'size': a.get('Size') or 0, 'saved': bool(a.get('Path')),
                         'chrome': mailfiles.chrome(a, m)})
    try: made = deliverables(listing(int(tid)))
    except Exception: made = []
    return came + made

# WHERE IS THE EXCEL THE AGENT MADE (the owner, 2026-10-28: "if I ask the chat assistant to pull up the Excel created by the agent on the
# task about X, could it find the link to it? It should be able to"). Every task's outputs folder and the pages its agents showed or
# published, matched by the task's words and the file's own name - the model passes the words and the kind; nothing reads the sentence.
_SHEET = ('.xlsx', '.xlsm', '.xls', '.csv', '.tsv')
KINDS = {'xlsx': _SHEET, 'sheet': _SHEET, 'spreadsheet': _SHEET, 'workbook': _SHEET, 'excel': _SHEET, 'csv': ('.csv', '.tsv'),
         'pdf': ('.pdf',), 'doc': ('.docx', '.doc', '.md', '.txt', '.rtf'), 'document': ('.docx', '.doc', '.md', '.txt', '.rtf', '.pdf'),
         'docx': ('.docx', '.doc'), 'word': ('.docx', '.doc'), 'deck': ('.pptx', '.ppt'), 'pptx': ('.pptx', '.ppt'), 'slides': ('.pptx', '.ppt'),
         'picture': ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg'), 'chart': ('.png', '.jpg', '.jpeg', '.svg', '.html'),
         'page': ('.html', '.htm', '.md'), 'text': ('.md', '.txt')}


def exts_of(kind: str) -> tuple:
    "The extensions a `kind` means: a name in KINDS or an extension itself ('xlsx', '.pdf'); none means any file."
    k = str(kind or '').strip().lower().lstrip('.')
    return KINDS.get(k) or KINDS.get(k.rstrip('s')) or ((f'.{k}',) if re.fullmatch(r'[a-z0-9]{1,5}', k) else ())


def _tids() -> list:
    base = config.home() / 'scratch' / 'outputs'
    try: return sorted({int(m.group(1)) for d in base.iterdir() if d.is_dir() and (m := re.fullmatch(r'TQ-0*(\d+)', d.name))}, reverse=True)
    except OSError: return []


def _confined(raw):
    from .session_artifacts import confined
    return confined(raw)


def page_row(a: dict) -> dict:
    "A task's artifact as the page draws it - a page an agent showed or published among them - here, so a look-up never imports the server."
    return {'id': a['ArtifactId'], 'name': a.get('Name') or 'session artifact.md',
            'content_type': a.get('ContentType') or 'text/markdown', 'size': a.get('Size') or 0,
            **({'dims': d} if str(a.get('ContentType') or '').startswith(('image/', 'video/')) and (f := _confined(a.get('Path'))) and (d := pixels(f)) else {}),
            **({'lines': n} if re.search(r'csv|markdown', str(a.get('ContentType') or '')) and (f := _confined(a.get('Path'))) and (n := lines(f)) is not None else {}),
            'kind': a.get('Kind') or 'session', 'created_by': a.get('CreatedBy') or '', 'created_at': a.get('CreatedAt'),
            'url': f"/api/task-artifacts/{a['ArtifactId']}" if a.get('Path') else None,
            # a page a Claude session published: its claude.ai link (claude_artifacts); `url` is the local copy
            **({'external_url': a['Url'], 'version': a.get('Version') or ''} if a.get('Url') else {})}

def find(store, query: str = '', kind: str = '', tid: int = None, limit: int = 8) -> list:
    """The files agents made, best match first: [{tid, title, name, url, at, earlier, ...}] - each family once (deliverables), whatever
    its kind. `query` is matched against the task's title and summary and the file's own name by MEANING (embeddings, textsim) -
    a count of shared word stems decided it once (the owner, 2026-10-28) - or, with no embedder, found there whole; `kind` narrows
    by what it is. Newest first when nothing is asked about."""
    from . import textsim
    want, q = exts_of(kind), ' '.join(str(query or '').split())
    ids, pages = [int(tid)] if tid else _tids(), {}
    try:
        for a in store._rows("SELECT * FROM task_artifact WHERE Kind IN ('shown','claude_artifact')" + (' AND TaskId=?' if tid else ''),
                             (int(tid),) if tid else ()):
            pages.setdefault(int(a['TaskId']), []).append(page_row(a))
    except Exception: pass
    hits = []
    for t in dict.fromkeys(ids + ([] if tid else sorted(pages, reverse=True))):
        task = store.get_task(t)
        if not task: continue
        made = deliverables(listing(t) + pages.get(t, []))
        about = f"{task.get('Title') or ''} {task.get('Summary') or ''}"
        for r in made:
            if want and Path(str(r.get('name') or '')).suffix.lower() not in want: continue
            text = f"{re.sub(r'[_.-]+', ' ', str(r.get('name') or ''))} - {about}"
            hits.append((f"file:{t}:{r.get('name')}", text, str(r.get('at') or r.get('created_at') or ''), {'tid': t, 'title': task.get('Title') or '', **r}))
    if not q: return [h[3] for h in sorted(hits, key=lambda h: h[2], reverse=True)][:limit]
    near = textsim.rank(store, q, [(k, text) for k, text, *_ in hits])
    by = {h[0]: h for h in hits}
    if near is not None: return [by[k][3] for k, _ in near][:limit]
    return [h[3] for h in sorted(hits, key=lambda h: h[2], reverse=True) if q.lower() in ' '.join(h[1].split()).lower()][:limit]


def _cell(v) -> str:
    if v is None: return ''
    s = v.isoformat(sep=' ') if hasattr(v, 'isoformat') else str(v)
    return s if len(s) <= CELL else s[:CELL - 1] + '…'


# ...a reference may name its sheet (Data!$B$2, 'Q4 data'!B2): a summary sheet sums the data sheet beside it (walk 38: =SUMIF(Data!...) previewed)
_SHEET_OF = r"(?:('[^']+'|[A-Za-z_][\w.]*)!)?"
_REF = re.compile(rf"(?<![\w!'.]){_SHEET_OF}\$?([A-Z]{{1,3}})\$?(\d+)(?![\w(!])")
_RANGE = re.compile(rf"(?<![\w!'.]){_SHEET_OF}\$?([A-Z]{{1,3}})\$?(\d+):\$?([A-Z]{{1,3}})\$?(\d+)")
_OPS = {'=': lambda a, b: a == b, '<>': lambda a, b: a != b, '<': lambda a, b: a < b, '>': lambda a, b: a > b, '<=': lambda a, b: a <= b, '>=': lambda a, b: a >= b}
def _meets(v, crit) -> bool:
    "Does cell value `v` meet a SUMIF criterion - a number, a word (any case), or either after an operator ('>100', '<>Rye')."
    op, x = (m[1] or '=', m[2]) if isinstance(crit, str) and (m := re.fullmatch(r'\s*(<=|>=|<>|<|>|=)?(.*)', crit, re.S)) else ('=', crit)
    try: x = float(x)
    except (TypeError, ValueError): return op in ('=', '<>') and _OPS[op](str(v).strip().lower(), str(x).strip().lower())
    return isinstance(v, (int, float)) and not isinstance(v, bool) and _OPS[op](v, x)
def _sumif(rng, crit, total=None): return sum(_flat([t for r, t in zip(rng, rng if total is None else total) if _meets(r, crit)]))
_FNS = {'SUM': lambda *a: sum(_flat(a)), 'AVERAGE': lambda *a: (lambda v: sum(v) / len(v))(_flat(a)), 'MIN': lambda *a: min(_flat(a)),
        'MAX': lambda *a: max(_flat(a)), 'COUNT': lambda *a: len(_flat(a)), 'ROUND': lambda x, n=0: round(x, int(n)), 'ABS': abs, 'SUMIF': _sumif}
def _flat(a): return [x for v in a for x in (v if isinstance(v, list) else [v]) if isinstance(x, (int, float)) and not isinstance(x, bool)]
def _col(c: str) -> int: return functools.reduce(lambda n, ch: n * 26 + ord(ch) - 64, c, 0)


class Book(dict):
    "A workbook's cells as written, formulas kept, {sheet: {(row, col): value}} - each sheet read up to GRID rows the first time it is named."
    def __init__(self, wb): super().__init__(); self.wb = wb
    def __missing__(self, k):
        if k not in self.wb.sheetnames: return None
        g = self[k] = {(i + 1, j + 1): v for i, r in enumerate(self.wb[k].iter_rows(max_row=GRID, values_only=True)) for j, v in enumerate(r) if v is not None}
        return g


# ...EACH CELL WORKED OUT ONCE A PREVIEW, AND NONE PAST WHAT WAS READ (walk 35: a workbook's preview never came, and every request of the page
# crawled for a minute beside it): a formula's cells were worked out again for every formula naming them - a running total's chain, or a cell
# named twice, multiplied it - with no bound. `memo` keeps each cell's value for one sheet; a range past the rows read (GRID) or larger than
# SPAN cells is not worked out (its formula shows), and a number is a float, so a power too large is an overflow, never a computation
SPAN = 100_000
def worked_out(book: dict, at: tuple, seen=None, memo: dict = None):
    """A formula's value from the book's own cells - references (its own sheet's, or another's by name), ranges, + - * / ^, comparisons, and
    SUM, AVERAGE, MIN, MAX, COUNT, ROUND, ABS, SUMIF, IF - or None where it uses anything else (a function not here, a sheet not in the book).
    A workbook an agent writes with openpyxl keeps no values, and its preview read "=B8+E8" where the owner wanted 48,500 (walk 2, 2026-11-21).
    `at` is (sheet, row, col). The formula is parsed and checked node by node, never run."""
    s, r, c = at
    g, seen, memo = book[s], seen or set(), {} if memo is None else memo
    if g is None: return None
    v = g.get((r, c))
    # ...an empty cell is 0 as Excel reads it, a word itself - skipped in a range, a failure in a sum of its own, matched by SUMIF
    if not (isinstance(v, str) and v.startswith('=')): return v if isinstance(v, (int, float, str)) and not isinstance(v, bool) else (0 if v is None else '')
    if at in memo: return memo[at]
    if at in seen: return None
    seen = seen | {at}
    on = lambda sh: sh.strip("'") if sh else s
    cell = lambda sh, c, r: worked_out(book, (on(sh), int(r), _col(c)), seen, memo) if int(r) <= GRID else None
    def span(sh, a, b, c, d):
        if int(d) > GRID or (int(d) - int(b) + 1) * (_col(c) - _col(a) + 1) > SPAN: return [None]
        return [cell(sh, c_, r_) for r_ in range(int(b), int(d) + 1) for c_ in (_letters(i) for i in range(_col(a), _col(c) + 1))]
    memo[at] = out = _worked(v, cell, span)
    return out
def _worked(v: str, cell, span):
    import ast
    vals = {}
    def put(x): vals[k := f'_v{len(vals)}'] = x; return k
    e = _RANGE.sub(lambda m: put(span(*m.groups())), v[1:])
    e = _REF.sub(lambda m: put(cell(*m.groups())), e).replace('^', '**').replace('<>', '!=')
    e = re.sub(r'(?<![<>!=])=(?!=)', '==', e)                        # ...Excel's = compares
    try: tree = ast.parse(e, mode='eval')
    except SyntaxError: return None
    ok = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Load, ast.Name, ast.Call, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub,
          ast.UAdd, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.Gt, ast.LtE, ast.GtE)
    for n in ast.walk(tree):
        if not isinstance(n, ok) or (isinstance(n, ast.Constant) and not isinstance(n.value, (int, float, str))): return None
        if isinstance(n, ast.Name) and n.id not in vals and n.id not in (*_FNS, 'IF'): return None
        if isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id in (*_FNS, 'IF') and not n.keywords): return None
        if isinstance(n, ast.Call) and n.func.id == 'IF' and len(n.args) not in (2, 3): return None
    # ...IF takes only the branch its test chose (=IF(B7=0, 0, C7/B7) never divides by the 0 it guards against)
    class _If(ast.NodeTransformer):
        def visit_Call(self, n):
            self.generic_visit(n)
            return ast.IfExp(n.args[0], n.args[1], n.args[2] if len(n.args) == 3 else ast.Constant(False)) if n.func.id == 'IF' else n
    tree = ast.fix_missing_locations(_If().visit(tree))
    if any(x is None or (isinstance(x, list) and None in x) for x in vals.values()): return None
    fl = lambda x: [fl(y) for y in x] if isinstance(x, list) else float(x) if isinstance(x, int) and not isinstance(x, bool) else x
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, int): n.value = float(n.value)
    try: out = eval(compile(tree, '<cell>', 'eval'), {'__builtins__': {}}, {**_FNS, **{k: fl(x) for k, x in vals.items()}})
    except (ArithmeticError, TypeError, ValueError): return None
    return (int(out) if isinstance(out, float) and out.is_integer() and abs(out) < 2 ** 53 else out) if isinstance(out, (int, float)) and not isinstance(out, bool) else None
def _letters(n: int) -> str: return '' if n <= 0 else _letters((n - 1) // 26) + chr(65 + (n - 1) % 26)
def _num(x) -> str: return f'{x:.2f}'.rstrip('0').rstrip('.') if isinstance(x, float) and round(x, 2) != int(x) else str(int(round(x)))   # as a stored number reads


def formatted(v, fmt: str = ''):
    """A number as its cell's format shows it in Excel - money with its symbol and thousands, a percent as one, its decimals - else as it
    is stored (the walk, 2026-11-22: a budget's dollars previewed as 147210, its variance as -0.63). Anything not a number is itself."""
    if not isinstance(v, (int, float)) or isinstance(v, bool): return v
    f = re.sub(r'"[^"]*"|\\.|_.|\*.', '', str(fmt or '').split(';')[0])          # ...its first section, without quoted words, escapes, padding
    sym = next((m.group(1) or m.group(2) for m in [re.search(r'\[\$([^\]-]+)[^\]]*\]|([$€£¥])', f)] if m), '')
    f = re.sub(r'\[[^\]]*\]', '', f)
    if f.strip().lower() in ('', 'general', '@') or not re.search(r'[0#?]', f): return _num(v) if isinstance(v, float) else v
    d = len(m.group(1)) if (m := re.search(r'\.([0#?]+)', f)) else 0
    if '%' in f: return f'{v * 100:.{d}f}%'
    n = f'{abs(v):{"," if "," in f else ""}.{d}f}'
    return f"{'-' if v < 0 else ''}{sym}{n}"


def sheet(p: Path, name: str = '') -> dict:
    """A workbook's sheet as rows the page draws: the named one (default the first), capped at ROWS x COLS, each cell at CELL
    characters; values, not formulas (data_only), read without loading the whole book (read_only)."""
    from itertools import zip_longest
    from openpyxl import load_workbook
    wb = load_workbook(p, read_only=True, data_only=True)
    # ...AND A FORMULA NOTHING HAS WORKED OUT YET READS AS ITSELF (the walks, 2026-11-21: a workbook an agent wrote with openpyxl has formulas
    # and no cached values, and its Q4 column previewed blank while the agent said the numbers were there): the formula, as attachtext reads it
    fx = load_workbook(p, read_only=True, data_only=False)
    try:
        names = wb.sheetnames
        ws = wb[name] if name in names else wb[names[0]]
        fs = fx[ws.title].iter_rows(values_only=True)
        # ...and one nothing worked out is worked out here from the book's own cells (worked_out), else read as itself
        book, memo = Book(fx), {}
        def shown(c, g, at):
            v, fmt = getattr(c, 'value', None), getattr(c, 'number_format', '') or ''
            if v is None and isinstance(g, str) and g.startswith('='):
                try: v = worked_out(book, (ws.title, *at), memo=memo)
                except RecursionError: v = None                  # ...a chain deeper than Python goes shows its formula
                if v is None: return g
            return formatted(v, fmt)
        rows, more = [], False
        for i, r in enumerate(ws.iter_rows()):
            if i >= ROWS: more = True; break
            f = next(fs, ()) or ()
            rows.append([_cell(shown(c, g, (i + 1, j + 1))) for j, (c, g) in enumerate(zip_longest(r[:COLS], f[:COLS]))][:len(r[:COLS])])
        while rows and not any(rows[-1]): rows.pop()
        width = max((max((j + 1 for j, c in enumerate(r) if c), default=0) for r in rows), default=0)
        cut = (ws.max_column or 0) > COLS
        return {'sheet': ws.title, 'sheets': names[:SHEETS], 'rows': [r[:width] + [''] * (width - len(r[:width])) for r in rows],
                'more_rows': more, 'more_cols': cut, 'max_rows': ROWS, 'max_cols': COLS}
    finally: wb.close(); fx.close()


DOC_BLOCKS = 400                                     # a document preview: its first paragraphs and tables, never the whole book
_W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def document(p: Path) -> dict:
    """A Word document as the page draws it: its paragraphs (a heading marked as one) and its tables as rows, in order, the first
    DOC_BLOCKS of them - read from the file's own XML (a .docx is a zip), so no library is needed and nothing in it runs."""
    import zipfile
    from xml.etree import ElementTree as ET
    with zipfile.ZipFile(p) as z:
        if 'word/document.xml' not in z.namelist(): return _deck(z)
        root = ET.fromstring(z.read('word/document.xml'))
    body = root.find(f'{_W}body')
    text = lambda el: ''.join(t.text or '' for t in el.iter(f'{_W}t'))
    blocks, more = [], False
    for el in list(body) if body is not None else []:
        if len(blocks) >= DOC_BLOCKS: more = True; break
        if el.tag == f'{_W}p':
            style = el.find(f'{_W}pPr/{_W}pStyle')
            head = style is not None and str(style.get(f'{_W}val') or '').lower().startswith(('heading', 'title'))
            if (t := text(el).strip()) or blocks: blocks.append({'text': _cell(t), **({'heading': True} if head else {})})
        elif el.tag == f'{_W}tbl':
            rows = [[_cell(text(c).strip()) for c in r.findall(f'{_W}tc')][:COLS] for r in el.findall(f'{_W}tr')][:ROWS]
            if rows: blocks.append({'rows': rows})
    while blocks and not blocks[-1].get('text', True): blocks.pop()
    return {'blocks': blocks, 'more': more, 'max_blocks': DOC_BLOCKS}


def _deck(z) -> dict:
    """A DECK IS READ THE SAME WAY (the card gallery, 2026-11-25: a .pptx handed over stood as a bare name - nothing under it, not even a line
    saying why): each slide in the deck's own order, its title the heading (its number where it has none), then its lines and its tables.
    Its words, not its look - off the slides' own XML, by each tag's local name."""
    from xml.etree import ElementTree as ET
    loc = lambda el: el.tag.rpartition('}')[2]
    words = lambda el: ''.join(t.text or '' for t in el.iter() if loc(t) == 't').strip()
    names = sorted((n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)), key=lambda n: int(re.search(r'(\d+)\.xml$', n).group(1)))
    # ...the order he sees them in is the presentation's list, not the files' numbers: a slide moved keeps its file name
    try:
        rel = {r.get('Id'): f"ppt/{str(r.get('Target') or '').lstrip('/').removeprefix('ppt/')}" for r in ET.fromstring(z.read('ppt/_rels/presentation.xml.rels'))}
        listed = [rel.get(next((v for k, v in s.attrib.items() if k.endswith('}id')), '')) for s in ET.fromstring(z.read('ppt/presentation.xml')).iter() if loc(s) == 'sldId']
        names = [n for n in listed if n in names] or names
    except (KeyError, ET.ParseError): pass
    blocks, more = [], False
    for i, n in enumerate(names, 1):
        if len(blocks) >= DOC_BLOCKS: more = True; break
        root = ET.fromstring(z.read(n))
        titled = {id(x) for sp in root.iter() if loc(sp) == 'sp' and any(loc(e) == 'ph' and e.get('type') in ('title', 'ctrTitle') for e in sp.iter()) for x in sp.iter()}
        tables = [t for t in root.iter() if loc(t) == 'tbl']
        celled = {id(x) for t in tables for x in t.iter()}
        title = ' '.join(w for x in root.iter() if loc(x) == 'p' and id(x) in titled and (w := words(x)))
        blocks.append({'text': _cell(f'{i}. {title}' if title else f'Slide {i}'), 'heading': True})
        blocks += [{'text': _cell(w)} for x in root.iter() if loc(x) == 'p' and id(x) not in titled and id(x) not in celled and (w := words(x))]
        blocks += [{'rows': rows} for t in tables
                   if (rows := [[_cell(words(c)) for c in r if loc(c) == 'tc'][:COLS] for r in t if loc(r) == 'tr'][:ROWS])]
    return {'blocks': blocks, 'more': more, 'max_blocks': DOC_BLOCKS}


PREVIEW_VERSION = 2                  # 2: a formula with no cached value previews as itself
def previewed(p: Path, name: str = '', sheet_name: str = '') -> dict:
    """A workbook's sheet (sheet) or a document's words (document) as the page draws them - read once per CONTENT, in the attachment-text
    cache (attachtext.cached), whichever file, route or press asks. Raises ValueError for a file of a kind with no such preview."""
    import hashlib
    from . import attachtext
    how = PREVIEW.get(Path(name or p.name).suffix.lower())
    if how not in ('sheet', 'document'): raise ValueError(how)
    def read():
        key = f'preview-{hashlib.sha256(p.read_bytes()).hexdigest()}-{how}-{sheet_name}-v{PREVIEW_VERSION}'
        return attachtext.cached(key, lambda: document(p) if how == 'document' else sheet(p, sheet_name))
    try: return read()
    except Exception:
        # ...A FILE ITS AGENT STILL WRITES (the owner's live task, 2026-11-17: a card asked the second the workbook was being saved, read half a
        # zip and said "could not be read" over a file that was whole a moment later): one that changed just now is waited on until it stops
        # changing, then read once more; one that is not changing is broken, said at once
        if not settled(p): raise
        return read()


SETTLE = 20
def settled(p: Path, wait: float = SETTLE) -> bool:
    "True once a file that changed in the last `wait` seconds has stood still for a second; False at once for one not being written."
    import time
    def stamp(): st = p.stat(); return st.st_size, st.st_mtime_ns
    if time.time() - p.stat().st_mtime > wait: return False
    end, last = time.monotonic() + wait, stamp()
    while time.monotonic() < end:
        time.sleep(0.5)
        if (now := stamp()) == last and time.time() - p.stat().st_mtime >= 1: return True
        last = now
    return False


def brief(tid: int) -> str:
    "What a chat with hands is told about the files it makes - so it saves them where the page finds them and never invents an address."
    d = folder(tid)
    try: d.mkdir(parents=True, exist_ok=True)
    except OSError: pass
    return f'YOUR OUTPUTS FOLDER: {d} - each file saved there shows on this task with Preview and Download.'


# ...and a TERMINAL session finds the same folder in its environment (terminal.session_env: TASKUARY_OUTPUTS): a Claude Code session on a
# task saved every workbook it made to the owner's Downloads and a scratchpad, where the task page - serving only this folder - had nothing
ENV = 'TASKUARY_OUTPUTS'


def env_folder(tid) -> str:
    "The folder a session on task `tid` saves into, made now so the agent finds it there; '' with no task."
    if not str(tid or '').isdigit(): return ''
    d = folder(int(tid))
    try: d.mkdir(parents=True, exist_ok=True)
    except OSError: pass
    return str(d)

