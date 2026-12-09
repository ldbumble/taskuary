# The real loop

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

## Start, stop, clean

```
python tools/realloop/loop.py setup                                  # the copy, the scenarios, the SQL testbed (once)
python tools/realloop/loop.py round --road api --complex 10 --jobs 3  # one round: his 10 most complex tasks and 2 more
python tools/realloop/loop.py core --branch core --roads api,codex      # the one core task on origin/core's head, scored per road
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
