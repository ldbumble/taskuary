"""Navigation for one private chat. Task actions still go through remote_assistant."""
from datetime import datetime
from functools import lru_cache

from loguru import logger

from . import funnel, lanes, railwalk


@lru_cache(maxsize=16)
def _window(window):
    if not window or window == 'off': return None
    try:
        start, end = (datetime.strptime(t.strip(), '%H:%M').time() for t in window.split('-'))
        if start == end: raise ValueError
        return start, end
    except (ValueError, AttributeError):
        logger.warning('Invalid phone quiet hours. Using Off.')
        return None


def quiet_hours(store, now=None):
    interval = _window(store.get_setting('phone_quiet_hours'))
    if not interval: return False
    start, end = interval
    clock = (now or datetime.now()).time()
    return start <= clock < end if start < end else clock >= start or clock < end


VIEWS = {
    'mine': 'Just what needs me',
    'all': 'Walk through everything',
    'approval': 'Review approvals',
    'agents': 'Check on my agents',
    'reports': 'Read my reports',
}


def filtered(store, rows, view):
    if view == 'approval':
        from . import remote_assistant as ra
        return [r for r in rows if (r.get('lane') == 'approve' or r.get('request_kind') == 'approval_needed')
                and not funnel.owed_no_draft(r) and not ra.stranger_held(store, r) and not ra.hold_line(store, r)]
    if view == 'agents': return [r for r in rows if lanes.agent_card(r)]
    if view == 'mine': return [r for r in rows if lanes.on_you(r)]
    if view == 'reports': return [r for r in rows if lanes.level_of(r) == 'reports']
    return rows


def dashboard(store):
    from . import remote_assistant as ra
    items = railwalk.full_line(funnel.pile(store).get('items') or [])
    options = []
    counts = lanes.census(items)
    for key, label in VIEWS.items():
        n = counts['on_you'] if key == 'mine' else len(filtered(store, items, key))
        if n or key == 'all':
            options.append((f'{label} · {n}', {'t': 'phone_view', 'view': key}))
    if railwalk.on(store):
        options.insert(0, ('Resume walkthrough', {'t': 'phone_nav', 'nav': 'resume'}))
    options += [('Create a task', {'t': 'phone_nav', 'nav': 'create'}), ('More options', {'t': 'menu'})]
    text = (f"{ra.greeting()} {len(items)} in your queue · {counts['on_you']} need you.\n"
            "Choose a view or type a request. Use /menu to return.")
    return ra.turn_text({'say': text, 'item': None}, store=store, extra=options)


def navigate(store, nav, item):
    from . import remote_assistant as ra
    if nav in ('menu', 'refresh'):
        return dashboard(store)
    if nav == 'create':
        store.set_setting('phone_create:' + railwalk.seat(), '1', 'assistant')
        return ra.turn_text({'say': 'What should your new to-do say? Type the task, then confirm to save it. Use /cancel to leave. No agent will start.',
                             'item': None}, store=store,
                            extra=[('Cancel', {'t': 'phone_nav', 'nav': 'menu'})])
    if nav == 'pause':
        if not (item or {}).get('key'): return dashboard(store)
        return ra.turn_text({'say': 'Paused. Your place is saved.', 'item': None}, store=store,
                            extra=[('Resume walkthrough', {'t': 'phone_nav', 'nav': 'resume'}),
                                   ('Menu', {'t': 'phone_nav', 'nav': 'menu'})])
    key = (item or {}).get('key')
    if nav == 'resume' and ra.coordinating(store): return ra._opens(store, True)          # ...where this chat stood
    if nav == 'next':
        return ra.run_act(store, {'t': 'next'}, item) if key or ra.coordinating(store) else dashboard(store)
    if nav == 'back' and ra.coordinating(store):
        from . import metawalk
        metawalk.back(store); return ra._here(store) or dashboard(store)
    if nav == 'back':
        out = railwalk.back(store, from_key=key)
        if not out.get('item'): return dashboard(store)
    elif nav == 'resume' and key:
        out = railwalk.open(store, key)
    else:
        view = railwalk.view(store) if nav == 'resume' else nav
        out = railwalk.start(store, view=view)
        if not out.get('item') and view != 'all':
            return f'Nothing waiting in {VIEWS[view]}.\n\n' + dashboard(store)
    return ra._onto(store, out.get('item')) or ra.carry_out(store, out, out.get('item'))


def draft_task(store, text):
    """Only the explicit Create prompt reaches here. Use the normal confirm/cancel operation."""
    from . import operations, remote_assistant as ra
    words = ' '.join(text.split())
    if not words or len(words) > 500:
        return navigate(store, 'create', None) if not words else ra.turn_text(
            {'say': 'Use at most 500 characters for a to-do. Nothing saved.', 'item': None}, store=store,
            extra=[('Try again', {'t': 'phone_nav', 'nav': 'create'}), ('Menu', {'t': 'phone_nav', 'nav': 'menu'})])
    op = operations.propose(store, 'task.create_from_text', 0, {'kind': 'task', 'text': words}, 'owner')
    return ra.turn_text({'say': f'Add this to your to-do list?\n{words}', 'item': None, 'proposal': op}, store=store)
