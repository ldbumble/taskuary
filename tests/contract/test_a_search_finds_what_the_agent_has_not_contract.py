"""A SEARCH FINDS WHAT THE AGENT HAS NOT YET SEEN, AND HIS MAIL IS NO LOOKUP AWAY - LOCKED (the owner, 2026-12-06: "this is for one thing, but
all flaws fix like this and then lock").

The walks, 2026-12-07: Codex made 14 calls before its first card. Every search answered with the task's own opening line ("[1] ... You / Write
today's post..."), the knowledge search repeated it, so "nothing known" never read as nothing; three calls went to find_tools for the
searches; and a permission slip's fields were found by scripts before sign_form. Pinned through the real tools:
- a search from inside a task leaves out that task's own lines, and still finds the rest of his mail and work;
- his mail's search is listed whole from the first turn, on every road;
- a PDF form's read-out names its fields, as sign_form takes them.
No browser, no model. The people and the company are invented.

THIS FILE IS THE OWNER'S: no agent edits it, or tests/contract/LOCK, without his written OK (tests/test_contract_lock.py holds its hash).
A test here that fails is a broken product, never a test to adjust.
"""
import io

from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, TextStringObject

from taskuary import agenttools, attachtext
from taskuary.store import MemoryStore


def _two_tasks():
    s = MemoryStore()
    mine = s.create_task({'Title': "Write today's post for the bakery's page", 'Kind': 'general', 'Status': 'in_progress', 'OriginBase': 'owner'}, 't')
    s.add_message({'TaskId': mine, 'ExternalId': 'own-1', 'ConversationId': 'own:1', 'Channel': 'own', 'FromName': 'Alex Doyle',
                   'FromEmail': 'alex@northwind.example', 'Subject': "Write today's post for the bakery's page",
                   'BodyText': "Write today's post for the bakery's page.", 'SentAt': '2026-12-07 08:00:00', 'Status': 'routed'})
    other = s.create_task({'Title': 'Rye loaf launch', 'Kind': 'general', 'Status': 'in_progress'}, 't')
    s.add_message({'TaskId': other, 'ExternalId': 'g-1', 'ConversationId': 'AAQk-rye', 'Channel': 'email', 'SourceName': 'alex@northwind.example',
                   'FromName': 'Gail Moreno', 'FromEmail': 'gail@northwind.example', 'Subject': 'Rye loaf for the bakery',
                   'BodyText': 'The bakery starts the rye loaf on Monday.', 'SentAt': '2026-12-06 09:00:00', 'Status': 'routed'})
    return s, mine


def test_a_search_leaves_out_its_own_tasks_lines_and_finds_the_rest():
    s, tid = _two_tasks()
    for name, args in (('search_messages', {'query': 'bakery'}), ('search_tasks', {'query': 'bakery'}), ('search_knowledge', {'query': 'bakery'})):
        said = agenttools.call(s, tid, name, args, {})
        assert "today's post" not in said.lower(), (name, said)
        assert 'rye loaf' in said.lower(), (name, said)


def test_his_mails_search_is_whole_up_front_on_every_road():
    assert 'search_messages' in agenttools.CORE
    for skip in (agenttools.CODING_TOOLS + ('web_search',), ('web_search',), agenttools.CODING_TOOLS):
        listed = {t['name']: t for t in agenttools.listing(skip, 91, MemoryStore())}
        assert listed['search_messages']['inputSchema']['properties'] == agenttools.TOOLS['search_messages'][2]['properties'], skip


def _form() -> bytes:
    n, w = NameObject, PdfWriter()
    pg = w.add_blank_page(612, 792)
    a = w._add_object(DictionaryObject({n('/Type'): n('/Annot'), n('/Subtype'): n('/Widget'), n('/FT'): n('/Tx'), n('/T'): TextStringObject('child_name'),
                                        n('/Rect'): ArrayObject([FloatObject(v) for v in (200, 640, 400, 660)])}))
    pg[n('/Annots')] = ArrayObject([a])
    w._root_object[n('/AcroForm')] = DictionaryObject({n('/Fields'): ArrayObject([a])})
    out = io.BytesIO(); w.write(out); return out.getvalue()


def test_a_forms_read_out_names_its_fields():
    got = attachtext.read('trip-slip.pdf', _form())
    assert 'child_name (text, page 1)' in got.get('text', ''), got
