"""A skill out to someone else, and one in from them (the owner, 2026-11-26: "share with someone else").

OUT is the skill's folder as one zip - `<name>/SKILL.md` and whatever else it keeps - the shape Claude Code and other agents unpack
into their own skills folder as it is.

IN is a zip, a folder or a lone SKILL.md, and it is TEXT, never a permission:
- nothing in it is run, here or at any later point by Taskuary: a script in the folder is stored as a file like any other;
- no frontmatter beyond `name`, `description` and `metadata.uses` is read by anything (skills._front) - `allowed-tools` and the like
  are named back to him as ignored, and no gate reads a skill at all (scopes.ACTIONS, contract 9);
- it is shown to him whole first (read_in), and saved only by his press on exactly what was shown (`shown`, its hash);
- it never lands on a skill he has: a name already taken comes in under the next free one (skills.free);
- a path that leaves the folder, a link, a file or a pack over the limits is refused before anything is written.
What it saves is marked `imported` (skills.set_origin), so every list an agent reads says whose words they are.

AN AGENT'S SKILL COMES IN BY THE SAME ROAD (the owner, 2026-12-04: asked for a routine running a skill he keeps in his own Claude, the agent
found it, was walled from the skills folder, and handed him the file to import by hand - "garbage"): `pack` reads what it names exactly as an
import does; `keep` saves it - a new one at add_skill's call (the owner, 2026-12-11: "it should just do it"), or at his press on the card that
carries it (a routine's, or a change to one of his: the owner, 2026-12-17, "don't ever edit skills automatically"), his edit of its words
where he made one.
"""
import hashlib, io, re, stat, zipfile
from pathlib import PurePosixPath
from . import skills

MAX_FILE, MAX_TOTAL, MAX_FILES = 1_000_000, 5_000_000, 60
# frontmatter another agent's library gives meaning to. Here it is words: named on the card so he knows it does nothing
PERMISSION_KEYS = ('allowed-tools', 'allowed_tools', 'tools', 'permissions', 'permission-mode', 'model', 'hooks', 'disable-model-invocation')


class Refused(ValueError):
    "An import that is not taken, with why in his words."


def export(slug: str) -> tuple:
    "(file name, the zip's bytes) of one skill: its folder, links left out. LookupError when there is none."
    text = skills.read(slug)
    if text is None: raise LookupError(f'no skill {slug!r}')
    name, d = skills.key(slug), skills.path_of(slug).parent
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(f'{name}/{skills.FILE}', text)
        for rel in skills.files_of(name):
            p = d / rel
            if not p.is_symlink(): z.write(p, f'{name}/{rel}')
    return f'{name}.zip', buf.getvalue()


def _safe(name: str) -> str:
    "A file's path inside the skill, or Refused: never absolute, never up and out, never a drive or a device."
    raw = str(name or '').replace('\\', '/')
    parts = PurePosixPath(raw).parts
    if (not parts or raw.startswith('/') or re.match(r'^[A-Za-z]:', raw) or '\x00' in raw
            or any(p in ('..', '.') or p.endswith((' ', '.')) or re.search(r'[<>:"|?*]', p) or re.fullmatch(r'(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?', p)
                   for p in parts)):
        raise Refused(f'{name!r} is a path outside the skill\'s own folder - nothing was imported')
    return '/'.join(parts)


def _unzip(data: bytes, files: int = None, total_max: int = None, what: str = 'a skill') -> dict:
    "{path: bytes} of a zip, by every limit - a skill's, or a job pack's (hubpack.py) by its own."
    files, total_max = files or MAX_FILES, total_max or MAX_TOTAL
    try: z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile: raise Refused('that file is not a zip Taskuary can open')
    infos = [i for i in z.infolist() if not i.is_dir()]
    if len(infos) > files: raise Refused(f'that zip holds {len(infos)} files - {what} is at most {files}')
    out, total = {}, 0
    for i in infos:
        if stat.S_ISLNK(i.external_attr >> 16): raise Refused(f'{i.filename!r} is a link, not a file - nothing was imported')
        name = _safe(i.filename)
        # the size the zip CLAIMS is not trusted: read at most one byte past the limit, and count what really came out
        if i.file_size > MAX_FILE: raise Refused(f'{name} is over {MAX_FILE // 1000:,} KB - nothing was imported')
        with z.open(i) as f: got = f.read(MAX_FILE + 1)
        total += len(got)
        if len(got) > MAX_FILE or total > total_max: raise Refused(f'that zip unpacks to more than {what} may hold ({total_max // 1_000_000} MB) - nothing was imported')
        if name in out: raise Refused(f'duplicate file {name!r}')
        out[name] = got
    return out


def _gather(files: list) -> dict:
    "{path inside the skill: bytes} of what he picked - one zip unpacked, else the files as their paths name them - by every limit."
    files = [(str(n or ''), b) for n, b in files or [] if b is not None]
    if not files: raise Refused('nothing was picked to import')
    if len(files) == 1 and (files[0][0].lower().endswith('.zip') or files[0][1][:4] == b'PK\x03\x04'): got = _unzip(files[0][1])
    else:
        if len(files) > MAX_FILES: raise Refused(f'that folder holds {len(files)} files - a skill is at most {MAX_FILES}')
        if any(len(b) > MAX_FILE for _, b in files) or sum(len(b) for _, b in files) > MAX_TOTAL:
            raise Refused(f'that is more than a skill may hold ({MAX_FILE // 1000:,} KB a file, {MAX_TOTAL // 1_000_000} MB in all) - nothing was imported')
        got = {_safe(n): b for n, b in files}
    # ONE skill: the SKILL.md nearest the top, and only what sits in its folder. A lone markdown file is the skill itself.
    mds = sorted((k for k in got if PurePosixPath(k).name.lower() == skills.FILE.lower()), key=lambda k: (k.count('/'), k))
    if not mds and len(got) == 1 and next(iter(got)).lower().endswith(('.md', '.markdown', '.txt')): return {skills.FILE: next(iter(got.values()))}
    if not mds: raise Refused(f'there is no {skills.FILE} in that - a skill is a folder with one')
    root = mds[0][:-len(skills.FILE)]
    return {(skills.FILE if k == mds[0] else k[len(root):]): v for k, v in got.items() if k.startswith(root)}


def read_in(files: list, name: str = '', into: str = '') -> dict:
    """What an import WOULD save, for his eyes: {'slug', 'title', 'description', 'text', 'files', 'ignored', 'shown'} - or Refused.
    `files` is [(name, bytes)]: one zip, one SKILL.md, or a folder's files by their paths. Nothing is written and nothing is run.
    `into`: a skill of his it changes - kept under that one's name; else it comes in under a name nothing holds (skills.free)."""
    if into and skills.read(into) is None: raise Refused(f'he has no skill named {into!r} to change - leave it out to add this as a new one')
    got = _gather(files)
    try: text = got[skills.FILE].decode('utf-8-sig')
    except UnicodeDecodeError: raise Refused(f'its {skills.FILE} is not text')
    try: pb = skills.check(text)
    except ValueError as e: raise Refused(str(e))
    m = skills._FRONT.match(text)
    said = [k for k in PERMISSION_KEYS if m and re.search(rf'(?mi)^{re.escape(k)}\s*:', m.group(1))]
    own = skills.slugify(pb['name'] or name or pb['title'])
    slug = skills.key(into) if into else skills.free(own)
    rest = {k: v for k, v in got.items() if k != skills.FILE}
    text = skills.named(text, slug)
    return {'slug': slug, 'title': pb['title'], 'description': pb['description'], 'text': text,
            'files': [{'name': k, 'size': len(v)} for k, v in sorted(rest.items())],
            'ignored': said, 'renamed': not into and slug != own, 'own': own, **({'into': slug} if into else {}),
            'shown': hashlib.sha256(text.encode('utf-8') + b''.join(k.encode('utf-8') + b'\0' + v for k, v in sorted(rest.items()))).hexdigest(),
            '_rest': rest}


def save(files: list, shown: str, name: str = '', into: str = '', text: str = None, origin: str = 'imported', *, agent_change='') -> dict:
    """His press: what read_in showed him, saved - and only that (`shown` is its hash: a pick that reads differently now is refused, never
    saved unseen). `text`: his edit of its SKILL.md on the card, saved in its place under the same name. {'slug'}."""
    got = read_in(files, name, into)
    if not shown or got['shown'] != shown: raise Refused('this is not what was shown - look at it again, then save')
    body = got['text']
    if text is not None and str(text).strip() and (edit := skills.named(str(text), got['slug'])) != body:
        try: skills.check(edit)
        except ValueError as e: raise Refused(str(e))
        body = edit
    slug = skills.write(got['slug'], body, agent_change=agent_change)
    d = skills.path_of(slug).parent
    for rel, data in got['_rest'].items():
        p = d.joinpath(*PurePosixPath(rel).parts)
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)          # stored. Never made executable, never run.
    skills.set_origin(slug, origin)
    return {'slug': slug}


# ── A SKILL ON A CARD: what read_in shows, kept in the card's draft whole, and saved by his press ─────────────────────────────────────────
BOX = 'skill'               # the card's box holding its SKILL.md: his edit of it comes back under this key


def pack(files: list, into: str = '') -> dict:
    """read_in's view of `files`, as a card's draft carries it: the SKILL.md's words and every other file's bytes (`src`), so his press saves
    exactly what the card showed, whatever happens on the disk between. Refused says why it cannot be one."""
    import base64
    got = read_in(files, '', into)
    return {**{k: v for k, v in got.items() if not k.startswith('_') and k != 'renamed'}, 'was': skills.read(into) or '' if into else '',
            'src': [{'name': k, 'data': base64.b64encode(v).decode()} for k, v in sorted(got['_rest'].items())]}


def files_of(p: dict) -> list:
    "The [(name, bytes)] a card's pack holds - its SKILL.md, then its other files."
    import base64
    return [(skills.FILE, str(p.get('text') or '').encode('utf-8'))] + [(f['name'], base64.b64decode(f['data'])) for f in p.get('src') or []]


def again(p: dict) -> dict:
    "A pack read once more from what it holds - the one a card may carry (Refused for one that is not what it says)."
    if not isinstance(p, dict) or not p.get('text'): raise Refused('a skill on a card carries its SKILL.md whole')
    return pack(files_of(p), p.get('into') or '')


def box(p: dict, edit: str = None) -> dict:
    "The card's box for its SKILL.md: what it says now (his edit, once he made one) beside what it replaces."
    said = f"Your skill {p['slug']}, as it will read" if p.get('into') else f"The skill {p['slug']}"
    return {'key': BOX, 'label': said, 'was': str(p.get('was') or ''), 'now': str(edit if edit is not None else p.get('text') or '')}


def keep(p: dict, edit: str = None, *, agent_change='') -> dict:
    """His press on a card carrying skill pack `p`: saved as shown, his edit of its words in their place. An agent's skill brought in on his
    press is his, as one he wrote (origin none). One this card already saved (a press tried again) is that one, not a second. {'slug', 'title'}."""
    text = skills.named(str(edit), p['slug']) if edit is not None and str(edit).strip() else p.get('text')
    if not p.get('into') and skills.read(p['slug']) == text: return {'slug': p['slug'], 'title': p.get('title') or p['slug']}
    out = save(files_of(p), p.get('shown') or '', '', p.get('into') or '', edit, origin='', agent_change=agent_change)
    return {**out, 'title': p.get('title') or out['slug']}
