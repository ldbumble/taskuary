"""HIS NEXT AND BACK NEVER FREEZE THE PAGE - THE BOUND (the owner, 2026-12-17: "Next/Back speed lock OK"). His live app held the page for seconds
on Next onto a long chat (2026-12-15); after the fix the longest it stood still was a tenth of a second on a task of 210 messages. CI's
`rule-checks` job presses Next and Back on a task of 200+ rows in the real page (website/browser/rule-checks.mjs `moves`) and the one table of
screen rules judges what the browser recorded (evals/screenrules.py `truth.next_back_never_freeze`). Here: the two numbers, and that the row
fails what it must - a freeze, a task too short to mean anything, a button never pressed, a run that never pressed them at all.
A row that fails is a slow page: the page is fixed, never the number. Invented data only."""
import json

from evals import screenrules as sr

ROW = 'truth.next_back_never_freeze'
def moved(nxt=(90, 100, 110, 95, 105), back=(120, 100, 130, 110, 115), rows=220) -> dict:
    return {'task': '2', 'rows': rows, 'drawn': 86, 'presses': [{'press': k, 'from': 'a', 'to': 'b', 'blocked': ms} for k, v in (('next', nxt), ('back', back)) for ms in v]}
def judged(moves) -> dict: return next(c for c in sr.judge(sr.Screen(moves=moves)) if c['id'] == ROW)


def test_the_bound_is_200_ms_on_a_task_of_200_rows():
    assert (sr.BLOCKED, sr.LONG_CHAT) == (200, 200)
    assert ROW in sr.IDS


def test_a_page_that_answers_passes_and_one_that_freezes_fails():
    assert judged(moved())['pass'] is True, judged(moved())['why']
    assert judged(moved(back=(260, 240, 250, 255, 245)))['pass'] is False           # ...the long task drawn in one go: every Back onto it freezes
    assert judged(moved(nxt=(260, 240, 250, 255, 245)))['pass'] is False
    assert judged(moved(back=(100, 201, 201, 201, 100)))['pass'] is False           # ...three presses of five over the bound are a freeze
    assert judged(moved(back=(100, 100, 100, 100, 900)))['pass'] is True            # ...one press of a busy runner is not
    assert judged(moved(back=(200,) * 5))['pass'] is True                           # ...the bound itself is held


def test_a_short_task_or_a_button_never_pressed_proves_nothing():
    assert judged(moved(rows=150))['pass'] is False
    assert judged({**moved(), 'drawn': 0})['pass'] is False
    assert judged(moved(back=()))['pass'] is False and judged(moved(nxt=()))['pass'] is False
    assert judged(None)['pass'] is None                                             # ...a screen nobody pressed them on: said so, never a pass


def test_ci_fails_when_no_run_pressed_them(tmp_path, capsys):
    "The demo world's check exits 1 on a row judged at no width: taking the scene out of rule-checks.mjs is a red build, never a quiet pass."
    p = tmp_path / 'runs.json'
    p.write_text(json.dumps({'runs': [{'width': 1400, 'frames': [], 'marks': []}]}), encoding='utf-8')
    assert sr.rules_cli(str(p), only=(ROW,)) == 1
    p.write_text(json.dumps({'runs': [{'width': 1400, 'frames': [], 'marks': [], 'moves': moved()}]}), encoding='utf-8')
    assert sr.rules_cli(str(p), only=(ROW,)) == 0
    p.write_text(json.dumps({'runs': [{'width': 1400, 'frames': [], 'marks': [], 'moves': moved(back=(400,) * 5)}]}), encoding='utf-8')
    assert sr.rules_cli(str(p), only=(ROW,)) == 1
