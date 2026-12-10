# fix-roads: a service he connected is connected on every road
Branch `fix-roads` on `origin/walk-1210`, 2026-12-10. The owner's ruling: one rule for every service - its sign-in stays outside the
wall, held by Taskuary, and is handed to the one call that needs it; reads simply work; every write is still his press.
`tests/contract`, the locked rules and what agents are told are untouched.

## The flaw
Three roads to one service, each with a different slice: connector tools (signed in, narrow), the shell in the wall (no sign-in:
`git clone` "could not read Username"), the browser pane (not signed in). Only a push and `gh`/`glab` were run as him from the wall.

## The git road (shellgate)
- `sign_in(store, tid, url)` - the one door: the connected GitHub/GitLab card the task may use that reaches the URL's host (its repo's
  own card first) -> one `http.https://<host>/.extraHeader` handed to that one git run in its env (GIT_CONFIG_*). Never a repo's
  config, a file, the command line or an answer. `hosts()` is read first: with no code host connected nothing more is asked.
- `walled`: a plain `git clone` / `fetch` / `ls-remote` of a connected host runs here as him with that sign-in, as a walled push
  already did - no card (a read). A push (free, pressed via `perform`/`as_him`, or the PR card's push in `landing._push_as_agent`)
  carries the same sign-in. Writes are judged exactly as before: a push to the default branch, a force, a delete is his card.
- `repochoice.fetch` (use_repo of a repository no folder holds) now uses `sign_in` + `his_git` instead of its own copy.
- `lone_push` became `lone_git(cmd, verbs)`; `LONE` names clone and fetch too.

## The database road (the gh road, made general)
- psql / mysql / sqlcmd are a connected database card's `cli` (connectorcatalog.json): the launcher hands the line to `host_run`,
  which runs it here with the card's fields in that one process's env (`PGPASSWORD`, `MYSQL_PWD`, `SQLCMDPASSWORD`; mysql's host/user
  in a Taskuary-owned `.my.cnf`, never the password). A provable read (`databases.kind`) runs; anything else is his card.

## Exactly what security changed
- Databases: a line naming its own host, conninfo, file or user never gets the card's password (it runs as his own client, judged as
  before). Through the connection only a provable read runs unpressed: an INSERT, UPDATE or GRANT is his card (rule 9). These clients now
  ask Taskuary first, so with the server down they fail closed.
- NEW: git run as him for a walled agent's clone/fetch/ls-remote of a connected host (before: only push). Guarded: only a line that is
  one plain git command with an allow-listed flag set (no `-c`, `--upload-pack`, `--template`, submodules); `protocol.file.allow=never`,
  `fetch.recurseSubmodules=false`, hooks off, `ext::` off; the clone's target and the folder must be in the agent's own reach
  (`_reach`: outside sandbox.denied() or in a writable back() part). A pull is never run as him (its merge would run the repo's own
  filters) - it is told to fetch here and merge in its own shell.
- TIGHTER: a repo whose own config sets any `http.*` or `remote.*.proxy` is never pushed or fetched as him (`_RUNS`): a proxy the agent
  stands up, or `sslVerify=false`, would otherwise receive his sign-in. A push from such a repo is now refused with the way on.
- A push run as him with a connected card for its host uses the card's token (`credential.helper` emptied for that run) rather than
  his own credential helper; with no card for the host it is as before.

## Not changed, and why
- The browser: no catalogue service lets an API token sign a browser session in (a GitHub token opens no github.com page; LinkedIn's
  and Reddit's OAuth tokens are API-only). The pane's road stays: a connected service is read through its tools, and a sign-in hand-off
  of one Taskuary reads itself is refused with that fact (locked rule 5, existing `card_first`).

## Tests
tests/test_shell_gate.py: walled clone/fetch of a connected private repo runs with no card and the header in its env only; a line that
does more, a running flag or a target in Taskuary's home runs nothing; a press's push carries the card's sign-in, never in the repo's
config; `http.proxy` / `http.sslVerify` in the repo's config refuses the fetch; a pull is told the way.
