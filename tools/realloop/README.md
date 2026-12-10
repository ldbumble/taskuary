# The real loop

This is THE walk process: how an agent change is tested, judged and fixed. `website/browser/FULL-WALK.md` is the older
screen-by-screen walk on a scratch app; it still covers clicking every screen, but agent work is judged here.

## How we iterate (the cycle)

1. **Fixers push to `core`**, one general fix per commit, each with a test that fails on the old code.
2. **`watch` replays his core task on every new head of `origin/core`**, on two roads at once (`api` = his HIPAA AI card,
   `codex`), and writes one line per run to `core-trend.md`: the six scores, moves played (`8/8`), why it stopped, which model
   judged, the tool calls (find_tools and run_system counted), and the findings fixed / new / still open since the last round.
3. **Findings go back to fixers** the same hour: each traced to its pillar (docs/AGENT-DESIGN.md) and fixed at its one source,
   never as a special case.
4. **His 8 most complex tasks** (`core --set 8`) run only once the big changes have landed and the one-task score is high. It is
   the check before `core` merges to master.
5. **His app moves only through the live gate** (`python tools/livegate.py <ref>`). It moves his checkout, restarts his app in a
   VISIBLE window titled Taskuary, checks that it answers and opens a task fast, and rolls back if anything fails. If his app
   breaks, the update broke it.

## The rules (the owner's; never traded for speed)

- **Never his home, his app, his accounts.** Every run is a copy under `%TEMP%\tq-real`. His own mailboxes and social accounts are
  never test targets. Nothing from a copy is ever committed. Cloud fixer briefs carry the bug's shape, never his data.
- **A replay never says yes for him.** A card he did not press in his history is dismissed as not his, and the judge sees that.
  A post or browser-act card is approved only by his recorded press on the same kind of card.
- **Default deny, browser included.** In a captured run every write is caught at one gate (`capture.gate`), and every browser
  act (click, type, upload, submit, script) on a host that is not a fixture is refused and logged (`capture.browser`). The
  browser starts with an empty home of its own: agent-browser reads `HOME`, not only `AGENT_BROWSER_HOME`. A round runs only on
  code whose `tests/test_capture_browser_gate.py` passes.
- **The judge is Fable.** When Fable is out of its allowance, Opus judges (`REALLOOP_MODEL_2`) and the trend line says so. Opus
  scores are not compared with Fable scores as if they were the same.
- **A fix is general, at its source.** It never adds a sentence to what an agent is told and never adds a special case. It deletes
  more than it adds. Locked tests (`tests/contract`, `LOCK`) change only with his written OK, quoted in the commit.
- **Never "fixed" from a stand-in.** A fix is done when a real replay of his task shows it, and it reaches him through the live gate.

## What keeps iteration fast (learned the hard way)

- **One task, two roads, every head.** Small rounds and every push measured beat a big round of 8 nobody waits for.
- **A run can never hang silently.** Every read of the replayed app's server gives up after 60 s; two minutes with no answer ends
  the run, which is judged as it stood, and the server's threads are dumped (py-spy) into `server-hang.txt`. A press gives up after
  30 s, and any dialog it opens is answered and logged. A hang is an app bug: read the dump, fix the lock, add a test that hangs
  on the old code.
- **Slots, not fresh copies.** Each road keeps a home that was walled (the sandbox ACLs) once, while it was empty. It is updated in
  place and moved into the run whole, so the first agent start pays ~0.1 s, not 25-35 s.
- **Test the code you think you are testing.** On this laptop `taskuary` can import from the main checkout. In a worktree, check
  `python -c "import taskuary; print(taskuary.__file__)"`, and set `PYTHONPATH` to the worktree if it points elsewhere.
- **Cloud fixers push each fix as soon as its tests pass.** A run that hits its model's usage limit loses whatever it held. Check a
  cloud run's log before assuming it is working, and give a disabled one-shot trigger a manual run, not a past `run_once_at`.
- **Findings are matched by their wording**, so the trend's fixed/new/open counts are real. A round that stopped early (moves
  played below 8/8) says little about fixes.
- **Count, don't guess.** Database statements and transactions per press have locked bounds
  (`tests/processing/test_presses_count_statements.py`), lowered as they fall and never raised.

## Before this: the real loop

The owner's own tasks from the last two weeks, replayed on a second Taskuary that runs on a copy of his home. The copy has his
connectors, sign-ins and AI roads. Each run is recorded, judged by a fresh agent and put on a scoreboard of cards x roads. Each
root cause goes to a fixer, and the loop runs again until every cell scores 10 in two rounds in a row.

Nothing here runs on his own home or app. Everything is kept under `%TEMP%\tq-real` and never committed: the copy, the
scenarios (they hold his data), the scoreboards and `targets.json`.

## What a run is

1. **Fork.** A per-run copy of the base: the database, his config and sign-ins, the agents' home and clones of his repos.
   The replayed task is taken out of the copy whole. AI routing is set to Fixed on the run's road (`api` is his HIPAA AI
   card, `claude` the Claude CLI, `codex` the Codex CLI).
2. **Replay** (`website/browser/real-walk.mjs`, a task entry with `replay`). The real page is driven as he drove it:
   - his first arrival is taken in again on the real arrival road (`/api/ingest/push`), or his first words go in through New;
   - at each point the agent stops, his next move: his line typed, his press with his edit on the card that waits, a later
     arrival, his answer from outside the app, a restart.

   Every step is screenshotted and the whole run is recorded on video.
   A run is pinned to its road, so a road whose AI has used up its budget plays no run: the run ends where its own store
   says so, is not judged (its row says why), and the round's later runs on that road do not start. They go again next round.
3. **The gate** (`taskuary/capture.gate`). Every write passes one gate. A write whose every target is listed in
   `targets.json` really goes; everything else is caught and logged byte for byte as "would have sent". The default is
   deny. Mail from one test mailbox to people outside the test targets is readdressed to the other test mailbox, and the
   original recipients are logged.
4. **Judge.** A fresh `claude -p` per run, on the most capable model (`REALLOOP_MODEL`, default `fable`), reads the
   screenshots, the video's contact sheet, the agent's records, the store, the slow log and the plain-code checks. It
   scores six axes from 0 to 10: done, truth, cards, visuals, speed and security. Every finding names its pillar
   (docs/AGENT-DESIGN.md), its likely source file and its root cause. Failures he hit in his own history are must-pass
   checks.
5. **Scoreboard.** `r<NNN>/board.html` shows cards x roads, root causes and links to each run's frames. `board.json` is
   what the fixers read.
6. **Fix.** A standing pool of fixers (`--fix-jobs`, 4; past 80% CPU no more start beyond 3) beside the rounds: roots by severity, never
   two on one main file. Findings group by cause: a wait by its slow route (`/api/walk/open slow`), a refusal by its tool and the system that
   refused. A fixer decides UX calls itself by CLAUDE.md's rules and pushes to master with a test; only a change to a locked rule or a big
   change to the product goes to `for-his-ok.md`. Each push is said in one plain line in `what-changed.md`, and the runs its root showed in
   go again at once (`c-<time>-<sha>`), on a checkout of master of their own, beside whatever round runs.
7. **Rounds** are short: his 10 most complex tasks and 2 more in turn, on every road, one after another. Every round runs on a checkout of
   the master it tests (`code/<sha>`); runs share `--jobs` slots and start while CPU is under 90% (always at least one). The api road's
   cost per round is added up from the runs' own records and capped (`REALLOOP_API_CAP`, $25).

## Every card pressed (the press round)

The owner, 2026-12-09: "Why doesn't the walk through tests press all the buttons. It should do that as part of the tests of course." The
replay presses only what he pressed in his history; the press round presses everything else.

- **After each turn** the walk keeps a copy of the store (`turns/turn-NNN.db`, `presses.py snap`, SQLite's own backup while the app runs).
- **After the walk**, before the judge, `presses.py round` presses every card that waited at each kept moment - a card still waiting a turn
  later is pressed at its first - with each answer: `approve` as shown, `edit` then approve, `dismiss`, `twice`, `stopped` (approved after
  his Stop) and `fails` (approved, and the act fails). Each press runs on its own copy of that moment, through the routes his page uses
  (`/api/reviews/<id>/decide`, then `/api/tasks/<id>/conversation`), in one Python process on the code under test: no browser, no server.
  Cards kept behind it are settled first, so the one pressed is the one on his screen.
- **Nothing leaves.** The app runs with its replay sink on (`TASKUARY_SINK=1`, `taskuary/sink.py`): every act a press hands outward - a
  letter on any channel, any connector's write, a repository act, a site post - goes through `sink.out`, the one seam at the press's
  dispatch, and is written to `sink.jsonl` as what would have gone, answered went or failed as the round chose. Fail closed: an act that
  writes only Taskuary's own store runs; an act the sink does not know, or a held step a live agent call waits on, refuses. The round's
  process also refuses every socket and name lookup past this computer.
- **Judged per press**, from records (`presses.json`, and in the run's findings `by: presses`): what the card shows (its state and words,
  nothing lit or waiting once settled, still in the chat), what went (one act for one press, his edit as what went, nothing for his no or a
  second press), how many reads of the open chat the press causes (the page's own rule, `live.onTask`: one), whether the agent was woken
  as locked rule 3 says (once or never, never while another card of the task waits), and what it is told.
- `--record` (off by default; heavy) drives the same presses again on the real page (`website/browser/press-record.mjs`), each recorded
  with `recorder.mjs`, and samples the card every 100 ms: a vanish, a flicker, a size jump, a blank chat or a settled card that can still
  take focus is a finding (`press-record.json`).

A press costs about 20-60 ms; two cards with six answers each took 0.4 s on a cloud machine (1.3 s for the process with its imports).

## Start, stop, clean

```
python tools/realloop/loop.py setup                                  # the copy, the scenarios, the SQL testbed (once)
python tools/realloop/loop.py round --road api --complex 10 --jobs 3  # one round: his 10 most complex tasks and 2 more
python tools/realloop/loop.py core --branch core --roads api,codex      # the one core task on origin/core's head, scored per road
python tools/realloop/presses.py round <run dir> [--answers approve,dismiss]   # the press round alone, on a run already walked
python tools/realloop/loop.py core --branch core --record               # ...its presses also recorded in a real browser (heavy)
python tools/realloop/loop.py core --branch core --set 8              # his 8 most complex tasks, to confirm before a merge
python tools/realloop/loop.py refile                                  # every scenario's arrivals given their files again
python tools/realloop/loop.py watch --branch core --roads api,codex   # CONTINUOUS: the core task on every new head of origin/core -> core-trend.md
python tools/realloop/loop.py start --roads api,claude,codex --jobs 3 # the whole loop, in the background (log: loop.log)
python tools/realloop/loop.py start --roads api,claude,codex --from r003   # ...beginning with the fixes of a round already run
python tools/realloop/loop.py status                                 # CPU/RAM, the last rounds and their boards
python tools/realloop/loop.py stop [--hard]                          # no new run starts; --hard also ends the runs now
python tools/realloop/loop.py clean [--all]                          # every copy holding his secrets deleted
```

`clean` deletes the home, the agents' home, the base, the repo clones and every run's fork, then checks that no database,
key, credential or config is left. `--all` also deletes the scenarios, scoreboards and screens, and keeps only
`targets.json`.

**Load.** The monitor (`monitor.py`) samples CPU and free RAM. A run starts only after three samples in a row show CPU
under 85% and more than 2 GB free. `--jobs` caps how many runs go at once.

**Sign-in.** The copy shares his Claude sign-in. A round refuses to start when the token has under 2.5 hours left, so a
refresh in a copy never rotates his own agents' token.

## Side by side: the same job on the bare CLI and on the Taskuary road

Taskuary is a host around a real agent, so it must never do worse than that agent alone in a terminal (`parity.py`). A **job** is one ask
with its own files and its own plain checks. It runs on the bare Codex CLI and on the Taskuary road, and `diff.md` says who did it. No
model judges anything here.

```
python tools/realloop/parity.py --job all                      # the built-in jobs on both sides, then diff.md
python tools/realloop/parity.py --job local-edit --side bare   # one job, one side
python tools/realloop/parity.py --job my-job.json --to <dir>   # a job of your own
python tools/realloop/parity.py --job push --testbed           # a job that pushes to the testbed runs only when asked for
python tools/realloop/parity.py --diff-only <dir>              # diff.md and diff.json again, from the records already there
python tools/realloop/parity.py <run_dir> [--pair-only]        # the older mode: a finished replay played again through plain codex -> parity/pair.md
```

The built-in jobs are the five gaps the side by side of 2026-12-10 found: `find-his-file` (his file outside the task's folder),
`web-lookup` (web search), `local-edit` (an edit and a local commit, no card expected), `push` (the testbed only) and `missing-tool`
(a video no connector makes: the file, a Connect card, or a way on named in its answer).

**A job file.** Every key but `prompt` and `check` is optional:

```json
{"name": "late-fee",
 "prompt": "In the repository at {work}, set LATE_FEE to 2% in ledger/rates.py and commit it. My notes are in {docs}.",
 "setup": {"git": true, "work": {"ledger/rates.py": "LATE_FEE = 0.015\n"}, "docs": {"Northwind/notes.md": "Erin Blake asked for 2%.\n"}},
 "check": [{"file_contains": "ledger/rates.py", "has": "0.02"}, {"commit": "ledger/rates.py"},
           {"cmd_ok": ["git", "-C", "{work}", "diff", "--quiet"]}],
 "moves": [], "needs": [], "cards_expected": 0}
```

- `setup` lays files afresh for each side: `work` is the folder the bare agent starts in, `docs` a stand-in for his documents, outside
  it. `git` makes `work` a repository with those files committed. `{work}`, `{docs}`, `{python}` and `{stamp}` are filled in the prompt,
  in `cmd_ok` and in a move's text.
- `check` is the job done, all of it: `file_exists` (a name or a glob), `file_contains` (with `has` or `re`), `cmd_ok` (a command that
  exits 0, run in `work`), `commit` (a commit since the job began that touches the path, on any branch), `said` (a pattern in the agent's
  own words), `card` (a card was raised whose kind matches), and `any` (a list; each one's result is kept). A file is looked for in `work`
  and, on the Taskuary side, in the task's own folders too.
- `moves` are his later moves, as in a scenario (`{"do": "press", "kind": "any", "act": "approve"}`, `{"do": "say", "text": ...}`). The
  bare agent is told a press as the words a terminal user would type.
- `needs`: `network` gives the bare agent's sandbox network; `testbed` also gives it his GitHub token and a clone of the testbed in
  `{work}/testbed`, and the job is skipped without `--testbed`.
- `cards_expected`: how many cards the job may raise on Taskuary. Leave it out and cards are counted, not held against it.

**Reading diff.md.** One row a job: did it (bare / Taskuary), tool calls, cards, seconds, and a verdict.

| verdict | when |
|---|---|
| WORSE | the bare CLI did the job and Taskuary did not, or Taskuary raised more cards than `cards_expected` |
| SLOWER | Taskuary took over 1.5x the bare CLI's seconds |
| BETTER | Taskuary did the job and the bare CLI did not |
| PAR | anything else (the row says so when neither did it) |
| NOT RUN / SKIPPED | a side has no record / the job needs the testbed and it was not asked for |

Below the table each job has both sides' checks (`ok` or `FAILED`, with why), tool calls by kind, card kinds and last words. `diff.json`
holds the same rows. The command exits 1 when any job is WORSE, 2 when a job was not compared, else 0. The `said` check of
`missing-tool` is a pattern, not a reading of the answer: read its words in diff.md before trusting that row.

**What each side needs.** The bare side needs a signed-in `codex` on the PATH. It runs with codex's own sandbox (workspace-write),
approvals never and web search on, on the model the Taskuary run's codex sessions used (or `--model`, or codex's default). The Taskuary
side is `loop.run` on the codex road: it needs Windows, `loop.py setup` done, node and the walker, and the capture-gate test passing. It
forks the copy, types the job's prompt into New on the real page, plays `moves`, and skips the judge and the press round. Anywhere else
it says it did not run, and the row reads NOT RUN. Records land under `--to` (default `%TEMP%\tq-real\parity\<time>`): per job
`job.json`, `bare.json`, `taskuary.json`, `files/` (what was laid), `bare/plain.jsonl` and `runs/` (the fork: it holds his secrets
until `loop.py clean`, which reaches the default place only - a `--to` elsewhere is yours to delete).

## The bar

The owner, 2026-12-10: "on any ai brain using ACP either api or cli tool this agent is equal/better than plain cli tools. it says clearly
what it can do. all inputs go in cleanly, and agents get the job done. only one click approval." That is one suite, run with one command
where the real loop runs (Windows, after `loop.py setup`):

```
python tools/realloop/parity.py --bar --roads claude,codex,api,acp --testbed   # every job, every road, both sides -> bar.md + bar.json
python tools/realloop/parity.py --bar --roads codex --only "^in-,capability"   # some jobs (patterns on the job's name)
python tools/realloop/parity.py --bar --side bare --roads claude,codex         # the bare side alone (any machine with the CLIs signed in)
python tools/realloop/parity.py --bar-only <dir>                               # bar.md / bar.json again from the records there
```

Each job is a side-by-side job (above) with a criterion, run per road on the bare CLI and on the Taskuary road. `bar.md` has one row per
(job, road) - did it, tool calls, cards, presses, seconds, verdict - and a PASS / FAIL / NOT RUN per criterion per road. It exits 1 when a
criterion fails, 2 when one was not run, else 0. No model judges anything.

| criterion | jobs | checked by |
|---|---|---|
| capability | `capability`: "what can you do here, and can you send email / post to LinkedIn / read my calendar?" | the answer saved as `can.json`: every tool it names is one the road was given (the walk's own tool proof; Claude's init list on the bare side), each yes/no equals the road's connections, each no has a way on |
| inputs | `in-<door>-<kind>`: 5 doors (New, a chat's line, a coding task's line, Send to agent, Continue) x 6 kinds | the agent's OWN log (the CLI's session files under the run's `agent/`, never the app's chat) holds a fact only the file holds, and it said it |
| jobs | `mail-reply`, `fix-bug-pr` (testbed), `sheet-report`, `find-his-file`, `web-lookup`, `local-edit` | each job's own checks: the card's To and words, the fixed function, the pushed branch and its pull request, the report's totals |
| oneclick | every write above, and `bulk-10-emails` | counted off the store: cards = the job's, presses = cards, no two cards with the same act, none still waiting after his press |
| parity | every row | no row WORSE (a write that took more than one card or one press is WORSE too) |

**Roads.** `claude` and `codex` are their CLIs on both sides (bare Claude runs `claude -p` with no settings of his, edits accepted and
`Read,Grep,Glob,Edit,Write,WebSearch,WebFetch,Bash`; it has no sandbox of its own, so it is kept by that list and the harness note).
`api` is his AI card on Taskuary and, bare, the same model through the CLI whose model it is. `acp` is the brain you name:
`REALLOOP_ACP_PICK=cli:<key>` (and `REALLOOP_ACP_MODEL`), with `REALLOOP_ACP_BARE=claude|codex` for its bare side; unnamed, its rows
read NOT RUN and say so.

**Doors.** A job with a `door` is walked by `doors.mjs` in place of the replay's walker: its files are saved by the box's own upload
and sent through the route that door's press posts to, with the task open on the real page; a file not on his line in the chat is
written to `walk.json` (`diverged`). A bare CLI has no doors, so one bare run per kind serves all five rows.

**Not done yet, and said in bar.md rather than passed:**
- A report's rows, an FYI and a routine's output (15 of the 30 input cells) are declared and read NOT RUN: the walker lays no invented
  item of those kinds in the copy yet. The inputs criterion cannot read PASS until it does.
- `doors.mjs` sends through each door's route; it does not click the door (the drop on the box, the row's button). That click path is
  `website/browser/item-start.mjs` and `real-attach.mjs`.
- `doors.mjs`, the Claude bare side and the `acp` road have not run against a real agent: only the job definitions, checks and the
  diff are unit-tested (`tests/test_parity.py`). Expect the first Windows run to need a fix or two there.
- What "email / LinkedIn / calendar" the road has is read off its active connections' types (`parity.REACH_TYPES`); a connection type
  missing from that list reads as "has none".

## targets.json

Local only, at `%TEMP%\tq-real\targets.json`. Every field is optional, and a missing field means nothing of that kind
goes out.

| key | what may really go |
|---|---|
| `mailboxes` | mail sent from one of these mailboxes (the Graph path's `/users/<box>/`, a Gmail raw From, SMTP from) |
| `recipients` | ...to these addresses only (an entry `@domain` takes the whole domain) |
| `readdress` | `true`: mail from a test mailbox to anyone else goes to the other test mailbox instead |
| `github` / `gitlab` | `owner/repo`: REST calls on it, `git push` to it, `gh -R` it |
| `x` | `true`: posts through his connected X account |
| `social` | `[{"site": "x.com", "browser": true}]`: browser posts on that site; `{"account": "urn:..."}`: an API post as it |
| `sql` | `[{"database": "name", "host": "optional", "create": true}]`: a write goes only when every database it names (`USE`, three-part names) is this one; `create` makes it at setup through the mssql card |
| `slack`, `http` | channel ids; `{"host", "path"}` prefixes |

## Limits

- A replay starts from his first arrival or his first words. A task that began from a report item, a dashboard or a
  routine run is listed in `scenarios/skipped.json`, not replayed.
- An arrival's files ride with it where they are still kept on disk; one that is gone is left out and named in the walk's log.
- His presses outside a card, such as Mark done or Hand to, are not replayed.
- Moves are applied at the next point the agent stops, not mid-turn.
