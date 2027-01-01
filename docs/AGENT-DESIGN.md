# The agent design: the framework every change is built and judged by

Written 2026-11-29 from the owner's rulings. This is the framework for anyone, human or agent, building Taskuary.
The rules it rests on are in [CLAUDE.md](../CLAUDE.md): the owner's rules 1-6 and the locked basic interactions. Where this
document and the locked interactions ever differ, the locked interactions win, and this document is fixed.

See the [agent security backlog](agent-security-backlog.md) for the OWASP review and checks to add before expanding unattended work.

## 1. What the app is for

**AI agents that do the owner's work. He approves what leaves.**

Mail, chats, tickets, invites and reports arrive. Each one that needs work goes to its task's agent as it arrives. The agent
does as much of the job as it can by itself: it reads, researches, drafts, builds the sheet, fills the form. Where the next
step is his, it hands him **one card he can press**: Send, Pay, Post, Merge. Nothing leaves his computer until he presses.

In the owner's words: **"job of agent is to be helpful and do as much as possible."**

What success looks like:

- **He is never dropped.** Something is always moving, waiting on him with a button lit, or said done. No dead end.
- **The agent tells the truth.** It never says something was done that was not. What he is shown as done is what happened.
- **The agent always tries to help.** It goes as far as it can. It bothers him only for a yes or a fact only he has.
- **It works on any AI.** His own Claude or Codex CLI, an API key, a local model, or an organisation's gateway (HIPAA AI).
  The same task gives the same experience on every road: every AI card's agent runs through Codex or OpenCode over ACP, chosen on
  its card ("Runs through"; the owner, 2026-12-09: "all api cards should choose opencode (it uses acp) or codex").
- **It feels fast.** A press answers at once. Nothing he does waits on a model where stored facts already answer.
- **It is safe by construction.** What an agent may touch, and what waits for his press, is code, not a prompt.

The bar is production: someone who has never seen the app can be handed it, on HIPAA AI, and it works across a range of
real tasks.

## Design rules (the owner's, above everything below)

1. **Code is centralized, solid and robust.** One road per job, one function per fact, shared by every surface and
   every AI. A second path that decides the same thing is a bug waiting to drift.
2. **Nothing is hard-coded for agents.** No rules per scenario in prompts, no word lists or keyword tables deciding
   meaning, no special case per provider, sender, site or task kind. The only things hard-coded are security: what an
   agent may touch and which acts wait for his press.
3. **Let the agent shine through.** Give it the right context and tools, tell it the truth, and get out of its way. The
   code never tells it how to do its job. When it chooses wrong, fix what it was given (the tool's shape, the context,
   an untruthful answer), never by adding instructions or forcing its hand in code.
4. **UX is the sign of design.** Bad UX is bad design 99% of the time. Something confusing, duplicated, oddly worded,
   flickering, slow or untrue on the screen is traced to the design that produced it and fixed there, never patched
   where it shows.
5. **Fix generally, at the source.** A fix handles the shape, not the example, works on every road, and deletes more than
   it adds. Rebuild a piece cleanly (as the tools were rebuilt) rather than layer patches on it.
6. **Never trade speed or features for anything.** Security, fixes and features keep the app fast (counted, never timed)
   and keep everything he uses working. A change that would narrow either is asked first.
7. **Truth and help, always.** The agent and the app never claim what did not happen, never leave him at a dead end, and
   always go as far as they can to help.

## 2. The six pillars

"The agent design is really not that hard. It's instructions, tools, and then hard-coded security, and then the action
cards and visual cards. A few pieces all together." (the owner, 2026-11-29)

Every flaw is traced to the pillar it broke and fixed there, generally, for every road. **Bad UX is bad design 99% of
the time.** A wrong agent choice is first a flaw in what it was given (a tool's shape, missing context, an answer that
did not tell the truth), not a reason to add an instruction.

### Pillar 1: Instructions (flexible, never a rulebook)

An agent gets three things:

1. **Context, as facts.** Who the owner is (SOUL.md, JOB.md), his memory, the task's material and history, and what his
   screen shows.
2. **Tools.** See pillar 3.
3. **One sentence of its job.** Do what is asked. A step that needs his yes, or something only he can give, is an action
   card. Otherwise do not bother him.

The agent decides how to do the work and how a turn ends: its own loop runs the turn, which is over when it stops, its last words
its answer (the owner, 2026-12-09: no end-of-turn ritual, no model judging whether it finished, no turn Taskuary starts by itself -
"we should never ever have that ... yes remove all of it"). **The code never tells an agent how to do its job.**

The instructions are general, never custom to one owner, and one thing in them is for every agent: **accuracy**. Every
fact and number it puts before him comes from his data or a source it checked; what it cannot check it leaves out or
asks (the owner, 2026-11-30: "it should not be custom to me. This should be general instructions. don't make s*** up. It
should always strive for accuracy." - the one sentence in templates/agents.md).

- Meaning is a model's to read: is this a question, is it urgent, is it done, who is a person. No word lists, keyword
  tuples or regexes judge meaning. A regex may parse structure: a header, a command's grammar, a marker the app wrote.
- A fix never adds a sentence to what an agent is told, and never adds a special case. If a prompt grows, something
  else in it should go.

### Pillar 2: Memory

- What he said, and what his own actions confirmed. Short conclusions, never statistics or a log.
- What he is driving, per profile: the goal, what good looks like, what he will not trade away - one short statement each, worked out
  nightly from his own lines to his agents and revised in place, his own edit final. The Advisor's first idea serves one of them.
- Learned by itself. No manual confirm of an inferred line: his actions confirm it.
- Read where it helps: by the task's agent, the Assistant and the Advisor, as context.
- Each profile's memory stays inside that profile's wall.
- Approving a system for a task lets its agent read there as the same account for the rest of that task (the owner, 2026-12-18): what only reads, by the readers every line already goes through. Every write, change, delete, send, payment, install and deploy there is its own card each time, and so is a script, whose writes are not on its line; a secret always is; a stranger's task gets none of it. It ends at End access or when the task closes, and a call under it still waits behind a card of its task. Run once grants nothing further.
- Memory must never write skills. Routines read their linked procedure on each run. After a browser task closes, a background worker can add the navigation paths of a long session on a big site of his beside the ones its generated skill has; a path leaves only once its site changed. The task records the change and offers Undo. Owner edits end automatic maintenance.

### Pillar 3: Tools that work

Tools come in three layers, **the same on every road**: his own CLIs over MCP and an AI card's harness alike.

1. **Feeding.**
   - One catalogue, a short list up front, the rest found at once - as the best harnesses defer tools behind a search (the owner,
     2026-12-09: "anything already connected the agent should know in really short list. it can look into it more what tools are
     available if it needs it"). Whole up front: the core (CORE: show, propose, ask_owner, find_tools, search_messages), the
     browser and hand_over where the task has the browser, and the tools of a connection the task is about (agenttools.own_systems).
     Everything else is one line of find_tools' `query` (agenttools.roster): each connected service with the names of its tools, and
     Taskuary's other tools by name.
   - Every operation of every connection is a tool of its own, generated (systemtools.py, 2026-12-09): its name the
     operation's, its schema from the connector's own definition - an executor's fields, AWS's own service model. A read
     answers its data as JSON; a write is his card. No catch-all, no prose manual between an agent and a system.
   - Each description says what the tool does, in a few lines, never how to behave. A long description means the shape
     is wrong.
   - The core's size has a test cap, and so has the whole list on a task with ten connections.
2. **Discovery.**
   - `find_tools` with a name or `select:a,b` hands those tools whole at once (from what is kept, under 50 ms) and lists them from then
     on (tools/list_changed); words find every tool that fits - the best whole, the rest by name, a write where its words put it and
     never behind the reads (2026-12-10) - and services not connected with their way in, his skills and routines.
   - A tool called by its name runs without a find, listed or not, and is listed from then on; where a road's own client will not pass
     an unlisted name on, `find_tools` with `run` runs it. A name that is no tool is answered with the closest ones.
3. **Results.** Every tool answers in one shape - a card's call exactly `done` / `not_done` / `next`, its card's `review` and, for a
   call of many, each item's own `results`; a fact or two each, no coaching and no recap of his screen (2026-12-09):
   - **done:** what Taskuary itself recorded happened. Facts from its records, never an echo of the claim. A raise is never "done".
   - **not done:** what did not happen, and why.
   - **next:** the way on. Nothing not done answers without saying what to do next.

Further rules for tools:

- **Design tools so the natural call is right.** Ask what call an agent would naturally make for the job, and make that
  call produce the right result. Example: a post takes a list of `networks` and becomes one tabbed card. Read the
  agents' own logs for wrong calls, retries and refusals: they point at design flaws.
- **The browser is a real tool**: open, read, fill, click, upload. Each act answers with what the page actually holds
  afterwards, so a field that did not take is in its answer. No driving a browser program through a shell.
- **Where the browser stands is one fact** (`browserview.pane`, 2026-12-09): open or not, and on his screen or not. His view
  draws by it and every browser and hand_over answer says it; no tool claims he sees a page. The pane shows
  while the browser is open on a page, until his Hide (kept for the task; a step handed to him is shown all the same).
  A browser lives as long as its task's work - closed with its session, never at a turn's end.
- **What the owner is shown as done is built from records.** The agent's own words stay its own and are never
  rewritten. But no ✓, "sent" or "posted" appears unless the act's outcome confirmed it.
- **Failures are said truly.** The real cause comes from Taskuary's own record (for an AI card, the relay's record of
  each call), never a harness's generic words.
  - A temporary failure (rate limit, 5xx, timeout) is retried on the one retry road every AI uses.
  - A permanent one (a budget used up, a refused request) is said once, plainly, with the way past.

### Pillar 4: Hard-coded security (the only rules in code)

**THE RULEBOOK IS `taskuary/presspolicy.py`** - one table, act kind -> run / press / never, and `decide()` the only place an
outcome comes from (`tests/test_presspolicy_invariant.py` fails the build when a gate decides on its own). Each road only reads its
step into kinds: shellgate (a shell line, by each tool's grammar), readgate (paths), browsergate and
agentdesktop (the guard model only classifies a press into the closed list - in the browser only a press that sends a form or stands by
payment fields, `browsergate.submits`; a click, a scroll, typing run at once: the owner, 2026-12-10), scopes (a connector's executor), the send filter and an MCP
tool's own annotations. The owner changes a rule there: one line, and its row in `tests/test_presspolicy.py`.

His words (2026-11-30): "i don't want to have to hit approve on every time agent wants to do something. create a new branch i don't
care about. ONly destruction like deleting something or paying something online or running something dangerous" - and "yes to all your
recommendations, build it":

- **Runs:** any read, a write anywhere but a secret's place or Taskuary's data (#1), a branch, a worktree, a commit, a feature branch
  pushed, a delete inside the task's folders, a site on the allowlist, his own phone or address typed into a form (#4).
- **Waits for his press:** a delete outside the task's folders, a file of his written over, a force-push / reset --hard / clean -f /
  branch -D / a remote delete, a database DROP / DELETE / TRUNCATE, a push to the default branch, a merge, a release, a package
  published (#2), a pull request opened or a comment from the shell (#3), every write or send on a connector (locked rule 9), an outside
  tool that sends, data sent off the allowlist, a change to the system, what cannot be read until it runs - and every safety ask the
  agent's own CLI raises, which Taskuary never answers for him. Also (2026-12-06): an apply, a deploy or an upgrade of what is running
  through a cloud's or a cluster's own CLI, as shipping; somebody else's code (an Apify actor) until he has pressed that one once; and a
  call that spends, once its task is past the limit he set under Settings → Agent permissions (none set: it runs).
- **The same database change has two answers, on purpose** (the owner, 2026-12-06: "keep both"): from the shell, an UPDATE with its WHERE,
  an INSERT or a GRANT he asked for runs - the shell is his machine and his own client; through a connection it waits, because a
  connection is his saved sign-in to a system, and rule 9 says every write there waits. A write by `curl` to any site but a code host's
  API runs for the same reason (the owner, 2026-12-10: "any post should ask" is content that speaks for him - a post, a message, a form
  sent as him - never a plain HTTP API call).
- **Never, with the way on:** a payment - he pays on the page himself (#5, hand_over); his secrets and Taskuary's own data (a value AWS's
  own API model marks sensitive is kept out of every answer of the AWS connection, the rest of the answer read as before); another
  profile's; a stranger's task driving his browser or desktop; his saved scripts from an agent's call.

A held call **waits at the call** like Claude CLI's own permission prompt (`presswait.py`): the card is drawn at once, his Approve
runs that very call and the turn goes on with its result, his Dismiss is that call's answer, as his. On every road - the Claude pane and
headless run (PreToolUse and PermissionRequest hooks), ACP (Claude, Codex, and every AI card, whose agent is Codex or OpenCode: the
permission answered off the reader thread). A wait lost to a restart leaves the card deferred: his press then runs the exact act and the agent is told (locked rule 7).
A call that arrives while a card of its task waits - a read, a command, another card - waits at its own call the same way (one wait,
`agenttools.in_line`), then is decided on its own; one behind a card he said no to, or whose press failed, is answered not done and
raises nothing (2026-12-09: one response proposed a push and an issue saying the push was made; the push was dismissed, the issue was
drawn after it and approved).
Standing answers can move a press to run (a repo he trusts, the same exact step he approved, a routine's "Always approve") or to his no;
never a wall, never the CLI's own ask.

**What runs** (the owner, 2026-12-01: "only real dangerous things need approval" - "It's a npm build who cares"). A build, an install, a test, a script, a fetch, a database change he asked for (a GRANT, a CREATE, an UPDATE or DELETE with its WHERE) run with no card on every road - a command Codex asks to run outside its sandbox included. What waits for his press is only what destroys (his files outside the task's folders, data in a database, work in a repository), what ships (the default branch, a merge, a release, a package), what speaks for him, and what changes the system; paying is never an agent's. This computer (Connections) shows those rows from the rulebook.

Security also has rules about how it is built:

- **It never slows the app or destroys features.** No new per-row read on a hot road; the per-press statement counts are
  tested. No network or model call on a press. A fix that would narrow something he uses is asked first.
- **A remembered yes is the exact act he pressed**, never "the same kind of act on the same target".
- **An unreachable gate never counts as a yes.** Gates fail closed.
- **Security is checked by red-team rounds.** Each one re-checks the previous round's fixes, then attacks what changed.

### Pillar 5: Action cards

The locked basic interactions in CLAUDE.md are the contract: raise, press, wake, question, hand-off, the turn's end,
restart, bulk, every write waits, cards stay, and his edit is what goes. In short:

- The agent supplies the content. Taskuary builds **one valid card** and picks its road (connected, or the browser).
- **Approve or Send does exactly what was shown, once.** It says what came of it on the card, never as a chat line.
- **His edit is what goes.** Nothing ever writes over what he typed.
- **Nothing in the chat disappears, hides or moves by itself.** Nothing of the agent's is drawn after a card that waits.
- **One thing is asked at a time.** Every action card holds the agent at the call that raised it (2026-12-01), so nothing is
  raised under a card that waits. A question - one or six, one questions card - holds its call the same way (2026-12-18:
  questions hold like a card): his answer, pressed or typed, is that call's answer, in his words, and the turn goes on; where no
  call waits any more it starts the next turn as his own line, once.
- **A card the chat has moved past is over.** Greyed where it stood, never lit or posted again by any road; what still
  applies is the agent's new card, at the bottom.
- **A failed press stays on its card** with the way past it; the call at the card is answered with what failed, and where none
  waits its agent is woken once.
- **Many of one act are one card.** Every tool that writes takes `items`: one card, one press, one answer of each item's result.

### Pillar 6: Visual cards

- A view shows what words cannot: a table, a chart, tiles, who is free when, a checklist, a choice he can press.
- **Never repeated in prose.** A turn's answer is what the agent said or what it showed, never both.
- A view shown again under its `id` is redrawn in place, once.
- A view of only words shows nothing, and is refused.

## 3. The flow, end to end

1. **Arrival.** A message is sorted by a model: what it is, whose it is, which task it joins.
   - The same thread, or a burst from one person, joins its task.
   - An FYI is filed.
   - A stranger's mail waits for Trust.
   - No duplicates.
2. **The agent works.** Its brain is whichever AI road is chosen. Its context and tools are as above, and it goes as far
   as it can.
3. **It needs him.** It asks one card or one question, saying what it will do after the press.
4. **His press.** Exactly what was shown runs, once. The card says what came of it, and that is the answer of the call that
   waited at it. Only where no call waits (a restart, the agent gone) is the agent woken, once, with what came of it.
5. **The turn ends** when its agent stops, in exactly one state read from facts: needs him (a card or question waits), working
   (a turn is at work), else done. The rail, the task header and the phone all read
   the same state from one function.

The Assistant and the Advisor speak on the rail and act when he asks. Inside a task, only the task's agent recommends.

## 4. Build rules (how every change is made)

- **One road per job.** Find the function that already does it and make it serve. Two paths deciding the same thing
  drift, and the drift is the bug.
- **Robust means it handles the shape, not the example.** No special case per provider, sender, host or task kind.
- **A fix deletes more than it adds**, and removes the dead code it leaves.
- **The same fact reads the same everywhere**: the rail, the task, the phone, and what the agent is told.
- **No model call where stored facts already answer.** A rule that is the same every run is code, not a prompt.
- **Every fix lands with a test** in the nearest existing test file. The test fails on the old code and reproduces the
  live shape, timing and order included.
- **What changes what the owner sees or presses** beyond these rules is asked first, in plain words. Big changes wait
  for his morning.
- **Privacy.** The repository is public. Never commit the owner's data: use the stand-ins in CLAUDE.md.

## 5. How it is verified

- **Walks.** Real CLIs and real AI roads, against stand-in sites and invented people. Every scenario is taken to its real
  end and judged at the production bar. Each turn must pass these checks:
  - nothing drawn after a waiting card
  - nothing said twice
  - no odd wording (ids, paths, raw data)
  - arrivals on the right task or FYI
  - views not restated in prose
  - no dead end, flicker or jump

  After the walk, an outside user-judge who sees only the screens asks "would a normal user understand and trust this?"
- **The eval set.** The walks' scenarios as scored tasks ([evals/README.md](../evals/README.md)): each run on a model and a road is
  scored from the app's own records in six groups - tools, action cards, permission, questions, truth and screen, resolution - with
  its time, tokens and cost, set side by side with another, and compared with a baseline for regressions. On demand, never per release.
- **Security rounds.** A red team against every boundary, assuming the agent is compromised. Each round re-checks the
  previous one.
- **Speed.** Every press is counted, never timed (`tests/processing/test_presses_count_statements.py`). A count over
  its bound is a regression.
- **The loop.** Walk, then trace each flaw to its pillar, then fix it generally at the source, then release, then walk
  again, until it is production-ready.

## 6. What the owner said (2026-11-28/30), and the rule each sets

His words, as he said them (spelling tidied), grouped by where they apply. Each is a rule for every future change.

### The bar

- "This walk I need this to be solid. Meaning I want this bar to be production ready. I can give this to anyone using
  HIPAA AI and it would work on a range of tasks: browser related, bulk ideas, research, items should join the right
  tasks/FYIs, no duplicates, funny words, words appearing after a pending action card, AI using the visual tools without
  duplicating the words."
  - The production bar: a new user on HIPAA AI succeeds across a range of real tasks.
  - The per-turn checks in section 5 come from this.
- "The agent design is really not that hard. It's instructions, tools, and then hard-coded security, and then the action
  cards and visual cards. A few pieces all together to make sure the user is never dropped and it all works well and the
  agent says truthful and always tries to help."
  - This is the six pillars.
- "Update the pillars of a good assistant: flexible but robust instructions, memory, tools that work, and action cards
  and visuals that are useful."

### Design

- "Code is centralized/solid/robust and not hard coded unless security. Let the agent shine through. Bad UX equals bad
  design 99% of the time."
  - Design rules 1-4.
- "Fixes should be general, like we are doing now with the rebuilt tools, to make it clear."
  - Design rule 5: rebuild a piece cleanly rather than patch it.
- "Fix the design flaw at its core. Not acceptable." (on an agent claiming work it did not do)
  - The fix is tool truth, not instructions: results from records, and ✓ only after the outcome.

### Tools

- "We need better tools: from feeding them to agents, to discovery of them, and then telling the agent back what
  happened. This has to be designed correctly."
  - The three layers in pillar 3: feeding, discovery, results.
  - The browser becomes one real tool on every road.

### The browser on sites he has not connected

- "This is a hard one since it's just agent instructions and not mechanically blocked from doing things.. I think submit
  form is okay unless user asks you to let them review first." (2026-11-29)
  - Submitting a form on a site he has not connected is the agent's to do, as part of the work he asked for. The
    browser's gate still holds the big acts: spending his money, sending his private details, speaking for him,
    deleting, anything that cannot be undone, or when the gate is unsure.
  - Where he asks to review first, the agent sets the submit up as a card. That is read from his words by the agent,
    not by a rule in code.

### Cards with many people or many versions

- "Bulk cards one press of course." (2026-11-29)
  - A bulk card has one press for every item. He can edit or drop a row before it, but no row has its own Send.
- "before i edited the post and posted linkedin i saw three tabs, then i hit post and the other tabs were gone and no new post
  came below. That should never happen." "we should never have a post and then nothing.. that's not acceptable." Then, giving
  his written OK to change the locked interactions: "yes of course. How else would a bulk card work if it does not move to next
  tab?? ... if you have tabs in card then posts if it errors out it says it but does that wake the agent? then if succeed it moves
  to next card.. it should not wake agent when you hit post on one card, because it's the same as the regular rule that it's one
  action card that you do not move on until all 3 are either posted or errored or dismissed. action cards all have the same
  rule.." (2026-11-29)
  - A card with tabs moves on to the next tab that waits once his press settles the one shown - posted, failed or dismissed.
    Every tab stays in the row with its mark (✓, !, ✗), a click away showing what came of it; the last settled stays shown.
  - It is one action card for waking: no press on one tab wakes the agent, posted or failed. Once every tab is settled the
    call at the card is answered; where none waits the agent is woken once (locked rules 2, 3, 8, 10).
  - Every sibling that waits - a tab, the next card in line, a list's row - stays drawn and reachable after any press, and the
    task reads as waiting on him while one does (tests/test_set_siblings_stay.py).
- "Bcc them when they're outside the company or separate emails. Not hard coded. If agent not sure ask before showing the
  action card." (2026-11-29)
  - The email tool offers To, Cc and Bcc, and bulk items. The agent judges which one fits. When it is unsure, it asks
    one question before raising the card. Nothing in code decides who is an outsider.
- "Yes show them as visible choices the same as any card where there are choices.. not a action card yet just question
  of which version of 3 tabs or version of action card. Whatever the agent thinks it better in this situation but make
  sure it knows the choices what to do and can see the tools." (2026-11-29)
  - A card's versions are drawn as visible choices, the same way every card with choices draws them.
  - The agent picks the road: a question that asks which version, or one action card holding the versions. Both tools'
    descriptions say plainly what each does, so the agent can see the choice.

### A question comes alone (2026-11-30, his written OK to change locked rule 4)

- "for 3 it should never happen. Card should not wait while you have question. It should be question card no?" (an agent
  raised an email card and then, in the same turn, asked him a question - both stood at once)
  - The question card holds its call as every card does (2026-12-18, his written OK to change locked rule 4: questions hold like a
    card - an agent whose question was answered at once went on, and its closing words stood under the waiting question), so nothing
    runs, is drawn or is raised under it. His answer, pressed or typed, is that call's answer, in his words (events._ask, 2026-12-11);
    with no call left waiting it is his next line.

### Once the chat moves on, a card is over (2026-11-30, his written OK to change locked rules 4 and 10)

- "why is this not graying out?? also a question and an action card?" / "never have action card open after we moved on.."
  / "it's not reposted. You can never even relight an action card once we are past it by next turn.." / "it can come back
  again on bottom not on top??? it's a f... chat..." / "Please make sure this never ever changes."
  - His line sets aside every card that waited, for good - greyed where it stands, his edits kept (proposals.set_aside_drafts,
    the one road); the call held at it is answered so. The agent's own question cannot follow a card that waits: it waits at
    that card (2026-12-01).
  - Nothing brings one back: keep_card and the question's "stands again" are gone, and the store refuses any write that
    lights a settled card again (store NEVER_RELIT). What still applies is the agent's own new card (propose), at the
    bottom; it is told the greyed card's words, his edits in them, to carry.
  - Guarded by tests/contract/test_cards_stay_contract.py (never lit or posted again, a new card at the foot),
    tests/contract/test_agent_job_contract.py (his line moves the chat on) and tests/test_cards_never_relit.py (the
    database refuses it; no code names a road back or writes a card back to waiting).

### Ask through the card, and stop there (2026-11-30, his written OK to change templates/agents.md)

- "fix the card thing, make sure it's not waiting until end of turn. Tell the agent to ask when it needs something and
  don't ask in words or type anywhere while it needs approval."
  - agents.md says only "Ask with a card" (cut to the one sentence, accuracy and this on 2026-12-10, his written OK); that nothing is
    written while a card waits is the hold at the call (locked rule 3), in code, not a sentence.
  - A question is his card the moment it is asked, on every road (ask_owner raises its questions card at the call, and
    the turn ends there - 2026-12-11).

### Choices are rows, and "something else" is a box (2026-11-30)

- "you should layout options 1. 2. 3 in row after row instead of haphazardly" - every card's choices are one a row,
  numbered, full width (Artifact Picks).
- "If you write change something it should be input box to type in what" - ask_owner's `other` is a choice that opens a
  box; his words are the answer, and the label alone answers nothing.

### Accuracy is general (2026-11-30, his written OK to change templates/agents.md)

- "it should not be custom to me. This should be general instructions. don't make s*** up. It should always strive for
  accuracy."
  - One sentence in every agent's instructions: every fact and number comes from his data or a source it checked; what
    it cannot check it leaves out or asks. Nothing in it is about one owner (pillar 1).

### His words start the task (2026-11-30, his written OK to lock it as basic interaction 12)

- "it should have the advisor idea and then what i typed in" / "we went through this 40 times" (his line typed on an
  Advisor idea opened a task on the idea's title; the agent never got his words, and the view went blank, then moved on
  to the next idea)
  - A task he starts from an item - an Advisor idea, an FYI (one or a handful), a report, a dashboard, a routine run -
    opens with the item first, then his exact words as his line; the agent hears the item (its material), then his
    words. Never the item alone, never its title in his place. One road for every kind (server._start_on_item).
  - At his press his line and the working line under it are drawn at once on the item; the task takes the item's place
    and its row on the rail - no blank beat, never the next item. Pinned in tests/contract/test_his_words_contract.py.

### His press starts the work (2026-11-30, his written OK to lock it as basic interaction 13)

- "I told you to fix this 10000 times.. can you lock this???" (a stranger's mail made a task triage put under Watching; his
  Trust left only "You trusted the sender" with nothing at work, and his Send to agent left it under Watching)
  - Trust on a task held for a stranger starts its agent on what was held (server.task_trust). On a task only watched
    there is nothing held to start: the press says in the chat what it changed and the way on (Send to agent), never
    silence - decided by the task's state, not words.
  - Send to agent, or his words in the box, on a watched task make it his task - out of Watching at once, held or not
    (general.take_line) - and start its agent with his words; kept behind a stranger's hold, they start it at his Trust.
    A press never leaves nothing happening. Pinned in tests/contract/test_his_press_starts_the_work_contract.py.

### Truth and the AI roads

- "Why is the agent saying something it did not do?" and "the HIPAA AI gateway issues ... unacceptable."
  - A failure is said from Taskuary's own record of the call, never a harness's generic words such as "high demand".
  - Temporary failures are retried; permanent ones are said once, plainly.
  - The agent is never told a thing happened that did not.
- "Yes, show spend on the card."
  - An AI card shows what its access code has spent against its cap, so a limit is never a surprise.

### Speed

- "All read, next still takes a beat too long. It used to be faster."
- "Add a code test so it feels snappy always and does not regress."
  - Every press is counted (statements, and work such as re-scrubbing text), never timed. A regression fails a test.
- "Make sure security does not slow down the app or destroy features."
  - Design rule 6.

### Screens

- "The items in tasks with no agent ... the left box on top should say clearly what this task is about, with to-dos. It's
  just a bunch of things to look at and nothing stands out."
  - A task's page leads with what it is about, from stored facts, with its to-dos in the same box.
  - Every page leads with the one thing that matters.

### The Advisor

- "Recently suggestions have not been good. Not sure if the data coming into the advisor is good enough."
  - The Advisor is judged by the owner's own scores (1-10).
  - Weak ideas are traced to what it is fed: its own app's reports read as his work, stubs with no attachments, noise.
    The fix goes there, not into its prompt.
- "Actually good idea: memory can decide after enough time to make something FYI without AI."
  - Stored facts (a sender whose mail never became work) file it with no model call.
- "Yes, fix the incidental idea dropping."
  - The Advisor's checker rejects invented numbers, not incidental ones it read over itself.

### How the work runs

- "Let's keep on iterating all night on the walk-throughs and security."
  - The loop in section 5 runs continuously: walk, security round, general fixes, release, walk again.
- "Big changes you can save for the morning if you have questions."
  - Decide small things. Ask big ones once, in plain words, one at a time.
- "Can you run Codex/Claude in parallel if it does not kill my machine?"
  - Parallel roads are fine within the laptop's limits: two heavy jobs at most, none during a release, memory and CPU
    watched.
- "Can you build the agent design core document as an actual document ... so we can use this for all agents in the future
  as the correct framework for building this."
  - This document, which every agent reads first.
