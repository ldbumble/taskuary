# Audit: the same thing said twice

The owner on his live app, 2026-12-09: "It says duplicate things." Traced from the one transcript (`chatlog` rows) to what draws it, and from
what an agent is told back to what it repeats. Branch `audit-dupes`, from `merge-1209`. A shape marked RAN went through the real routes
(`/api/mcp`, `turnend.file`, `/api/tasks/<id>/conversation`) on a scratch home with invented people; the rest was read.

## Root 1: the agent's words have several roads into the chat, each reconciled with the others by comparing text

One thing the agent says can reach his screen by five roads, each kept from doubling by a text comparison a paraphrase passes.

| road | where | kept from doubling by |
|---|---|---|
| its stream, as rows | `chatlog.feed` :1024, `steps_of` :435 | keyed by the step's own id |
| its filed answer | `chatlog.answered` :703 -> `said_rest` :763 | `conversation.unsaid` :143, paragraph by paragraph, as it is written |
| `end_turn`'s `did`, filed as the answer | `general.read_summary` :1820 | the road's last message only - FIXED below |
| a card's `found`, drawn as its words | `card.raising` :768, `GeneralWorkspace.jsx` :627 | nothing - FIXED below |
| a question in words (the marker, a CLI's own question tool) | `chatlog.asked_in` :2170, `beside` :2256 | its words against the turn's (`turn_words`), at every read |

And a merge at draw time on top: `chatlog._read` :502 and `pushed` :1373 both run `conversation._said` :153, which drops a message the turn
said word for word before and cuts an opener it said before. The rows he does not see are still in the store.

## Root 2: the tools ask the agent to say it again

Pillar 3: "Design tools so the natural call is right." Three calls ask for words the agent has just written:

- `end_turn` (`agenttools.py` :167) asks `did: result first, then what you did` on every turn, after the turn has answered.
- Every card and question call takes `found: what you found, as facts` (`agenttools.py` :1245), after it has said what it found.
- `propose`'s answer tells the agent that its card waits in four fields of one reply - `done`, `says` (the same sentence), `cards_stand_as`, `your_cards` (RAN).

RAN, and still drawn twice, because only a model can read that two wordings mean one thing (rule 2: "No word lists, keyword tuples or
regexes decide meaning"): a question said in words and then asked through `ask_owner` (the line, then the question card); a table shown
with `show` and then written again as a markdown table (pillar 6: "Never repeated in prose" has nothing behind it but the agent).

## Root 3: a failure has three writers, merged at the read

The error step its road reports, the CLI's own notice as said words and the turn's failed line (`chatlog._ends_failed` :1134) are one
failure; `chatlog._read` :496 takes the first two out at draw time. NOT CHANGED: failure lines that really happened are left as they are
("things should be append like a chat").

## What was fixed (each with a test that fails on the old code, in the nearest test file)

1. **A card's `found` that its turn already said is kept on the card once** (`c060a20`). RAN: an agent says what it found, then raises its
   card or question with the same words as `found` - the line, then the same line above the card. `chatlog.unsaid_by` is now the one rule
   for words an agent hands over whole (a turn's last words, a card's `found`): only what the turn's own steps have not said is added, at
   the write. `card.raising` uses it; `said_rest` serves from it. Test: `tests/test_bulk_card.py`
   `test_what_the_agent_found_and_already_said_above_its_card_is_never_drawn_twice`.
2. **The read's second answer-against-steps rule is gone** (`96d50a0`). Since the agent's words became its rows no caller hands
   `conversation._said` a turn's answer; the branch ran against an empty answer on every read, and it cut the stream where the rule that
   runs cuts the answer ("The answer is what is de-duplicated, never the stream", the owner, 2026-11-23). Deleted, with its test.
3. **An answer said before `end_turn` is the turn's answer on every road; `did` only where it said none** (`713fd6f`). RAN: a road that
   hands over only what came after the last call (a CLI's result, its Stop hook's `last_assistant_message`) handed nothing for a turn that
   answered and then called `end_turn`; read as silent, its `did` was filed as its answer and drawn under the answer it had given.
   `turnend.last_words` (what a turn said after its last call of work; its own plumbing is none) is what `general.read_summary` files where
   the road handed nothing. Words between two calls are no answer: `did` is still his line there. Test: `tests/test_turn_end_roads.py`
   `test_an_answer_said_before_end_turn_is_the_turns_answer_on_a_road_that_hands_over_nothing_after_it`.

## What needs his OK (written, not built)

1. **Draw exactly the rows.** Take the draw-time merge out of `_read` and `pushed` (root 1). It would show an agent's own word-for-word
   repeat, hidden today: a change to what he sees.
2. **`end_turn` stops asking for the result again.** After fix 3 `did` is drawn only for a turn that said nothing after its work.
   Dropping "result first" from the tool's description changes what every agent is told.
3. **One sentence on asking.** `docs/AGENT-DESIGN.md` :363 quotes `agents.md` as saying "ask through its card and stop there - never ask in
   words, and write nothing while it waits." The file no longer has that sentence. Whether it goes back is his call (locked file).
4. **`propose`'s answer says it once.** Folding its four fields into one touches what the locked contract tests read (`says`).
5. **A turn with no `end_turn` on that road is called silent** (read, not run): `general.said_nothing` reads only what the road handed, so
   the agent is woken with "your turn ended without a word to the owner" over words he can see. Fix 3's rule covers it; it changes who is woken.
6. **A view said again in prose, a question in words and again on its card.** Nothing in code can tell; a model reading every turn before
   it is drawn is his decision.

## Not checked, and what the tests said

A resumed or compacted CLI session was read (`sessionrecord.py` :888, `codingchat.py` :227), not run. No recording was made
(`website/browser/recorder.mjs`): each fix is pinned at the conversation read the page draws from, and a watched before/after is still owed.
Tests: the three touched files, `tests/contract/`, `test_chatlog.py`, `test_one_card.py` and `test_contract_lock.py` pass (1161). In a wider
run of 39 files, 13 of `tests/test_core_scenarios.py` fail - the same 13 fail on `merge-1209` untouched - and one contract test
(`test_his_words_start_every_task_from_any_item`) failed once in that run and passes alone and with `tests/contract/`.

Lines: `taskuary/` +39 / -27 in 5 files. `tests/`: +43 / -21 in 3 files. The fixes did not delete more than they added: the deletions that
would (root 1's draw-time merge, root 3's filter) each change what he sees, and wait for his OK above.
