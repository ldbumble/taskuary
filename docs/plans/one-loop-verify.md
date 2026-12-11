# one-loop: clean review of the plan and its commits (2026-12-11)
Clean reviewer; judged against the owner's goals, CLAUDE.md and docs/AGENT-DESIGN.md. Lines on `origin/one-loop` unless said.
## Pass 1 - the plan (docs/plans/one-loop.md, 73b8c48) - MEETS / MISSES (how) / BREAKS (rule)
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
**Locked rules**: 3 MEETS; 6 see line_pending; 7 unchanged. RISK: internals keep their names but "may shrink" (`ACPCoding._idle`,
`queue_retry`, `hooks.receive`) - an emptied name can keep a contract green; each pass diffs those bodies.
**Verdict on the plan: NOT YET** - fix §4 (BREAKS), add HIPAA search (BREAKS), and the MISSES of goals 1, 2, 3, 7, 8.
## Pass 2+ - commits (each ~40 min; tests/ diffed each time)
- Check 1 (+40 min): no commits. Check 2 (9c3aa7f, 14): locked files untouched; changed tests pin new behaviour, old ones went with their code.
  - af82640 argv fallback gone - MEETS plan; MISSES goal 1: no Node/npx = no Claude agent, "couldn't start" never queue_retry'd (rule 6 unasked).
  - f1c38a9 goes_on gone - MISSES: on codex-acp a no of ours ends the turn; its why waits in events.note for a real event (rule 4).
  - 439d8de own-checkout git deletes - BREAKS: `_git_own` runs all of `_git_gone` where git_top is in the task folder; AGENT-DESIGN says Waits.
  - 6feca1f/7a55b78/9c3aa7f "his no" gone - BREAKS AGENT-DESIGN:181 (standing no), not edited. 6516838, 9cfe6cf, ba33185, fbe7ad5,
    40f763e, e233791 - MEETS.
- Check 3 (c37ecdb, 15): 364fb4d one decision/wait for hooks, safety hook gone - MEETS (FLOOR pinned: test_presspolicy:42,
  test_stranger_acp_floor:85; the pane's own ask stands in its terminal). Stranger floor unchanged. Browser/sign-in x11 - MEETS.
  Gates on 9c3aa7f: 2 card_invariants seeds red (17, 47); the file alone 64/64 on head, 3 red on base 73b8c48 - flaky before this branch.
- Check 4 (cc0bae7, 16): deletions, merges, Result. cc0bae7 moved test_presspolicy's git rows to fit 439d8de, dropped a reply_watch pin.
## Final (head cc0bae7, builder's Result written) - NOT YET
Gates, run here on cc0bae7: tests/contract + test_contract_lock + test_card_invariants + test_presses_count_statements = **1153 passed,
1 skipped, 0 failed** (14m36s). Locked files untouched across all 45 commits. Result answers my line_pending/RETRY MISSES (kept, pinned).
Left before merge: (1) git deletes - SHOWN, not read: a worktree of his repo inside the task folder, `git -C wt branch -D his-work` ->
shellgate.acts = [] and his branch went; stash clear, reflog expire + gc --prune the same. Ref/stash/object acts must judge the repo's
common dir (`git rev-parse --git-common-dir`), not the worktree; test_presspolicy's reset/clean/branch -D rows moved to a fake path to fit.
(2) HIPAA search: webtools.py:296-307 still falls to public cards / DuckDuckGo. (3) codex-acp: a no of ours ends the turn, work undone,
nothing running - the why reaches the agent inside its turn, or this is a dead end on every API/HIPAA card. (4) no Node = no Claude agent,
not queued. (5) AGENT-DESIGN pillar 4 (:181 standing no; the Waits list) disagrees with the code - his word, then one of them changes.
(6) test_reply_watch's live-miss pin deleted, not ported. (7) inputs over ACP and the parity walk: not done. Plus the Result's 4 asks.
