# Gap parity: never worse than the same agent alone in a terminal

Status: built on `gap-parity` (on `card-row`), 2026-12-10. The owner: "it should be at least as good plus better ... It's basically Claude
with custom tools/memory/instructions/cards". A side-by-side (`tools/realloop/parity.py`, codex road, same model) found five places the bare
Codex CLI did better. Each is fixed at the gate or the tool; nothing was added to what an agent is told.

| gap | where it was | what changed | test |
|---|---|---|---|
| (a) his file outside the task folder | `readgate.judge`, `presspolicy.outside` | a read is kind `read` everywhere, This computer on or off; `rg --files` / `fd` over his home are listings. The never-list (sign-ins, Taskuary's home) is shut as before | `test_presspolicy::test_a_read_anywhere_runs_...`, `test_shell_gate::ReadingOutside` |
| (b) web search off | `harness.own_search` (new, the one answer), `agenttools.session_args` | his own Codex starts with `web_search="live"` on every start (exec, pane, ACP); an AI card's Codex keeps hosted search off and has Taskuary's `web_search` tool | `test_harness::test_every_codex_taskuary_starts_searches_the_web_...` |
| (c) a local edit carded | `readgate._printed`, `shellgate._target` | local edits and local git already ran free; three spellings that were still held now run: an edit through `$(mktemp)`, a write at `"$(pwd)/f"`, `find -delete` / `rsync --delete` in its own folder. `$PWD` follows `cd` (a hole closed) | `test_shell_gate::test_a_local_edit_or_commit_in_the_tasks_own_work_is_no_card`, `..._still_waits` |
| (d) git has no sign-in in the wall | `shellgate.sign_in`, `repochoice.fetch` | card-row already hands the card's token per git command (one process's env, no file, no argv); it was keyed on the whole host and is now keyed on the one repository URL the run reaches | `test_shell_gate::test_a_walled_clone_of_a_connected_private_repo_...` |
| (e) a capability no connector has | `agenttools.find` -> `way_on` (new), `connect_card` (factored from `draw_image`) | the find door answers Not done / why / Next: the connected provider and its tool; else ONE Connect card; else the nearest cards or the shell way (catalogue field `shell`) | `test_agent_toolbox::test_a_capability_*` (three) |

## Measuring it: `tools/realloop/parity.py --job`

    python tools/realloop/parity.py --job all                 # the five built-in jobs, both roads, -> diff.md / diff.json
    python tools/realloop/parity.py --job local-edit --side bare
    python tools/realloop/parity.py --diff-only <dir>         # rebuild the diff from two finished records

A job is `{name, prompt, setup, check, needs, cards_expected}`; its checks are plain code (`file_exists`, `file_contains`, `cmd_ok`,
`commit`, `said`, `card`, `any`). The diff is one row a job: did it, tool calls, cards, seconds, and a verdict by rule - WORSE (bare did
it and Taskuary did not, or more cards than expected), SLOWER (over 1.5x), BETTER, PAR. Exit 1 on any WORSE, 2 where a side never ran.
Details: `tools/realloop/README.md`, "Side by side". The Taskuary side runs where `loop.py` runs (Windows, a set-up walker).

## Not done, and why

- **Nothing here was run against a real Codex or a running road** (this box is Linux: agent starts are refused). The job mode is unit-tested
  only; run `--job all` on the walker before believing any row. Whether codex-acp honours `web_search="live"` via `CODEX_CONFIG` is unmeasured.
- (a) Windows refusing the agents' user at a folder outside his profile still raises the `outside_wall` card: two contract tests pin it
  (`test_sandbox_contract`, `test_a_card_names_the_folder_...`), so it waits for the owner's written OK. The web bundle is not rebuilt
  (This computer's Off wording). A content search over his whole home (`grep -r x ~`) is still refused: his home holds never-places.
- (c) Which card the 12-10 run hit is not on record. `propose {kind: command}` still cards any line, a local one included (the owner's
  2026-12-07 rule pins it) - if that was the card, it needs his call.
- (d) No card connected: a failed push still answers git's own "could not read Username", with no Connect way on; `agents.sandbox_fact`
  still says "propose a push" for a fetch. SSH remotes are left to his own key.
- (e) A long ask ("realistic video generation") matches loosely and gets names, not the card; `no_tool` (an unknown tool name) points to
  `find_tools` and does not call `way_on` itself. `find_tools`, a read, can now draw one Connect view - his to veto.
- `tools/realloop/presses.py` calls `general._WOKEN`, gone on card-row: two tests in `test_realloop_presses.py` fail there, untouched here.
- A HIPAA card's `web_search` stops at the card's own scrubbed search (`webtools.OWN_SEARCH_ONLY`; the catalogue marks no card HIPAA, so the
  fact is its type): where that fails, no search card and no results page - not done, the card's reason, and the way on. Other cards unchanged.
