# MetaChat, stage 1: for Codex's review

Review only. Please do not edit this branch: Claude makes the changes your review asks for, then stage 2 starts.

Read with `r1-home.md` (the design) and `metachat-review.md`, both in the main folder and not committed here. Stage 1 is the design's step 1
(foundation) and the half of step 2 that needs no model: see every agent, decide what waits.

## What was built

**Two faults in the shared path**, each with a test that failed first:

- **A to-do ticked done though its card was declined.** An agent's tick was matched to its card by when the turn began, so a tick from a later
  turn missed it. It now reads which reviews the agent's calls raised (`cardrow.ASKED`). `taskuary/card.py` `tie`.
- **GitHub's checks could not be read, and nobody was told.** Where the existing `UNREAD` threshold is reached on a verdict still waited for, the
  task says so once and comes back in front of him, and the agent's next turn hears it. It wakes no agent: locked rule 3 lists checks
  finishing, not a read that failed. `taskuary/ci.py` `check_task`.

**The MetaChat tab**, with no model anywhere in it:

- `GET /api/metachat`: counts, agents, decisions and a `rev`. It writes nothing, starts nothing and marks nothing read.
- **Overview:** one line of counts, opening to each agent at work or waiting.
- **Waiting line:** what is asked, whose task, since when, **Show**, how many others, **Show all**. Its room is reserved, so nothing jumps.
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

- **What waits:** `card.front` (one card a task, locked rule 8). **What an agent is doing:** `taskstate.statuses`, `funnel.agent_states`.
  **Counts:** the rail's own rows, `lanes.level_of`. **Unchanged:** `server._revisioned`.
- **The card:** `Conversation`, `ReviewDecision`, `Letter`, `HeldSteps`, `BulkReview`, `LandingCard`, `HeldStart`, `AskedCard`.
- **One copy of a chat:** `useConversation` over `chatStore`, so a press in either view shows in both.
- **Edits:** `heldEdits`, kept by review, so a card put down keeps what he typed.
- **Presses and answers:** the routes they already had. The only new route is the read.

## Decisions, and where they differ from the design

1. **One undecided card on the table at a time.** Showing another puts an unpressed one down to a line saying it still waits, and it returns to
   the waiting line. The design does not say. Locked rule 8 allows one waiting card on his screen; rule 10 says nothing drawn disappears. The line in
   its place is my reading of both.
2. **The line names the next decision, not the one on the table.** The overview's count includes both.
3. **Show opens what it stood beside when his finger went down**, by the card's own id.
4. **The history lasts while the page is open.** A reload empties it; the results stay in their tasks. Keeping it belongs with the coordinator's
   conversation in stage 2.
5. **An answer field appears under a question.** A question with no choices could not be answered here without one. It is not the composer.
6. **No composer, no Walk button, no Later.** They would do nothing yet.
7. **The website's static demo does not draw the tab**: its answers are recordings and none exists for this read. `taskuary --demo` does draw it.
8. **Opening a task from here shows it in Chat** even if this browser last kept Game. The kept choice is not changed.

## Known gaps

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

## Results, 27 December, on this laptop

- **App tests:** the locked rules, MetaChat, toolbox, checks, batch, ticks and card files: 1,717 passed, 1 skipped, **1 failed**:
  `test_approve_carries_on.py::EveryYesCarriesOn::test_a_landing_no_agent_worked_says_so_and_starts_nobody`. It fails the same way on `51013a8b4`,
  before any MetaChat commit, and passes on `f81ef18f7`. It comes from the loop commits under this branch and is not fixed here.
- **Page tests:** 2,566 of 2,567 passed. The one failure was a button label typed in this view. It now comes from `buttons.json`; the label tests and
  MetaChat's own pass. The whole page suite was not run again after that.
- **The view test was seen to fail** with Show made to open whatever came first. `test_metachat.py` was written with its code, not before it.
- **Chrome, invented data, 1440 and 430 wide, light and dark:** no page errors. A press here shows in the task and the other way round. The email card
  is 244 px and the question 337 px before and after the press.
- **Speed:** up to 278 ms a read after a write, with 80 open tasks and 20 cards waiting. The cost is `card.front`, about 3 ms
  a task, and grows with open tasks. With 340 open and 40 waiting, while other suites ran, it was 1.3 to 2.0 s, and 10.7 s for the first read.

## Questions for the reviewer

1. Is putting an undecided card down to a line right, or should it stay open above the new one?
2. `decisions` reads `card.front` for each task that is his or has an open review. Is there a waiting state it can miss?
3. Is `chatCard.jsx` the right seam, or should `Conversation` own it?
4. Can a press in one view and an edit in the other lose his words? `heldEdits` is meant to prevent it.
5. Should `decisions` skip tasks that cannot have a card before asking `card.front`, or is its cost acceptable for stage 1?
6. Is anything here in the way of the walk, the shared phone agent or automatic progression?

## Proposed stage 2

**Talk and decide.** The composer and the shared coordinator, for the desk and the owner's private phone chats:

1. Move the parts of `remote_assistant.py` that are not about a phone into one coordinator, its conversation kept on the server.
2. It reads any task and answers "how is the login fix going?" from the records.
3. It names one recipient; the app sends his exact words and shows who received them. Nothing it reads can make it message an agent.
4. The history moves into that conversation, so a reload keeps it.

Then stage 3 is the continuous walk with automatic progression, on the wrapper over `railwalk._walk`. Several recipients come last.
