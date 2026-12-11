# one-loop: clean review of the plan and its commits (2026-12-11)
Reviewer did not design this. Judged against the owner's goals, CLAUDE.md (pillars, locked 1-14) and docs/AGENT-DESIGN.md.
Lines are on `origin/one-loop` (plan `73b8c48`, base integrate `7a1ccc5`). MEETS / MISSES (how) / BREAKS (rule).

## Pass 1 - the plan (docs/plans/one-loop.md)
**Goals**
1. One road, ACP for every brain - MISSES. Deleting the argv fallback for runs with hands is right (agents.py:2084-2087 ran a tool turn
   outside the permission request). But "fails said" is not enough: locked/no-dead-ends says a start that cannot happen now is QUEUED and
   retried, or says why with a move lit. An adapter missing or failing must land in `queue_retry` with its Install/Update, by a test.
   Roads still outside ACP by design: one-shots, stranger `look`, PTY pane, muse - acceptable, but list them in the Result as roads kept.
2. The agent's loop is the turn - MEETS in aim; MISSES twice:
   - `goes_on` (agents.py:1877) exists because `acp.pick` (acp.py:87-93) falls to `cancelled` where an adapter offers only a cancelling
     reject. Delete it and a refusal of ours (a never-row, his no) ends the turn with its `way_on` unheard until some later event: a turn
     stopped mid-work, nothing running = a dead end (rule 4). Needs: the refusal's words reach the agent inside its turn on every adapter
     (a continuing reject, or the reason steered - gate.py:518-541), and a test with an adapter that offers only `cancel`.
   - `line_pending`/`OWED` (general.py:3612-3654) is the only "at work" fact for the PTY pane the plan keeps (a pane's CLI has no prompt
     return). Delete it for ACP only, or the pane's header reads done while his line is in flight (locked 6).
   - RETRY clock: `setup_ready` is fired only by harness.py:297 and sandboxsetup.py:409. A start waiting on his own CLI's sign-in has
     no event shown to fire it; without the clock it waits forever unseen. Keep the row with Start lit, or name the event that fires.
3. The card is the harness's permission request - MEETS for ACP/hooks. MISSES "no extra machinery": the MCP door (`agenttools.in_line`
   -> `presswait.hold`) stays a second holding road beside `session/request_permission`; the plan should say why the adapters' own
   request for an MCP tool call cannot carry `propose` (claude-agent-acp asks before an MCP tool), or fold it.
   `hooks.permit` (hooks.py:928) is the stranger's PermissionRequest door - and §1 keeps the stranger's argv `look` run, whose only door
   that is. Deleting it must route that hook to `gate._floor`, tested on the look run, or the stranger's ask has no card at all.
4. Security
   - OS wall (Windows deny-ACE user sandbox_win, macOS Seatbelt sandbox_mac), never-list (presspolicy.py:58-78), `floor._CREDS`,
     `SECRET_PLACES`, credentials out of env (sandbox.walled_env, relay token) - MEETS: untouched.
   - Network writes as him - MEETS for git (gap-git launcher) and host CLIs (gate.main -> host_run). Note: macOS wall leaves the network
     open, so a curl write runs as the agent by design (AGENT-DESIGN "a write by curl ... runs"); no new hole.
   - §4 own-worktree `_git_gone` - BREAKS the rulebook: presspolicy.py:44 `destroy_repo` = PRESS for reset --hard, clean -f, branch -D,
     and AGENT-DESIGN lists them under "Waits". `_git_gone` (shellgate.py:384-396) also covers branch -D, update-ref -d, stash drop/clear,
     reflog expire, gc --prune, filter-branch: these act on the repo SHARED by every worktree (his branches, his stash, his objects), not
     "inside the task's folders". At most reset --hard / clean -f / checkout -f in a worktree the task itself made; the rest stays PRESS.
     Changes what he presses -> asked first (rule 6); the table row moves only with its test row.
   - HIPAA - BREAKS. "HIPAA = the provider, no gate rule" leaves `webtools.search` (webtools.py:296-307) falling from the gateway's
     search to a connected public search card (brave/tavily/exa/serpapi/serper) and then html.duckduckgo.com with his query in the URL.
     Nothing reads HIPAA mode before a search (only suggest.hipaa, suggest.py:81). On HIPAA the search must be the gateway's or not done,
     said. Codex/OpenCode's own search is closed (harness.py:464, :514); his own Claude/Codex CLI's WebSearch on a HIPAA profile is not.
5. Transcript = the agent's own events - MEETS (wrapup side model deleted = locked 6; disk readers only for the pane).
6. Tools say facts before choices - MEETS (del-told/del-refuse). `his_no` deletion: fine if his Dismiss answer says the no is his and a
   re-raise is a new card at the foot; one test for that.
7. Every input goes in cleanly - MISSES: no section. With argv gone, every item/attachment (picture, PDF, sheet, report, FYI, routine;
   locked 12) must ride the ACP prompt as content blocks on every adapter, read in the agent's own log. Add the round.
8. Says clearly what it can do / equal or better than the plain CLI - MISSES: no check that each adapter lists the core + find_tools and
   keeps the CLI's own features (skills, slash commands, compaction, resume). Add a parity walk per adapter.
9. Only one click of approval - MEETS (one request = one card; decide once per call).
**Locked rules**: 3 (wake on real events only) MEETS; 6 MEETS but see line_pending; 7 restart unchanged; tests/contract untouched by
plan. RISK: "internals keep their names, what they do inside may shrink" (`ACPCoding._idle`, `queue_retry`, `hooks.receive`) - a name
kept but emptied can keep a contract green while its meaning goes. Each pass below diffs those bodies against what the contract asserts.

**Verdict on the plan: NOT YET** - fix §4 (BREAKS), add HIPAA search (BREAKS), and the MISSES of goals 1, 2, 3, 7, 8.

## Pass 2+ - commits (updated each ~40 min)
- Check 1 (about 40 min after the plan): no commits past 73b8c48.

## Final
(at the end: READY TO MERGE / NOT YET, with the four gates run on the branch head)
