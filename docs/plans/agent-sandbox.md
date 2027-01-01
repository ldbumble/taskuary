# Plan: every agent runs walled in by the operating system

Status: built on the `agent-sandbox` branch, proven on GitHub's Windows and macOS runners (`.github/workflows/sandbox-proof.yml`). The plan
below is as it was put to the owner; where his answers changed it, this section wins.

**The owner's answers (2026-12-05).** (1) The wall is around his secrets and Taskuary's home only: an agent reads and writes his other
files as today, so there is no share press (phase 3 is not built, and not needed). (3) One extra sign-in for the agents' CLIs is OK. (4) His
MCP servers that need his own keys may break; the card names them. (5) On a Mac, Codex stays inside our wall with no sandbox of its own.

**The owner's answers (2026-12-06), which replace (2).** "i want everyone on sandbox and remove the option to work without it": no switch
turns the wall off, and no agent starts without it (`spawn.agent` is `sandbox.popen`). Until it is set up on Windows an agent's start waits,
queued, its why in one line with Set up on the AI CLI agents card, and goes on by itself once it is (`sandboxsetup.ready_again`). The
installer asks for the one admin yes at its end - the in-app press's own code, `Taskuary.exe -m taskuary.sandboxsetup`, run as him after the
swap, never on a quiet update, nothing asked where the wall is up. macOS needs no setup. Linux ("for now block linux" then) has
its wall since 2026-12-31, built with bubblewrap: a view made of every entry but the denied ones, so nothing covers a secret and nothing can come off, and a network of its own (slirp4netns, `sandbox_net`), so no socket of his that is no file can be reached, nor a local port of his but Taskuary's own and his AI's; what runs as he signs in is read only; a container that allows no user namespaces refuses an agent start in one line (`sandbox.NoWall`),
and mail, the rail and reports run on. A folder he says yes to once stays open to every agent
(`sandboxsetup.let_in`: an inherited ACE for the agents' user on Windows), listed under Settings -> Agent permissions with Remove.

**What was measured (phase 0, on the runners).** macOS: Seatbelt refuses a second profile under one that denies anything, so Codex's own
sandbox goes off inside ours (`sandbox.nests`); with the keychain's services denied its `security` command hangs, so it is refused at exec
and Claude keeps its sign-in as a file in its own config folder. Windows: a start as the agents' user costs ~0.2 s after the first; it
arrives in a job of the logon service's and only an empty job takes it (one job per agent, `spawn._OWN`); a desktop of its own keeps his
clipboard from it; a pseudoconsole cannot cross that start, so a pane's pty is made by a relay the agents' user runs (`ptyrelay`).

**Where it lives.** `sandbox.py` (the one policy, `walled_env`, `popen`), `sandbox_mac.py`, `sandbox_linux.py`, `sandbox_win.py`, `sandboxsetup.py` (Set up,
the settings copy, the held start, the card's line), `spawn.agent` (every agent start), `ptyrelay.py`.

**Goal.** A prompt-injected agent cannot read his secrets or Taskuary's data, and cannot write outside what it was given -
enforced by the OS, not by reading commands. The internet stays open. His own terminal CLIs are untouched. Taskuary, the
cards and every press keep running as him. The gates we have (presspolicy, shellgate, readgate) stay as they are: the wall
is the floor under them, not a replacement.

## Where agents start (checked in the code)

"One ACP spawn" is the main road, but not the only one. Every agent process starts at one of these:

| road | where |
|---|---|
| ACP: Claude, Codex, HIPAA AI (Codex + the relay) | `acp.py:104` (`ACPClient`), reached from `agents.py:1657` (`_acp_open`), `:1587` (spare started ahead), `:1628` (prime) |
| argv road (an ACP start that failed, one-shot CLIs) | `agents.py:2018` (`run_cli`) |
| kept argv conversations | `clipool.py:79` (`Live`) |
| interactive CLI panes | `terminal.py:231` (Windows ConPTY), `:251` (POSIX pty) |
| API-key road: Taskuary is the harness, runs the agent's shell commands | `apiagent.py:509` (`run_command`) |

The agent browser (`browserview.py:1485`) and `agent-browser` (`:1543`) are started by Taskuary for the agent: they stay as him.

**The change:** one new function, `spawn.agent(argv, task, **kw)`, in `spawn.py` beside `popen`; the five sites above call it
instead of `spawn.popen`/`bare`. It builds the wall for this OS from one list in a new `sandbox.py` and starts the child inside it.
Nothing else spawns an agent. The spare started ahead (`agents.py:1587`, `:1628`) starts in `config.home()` today: its cwd moves
to the agent home (below), since the home is walled off. It is kept by the one pool (`clipool.ahead`), for every adapter that
takes a session's environment with the session; walled as it started, it is asked what a start is asked (`sandbox.stands`: the wall
can be built now, his settings copied, a place made since walled) before it is handed its task, and one started behind an agents'
user since made again (`sandbox.stamp`) is closed, never handed out.

## What is protected (the agent cannot read or write)

- Taskuary's home `~/.taskuary` (`config.home()`): the store, `config.toml` with **his owner token**, launch keys, card keys,
  his mail and attachments, browser profiles - except the few parts named below.
- Every place on `floor._CREDS` (`.ssh`, `.aws`, `.azure`, `gh`/`gcloud`, `.git-credentials`, `.netrc`, `.npmrc`, `.pypirc`,
  `.docker`, `.kube`, his own `.claude`/`.codex` sign-ins and hooks) - the one list, reused, not copied.
- His keychain / Credential Manager, his browsers' profiles, his mail and messages apps.
- On macOS also: Apple Events (no `osascript` driving his apps), the pasteboard, the keychain's services.
- On Windows also: his desktop - the agent runs on its own hidden desktop (as the agent browser already can), so it cannot
  read his clipboard or type into his windows.
- His environment: the child gets `terminal.STRICT_ENV` plus Taskuary's own variables, never his whole environment (a
  `GITHUB_TOKEN` in it would otherwise ride along).
- **Every other file of his**, unless shared (open question 1).

## What the agent can still reach

- The whole internet.
- Localhost: Taskuary's MCP server and API with its **agent token** (`guard.AGENT_ENV`, scoped to its task - never the owner
  token), its agent browser over CDP (that browser's own sign-ins included - never his own Chrome), any local dev server. On Linux
  (`sandbox_linux._doors`) Taskuary's alone, and his AI or his proxy where it answers here: not the browser's port, not a dev server of his.
- Read+write: its task's folders (`~/.taskuary/scratch/...`), the code folders he lets agents use (`repochoice.folders`,
  their `.env` and `.git/config` included), its CLI's own state dirs, the agent home.
- Read-only: the CLI binaries and the adapter copies (`~/.taskuary/connectors`), `agent-tools/` (MCP configs, no secrets in
  them), `harness/` (a card's Codex home; its key is in the environment, the relay's).
- Its own CLI's sign-in (it needs it to talk to the model). That one credential an injected agent could still leak.
- On Windows, folders every account can read (a `C:\code` made at the drive root, another drive) - the readgate still
  holds reads there, as today.

## How each piece reaches the walled agent

- **Agent home.** One folder, `~/.taskuary-agent/`, outside the home so the deny on the home is one whole-folder rule. It holds
  `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `AGENT_BROWSER_HOME` (shared with Taskuary's own agent-browser calls - today each side
  would look in a different user's `~/.agent-browser`), and its temp.
- **Sign-ins.** The agent's Claude and Codex sign in **once, on their own**, through the CLI card's existing Sign in, run as the
  agent identity. Not a copy of his: both CLIs rotate refresh tokens, so two copies refreshing would log his terminal out.
  API-key and HIPAA AI roads already hand their key in the environment and need nothing.
- **His settings, skills, MCP servers.** Copied one way into the agent home at start when they changed: Claude's
  `settings.json`, `CLAUDE.md`, `skills/`, `agents/`, `commands/`, user-scope `mcpServers`; Codex's `config.toml` (minus its
  `[windows] sandbox = "elevated"`), `AGENTS.md`, skills. His originals are never written. Where his settings turn on
  Claude's own sandbox, the copy turns it off on macOS (Seatbelt does not nest).
- **Git push.** The agent's git has no credentials of his. Pushes, PRs and comments go through Taskuary's git tools
  (`agenttools.GIT_HOW`: push_direct, open_pr...), which run as him under presspolicy exactly as today. A raw `git push` that
  meets the wall is answered with that fact and the tool to use, the way `sandbox_fact` answers Codex's sandbox today.
- **Taskuary's MCP / API.** Unchanged: URL and agent token in the environment (`agenttools.py:2331`, `:2378`). The in-agent
  `taskuary` command must work from the environment alone, never reading the home. `spawn.ours()`/`tie()` must use the handle
  kept at launch: on Windows his account cannot open the agent user's processes by pid, and Stop ends it through the job.

## The two walls

- **macOS: Seatbelt.** `sandbox-exec -f <profile>` wraps the argv. Profile: allow by default; deny `file-read*`/`file-write*` on
  his home; allow back the agent home, the task's folders, the code folders, the read-only list; deny writes everywhere else
  but temp; deny `appleevent-send` and the pasteboard/keychain mach services; network open. One profile for every agent (the
  spare is started before its task is known), so agents can see each other's scratch - the readgate still holds that.
- **Windows: a low-privilege local user** `tq-agent-<his user name>`, made once at install (the one admin prompt: create the
  user, hide it from the sign-in screen). Its password is random, made by Taskuary, kept DPAPI-encrypted under his account -
  never his password. Launch: `CreateProcessWithLogonW` (with profile, pipes for stdio, its own desktop), then into the job
  `spawn._job()` already keeps. Windows already denies it his profile; Taskuary adds ACL grants (agent home, scratch,
  agent-tools, harness, connectors read-only, code folders). Rejected: a scheduled task or service (needs his password or a
  service install); an AppContainer (blocks localhost, breaks node/git).
- **Codex's own sandbox.** Windows: under the agent user it uses MXC (`harness.windows_sandbox` already picks it for a home with
  no elevated setup) - no clash. macOS: Codex starts Seatbelt itself and Seatbelt cannot nest - measured first (phase 0); if
  refused, Codex's sandbox goes off inside ours (open question 5).

## Sharing a folder outside the task: the one new press

No new card. A read or write outside the shared set already has its card: readgate's held read and presspolicy's write rows. Its
Approve keeps his yes for that folder for every agent from then on (`sandboxsetup.let_in`) and opens the wall for it: on Windows an
inherited ACE for the agents' user, read+execute or Modify as the card said; Seatbelt allows what it does not deny. Settings -> Agent
permissions lists each such folder; Remove takes the ACE off and forgets the yes. A folder inside the denied set is never opened: its yes
is refused with that fact. Not built yet: where the agent met the wall with no gate in between (a script, a Codex command), the OS's
denial is not yet answered with that card.

## When the wall cannot be built

Never run unrestricted (the owner, 2026-12-06). A wall that is not set up or cannot be built holds the start: the task says why in one
line, the start is queued and never let go by the clock, and Set up is on the CLI card; his press (or the installer's) builds it and every
start that waited goes on. On Linux what holds it is bubblewrap or slirp4netns not being there, or a system that lets it build
nothing: the line says the command, and Set up looks again. A container that allows no user namespaces refuses the start.

## What breaks

- His MCP servers that read his own secrets (a server using `~/.aws`) fail inside; listed on the card (question 4).
- `gh`, cloud CLIs, `sqlcmd -E` and anything signed in as him from the shell - the connectors and Taskuary's tools serve those.
- Reads of his Documents/Downloads without a share, if question 1 goes allow-list.
- A big folder shared on Windows takes seconds (the ACL walks the tree).
- Windows panes: ConPTY cannot be handed to a process started as another user directly - phase 4.

## Tests (behaviour, real OS, no model)

Per platform, in CI on that OS (`ci.yml` already runs `windows-latest`, and `macos-latest` on releases): start a stand-in agent
(a tiny script) through `spawn.agent` for a task, and assert it **cannot** read a file in a test `TASKUARY_HOME`'s store, a
fake `~/.ssh/id_ed25519`, or the owner token; **can** write and read back in its task folder; **can** reach a localhost port
and the internet; and after the share press **can** read the shared folder. Windows CI runs as admin, so it can make the user.

## Phases, smallest first

| # | what | size |
|---|---|---|
| 0 | Measure on a real Mac and PC: Codex Seatbelt nested; Claude's sign-in with the keychain denied; `CreateProcessWithLogonW` from Taskuary.exe with pipes and a job; ConPTY as another user | S, 1 day |
| 1 | macOS: `sandbox.py` profile from `floor._CREDS` + home allow-list; `spawn.agent` on the ACP road; agent home + settings copy; sign-in once; the test | M |
| 2 | Windows: install step (user, DPAPI password); `CreateProcessWithLogonW` child in the job; ACL grants; `ours`/`end` by handle; `AGENT_BROWSER_HOME`; the test | M-L |
| 3 | The share: the held read card's Approve opens the wall (ACL / restart+resume); the denial answered as a fact | S |
| 4 | The other roads: argv, clipool, `apiagent.run_command`; panes (Windows pane via a relay started as the agent user) | M |
| 5 | Fail closed once both walls are proven (question 2) | S |

## Questions for the owner

1. Should an agent read only what it is given (its task, his code folders, and each other folder by one press), or
   everything except secrets as today? I recommend only what it is given: a secret list is never complete, and on Windows
   it is what a separate user gives for free.
2. If the wall cannot be built, should the agent not start (with Set up on the card), rather than run unprotected?
3. The agents' Claude and Codex sign in once on their own, separate from his terminal's sign-in. Is that one extra sign-in OK?
4. His own MCP servers that need his own keys will stop working inside the wall. OK to let those break (shown on the card)?
5. On a Mac, if Codex's own sandbox cannot run inside ours, its commands would run without asking him (a destructive git
   command in a shared repo no longer gets a card; nothing outside the wall is reachable). Accept that, or keep Codex on a
   Mac outside the wall until it can?
