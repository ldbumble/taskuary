# Audit: "it says things but doesn't do them" (2026-12-10)

The owner, 12-09: "It says things but doesn't do them ... It's just not a helpful assistant." Symptom traced here: a turn ends on words of
intent, claims a result nothing recorded, or stops half way - no card, nothing running, nobody woken. Every road was run through the real
turn end (`turnend.file`) with its own adapter: a chat (`general._file`: an AI card over ACP, a kept CLI), Claude and Codex coding sessions
over ACP (`acpcoding._idle` -> the Stop hook), a CLI in a pane (`hooks.py:514`). Base `origin/merge-1209`, branch `audit-says-not-does`.

## The roots

**1. A turn's end has no record of its own; each reader rebuilds it, and "done" is what is left over.**
Whether the job is met lives only in end_turn's summary, filed as a comment on the task. Nothing ties that comment to the turn it ended.
- `turnend.py:58`: `end = needs_him if a card waits, working if woken, else done`. Done is the fall-through, never a fact.
- `general._last_said` (general.py:1095) took the newest summary unless a chat answer followed it. Only a chat files an answer
  (`turnend.file` `answer=`), so on both coding roads a turn with no end_turn read as the turn before's `nothing_left`.
- `rulebook.agent_word` (rulebook.py:449) kept a third copy that ignored answers too: the row recommended "Mark done - its agent said
  nothing is left to do" on every road, over a turn that had stopped on "I'll now delete...".
- Readers of that one fact: `card.met`/`unmet` (who a press wakes), `taskstate._left` (taskstate.py:180, what is on him),
  `rulebook.agent_word`, `ingest.py:1689` (may mail join), `chatlog.py:862`. Three different reads of it.
- Measured, old code, all four roads: turn 1 ends met; he asks for more; turn 2 ends on intent with no end_turn -> `end: done`, nobody
  woken, `standing.waits_on: None`; on the coding roads `card.met` True (stale), on a chat `agent_word` `nothing_left` (stale).

**2. Two deciders of "this turn ended short", and they disagree by road.**
- The records: `turnend.owes` (turnend.py:63) wakes once on what `agenttools.owed`/`unlit` read (locked rule 3, its contract test).
- A model: `hooks.judge_ended` (hooks.py:613) reads the last message. Wired to the chat road only (`general.py:3559 judge=True`);
  `hooks.py:514` passes none, so a Claude or Codex coding turn that ends on intent is read by nobody.
- Where both ran they both woke: end_turn `nothing_left: false`, nothing in front of him -> the judge's WAKE prompt and the records'
  note, two prompts for one end (measured), so two answers in his chat, and a model asked what the records already said.

**3. end_turn keeps the agent's claim and hands it back as fact.**
- `did` is free words; `agenttools.py:1808-1816` answers "Kept." plus what is on his screen and what is owed - never what this turn's
  records say happened (which cards went, which acts ran).
- `general.py:2428` gives that claim to the next turn as "- you did: ..." and `general.read_summary` (general.py:1823) draws `did` as
  the answer of a turn with no words. A claim nothing recorded becomes history the agent then trusts.

## Fixed on this branch (no locked rule touched, nothing new on his screen)

- **One reading of a turn's end.** `general._last_said` hands a summary only while no turn ended after it (the turn's own `turn_end`
  is filed before its summary); `rulebook.agent_word` lost its copy and reads `card.met`. A turn that did not say where its job stands
  now says nothing of it on every road and surface: no stale "nothing left", no Mark done recommended on the turn before.
- **One decider, the records first.** `turnend.file` runs `owes` before the judge and starts the judge only where nothing woke;
  `hooks.judge_ended` no longer reads an end that said its job unmet. One wake for one end, no model call where records answer.
- Tests, failing on the old code, in `tests/test_turn_end_roads.py`:
  `test_a_turn_that_ended_without_its_end_turn_never_reads_as_the_turn_befores` (4 roads) and
  `test_an_end_that_said_its_job_unmet_wakes_its_agent_once_by_the_records_alone`.
- Ran green: that file, `tests/test_general_turn_ends_short.py`, `tests/contract/`, `tests/test_contract_lock.py`,
  `tests/test_recommended.py`, `tests/test_turn_summary.py`, `tests/processing/test_presses_count_statements.py` (1089 passed).
- Lines: code +22 / -18, tests +37. It does not yet delete more than it adds: the deletions that matter are behind the questions below.
- Known edge: comment and event times are whole seconds, so two turns ending inside one second still read as before (not worse).

## Needs his OK - written, not built

**A. A turn that ends without saying where its job stands is not "done".** (root 1; changes what he sees)
Today it reads "agent done" and nothing is lit. CLAUDE.md rule 4: "A dead end is any state where something is owed and nothing is
running, nothing is said, and no button is lit." Proposed: the turn's row stores its own end (met / unmet / unsaid) as `turnend.file`
writes it, every reader above reads that row, and an unsaid end is its own state on the rail and the header instead of "agent done".
Question in plain words: when the agent stops without saying whether it finished, should the task say so ("stopped - did not say it
finished", with Continue lit) instead of "agent done"?

**B. One rule for an end that came short, on every road.** (root 2; changes when an agent is woken, and what it costs)
Coding sessions get no reading of an end on intent; chats get a model's. Either the judge reads every road that can be woken (one more
model call per coding turn that ends without end_turn - on Codex "a whole `codex` session of its own", hooks.py:630), or the judge goes
and an unsaid end wakes its agent once from the record alone (no model, but a plain answer given without end_turn is woken once too).
Question: for a turn that stops without end_turn - wake it once on every road by the record, or keep the model's reading and extend it?
With B decided, `judge=`, `hooks.judge_ended`, its prompt and `general.WAKE` fold into `turnend.owes` (about -90 lines).

**C. The locked wording of `nothing_left`.** Locked rule 3 reads the wake off "its end_turn's `nothing_left`". If A lands, "unsaid"
becomes a third value that rule 3 and `tests/contract/` must name. Their text is his; no change was made.

## Not needing his OK, not built in this run

- **end_turn answers from the records** (root 3; a tool's answer, pillar 3: "done: what Taskuary itself recorded happened. Facts from
  its records, never an echo of the claim"): its answer lists what this turn's records hold - cards raised and what came of each, acts
  run, files handed over - and the compacted history (general.py:2428) carries that list beside `did`. Needs real-agent walks on all
  three roads before it lands, which this run could not do.
- The three wake-once marks (`GeneralSession.woke`, the `owed:` event key, `silent`) are one fact kept three ways; fold with B.
