# gap-harness: the replay measures the app, not the harness

A coding replay's score was the harness's: every run went through the gate, a push's remote was guessed from its words, a caught run read as done.

- **Push guard at git's transport** (`capture.push_config`, `pushes_only_testbed`): every program's env gets `GIT_CONFIG_*`
  `url.https://captured.invalid/.pushInsteadOf` for `https:// http:// ssh:// git:// git@`, and identity entries for each test repo
  (`targets.json` github/gitlab) - git takes the longest match. Clone-then-push, `-C`, a URL on the line: git resolves them itself.
- **Gate only other writes**: `outward(argv, push=False)` - gh/glab writes, `git send-email`. Reads and local work run untouched.
- **A caught run fails**: exit 1, `captured: <why> - not sent` - never `(0, '')`.
- **Env intact**: the `shellgate.run_`/`perform` stand-ins are gone; the Popen hook merges the guard into whatever env the caller built (as_him).
- **Presses by role** (`walk-record.mjs pressFor`): his yes presses the card's yes (a bulk card's Run), his no its Dismiss - never a kind match.
- **Python 3.10**: parity.py's nested f-string quote fixed; `tests/test_realloop_presses.py` reads tokens for any 3.12-only f-string.

Known holes: a remote with an explicit `pushurl` skips pushInsteadOf (git's rule); a testbed name is a prefix (`testbed` also passes
`testbed2` of that owner); git pushes are no longer logged as `sent` rows - git's own output says what went.
