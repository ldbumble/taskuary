# Working in this repository

## Never commit the owner's own data

This repository is **public**. It is also built by reading one person's real mail, so the pull is
constant: the quickest way to write a test for a bug is to paste the message that caused it, and
the clearest way to explain a fix is to name the people in it. Both put a private thing somewhere
it cannot be taken back from — a commit message, a fixture, a comment, a screenshot.

**None of it goes in.** Not in code, tests, fixtures, docs, comments, commit messages, or images:

- names of colleagues, senders, residents, patients or customers
- company names, facility names and numbers, internal repository names
- mailbox addresses and the domains around them
- what a real thread actually said, where it identifies the people in it
- anything a divestiture, a contract or a salary could be read out of

What a bug NEEDS is its shape — a forwarded chain, a report that repeats, two mails in one poll.
Write that, with invented people. A test reads better for it, and the failure it pins is the same.

### The stand-ins this repository already uses

Addresses use RFC 2606's reserved names — `*.example`, `example.com`, `.test`, `.invalid` — and
nothing else. `tests/test_demo.py::test_nobody_real_is_in_it` enforces that for the demo world, and
it asserts the invariant rather than naming any real domain, which is the pattern to copy: a guard
that spells out the thing it guards against has published it.

| for | use |
|---|---|
| the owner | Alex Doyle, `alex@northwind.example` |
| their company | Northwind, `northwind.example` |
| colleagues | Erin Blake, Gail Moreno, Paula Vance, Ray Colton, Marcus Reed, Omar Keller |
| a vendor | `vendor.example`, Payworth, Trainly, Spendly, PhishGuard |
| repositories | `northwind/ledger`, `northwind/portal`, `org/app` |

**The one exception** is the connector catalogue (`taskuary/connectorcatalog.json`,
`website/src/logos.jsx`, `docs/site/connections.md`, the keyword list in `taskuary/reports.py`).
Naming PointClickCare, ADP, Epic or Cerner there says what this app can connect to. That is a
feature of the product, not a fact about its owner.

### A commit message is public too

Say what changed and why it was wrong. The story can keep its shape without its cast: "a sender
wrote twice in one morning", not the sender's name; "two divested sites", not which ones. If the
detail is what makes the commit understandable, it belongs in the code comment — with invented
names there as well.

### Screenshots and recordings

`docs/*.png` and `docs/product-demo/*.mp4` are shot from a running app. Shoot them against the
demo world (`taskuary --demo`), never against a live mailbox, and check the sidebar, the titles and
the notification tray before committing the frame.

## How this product is built: the owner's rules

The north star, in the owner's words: **"job of agent is to be helpful and do as much as possible."**
The agents run the show; the code's job is to give them the right tools, tell them the truth, and
keep the few things that must be exact, exact. Every change and every audit is judged against the
rules below.

### The pillars of a good assistant

The owner, 2026-11-29: "The agent design is really not that hard ... a few pieces all together to make
sure user is never dropped and it all works well and agent says truthful and always tries to help."
The full framework - the app's goal, each pillar, the flow, build and verification rules - is
[docs/AGENT-DESIGN.md](docs/AGENT-DESIGN.md); every agent building here reads it first.
Every flaw found is traced to the pillar it broke, and fixed there - generally, for every road (his own
Claude and Codex CLIs and an AI card alike), never as a special case. Bad UX is bad design 99% of the time.

1. **Instructions** - flexible, never a rulebook: who the owner is (SOUL/JOB), the task's material as
   facts, and one sentence of its job. The agent decides how to do the work.
2. **Memory** - what he said and what his actions confirmed, short, learned by itself, read where it helps.
3. **Tools that work** - few up front, the rest found through one door and callable at once; each says
   what it does, never how to behave; each answers the truth in one shape: what was done (from
   Taskuary's records), what was not and why, and the way on. The browser is one of them.
4. **Hard-coded security** - the only rules in code: what an agent may touch, and which acts wait for his
   press.
5. **Action cards** - every write is one card he can edit and press; the press does exactly what was shown
   and says what came of it (the locked interactions below).
6. **Visual cards** - views that show what words cannot (tables, charts, who is free when, choices), never
   repeated in prose.

### 1. The agent does the work

- Whatever arrives that needs work or an answer goes to the task's agent **as it arrives**: no
  second voice drafts, judges or edits for it (no one-shot writer, no side model rewording its
  cards or asking questions in its name).
- The agent goes as far as it can by itself. Where the next step is the owner's to press, it sets
  that step up as **one action card** and says what it will do after the press ("deploy, then I
  reply that it is live"). When the press comes it is woken and does it.
- Inside a task only the task's agent recommends. The Assistant and the Advisor speak on the rail,
  and act when the owner asks them to.
- A missing fact only the owner has is **one question in the task**, never a guess sent as their
  answer, and never a question on the rail.

### 2. AI for judgement, plain code for actions

- **Meaning is a model's to read**: is this a question, is it urgent, is it finished, what kind of
  work is it, who is a person. No word lists, keyword tuples or regexes decide meaning. A regex may
  parse structure (a header, a command's grammar, a marker the app itself wrote).
- **Actions are deterministic**: sending, pushing, paying, saving, deleting, scheduling, and the
  record of what was pressed are plain code, the same every time, with a test. Anything that
  leaves the computer or cannot be undone is **held as a card for one press** - never done
  silently, never flatly refused where the owner could simply say yes.
- **No model call where stored facts already answer**: a review's status, an audit row, a worker
  event, a setting, a message's stored sender class.
- A rule that is the same every run is code, not a prompt: a routine's script step computes it,
  and an AI step reads what it printed.
- Guidance to an agent is general - one or two sentences where it is told its job - never a rule
  per scenario. If the prompt grows, something else in it should go.
- **The code never tells an agent how to do its job** (the owner, 2026-11-23, said many times). An
  agent gets CONTEXT (the owner, SOUL/JOB, memory, the task's material and history, what his screen
  shows - as facts), TOOLS (each tool's description says what it does, never how to behave), and
  ONE SENTENCE: do what is asked; a step that needs the owner's yes or something only they can give
  is an action card; otherwise do not bother them. The agent decides how a turn ends. Only security
  is hard-coded: what an agent may touch, and which acts wait for his press.
- **A fix never adds a sentence to what an agent is told, and never adds a special case.** It
  changes state, a tool, a card or an action - and it should delete more than it adds. A fix that
  needs words to the agent to work is the wrong fix.

### 3. One road, less code, robust code

- **One road per job.** Before adding a function, find the one that already does it and make that
  one serve. Two paths deciding the same thing drift, and the drift is the bug.
- **Shared and short.** A fix that removes a duplicate beats one that adds a case. Dead code left
  by a change goes in the same change.
- **Consistent.** The same fact reads the same on the rail, in the task, on the phone and in what
  the agent is told: one function says it, every surface calls it.
- **Robust means it handles the shape, not the example.** No special case per provider, sender,
  host or task kind where one general rule can serve.
- **Tell the truth.** Never say something is being done when nothing is doing it; never "sent",
  "taken off" or "asked" for something that did not happen; an agent is told whose decision a no
  was.

### 4. No dead ends

A dead end is any state where something is owed and nothing is running, nothing is said, and no
button is lit. For every state ask: who moves next, and can they see how?

- A start that cannot happen now is **queued and retried**, or says why in one line.
- Every press shows its result on what was pressed (a card says what it did, never repeated as a chat line) and reaches the agent once.
- A failure is kept where it happened, with the way past it.
- Nothing an agent can call answers without saying what to do next.

### 5. What a stress round covers

Push shapes through the **real** code and follow each one to the end - who works it, what the
owner sees, what a press does, what the agent is told after. A round is not finished until it has:

- **Every sender class** from arrival to every card that names a recipient: a person, a stranger,
  an automated notice, a list, a no-reply address, the owner's own message.
- **Timelines on one task**, not single arrivals: a draft exists, the owner answers outside the
  app, the sender writes again, a press, a second press, a restart in the middle.
- **Real session shapes** fed through to the chat: a long session the CLI compacted, a resumed
  one, a tool error, a turn that ended mid-work, a session that ended before its press.
- **Everything that rides into a prompt, through every door**: a picture, a PDF, a sheet, a report, a
  dashboard, an FYI, a routine - attached in New, on a chat's line, a coding task's line, Send to agent and
  Continue - followed until the agent has READ it (its own log, not the app's), and shown on his line.
- **Every action against every answer**: approve, edit, reject, withdraw, replace, pressed twice,
  pressed after the agent stopped, a press whose execution fails.
- **Every way a start can be refused**: the switch off, no AI, a full house, a stranger held, a
  channel that waits - each must queue, light a move, or say why.
- A bug the owner reports from the live app is added to the round as its shape, with invented
  people, before it is fixed - and first check which build the running app is on.
- **Every on-screen scenario is recorded and watched** (`website/browser/recorder.mjs`), before and
  after a fix: a flicker, a jump, a thing that appears then moves, or a blank beat is a finding even
  where every assertion passed.

Then the same pass for the code: duplicate roads folded, dead code deleted, fixed rules that judge
meaning and model calls that plain data could answer listed with file and line.

### 6. How a fix lands

- A test that fails on the old code and passes on the new, in the nearest existing test file,
  reproducing the live shape - timing and order included.
- What changes what the owner sees or presses beyond these rules is asked first, in plain words.
- Small commits straight to `master`; targeted tests locally, the full suites in CI; red CI is
  fixed forward at once, rerunning only what failed.
- tests/contract/ is locked: no agent edits it or its LOCK without the owner's written OK.

### The basic interactions (locked)

How a card is raised, pressed and handed off never changes without the owner's written OK. Each
rule below is pinned by a plain test in `tests/contract/` (the real tools and routes, no browser,
no model); `tests/contract/LOCK` holds the hash of those files, of this section and of what every
agent is told about its cards (`taskuary/templates/agents.md`), and `tests/test_contract_lock.py` fails
when any of them differs. A contract test that fails is a broken
product: fix the code, never the test.

1. **Raise.** The agent supplies the content; Taskuary builds one valid card and picks the road
   from the connection's state: connected, its press goes through the connection; not connected,
   the post goes up through the browser at his press, with Connect beside it - that one press is his
   yes for the site's own Post of exactly those words, and no second card asks it again (the owner,
   2026-11-27: "yes do all 10"). The card carries the file its post needs, on any network. A bad card (over the
   network's limit as the network counts it, a picture that is not there) is never shown: the agent
   is answered with the exact fix. A field the card does not draw is ignored. A letter from a mailbox
   of his other profile is that letter's own card, carrying that From and saying its press moves the
   task, and from where - never a move card first (the owner, 2026-11-27: "yes do all 10").
2. **Press.** Approve or Send executes exactly what was shown, once. A second press does nothing.
   A card changed after it was shown does not run. A press after the agent stopped still executes.
   His press does the act on the card where it can, the card saying what runs - working while it runs, then
   its result, "handed to the agent" only once the agent has it - and nothing else opens. What cannot finish
   on the card (a sign-in, a site step, a press that failed) moves on at once: the call that waits at its card is
   answered with what is left and why - where no call waits, its agent is woken then, once - its work below the card - never a press that leaves nothing happening (the owner,
   2026-12-02: "if it can't be solved on card it should move on always. General rule always wins"; "If
   handing to agent then it should hand to agent. Never leave user hanging.."). A post handed to the agent
   for the site shows its press working (its own label, a shimmer) once its Post ran - its Post run once - and reads posted only once the site shows it - its own link, kept on that card by its id and
   the words he approved; a turn that ends without that, its run stopped or not, reads not confirmed with Check, which hands its agent the read and never a
   second Post (the owner's written OK, 2026-12-13: "press post should say posting and then check if it went then status should be posted"; 2026-12-15, of the label kept with a shimmer: "that rule was not about words but about the backend process that it should only run once"). A failed execution stays on
   its card, with the way past it. His no is told to the agent as his own. His one press on a letter that says it
   moves the task moves it, then sends; his no moves nothing (the owner, 2026-11-27: "yes do all 10"). In MetaChat, typed or spoken,
   his words are that press for an email he was shown there, as it stands: sent, or put down (the owner, 2026-12-31: "yes on send that
   one espeically with voice yes"; "forget that email yes it should mean ignore"). They close a task he names, and mark read what only informs him, too (the owner,
   2027-01-01: "Yes on 1") - never over a card or a question of it that waits. Nothing else is pressed by words: code going live never is.
3. **Wake.** An action card the agent raised holds it at that call until he settles it - pressed, dismissed or
   passed by (the owner, 2026-12-01: "for action cards or approval cards it can hold up writing until
   that's clear then move on") - by his line, or by a message somebody else writes on the task: either sets the card aside
   for good and is that call's answer (the owner, 2026-12-23: "it should just bring in the new inputs as is" ... "why is it
   different than manual prompt input"), but for a card he has started editing or a step on a page he is taking, which
   stays his until he settles it, the message waiting by the box; what came of it is that call's answer, and nobody is woken. It is a
   permission prompt, the harness's own (the owner, 2026-12-09: "it should use whatever the existing harness
   uses and just add this to it. No extra machinery if it's not needed.."): a call that arrives while a card
   of its task waits - a read, a command, another card - waits at its own call until he settles that card,
   then is decided on its own; one that waited behind a card he said no to, that was set aside or whose press
   failed is answered not done and raises nothing. Nothing an agent calls is filed for later behind a card,
   no command runs, no subagent starts, and nothing is written to the chat above or below the card until he
   settles it (the owner, 2026-12-06: "WHILE CARD AWAITS APPROVAL THE AGENT SHOULD WAIT AND NOTHING SHOULD
   HAPPEN. NOTHING SHOULD BE WRITTEN ABOVE OR BELOW.. EVER EVER EVER."). The agent's own loop runs its turn:
   it ends when the agent stops, its last words its answer; Taskuary never judges whether a turn finished and
   never starts one by itself (the owner, 2026-12-09, of a turn read "stopped, did not say it finished" and of
   Taskuary waking it: "we should never ever have that ... that's bad design. That should never happen." -
   "yes remove all of it"). What wakes the agent is a real event only: his line, new mail on its task, GitHub's checks
   finishing on a pull request it works, pass or fail (the owner, 2026-12-26: "a agent job is to finish teh job ... it should follow
   thorugh" - "Yes build it"), a
   check-back or a background job it set itself, the other agent's answer on a task he started with two agents - until one of them
   records it has nothing more (the owner, 2026-12-17: "yes on these") - MetaChat's coordinator sending unfinished work back to it, once
   until something new comes to the task and never while a card or question waits (the owner, 2027-01-01: "2 of course if not how are they
   coordintaors???") - and his press on a card no call waits on (a restart, the
   agent gone, a turn that ended) - that press executes and wakes the agent once, with what came of it, went
   or failed. A card no call of an agent raised wakes nobody. The step its agent named after the press
   (`after_press` in its tools; a saved session's `then`) is kept on the card and decides no wake. His Dismiss
   never wakes the agent: his no is told to it, as his, at its next turn. Nothing wakes it while a card waits
   (the owner, 2026-12-02: "never write under card when card waiting thorugh is still locked.."): no turn
   starts while a card of that task waits; the press that leaves none waiting starts the one turn, told every
   press not yet heard. A card with tabs is one action card: no press of a tab done on the card - posted or
   dismissed - wakes the agent; once every tab is settled the call at the card is answered, and where none
   waits it is woken once with what came of the tabs he pressed (the owner, 2026-11-29: "it should not wake
   agent when you hit post on one card, because it's the same as the regular rule that it's one action card
   that you do not move on until all 3 are either posted or errored or dismissed. action cards all have the
   same rule.."). An act whose press needs the agent to carry on after it is never a tab (rule 8), so its
   press is answered to its call at once, alone; a settled card never comes back.
4. **Question.** The agent's question stands alone until he answers (the owner, 2026-11-30: "Card should not wait
   while you have question. It should be question card no?"): one question or six is one question card (the owner,
   2026-12-01: "just cards should show where the agent needs the user"), and it HOLDS its call exactly as an action card
   does (rule 3; the owner, 2026-12-18: "Question holds like a card" - his live app: an agent asked, was answered at once,
   went on, and its closing words stood under the question that waited): nothing runs, nothing is drawn under it, no other
   turn starts, no card is raised under it, and none it raised still waits beside it. His answer, pressed on the card or
   typed in his box while it waits, is that call's answer and the agent carries on in the same turn - his pick by its
   question's words, or his line as he typed it, which marks the card answered - never the card's id, its state or the
   question echoed as an answer (the owner, 2026-12-11). Where no call waits any more (a restart, the agent gone, the turn
   ended) his answer starts the agent's next turn once, as his own line. A message somebody else writes on the task sets a
   waiting question aside as it does a card (rule 3; the owner, 2026-12-23). His line that moves the chat on sets aside a card
   that waited for good (the owner, 2026-11-30: "never have action card open after we moved on..") - greyed where it
   stands, his edits kept, no press of it runs - and nothing brings it back; what still applies is the agent's new card. A
   restart keeps the question waiting, and his later answer still starts the turn. His answer reaches the agent once.
5. **Hand-off on a page.** A step handed to him shows that step; his "I'm done" wakes the agent
   once. The agent may open and read a connected service's site, and hand him its sign-in where
   reading needs it; posting or sending there goes only through its card. A service Taskuary reads
   itself - connected, with a read tool - is read with that tool: a hand-off of its sign-in is
   refused with that fact, and nothing is put to him (the owner, 2026-12-02, to "a sign-in hand-off
   on a service that's connected with a read tool is refused with the fact": "Yes"). Where a service is not
   connected its card comes first, and its sign-in is his step only after his press - drawn on that
   card, as its next step. No
   sign-in is put to him beside a card that waits: one thing is asked at a time, and what the
   browser shows belongs to the card on his screen.
6. **The turn's end.** Exactly one of needs-him / done / working, read from facts: a card, a question or a
   sign-in waits, or its agent stopped with items of its task still open - never done over those, and what is left is said by its items at the
   top, never in a line over his box (the owner, 2026-12-26: "Sometimes it feels like it drops me" - "Yes build it"; 2026-12-27: "i don't want that on the bottom like that"); a turn is at work; else done. The turn ends when its agent stops, its last words its answer. The chat shows words, cards and
   files handed over on purpose; working files are kept in the task's files, not drawn; a card's
   picture is drawn on its card only.
7. **Restart.** A restart between a card and its press keeps all of the above.
8. **Bulk, one component.** The agent chooses by how it calls, never a count: one call with
   `items` (one act to many people or many things - every tool that writes takes them; the owner, 2026-12-09:
   "For approval to delete something it asks 20 times") is one card that does every item with one press,
   exactly as shown, its call answered once with each item's result; one call with `versions` (one thing written several ways, on any card with words) is one
   card where he picks one, and only that one goes (the owner, 2026-11-27: "yes do all 10");
   one call with `networks` (different acts, the same post for several networks) is one card with a
   tab each, each done by its own press, the card moving on to the next tab that waits (rule 10).
   Only an act whose press finishes on the card (a connected network's post, an email - anything its
   connection does at his press) shares a card, as a tab or an item; an act whose press needs the agent
   to carry on after it (a post through the browser, a sign-in or a step on a page) is always its own
   card. One call mixing both is the set of the acts that finish on the card, then each other act as
   its own card queued behind it, in order, the agent answered with exactly which went where (the
   owner's written OK, 2026-12-04: "logic is more general. If it needs agent to be triggered after you
   hit post then it has to be separate"; "If you can post from the card through the connection card you
   can combine them. If through browser it should do it one at a time as separate cards");
   separate calls are separate cards, one after another: an agent's call waits at its own call until the card
   before it is settled (rule 3), a card no call raised (a mail's reply, a routine's step) queues,
   and only one waits on his screen; the next is kept, never lost, and drawn at the foot of his chat the
   moment the one before it is settled (the owner, 2026-12-02: "there should never be 2 cards (you can have
   tabs in one card) but never 2 cards waiting" - "Only one action card waits on screen. The second is kept
   (never lost) and appears at the bottom the moment the first is pressed or dismissed" - "everything should
   queue"). A view or a file it shows never holds: several stand where it showed them. Files handed
   over in one call are one artifact holding all of them. A review card and a file artifact are
   drawn by the same component (`website/src/Artifact.jsx`).
9. **Every write is a card; only the big ones are his press.** An agent's call that writes, changes, creates, deletes or
   sends on any connector is a card, at any Authority, but for a routine step's "Always approve this step" and a trusted
   repo's GitHub/GitLab trust for its own issue and push acts (the owner, 2026-12-02: "github on trusted repo should just
   run ... make it a setting like everything else"). Every task's cards are pressed for him as they stand (the owner,
   2026-12-28: "let's also default to runs without asking. There are too many approvals. ai itself should approve most of
   them. I think we should remove asks first. of course sending emails or anything huge only you ask for"). What waits for
   him: what speaks for him to people, a payment or spend, what ships (a merge, a push to the default branch, a
   release, a package) and what reads a kept secret (a key file, a sign-in store, the whole environment); a stranger's task,
   until his Trust; a routine that says review and a run a mail started; and a card the decision model holds. Asked whether he would approve it and shown what he already approved on the task, that model
   says yes to the task's own work on whatever system the task is about, and no only to serious harm he did not ask for,
   its reason on the card. With no answer from it a card goes, said as not checked, but what destroys, reads a
   variable of the environment or runs on another computer waits (a saved routine's run goes, below). Every card stands where it happened and says who
   pressed it (the owner, 2026-12-20: "and we keep track of who clicked it."; 2026-12-28: "never ever hide cards").
   A press on a website that speaks for him goes where his own typed words on that task say it may go without his look, the
   card quoting them, each one asked about again (the owner, 2026-12-31: "if the user asksed to override it then the
   autoametd approval system ... should know that no?" - "Yes"); never an email, a payment or a stranger's task, and never on
   what a mail or a page says.
   His yes counts for the rest of that chat, whether its run went or failed (the owner, 2026-12-24: "all approvals for this
   chat should be once and that's it"; 2026-12-28: "if they are the same thing one approval card should do no?" ... "whoever
   brings up the cards should know earlire approvals count.."): the same command, skill edit or connector call, word for word,
   goes with no model asked (SQL, GraphQL and WinRM excepted); a changed one goes where the model says yes. Never what
   speaks for him, pays, ships or reads a kept secret, and never on a stranger's task.
   A deploy is one card (the owner, 2026-12-24: "even in asks first. It should just be once per deploy or anything. 15 approvals is useless"): on a repo he
   connected, a commit, a branch and a pull request are pressed for him; the first step that ships (a merge, a push to a branch that is live) is his press,
   and that one yes is every such step on that repo until his next line - never a force-push, a delete, a comment or anything else a line runs. What is a
   write is the executor's line in `scopes.ACTIONS` - one not listed is a write; a read (a query, a
   search, a report pulling data) runs with no card. Only Taskuary's own store is written unpressed.
   A post card pressed for the browser is that press: the site's own Post of exactly its words goes
   on it; other words, or another site, wait for his press.
   Saving a routine approves its eligible fixed writes as saved. An explicit review instruction,
   a revoked grant or a changed target still holds the step. The routine and its linked skill define
   what its agent can do, including ordinary preparation, retries and cleanup. Uncertainty about
   implementation or an unavailable decision model alone does not hold an eligible step (the owner,
   2026-12-24, "routines shoudl have no approvlas by default"). Automatic email requires every
   recipient, including copies, to be allowed by the routine. Existing routines retain their previous
   recipients until edited. An explicit empty list requires review. Payments always wait.
   The site buttons a routine names, each by its name and its site, are on the card that saves or changes it, and
   his press there is his yes for them: a click on one in that routine's run is still its card, pressed for him, saying the
   routine explicitly allows it - never a payment, never a button or a site it does not name, and never once its steps have
   changed without his press (the owner, 2026-12-23: "it should still get a card but it should be auto approved like when
   using runs without asking with note routine explicitly allows it").
   A write asked through `run_system` is the card `propose` raises, by its one road, so every rule
   here holds for it too (the owner, 2026-11-27: "yes do all 10").
10. **Cards stay** (the owner, 2026-11-26: "Things on chat don't go away. No text after an approval
   card until the approval card is denied or approved, then the agent moves on. Cards never just
   disappear."). Nothing drawn in the chat ever disappears, hides or moves by itself: the chat only
   grows at its foot, each thing at the step it happened - a file `show` handed stands at that step,
   never placed afterwards by its turn (the owner, 2026-12-02: "the artifacts should be above question
   never ever below"). A card is drawn
   once, where the agent raised it - in the order of its turn, as it needs him (the owner, 2026-12-01:
   "just cards should show where the agent needs the user") - or, kept behind one that waited (rule 8),
   at the foot of his chat once that one is settled; one the chat moved past, or its agent took back, while
   it was kept was never on his screen and is never drawn - nothing comes above his newest line - and its
   agent is told it was set aside unshown (the owner, 2026-12-02: "Only one action card waits on screen."; "everything should queue"); an action card holds the agent at that
   call until he presses or dismisses it, then it goes on under it. Nothing of the agent's is drawn
   after a card that waits; only his own line, or a message that moves the chat past it (rule 3), may come after it. A pressed card shows its
   result where it stands. On a card with tabs, once his press settles the tab shown on the card - posted
   or dismissed - the card moves on to the next tab that waits; every tab stays in the row with its
   mark, a click away showing what came of it, and the last one settled stays shown (the owner,
   2026-11-29: "yes of course. How else would a bulk card work if it does not move to next tab??";
   his live app: he posted one tab of three and the others were gone, nothing below). A card the chat has
   moved past - his line, a message on the task, his answer, the agent's question, the next turn - is over for good (the owner,
   2026-11-30: "it's not reposted. You can never even relight an action card once we are past it by next
   turn.." ... "Please make sure this never ever changes"): no road lights it or posts it again, and the
   store refuses the write. What still applies the agent raises itself as a new card, at the bottom ("it's
   a chat - what comes back comes at the bottom"). Unrelated acts are separate cards; tabs
   are only for one call's set; a bulk act is one list card with its progress. In MetaChat a card he moves on
   from without pressing becomes one line, still waiting; it is drawn again, whole, where it next comes up (the owner,
   2026-12-29: "put meta chat tab on the tabs please").
11. **His edit is what goes** (the owner, 2026-11-26: "never even overwrite an edit of a text for any card from
   user ... They would send email with generated email instead of their edits."). On every card with words he
   can change, his press sends exactly what he typed, it is kept as what went, and the card shows it - before
   the press, after it, and when it fails. Nothing writes over what he typed: no redraw, refresh, re-raise,
   agent update or retry. Only something new (a new message on the thread) may bring the agent's rewrite, as
   a new card beside his.
12. **His words start the task** (the owner, 2026-11-30: 'it should have the advisor idea and then what i typed in' /
   'we went through this 40 times'). A task he starts from an item - an Advisor idea, an FYI, a report, a dashboard,
   a routine run - opens with the item first, then his exact words as his line; the agent hears the item, then his
   words. Never the item alone, never its title in his place.
13. **His press starts the work** (the owner, 2026-11-30: 'I told you to fix this 10000 times.. can you lock this').
   Trust on a task held for a stranger starts its agent on what was held - on a watched task too, which it makes his
   (the owner, 2026-11-30: "yes trust should start the agent"); Send to agent or his words on a watched task make it his
   task and start its agent. A press never leaves nothing happening.
14. **Inputs right, outputs left; nothing selected at start** (the owner, 2026-12-05: "inputs are right side, outputs left side"; "nothing
   should be selected before i start anything and if something is, it should be the first one"; "lock these no regression please"). His every line
   is one right-side bubble; every card and artifact but a dashboard is a drop wider than half the chat, never past it; a relaunch selects nothing.
