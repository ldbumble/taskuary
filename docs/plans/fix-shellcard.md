# fix-shellcard: a pressed shell card tells the truth, runs where its agent works, and is refused at the raise

Branch `fix-shellcard` on `origin/walk-1210`, 2026-12-10. From the dev walk (five branches on a test repo, an issue, one press to delete
them, a log to SQL; HIPAA AI and Codex). Each flaw reproduced first through the real door (`/api/mcp` held call, his page's press route,
a stand-in runner), then fixed at one source in `taskuary/shellgate.py`. Pillar 3 (tools answer the truth) and locked rule 1 (raise).

## What was wrong, and the one fix each
1. **The answer was the card's title.** A pressed `propose {kind: command}` answered "performed: Run this command as you", a loop whose
   every `gh api` call met 422 answered done (PowerShell exited 0), an empty run "done" - and the same thing twice (card sentence + a note).
   - `shellgate.came_of(cwd, rc, said)`: "exit N in <folder>; it printed <the end of its output, bounded>" - the ONE sentence for the card's
     result, the held call's answer, a walled call's answer, a gone call's wake, a list card's rows and the history line (`general`).
   - `_FAILED_LINE` reads gh's own failure line (`gh: ... (HTTP 4xx/5xx)`) as git's `error:` / `fatal:`: not done, whatever the shell exited.
   - A failed run's card event carries it (`events._state` -> `shellgate.failed_as`, from the press's own audit row): the agent hears
     "The press ran its command, which failed: exit 3 in ...; it printed ...", never "nothing of it was done" over a line that ran.
   - Where a call waits at the card, the note beside its sentence is no longer written: one answer, said once.
2. **"Run as you" ran in Taskuary's own folder** (cwd ''), so the agent's next line found nothing and raised the clone twice more.
   `command_for` decides it: the folder its agent works in (`general.workdir`), a folder it names read against that one; the card
   shows it (its `cwd`), the answer says the path. `agenttools` no longer guesses a checkout for it.
3. **Refused after his press.** `shellgate.as_him` is the one check (moved out of `perform`): read in `check` as the card is raised - for
   a line his press runs here as him (asked so, or a walled agent's) - and again at the press. A line it refuses is never his card, and a
   line that moves folders before its push is answered with its own way on (`MOVED`: the steps before as their own call, then the push
   alone with that folder as `cwd`), never "take that out of the repo's config".
4. **find_tools "create branch commit push"** found `find_repos`, `propose` and the GitHub tools, and nothing said the rest is the
   shell's. Words are now answered with the one fact the no-hit answer already carried (`SHELLS`, a git branch, commit or push named in
   it); a tool's name is answered as before.

## Tests (red on the base, green now)
- `tests/test_shell_gate.py`: five new (exit code and output in the held call's answer, said once; a failed run not done with its tail;
  the 422 loop not done; no-folder runs in the agent's folder and says where; the moved line refused at the raise with `MOVED`, the press
  reading the same function). Two existing tests follow the new truth: a push from a repo whose config runs a program is refused at the
  raise (it asserted a card, then a refusal at the press); a card's kept result starts with its exit code.
- `tests/test_agent_toolbox.py`: one new (words for repo work carry where it is done; a name does not).
- Run: shell gate, bulk card, approve-carries-on, `tests/contract`, `test_contract_lock`, `test_core_simple_spec`, presspolicy, floor,
  every-card-kind, action-cards: 1,881 passed. 51 more files that touch the gate or card events: 2,267 passed, 2 failed in the parallel
  run and pass alone and on the base (`test_action_record`, `test_signin` - they share state across workers). Toolbox: 334 passed.
- Not run: the full suite, the website suite (no website file changed), the browser walks, a live CLI or model.

## Questions for the owner
1. **His card still reads "The press failed - ... Nothing of <it> was done"** over a command that ran and exited non-zero (it may have
   done half). The agent is now told the truth; the card's own sentence is yours to change. Say "ran and failed" there too?
2. A shell result no longer carries `performed` (it repeated the card's title); the card's line now reads "Approved <what>. said: exit 0
   in <folder>; it printed ...". Wording fine?
3. An un-walled agent's own shell call that waits at a card still runs in its own process at his press and hears its own output; only a
   line Taskuary runs as him is checked at the raise. A line with a clone, a cd and a push is refused there on a walled road only.
