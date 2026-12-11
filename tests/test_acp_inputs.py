"""HIS FILES REACH THE AGENT AS CONTENT IT CAN READ, THROUGH EVERY DOOR, ON BOTH ADAPTERS (CLAUDE.md, the stress round: "everything that
rides into a prompt, through every door ... followed until the agent has READ it (its own log, not the app's)"). A picture, a PDF, a sheet
and a report go in through each door a line of his takes - New, his line, Send to agent, Continue - on a chat and on a coding task, on
the claude adapter and the codex adapter, and what is checked is the ACP `session/prompt` the adapter itself received (its own log):
his words as text, each file as a block the agent reads - a picture an `image` (its bytes, its mimeType), a PDF or a sheet its text in an
embedded `resource`. The adapter is tests/fake_acp_server.py advertising what both real adapters do (promptCapabilities image and
embeddedContext) and logging every prompt; no vendor CLI runs. The people and the work are invented."""
import base64, io, json, subprocess, sys
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from taskuary import acpcoding, agents, clipool, clis, config, general, server, session_artifacts, terminal
from taskuary.store import MemoryStore
from tests.waiting import until

pytestmark = [pytest.mark.acp, pytest.mark.timeout(120)]

# ── the stand-in adapter (tests/fake_acp_server.py): what both real adapters advertise - pictures inline, a file's own text embedded
# (claude-agent-acp's and codex-acp's promptCapabilities) - every prompt it is sent kept in its own log, each turn answered with no call
FAKE = [sys.executable, str(Path(__file__).parent / 'fake_acp_server.py')]
CAPS = {'image': True, 'embeddedContext': True}

WORDS = 'Check these against the vendor totals for Erin'
PDF_SAYS, SHEET_SAYS, REPORT_SAYS = 'Payworth renewal is due March 3', 'Trainly seats 42', 'Spendly'
REPORT_ROWS = '{"vendor": "Spendly", "over": 1870}\n{"vendor": "Trainly", "over": 420}'      # ...a report's body: one row a line


def _pdf(text: str) -> bytes:
    "A one-page PDF whose page says `text` - its offsets counted, so pypdf reads it as any real one."
    stream = f'BT /F1 12 Tf 72 720 Td ({text}) Tj ET'.encode()
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
            b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream',
            b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    out, at = io.BytesIO(b'%PDF-1.4\n'), []
    out.seek(0, 2)
    for i, o in enumerate(objs, 1): at.append(out.tell()); out.write(b'%d 0 obj\n' % i + o + b'\nendobj\n')
    x = out.tell()
    out.write(b'xref\n0 %d\n0000000000 65535 f \n' % (len(objs) + 1) + b''.join(b'%010d 00000 n \n' % a for a in at))
    out.write(b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objs) + 1, x))
    return out.getvalue()


def _xlsx(cell: str) -> bytes:
    import openpyxl
    wb = openpyxl.Workbook(); wb.active['A1'] = cell; b = io.BytesIO(); wb.save(b); return b.getvalue()


PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
KINDS = ['picture', 'pdf', 'sheet', 'report']
FILES = {'picture': ('whiteboard.png', lambda: PNG), 'pdf': ('renewal.pdf', lambda: _pdf(PDF_SAYS)), 'sheet': ('seats.xlsx', lambda: _xlsx(SHEET_SAYS))}
ADAPTERS = ['claude', 'codex']
DOORS = ['new', 'line', 'send_to_agent', 'continue']
# ...A REPORT IS AN ITEM, NOT A FILE IN HIS BOX: its rows ride as the task's material when a task is made of it and its agent handed his words
# (Send to agent on it - server._start_on_item), and a later turn's brief carries it again (Continue). His box has no report chip to attach
# (suggest.facts: actions, objects, people, systems, tasks, files, skills, routines, notes) - a report's export he attaches IS a sheet's cell
REPORT_DOORS = {'send_to_agent', 'continue'}
CODING_REPORT = "a report is a general task's material (_start_on_item); a coding task's seed is its checkout and his words, never a report's rows"
NO_REPORT = "no report rides this door - his box has no report chip (suggest.facts); a report's export he attaches is the sheet cell"


class World:
    "One owner, Taskuary's server, the stand-in adapter as `cli`'s (claude or codex) for general and coding work, and the files on his box."
    def __init__(self, cli, tmp, mp):
        self.cli, self.tmp, self.log, self.fake = cli, tmp, tmp / 'prompts.log', FAKE
        (tmp / 'script.json').write_text(json.dumps([{'when': '.', 'first': 'Read them.'}]), encoding='utf-8')
        mp.setenv('FAKE_ACP_PROMPTS', str(self.log)); mp.setenv('FAKE_ACP_DUMP', str(tmp / 'opens.log')); mp.setenv('FAKE_ACP_CAPS', json.dumps(CAPS)); mp.setenv('FAKE_ACP_SCRIPT', str(tmp / 'script.json'))
        mp.setattr(config, 'home', lambda: tmp)
        (tmp / 'artifacts').mkdir(); mp.setattr(session_artifacts, 'root', lambda: tmp / 'artifacts')
        self.s = s = MemoryStore()
        s.set_setting('owner_email', 'alex@northwind.example', 't'); s.set_setting('owner_name', 'Alex Doyle', 't')
        mp.setattr(general, 'idle_for', lambda: 3600)
        real_start = next(c.cell_contents for c in general.start_session.__closure__ or () if getattr(c.cell_contents, '__name__', '') == 'start_session') \
            if general.start_session.__closure__ else general.start_session
        mp.setattr(general, 'start_session', real_start)       # ...his line's start is under test: the suite's guard in front of it put back
        assert clis.acp_adapter(cli), f'{cli} runs over its ACP adapter'
        conn = {'cmd': cli, 'args': list(clis.preset_args(cli) or []), 'acp_cmd': self.fake}
        s.upsert_agent(cli, 'general', 'cli', json.dumps(conn))
        mp.setattr(agents, 'connection_brains', lambda store, cfg=None: [(cli, conn)])
        mp.setattr(agents, '_resolve_cmd', lambda name: [sys.executable])
        s.set_setting('assistant_ai', f'cli:{cli}', 'owner')
        # ...and a checkout for coding work, on the same adapter
        self.repo = repo = tmp / 'ledger'; repo.mkdir()
        (repo / 'totals.py').write_text('def total(a, tax):\n    return a + tax\n', encoding='utf-8')
        git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True)
        git('init', '-q'); git('config', 'user.name', 'Alex Doyle'); git('config', 'user.email', 'alex@northwind.example')
        git('add', '.'); git('commit', '-qm', 'start')
        s.set_setting(agents.DEV_MODE, '1', 'owner')
        s.upsert_agent('coding', 'coding', 'cli', json.dumps({'cmd': cli, 'acp_cmd': self.fake, 'cwd': str(repo)}))
        mp.setattr(terminal, 'pretrust', lambda *a, **k: False)
        self.on = [mock.patch.dict(terminal.SESSIONS, {}, clear=True), mock.patch.object(server, 'store', s)]
        for m in self.on: m.start()
        self.c = TestClient(server.app)

    def upload(self, kind) -> str:
        "One file saved where his box's upload saves it (attachments/ - server.prompt_images takes nothing else)."
        name, data = FILES[kind]
        d = self.tmp / 'attachments'; d.mkdir(exist_ok=True)
        (p := d / name).write_bytes(data()); return str(p)

    def prompts(self) -> list:
        "Every prompt the adapter was sent, as its own log kept it - its words first - less codex-acp's own `/rename` (no turn)."
        try: got = [json.loads(l) for l in self.log.read_text(encoding='utf-8').splitlines() if l.strip()]
        except OSError: return []
        return [p for p in got if not str((p or [{}])[0].get('text') or '').startswith('/rename ')]

    def session_read(self) -> str:
        "All the agent's session was handed before and with its turns: each opening (session/new or load: its _meta's instructions) and every prompt."
        try: opens = (self.tmp / 'opens.log').read_text(encoding='utf-8').splitlines()
        except OSError: opens = []
        return '\n'.join([json.dumps(json.loads(l)['params']) for l in opens if l.strip()] + [json.dumps(p) for p in self.prompts()])

    def told(self, words: str = None, secs: float = 40) -> list:
        "The prompt that carried `words` (his, by default), as the adapter received it - waited for."
        words = words or WORDS
        has = lambda: next((p for p in self.prompts() if any(words in str(b.get('text') or '') for b in p)), None)
        assert until(has, secs), f'no prompt carried {words!r}: {[str((p or [{}])[0].get("text"))[-300:] for p in self.prompts()]}'
        return has()

    def settle(self):
        "The turn over and its session at rest, so the next door is a turn of its own."
        until(lambda: not general.at_work(self.s, self.tid), 30)

    def close(self):
        import shutil
        from taskuary import outputs
        for t in list(terminal.SESSIONS.values()):
            try: t.close()
            except Exception: pass
        for tid in getattr(self, 'tids', []):
            general.IDLED.pop(tid, None); acpcoding.IDLED.pop(tid, None); general.answered(tid, every=True, store=self.s)
            shutil.rmtree(outputs.folder(tid), ignore_errors=True)
        clipool.close('')
        for m in reversed(self.on): m.stop()

    # ── tasks ──
    def task(self, kind='general', **kw) -> int:
        self.tid = self.s.create_task({'Title': 'Check the vendor totals', 'Kind': kind, 'Status': 'in_progress' if kind == 'coding' else 'open',
                                       'OriginBase': 'owner', **kw}, 'owner')
        self.tids = [*getattr(self, 'tids', []), self.tid]
        return self.tid

    def report_task(self) -> int:
        """A report's run on its own task, as reports.run_report_source files it: a `report` message whose body is its rows, and the
        spreadsheet of those rows on it (artifacts.attach_report_output) - the file the report hands back."""
        from taskuary.artifacts import attach_report_output
        from taskuary.reports import built_from
        cfg = {'type': 'sqlite', 'title': 'Vendor spend', 'own_system': True}          # ...read from his own system: as trusted as it (origin.report_rests_on)
        sid = self.s.save_source({'Channel': 'report', 'Address': 'Vendor spend', 'ConfigJson': json.dumps(cfg), 'Active': 1}, 'owner')
        sid = sid if isinstance(sid, int) else self.s.list_sources()[-1]['SourceId']
        tid = self.task(Source='report', OriginBase=None)
        mid = self.s.add_message({'ExternalId': f'report:{sid}:1', 'ConversationId': f'report:{sid}', 'Channel': 'report', 'SourceName': 'Vendor spend',
                                  'Subject': 'Vendor spend', 'FromName': 'Vendor spend', 'SentAt': '2026-12-10 07:00:00', 'BodyText': REPORT_ROWS,
                                  'Status': 'routed', 'MailMetaJson': json.dumps({'built_from': built_from(cfg)})})
        self.s.attach_message(mid, tid)
        assert attach_report_output(self.s, mid, 'Vendor spend', REPORT_ROWS), 'the report hands back its spreadsheet'
        return tid


@pytest.fixture(params=ADAPTERS)
def world(request, tmp_path, monkeypatch):
    w = World(request.param, tmp_path, monkeypatch)
    try: yield w
    finally: w.close()


# ── the doors ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
def _on_acp(w, tid, coding):
    "A coding task's session is an ACP one (acpcoding.ACPCoding), never the pty's - else this cell tests nothing of ACP."
    if coding: assert until(lambda: any(isinstance(t, acpcoding.ACPCoding) and t.task_id == tid for t in list(terminal.SESSIONS.values())), 30), 'a coding session over ACP'


def door_new(w, files, report, coding):
    """New's box: a chat's (NewSheet `chat`: /api/start - his words and files to the one start), a coding agent's (NewSheet `terminal`: the
    task filed with his files as its Files, then its dispatch)."""
    if coding:
        r = w.c.post('/api/tasks', json={'Title': WORDS, 'Summary': WORDS, 'Files': files, 'Kind': 'coding'}); assert r.status_code == 200, r.text[:400]
        tid = r.json()['taskId']
        r = w.c.post(f'/api/tasks/{tid}/dispatch', json={}); assert r.status_code == 200, r.text[:400]
    else:
        r = w.c.post('/api/start', json={'text': WORDS, 'images': files}); assert r.status_code == 200, r.text[:400]
        tid = r.json()['taskId']
    w.tid = tid; w.tids = [*getattr(w, 'tids', []), tid]
    _on_acp(w, tid, coding)
    return w.told()


def door_line(w, files, report, coding):
    "His line with files in the task's box (/assistant/messages - general.take_line, one road for a chat and a coding task)."
    tid = w.task('coding' if coding else 'general')
    r = w.c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': WORDS, 'attachments': files}); assert r.status_code == 200, r.text[:400]
    _on_acp(w, tid, coding)
    return w.told()


def door_send_to_agent(w, files, report, coding):
    "Send to agent / Send to coding agent on the task page (itemHand.sendToAgent: the operation dispatch.prepare) with his words and files."
    tid = w.report_task() if report else w.task('coding' if coding else 'general')
    op = w.c.post('/api/operations', json={'kind': 'dispatch.prepare', 'target': tid,
                                           'params': {'kind': 'coding' if coding else 'general', 'instructions': WORDS, 'files': files}}).json()
    r = w.c.post(f"/api/operations/{op['id']}/execute", json={'version': op['version']}); assert r.status_code == 200, r.text[:400]
    assert r.json().get('status') != 'error', r.json()
    _on_acp(w, tid, coding)
    return w.told()


def door_continue(w, files, report, coding):
    "Continue on a task whose agent worked and stopped - the app restarted between - with his note and files (/continue-work)."
    tid = w.report_task() if report else w.task('coding' if coding else 'general')
    r = w.c.post(f'/api/tasks/{tid}/assistant/messages', json={'text': 'Look at the vendor totals'}); assert r.status_code == 200, r.text[:400]
    _on_acp(w, tid, coding)
    w.told('Look at the vendor totals'); w.settle()
    for t in [t for t in list(terminal.SESSIONS.values()) if getattr(t, 'task_id', None) == tid]:     # ...the app restarted: nothing live
        t.close(); terminal.SESSIONS.pop(t.sid, None)
    general.IDLED.clear(); acpcoding.IDLED.clear(); general.answered(tid, every=True); clipool.close('')
    r = w.c.post(f'/api/tasks/{tid}/continue-work', json={'note': WORDS, 'images': files}); assert r.status_code == 200, r.text[:400]
    _on_acp(w, tid, coding)
    return w.told()


DOOR = {'new': door_new, 'line': door_line, 'send_to_agent': door_send_to_agent, 'continue': door_continue}
TASKS = ['chat', 'coding']


def _image(prompt, data: bytes):
    return next((b for b in prompt if b.get('type') == 'image' and base64.b64decode(b.get('data') or '') == data), None)
def _read(prompt, says: str):
    "The block the agent reads `says` in: a file's text embedded (resource), else his words' own text."
    return next((b for b in prompt if b.get('type') == 'resource' and says in str((b.get('resource') or {}).get('text') or '')), None)


@pytest.mark.parametrize('kind', KINDS)
@pytest.mark.parametrize('task', TASKS)
@pytest.mark.parametrize('door', DOORS)
def test_each_file_he_attaches_reaches_the_adapter_as_a_block_it_reads_with_his_words(world, door, task, kind):
    w = world
    if kind == 'report' and task == 'coding': pytest.skip(CODING_REPORT)
    if kind == 'report' and door not in REPORT_DOORS: pytest.skip(f'{door}: {NO_REPORT}')
    files = [] if kind == 'report' else [w.upload(kind)]
    prompt = DOOR[door](w, files, kind == 'report', task == 'coding')
    text = '\n'.join(str(b.get('text') or '') for b in prompt if b.get('type') == 'text')
    assert prompt[0]['type'] == 'text' and WORDS in text, f'his words as his text: {text[-600:]}'
    if kind == 'picture':
        b = _image(prompt, PNG)
        assert b and b['mimeType'] == 'image/png', f'the picture as an image block: {[x.get("type") for x in prompt]} {text}'
    elif kind == 'report':
        # ...its rows are the task's material: in the session's own instructions where the adapter takes them (claude-agent-acp's _meta
        # systemPrompt), else in its first prompt (codex-acp) - read once by the conversation, which Continue resumes
        assert REPORT_SAYS in w.session_read(), "the report's rows in what the agent's session was handed"
        b = next((x for x in prompt if x.get('type') == 'resource' and str(x['resource'].get('uri')).endswith('.xlsx')), None)
        assert b and REPORT_SAYS in b['resource']['text'], f"the report's spreadsheet as its text, embedded: {[(x.get('type'), x.get('name') or (x.get('resource') or {}).get('uri')) for x in prompt]}"
    else:
        says = PDF_SAYS if kind == 'pdf' else SHEET_SAYS
        b = _read(prompt, says)
        assert b, f'the {kind} as its text, embedded: {[(x.get("type"), x.get("name") or (x.get("resource") or {}).get("uri")) for x in prompt]}'
        assert b['resource']['uri'].endswith(FILES[kind][0]), b['resource']['uri']


def test_a_flattened_block_names_each_of_his_files_again_as_the_block_even_with_spaces_in_its_path(tmp_path):
    """The shapes a coding session's words take (acpcoding.blocked): the waiting room's batch, one line with notes after his files, and a seed's
    fenced ask - each file named once more as the block acp.blocks reads; a path with spaces whole; a block already there left alone."""
    pic, sheet = tmp_path / 'white board.png', tmp_path / 'Vendor spend 2026-12-10.xlsx'
    pic.write_bytes(PNG); sheet.write_bytes(_xlsx(SHEET_SAYS))
    batch = f'The owner left 2 notes for you. Oldest first: (1) {WORDS} ATTACHED FILES (read these files) {pic} {sheet} (2) and copy Gail'
    assert general.prompt_files(acpcoding.blocked(batch)) == [str(pic), str(sheet)]
    seed = f'ASK: ⟦{WORDS}\n\nATTACHED IMAGES (read these files) {pic}⟧\n\nCONTEXT FILE: /nowhere.md'
    assert general.prompt_files(acpcoding.blocked(seed)) == [str(pic)]
    whole = general.with_files(WORDS, [str(pic)])
    assert acpcoding.blocked(whole) == whole and acpcoding.blocked('no files here') == 'no files here'
