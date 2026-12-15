"""Owner-only undo for historical skill changes. Memory no longer writes skills."""
from . import chatlog, skills


def undo(store, tid: int, key: str) -> dict:
    """His Undo on the line: the skill as it was before (its old words put back), or a new one deleted. Plain code, once; the line says it.
    {'ok': True} or {'ok': False, 'why': ...}."""
    x = chatlog.get(store, int(tid), str(key))
    if not x or x.get('kind') != 'note' or not x.get('skill'): return {'ok': False, 'why': 'there is no skill change on this line'}
    if x.get('undone'): return {'ok': True, 'already': True}
    slug, cur = x['skill'], skills.read(x['skill'])
    # ...never over his own words: a skill changed since this line is his now, and Undo would throw that away
    if cur is not None and ' '.join(cur.split()) != ' '.join(str(x.get('now') or '').split()):
        return {'ok': False, 'why': f'the skill {slug} was changed since - nothing was undone; its page has the newer words'}
    if x.get('was') is None: skills.delete(slug)
    else:
        p = skills.path_of(slug); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(x['was'], encoding='utf-8')
    chatlog.update(store, int(tid), str(key), undone=True,
                   text=f"{'Removed the new skill' if x.get('was') is None else 'Put back the skill'} {slug} as it was")
    store.audit('skill', 0, 'learned_undone', 'owner', 'human', {'skill': slug, 'task': int(tid), 'line': key})
    return {'ok': True}
