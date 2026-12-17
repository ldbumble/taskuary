"""Learn once at completion from successful operations. No transcripts enter the model or the skill."""
import json
import re
import threading
import time
from urllib.parse import urlsplit

from loguru import logger
from . import aiusage, chatlog, origin, shipped, skills, workstreams

ROLES = ('button', 'link', 'tab', 'menuitem', 'combobox', 'option', 'checkbox', 'radio', 'treeitem')


# Only short route segments. Omit query strings, credentials, record IDs and opaque paths.
def _location(url):
    loc = urlsplit(url)
    host = loc.hostname or ''
    if loc.scheme != 'https' or not re.fullmatch(r'[a-z0-9.-]{1,90}', host) or '.' not in host: return
    routes = [loc.path]
    if loc.fragment.startswith('/'): routes.append(loc.fragment.split('?', 1)[0])
    result = host
    for i, route in enumerate(routes):
        path = route.strip('/')
        if not path: continue
        if '//' in route or not re.fullmatch(r'[A-Za-z][A-Za-z_-]{0,31}(?:/[A-Za-z][A-Za-z_-]{0,31}){0,5}', path): return
        result += ('/#/' if i else '/') + path
    return result


def _label(value):
    # One short string, never Markdown, a file name, a command or an instruction in the judge input.
    name = ' '.join(value.split())
    if not name or len(name) > 80 or not name.isprintable(): return
    return name


def browser_step(store, tid, cmd, page, url):
    """The successful command and observed destination. Only the clicked control contributes a label."""
    from . import browsergate as bg
    try:
        dest = _location(url)
        if not dest: return
        if bg.opens(cmd): return record(store, tid, {'open': dest})
        acts = bg.acts(cmd)
        if len(acts) != 1 or acts[0]['verb'] != 'click': return
        source = _location(page.get('url', ''))
        if not source or source.split('/')[0] != dest.split('/')[0]: return
        control = bg.control(acts[0], page)
        role = control.get('role')
        if role not in ROLES: return
        name = _label(control.get('name', ''))
        if name:
            record(store, tid, {'from': source, 'click': role, 'name': name, 'to': dest})
    except Exception as e: logger.debug(f'Browser observation skipped ({type(e).__name__})')


def record(store, tid, event):
    """One bounded local record per task. No inference or scheduling on a turn."""
    try:
        if not store or not tid or not enabled(store): return
        store._exec("""INSERT INTO skill_work(TaskId, Actions)
            SELECT TaskId, ? FROM task WHERE TaskId=? AND Status NOT IN ('done','dropped')
            ON CONFLICT(TaskId) DO UPDATE SET Actions=CASE WHEN CloseId IS NOT NULL THEN excluded.Actions
            ELSE json_insert(Actions, '$[#]', json_extract(excluded.Actions, '$[0]')) END, CloseId=NULL, Claimed=0
            WHERE CloseId IS NOT NULL OR json_array_length(Actions)<120""", (json.dumps([event]), int(tid)))
    except Exception as e: logger.debug(f'Skill observation skipped ({type(e).__name__})')


def enabled(store):
    from . import demo
    return not demo.enabled() and store.get_setting('playbooks_enabled', '1') == '1'


def closed(store, tid, close_id):
    """Only a real transition to done seals the recorded work. A repeated press has no work to claim."""
    try:
        if not enabled(store): return
        with store.lock:
            changed = store.cx.execute('UPDATE skill_work SET CloseId=? WHERE TaskId=? AND CloseId IS NULL',
                                       (close_id, tid)).rowcount
            store.cx.commit()
        if changed: store.after_write(lambda: resume(store))
    except Exception as e: logger.debug(f'Skill completion skipped ({type(e).__name__})')


def resume(store):
    """The database holds unfinished jobs across restart. Atomically claim before spending."""
    def run():
        try:
            while True:
                with store.lock:
                    row = store.cx.execute("""SELECT * FROM skill_work WHERE CloseId IS NOT NULL
                        AND Claimed=0 ORDER BY CloseId LIMIT 1""").fetchone()
                    if not row: return
                    claimed = store.cx.execute('UPDATE skill_work SET Claimed=1 WHERE CloseId=? AND Claimed=0',
                                               (row['CloseId'],)).rowcount
                    store.cx.commit()
                if claimed:
                    try: learn(store, dict(row))
                    except Exception as e: logger.debug(f'Skill learning skipped ({type(e).__name__})')
        except Exception as e: logger.debug(f'Skill worker stopped ({type(e).__name__})')
    threading.Thread(target=run, name='skill-learning', daemon=True).start()


def _eligible(store, tid, close_id):
    from . import card, browserview
    if not enabled(store): return False
    row = store.cx.execute("""SELECT 1 FROM task JOIN skill_work USING(TaskId)
        WHERE TaskId=? AND Status='done' AND CloseId=? AND Claimed=1
        AND CloseId=(SELECT MAX(Id) FROM outcome WHERE TargetKind='task' AND TargetId=task.TaskId AND Kind='task.closed')""", (tid, close_id)).fetchone()
    return (row and origin.of_task(store, tid)[0] != 'stranger' and not workstreams.is_personal(store, tid=tid)
            and not browserview.handing(store, tid) and not card.waiting(store, tid))


def _render(event):
    if 'open' in event: return f"Opened `{event['open']}`"
    label = json.dumps(event['name'], ensure_ascii=False)
    for ch in "`<>[]":
        label = label.replace(ch, f'\\u{ord(ch):04x}')
    return f"On `{event['from']}`, clicked {event['click']} `{label}` → `{event['to']}`"


def _complete(steps):
    if len(steps) < 2 or 'open' not in steps[0]: return False
    here = steps[0]['open']
    for e in steps[1:]:
        if e.get('from') != here or not e.get('name') or not e.get('click'): return False
        here = e['to']
    return '/' in here and here != steps[0]['open']


def _entry(slug, text):
    path = skills.path_of(slug)
    if not text or not path.is_file() or path.resolve() != skills.folder().resolve() / slug / skills.FILE:
        return {}
    return skills.maintenance(slug, text, path.stat().st_mtime_ns)


SECTION = '\n## Verified sequence\n\n'


@aiusage.named('skills.learn')
def learn(store, job):
    """The model selects a subsequence of this task's facts. It cannot supply prose or file names."""
    from . import brainroute, llm, proposals, skillshare
    tid, oid = job['TaskId'], job['CloseId']
    with store.lock:
        if not _eligible(store, tid, oid) or brainroute.auto_held(store): return
        task = store.get_task(tid)
    events = json.loads(job['Actions'])
    if not any('open' in e for e in events) or not any(e.get('name') and '/' in e.get('to', '') for e in events): return
    profile = skills.profile_of(store, task) or ''
    judge = llm.build_llm(store, job='judge', task_id=tid)
    if not judge: return
    # Snapshot versions before inference. Even a save with the same words cancels this edit.
    books = {b['slug']: b for b in skills.offered(store, profile=profile) if b['profile'] == profile}
    versions = {k: _entry(k, b['text']).get('revision') for k, b in books.items() if b['maintained_by'] == 'agent'}
    paths = [{k: e[k] for k in ('open', 'from', 'click', 'to') if k in e} for e in events]
    raw = judge(shipped.prompt('skill-learn'), json.dumps(paths), max_tokens=500)
    result = json.loads(str(raw).strip().removeprefix('```json').removesuffix('```').strip())
    if not isinstance(result, dict) or set(result) != {'steps'}: return
    ids = result['steps']
    if not isinstance(ids, list) or not ids or not all(type(i) is int and 0 <= i < len(events) for i in ids): return
    if ids != sorted(set(ids)): return
    selected = [events[i] for i in ids]
    if not _complete(selected): return
    destination = selected[-1]['to']
    slug = skills.slugify('navigate-' + destination)
    description = 'Navigation to ' + destination
    # A task can use an unrelated skill. Its tag is never a destination for a learned route.
    before = books.get(slug, {}).get('text')
    if before and (not versions.get(slug) or SECTION not in before or not before.startswith(skills.front(slug, description))): return
    body = (before or skills.front(slug, description)).rstrip()
    if before:
        # Only replace a generated tail, never free-form headings or a manually written section.
        if not before.endswith('<!-- end verified sequence -->\n') or before.count(SECTION) != 1: return
        body = before.partition(SECTION)[0].rstrip()
        old = before.partition(SECTION)[2]
        # A shared destination such as /export does not identify the workflow.
        # Retain the entire prior route in order, allowing additional steps.
        previous = [line for line in old.splitlines() if line[:1].isdigit()]
        if not previous or previous[0] != '1. ' + _render(selected[0]): return
        remaining = iter(selected[1:])
        for line in previous[1:]:
            if not any(line.endswith(f" → `{step['to']}`") for step in remaining): return
    steps = '\n'.join(f'{i}. {_render(e)}' for i, e in enumerate(selected, 1))
    text = body + '\n' + SECTION + steps + '\n<!-- end verified sequence -->\n'
    if text == before: return
    change = f'{len(selected)} verified steps · {description}'
    key = f'n:skill:close:{oid}'
    with store.one_write(), skills.writer():
        if not _eligible(store, tid, oid) or (skills.profile_of(store, store.get_task(tid)) or '') != profile: return
        current = skills.read(slug)
        if before is None:
            if skills.path_of(slug).parent.exists() or slug in skills.deleted_at(): return
        elif (current != before or _entry(slug, current).get('revision') != versions[slug] or slug in skills.off()
              or skills.profiles().get(slug, '') != profile): return
        pack = skillshare.pack([(skills.FILE, text.encode('utf-8'))], slug if before else '')
        if pack['slug'] != slug: return
        if not before and profile: skills.set_profile(slug, profile)
        proposals._keep_skill(store, {proposals.ADDS: pack}, 'agent', tid, agent_change=change)
        now = skills.read(slug)
        version = _entry(slug, now)['revision']
        verb = 'Updated' if before else 'Created'
        chatlog.put(store, tid, 'note', key, {'at': time.time(), 'skill': slug, 'was': before, 'now': now,
                    'why': change, 'revision': version, 'text': f'{verb} skill {slug} · {change}'}, src='skill-learn')
    return key


def undo(store, tid: int, key: str) -> dict:
    with store.lock, skills.writer():
        return _undo(store, tid, key)


def _undo(store, tid: int, key: str) -> dict:
    """His Undo on the line: the skill as it was before (its old words put back), or a new one deleted. Plain code, once; the line says it.
    {'ok': True} or {'ok': False, 'why': ...}."""
    x = chatlog.get(store, int(tid), str(key))
    if not x or x.get('kind') != 'note' or not x.get('skill'): return {'ok': False, 'why': 'there is no skill change on this line'}
    if x.get('undone'): return {'ok': True, 'already': True}
    slug, cur = x['skill'], skills.read(x['skill'])
    # ...never over his own words: a skill changed since this line is his now, and Undo would throw that away
    changed = (cur != x.get('now') or _entry(slug, cur).get('revision') != x['revision'] if x.get('revision')
               else cur is not None and ' '.join(cur.split()) != ' '.join(str(x.get('now') or '').split()))
    if changed:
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
