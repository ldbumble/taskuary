# core-strip: the thin host, as deletions (2026-12-10)

The owner, 2026-12-10: "let the agents shine through and mostly remove things we are blocking ... Almost all of these are one big fix."
ONE change: Taskuary stops acting between the agent's loop and him. What stays is context in, the agent's own loop, tools out, ONE gate
(`presspolicy` / `scopes.ACTIONS`), and cards / the browser pane as the display of a held call. Base `origin/mrg-1210` (= master today).
Re-checked there: core-pipe already took the four prose editors (review row 4) - nothing of them is left to delete here.

## The plan (each row: is it really blocking? is the gate safe without it?)

| thin-host piece | deletion | where (mrg-1210) | blocking? | safe for the gate? |
|---|---|---|---|---|
| 1 context in | agents.md to one sentence + accuracy + ask by card (OK a) | `templates/agents.md`, LOCK line | yes: "not a plain chat ... not through your prose" | yes: words only; the gate is code |
| 1 | his line whole: no "THE OWNER'S ASK" heading, no cut, where the CLI's session carries history | `general.py:444, 2118` | yes | yes. Roads with no session keep the digest (they have no other history) |
| 1 | remaining cuts: whole, or the rest in a task file | `agenttools.py`, `proposals.py`, `ingest.py:3044` | half: truth of what was said | yes. Two contract tests mention a cut: checked first |
| 2 the loop | turns Taskuary starts: retry on a clock, another AI taking the turn, the keyword tuple; keep the sandbox wait (L) | `general.py:195-287, 2461-2490`, `blackboard.py:379-384` | yes: rule 3 forbids them | yes: the failed line + Try again stay |
| 2 | triage's veto on waking the agent for non-automatic mail | `ingest.py:~1800` | yes: rule 1 | yes: the stranger hold is upstream and untouched |
| 2 | side model that rewrites / sets aside the agent's card | `channels.py:1055-1090` | yes: a second voice | yes: his line already sets a card aside (rule 4), in code |
| 2 | limits with no security reason: daily AI cap 1500, slot cap on his own starts, NO_GOES_ON, 120 s deadline dropping a read | `brainroute.py:812`, `ingest.py`, `agents.py:1840`, `agenttools.py` | yes | yes: his spend limit (`presspolicy.over`) stays |
| 3 tools out | the wall's shell gets the connected code host's sign-in per call (fold `origin/fix-roads` sign_in); then `use_repo`, the branches tool, the lone-line push rule and their "Next: run ..." go | `shellgate.py`, `landing.py`, `repochoice.py`, `guard.py` | yes: one cause, five patches | the secret is handed per call, outside the wall, scoped to the task's repo; push / merge still decided by `presspolicy` |
| 3 | coaching in answers: SHELLS, "Pick up where you left off", "Another AI could do this", fillers; `next` stays (L) | `agenttools.py:583-587`, `ingest.py:2923`, `capabilities.py:153` | yes: the forbidden fix | yes |
| 3 | refusals that redirect -> do it: a file like a draft, a view of only words | `agenttools.py`, `viewspec.py` | yes | yes: no write involved |
| 4 one gate | every-POST shell rule narrowed to what speaks for him (OK b); AGENT-DESIGN agrees | `shellgate.py:_http` | yes: cards a read | code-host API writes and mail stay held; a body POST to a site is the open edge - see "left" |
| 4 | guard model only on a press that submits a form or touches payment fields (OK c) | `browsergate.py:789-843` | yes: 6-13 s a click | submit + payment still judged; fails closed there |
| 5 display | hold-at-card as ONE stored fact on the card row, replacing `_HELD` / `_RAISING` / `Holds.over` / `_WOKEN` and the "left without finishing" note | `presswait.py:157-245`, `general.py:1036-1075`, `chatlog.py:842` | yes: five patches on one race | the riskiest: rules 2, 3, 7 are pinned by contract tests - any red there stops the item |
| 5 | tool rows drawn as run; thoughts folded, not dropped | `website/src/agentSteps.js`, `chatStream.js` | half | display only |
| 6 browser | (same gate as row "guard model") | | | |

Kept on purpose: `presspolicy.py`, `scopes.ACTIONS`, the stranger hold, the sandbox, the send filter, every tool's `next`, add-monid's
"$0 runs unpressed" (OK d), core-pipe's `unsaid` (identical words only).

## What was built (branch `core-strip`, pushed)

Net, product source (`taskuary/*.py`, templates, `website/src`) against `origin/mrg-1210`: **+363 -435 = -72**. Of that, folding `fix-roads`
is +255 -147 (+108); the deletions themselves are about **-180**. Tests +418 -272 (fix-roads' own tests included). **This is not the
"substantial" cut asked for**: the two largest items (the hold rebuild, the lone-line push rule) did not land - see below.

| piece | deleted | lines (src) |
|---|---|---|
| 1 | `templates/agents.md` cut to the one sentence + accuracy + ask with a card; LOCK: its hash only | +3 -7 |
| 1 | `general.py` `OWNER_ASK_CHARS` (his line cut at 2,000); `agents.task_context` cuts (1,500 a mail, 300 a comment) | ~-6 |
| 2 | `general.py` `_until`, `_moved_off`, `queue_retry`'s fresh / soon / let-go; `blackboard.py` `MAX_ATTEMPTS`, `BACKOFF`, `PERMANENT`, `is_permanent` | +38 -84 |
| 2 | `ingest.land_on`'s `talking` veto: a person's line reaches the agent; only a non-person's repeat stays quiet | (with next) |
| 2 | `channels.py` `reread`, `reread_draft`, `answered_line`, their prompt file; `AUTO_CAP` 1500 -> 0; `CARRY_ON_PROMPT`'s coaching | +22 -78 |
| 2 | `selfclose` `MIN_AGE` 45 s / `MIN_CHARS` 400; `agents.NO_GOES_ON` | (with next) |
| 3 | `agenttools.SHELLS`, `drafted()` / `HALF` (a file like a draft is shown), `capabilities` "Another AI could", `hooks.DOWN`'s untrue "starts you again" | +9 -52 |
| 3 | `origin/fix-roads` merged: the connected code host's and database's sign-in on the wall's shell road | +255 -147 |
| 4 | `shellgate._http`: every-POST rule narrowed (OK b) - a code-host API write and a mail still wait; `_LOOP` gone | +18 -20 |
| 4/6 | `browsergate.submits`: the guard is asked only for a press that could send a form or stands by `cc-*` fields (OK c); `_unjudged` gone | +23 -21 |
| 5 | `chatlog.left_note` and its two string guards | +3 -27 |
| 5 | `agentSteps.js` `asCode` (paths to base names, blobs dotted out), the 80 / 140 cuts | +3 -8 |

Tests run on the merged branch: `tests/contract`, `test_contract_lock`, `test_core_simple_spec` and the touched modules' files - 2061 passed,
4 skipped; website suite 2157 passed (on the web piece). The full suites are CI's. `taskuary/web` rebuilt and committed.

## Left, and why

- **Hold-at-card as one stored fact: NOT built.** A read of the row adds a statement to a press (the locked count test); a column cannot
  cover a card with no review row; `_HELD` must stay as the waiter. `_WOKEN` is cleared by name in five locked contract files.
- **Lone-line push rule, `use_repo`, the branches tool, the gh HTTP regex: kept.** The sign-in is still handed outside the wall, which is
  what the lone-line rule protects; `use_repo` is pinned by `test_core_simple_spec`.
- **"THE OWNER'S ASK" heading and the digest on a resumed session**: not traced safely in time. **Slot cap** on carry-on turns: its drain
  is in `blackboard.py`, about six tests. **Tool rows' skimmed summaries** (`commandStep`, ~250 lines, his 11-05 / 11-19 asks) and thoughts
  (no row exists to fold into). **120 s deadline**: patched by a contract test. Refusal cut at 1,000: keeps a forged "Next:" out.
- Dead after this change, not yet removed: `queued.permanent` in `QueuedStart.jsx:24` / `TasksView.jsx:418`; `src != 'idle'` in `chatlog.put`.

## Needs his word

1. **Browser (OK c as written):** a button with nothing filled and no card fields - a one-click "Buy now" on a saved card, a "Delete account"
   confirm, a self-saving switch - now runs unjudged. Closing it needs "this control submits" as a DOM fact (`signin.FORM`), or buttons stay judged.
2. **`NO_GOES_ON` gone:** a loop of refusals now ends only at his Stop. Keep a bound?
3. May the sign-in enter the wall per call (scoped to the task's repo)? Only that deletes the lone-line rule and its coaching.
4. `_WOKEN` out of five contract files, to let the hold become a stored fact - and one more statement on a press.
5. A rate limit no longer heals itself (Try again is his); a failed start reads one plain line, replacing the 10-16 "setup problem" wording.
6. His own chat answer on a reply task no agent can take leaves the draft waiting (it was retired "You answered ... yourself").
7. Installs that already stored `auto_ai_daily_calls` = 1500 keep that ceiling until it is cleared.
8. A view of only words is still refused (pillar 6, his 11-25 complaint); a stopped coding run now says so on the rail only (`funnel.py:705`).
