"""Procedures learned from completed turns. The memory reflection pass stays independent."""
import difflib
import json
import re
import threading
import time
import uuid
from collections import deque
from weakref import WeakKeyDictionary
from queue import Empty, Queue

from loguru import logger
from . import aiusage, chatlog, origin, redact, shipped, skills, workstreams


def _enabled(store, tid):
    return (store.get_setting('playbooks_enabled', '1') == '1'
            and store.get_setting('skill_learning', '1') == '1'
            and origin.of_task(store, tid)[0] != 'stranger'
            and not workstreams.is_personal(store, tid=tid))


def _entry(slug, text):
    path = skills.path_of(slug)
    if not text or not path.is_file() or path.resolve() != skills.folder().resolve() / slug / skills.FILE:
        return {}
    return skills.maintenance(slug, text, path.stat().st_mtime_ns)


def save(store, tid, slug, text, change, *, before=None, expected=None, profile=''):
    """Compare with the version actually read. No imports, renamed copies or deleted names."""
    if slug != skills.slugify(slug) or slug == 'new' or not change: return None
    with skills.WRITE_LOCK:
        path = skills.path_of(slug)
        current = skills.read(slug)
        if before is None:
            if path.parent.exists() or slug in skills.deleted_at(): return None
        elif (current != before or not expected or _entry(slug, current).get('revision') != expected
              or slug in skills.off() or skills.profiles().get(slug, '') != profile):
            return None
        now = skills.named(text, slug)
        if now == current: return None
        skills.check(now)
        if before is None and profile: skills.set_profile(slug, profile)
        skills.write(slug, now, agent_change=change)
        version = _entry(slug, now)['revision']
    key = 'n:skill:' + uuid.uuid4().hex
    verb = 'Updated' if before else 'Created'
    chatlog.put(store, tid, 'note', key, {'at': time.time(), 'skill': slug, 'was': before, 'now': now,
                'why': change, 'revision': version, 'text': f'{verb} skill {slug} · {change}'}, src='skill-learn')
    store.audit('skill', 0, 'saved', 'agent', 'agent', {'slug': slug, 'task': tid, 'line': key, 'from': 'agent'})
    return key


def _summary(before, text):
    if not before: return skills.parse(text)['description'][:200]
    lines = text.splitlines()
    diff = difflib.SequenceMatcher(None, before.splitlines(), lines, autojunk=False)
    changes = [(i, j, a, b) for tag, i, j, a, b in diff.get_opcodes() if tag != 'equal']
    if not changes: return ''
    start = changes[0][2]
    heading = next((line.lstrip('# ').strip() for line in reversed(lines[:start + 1]) if line.startswith('#')), '')
    added = sum(b - a for _, _, a, b in changes)
    removed = sum(j - i for i, j, _, _ in changes)
    return f"{heading[:100] or 'SKILL.md'} · {added} lines added, {removed} removed"


def explicit(store, tid, pack):
    """Only original text can be maintained automatically. An imported file stays protected."""
    slug = pack['slug']
    before = pack.get('was') or None
    profile = skills.profile_of(store, store.get_task(tid)) or ''
    if before:
        if skills.profiles().get(slug, '') not in ('', profile): return None
        profile = skills.profiles().get(slug, '')
    version = _entry(slug, before).get('revision')
    return save(store, tid, slug, pack['text'], _summary(before, pack['text']),
                before=before, expected=version, profile=profile)


def _evidence(store, tid, turn):
    # No raw tool outputs, commands, forms, clipboard, page contents, mail or attachments.
    steps = []
    if turn:
        rows = store._rows("SELECT Body FROM chatlog WHERE TaskId=? AND Parent=? AND Kind='step' ORDER BY Id DESC LIMIT 80",
                           (tid, turn))
        for row in reversed(rows):
            s = json.loads(row['Body'])
            name = str(s.get('name') or '').rsplit('__', 1)[-1]
            if name == 'add_skill': return None
            if name == 'skills':
                steps.append({'skill': (s.get('args') or {}).get('skill')})
                continue
            if s.get('k') == 'said':
                steps.append({'agent': str(s.get('text') or '')[:500]})
            elif s.get('k') == 'tool':
                steps.append({'tool': name[:80], 'status': s.get('status'), 'action': str(s.get('did') or '')[:180]})
    return steps


def _clean(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit: return ''
    value = value.strip()
    if redact.scrub(value) != value or re.search(r'@|https?://|[0-9]{6}|[<>]|\x00', value, re.I): return ''
    return value


@aiusage.named('skills.learn')
def learn(store, tid, turn, reply, judge=None):
    """A single optional, metered extraction. Updates are confined to one Markdown section."""
    if not _enabled(store, tid): return
    task = store.get_task(tid)
    if not task: return
    steps = _evidence(store, tid, turn)
    if steps is None: return
    profile = skills.profile_of(store, task) or ''
    books = skills.offered(store, profile=profile)
    catalogue, targets = [], {}
    space = 16000
    used = {skills.of_task(task), *(step['skill'] for step in steps if isinstance(step.get('skill'), str))}
    for book in sorted(books, key=lambda b: (b['slug'] not in used, -b['updated'])):
        slug, text = book['slug'], book['text']
        item = {'name': slug, 'description': book['description'][:180]}
        if (book['profile'] == profile and book['maintained_by'] == 'agent' and len(text) <= space
                and (version := _entry(slug, text).get('revision'))):
            targets[slug] = (text, version)
            item['editable'] = text
            space -= len(text)
        catalogue.append(item)
        if len(catalogue) >= 100: break
    if judge is None:
        from .llm import build_llm
        judge = build_llm(store, job='judge', task_id=tid)
    if not judge: return
    evidence = {'skills': catalogue, 'steps': steps, 'answer': reply[:6000]}
    raw = judge(shipped.prompt('skill-learn'), redact.scrub(json.dumps(evidence, ensure_ascii=False)), max_tokens=1600)
    result = json.loads(str(raw).strip().removeprefix('```json').removesuffix('```').strip())
    if not isinstance(result, dict) or result.get('action') not in ('create', 'update'): return
    slug = _clean(result.get('name'), 60)
    section = _clean(result.get('section'), 100)
    change = _clean(result.get('change'), 220)
    procedure = _clean(result.get('procedure'), 5000)
    if not all((slug, section, change, procedure)) or re.search(r'[\r\n]', section + change): return
    if re.search(r'(?m)^#', procedure): return
    before = version = None
    block = f'## {section}\n\n{procedure}\n'
    if result['action'] == 'create':
        description = _clean(result.get('description'), 350)
        if not description or slug in targets: return
        text = skills.front(slug, description) + '\n' + block
    else:
        if slug not in targets: return
        before, version = targets[slug]
        # A heading names its own section. Leave other sections and frontmatter byte-for-byte intact.
        match = list(re.finditer(r'(?mi)^## ' + re.escape(section) + r'[ \t]*\n.*?(?=^#{1,2} |\Z)', before, re.S))
        if len(match) > 1: return
        text = (before[:match[0].start()] + block + '\n' + before[match[0].end():] if match
                else before.rstrip() + '\n\n' + block)
    if not _enabled(store, tid) or (skills.profile_of(store, store.get_task(tid)) or '') != profile: return
    return save(store, tid, slug, text, change, before=before, expected=version, profile=profile)


# A CLI can report Stop more than once. Scope recent turn IDs to this store.
_recent = WeakKeyDictionary()
_jobs = Queue(maxsize=64)
_lock = threading.Lock()
_worker = None


def _drain():
    global _worker
    while True:
        try: store, tid, turn, reply = _jobs.get(timeout=30)
        except Empty:
            with _lock:
                if _jobs.empty():
                    _worker = None
                    return
            continue
        try: learn(store, tid, turn, reply)
        except Exception as e: logger.debug(f'Skill learning skipped on task {tid} ({type(e).__name__})')
        finally: _jobs.task_done()


def after_turn(store, tid, reply):
    """No second agent turn. No waiting on the model or a failed job in the answer path."""
    global _worker
    from . import demo
    if not reply or demo.enabled() or store.get_setting('skill_learning', '1') != '1': return
    turn = chatlog._newest_turn(store, tid)
    if not turn: return
    with _lock:
        recent = _recent.setdefault(store, deque(maxlen=512))
        if turn['Id'] in recent or _jobs.full(): return
        _jobs.put_nowait((store, tid, turn['Id'], reply))
        recent.append(turn['Id'])
        if _worker is None:
            _worker = threading.Thread(target=_drain, name='skill-learning', daemon=True)
            _worker.start()


def undo(store, tid: int, key: str) -> dict:
    with skills.WRITE_LOCK:
        return _undo(store, tid, key)


def _undo(store, tid: int, key: str) -> dict:
    """His Undo on the line: the skill as it was before (its old words put back), or a new one deleted. Plain code, once; the line says it.
    {'ok': True} or {'ok': False, 'why': ...}."""
    x = chatlog.get(store, int(tid), str(key))
    if not x or x.get('kind') != 'note' or not x.get('skill'): return {'ok': False, 'why': 'there is no skill change on this line'}
    if x.get('undone'): return {'ok': True, 'already': True}
    slug, cur = x['skill'], skills.read(x['skill'])
    # ...never over his own words: a skill changed since this line is his now, and Undo would throw that away
    if cur != x.get('now') or (x.get('revision') and _entry(slug, cur).get('revision') != x['revision']):
        return {'ok': False, 'why': f'the skill {slug} was changed since - nothing was undone; its page has the newer words'}
    if x.get('was') is None: skills.delete(slug)
    elif x.get('revision'):
        skills.write(slug, x['was'], agent_change='Restored the previous version')
    else:
        p = skills.path_of(slug); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(x['was'], encoding='utf-8')
    chatlog.update(store, int(tid), str(key), undone=True,
                   text=f"{'Removed the new skill' if x.get('was') is None else 'Put back the skill'} {slug} as it was")
    store.audit('skill', 0, 'learned_undone', 'owner', 'human', {'skill': slug, 'task': int(tid), 'line': key})
    return {'ok': True}
