# MetaChat, stage 1: for Codex's review

Review only. Please do not edit this branch: Claude makes the changes your review asks for, then stage 2 starts.

Read with `r1-home.md` (the design) and `metachat-review.md`, both in the main folder and not committed here. Stage 1 is the design's step 1
(foundation) and the half of step 2 that needs no model: see every agent, decide what waits.

## His agents speak in the one conversation

One conversation is the whole page. A column of agents beside it was built and taken out: it read as the regular chat. An agent that needs his answer or is done
says so in the conversation, a line with one press, and its card opens there. Those at work share one gray row over his box, "4 agents working" with the newest
step, each one's line running into it from the page's edge. A press opens that row upward into a row per agent and folds it again; the conversation keeps its
place. With no room beside the box (a phone) the row carries their pictures instead. With nobody at work there is no row. `GET /api/metachat` reads the newest
step of each agent at work with it: one row off the end of that task's log, no model call. His box is the shared one (`OneBox`), as in New and in a task.

## Codex's eighth review: what was done

Findings 1 to 4 were one mechanism: words typed to a terminal were kept as "typing" until the typing was heard from, and could go back in the queue. Each
round found a new hole in it. **It is taken out.** Words typed to a terminal are given once and marked as given at that moment, as on master. Nothing puts
them back or sends them again by itself. Where this page says "typing", "unknown", `_GIVING`, `_going`, `_typed` or `workerstate.recover` below, that is gone.

| # | Finding | Now |
|---|---|---|
| 1 | Stop put a note back while it was still being typed, so it went twice | Nothing is put back |
| 2 | A note left as "typing" for good | The state does not exist |
| 3 | A note for two questions was given again whole when its second half failed | The first answer stands. The second question is his again, with his words kept on the task |
| 4 | "Queued" over a note nobody could confirm | Gone with the state |
| 5 | Finished turns could be found by reading the whole log | Two reads, each by its own index, sorted in Python. A test checks the plan on a file with no figures |

**A failure the app knows of is still said:** under his line with Try again, or on the task for a note. That is the typing's own last word, it can only turn
"given" into "not delivered", and only his press sends the words again. `worker_event.State` now holds one thing: the kept line that carries an answer to a chat.

**What comes back, as on master:** his words read as given from the moment the typing starts. If Taskuary is closed in those seconds, they may not have
arrived and nothing says so.

**Better than master:** a Codex queue that never says whether it took the words is no longer typed to as well. It is said, and left to him.

## Codex's seventh review: what was done

All six were real, and so were the unbounded reads.

| # | Finding | Fix |
|---|---|---|
| 1 | A note stays "typing" once its terminal ends | The end of a terminal calls the one end of the delivery under way (`workerstate._GIVING`), so the note waits again and his bubble says why, once |
| 2 | Try again loses a stored line's file | The stored paths go back as files (`GeneralWorkspace` `retry`) |
| 3 | A note said to be there before it was | `waitroom` answers `typing`, `unknown` or `answered`, each only when true; the test asserts it on both paths |
| 4 | "Nothing needs you" over a permission; a stall as a question | `card.waiting` names a live terminal's permission (`PERMIT`) and no stall. A stalled agent's status is "agent stopped". A permission is given on the terminal's own screen, so its row leads to the task |
| 5 | "Wrote ab.txt" for a write that failed | "Writing ab.txt did not work", in the swarm's lanes too (`swarmLanes.doingOf`) |
| 6 | A finished agent missing from a busy hour | Turns are found by when they ended (`idx_turn_ended`), whatever was written since |
| - | The read grew with every task ever made | Only open tasks are read, and closed ones that finished within the hour |

**The tab is in the menu** beside Chat, never in the website's demo; `#metachat` opens the page too.

**The rail** still lists a stalled agent among those that are stuck, with its reason, as on master. Only its status word changed.

## Codex's sixth review: what was done

All six were real. The pattern was one hold too many and two roads for one hand-over, so this round removes more than it guards.

| # | Finding | Result |
|---|---|---|
| 1 | A stopped agent's question held his lines for good | The hold is deleted on every surface, not narrowed. A line that names no question goes in as on master: it answers what a live agent asks, or opens a stopped one again |
| 2 | "2. Visa" then "1. Pro" both went to question two | `split_answers` takes each number once, in any order |
| 3 | A note withdrawn while it was being typed still went in | `waitroom._going` is the one hand-over for notes, as a next line or as an answer. They leave the queue before the first key and wait again if they never went, or if a restart cuts the typing |
| 4 | An elicitation answered by a line sent before it was seen | As on master, now that the hold is gone. See the risk below |
| 5 | A note said to be there before it was | The state is `typing` until the terminal confirms, and every surface says it is going in now |
| 6 | The phone's old choices lost when the send fails | Left as on master: the act has run by then, so the old choices are spent, and the message that did not arrive is kept and sent again with its own. Its numbers, acts and question are now kept in one write |

**The risk that comes back with 1 and 4, as on master.** A question that arrives in the instant between his looking and his sending is answered by that line. A line that names a
question still answers only that one, and a stale name is still refused.

## Codex's fifth review: what was done

All ten findings were real. Two of them (2 and 3) were ours. Before any fix, every road from "he sent something" to "the agent has it" was listed, and
each now has one place that says taken and one that says failed:

| Road | Taken | Failed |
|---|---|---|
| Chat | `take_kept`; for a turn that must first find its AI, `line_over` once it has one | the session's own `except` |
| Coding agent over ACP | `take_kept` | its start's `except` |
| Terminal that asks | `_put`'s `settle` | the same |
| Terminal at rest | `waitroom._typed`, on the typing's own word | the same |
| Phone, Teams, MetaChat | none of their own: they call the roads above | |

| # | Finding | What was done |
|---|---|---|
| 1 | "He saw no question" was left out | It is said (`target: ""`). Such a line waits by the box while a question stands, and neither answers it nor sets it aside. A caller that names nothing keeps today's meaning |
| 2 | A row that waited for good | The reply says whether a line was kept. Where none was, the row goes, and the question's card says Sending, then Answered, with his words |
| 3 | A start with no AI kept the question answered | It is answered once the turn has its AI. The browser walk found the other half: the card read only the newest run's record while the box read the task's, so the card stayed "Answered" over a box asking again. Both read the task's |
| 4 | A pick with a file | The phone refuses it with the same sentence, choices kept. Teams and Slack say that a file was not taken |
| 5 | Choices, acts and the shown question kept apart | One write, after the send succeeds; a message sent later carries its own |
| 6, 7 | A guessed keystroke; a parked line said as given | The caller that resolved a pick says so; the typing's own word files the line |
| 8 | Commas and line breaks in a numbered answer | Kept. After a restart a group is still answered as before |
| 9 | A question asked again kept its old pick | The picker opens empty |
| 10 | The failed row lost its chips | Kept, and sent by Try again |

`waitroom._deliver`'s second typing, the guess on digits, the doubled binding in the phone and the Assistant, and the unused `agent` are gone.

`browser/answers.mjs` is the walk: a terminal's question answered from the box (on its way, there, not there and tried again) and a chat's that comes back.

**Changed since.** An answer typed to a terminal is his own right-side bubble from the press, like every line of his, and its card keeps its size. One that did not get there says so under the bubble, with Try again.

## Codex's fourth review: what was done

Every open finding was real. The operation was right, but the real screens did not feed it, and the door test hid that by supplying the question's name itself.

**The shape.** What he answers is fixed when it is SHOWN, and "delivered" has one source.

- **The page** reads the asking his box answers from the server (`answers` in the conversation read: an agent's question, or a review's as `rv<id>`). It is
  taken as he presses, and stays with the line through an upload, a failure and Try again, with that line's own files.
- **The phone and Teams** keep the question the last card showed (`remote_shown`). A number, typed words and Answer it all use it.
- **A kept line is its own receipt.** Its answer is stored as `line:<id>` and settled when a turn takes the line. A start that fails, or a line taken
  back, gives the question back.
- **Not known is its own outcome.** It is never given again by itself: his words are on the task and the question is his to look at.

| # | Finding | What was done |
|---|---|---|
| 1, 10 | The page's box and its files | `sendLine` carries the asking and the row's own files; the road that put files back in the box is deleted |
| 2 | The phone looked the question up again | The shown one is stored and used |
| 3 | Kept read as told | On its way until the turn takes it |
| 4 | A pick with a file | The pick is resolved first. A file with a pick is refused with the reason, before anything is typed |
| 5 | Cut words; a timeout given again | Words and file names are stored whole. `terminal.Unsure`: never typed as well, and a stop never replays |
| 6 | Grouped answers typed over each other | Each goes on the last one's confirmation; the rest are his again where one does not land |
| 7 | A lost paste, or an exception while typing | Neither is delivered, and both end the record |
| 8 | A review answer's files | Kept in the same result as the words |
| 9 | An answer became `agent.continue` | An answer to the question on the table is that question's, whether or not a run is up |

`_put`'s unused `send` is gone, and with it `_put`'s `state` and the page's `onAttachBack`.

**The doors now start from the screen.** Each row of `tests/test_answer_doors.py` first draws what he sees (the page's read, or the message the phone sent)
and answers with only that. The page's own box is rendered, typed in and sent by Enter in `oneChatReader.test.mjs`; both use the one body in
`tests/fixtures/box_answer.json`. The phone's walk draws no Answer it today, so that row sends a card which has it.

**Left as it was:** a review question whose turn could not start stays answered, its line waiting for the next turn, because a settled card never comes back.

## Codex's third review: what was done

Commits `80be31210..metachat`. Every finding was real. "Master" means released 0.5.1.20 has it too.

**The shape.** The same bug came back in a new place each round, because each screen had to remember which question it was answering. Now:

- **One stored answer.** A press writes one record before anything is delivered: the asking's name, his words, pick or files, and that it is on its way
  (`worker_event.State`, `workerstate.claim`). The delivery's own confirmation settles it, the terminal's typing included. A failure puts the question
  back and keeps his words on the task.
- **One operation.** `workerstate.answer` takes every answer. It keeps the terminal's label-to-keystroke conversion; the line road takes only an agent
  that reads prompts.
- **The name cannot be lost.** An answer that names no question is refused there. A plain chat line that answers nothing is as before.
- **A start of the app** reads what was on its way (`workerstate.recover`). Words go again to the same question. A pick or a permission never does:
  the question waits again and the task says why. An agent that went on working before the stop had it.

| # | Finding | Where | What was done |
|---|---|---|---|
| 1 | Recorded, never delivered | Master; the restart gap is this branch's | The record above. A group that fails keeps each of its answers |
| 2 | A terminal choice sent as text | This branch | `takes_line` is narrowed; a choice always goes through `answer` |
| 3 | Try again answers a replacement | Master, with no name at all | The failed line keeps the name, and its question can be answered again |
| 4 | Typed phone and Teams answers | Master | `answer_agent`, "Answer it" and files carry the name. The unnamed save is gone |
| 5 | Phone Trust covers unseen words | Master has no check; the double read is this branch's | One hold object makes the warning and the act. No name, no trust, at the screens that draw it |
| 6 | A review answer dismisses another question | Master | It protects the others through the turn it begins, as a worker answer does |
| 7 | Refused, yet "kept" | This branch | `kept` only when a row was stored |
| 8 | The PR push sends a newer commit | Master | It pushes the approved hash to the branch (`b9b249d76`) |
| 9 | An unrelated card ticks a to-do | Master | Cards naming another item are left out, and the turn decides, not ten minutes (`f3e09ad82`) |

Both deletions are done, with `answer_group`, `/worker/answer`, `/worker/answers` and the page's `answerAgent` wrapper.

**Every door** (corrected by the fourth review: these rows were handed the question's name by the test, not by their screen) (`tests/test_answer_doors.py`, each against a first press, a replaced question, a failed delivery, a retry after a replacement and a stop
in the middle): the chat box (task page, MetaChat, the game's card), the box with a file, the question card, a phone's or Teams' number, a typed phone
answer, the model's own `agent.answer`, "Answer it" then words, the operation, the operation with a file. The page's Try again is driven in the mounted
chat, `website/test/oneChatReader.test.mjs`. The terminal is a stand-in in all of them.

**Not in the table**, because they name no worker question: an owner's line in a chat bound to a task, Developer mode's message to an agent, notes in the
waiting room, a page step's "I'm done", and his reply sent outside the app.

**Stopped on, and why**

- `/api/tasks/{id}/trust` and the `task.trust` operation still take a press that names no words. The locked test
  `test_his_press_starts_the_work_contract.py` posts exactly that and expects it to work. The page, the phone and Trust-and-start refuse it instead.
- Words that failed after he left the chat come back to that task's box as plain text, without their question.

## Codex's second review: what was done

Commits `472be4954..37532b83e`, then the merge of 0.5.1.20 (`cbd236ad6`) and one change it called for (`9c7e44ed4`). Findings 1, 2, 3, 6 and 13 were one flaw and got one fix. **An asking has one name** (`target`): the event that first asked
it (`worker_event.Ask`, `workerstate.ask_id`), kept when another run takes it over, or `rv<id>` for a questions card. It rides on every place a
question is shown, and comes back with the answer. **One operation takes an answer** (`workerstate.claim`): in one transaction it looks that the question
still waits and settles that one, or its own group, before anything is delivered; a delivery that fails gives it back. An ordinary line that names no
question behaves as before.

| # | Finding | Real | What was done | Test |
|---|---|---|---|---|
| 1 | One answer settles others | Yes | The name reaches `line_answers` and `by_line`; only it or its group is settled. The other questions still wait while the agent works on the answer | `test_metachat.py` `…settles_the_one_question_it_names…` |
| 2 | Task page and phone answer a replacement | Yes | Both hand the name back: the task page's queued prompt, the game's card, a phone's or Teams' numbered choice, and "answer the agent" | `…tap_under_a_question_that_was_replaced…`, `…carried_onto_the_next_run_keeps_its_name…`, `test_phone_walk_ux.py` `…answers_offered…` |
| 3 | Phone and MetaChat both deliver | Yes | Both go through the claim | `…from_metachat_and_one_from_the_phone_at_once…`: two threads, a barrier, six rounds |
| 4 | Trust covers someone he never saw | Yes | A press carries a name for the exact set of messages (`senders.unvouched`), checked inside the write. A changed set is refused, and names everyone a new press would trust. Every Trust button, row and phone included | `test_origin.py`: an older message joins late |
| 5 | Landing has an unchecked path | Yes | Each ask has its own `rev`. `_land` reads the work once, checks his press against that read, and lands that commit by its hash. The first read is gone. Both phone paths carry it | `test_landing.py`: a commit, or an ask, between the press and the merge; two asks in one second |
| 6 | A pick replaces words meant for another | Yes | Picks are held by the asking's name and let go only once taken. His typed words are always in the line | `questionsCard.test.mjs` |
| 7 | A fresh list without the card spins forever | Yes | `useConversation` says when a read failed. MetaChat asks again until the card is there, and says so over a card it could not read again | `metachatView.test.mjs` "a card not in the list yet…" |
| 8 | A running bulk card comes back as waiting | Yes | `card.his` leaves out what `cardrow.running` runs; a stopped one returns | `…bulk_card_at_work…` |
| 9 | A page step loses its review | Yes | It is its step card's row, drawn by `chatCard`. MetaChat's own drawing of it is gone | `test_metachat.py` `…step_on_a_page_is_the_step_card…` |
| 10 | A failed card with no way on is read for good | Yes | A failed card is over once the server no longer counts it as his | `metachat.test.mjs` "settled is said by its own card alone…" |
| 11 | The GitHub warning reopens, or comes twice | Yes | What is said and the record that it was are one transaction. A read that another one overtook says nothing. `general.nobody` never opens a closed task, whoever calls it | `test_proof_ci_proposals.py`: two reads at once, and one closed at that moment |
| 12 | A to-do depends on an unrelated card | Yes, my regression | A card that names the to-do holds it in any turn. One that names none holds only a tick of its own turn | `test_agent_toolbox.py`: the letter and the research |
| 13 | Two ways of sending a line | Yes | `answerAgent.js` `sayLine` is the one send. MetaChat's line ids, retry record and draft store are gone; its drafts use `unsent.js` | the view tests above |

**Lines:** app and page code 370 added, 293 removed; tests 169 added, 54 removed. It adds more than it deletes: the names on Trust, landing and
answers are carried by every surface that shows one.

**After 0.5.1.20:** a card whose send failed stays, with Try again, beside the one its agent raised next. `card.his` now counts every card drawn waiting,
not the newest alone, so MetaChat lists both: the unpressed one first, the failed one as "Look at …: it did not go". Each has its own name. One he
pressed that failed stays in the history (`chatStream.stillOwed`), never put down as if unpressed.

**Not taken word for word (the third round settled this, above):** 3 asked for one claim across both paths. Permissions and terminal choices are still delivered by the worker's own road,
because a line cannot answer them. The server picks the road; the claim in front of both is the same one.

**Known limits:** Trust from the desk's walk card uses the set as that card was drawn. An older page still open after an update sends no name, and is treated as before.

## Codex's first review: what was done

Where a row below names `target_of`, `_giving` or `keepWords`, the second round replaced it.


Every finding was checked against the code. All twelve were real. Commits after `8dc70bcf2`. "Fails before" means the test was run on `8dc70bcf2` and failed.

| # | Finding | Real | What was done | Test (each fails before) |
|---|---|---|---|---|
| 1 | A stale answer reaches another question, or opens a closed task | Yes | An answer may name the one asking it is for (`target`, `workerstate.target_of`). `take_line` looks inside its own transaction, before it opens, keeps or records anything, and answers 409. His words stay in the field. Without a `target`, a line behaves as before | `test_metachat.py` `…no_longer_waits_is_refused…` |
| 2 | His typed answer disappears | Yes | Kept by decision outside the field (`metachat.js` `keepWords`). Only the words that were taken are let go. Beside a settled question they stay, said as not sent | `metachatView.test.mjs` "his typed words outlive…" |
| 3 | A second, incomplete answer path | Yes | `answerAgent.js` is Chat's road, taken out of `GeneralWorkspace.jsx`, and both views use it. A grouped ask is answered whole. The same words asked again are a new asking. Two answers at once deliver one (`workerstate._giving`) | `test_worker_events.py` `…asked_again_takes_an_answer_again_and_two_answers_at_once…`; "a choice of an agent at rest…" |
| 4 | Landing and Trust act on something newer than he saw | Yes | A landing press names the ask and commit its card showed; another in its place lands nothing and tells no agent. The held chat's Trust covers the messages its line had read, and a stranger who wrote after stays held | `test_landing.py` `…replaced_lands_nothing…`; `test_origin.py` `…who_wrote_after`; "a stranger's Trust covers…" |
| 5 | A tabbed card becomes another decision after one press | Yes | A card has one `key` for life (`card._key`): its set, or its first review | `test_metachat.py` `…card_with_tabs…` |
| 6 | The waiting list omits and invents | Yes | `card.his` is the one reader, for the task's status and MetaChat: pending, failed, then posts to check. A press under way is not in it | `…post_to_check_waits_on_him_and_a_send_under_way_does_not` |
| 7 | A failed or stale read strands him | Yes | Both reads are asked again until they land, 3 to 30 s apart, with Try again. "No longer waits" is said only after a fresh read; a decision is settled only by its own card | "a card that cannot be read…"; "settled is said by its own card alone" |
| 8 | A slow response takes the keyboard back | Yes | Focus once, at Show. The later pass scrolls only if he has neither moved focus nor scrolled | "a slow card takes the keyboard once…" |
| 9 | Settled cards keep their tasks alive | Yes | A task is read while MetaChat is on screen and something can still come of the card: a send on its way still is | "a settled card is read no more…" |
| 10 | The read's cost grows with the inbox | Yes | Each decision is kept under its task's own write mark (`chatlog_task.Rev`), so a read looks again only at tasks that moved. The candidate list Codex proposed was not needed once that was in | `…read_again_only_for_the_task_a_write_touched` |
| 11 | The GitHub warning opens closed work, or repeats | Yes | The task is looked at once more before anything is said on it, for the checks' own news too. The kept record is replaced, not changed in place | `test_proof_ci_proposals.py`, two tests |
| 12 | A waiting agent leaves the overview after a restart | Yes | An ended agent whose own card waits is listed by that card's record. A card no agent raised brings none | `…in_the_overview_after_a_restart…` |

**Speed (10), the same fixture on the same machine, one after the other:** 340 open tasks, 40 emails waiting.

| Read | Before | After |
|---|---|---|
| First | 2,768 ms, 38,479 statements | 2,878 ms, 38,833 statements |
| Again, nothing changed | 519 to 611 ms, 4,397 | 25 to 28 ms, 13 |
| After one task was written | 614 ms, 4,513 | 70 ms, 152 |

The first read after the app starts is not faster: most of it is the rail's own first build.

**What can be released without MetaChat:** the four commits this list named (`0848ba79b`, `9244e744f`, `b2961de6a`, `7d9e64fc0`) are not to be released alone: each needs its
second-round fix with it. The to-do, checks, landing and Trust fixes are commits of their own; the answers' one name changes the server and the page together.

**Left as they are:**

- An older landing that the agent has since asked again says so in words. The landing card draws a task's newest ask, in Chat as here.

## What was built

**Two faults in the shared path**, each with a test that failed first:

- **A to-do ticked done though its card was declined.** An agent's tick was matched to its card by when the turn began, so a tick from a later
  turn missed it. It now reads which reviews the agent's calls raised (`cardrow.ASKED`). `taskuary/card.py` `tie`.
- **GitHub's checks could not be read, and nobody was told.** Where the existing `UNREAD` threshold is reached on a verdict still waited for, the
  task says so once and comes back in front of him, and the agent's next turn hears it. It wakes no agent: locked rule 3 lists checks
  finishing, not a read that failed. `taskuary/ci.py` `check_task`.

**The MetaChat tab**, with no model anywhere in it:

- `GET /api/metachat`: agents, decisions and a `rev`. It writes nothing, starts nothing and marks nothing read.
- **The top:** one sentence, what needs him and then how many agents work. Under it a row per agent over the last hour: its task, a line with a mark where each
  recorded step happened, and what it is doing now. Needs him first, then working, then finished within the hour. A row that needs him opens its card; any other opens its task.
  It is drawn by the swarm's own `Track`; the words are the chat's step labels, the card's own ask, or the task's status. Steps closer than 10 seconds share one mark.
- **On a phone** only rows that need him show, and the one whose card is on the table, then "Show N others". At a desk, more than six get the same line.
- **Waiting line:** the next decision and **Show**. Its room is reserved, so nothing jumps. The counts row, Show agents and Show all are gone.
- **History:** Show brings that task's own card. A settled card stays with its result. Nothing is on the table on opening.
- **A question** can be answered by its choices or in his own words, in a field that names the task and goes to that task's agent only.

## Files

| File | What |
|---|---|
| `taskuary/metachat.py`, one route in `server.py` | the snapshot |
| `website/src/MetaChatView.jsx`, `metachat.js` | the view, and its choices kept apart from its drawing |
| `website/src/chatCard.jsx` | the one drawer of a chat's card, taken out of `TaskPage.jsx`, which now uses it |
| `TaskHubPage.jsx`, `canvasLinks.js` | the tab and its address `#metachat` |
| `tests/test_metachat.py`, `website/test/metachat.test.mjs`, `metachatView.test.mjs` | tests |
| `website/browser/metachat.mjs` | the browser run: seeds invented tasks, presses, takes pictures |

## Reused, not rebuilt

- **What waits:** `card.his`, every card of a task that is his to move. **What an agent is doing:** `taskstate.statuses`, `funnel.agent_states`.
  **Counts:** the rail's own rows, `lanes.level_of`. **Unchanged:** `server._revisioned`.
- **The card:** `Conversation`, `ReviewDecision`, `Letter`, `HeldSteps`, `BulkReview`, `LandingCard`, `HeldStart`, `AskedCard`.
- **One copy of a chat:** `useConversation` over `chatStore`, so a press in either view shows in both.
- **Edits:** `heldEdits`, kept by review, so a card put down keeps what he typed.
- **Presses and answers:** the routes they already had, and `answerAgent.js` for the road an answer takes. The only new route is the read.

## Decisions, and where they differ from the design

1. **One undecided card on the table at a time.** Showing another puts an unpressed one down to a line saying it still waits, and it returns to
   the waiting line. The design does not say. Locked rule 8 allows one waiting card on his screen; rule 10 says nothing drawn disappears. The line in
   its place is my reading of both.
2. **The line names the next decision, not the one on the table.** The sentence at the top counts both.
3. **Show opens what it stood beside when his finger went down**, by the card's own id.
4. **The history lasts while the page is open.** A reload empties it; the results stay in their tasks. Keeping it belongs with the coordinator's
   conversation in stage 2.
5. **An answer field appears under a question.** A question with no choices could not be answered here without one. It is not the composer.
6. **No composer, no Walk button, no Later.** They would do nothing yet.
7. **The website's static demo does not draw the tab**: its answers are recordings and none exists for this read. `taskuary --demo` does draw it.
8. **Opening a task from here shows it in Chat** even if this browser last kept Game. The kept choice is not changed.

## Known gaps

- **The top grows by a row** when a new agent starts, or, on a phone, when another task begins to need him. A state change of a row already shown keeps its height.
- **The read, ten agents at work with 400 steps each, 80 open tasks, 20 cards:** 60 ms median, 122 ms at most, on this laptop, and the same with 3,000 closed tasks (260 ms before they were left out). The hour is one query (about 20 ms), capped at the newest 6,000 chat rows: a busier hour is cut at its old end.

- A reply can carry a close or merge on the same press. The task page reads that from the task; MetaChat only has it where the chat's row holds it.
  Where it does not, the reply goes alone and the close waits as its own card. Nothing extra runs. Read in the code, not tried.
- "View original" is not on a reply shown here: the view does not read the task's messages.
- A step on a web page is shown as its card. The page itself opens in the task.
- **Not looked at in Chrome:** landing, Trust, web-page and bulk cards. No real agent ran, so agent lines are tested with stand-ins only.
- **An answer in his own words** is proved through the real route in `test_metachat.py`. The browser's stand-in agent does not settle the question, so
  the settled picture of it has not been seen.
- An outage of the network counts as GitHub not answering in the checks fix.
- Developer mode's "Ask first" and other controls of a task's head are not here, by design.

## Locked rules

Nothing in `tests/contract`, `LOCK`, `CLAUDE.md` or `agents.md` was changed. Rule 10 says "A card is drawn once, where the agent raised it". The
owner agreed on 27 December that MetaChat may show everything from an agent. Proposed wording, for his written OK, after that sentence:

> MetaChat may show the same card as well, when he asks for it there: one card in two places, pressed once, both saying what came of it (the
> owner, 2026-12-27: "yes meta chat it can surface everything from a agent including approval").

## Run it

```
export TASKUARY_HOME=<an empty folder> PYTHONPATH=<this worktree>      # never without a scratch home
python -m pytest -q tests/test_metachat.py tests/contract
cd website && npm ci
node --test test/metachat.test.mjs test/metachatView.test.mjs           # Node 22
node browser/metachat.mjs <output folder>                               # Chrome, a disposable home, invented data
```

## Results, 28 December, on this laptop

- **Third round, server:** the locked rules, `test_approve_carries_on.py`, MetaChat, the card invariants, the door table, the phone and Teams files and every
  test file changed: 2,789 passed, 1 skipped, 3 failed. One was a test of a deleted route, since corrected. The other two (`test_phone_follows_up.py`
  `…finished_with_nothing_for_you…`, `test_phone_approved.py` `…leads_with_mark_done`) fail on released 0.5.1.20 and pass on today's master.
  `…a_turn_too_short_for_the_rail…` hangs when run alone, here and on master, and passed in the full run.
- **Third round, page:** the whole suite, 2,585 passed.
- **Third round, old code:** the door table and the new MetaChat tests on `80be31210`: 51 failed, 33 passed.
- **After the merge:** the locked rules, `test_approve_carries_on.py`, the card and status files and every test file changed here: 2,016 passed, 1 skipped,
  none failed. `test_card_invariants.py`: 68 passed.
- **Before the merge, on the second round's code:** nearly every other app test file that touches it. The failures left were four, none from here:
  `test_signin.py` `…told_only_that_it_is_signed_in`, `test_goals_promises.py` `…promise_is_owed_there` and `test_totp.py`
  `…types_the_code…` fail on `472be4954` too; a `test_webtools.py` test passed when run alone.
  After the merge those four files were run again: only the `test_goals_promises.py` one still fails. The other files were not run again.
- **Page tests, after the merge:** the whole suite, 2,584 passed, none failed.
- **The second round's race and stale-answer tests** were run on `472be4954` and failed there.
- **The view test was seen to fail** with Show made to open whatever came first. `test_metachat.py` was written with its code, not before it.
- **Chrome, invented data, 1440 and 430 wide, light and dark:** no page errors. A press here shows in the task and the other way round. The email card
  is 244 px and the question 337 px before and after the press.
- **Speed:** in the table above.

## Questions for the reviewer

1. Is putting an undecided card down to a line right, or should it stay open above the new one?
2. `card.his` now decides what waits. Is there a waiting state it can miss?
3. Is `chatCard.jsx` the right seam, or should `Conversation` own it?
4. Can a press in one view and an edit in the other lose his words? `heldEdits` is meant to prevent it.
5. A kept decision rests on its task's write mark and its status; Trust and a press under way are read every time. Can another one go stale?
6. Is anything here in the way of the walk, the shared phone agent or automatic progression?

## Proposed stage 2

**Talk and decide.** The composer and the shared coordinator, for the desk and the owner's private phone chats:

1. Move the parts of `remote_assistant.py` that are not about a phone into one coordinator, its conversation kept on the server.
2. It reads any task and answers "how is the login fix going?" from the records.
3. It names one recipient; the app sends his exact words and shows who received them. Nothing it reads can make it message an agent.
4. The history moves into that conversation, so a reload keeps it.

Then stage 3 is the continuous walk with automatic progression, on the wrapper over `railwalk._walk`. Several recipients come last.
