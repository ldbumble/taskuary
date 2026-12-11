"""HOW THE OWNER WRITES TO EACH PERSON (phase C, 2026-10-23): STYLE.md's "By recipient" is the drafter's memory. A voice lesson was
learned into LEARNED.md, which no drafter reads, and a Redraft's typed instruction was used once and thrown away - the owner: the
instruction is stored and remembered, and the second time for the same person it becomes a style line; no chips."""
from unittest import mock
from taskuary import byrecipient
from taskuary.store import MemoryStore


def test_a_redraft_instruction_said_twice_for_one_person_becomes_their_style_line():
    s = MemoryStore()
    def said(n, who, words):
        mid = s.add_message({'ExternalId': f'rd{n}', 'Channel': 'email', 'Subject': 's', 'FromEmail': who, 'BodyText': 'b', 'Status': 'filed'})
        rid = s.add_review({'MessageId': mid, 'Kind': 'draft', 'Status': 'pending'})
        s.add_review_instruction(rid, words)                                     # kept on the review (phase B)
        return byrecipient.note_instruction(s, rid, words)
    assert said(1, 'ray@northwind.example', 'Make it shorter.') == ''
    assert said(2, 'gail@northwind.example', 'make it shorter') == '', 'another person is another count'
    assert said(3, 'ray@northwind.example', 'make it  SHORTER') == 'make it SHORTER'
    assert [w for w, _ in byrecipient.lines(s)] == ['ray@northwind.example']
    assert said(4, 'ray@northwind.example', 'Make it shorter.') == '', 'one line, never written twice'


