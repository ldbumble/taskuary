# gap-git: a walled agent's git, judged where it runs
A replay of "make five branches off main, one-line commit each, an issue linking them" scored far below plain Codex. Three flaws, fixed at the source:
1. **The wall refused the script shape plain Codex uses.** Wrong assumption: a push run as him must be a lone `git push` whose folder is read off
   the line - so `shellgate.walled` refused any line with more than one network git verb, and `his_git` refused any `cd` (MOVES_FIRST), even on a
   pressed `propose kind=command` card. The agent had to learn a "lone git line" grammar from refusals.
   **Fix:** git is the gate's launcher on the wall's PATH, as gh/glab already are (`gate.gated`, mac and Windows; Linux NoWall unchanged - no
   launcher written). A network verb (clone, fetch, pull, ls-remote, push) goes to `/api/agent/host-cli` -> `shellgate.git_run` for that ONE call,
   with its real cwd and `-C`: judged as a line of its own (a branch of its own runs, the default branch or a force is his card and the call waits
   at it, a trusted repo per its setting) and run as him with the connected host's sign-in; every other verb is the real git, in the wall. A pull
   fetches as him and merges/rebases in the wall. The whole line's static check defers only a push whose repo it cannot read (after a cd, a
   `-C $var`, a repo not cloned yet - `acts(gated=True)`); one it can read is judged at the call as before, and his press remembers its keys, which
   the pushes of the released script then match (`perform` no longer runs a walled script outside the wall - it lets the call go on).
2. **What Taskuary did was not on the step it did it for.** Wrong assumption: the adapter's own update is the step's truth. A call Taskuary
   answered itself (`gate._no`) read "It stopped without saying why." **Fix:** `chatlog.step` takes the answer by call id (`chatlog.answer`, written
   by `_no`), on every road; the trace-only copy in `ACPSteps` is gone. A walled clone is now also a real shell step with git's own output.
3. **Tests** (tests/test_shell_gate.py, tests/test_acp_road.py): every shape the brief named, each failing on the old code.

**Deleted:** `LONE`, `lone_git`, `walled` (the multi-verb refusal), `push_for` and landing's walled branch, `MOVES_FIRST`/`MOVED`/`_way`,
`gate.DID`/`did`, perform's run-as-him branch for a walled call, `ACPSteps(held=)`. Source +196 -156 (net +40: the launcher's
dispatch and `_planted` are new code; the check it replaced was a refusal, not a check), tests +192 -171.
**Security argument for each removed check:**
- *More than one network verb refused:* each verb now reaches the server alone, with its concrete argv and folder, so nothing is guessed from a
  line; every push is judged by the same rulebook where it happens. Flags that run programs (`-c`, `--upload-pack`, `--receive-pack`, `--exec`,
  `--template`) are still refused per call (`_plain`); only `-C` may precede the verb.
- *A `cd` before a push refused:* it existed because the pushing repo could not be read from the line. The launcher gives the real folder, and
  ONE check (`_planted`) reads every repo it could touch: the folder and each `-C` at each call; for a line his press runs whole, every repo
  under the task's folder too (closing a planted core.fsmonitor that a later `git status` reaches, and `git -C $var`). Config that names a
  program, a hook in .git/hooks, and a local remote's of either are refused at raise, at press and at the call; hooks stay off (core.hooksPath
  empty), ext:: off, no GIT_* carried in, the sign-in only in that one process's env.
- *Walled pressed scripts run as him:* removed - the script stays in the wall; only its network git leaves, through the same judged door.
