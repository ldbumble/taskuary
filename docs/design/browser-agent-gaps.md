# What is still open in Taskuary, and the one design under it (2026-12-13)

The owner asked whether the browser/agent design still has holes after weeks of work. This is the list from a replay of a real
posting routine, a scratch browser walk and two CI runs, **each claim checked against the code on master (b03b6ef7e)**. Several things a
first read called design gaps turned out to be built already; they are listed as such, so nobody rebuilds them.

Judge every item by the pillars in [AGENT-DESIGN.md](../AGENT-DESIGN.md) and the locked interactions in the repo's CLAUDE.md. Nothing here
adds a sentence to what an agent is told.

## Already built (not gaps)

| First read | What the code does |
|---|---|
| The agent does not know its task's files | `general.py` tells it what the task already made, by name, every turn ("What this task already made is in its outputs folder - ..."). In the replay it searched elsewhere anyway: a model's choice, not a missing fact. |
| A "no" on the Codex road ends the turn | `acp.pick` picks the reject that lets the turn go on ("No, continue without running it") before one that cancels; only where Codex offers nothing else does the turn end, and his words are told at the next turn. |
| A press is heard late by the held call | `verdicts.decide` reads, once, inside the press's one transaction, whether a call waits at the card (`cardrow` row), and a held call is woken by the store's own `task-changed` poke after commit (`presswait.moved`, `landed`). The design is the right one. The CI failures below are a bug in it, not a missing design. |
| Endless retries of a start that cannot happen | A start that cannot happen now is queued and retried (CLAUDE.md, no dead ends). The walk that showed 73 retries was broken by its own setup (no connector, no wall), not by the app. |
| Three post cards instead of one with tabs | Locked rule 8: a post that goes through the browser is always its own card. Correct as built. |

## The one design (proposed, for review)

Items 1-3 below have one root: **a moment that changes what is true is not written down when it happens.** A step starts running; Taskuary
changes what the agent supplied; the page passes to him and back. So the screen, the agent and the gate each guess at it later, each its
own way.

**Write each of those moments into the task's one append-only transcript (chatlog), as it happens, and let every reader read it there:**

| moment | row | who reads it |
|---|---|---|
| a tool call starts / answers | `step` started (tool, label, at) / ended (at, outcome) | the chat draws a running step and its time; a call past its deadline answers with what it has |
| Taskuary changes the agent's input | `changed` (what it was, what it is: "tour.mp4 made from tour.webm") | the call's own answer, and the agent's next turn, from the one function that writes it |
| the page is handed to him / comes back / he says no | `page` holder (him / agent / nobody) | the browser tool's gate refuses the agent while he holds it or after his no, and says so in its answer |

No new store, no new road, nothing added to what an agent is told: the transcript is already what the chat is drawn from and what a task
open reads (CLAUDE.md, locked rules 6 and 10). The rule it adds is one sentence: **a fact is written where it happens, once, and read
from there.** The reviewers should test this against the code: is chatlog the right home, what writes each row (the one door each
passes), and what existing code it deletes.

## Open

### 1. A step that runs long is invisible while it runs (pillar 3 and 6: tell the truth, show what it is doing)

A web search ran 120 s with nothing on screen, was then dropped ("did not answer after 120 s ... it changed nothing") and never tried
again; a `find_tools` call took 8 s. The chat shows a step when it ends, not while it runs. Nothing records "this call started at T and
is still going", so neither the screen nor the agent can say it.

**Design: one in-flight row per tool call.** The one door every tool call passes (`/api/mcp`, the ACP tool-call updates, the CLI hook)
writes `{task, call id, tool, label, started}` when a call starts and clears it when it answers. The chat draws a running step from that
row ("Searching the web · 40 s"); a call that outlives its deadline answers the agent with what it has so far and that it was cut, in the
one answer shape (done / not done / next). No new words to the agent: the answer is the tool's own.

### 2. What Taskuary changed in the agent's work is told only in part (pillar 3)

The replay: propose turned a WebM into an MP4 for the card and never said so; asked for "the mp4 in that folder", the agent said there
was none. Fixed for files on 14ee8ff67 (the card's sentence names the file it carried; one MP4 per video). The general rule is not yet
one place: a door that changes what the agent supplied (a file taken in or converted, a default filled from Connections, a field the
card does not draw dropped) should say so in that call's own answer, from one function, so no door can forget it.

### 3. Who holds the browser page is not a fact (pillar 4: hard-coded security; locked rule 5)

He dismissed a sign-in hand-off and the agent then clicked Sign in on the page; the browser gate stopped it. Security held, but the
agent was acting on a page it did not know he had declined. Design: the page's holder (him while a hand-off waits, the agent otherwise,
nobody after his no until the agent opens it again) is one stored fact, written by the hand-off and his press, read by the browser tool's
gate, and returned in the browser tool's own answer when it refuses.

### 4. Bugs in built designs (not design work)

- **Held call vs. press, coding road.** `tests/test_core_simple_spec.py` (`[coding]`: a write blocks at its card; a second call waits;
  no answer recaps) and `test_agent_sends_are_proposals.py::...waits_at_its_card_for_his_press` fail about 2 CI runs in 5: the press
  answers the call and a turn is also started. Cause not yet found. Start from `verdicts.decide`'s `held` read vs. the coding road's waiter
  registering its row.
- **The Assistant's "open" is drawn by two roads.** `AssistantView.jsx` draws a local "Opened" receipt, and the answer's words arrive
  later through `mergeDurableTurns`: order flips and the link is briefly missing (`rule-checks scene.covers`).
- **A failed agent start draws an empty turn** before its failure line (scratch walk, 2026-12-13).
- **The header and the card line disagree after a failed start.** `tests/test_card_invariants.py` seed 31 failed on CI's Windows runner
  (passes locally 3/3): the header said "needs you" for a start that failed (`start_failed`) while no card waited in the served read or in
  `cardrow`. Locked rule 6 wants needs-him / done / working read from one set of facts; here two readers decided it at different moments.

### 5. We cannot prove the hand-off cheaply (the test road)

A real replay needs the HIPAA AI budget (spent) or a separate walk sign-in (`~/.taskuary-walk-signin`, not made). The hand-off as the
owner lives it - the page beside the chat, his one step, the agent going on alone - has not been graded end to end on the current build.

### 6. What is owed lives on its task, nowhere else

The owed ledger (owed.py) shipped with a list on the opening page: its first run read in thirty days and drew 86 rows above the digest -
asks answered by phone or chat, rows of closed tasks, the app's own Advisor as a "person", raw promise lines from old memory - each with a
Not owed button for him to clear. That list is off the page (4b8f1fbee). A list he has to clean is the wrong design: a row that is not
owed must never be drawn, and nothing should ask him to say so.

**Design:** what is owed is a fact of the task it is on, and only there - never a list on the home page, never a section of the rail.
The task's agent reads it with the task's own material (memory.of_task, already wired); the task itself shows who waits on it and since
when, where his eye already is. It is opened only by an arrival from now on (no read-in of history), and it is closed by anything that
answers it: a message to that person on any channel, his Mark done or close of the task, or the agent's own reply. No Not owed button:
closing the task is his no. The app's own voices (Advisor, Assistant, routines) and automated senders never open one (the stored sender
class). A due day is a check-back on that task, as built.

### 7. A hold for a stranger says nothing of the risk (pillar 4: hard-coded security; locked rule 13)

A task held for a sender he has not trusted reads "You have not trusted <sender> yet: nothing runs on this until you do", whatever came
in: a first-time contributor's two-file pull request reads exactly like a message that tries to steer the agent. He is asked to vouch
blind. Triage already reads every arrival once and stores its `danger` (an attack by its kind, or none) - the risk is known and not said.

**Design:** the hold line carries the risk from what is stored, no new model call: what triage found (an attack by its kind and what it
asks the agent to do, or that it found none), and the plain facts that size it - a first-time sender, what the input would let an agent
touch (a pull request's changed files, a link, an attachment). One function writes it; the task header, the rail's row and the phone
say the same line (one road, consistent).

### 8. The care scores measured the wrong thing

The first scores (thirty days, 274 tasks) counted "39% of people answered after their last message". That counts every message with no
reply after it as a miss - but most needed none: he handled it, it was an FYI, a thanks, a thread he was copied on, an ask answered by
doing the thing. The owner, 2026-12-13: "that means I did not need to respond. Why is that an issue?" It is not. No reply is only a miss
where the person is still waiting on him: a direct question to him, unanswered on every channel, on a task he has not closed; or a
promise he made that nothing delivered. The same mistake built the 86-row owed list (6). Until a score counts only those, it says nothing,
and no score is reported as a gap.

## What is fundamentally wrong

Two things, under every item above.

**1. Facts are worked out late, by several readers, instead of written once when they happen.** Whether a call waits at a card, whether
a task needs him, whether a step is running, who holds the page, what Taskuary changed, whether someone is owed, how risky a held input
is - each is either never written, or written in one place and re-derived in another at a different moment. Every flake and every
"the agent said something untrue" traced today is two readers disagreeing, or one reader guessing what nobody wrote. The one design
above is the general fix: a fact is written where it happens, once, and every surface and every agent reads it from there.

**2. Changes are judged by tests and fakes, not by his real data before they reach him.** The owed list passed its tests and broke his
opening page on its first look at real mail; the walks that would have caught it need an AI budget and a walk sign-in that were not
there. A change that alters what he sees is not done until it has been looked at on a copy of his real store.

## Order

The one design first (it is what 1, 2, 3 and the bugs in 4 are built on), with 5 so it can be proven; then 7 and 6; 8 is re-measured on the corrected count. Within it: 1 and 5 first: one gives the owner "it shows what it is doing", the other lets us prove it. Then 3, then 2's single function. The bugs
in 4 are fixed as bugs, each with a test that fails on the old code.
