# design-gate: one-loop.md judged against "additive only, plus security" (2026-12-11)
Judged: `docs/plans/one-loop.md` at one-loop `73b8c48`. Lines below are on integrate `7a1ccc5`. Test: is it (a) additive - a tool,
memory, instructions as facts, a card drawn from the harness's own permission request, input fed as a prompt - or (b) security? Else a CONTROL.

## The plan's deletions: right, keep them
§1 argv fallback for hands; §2 goes_on, _unanswered/_owed/STOPPED_ON, fake Stop, stop's start(), waitroom clock, RETRY clock, line_pending/OWED,
chatlog.rest overrides; §3 hooks.permit twin, decide once; §5 report_from_transcript + pause_note; §6 his_no, card_act/refused_press. All controls.
Its "stays" pass: verdicts.told once-guard and in_line (locked 3), presswait (locked 3), never-list/FLOOR/_seal/creds/HIPAA (security), stranger
`look` sandbox (security), triage/sentjudge/skill_learn (input routing, Advisor, memory - outside a task's loop).

## Controls in the plan itself
1. §4 "own-worktree git deletes run" LOOSENS a written security row: AGENT-DESIGN pillar 4 lists `reset --hard / clean -f / branch -D` under
   "waits for his press". Not a control, but a security change - ask the owner first (rule 6, "asked first, in plain words"), or drop it.
2. §1 keeps "drafter" among the one-shots. A side model writing a reply in a task is the one-shot writer rule 1 forbids (del-refuse took
   `outbox.draft_message`; no `job='draft'` is left on one-loop). Strike the word or name what still drafts, and delete it.
3. §5 keeps the PTY pane's disk readers and §3 its hooks, but says nothing of its screen judge (below, 6). "Stays while the pane is a road"
   needs an end date or the pane is a second agent system by design.
4. §5 deletes two prompts but leaves the rest of the ending: `wrapup.wrap`'s asked-ahead side models (one-loop wrapup.py:1175-1205,
   `job='summary'`) still run at a turn's end. Say which survive and why, or delete them with §5.

## What the plan misses: Taskuary still inside the loop (integrate 7a1ccc5)
5. A SECOND TOOL CHANNEL PARSED FROM PROSE. `[[TASKUARY-DONE/ASK/REPLY/DRAFT/ATTACH/WITHDRAW/SHOW/TICK/SUMMARY]]` regexes
   (selfclose.py:260-578) turn the agent's words into cards, questions, drafts and endings; taught as how-to lines (general.py:1926-1931
   `marker_lines`, selfclose.py:319, :467) and to Codex (terminal.py:1271, `asks_in_words` selfclose.py:473, hooks.py:514). Refusing,
   asking and closing by parsing text. propose / ask_owner / show are the tools; the markers go.
6. THE AGENT'S WORDS REWRITTEN. turnend.py:22-24 runs every reply through `without_summary`, `asked_inline`, `unmark` (selfclose.py:504-578
   re-assembles the answer). Locked rule 6: its last words are its answer. Falls with 5.
7. A SIGN-IN RAISED FOR THE AGENT. turnend.py:36-41 + browserview.py:1109 `left_on_signin`: at a turn's end Taskuary reads the tab and hands
   him a sign-in the agent never asked for. Locked rule 5: the agent hands over itself (hand_over). Delete.
8. A SECOND TRANSCRIPT INTO THE PROMPT. general.py:2137-2146 replays Taskuary's own chat rows (TURNS=30, :455) plus "where the earlier agent got
   to"; general.py:3121 `whole = user`; general.py:1798 `turn_events`; acpcoding.py:435 PAUSE_MARKER tail. Where the CLI session resumes,
   its own history is the transcript: feed only what is new, as input. Keep a replay only for a session that cannot resume, once, said so.
9. WORDS PUSHED INTO A RUNNING TURN. gate.py:528-541 `_heard`: a 0.3 s timer `steer`s the refusal into the turn beside the permission answer.
   The no is the request's own answer (locked 2/3: "his no is told as his"); the steer is a second road. Delete with goes_on (§2).
10. TURNS STARTED BY TASKUARY. hooks.py:451 sets cards aside and wakes the agent with '' (his line is already the event - one wake, his words);
   general.py:1174-1180 + `TURN_OWED`/`_owe` :1204-1213 "a turn of Taskuary's" that "starts by itself when there is room" - keep only as a queue of
   real events (locked 3), with a test that no owed turn exists without one. §2 must name both.
11. THE SCREEN JUDGED. handraise.py:32,37 + terminal.py:2522 `_ASKING`/:2615 `screen_asking` decide "the agent is asking" from screen text.
   Claude's Notification/PermissionRequest hooks are the harness's own ask: use them, delete the screen judge.
12. HOW-TO SENTENCES LEFT. continuity.py:55-56 `RESUME_PROMPT` ("Resume is not an approval ...") - the press is code; the sentence goes.
   templates/agents.md stays: locked (LOCK hash), the one sentence + accuracy.
13. SIDE MODELS DECIDING ON A TASK'S STEPS not named: browsergate.py:784 guard is security (pillar 4, closed list) - keep; signin.py:1019
   `_pick_code` reads a code mail for him - additive input, keep. sendfilter.py:200 `judge` - security (send filter), keep.

## Verdict: CHANGES
Approve once the plan (i) asks the owner before §4 or drops it; (ii) names and deletes "drafter" and every remaining wrapup side model; (iii) adds
5-11 as build steps (markers + rewrite, left_on_signin, transcript replay, steer, '' wake / owed turn, screen judge) and 12's sentence;
(iv) gives the PTY pane's hooks/disk readers an end. Locked rules 2, 3, 5, 6, 10 and tests/contract stay as they are.
## Commits on one-loop, read every 30 minutes
- 05:04 UTC: no new commits since `73b8c48`.
- 05:34 UTC, 7 commits:
  `40f763e` wrapup report/pause by the agent's own last words - removes a control (gate item 4's ask-ahead pool gone too). No control added.
  `af82640` argv fallback deleted - no control. `6516838` hooks.permit on _floor's road - no control. `9cfe6cf` decide once - no control.
  `6feca1f` his_no / dismissed refusal deleted, his no told once as his (locked 3) - no control.
  `e233791` browsergate side model deleted - removes a control. Gate item 7 only half done: turnend.py:37 still raises `left_on_signin` for a
  site not connected.
  `439d8de` shellgate: reset --hard / clean -f / branch -D run in the task's own checkout - not a control, but the SECURITY LOOSENING of gate
  item 1, landed without the owner's OK (pillar 4 still lists them under "waits"). Hold it until he says yes, or revert.
  Still open: items 5, 6, 8-12 (markers + rewrite at turnend.py:22-23, transcript replay, steer, '' wake, screen judge terminal.py:2523).
- 06:04 UTC, 9 commits, none adds a control:
  `f1c38a9` goes_on, `fbe7ad5` _unanswered/_owed/STOPPED_ON, `ba33185` fake Stop: three self-started turns removed (locked 3).
  `364fb4d` one decision + wait for hook and ACP; PermissionRequest hook deleted - CHECK: a PTY pane's own Claude safety ask must still
  reach him (pillar 4: "never answered for him"); pin it with a test. `7a55b78`, `9c3aa7f`, `e7e38be`, `4f670f6`, `59f2867`: dead readers - fine.
  Still open: gate items 5, 6, 8-12; item 9's steer stands (gate.py:515-526) now goes_on is gone - its `told` fallback should be the one road.
- 06:26 UTC (last read, time limit), 2 commits, no control: `63e6077` a held command's card keeps the whole line (locked 2: what was shown
  runs); `85d0f74` an unfiled card drops its wait token. Final state: verdict stays CHANGES - items 1 (439d8de unasked), 5, 6, 8-12 open.
