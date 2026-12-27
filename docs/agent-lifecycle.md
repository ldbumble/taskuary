# The agent lifecycle

How an agent gets a task, what it can be doing, how it ends and what brings it back - as decided with the owner on
2026-09-25 (A1-A23) and built the same day. Six states, one word and one mark each, on every surface
(`taskuary/lanes.json`). The code: `ingest.py` (auto-start), `terminal.py` (sessions, `close`, `release_task`,
`release_held`), `wrapup.py` (`wrap`, `finish`), `workerstate.py` and `general.py` (what a session needs),
`funnel.py` (`not_started_why`, `left_by_facts`), `processing_unread.py` (the rail's lane), `server.py`
(`continue_work`).

## Starting

```mermaid
flowchart LR
  H["Handed to an agent:<br/>triage, Send to agent,<br/>or Start on the task page"] --> K{"Coding, and the<br/>repository unclear?"}
  K -->|yes| C["The coding agent picks<br/>the checkout"] -->|can't tell| Q1["The card asks you<br/>which repository"]
  K -->|no| A{"Allowed to start<br/>on its own?"}
  C -->|picked| A
  A -->|switch off, first-time sender,<br/>a GitHub item, no AI| W["⏳ waiting to start -<br/>the card says why"]
  A -->|yes| S{"A free slot?<br/>(4 at once)"}
  S -->|no| QU["⏳ waiting to start -<br/>next in line"]
  S -->|yes| R["⚙️ agent working"]
  W -->|Start now| R
  QU -->|a slot frees up| R
```

## While it runs

```mermaid
flowchart LR
  R["⚙️ agent working"] --> E{"What does it need?"}
  E -->|nothing| R
  E -->|a question, a choice| AS["👋 agent waiting on you -<br/>its answers as buttons"]
  E -->|permission for a tool| AP["👋 needs your approval"]
  E -->|rate limit, API error| ST["👋 is stuck - resumes<br/>when the limit lifts"]
  E -->|quiet at its prompt| PK["👋 is waiting on you"]
  AS -->|you answer| R
  AP -->|you allow it| R
  PK -->|you write to it| R
  ST -->|the limit lifts| R
```

## How it ends, and what brings it back

```mermaid
flowchart LR
  R["⚙️ working or 👋 waiting on you"] --> X{"What ended it?"}
  X -->|the agent says done| CO{"Its pull request open,<br/>or from an issue?"}
  CO -->|yes| D0["merge? / close issue? -<br/>the close-out waits for your yes"]
  D0 -->|you approve it| D1
  CO -->|no| D1["✅ agent finished -<br/>ready to send, if a reply is owed"]
  X -->|you: Stop and save| D2["💾 session saved -<br/>report written, the task open"]
  X -->|you: Mark done| D3["The task closed,<br/>the agent stopped"]
  X -->|the session crashed or closed,<br/>Taskuary closed| D4["⏹ agent stopped -<br/>a held reply is back"]
  D2 -->|Continue| R
  D4 -->|Continue| R
```

## What stops an agent's turn, and what wakes it

Taskuary starts no turn of its own accord: something happened, and its agent hears of it once. An agent's call that raises a card waits at
that card (`presswait.py`), so there are two cases - the call is still there, and it is the one that hears; or it is gone, and the agent's
next turn does. Whether a call still waits is on the card's row (`cardrow.py`: waits, answered, gone), and a door whose caller hung up says
so at once (`agenttools.LEFT`).

| The agent stopped because | What happens next | Who hears it |
|---|---|---|
| It waits at a card or a question | You approve, decline, answer, or type instead | The waiting call; the same turn goes on |
| The same, but its call was lost (a broken connection, its app's own limit, a restart) | The same | A turn of its own, after the one at work |
| It finished its turn | Your line, a message on the task, checks on its pull request, a check-back come due, a background job's end, another agent's answer, your press on a card | A new turn in the same conversation |
| It is at work | Any of those | Your line goes into the turn where its CLI takes it; the rest is the next turn, as this one ends |
| Its process died, or its AI failed | Any of those | The next turn - what the dead one had been handed included |
| You pressed Stop | Your next line, or your press on a card it left | A new turn |
| You dismissed the card and no call waits | Nothing: a dismiss alone wakes nobody | Its next turn hears of it |

What moves the chat past a card - your line, a new message - is told; the card it set aside starts no turn by itself.
`tests/test_road_conformance.py` runs these on each road, and plays inputs in random order around turns that begin, end and lose their calls.

## The rules

| # | Rule | Decided |
|---|---|---|
| A1/A2 | A session you end is **session saved** - never "left without finishing", and ending it never writes "open again, nobody is working it" | built |
| A3 | Waiting to start says the real reason: next in line, a start that failed (and why), auto-start off, a first-time sender | built |
| A5 | Cancelling a queued start takes the agent off; the task is yours | built |
| A6 | A reply held while the agent worked comes back when the session ends - unless the agent wrote a newer one | built |
| A7 | One word and one mark per state, one name per button, everywhere | built |
| A9 | A regular agent's questions and answer choices reach you, as a coding agent's do | built |
| A10 | A regular-agent task that did not auto-start is waiting to start, not your own work | built |
| A15 | Whether an agent is asking is read from its session, the same on every surface | built |
| A16 | The Timeline's All and the work rail read one lane rule from the same facts | built |
| A17 | Agent finished is kept by why the task closed; a finish with a reply is one card, the reply to send | built |
| A18 | An accepted Advisor idea starts its agent through the same queue and slot limit as any task | built |
| A19 | **Continue** on a stopped, saved or paused agent - coding or regular - with what to tell it as it picks up | built |
| A20 | Stop and save only where a live session exists | built |
| A21 | A merged or closed pull request owes nobody a reply | built |
| A22 | Every start clears the interrupted mark, the saved mark and the queued start | built |
| A24 | A finished task whose work is an open pull request or came from an issue waits for **Close out** / **Decline** / **Not yet** - it is not done until you answer (docs/how-a-task-ends.md, The close-out) | built |
