"""A job out to another Taskuary, and one in (the owner, 2026-12-21: "saving information about this job, I theoretically can pass this on,
export it, send it to another ... same with the skills, you can export all them and send them in").

OUT is one zip a person can also open as a folder - in Obsidian, as a vault:
    manifest.json                 what is in it: each page's id, revision and hash
    index.md                      its contents, a link to each page
    hub/<topic>/<Title>.md        one Hub entry: a few lines of frontmatter, its words, what was said under it
    skills/<name>/SKILL.md        each skill picked, as skillshare sends one
A page's file is named by its title, so a [[Title]] link in one page opens the other there as it does on the Hub.
What never goes: JOB.md, SOUL.md and the memory, mail and chats, a task's number (it means nothing on another install), the folder an
entry was written in, a removed entry - and any entry holding what reads as a credential or a personal identifier (redact.scrub), which
is named back to him as withheld instead of being sent with a hole in it.

IN is that zip, and it is TEXT, never a permission - by skillshare's own rules, which read its skills:
- shown first (read_in): every page as new, the same as his, or differing from his; saved only by his press on exactly that (`shown`);
- a page he has is never written over unless he picks it (`take`), and then his words are kept as its earlier revision;
- nothing comes in verified: what another install checked is said under the page, and it reads as observed here until checked here;
- its skills come in switched off, marked imported;
- a pack that is not what its manifest says - a path that leaves it, a file changed since - is refused before anything is written, and a
  save that fails part-way takes back the pages it added.
"""
import hashlib, io, json, re, zipfile
from datetime import datetime

from . import handbook, redact, skills, skillshare
from .skillshare import Refused

FORMAT = 1
MAX_FILES, MAX_TOTAL = 5_000, 50_000_000
SAID = '<!-- taskuary:said-under-it -->'          # a marker this module writes: below it, the entry's comments
_FRONT = re.compile(r'\A---\n(.*?)\n---\n?', re.S)
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f#^\[\]]')


def _file(title: str) -> str:
    "A page's file name: its title, less what no file system or [[link]] takes."
    return (' '.join(_BAD.sub(' ', str(title or '')).split()).rstrip('. ') or 'page')[:120]


def _sha(b: bytes) -> str: return hashlib.sha256(b).hexdigest()


def _origin(store) -> str:
    "This install's name on what it sends - random, kept, saying nothing about whose it is."
    if not (o := store.get_setting('hub_origin')):
        import uuid
        o = uuid.uuid4().hex[:12]; store.set_setting('hub_origin', o, 'hub')
    return o


def _page(store, p: dict) -> str:
    front = {'id': p['Uid'], 'title': p['Title'], 'topic': p['Topic'], 'kind': p['Kind'], 'revision': int(p.get('Rev') or 1),
             'standing': 'verified' if p.get('VerifiedAt') else 'observed', 'updated': str(p.get('UpdatedAt') or '')[:10],
             **({'verified': str(p['VerifiedAt'])[:10], 'evidence': p.get('Evidence') or ''} if p.get('VerifiedAt') else {})}
    said = [f"- {str(c['CreatedAt'])[:10]}: {' '.join(str(c['Body']).split())}" for c in store.lore_comments(p['LoreId'])]
    return ('---\n' + '\n'.join(f'{k}: {json.dumps(v, ensure_ascii=False)}' for k, v in front.items()) + '\n---\n\n'
            + (p['Body'] or '').strip() + '\n' + (f'\n{SAID}\n' + '\n'.join(said) + '\n' if said else ''))


_LOCAL = re.compile(r'(?i)(?:\b[A-Z]:[\\/]|\\\\[^\\\s]+\\|/(?:home|Users)/[^/\s]+/)')          # a drive, a share, a home folder: structure
_TASK = re.compile(r'\bTQ-\d+\b')


def withheld(text) -> str:
    "Why `text` stays on this computer, in his words - '' where nothing in it says it should."
    if redact.scrub(text) != text: return 'reads as holding a credential or a personal identifier'
    if _LOCAL.search(text): return 'names a folder or a share on this computer or its network'
    if _TASK.search(text): return 'names a task by its number, which means nothing on another install'
    return ''


def private(text): return bool(withheld(text))


def plan(store, workstream: str = '', ids=None) -> dict:
    """What a pack WOULD hold, for his eyes before anything is made: {'pages': [{id, title, topic, kind, standing}], 'withheld': [{id,
    title, why}], 'skills': [{slug, description}]} - the live entries of one profile (and the ones under none), or just `ids`."""
    rows = store.lore_posts(limit=100_000, sort='top', workstream=workstream or None)
    if ids is not None: rows = [r for r in rows if r['LoreId'] in {int(i) for i in ids}]
    pages, held = [], []
    for r in rows:
        text = _page(store, r)
        row = {'id': r['LoreId'], 'title': r['Title'], 'topic': r['Topic'], 'kind': r['Kind'], 'standing': handbook.standing(r), 'workstream': r.get('Workstream') or ''}
        if workstream and r.get('Workstream') != workstream: continue
        if (why := withheld(text)): held.append({**row, 'why': why})
        else: pages.append({**row, 'preview': text, 'hash': _sha(text.encode()), '_row': r, '_text': text})
    return {'pages': pages, 'withheld': held,
            'skills': [{'slug': b['slug'], 'workstream': b.get('profile') or '', 'description': b.get('description') or ''} for b in skills.offered(profile=workstream or None)]}


def export(store, workstream: str = '', ids=None, skill_names=(), overview: str = '') -> dict:
    """{'name', 'data': the zip, 'pages': n, 'skills': [names], 'withheld': [...]} - plan()'s pages and the skills named, as one pack.
    `overview`: his own words on the job, when he wrote some for it."""
    got = plan(store, workstream, ids)
    if ids is not None and any(p['workstream'] != workstream for p in got['pages']):
        raise Refused('Choose one matching workstream for the selected entries')
    buf, listed, taken, by_topic = io.BytesIO(), [], set(), {}
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for pg in got['pages']:
            r, name, n = pg['_row'], _file(pg['title']), 1
            while (path := f"hub/{r['Topic'] or 'general'}/{name}{f' ({n})' if n > 1 else ''}.md").lower() in taken: n += 1
            taken.add(path.lower())
            data = pg['_text'].encode('utf-8')
            z.writestr(path, data)
            listed.append({'id': r['Uid'], 'path': path, 'revision': int(r.get('Rev') or 1), 'sha256': _sha(data)})
            by_topic.setdefault(r['Topic'] or 'general', []).append(f"- [{pg['title']}](<{path}>) - {pg['kind']}, {pg['standing']}")
        sent = []
        allowed = {s['slug']: s['slug'] for s in got['skills'] if not s['workstream'] or s['workstream'] == workstream}
        for slug in dict.fromkeys(skill_names or ()):
            if slug not in allowed: raise Refused('A selected skill is unavailable in this workstream')
            try: _, one = skillshare.export(allowed[slug])
            except LookupError: raise Refused('A selected skill is no longer available')
            with zipfile.ZipFile(io.BytesIO(one)) as sz:
                for i in sz.infolist():
                    if i.is_dir(): continue
                    raw = sz.read(i)
                    try: text = raw.decode('utf-8-sig')
                    except UnicodeDecodeError: raise Refused(f'{slug} contains a file that cannot be checked as text')
                    if '\0' in text or private(i.filename + '\n' + text):
                        raise Refused(f'{slug} contains private or non-text material. Deselect it and retry.')
                    z.writestr(f'skills/{i.filename}', raw)
            sent.append(allowed[slug])
        if private(str(overview or '')): raise Refused('The role overview contains private material')
        if str(overview or '').strip(): z.writestr('overview.md', str(overview).strip() + '\n')
        z.writestr('index.md', '# Hub\n\n' + '\n\n'.join(f'## {t}\n' + '\n'.join(ls) for t, ls in sorted(by_topic.items()))
                   + ('\n\n## Skills\n' + '\n'.join(f'- [{s}](<skills/{s}/{skills.FILE}>)' for s in sent) if sent else '') + '\n')
        z.writestr('manifest.json', json.dumps({'app': 'taskuary', 'format': FORMAT, 'origin': _origin(store), 'workstream': workstream or '',
                                                'exported': datetime.now().strftime('%Y-%m-%d'), 'pages': listed, 'skills': sent}, indent=1))
    return {'name': f"hub-{workstream or 'pack'}-{datetime.now():%Y%m%d}.zip", 'data': buf.getvalue(), 'pages': len(listed), 'skills': sent,
            'withheld': got['withheld'], 'hashes': [item['sha256'] for item in listed]}


def _parse(text: str) -> tuple:
    "(frontmatter {key: value}, body, [what was said under it]) of one page file."
    m = _FRONT.match(text)
    front = {}
    for line in (m.group(1).splitlines() if m else []):
        k, _, v = line.partition(':')
        try: front[k.strip()] = json.loads(v.strip())
        except ValueError: front[k.strip()] = v.strip()
    body, _, said = text[m.end() if m else 0:].partition(SAID)
    return front, body.strip(), [l[2:].strip() for l in said.splitlines() if l.startswith('- ')]


def read_in(store, data: bytes) -> dict:
    """What an import WOULD do, for his eyes: {'pages': [{id, title, topic, kind, chars, state, mine?}], 'skills': [...], 'origin', 'shown'}.
    state: 'new' | 'same' (nothing to do) | 'differs' (his is kept unless he takes this one; `mine` is his entry's id) | 'removed here'.
    Nothing is written. Refused says why it is not a pack this can take."""
    files = skillshare._unzip(data, MAX_FILES, MAX_TOTAL, 'a pack')
    try: man = json.loads(files['manifest.json'].decode('utf-8-sig'))
    except (KeyError, ValueError, UnicodeDecodeError): raise Refused('that zip has no manifest.json a pack carries - it is not a Hub pack')
    if not isinstance(man, dict) or man.get('app') != 'taskuary': raise Refused('that zip is not a Hub pack')
    if man.get('format') != FORMAT: raise Refused(f"that pack is format {man.get('format')!r}; this Taskuary reads format {FORMAT} - update it, then import")
    pages, ids, signatures, targets = [], set(), set(), set()
    for e in man.get('pages') or []:
        if not isinstance(e, dict): raise Refused('invalid manifest page')
        raw = files.get(skillshare._safe(str(e.get('path') or ''))) if isinstance(e, dict) else None
        if raw is None or _sha(raw) != e.get('sha256'): raise Refused(f"{(e or {}).get('path')!r} is not the file the pack's manifest lists - nothing was imported")
        try: front, body, said = _parse(raw.decode('utf-8-sig').replace('\r\n', '\n'))
        except UnicodeDecodeError: raise Refused(f"{e['path']!r} is not text - nothing was imported")
        title, uid = ' '.join(str(front.get('title') or '').split()), str(front.get('id') or '')
        kind = front.get('kind') if front.get('kind') in handbook.KINDS else 'howto'
        if not title or not uid or len(title) > handbook.TITLE_MAX or len(body) > handbook.PAGE_MAX:
            raise Refused(f"{e['path']!r} is not a Hub page as a pack writes one - nothing was imported")
        topic = handbook.topic_of(front.get('topic'))
        sig = handbook.sig_of(topic, title)
        if uid != e.get('id') or uid in ids or sig in signatures or not e['path'].startswith('hub/'):
            raise Refused('duplicate or inconsistent page in manifest')
        ids.add(uid); signatures.add(sig)
        mine = store.lore_by_uid(uid) or store._one('SELECT * FROM lore WHERE Sig=?', (handbook.sig_of(topic, title),))
        if mine:
            if mine['LoreId'] in targets: raise Refused('two pages would change the same local entry')
            targets.add(mine['LoreId'])
        state = ('new' if not mine else 'removed here' if mine['Status'] != 'live'
                 else 'same' if (mine['Title'], (mine['Body'] or '').strip()) == (title, body) else 'differs')
        pages.append({'id': uid, 'title': title, 'topic': topic, 'kind': kind, 'chars': len(body), 'state': state,
                      **({'mine': mine['LoreId'], 'revision': mine.get('Rev'), 'local': mine['Body'], 'verified': mine.get('VerifiedAt'), 'localScope': mine.get('Workstream') or ''} if mine else {}), 'preview': raw.decode('utf-8-sig'), '_body': body, '_said': said,
                      '_checked': (f"verified where it came from on {front['verified']} against: {front.get('evidence') or ''}"
                                   if front.get('standing') == 'verified' and front.get('verified') else '')})
    packs = {}
    for path, raw in files.items():
        if path.startswith('skills/') and path.count('/') >= 2: packs.setdefault(path.split('/')[1], []).append((path[len('skills/'):], raw))
    got = [{**skillshare.read_in(fs), '_files': fs} for _, fs in sorted(packs.items())]
    if sorted(packs) != sorted(man.get('skills') or []): raise Refused('skill list differs from manifest')
    if len({s['slug'] for s in got}) != len(got): raise Refused('duplicate skill name in pack')
    imported = [slug for slug, source in skills.origins().items() if source == 'imported' and skills.read(slug)]
    for s in got:
        for slug in imported:
            if slug != s['own'] and not re.fullmatch(re.escape(s['own'][:56]) + r'-\d+', slug): continue
            if skills.named(s['text'], slug) != skills.read(slug): continue
            if set(skills.files_of(slug)) != set(s['_rest']): continue
            if all((skills.path_of(slug).parent / k).read_bytes() == v for k, v in s['_rest'].items()):
                s['existing'] = slug
                break
    snapshot = [(p.get('mine'), p.get('revision'), p.get('localScope'), p.get('verified'), p['state'], p.get('local')) for p in pages]
    snapshot.extend((s['slug'], s.get('existing')) for s in got)
    return {'pages': pages, 'skills': got, 'origin': str(man.get('origin') or '')[:40],
            'shown': _sha(data + json.dumps(snapshot).encode())}


def shown(got: dict) -> dict:
    "read_in's answer as it goes to his screen: nothing but what he reads."
    def bare(d): return {k: v for k, v in d.items() if not k.startswith('_')}
    return {**got, 'pages': [bare(p) for p in got['pages']], 'skills': [bare(s) for s in got['skills']]}


def save(store, data: bytes, seen: str, take=(), workstream: str = '') -> dict:
    """His press: what read_in showed him (`seen`, its hash), saved. New pages come in under `workstream`; `take` names the differing pages
    (their ids) that replace his - his words kept as the revision before. {'added', 'updated', 'kept', 'skills'}."""
    with skills.writer(), store.lock:
        return _save(store, data, seen, take, workstream)


def _save(store, data, seen, take, workstream):
    got = read_in(store, data)
    if not seen or got['shown'] != seen: raise Refused('this is not what was shown - look at it again, then import')
    from .store import _now
    take = set(take or ())
    out = {'added': 0, 'updated': 0, 'kept': 0, 'skills': []}
    made = []
    try:
        for s in got['skills']:
            if s.get('existing'): continue
            slug = s['slug']
            if skills.path_of(slug).parent.exists(): raise Refused('skill changed since preview')
            made.append(slug)
            skills.set_on(slug, False)
            skillshare.save(s['_files'], s['shown'])
            if workstream: skills.set_profile(slug, workstream)
            out['skills'].append(slug)
        # lore_put and lore_comment normally commit each call. Keep the entire reviewed page set in one transaction.
        store.cx.execute('BEGIN IMMEDIATE')
        for p in got['pages']:
            if p['state'] == 'new':
                now = _now()
                lid = store.cx.execute('INSERT INTO lore (Topic,Title,Body,Kind,Uid,Sig,Workstream,Origin,Author,CreatedAt,UpdatedAt,Rev) '
                                       'VALUES (?,?,?,?,?,?,?,?,?,?,?,1)', (p['topic'], p['title'], p['_body'], p['kind'], p['id'],
                                       handbook.sig_of(p['topic'], p['title']), workstream or '', f"imported:{got['origin']}", 'imported', now, now)).lastrowid
                out['added'] += 1
            elif p['state'] == 'differs' and p['id'] in take:
                if p['localScope'] != workstream: raise Refused('Choose the matching workstream before replacing a local entry')
                lid = p['mine']
                store.cx.execute('INSERT INTO lore_rev (LoreId,Rev,Title,Body,Author,At) SELECT LoreId,Rev,Title,Body,Author,UpdatedAt FROM lore WHERE LoreId=?', (lid,))
                store.cx.execute('UPDATE lore SET Body=?,Kind=?,Author=?,UpdatedAt=?,Rev=Rev+1,VerifiedAt=NULL,VerifiedBy=NULL,Evidence=NULL WHERE LoreId=?',
                                 (p['_body'], p['kind'], 'imported', _now(), lid))
                out['updated'] += 1
            else:
                out['kept'] += 1
                continue
            for line in [*p['_said'], *([p['_checked']] if p['_checked'] else [])]:
                store.cx.execute('INSERT INTO lore_comment (LoreId,Body,Author,CreatedAt) VALUES (?,?,?,?)', (lid, line[:4000], 'imported', _now()))
        store.cx.commit()
    except Exception as e:
        store.cx.rollback()
        for slug in made: skills.delete(slug)
        if isinstance(e, Refused): raise
        raise Refused(f'Import failed. No page changes were saved. {e}') from e
    store.audit(handbook.AUDIT, 0, 'imported', 'owner', detail={k: out[k] for k in ('added', 'updated', 'kept')} | {'skills': len(out['skills'])})
    return out
