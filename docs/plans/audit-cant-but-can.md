# Audit: "It says it can't do something but it can" (2026-12-10)

Branch `audit-cant-but-can`, from `merge-1209`. The symptom, in the owner's words (2026-12-09): "It says it can't do
something but it can." Every road below ends at the one MCP door (`server.mcp_rpc` -> `agenttools.rpc` -> `call`), which
his Claude CLI, his Codex CLI and every AI card over ACP all use - so each fix holds on every road.

Line numbers are `merge-1209`'s. "Ran" = I reproduced it through the real code in a test; "traced" = a read-only trace
reproduced it with the real functions and I did not re-run it myself.

## Root 1 - a rule that is not security decides what an agent may reach

AGENT-DESIGN, design rule 2: "No ... special case per provider, sender, site or task kind. The only things hard-coded
are security." Yet the tool set was cut by the task's kind.

- `server.py:7073-7074` skipped `agenttools.CODING_TOOLS` (use_repo, find_repos, note_peers) on every general task.
- Ran: on a general task `find_tools {"query": "find_repos"}` answered **"Done: find_repos is not offered on this task"**
  (`agenttools.py:586`) - a refusal said as Done, with no way on - and the call itself "no tool named find_repos"
  (`agenttools.py:2750`). `repochoice.use` (`repochoice.py:201`) has no kind check: the tool works there.
- **Fixed** (commit 1): the skip is gone. The three tools stay behind find_tools, so nothing rides up front.

## Root 2 - one fact, two deciders (or a decider that answers None and a caller that invents the reason)

CLAUDE.md rule 3: "Two paths deciding the same thing drift, and the drift is the bug." Three instances:

**a. Why a file was not taken.** `outputs.take` (`outputs.py:92-106`) returned None for a missing file, a bare name read
against the wrong folder, and a real rule alike; each caller wrote its own reason - always a wall's words:
`agenttools.py:2472` "is no file this task may read", `agenttools.py:2196`, `peers.py:93` (no way on), `server.py:6991`.
`skill_at` (`agenttools.py:2177`) was a second copy of the path reader. A bare name was read against the work folder
only, never the checkout a coding session works in.
- Ran: `attach: ["notes/guess.md"]` (nothing there) -> "no file this task may read". This is the shape of the guessed
  relative path refused round after round whose absolute path then went.
- **Fixed** (commit 2): one reader (`outputs.at`: where its agent works - `general.workdir` - then its work folder) and
  one sayer (`outputs.not_taken`: "there is no file at <path>", or the read gate's own reason), used by all four roads.

**b. Is this call a read.** The press is decided by the call (`scopes.kind_of`, `scopes.py:244`); the answer of a failed
or late call was decided by the executor's line (`agenttools.reads` -> `systemtools.writes`, `agenttools.py:2759`).
- Ran: a failed GraphQL `query` was told "do not call it again" (a write's words); a `DROP TABLE` was told the read's.
- **Fixed** (commit 3): `reads()` asks `scopes.kind_of` on the call itself.

**c. Is this connected.** `connectorcatalog.connected`, `docsync.tool_cards` (`docsync.py:107`), `remotemcp.held`
(`remotemcp.py:75`) and `workstreams.may_use` each decide; a card behind the profile wall is worded "not connected".
- Ran: `find_tools` for a service of his other profile -> "Nothing fits ... Any other service is not connected".
- **Fixed** (commit 3): that answer carries `workstreams.elsewhere`, as list_systems already did.
- Not fixed: the same sentence in find_tools' own description (`agenttools.connected_now`, `agenttools.py:473`). Adding
  the profile read to every tools/list made a locked contract test (`test_his_words_contract`) fail in suite order, so
  I took it out. It needs a cached fact, not a read per listing.

## Root 3 - a gate's refusal is not built by the one function that carries the way on (traced, not fixed)

- `readgate.refused` (`readgate.py:360`) answers an OS wall refusal through `shellgate._deny` directly, not `gate.wall`.
  Traced: a refusal inside the task's OWN scratch folder read "...which the wall keeps from every agent - where sign-ins
  are kept ... never opened, not even on a yes" - `sandboxsetup.walled_off` (`sandboxsetup.py:354`) checks
  `sandbox.denied()` and never the parts agents do reach (`sandbox.py:38`). Steered into the turn on ACP
  (`agents.py:1944`).
- `readgate.at` (`readgate.py:36`) returns None for a relative path with no cwd; `judge` (`readgate.py:297`) words it
  "read files at a path it builds from a variable". Only with This computer off; with it on the read runs.
- `scopes.allows` runs before the read check in `server.tool_run` (`server.py:9733` vs `:9739`): on an `mcp` or `graphql`
  card he set to read Authority, a plain read is raised as a card "needs write Authority" (traced in parts, not end to end).
- `remotemcp.py:98`: a vendor card behind the profile wall, or Active with no secret, is "not connected ... its card
  signs it in" - the wrong way on.
- `agenttools.py:570`, `:583`, `:471`: a failed read of the connections is logged at debug and find_tools answers as if
  nothing were connected.

## What needs his OK (written, not built)

1. **A read on a card set to read Authority.** Running an `mcp`/`graphql` read there with no card changes what he
   presses on a connection he restricted (locked rule 9 names "the executor's line in `scopes.ACTIONS`").
2. **`show` of a file outside the task's folders** is refused "only a file in your task's outputs folder ... can be
   shown" (`agenttools.py:2249`). `propose`'s attach already takes any file the read gate allows (`outputs.take`); making
   `show` the same changes what lands in his chat.
3. **The wall's wording** for a refusal inside the agent's own folders (root 3, first bullet): the true sentence is his
   to see on the card as well as the agent's.

## Lines

Code: +38 / -25 in 4 files (`agenttools.py`, `outputs.py`, `peers.py`, `server.py`). Tests: +57 / -7 in 3 files.
The code adds more than it deletes: `outputs.at` and `outputs.not_taken` are new, and replace four callers' own words.

Tests (each failed on the old code): `test_agent_toolbox.py::test_no_tool_is_withheld_by_the_kind_of_task`,
`::test_a_failed_call_is_a_read_or_a_write_by_what_that_call_does_as_its_press_is_decided`,
`test_task_outputs.py::test_a_file_not_taken_says_whether_it_is_missing_or_kept_out_...`,
`test_workstreams.py::test_the_wall_says_what_is_connected_under_the_other_profile_...` (extended).
Run green: those files, `tests/contract/`, `test_contract_lock.py`, `test_peers.py`, `test_slim_prompt.py`,
`test_sign_form.py`, `test_evals.py`. The full suites were not run (CI).
