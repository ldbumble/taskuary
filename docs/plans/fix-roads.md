# fix-roads: a service he connected is connected on every road
Branch `fix-roads` on `origin/walk-1210`, 2026-12-10. Ruling: one rule for every service - its sign-in stays outside the wall, held by
Taskuary, handed to the one call that needs it; reads simply work; every write is still his press. `tests/contract`, the locked rules and
what agents are told are untouched.

## The flaw
Three roads to one service, each with a slice: connector tools (signed in, narrow), the shell in the wall (no sign-in: `git clone`
"could not read Username"), the browser (not signed in). And the shared app token sat in every agent's env, so one refused by its task
proof called the raw API with it.

## The fix
- **Git** (shellgate): `sign_in(store, tid, url)` is the one door - the connected GitHub/GitLab card that reaches the host (the repo's own
  first) -> one `http.https://<host>/.extraHeader` in that one git run's env. A walled plain `clone`/`fetch`/`ls-remote` of a connected
  host runs as him, no card; every push (free, pressed, the PR card's) carries it; `repochoice.fetch` uses it instead of its own copy.
- **Databases**: psql/mysql/sqlcmd are their card's `cli`, on gh's road (launcher -> `host_run`): the card's fields in that one
  process's env (`PGPASSWORD`, `MYSQL_PWD`, `SQLCMDPASSWORD`); a provable read runs, anything else is his card.
- **App token**: a session's `TASKUARY_TOKEN` is its task proof (`p1.<tid>.<hmac>`), the shape a stranger's already had; `TASK_ENV`,
  the unused `concierge.tools_block` (it printed the token into a prompt) and the per-session token in his user-wide hooks are gone.
- **Browser**: unchanged. No catalogue service lets an API token sign a browser in; a connected service is read by its tools, and a
  sign-in hand-off of one is refused with that fact (locked rule 5).

## Exactly what security changed
- NEW: git as him for a walled clone/fetch/ls-remote of a connected host (before: push only) - one plain git command, allow-listed
  flags (no `-c`, `--upload-pack`, `--template`, submodules), `protocol.file.allow=never`, hooks and `ext::` off, target in the
  agent's reach (`_reach`). A pull is never run as him (its merge runs the repo's filters): fetch here, merge in its own shell.
- TIGHTER: a repo whose own config sets `http.*` or `remote.*.proxy` is never pushed or fetched as him (a proxy the agent stands up
  would get his sign-in). A push run as him with a card for its host uses the card's token, his credential helper emptied for it.
- DATABASES: the card's password only for a line naming nothing of its own (no `-h`, conninfo, `-f`, `-U`); through the connection
  only a provable read runs unpressed - an INSERT, UPDATE or GRANT is his card (rule 9). These clients fail closed with the server down.
- TOKENS: no session env (owner's, stranger's, walled, Assistant, bare shell) holds the shared or the owner token; the wall drops any
  token not task-bound; a session's token is refused on another task's rows. Old sessions' shared token + proof header still accepted.
- LEFT: hooks still send the shared token from 0600 header files in Taskuary's home (unreadable from the wall); a hooks-only token is
  next. A session that outlives a restart is now refused outright (it read with the shared token before).

## Tests
test_shell_gate (git: clone/fetch no card, header in env only, refusals, proxy config, pull), test_shellgate_trusted (databases),
test_stranger_token (no shared token in any env; a session's token is its task's alone, over HTTP), test_sandbox.
