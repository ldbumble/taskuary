# fix-foot: work handed to a task arrives as a message does, never under a card that waits
Branch `fix-foot` on `origin/walk-1210`, 2026-12-10. Two findings of the walk of twenty arrivals, one root, one fix. Nothing an agent
is told changed; `tests/contract` and the locked rules are untouched. Package: 3 files, +24 / -9 (the rest is tests and this report).

## The root: one write that went round the road
`peers._added` (add_to_task) put its "From the agent of TQ-…" arrival straight into the chat's log (`chatlog.put`), at the foot, at
once. Every other arrival goes through `chatlog.came_in`, which writes nothing under a card that waits, under a turn at work, or after
a line of his that still waits - it is by the box until then, and written where its turn is heard (`_heard`).

## 1. The note under the waiting card (locked rule 10)
Reproduced on the base: a reply card waits, another task's agent hands a draft over, and the arrival stands under the card.

## 2. "Needs him" with no step and no card; "working" after the answer (locked rule 6)
The same write, on a task whose turn was held at its question. A row appended at the foot while a turn is open cuts that turn
(`_goes_on_`: the part above is over, the turn goes on in a new row under it, its state carried down). So the turn that asked read
done with the question in it, and an EMPTY turn under the note read `needs_him` - then `working` once he answered. Reproduced on the
base row for row: `turn done (the question)`, `arrival`, `turn needs_him (nothing)`. The hold was right; the row it was carried to
held nothing. No reader was changed: the turn's state is read as before, and there is no longer a row that says it of nothing.
A second shape was looked at and is NOT the cause: a review of status `held` reads as waiting on him with no card drawn, but nothing
in the package writes that status any more (`store.hold_reviews` is called by `testing.py` alone). Dead; left for its own pass.

## The fix, at the one source
- A handed note is a `peernote` of scope `added`, and its arrival is written by `chatlog.handed` - called from `came_in` (nothing at
  work, no card or question waiting, no line of his waiting) and from `_heard` (the turn or his line that hears it: right above it).
  Its key is the note's id, so it is written once whichever comes first. `peers._added` now calls `came_in` and writes nothing itself.
- Until it is written it is by the box (`beside`'s `pending`), as a mail under a card is: in the chat or by the box, never both.
- Its agent is told as before (`events.note`, `general.to_agent`: kept under a card that waits, read by the next turn).
- `came_in` asks for the newest handed note in the statement it already runs: no statement more on a poll with none.

## Tests (each fails on the base, passes here) - `tests/test_peers.py::AddToTask`
- `..._whose_card_waits_is_kept_and_drawn_once_the_card_is_settled`: card, then the note: no arrival row, by the box, told to the
  next turn; his Dismiss, then one arrival at the foot and nothing by the box.
- `..._held_at_its_question_never_cuts_the_turn_that_asked`: one turn row, `needs_him` at its question; his answer, the same row `working`.
- `..._at_work_stands_above_the_turn_that_hears_it`: turn, note, the next turn heard twice: `turn, arrival, turn`.

## Suites, on the final tree
- `tests/contract`, `tests/test_contract_lock.py`, `tests/test_core_simple_spec.py`: 1,142 passed, 1 skipped.
- `tests/test_chatlog.py`, `tests/test_peers.py`, `tests/processing/test_presses_count_statements.py`: 157 passed.
- `test_road_conformance`, `test_turn_end_roads`, `test_cards_never_relit`, `test_set_siblings_stay`: 110 passed, 1 skipped, 2 xfailed.
- `test_acp_coding`, `test_devphone`, `test_answers_mid`, `test_one_status`: 110 passed, 1 failed beside three other suites
  (`test_a_line_typed_into_a_turn_he_then_stops...[answered before the stop]`, a timing test) - green alone, here and on the base.

## To check (his call)
- **Handed work under a card he dismisses starts nobody**: the note is drawn at the foot and waits for the next turn, as a mail under a
  card does (fix-handoff.md's "still silent"; locked rule 3: Dismiss never wakes). His line, or the next mail, starts it.
- Notes older than this build keep their `g:` rows where they stand; nothing is rewritten.
- Not run: the full suite, the website, the browser walks and recordings, a live CLI or model.
