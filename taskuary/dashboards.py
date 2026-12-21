"""Dashboards: a report you LOOK at. Same sources, same schedule, same rail row - no AI at run time.

A dashboard is a report source (Channel='report') whose config is {"type": "dashboard", "title", schedule keys,
"sources": [...], "filters": {...}, "components": [...]}. Its sources are the deterministic reads a report already
makes (SQL, a sheet, a file, Taskuary's own tables); its components are PRESETS from one small library
(website/src/dashboard/), each bound to one source's columns. The AI writes the spec once, at setup (compose.py
compose_dashboard), and the owner approves it rendered over real rows. A run re-reads the sources and keeps the rows;
the page slices them - the date range and the segment filter re-slice every component, a bar drills into its rows.

The rules the presets follow (docs/notes/dashboards.md): one screen, the number first, one palette in both themes,
one axis, thin marks, recessive chrome, filters in one row above everything they scope, a table behind every chart.
"""
import json, math, re, time
from datetime import datetime, timedelta
from loguru import logger

from .processing_order import known, level
from .store import task_ref

# kind -> (bindings it cannot draw without, the width it takes on a four-column grid)
KINDS = {'stat': ((), 1), 'progress': (('target',), 1), 'line': (('x',), 2), 'area': (('x',), 2), 'bar': (('x',), 2),
         'stacked': (('x', 'series'), 2), 'pie': (('x',), 2), 'table': ((), 4), 'list': (('label',), 2),
         # ...and two that hold several: a strip of numbers (`items`, each a stat), and one chart over the days whose measure and split are
         # switched on top (`metrics`, each a source's per-day count or sum and the columns that may split it) - one card, not five alike
         'heatmap': (('x',), 4), 'compare': (('x',), 2), 'timeline': (('label',), 2),
         'kpis': (('items',), 4), 'trend': (('metrics',), 4)}
HOLDS = {'kpis': 'items', 'trend': 'metrics'}


def parts(c: dict) -> list:
    "The tiles a component draws from: itself, or each number in its strip and each measure of its chart (its `label` as a title)."
    if not isinstance(c, dict) or c.get('kind') not in HOLDS: return [c]
    return [{**{k: v for k, v in x.items() if k != 'label'}, 'title': x.get('title') or x.get('label'), 'kind': 'stat'}
            for x in c.get(HOLDS[c['kind']]) or [] if isinstance(x, dict)]
AGGS = ('count', 'sum', 'avg', 'median', 'min', 'max')
RANGES = (7, 30, 90, 0)            # days back; 0 is everything the sources returned
MAX_SOURCES, MAX_COMPONENTS, ROWS = 8, 20, 2000
COLUMN_KEYS = ('x', 'y', 'series', 'label', 'meta', 'value', 'date', 'per')


def is_dashboard(cfg) -> bool: return isinstance(cfg, dict) and cfg.get('type') == 'dashboard'
def cfg_of(src) -> dict:
    try: return json.loads((src or {}).get('ConfigJson') or '{}') or {}
    except ValueError: return {}


# ── Taskuary's own tables as rows (the demo's dashboard, and anybody's "how is my week going") ─────────────
def _since(days): return (datetime.now() - timedelta(days=max(1, int(days or 90)))).strftime('%Y-%m-%d %H:%M:%S')


def _tasks(store, days):
    """One row per task opened in the window or still open: when its ask arrived (its first mail, else when it was made)."""
    from .taskstate import standing
    rows = store._rows("""SELECT t.TaskId, t.Title, t.Kind, t.Status, t.Priority, t.CreatedAt, t.ClosedAt, t.UpdatedAt,
        (SELECT MIN(m.SentAt) FROM message m WHERE m.TaskId=t.TaskId) FirstAt
        FROM task t WHERE t.ParentId IS NULL AND (t.CreatedAt>=? OR t.Status NOT IN ('done','dropped'))
        -- the Assistant's own chat records are not work (the rail and Tasks leave them out too): the owner, 2026-10-26, found a
        -- "Taskuary guide" row on the built-in dashboard that opened an empty task
        AND COALESCE(t.SourceRef,'') NOT IN ('assistant:dock','assistant:concierge')
        ORDER BY t.TaskId DESC LIMIT ?""", (_since(days), ROWS))
    return [{'task_id': r['TaskId'], 'ref': task_ref(r['TaskId']), 'title': r['Title'] or '', 'kind': r['Kind'] or 'general',
             'status': r['Status'] or 'open', 'state': 'closed' if r['Status'] in ('done', 'dropped') else 'open',
             'priority': level(r['Priority']), 'arrived': (a := str(r['FirstAt'] or r['CreatedAt'] or '')[:10]),
             # a task closed before ClosedAt was stamped on every close says when it was last touched instead
             'closed': str(r['ClosedAt'] or (r['UpdatedAt'] if r['Status'] in ('done', 'dropped') else '') or '')[:10], 'waiting': _waited(a),
             # ...whose move it is, as the rail says it (taskstate.standing): an open task is not his by being open (walk 20)
             'waits_on': '' if r['Status'] in ('done', 'dropped') else standing(store, r['TaskId'])['waits_on'] or ''}
            for r in rows]


def _waited(day) -> str:
    """How long since the ask arrived, as a person says it - a list's meta line under "waiting longest"."""
    try: n = (datetime.now().date() - datetime.strptime(day, '%Y-%m-%d').date()).days
    except ValueError: return ''
    return 'today' if n <= 0 else 'yesterday' if n == 1 else f'{n} days' if n < 60 else f'{n // 30} months'


def _mail(store, days):
    """One row per message that came IN (not the reports' own rows): its day, channel and sender."""
    rows = store._rows("""SELECT MessageId, TaskId, Channel, SentAt, FromName, FromEmail, SourceName FROM message
        WHERE IFNULL(Direction,'in')='in' AND Channel<>'report' AND Status<>'context' AND SentAt>=? ORDER BY SentAt DESC LIMIT ?""",
                       (_since(days), ROWS))
    return [{'message_id': r['MessageId'], 'task_id': r['TaskId'], 'day': str(r['SentAt'] or '')[:10], 'channel': r['Channel'] or 'email',
             'sender': r['FromName'] or r['SourceName'] or r['FromEmail'] or '', 'became_task': 'yes' if r['TaskId'] else 'no'} for r in rows]


# the stages an ask passes, in order: a message is counted at every stage it reached, so the funnel's bars only ever step down
STAGES = ('Came in', 'Triaged', 'On a task', 'Task closed')
_JUDGED = """EXISTS (SELECT 1 FROM route r WHERE r.MessageId=m.MessageId AND r.ParseError IS NULL
    AND IFNULL(r.Reason,'') NOT LIKE 'awaiting AI triage%' AND IFNULL(r.Reason,'') NOT LIKE '%triage failed (%'
    AND IFNULL(r.Reason,'') NOT LIKE 'AI triage returned an answer it could not read%')"""


def _flow(store, days):
    """How far what came in got: one row per message per stage it reached (STAGES) - came in, triaged (a verdict, not a failure
    or a wait for an AI), on a task, its task closed. A bar over `stage` is the funnel; `channel` slices it like the mail."""
    rows = store._rows(f"""SELECT m.MessageId, m.TaskId, m.Channel, m.SentAt, t.Status TaskStatus, (m.TaskId IS NOT NULL OR {_JUDGED}) Judged
        FROM message m LEFT JOIN task t ON t.TaskId=m.TaskId
        WHERE IFNULL(m.Direction,'in')='in' AND m.Channel<>'report' AND m.Status<>'context' AND m.SentAt>=? ORDER BY m.SentAt DESC LIMIT ?""",
                       (_since(days), ROWS))
    out = []
    for r in rows:
        reached = 1 + bool(r['Judged']) + bool(r['TaskId']) + (bool(r['TaskId']) and r['TaskStatus'] in ('done', 'dropped'))
        base = {'message_id': r['MessageId'], 'task_id': r['TaskId'], 'day': str(r['SentAt'] or '')[:10], 'channel': r['Channel'] or 'email'}
        out += [{**base, 'stage': st} for st in STAGES[:reached]]
    return out


# how an agent's session ended, by its last word (workerstate.KINDS): a turn that ended with the agent at its prompt waits on the
# owner, as an open request does - only an explicit finish is "finished". The older run table's statuses read the same way.
OUTCOME = {'finished': 'finished', 'done': 'finished', 'failed': 'failed', 'stopped': 'stopped', 'disconnected': 'stopped',
           'turn_end': 'waiting on you', 'input_needed': 'waiting on you', 'approval_needed': 'waiting on you', 'stalled': 'waiting on you'}


def _agent_runs(store, days):
    """One row per agent session: the day it started, the agent, how it ended (outcome) and the minutes to its last word. A session
    is its worker events (workerstate.record - every CLI's hooks write them); the older `run` table's rows ride along."""
    since = _since(days)
    rows = store._rows("""SELECT e.TaskId, e.Sid, e.Started, l.Kind, t.Assignee,
        (SELECT tr.Agent FROM transcript tr WHERE tr.Sid=e.Sid AND IFNULL(tr.Agent,'')<>'' ORDER BY tr.TranscriptId DESC LIMIT 1) Agent,
        (julianday(l.CreatedAt)-julianday(e.Started))*1440 Mins
        FROM (SELECT TaskId, Sid, MIN(CreatedAt) Started, MAX(Id) LastId FROM worker_event WHERE CreatedAt>=? AND Kind NOT IN ('floor_denied', 'idled')
              GROUP BY TaskId, Sid) e JOIN worker_event l ON l.Id=e.LastId LEFT JOIN task t ON t.TaskId=e.TaskId
        ORDER BY e.Started DESC LIMIT ?""", (since, ROWS))
    out = []
    for r in rows:
        who = r['Agent'] or (str(r['Assignee'])[6:] if str(r['Assignee'] or '').startswith('agent:') else '') or 'agent'
        end = OUTCOME.get(r['Kind'], 'working')
        out.append({'run_id': r['Sid'], 'task_id': r['TaskId'], 'ref': task_ref(r['TaskId']) if r['TaskId'] else '', 'day': str(r['Started'] or '')[:10],
                    'agent': who, 'status': r['Kind'] or 'working', 'outcome': end,
                    'minutes': round(max(0.0, r['Mins']), 1) if r['Mins'] is not None and end != 'working' else None})
    for r in store._rows("""SELECT RunId, TaskId, AgentName, Status, StartedAt, (julianday(FinishedAt)-julianday(StartedAt))*1440 Mins
                            FROM run WHERE StartedAt>=? ORDER BY RunId DESC LIMIT ?""", (since, ROWS)):
        st = r['Status'] or 'running'
        out.append({'run_id': r['RunId'], 'task_id': r['TaskId'], 'ref': task_ref(r['TaskId']) if r['TaskId'] else '', 'day': str(r['StartedAt'] or '')[:10],
                    'agent': r['AgentName'] or 'agent', 'status': st, 'outcome': OUTCOME.get(st, 'working'),
                    'minutes': round(r['Mins'], 1) if r['Mins'] is not None else None})
    return sorted(out, key=lambda x: x['day'], reverse=True)[:ROWS]


def _replies(store, days):
    """One row per reply the owner decided: how many hours from the ask arriving to the answer."""
    rows = store._rows("""SELECT r.ReviewId, r.TaskId, r.Status, r.DecidedAt, m.SentAt, m.Channel,
        (julianday(r.DecidedAt)-julianday(m.SentAt))*24 Hrs FROM review r JOIN message m ON m.MessageId=r.MessageId
        WHERE r.DecidedAt IS NOT NULL AND r.DecidedAt>=? AND r.Kind NOT IN ('action','slot','escalation') ORDER BY r.ReviewId DESC LIMIT ?""",
                       (_since(days), ROWS))
    return [{'task_id': r['TaskId'], 'day': str(r['DecidedAt'] or '')[:10], 'channel': r['Channel'] or 'email', 'status': r['Status'],
             'hours': round(max(0.0, r['Hrs']), 1) if r['Hrs'] is not None else None} for r in rows]


def _ai_usage(store, days):
    from . import aiusage
    return aiusage.dataset(store, days)


DATASETS = {'tasks': (_tasks, 'task_id, ref, title, kind, status, state (open|closed), priority (regular|important|urgent), arrived (date), closed (date), '
                             'waiting (how long since it arrived, in words), waits_on (you|them|agent|blank - whose move it is now)'),
            'mail': (_mail, 'message_id, task_id, day (date), channel, sender, became_task (yes|no)'),
            'flow': (_flow, 'message_id, task_id, day (date), channel, stage (Came in|Triaged|On a task|Task closed - one row per stage reached)'),
            'agent_runs': (_agent_runs, 'run_id, task_id, ref, day (date), agent, status, outcome (finished|failed|stopped|waiting on you|working), minutes'),
            'replies': (_replies, 'task_id, day (date the reply was decided), channel, status, hours (ask to answer)'),
            'ai_usage': (_ai_usage, 'day (date), task_id (agent runs only), kind (agent run|one call), job, '
                                    'who (Triage|Advisor|Tasks|Assistant|Other - who the AI worked for), what (the job in words), brain, model, connection (Subscription|HIPAA AI|API|Local), '
                                    'cost (US dollars; blank where none is known), billing (reported|priced|plan|local|unknown - how the cost is known), '
                                    'tier (quick|normal|hard|as set), calls, tokens_in, cached, tokens_out, tokens (in + out), seconds, minutes')}


# ── the built-in dashboard: what the End of day checkup is to reports. Every install gets it (store.SEEDED_REPORTS), and New
# dashboard offers it again in one press. It reads ONLY this app's own tables, so it draws for anybody, with nothing connected.
# ONE STORY, NOT A WALL OF CHARTS (the owner, 2026-11-25: "bad design. the same chart a bunch of times ... It should be a coherent dashboard
# trying to say something"): what the week was, in five numbers; every day of it in one chart whose measure and split are switched on top;
# how what came in became done; what is waiting on him; and what the AI cost (2026-11-24: "spend is cost, not tokens" - aiusage.cost).
# Nothing is said twice, and a tile that served no story went (who writes most, open work by kind, the four per-day charts the one replaced).
_own = lambda key, label, dataset, date: {'key': key, 'label': label, 'type': 'taskuary_data', 'dataset': dataset, 'days': 90, 'date': date}
_WHO = ['Triage', 'Advisor', 'Tasks', 'Assistant', 'Other']
_yours = {'waits_on': 'you'}
GLANCE = {'type': 'dashboard', 'title': 'Taskuary at a glance', 'daily_at': '07:00',
          'sources': [_own('mail', 'What came in', 'mail', 'day'), _own('flow', 'How far it got', 'flow', 'day'),
                      _own('tasks', 'Tasks', 'tasks', 'arrived'), _own('closed', 'Tasks closed', 'tasks', 'closed'),
                      _own('agents', 'Agent sessions', 'agent_runs', 'day'), _own('replies', 'Replies', 'replies', 'day'),
                      _own('ai', 'AI used', 'ai_usage', 'day')],
          'filters': {'range': 7, 'segment': 'channel'},
          'components': [
              # the answer first: what came in, what became work, what got done, what waits on him, and what the AI cost
              {'kind': 'kpis', 'title': 'Work overview', 'said': 'What came in, what became work, what got done, what waits on me and how many AI tokens we used',
               'w': 4, 'items': [
                   {'title': 'Came in', 'source': 'mail', 'agg': 'count'},
                   {'title': 'Became work', 'source': 'tasks', 'agg': 'count', 'good': 'up'},
                   {'title': 'Done', 'source': 'closed', 'agg': 'count', 'where': {'status': 'done'}, 'good': 'up'},
                   {'title': 'Waiting on you', 'source': 'tasks', 'agg': 'count', 'where': _yours, 'range': False, 'good': 'down'},
                   {'title': 'AI tokens', 'source': 'ai', 'agg': 'sum', 'y': 'tokens', 'good': 'none',
                    'also': [{'label': name, 'agg': 'sum', 'y': 'tokens', 'where': {'connection': name}}
                             for name in ('Subscription', 'HIPAA AI', 'API', 'Local')] + [
                             {'label': 'API estimate', 'agg': 'sum', 'y': 'cost', 'unit': '$', 'where': {'connection': 'API'}},
                             {'label': 'HIPAA AI reported', 'agg': 'sum', 'y': 'cost', 'unit': '$', 'where': {'connection': 'HIPAA AI'}},
                             {'label': 'unpriced API tokens', 'agg': 'sum', 'y': 'tokens', 'where': {'connection': 'API', 'billing': 'unknown'}}]}]},
              # ...every day of it in ONE chart: the measure and what splits it switched on top, the rest the same shape
              {'kind': 'trend', 'title': 'Day by day', 'said': 'Each day: what came in, the work done, agent sessions, API estimates or AI tokens, split',
               'w': 4, 'metrics': [
                   {'label': 'Came in', 'source': 'mail', 'agg': 'count', 'splits': [['channel', 'channel']]},
                   {'label': 'Work done', 'source': 'closed', 'agg': 'count', 'where': {'state': 'closed'}, 'splits': [['outcome', 'status']],
                    'order': ['done', 'dropped']},
                   {'label': 'Agent sessions', 'source': 'agents', 'agg': 'count', 'splits': [['outcome', 'outcome']]},
                   {'label': 'AI tokens', 'source': 'ai', 'agg': 'sum', 'y': 'tokens',
                    'splits': [['connection', 'connection'], ['who', 'who'], ['model', 'model']], 'order': _WHO},
                   {'label': 'API estimate', 'source': 'ai', 'agg': 'sum', 'y': 'cost', 'unit': '$', 'where': {'connection': 'API'},
                    'splits': [['who', 'who'], ['model', 'model']], 'order': _WHO}]},
              # ...how what came in became done - the bridge from the volume to the outcome - beside what is waiting on him
              {'kind': 'list', 'title': 'Waiting on you', 'said': 'The open tasks that have waited longest on me, with how long, at most 6',
               'source': 'tasks', 'label': 'title', 'meta': 'waiting', 'where': _yours, 'range': False, 'sort': 'arrived', 'limit': 6, 'w': 2},
              {'kind': 'timeline', 'title': 'Recently completed', 'said': 'Work marked done by day, newest first',
               'source': 'closed', 'label': 'title', 'meta': 'ref', 'where': {'status': 'done'}, 'limit': 6, 'w': 2},
              {'kind': 'heatmap', 'title': 'Inbox activity', 'said': 'When messages arrived, by channel and day',
               'source': 'mail', 'x': 'channel', 'agg': 'count', 'w': 4},
              {'kind': 'bar', 'title': 'From mail to done', 'said': 'How far what came in got, stage by stage, each as a share of what came in',
               'source': 'flow', 'x': 'stage', 'order': list(STAGES), 'share': True, 'w': 2},
              {'kind': 'compare', 'title': 'Agent outcomes', 'said': 'Compare session outcomes with the previous period',
               'source': 'agents', 'x': 'outcome', 'agg': 'count', 'limit': 6, 'w': 2},
              {'kind': 'pie', 'title': 'AI tokens by activity', 'said': 'Token use across all connections by activity',
               'source': 'ai', 'x': 'who', 'agg': 'sum', 'y': 'tokens', 'order': _WHO, 'w': 2},
              {'kind': 'kpis', 'title': 'Per piece of work', 'said': 'Agent tokens per task, session length and reply time',
               'w': 2, 'items': [
                   {'title': 'Tokens per task', 'source': 'ai', 'agg': 'sum', 'y': 'tokens', 'per': 'task_id', 'where': {'kind': 'agent run'},
                    'good': 'none'},
                   {'title': 'Agent session', 'source': 'agents', 'agg': 'median', 'y': 'minutes', 'unit': 'min', 'good': 'none'},
                   {'title': 'Your reply', 'source': 'replies', 'agg': 'median', 'y': 'hours', 'unit': 'h', 'good': 'down'}]}]}
# A SAVED BUILT-IN NOBODY EDITED FOLLOWS THE BUILT-IN: the print of every earlier GLANCE's tiles (glance_print), read off this file's history -
# the copy from before the AI tiles, the one they were added to the end of (2026-11-06), moved up (2026-11-07), the token and dollar layouts of
# 2026-11-24. It replaces the once-only migrations that added and moved the AI tiles. An edited copy keeps its own.
GLANCE_WAS = ('ee4598be5e96', '41927d8d3f03', '724ff7395bdd', '244ba8c05e99', '4b0277c8fdfb', 'c7fb8ddf003e', 'a0db3de55aba')


def glance_print(comps) -> str:
    import hashlib
    return hashlib.sha1(json.dumps([{k: v for k, v in c.items() if k not in ('said', 'source')} for c in comps if isinstance(c, dict)],
                                   sort_keys=True).encode()).hexdigest()[:12]


def migrate_glance(store) -> int:
    """Every saved Taskuary at a glance still drawn as an earlier version drew it becomes today's, its schedule and filters kept."""
    n = 0
    for src in store.list_sources(active_only=False):
        cfg = cfg_of(src)
        if src.get('Channel') != 'report' or not is_dashboard(cfg): continue
        comps = cfg.get('components') or []
        if glance_print(comps) not in GLANCE_WAS:
            # The previous layout also allowed per-tile source and sentence edits.
            # Only upgrade an exact match, including those fields and the data bindings.
            import hashlib
            if cfg.get('sources') != GLANCE['sources'] or hashlib.sha256(json.dumps(comps, sort_keys=True).encode()).hexdigest() not in (
                    'd506378502da418b778b5e032ec1d8dde7a6e875aad3f23614a8eaef8844ad1b',
                    'caa070a483a2d33805def2f38c283daa1a6c36d8beba7436cd0841129d60f562'): continue
        store.save_source({'SourceId': src['SourceId'], 'ConfigJson': json.dumps({**cfg, 'sources': GLANCE['sources'], 'components': GLANCE['components']})}, 'migrate')
        n += 1
    return n


TEMPLATES = {'glance': {'title': GLANCE['title'], 'config': GLANCE,
                        'explain': 'What came in and from where, how far it got, what is still open, how fast you answer and what your '
                                   'agents did - from this app\'s own records, so there is nothing to connect.'}}


# ── A TILE IS ONE SENTENCE (the owner, 2026-11-06, of the field grid that set a component up: "it's not generalized ... maybe we
# should just use text to say what it shows"). The owner writes what a tile shows; the AI binds it to the sources' real columns once
# (compose.compose_tile) and the sentence stays on the tile as its `said`. A tile saved before then gets one written from its config.
TILE_KEYS = ('kind', 'title', 'said', 'source', 'agg', 'y', 'per', 'also', 'where', 'range', 'good', 'unit', 'target', 'x', 'series', 'limit', 'order', 'share',
             'label', 'meta', 'sort', 'columns', 'w')
_AGG_SAID = {'sum': 'the total', 'avg': 'the average', 'median': 'the median', 'min': 'the lowest', 'max': 'the highest'}
def _col(k): return str(k or '').replace('_', ' ').strip()


def describe(c: dict, spec: dict = None) -> str:
    """A plain sentence for a tile from its config alone - what a person would have written for it. No AI: deterministic."""
    src, k, agg = _col(source_of(spec, c.get('source')).get('label') or c.get('source')) or 'rows', c.get('kind'), c.get('agg') or 'count'
    src = src[:1].lower() + src[1:] if src[1:2].islower() else src           # "Tasks" reads tasks mid-sentence, "AI used" stays
    what = f'the count of {src}' if agg == 'count' else f"{_AGG_SAID.get(agg, agg)} {_col(c.get('y'))} of {src}"
    head = (f"{what} per {_col(c.get('x'))}" if k in ('line', 'area', 'bar') else
            f"{what} per {_col(c.get('x'))}, split by {_col(c.get('series'))}" if k == 'stacked' else
            f'a table of {src}' + (f": {', '.join(map(_col, c['columns']))}" if c.get('columns') else '') if k == 'table' else
            f"a list of {src}, each reading its {_col(c.get('label'))}" + (f" with its {_col(c['meta'])} under it" if c.get('meta') else '') if k == 'list'
            else what)
    if k == 'compare': head = f"{what} by {_col(c.get('x'))} compared with the previous period"
    if k == 'heatmap': head = f"{what} by {_col(c.get('x'))} over time"
    if k == 'timeline': head = f"Recent {_col(c.get('label'))} from {src} by day"
    if (w := c.get('where')) and isinstance(w, dict): head += ' where ' + ' and '.join(f'{_col(a)} is {b}' for a, b in w.items())
    r = c.get('range')
    if r is False: head += ' right now'
    elif isinstance(r, int) and not isinstance(r, bool): head += f' in the last {r} days'
    more, lim, srt = [], c.get('limit'), str(c.get('sort') or '')
    if k in ('line', 'area'): more.append('as a line' if k == 'line' else 'as an area')
    if k == 'stacked': more.append('stacked')
    if c.get('order'): more.append('in the order ' + ', '.join(map(str, c['order'])))
    if c.get('share'): more.append('each as a share of the first')
    if srt: more.append(f"sorted by {_col(srt.lstrip('-'))}" + (', highest first' if srt.startswith('-') else ''))
    if lim: more.append(f'top {lim}' if k == 'bar' else f'at most {lim}')
    if k == 'progress' and c.get('target') is not None: more.append(f"toward a target of {c['target']}")
    if c.get('good') in ('up', 'down'): more.append('higher is better' if c['good'] == 'up' else 'lower is better')
    t = ', '.join([head, *more])
    return t[:1].upper() + t[1:]


# the built-in tiles keep the sentences written for them by hand, matched by what they are (a saved copy's AI source may be renamed)
def _bare(c): return json.dumps({k: v for k, v in c.items() if k not in ('said', 'source')}, sort_keys=True)
_GLANCE_SAID = {_bare(c): c['said'] for c in GLANCE['components']}


def with_said(spec: dict) -> dict:
    """The spec with every tile carrying its sentence: the one it has, the built-in one's, or one described from its config."""
    if not is_dashboard(spec) or all(not isinstance(c, dict) or c.get('said') for c in spec.get('components') or []): return spec
    return {**spec, 'components': [{**c, 'said': _GLANCE_SAID.get(_bare(c)) or describe(c, spec)} if isinstance(c, dict) and not c.get('said') else c
                                   for c in spec.get('components') or []]}


def _dataset_columns(name) -> list:
    """The columns a Taskuary dataset returns, read from what DATASETS says of it - for a source that has no rows yet."""
    return [w.strip() for w in re.sub(r'\([^)]*\)', '', DATASETS[name][1]).split(',') if w.strip()] if name in DATASETS else []


def seen_columns(spec: dict, data: dict = None) -> dict:
    """{source key: {'columns': [...], 'values': {column: [values]}}} - what a sentence may be bound to: each source's real columns
    (the rows it returned, else what its Taskuary dataset returns), and the values a short column takes, so a "where" matches them."""
    out, got = {}, (data or {}).get('sources') or {}
    for i, s in enumerate(spec.get('sources') or [], 1):
        if not isinstance(s, dict): continue
        rows = (got.get(k := _key(s, i)) or {}).get('rows') or []
        cols = list(dict.fromkeys(c for r in rows[:200] for c in r)) or (_dataset_columns(s.get('dataset')) if s.get('type') == 'taskuary_data' else [])
        vals = {}
        for c in cols:
            vs = list(dict.fromkeys(str(r[c]) for r in rows if r.get(c) not in (None, '')))
            if vs: vals[c] = vs if len(vs) <= 12 else [*vs[:3], '...']
        out[k] = {'columns': cols, 'values': vals}
    return out


def check_tile(spec: dict, c, seen: dict = None) -> tuple:
    """(the tile, '') or (None, why): one component held to the spec's own check (validate) and, where a source's columns are known,
    bound only to columns it has. Keys no preset reads are dropped."""
    if not isinstance(c, dict): return None, 'the answer was not a tile'
    c = {k: v for k, v in c.items() if k in TILE_KEYS}
    ok, why = validate({'title': 'tile', 'sources': spec.get('sources') or [], 'components': [c]})
    if not ok: return None, why
    name = c.get('title') or c['kind']
    cols = set(((seen or {}).get(c['source']) or {}).get('columns') or [])
    if cols:
        want = [c[k] for k in COLUMN_KEYS if isinstance(c.get(k), str) and c.get(k)] + list(c.get('columns') or []) + list((c.get('where') or {}).keys())
        if c.get('sort'): want.append(str(c['sort']).lstrip('-'))
        if miss := sorted({w for w in want if w not in cols}):
            label = source_of(spec, c['source']).get('label') or c['source']
            return None, f"{name}: {label} has no column {', '.join(miss)} - it has {', '.join(sorted(cols))}"
    return c, ''


# a sentence read again and again reads the same rows: a source is run once per few minutes, not once per sentence
_PEEKED, PEEK_FOR = {}, 300


def peek(store, spec: dict) -> dict:
    """The rows a sentence is bound against (collect), kept a few minutes per set of sources."""
    sig, now = (id(store), json.dumps(spec.get('sources') or [], sort_keys=True, default=str)), time.monotonic()
    if (hit := _PEEKED.get(sig)) and now - hit[0] < PEEK_FOR: return hit[1]
    data = collect(store, {'sources': spec.get('sources') or []})
    for k in [k for k, (t, _) in _PEEKED.items() if now - t >= PEEK_FOR] + list(_PEEKED)[:max(0, len(_PEEKED) - 7)]: _PEEKED.pop(k, None)
    _PEEKED[sig] = (now, data)
    return data

def templates() -> list: return [{'key': k, 'title': t['title'], 'explain': t['explain']} for k, t in TEMPLATES.items()]
def template(key) -> dict | None: return json.loads(json.dumps(TEMPLATES[key])) if key in TEMPLATES else None      # a copy: never the shared spec


def run_taskuary_data(cfg):
    """{"dataset": "tasks|mail|flow|agent_runs|replies|ai_usage", "days": 90} - Taskuary's own tables as plain rows, no AI: tasks (task_id,
    ref, title, kind, status, state, priority, arrived, closed, waiting), mail (day, channel, sender, became_task), flow (day,
    channel, stage), agent_runs (day, agent, outcome, minutes), replies (day, channel, hours). The rows a dashboard draws from. `store` arrives via resolve_cfg."""
    from .reports import rows_out, row_limit
    name = str(cfg.get('dataset') or '').strip()
    if name not in DATASETS: raise ValueError(f"no Taskuary dataset called {name!r} - choose one of {', '.join(DATASETS)}")
    rows = DATASETS[name][0](cfg['store'], cfg.get('days') or 90)
    lim, mine = row_limit(cfg)
    return rows_out(rows, lim, unit=name.replace('_', ' '), mine=mine)


# A SAVED DASHBOARD SPEAKS THE THREE PRIORITIES TOO (the owner, 2026-10-25: migrate saved filters on high/normal/low): the tasks rows say
# regular / important / urgent now, so a component cut on `priority: high` would draw empty and an `order` of the old four would draw
# bars nobody has. Only Taskuary's own tasks rows are read this way - a SQL table's or a sheet's priority column is its own vocabulary.
def _own_tasks(spec) -> set: return {_key(s, i) for i, s in enumerate(spec.get('sources') or [], 1)
                                     if isinstance(s, dict) and s.get('type') == 'taskuary_data' and s.get('dataset') == 'tasks'}


def three_priorities(spec: dict) -> dict:
    """The spec with every priority it cuts or orders Taskuary's tasks on said in the three words; the same spec when nothing changed."""
    if not is_dashboard(spec) or not (own := _own_tasks(spec)): return spec
    out = json.loads(json.dumps(spec))
    for c in out.get('components') or []:
        if not isinstance(c, dict) or c.get('source') not in own: continue
        w = c.get('where')
        if isinstance(w, dict) and known(w.get('priority')): w['priority'] = level(w['priority'])
        if 'priority' in (c.get('x'), c.get('series')) and isinstance(c.get('order'), list):
            c['order'] = list(dict.fromkeys(level(v) if known(v) else v for v in c['order']))     # low and normal both land on regular
    return out


def migrate_priorities(store) -> int:
    """Every saved dashboard, once each: how many changed (0 when none needed it - a second run is a no-op)."""
    n = 0
    for src in store.list_sources(active_only=False):
        cfg = cfg_of(src)
        if (new := three_priorities(cfg)) != cfg: store.save_source({'SourceId': src['SourceId'], 'ConfigJson': json.dumps(new)}, 'migrate'); n += 1
    return n


# ── the spec ────────────────────────────────────────────────────────────────────────────────
def _key(s, i): return str(s.get('key') or f's{i}').strip()


def source_of(spec: dict, key) -> dict:
    """The source a tile's `source` names - by the name validate gives it (_key), so one saved without a key is still s1."""
    return next((s for i, s in enumerate((spec or {}).get('sources') or [], 1) if isinstance(s, dict) and _key(s, i) == key), {})


def keyed(spec: dict) -> dict:
    """The spec with every source carrying the name its tiles bind to - what is kept, so the page reads the name the check read."""
    if not isinstance(spec, dict) or not isinstance(spec.get('sources'), list): return spec
    return {**spec, 'sources': [{**s, 'key': _key(s, i)} if isinstance(s, dict) else s for i, s in enumerate(spec['sources'], 1)]}


# A DASHBOARD SOURCE'S `key` IS ITS OWN NAME (what a component reads), and one executor reads a `key` of its own: an S3 source's object
# path (aws.run_s3_object). On a dashboard that path is `object_key`, handed to the executor as its `key` at run time; a report's S3
# source is untouched. A dashboard saved before this held the path in `key` itself - a key shaped like a path (a / or a .) still
# reads as one, and the names this app gives a source (s1, tasks, mail) never are.
OWN_KEYS = {'s3_object': 'object_key'}


def run_cfg(s: dict) -> dict:
    """The config a dashboard source's executor is handed: its own name dropped, a field it renamed (OWN_KEYS) put back as `key`."""
    out = {k: v for k, v in s.items() if k != 'key'}
    own = OWN_KEYS.get(s.get('type'))
    if own:
        path = out.pop(own, None) or (s.get('key') if '/' in str(s.get('key') or '') or '.' in str(s.get('key') or '') else None)
        if path: out['key'] = path
    return out


def validate(spec: dict, store=None) -> tuple:
    """(ok, why). The shape only - every source a known, connected type with what it needs (compose.validate_source),
    every component a preset bound to a source the spec has. Whether the COLUMNS exist is the data's to say (problems)."""
    if not isinstance(spec, dict): return False, 'the dashboard is not a spec'
    if not str(spec.get('title') or '').strip(): return False, 'the dashboard has no title'
    srcs, comps = spec.get('sources'), spec.get('components')
    if not isinstance(srcs, list) or not srcs: return False, 'the dashboard reads no source'
    if len(srcs) > MAX_SOURCES: return False, f'at most {MAX_SOURCES} sources'
    keys = [_key(s, i) for i, s in enumerate(srcs, 1) if isinstance(s, dict)]
    if len(keys) != len(srcs) or len(set(keys)) != len(keys): return False, 'every source needs its own key'
    if store is not None:
        from .compose import validate_source
        for s in srcs:
            ok, why = validate_source(store, run_cfg(s))
            if not ok: return False, why
    if not isinstance(comps, list) or not comps: return False, 'the dashboard shows nothing - it has no components'
    if len(comps) > MAX_COMPONENTS: return False, f'at most {MAX_COMPONENTS} components - one screen'
    for n, top in enumerate(comps, 1):
        if not isinstance(top, dict): return False, f'component {n} is not a component'
        if top.get('kind') in HOLDS:
            held = top.get(HOLDS[top['kind']])
            if not isinstance(held, list) or not held or not all(isinstance(x, dict) for x in held):
                return False, f"{top.get('title') or f'component {n}'}: a {top['kind']} needs its {HOLDS[top['kind']]}, a list"
            if top['kind'] == 'trend' and not all(isinstance(m.get('splits'), list) and m['splits'] and all(isinstance(s, list) and len(s) == 2 for s in m['splits'])
                                                  for m in held):
                return False, f"{top.get('title') or f'component {n}'}: each measure's \"splits\" is a list of [label, column]"
        if top.get('w') is not None and top['w'] not in (1, 2, 3, 4): return False, f"{top.get('title') or f'component {n}'}: \"w\" is 1 to 4 columns"
        for c in parts(top):
            if c.get('kind') in ('heatmap', 'compare', 'timeline'):
                date = source_of(spec, c.get('source')).get('date')
                if not isinstance(date, str) or not date.strip() or c.get('range') is False:
                    return False, f"{c['kind']} needs a dated source and a date range"
                field = 'label' if c['kind'] == 'timeline' else 'x'
                if not isinstance(c.get(field), str) or not c[field].strip():
                    return False, f"{c['kind']} needs a column name for {field}"
                if c.get('kind') != 'timeline' and c.get('agg', 'count') not in ('sum', 'count'):
                    return False, f"{c['kind']} supports count or sum"
            if why := _part_why(c, c.get('title') or top.get('title') or f'component {n}', keys): return False, why
    if not isinstance(spec.get('filters') or {}, dict): return False, 'the filters are name: value pairs, such as range: 30'
    rng = (spec.get('filters') or {}).get('range')
    if rng is not None and (isinstance(rng, bool) or _num(rng) not in RANGES): return False, f'the date range is one of {", ".join(map(str, RANGES))} days'
    return True, ''


def _part_why(c: dict, name: str, keys: list) -> str:
    "Why one tile (or one part of a strip or a chart) cannot draw - '' when it can."
    if c.get('kind') not in KINDS: return f"{name}: {c.get('kind')!r} is not a preset ({', '.join(KINDS)})"
    if c.get('source') not in keys: return f"{name}: it reads {c.get('source')!r}, which is not one of the sources"
    miss = [k for k in KINDS[c['kind']][0] if c.get(k) in (None, '')]
    if miss: return f"{name}: a {c['kind']} needs {' and '.join(miss)}"
    agg = c.get('agg') or 'count'
    if agg not in AGGS: return f"{name}: {agg!r} is not one of {', '.join(AGGS)}"
    if agg != 'count' and not c.get('y'): return f'{name}: a {agg} needs the column it adds up (y)'
    if c.get('where') is not None and not isinstance(c['where'], dict): return f'{name}: "where" is column: value pairs'
    r = c.get('range')
    if r is not None and r is not False and (isinstance(r, bool) or r not in RANGES[:-1]):
        return f'{name}: its own "range" is false (what is true now) or one of {", ".join(map(str, RANGES[:-1]))} days'
    if c.get('order') is not None and not isinstance(c['order'], list): return f'{name}: "order" is a list of its x values'
    if c.get('per') is not None and not (isinstance(c['per'], str) and c['per']): return f'{name}: "per" is the column it averages over'
    if c.get('also') is not None and not (isinstance(c['also'], list) and all(isinstance(a, dict) and a.get('label') and (a.get('agg') or 'count') in AGGS
                                                                            for a in c['also'])):
        return f'{name}: "also" is a list of figures, each a label and its own agg, y and where'
    for k in ('target', 'limit'):
        if c.get(k) is not None and (isinstance(c[k], bool) or _num(c[k]) is None): return f'{name}: "{k}" is a number'
    if c.get('w') is not None and c['w'] not in (1, 2, 3, 4): return f'{name}: "w" is 1 to 4 columns'
    if c.get('columns') is not None and not isinstance(c['columns'], list): return f'{name}: "columns" is a list'
    return ''


def problems(spec: dict, data: dict) -> list:
    """What would draw empty: a component bound to a column its source never returned, or a source that failed."""
    out, srcs = [], (data or {}).get('sources') or {}
    for k, d in srcs.items():
        if d.get('failed'): out.append(f"{d.get('label') or k}: {d.get('error') or 'could not be read'}")
    for c in (x for top in spec.get('components') or [] for x in parts(top)):
        d = srcs.get(c.get('source')) or {}
        if d.get('failed') or not d.get('rows'): continue
        cols = set(d.get('columns') or [])
        want = [c[k] for k in COLUMN_KEYS if isinstance(c.get(k), str) and c.get(k)] + list(c.get('columns') or []) + list((c.get('where') or {}).keys())
        want += [s[1] for s in c.get('splits') or [] if isinstance(s, list) and len(s) == 2]
        if (date := source_of(spec, c.get('source')).get('date')): want.append(date)
        miss = sorted({w for w in want if w not in cols})
        if miss: out.append(f"{c.get('title') or c['kind']}: no column {', '.join(miss)} in {d.get('label') or c['source']}")
    return out


def rows_of(body: str) -> list:
    """The rows an executor handed back as JSON lines (reports.rows_out), or one JSON list. Prose is no rows."""
    t = str(body or '').strip()
    if t.startswith('['):
        try: v = json.loads(t); return [r for r in v if isinstance(r, dict)][:ROWS] if isinstance(v, list) else []
        except ValueError: pass
    out = []
    for line in t.splitlines():
        line = line.strip()
        if not line.startswith('{'): continue
        try: r = json.loads(line)
        except ValueError: continue          # the last line of a cut body
        if isinstance(r, dict): out.append(r)
    return out[:ROWS]


def collect(store, spec: dict) -> dict:
    """Run every source, once, as a report would - and keep the rows. No AI. One failing source is said in place."""
    from . import reports
    srcs = spec.get('sources') or []
    subs = [{**run_cfg(s), 'max_rows': s.get('max_rows') or ROWS} for s in srcs]
    with reports.wide_rows():
        parts = reports.run_source_parts(store, subs)
    out = {}
    for i, (s, (_k, label, head, body)) in enumerate(zip(srcs, parts), 1):
        key, failed = _key(s, i), head == 'FAILED'
        rows = [] if failed else rows_of(body)
        cols = list(dict.fromkeys(c for r in rows[:200] for c in r))
        out[key] = {'label': s.get('label') or label, 'head': head, 'rows': rows, 'columns': cols, 'failed': failed,
                    **({'error': body[len('error: '):] if body.startswith('error: ') else body} if failed else {})}
    return {'at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'sources': out}


# ── the one number a run says (its rail row's headline): the stat tiles, read the way the page reads them ──
def _num(v):
    try: f = float(v)
    except (TypeError, ValueError): return None
    return f if math.isfinite(f) else None              # "nan" and "inf" are words, not numbers - nothing counts or cuts by them


def in_range(rows, date_col, days, now=None):
    if not date_col or not days: return rows
    cut = ((now or datetime.now()) - timedelta(days=int(days) - 1)).strftime('%Y-%m-%d')     # the last 7 days: today and six before
    return [r for r in rows if str(r.get(date_col) or '')[:10] >= cut]


def where(rows, w): return [r for r in rows if all(str(r.get(k)) == str(v) for k, v in (w or {}).items())]


def aggregate(rows, agg='count', y=None, per=None):
    """The rows' one number - or, `per` a column, the average of that number over each of its values (tokens per task): blank ones left out."""
    if per:
        by = {}
        for r in rows:
            if r.get(per) not in (None, ''): by.setdefault(str(r[per]), []).append(r)
        vals = [v for v in (aggregate(g, agg, y) for g in by.values()) if v is not None]
        return sum(vals) / len(vals) if vals else None
    if (agg or 'count') == 'count': return len(rows)
    vals = [v for v in (_num(r.get(y)) for r in rows) if v is not None]
    if not vals: return None
    if agg == 'median': s, n = sorted(vals), len(vals); return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    return {'sum': sum(vals), 'avg': sum(vals) / len(vals), 'min': min(vals), 'max': max(vals)}[agg]


# a component's own window: "range": 7 is always the last week (a weekly target), whatever range the page is on
def span(c, days): return c['range'] if isinstance(c.get('range'), int) and not isinstance(c.get('range'), bool) else days


def money(v) -> str:
    "Dollars as a person reads them: $0.42, $54.20, $1,234, $12.3K."
    if v is None: return '-'
    a = abs(v)
    return f'${v / 1e6:.1f}M' if a >= 1e6 else f'${v / 1e3:.1f}K' if a >= 1e4 else f'${v:,.0f}' if a >= 1000 or float(v).is_integer() else f'${v:,.2f}'


def fmt_of(c): return money if (c or {}).get('unit') == '$' else fmt


def fmt(v) -> str:
    if v is None: return '-'
    a = abs(v)
    if a >= 1e6: return f'{v / 1e6:.1f}M'
    if a >= 1e4: return f'{v / 1e3:.1f}K'
    return f'{v:,.0f}' if float(v).is_integer() else f'{v:,.1f}'


def tile_rows(spec: dict, data: dict, c: dict, days: int) -> list:
    """A component's rows as the page cuts them (slice.componentRows, no segment chosen): its own window, then its where."""
    rows = ((data.get('sources') or {}).get(c.get('source')) or {}).get('rows') or []
    date = None if c.get('range') is False else source_of(spec, c.get('source')).get('date')
    return where(in_range(rows, date, span(c, days)), c.get('where'))     # "range": false counts what is true now


def also(spec: dict, data: dict, c: dict, days: int) -> list:
    """[(figure, value)] a stat says under its number (`also`: a label and its own agg, y, per and where) - over the tile's window, never its where."""
    base = {**c, 'where': None}
    return [(a, aggregate(where(tile_rows(spec, data, base, days), a.get('where')), a.get('agg'), a.get('y'), a.get('per')))
            for a in c.get('also') or [] if isinstance(a, dict)]


def _days(spec): return int(_num((spec.get('filters') or {}).get('range')) or 0)


def numbers(spec: dict, data: dict) -> list:
    """[(tile, value)] for every stat tile, over the dashboard's default range - the value as counted, None where nothing was."""
    return [(c, aggregate(tile_rows(spec, data, c, _days(spec)), c.get('agg'), c.get('y'), c.get('per')))
            for top in spec.get('components') or [] if top.get('kind') in ('stat', 'kpis') for c in parts(top)]


def _says(c, v): return money(v) if c.get('unit') == '$' else fmt(v) + (f" {c['unit']}" if c.get('unit') and v is not None else '')


def headline(spec: dict, data: dict, nums: list = None) -> list:
    """[(title, value)] for every stat tile, as the tile says it."""
    return [(c.get('title') or 'value', _says(c, v)) for c, v in (numbers(spec, data) if nums is None else nums)]


def _key_of(v): return '(blank)' if v is None or v == '' else str(v)[:10] if re.match(r'\d{4}-\d{2}-\d{2}', str(v)) else str(v)


def _groups(rows, x, agg, y, limit=None, order=None) -> list:
    """[(key, value)] as a bar ranks them (slice.groupBy): biggest first, the tail folded into Other - or in `order`, a stage at zero kept."""
    by = {}
    for r in rows: by.setdefault(_key_of(r.get(x)), []).append(r)
    if order: return [(str(k), aggregate(by.get(str(k), []), agg, y)) for k in order]
    out = sorted(((k, aggregate(rs, agg, y)) for k, rs in by.items()), key=lambda g: (-(g[1] if g[1] is not None else float('-inf')), g[0]))
    if not limit or len(out) <= limit: return out
    return out[:limit - 1] + [('Other', aggregate([r for k, _ in out[limit - 1:] for r in by[k]], agg, y))]


def _panel(spec, data, c, days) -> list:
    """The lines one component says: a number, a goal against its target, or the rows its chart, list or table draws."""
    rows, t, agg, y = tile_rows(spec, data, c, days), c.get('title') or c.get('kind'), c.get('agg'), c.get('y')
    k = c.get('kind')
    if k == 'kpis': return [f'{t}:', *(f'- {line}' for x in parts(c) for line in _panel(spec, data, x, days))]
    if k == 'trend':
        out = [f'{t}:']
        for m in parts(c):
            by = {}
            for r in tile_rows(spec, data, m, days): by.setdefault(_key_of(r.get(source_of(spec, m['source']).get('date'))), []).append(r)
            out.append(f"- {m['title']}: " + (', '.join(f'{x} {fmt_of(m)(aggregate(rs, m.get("agg"), m.get("y")))}' for x, rs in sorted(by.items())) or 'nothing'))
        return out
    if k == 'stat':
        more = ', '.join(f'{fmt_of(a)(v)} {a.get("label") or ""}'.strip() for a, v in also(spec, data, c, days) if v)
        return [f'{t}: {_says(c, aggregate(rows, agg, y, c.get("per")))}' + (f' ({more})' if more else '')]
    if k == 'progress':
        v, goal = aggregate(rows, agg, y, c.get('per')) or 0, _num(c.get('target')) or 0
        return [f"{t}: {fmt(v)} of {fmt(goal)}" + (f' ({round(100 * min(1, v / goal))}%)' if goal else '')]
    if k == 'timeline':
        date = source_of(spec, c['source'])['date']
        dated = sorted((r for r in rows if r.get(date)), key=lambda r: str(r[date]), reverse=True)
        return [f'{t}:', *(f"- {r[date]} · {r.get(c['label'])}" for r in dated[:int(c.get('limit') or 6)])] if dated else [f'{t}: nothing']
    if k == 'list':
        if s := c.get('sort'):
            col = s.lstrip('-'); rows = sorted(rows, key=lambda r: (_num(r.get(col)) is None, _num(r.get(col)) or 0, str(r.get(col) or '')), reverse=s.startswith('-'))
        rows = rows[:int(_num(c.get('limit')) or 50)]
        return [f'{t}:', *(f"- {r.get(c.get('label'))}" + (f" — {r.get(c['meta'])}" if c.get('meta') and r.get(c['meta']) not in (None, '') else '')
                           for r in rows)] if rows else [f'{t}: nothing']
    if k == 'table': return [f'{t}:', *(json.dumps(r, default=str) for r in rows[:50])] if rows else [f'{t}: nothing']
    if k == 'stacked':
        by = {}
        for r in rows: by.setdefault(_key_of(r.get(c.get('x'))), []).append(r)
        f = fmt_of(c)
        return [f'{t}:', *(f"{x}: " + ', '.join(f'{s} {f(v)}' for s, v in _groups(rs, c.get('series'), agg, y)) for x, rs in sorted(by.items()))]
    gs = _groups(rows, c.get('x'), agg, y, int(_num(c.get('limit')) or 8), c.get('order')) if k in ('bar', 'pie', 'compare', 'heatmap') else sorted(_groups(rows, c.get('x'), agg, y))
    return [f'{t}:', *(f'{x}: {fmt_of(c)(v)}' for x, v in gs)] if gs else [f'{t}: nothing']


def without(srcs) -> str:
    """A source a run went without, named after its headline as a report's run names one (`label: FAILED`): the bell reads it there."""
    return ''.join(f" · {d.get('label')}: FAILED" for d in srcs if d.get('failed'))


def unread(srcs) -> str:
    """The line a run says when some of its sources could not be read - the rest still drew."""
    bad = [d for d in srcs if d.get('failed')]
    return ('Read without ' + '; '.join(f"{d['label']}: {d.get('error') or 'could not be read'}" for d in bad)) if bad else ''


def as_text(spec: dict, data: dict, nums: list = None) -> tuple:
    """(headline, body): the dashboard as a reader with no screen reads it - its range, then every panel in the page's order, each as it
    draws. A run's rail row and Send to agent hand over this body, and a report that reads a dashboard reads the same (2026-11-17: the
    body held the stat tiles only, so an agent sent a dashboard said it "shows only totals" beside a goal, a ranking and a list)."""
    srcs, days = (data.get('sources') or {}).values(), _days(spec)
    head = ' · '.join(f'{t} {v}' for t, v in headline(spec, data, nums)[:3]) or f"{sum(len(d.get('rows') or []) for d in srcs)} rows"
    head += without(srcs)
    note = unread(srcs)
    span_ = f'Range: the last {days} days' if days else 'Range: everything the sources returned'
    panels = ['\n'.join(_panel(spec, data, c, days)) for c in spec.get('components') or []]
    # ...and under them every source's own rows, for a question no panel answers - past the mark a brief's readers stop at
    raw = '\n\n'.join(f"=== {d.get('label')} ({d.get('head')}) ===\n" + '\n'.join(json.dumps(r, default=str) for r in (d.get('rows') or [])[:50])
                      for d in srcs)
    from .reports import BODY_CHARS, RAW_MARK
    return head, ('\n\n'.join([*([note] if note else []), span_, *panels]) + (RAW_MARK + raw if raw else ''))[:BODY_CHARS]


# ── keeping the last result, and a run ─────────────────────────────────────────────────────────
def last(store, sid) -> dict | None:
    r = store.get_dashboard_result(sid)
    try: return json.loads(r['DataJson']) if r else None
    except ValueError: return None


def said_on_page(store, sid, cfg: dict, data) -> list:
    """What the page says over its tiles: what would draw empty, and - when the newest run failed and kept nothing - that the rows shown
    are the run before it, and why. A failed run keeps the last rows (file_run), so without this a Run now that failed said nothing."""
    out = problems(cfg, data) if data else []
    run = next(iter(store.report_runs(sid, 1)), None)
    if run and run.get('failed'):
        out.insert(0, f"The last run, {str(run.get('at') or '')[:16]}, failed: {run.get('error') or 'it did not say why'}"
                      + ('. These are the rows from the run before it.' if data else '.'))
    return out


def file_run(store, src: dict, cfg: dict, trigger: str = 'schedule') -> dict:
    """One run: re-read the sources, keep the rows, and put ONE row under Reports saying it is fresh (the previous run's row
    is retired, as a report's is). Nothing is triaged, summarised, sent or alerted - a dashboard is looked at."""
    from .reports import expire_previous_runs, built_from
    title = cfg.get('title') or src.get('Address') or 'Dashboard'
    data = collect(store, cfg)
    srcs = data['sources'].values()
    if srcs and all(d['failed'] for d in srcs):
        why = '; '.join(f"{d['label']}: {d.get('error') or 'could not be read'}" for d in srcs)
        return {'message_id': None, 'subject': f'{title} — FAILED', 'files': 0, 'said': 0, 'failed': True,
                'error': f'Skipped: no source could be read - {why}'[:600], 'summary': why[:2000]}
    store.save_dashboard_result(src['SourceId'], json.dumps(data, default=str))
    # NOTHING TO SHOW is not news (reports.NothingToReport): a fresh install's own tables are empty, and a row on the rail saying so
    # stood where the empty rail tells the owner what to connect. The page still draws its empty tiles; the rail gets nothing.
    # ...nor is a run whose every number is nothing: a fresh install's first sync had only the AI checks' rows, and "Came in 0 · New
    # tasks 0 · Open now 0" stood on the rail beside the tasks opened next, until the next morning's run (the bug hunt, 2026-11-12)
    nums = numbers(cfg, data)
    if srcs and (not any(d['rows'] for d in srcs) or (nums and not any(v for _, v in nums))):
        # ...said as it is: a source that failed, and a tile bound to a column its source stopped returning, are not "no number yet"
        why, note = problems(cfg, data), unread(srcs)
        expire_previous_runs(store, src, cfg, 0)        # ...and the row before it, saying numbers no run says any more, is retired
        return {'message_id': None, 'subject': f'{title} — nothing to show yet{without(srcs)}', 'files': 0, 'said': 0, 'failed': False,
                'summary': '; '.join(why) or 'Every source was read and none has a number yet', **({'note': note} if note else {})}
    head, text = as_text(cfg, data, nums)          # every panel, not the tiles alone: Send to agent hands over this body (2026-11-17)
    note = unread(srcs)
    stamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    mid = store.add_message({'TaskId': None, 'ExternalId': f"report:{src['SourceId']}:{stamp}:dashboard", 'ConversationId': f"report:{src['SourceId']}",
                             'Channel': 'report', 'SourceName': title, 'Subject': f'{title} — {head}', 'FromName': title, 'SentAt': stamp,
                             'BodyText': text, 'SourceLink': f"#report={src['SourceId']}", 'Status': 'feed',
                             'MailMetaJson': json.dumps({'built_from': built_from(cfg)})})
    store.add_route(mid, None, 'feed', None, "a dashboard's run - shown, never triaged", [], 'report')   # its reason, as every arrival's (ingest.day_count)
    expire_previous_runs(store, src, cfg, mid)
    store.audit('message', mid, 'report', 'report', 'agent', title)
    logger.info(f'dashboard {title}: {head} ({trigger})')
    return {'message_id': mid, 'subject': f'{title} — {head}', 'files': 0, 'said': 0, 'summary': text, 'failed': False,
            **({'note': note} if note else {})}
