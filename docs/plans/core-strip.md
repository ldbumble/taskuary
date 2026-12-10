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
