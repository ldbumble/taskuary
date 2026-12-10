"""A TOOL'S ANSWER SAYS WHAT HAPPENED, IN THE AGENT'S OWN TERMS - LOCKED (the owner, 2026-12-06: "this is for one thing, but all flaws fix
like this and then lock").

The walks, 2026-12-07, each answer read back against what the owner's screen and Taskuary's record held:
- his answers to a questions card came back as `"done": "rv1 approved"`, "Approved 2 questions", "He answered:" over the bare questions -
  a question card he answered is said answered, with what he answered;
- a tick came back `"done": "as its fields say"` - it says what it ticked;
- sign_form said the owner "sees it signed" in the chat, where the chat shows a file - it says what is drawn;
- a search with no match said "only --from", a shell flag, to a tool caller - it names what the tool takes.
Real tools and routes, no browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import io, json, struct, tempfile, zlib
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, TextStringObject

from taskuary import agenttools, events, guard, handsign, proposals, server
from taskuary.store import MemoryStore

c = TestClient(server.app)


def _task(s):
    return s.create_task({'Title': "Today's post for the bakery", 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 'owner')


def test_his_answers_come_back_as_answered_with_what_he_answered():
    s = MemoryStore(); tid = _task(s)
    agenttools.call(s, tid, 'ask_owner', {'questions': [{'question': 'Which loaf leads the post?', 'choices': ['Rye', 'Sourdough']}]}, {})
    [r] = proposals.asks_waiting(s, tid)
    s.decide_review(r['ReviewId'], 'approved', proposals.receipt(r, None, {'answers': [{'question': 'Which loaf leads the post?', 'answer': 'Rye'}]}), 'owner')
    got = json.loads(agenttools.came(s, [r['ReviewId']], events.render(events.pending(s, tid), fresh=True)))
    assert got['done'].startswith('Answered') and got['review'] == r['ReviewId'], got
    assert 'Approved' not in got['done'] and 'Which loaf leads the post? - Rye' in got['done'], got


def _mcp(tid, name, args):
    srv = server.cfg['server']
    r = c.post(f'/api/mcp?task={tid}', headers={'X-Taskuary-Token': srv['agent_token'], guard.TASK_HDR: guard.task_proof(srv, tid)},
               json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': args}})
    assert r.status_code == 200, r.text
    return r.json()['result']['content'][0]['text']


def test_a_tick_says_what_it_ticked():
    s = MemoryStore(); tid = _task(s)
    s.set_task_checklist(tid, ['Draft the rye loaf post'], 'owner')
    [item] = s.task_checklist(tid)
    with mock.patch.object(server, 'store', s):
        said = _mcp(tid, 'tick', {'item': item['id']})
    assert 'as its fields say' not in said and 'Draft the rye loaf post' in said, said


def _png(w=24, h=8) -> bytes:
    rows = b''.join(b'\x00' + bytes((20, 30, 90, 255) * w) for _ in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')


def _slip() -> bytes:
    n, w = NameObject, PdfWriter()
    pg = w.add_blank_page(612, 792)
    a = w._add_object(DictionaryObject({n('/Type'): n('/Annot'), n('/Subtype'): n('/Widget'), n('/FT'): n('/Sig'), n('/T'): TextStringObject('parent_signature'),
                                        n('/Rect'): ArrayObject([FloatObject(v) for v in (200, 690, 400, 720)])}))
    pg[n('/Annots')] = ArrayObject([a])
    w._root_object[n('/AcroForm')] = DictionaryObject({n('/Fields'): ArrayObject([a])})
    out = io.BytesIO(); w.write(out); return out.getvalue()


def test_a_signed_form_is_said_as_the_chat_draws_it():
    home, s = Path(tempfile.mkdtemp()), MemoryStore()
    with mock.patch('taskuary.config.home', return_value=home), mock.patch.object(server, 'store', s):
        tid = _task(s); handsign.save(_png())
        said = _mcp(tid, 'sign_form', {'data': __import__('base64').b64encode(_slip()).decode(), 'name': 'trip-slip.pdf', 'sign': {'field': 'parent_signature'}})
    assert 'sees it signed' not in said and 'shows it as a file' in said, said


def test_a_search_with_no_match_names_what_the_tool_takes():
    s = MemoryStore(); tid = _task(s)
    s.add_message({'TaskId': None, 'ExternalId': 'g-1', 'ConversationId': 'AAQk-g', 'Channel': 'email', 'FromName': 'Gail Moreno',
                   'FromEmail': 'gail@northwind.example', 'Subject': 'Flour order', 'BodyText': 'Ten sacks on Friday.', 'SentAt': '2026-12-06 09:00:00', 'Status': 'routed'})
    said = agenttools.call(s, tid, 'search_messages', {'query': 'croissant'}, {})
    assert '--' not in said and 'No message' in said, said
