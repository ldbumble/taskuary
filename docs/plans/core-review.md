# Core rebuild: an independent check of the diagnosis

Read on `origin/merge-1209`, 2026-12-10, by five separate readers of the code; every line cited was opened. Code only - no live run.

**Verdict: AGREE WITH ADDITIONS.** The diagnosis is right about what it names. It is not complete: "says it can't when it can" has roots
it does not touch, deleting the judge leaves one "says but doesn't do" root worse, one symptom is not traced, and the fix as worded breaks
locked rules 3, 7 and 8 unless the points in (d) are built in.

## (a) Is it right? Each symptom, to its code

| symptom | path | verdict |
|---|---|---|
| A turn starts seconds after `end_turn(nothing_left:false)` and repeats itself | `agenttools.py:1816` answers end_turn with `unlit` (`:1985-1987`); `turnend.file` then calls `owes` (`turnend.py:55`), which reads the same text (`:74`), files it as a wake note (`:77`) and calls `general.to_agent` (`:79`): one fact heard twice, as an answer and as a new turn. Beside it: silence (`turnend.py:48`) and the model judge (`turnend.py:49-50`, `hooks.py:639-661`) | **right.** Which of the three made the 3 s is not confirmed. Owes and judge are independent (`hooks.py:654-655`): two wakes for one end is possible |
| The same facts three times | The agent is ASKED for them in separate fields: its words, `found` on every card and question (`agenttools.py:1245-1248`, drawn from `card.py:768`), the question, end_turn's `did` / `on_you` (`:167-171`). Taskuary redraws `did` as the answer (`general.py:1815-1818`) and feeds it back as "you did:" (`general.py:2423`) | **half.** end_turn's part goes with the fix. `found` is not in the five points and survives |
| An issue claiming branches that never existed | A card call is exempt from the hold (`agenttools.py:767`), filed, queued behind the head (`cardqueue.py:270-277`), and answered "Not on his screen yet" (`:305-309`). Dismissing the head touches nothing behind it; the queued card is drawn as filed (`chatlog.py:1610-1614`) | **right, with a hole.** A typed connection tool is NOT exempt (refused at `agenttools.py:723-725`). So the walk needs the issue raised through `propose`, or a race: nothing locks between the check at `:723` and the filing at `:1528-1530` |
| Asks 20 times | `items` only on `propose` (`agenttools.py:1231`); a generated connection tool has no list (`systemtools.py:70-84`). Re-raising is coached: `:2014`, `:1928`, `:952` | **right, incomplete** (b5) |
| "agent done" over a question card | State reads the end_turn claim (`taskstate.py:156-171`, `card.py:690-696`) | **not traced.** Every path read gives "waiting on you" while a card is in `card.waiting`. Candidates: a card with empty `what` is dropped (`taskstate.py:159`); a question from worker events needs its session live |
| Browser pane over the chat | `browserSplit.js:224` gives the chat the whole slot and `TerminalView.jsx` lays the pane over it - built so on 2026-12-09 | **not this diagnosis.** Layout; a change is in flight on `core2` |

## (b) Is it complete? Roots the fix does not touch

**"Says it can't when it can"** - mostly outside the fix:

1. **Tools withheld by task kind** (`server.py:7073-7074`): "not offered on this task" (`agenttools.py:586`), "there is no tool named"
   (`:2750`). And a missing file answered in a wall's words (`:2196`). Both fixed on `audit-cant-but-can`, which is NOT in the base.
2. **A found tool is not callable at once.** Over ACP 8 of 17 sessions never listed again (the code's own count, `agenttools.py:381-385`);
   the call answers "did not run - the session had not listed it yet" (`:2749`). And each find reopens the conversation on the next turn
   (`agents.py:1607-1616`).
3. **Search hides writes.** Words find at most 4 of Taskuary's tools (`agenttools.py:536`) and 8 operations, reads first
   (`systemtools.py:125-126`): "delete branch" on a large connector can answer eight reads.
4. **The hold refuses reads.** While a card waits every call, a read included, is "not done" (`agenttools.py:723-725`, `gate.py:323-324`).
   Blocking removes it only where the call blocks; it stays on a road that answers "running" and for a second session.
5. **Acts that are never a list.** A shell line, an outside MCP tool, a page act and a desktop act are one card per call, and the
   remembered yes is keyed on the exact line (`gate.py:160-168`). `items` on write tools does nothing for twenty `rm` lines.
6. **A broken gate is a silent no** (`acp.py:186`, `:205-207`). Fix (2) puts every write on this road, so this gets worse.
7. **His own MCP tools removed unjudged** (`sendfilter.py:283-305`); "no press of his could call it" (`gate.py:277-279`); a connection
   merely signed out reads "not connected" (`agenttools.py:474`, `:566`); Authority too low is a settings errand, no card (`scopes.py:313-315`).
8. **Answers that tell it to say it cannot**: "tell the owner it could not be read" (`agenttools.py:2771-2772`, `:2647`, `:1732`). Fix (4)
   covers these only if it reaches every tool, not end_turn's answers alone.

**"Says but doesn't do"** - beyond the queue:

9. **Arguments written before the outcome.** Blocking the second call does not make its words fresh: the issue's body was composed in
   the same response as the push. Waited for, then run, it still files the false issue.
10. **A raise is labelled `done`.** `answered` puts a card's `says`/`shown` under `done` (`agenttools.py:2664-2665`); "raised - its wait
    ended" (`:917`); a held shell step answers `ok: true` (`shellgate.py:1038`, `server.py:9841`). A model reads done.
11. **A turn that ends on intent.** With the judge deleted, "I'll now do X" then a stop reads done (`turnend.py:57`) with nothing
    running. Coding roads never had a reader (`hooks.py:514`). The fix removes the only catch and puts nothing in its place.
12. **A write past 120 s** answers "still running ... don't call it again" (`agenttools.py:976-985`) and nothing ever tells that call
    what came of it. OpenCode gets no long tool timeout (`harness.py:503-518`; Codex `agenttools.py:2955`, Claude `clis.py:371`).
13. **Starts the fix neither keeps nor deletes**: the retry of a failed turn (`general.py:270-279`), the late-answer wake
    (`checkback.py:78-103`), a shared file changed (`sharedfiles.py:71-74`), peer notes (`peers.py:121`), sign-in done (`signin.py:728`,
    `:834`), task moved here (`proposals.py:1599`), batch notes (`batch.py:161`), the landing hand-back (`landing.py:603`).

## (c) What the fix would break, and how to keep it

- **Rule 3 (wake) reads `nothing_left`** (`card.py:690-703`). Keep the deciders that are facts: the card's `then`, a turn cut before its
  end (`general.cut_turn`), a failed press. The "side quest" wake goes unless the agent says it with `then` or `check_back`: his ruling.
- **"An unmet job wakes once" is locked** (`tests/contract/test_unmet_job_wakes_once_contract.py:19-34`) and IS the self-started turn.
  Keep its substance as state: what is owed (`agenttools.owed`, from records) reads "waiting on you" and rides with his next line.
- **Rules 7 and 8, "kept, never lost".** The queue is pinned as filed rows (`test_cards_stay_contract.py:182-195`). A call blocked at
  its call shows him the same screen while it lives; when it dies (a restart, a client timeout) the unfiled second act is gone. It holds
  only if the cut turn's press wakes the agent to raise it again.
- **Cards with no call to block.** Triage drafts, a routine's step, close-out, the skill card and his own email are in the line
  (`cardqueue.py:161-170`). The one-head rule stays for them; only the agent-call bypass (`agenttools.py:767`) goes.
- **Rule 8's shapes are not one list.** Tabs are a press each, `versions` is a pick, a mixed call queues its browser acts
  (`agenttools.py:1337-1353`). "One list = one press" holds for one act to many targets only.
- **Rule 11 (his edit) is safe** - it lives on the review row (`store.py:6688-6700`) - provided a call retried after a restart
  re-attaches to the standing card (`presswait.py:22-29`) and never files a twin.
- **Rule 10.** "Never drawn if set aside while queued" reads the queued record (`cardqueue.py:293-302`); the check-back gate while a
  card waits (`checkback.py:126`) must stay on fix (5)'s wake.
- **Time limits.** The card call sits inside a 120 s deadline (`agenttools.py:729`); keepalive beats go only to a client that accepts
  an event stream (`server.py:7102-7121`); each blocked call holds one of 64 threads (`server.py:6011`).
- **The lock.** `agents.md` line 9 ("End your turn with end_turn"), CLAUDE.md rules 2, 3 and 8 and about seven contract files change:
  his written OK first. 91 test files of 937 name what is deleted.

## (d) The additions

1. **Merge `audit-cant-but-can` first** (b1). Done, tested, independent of the rebuild.
2. **One lock per task around check-and-file** (`agenttools.py:723` to the filing), or two calls of one response still race.
3. **A sibling call that waited is answered "not done" when the card ahead is dismissed, fails or is set aside** - "the card before it
   was dismissed; call again if it still applies" - and runs only after an approve that went. This, not blocking, stops the false issue (b9).
4. **A raise never reads `done`** on any door - the tool, the shell's `run_system`, the gate: "waits for his press" is its own answer (b10).
5. **A turn that ends on intent needs a fact, not a judge** (b11): a turn whose last step is words after no work, or which was cut, reads
   "stopped" with Continue lit - a state and a button, no model and no wake. Asked first: it changes what he sees.
6. **A found tool runs by its name on every road**, with no "not listed yet" and no reopened conversation (b2).
7. **Search gives writes their place**: no reads-first cut, and a named service answers with all of its tools (b3).
8. **Held acts get a list too**: the shell lines, page acts or outside calls of one response are one card, one press. Asked first (b5).
9. **A read is not held** - or its answer says when it will run. That edits rule 3's words: his ruling (b4).
10. **A gate that breaks says so** - the reason and the way on, never a bare refusal (b6).
11. **`found` goes, or becomes the card's only words.** One place per fact.
12. **Every surviving start gets a ruling** (b13), each gated on "no card waits" inside `to_agent` itself (`general.py:1175-1176` has
    no check of its own).
13. **Reproduce "agent done over a question" as a failing test before calling it fixed.** It was not traced.
14. **Keep the line for cards no call raised, keep `then`, keep the owed fact as state** - what the locked rules still stand on.
15. **Blocking needs its plumbing first**: the wait outside the 120 s deadline, a keepalive on the plain road and for OpenCode, and a
    test with twenty calls held at once.

## Not confirmed

The source of the 3 s; whether each CLI runs one response's calls concurrently; the "agent done" path; any adapter's live behaviour.
