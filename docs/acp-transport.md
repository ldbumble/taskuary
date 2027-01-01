# ACP everywhere a CLI runs; argv as the fallback

*Design 2026-09-15 (one slice: the general agent's tool runs on native-ACP CLIs). Step 1 of 3, 2026-11-06: every
headless CLI run of the general agent, Claude Code and Codex included, through their adapters. Implemented in
`taskuary/acp.py`, `taskuary/acpgate.py` and `agents.run_acp`; Qwen compatibility is recorded in
[Qwen Code setup](qwen-code.md#compatibility-evidence). Step 2, the same day: coding sessions on claude and codex
(`taskuary/acpcoding.py`).*

Taskuary drives every AI CLI by writing argv and reading stdout. `clis.py` is that dialect,
hand-maintained: claude takes `-p`, codex takes `exec`, devin spells its approval bypass as a
`--permission-mode`, muse emits a JSON event schema nothing here parses. The session story is worse
than the launch story — gemini and cursor "keep their sessions in files and hand out no id", so
`sessionfiles.SOURCES` hashes a project root and reads `~/.gemini/tmp/<sha256>/chats` to learn what
conversation we just had.

The [Agent Client Protocol](https://agentclientprotocol.com) is the same idea LSP had: agents
implement one protocol, clients speak it, and the N×M integrations collapse. JSON-RPC over the
subprocess's stdin/stdout, newline-delimited.

The owner's reasons for moving every CLI onto it (2026-11-06):

- **control**: every tool call and every permission is a typed request we can see, and refuse. On the
  argv road a headless run carries the CLI's bypass flag, and the only fences are the ones the CLI enforces
  for us; Codex has none that can refuse a call at all.
- **one shape** for general and coding agents.
- **remote chat** (WhatsApp, Slack, Teams): a typed stream of steps and questions is what a chat can carry.

## The three steps

| Step | What | State |
|---|---|---|
| 1 | Every headless CLI run of the general agent over ACP: claude and codex through their adapters, Taskuary's own rules answering every permission, the same steps on screen | **built** |
| 2 | Coding sessions on claude and codex over ACP, drawn as the one coding chat; their only road | **built** — see below |
| 3 | What the rules hold put to the owner as buttons, in the chat and on a bound channel (`permissions.py`) | **built** |

API brains stay direct: an API connector is already a typed stream.

## Where it applies

| | Transport | Why |
|---|---|---|
| General agent, CLI run with hands (`make_cli_llm` with `cli_tools` or a `cwd`) | **ACP**, argv as the fallback | every tool call typed, answered by our rules; the session id returned, not scraped |
| General agent, plain chat on an API connector | API, unchanged | "dramatically quicker than launching a coding CLI" |
| Coding sessions on claude and codex | **ACP** (`acpcoding.py`), the only road | step 2: one chat, every call typed and answered by our rules |
| Any other coding CLI, and a stranger's coding task on a CLI with no reviewer | native CLI in a pty | not checked over ACP / its read-only floor is the command line's |
| Triage, the drafter, quick look-ups (`no_hands`) | argv, unchanged | one classification with every tool off; there is nothing to permit |
| A stranger's task in its CLI's reviewer mode (`origin.launch_mode` `auto`: claude) | **ACP**, the session in the adapter's `reviewer` mode | the same floor, enforced at `gate._floor` (below) |
| A stranger's task read-only (`origin.launch_mode` `look`: codex, every CLI with no reviewer) | argv, unchanged | its floor is the CLI's own read-only sandbox, or no tools at all - no ACP mode carries it |

There is no switch. An agent's work on claude or codex is asked for step by step before it runs, always: a CLI in a
terminal only reports what it did after it did it. A home that saved the old `acp_cli` setting keeps the row; nothing reads it.

**No fallback.** A run whose agent does not get as far as a session — the adapter will not start, it fails
`initialize`, or `session/new` errors for any reason but a sign-in — raises `ACPStartError`; nothing of the turn
ran. It is tried once more; then the run says it did not start, and nothing ran. A run with hands never goes to the argv road:
there its steps would run outside the permission request. A sign-in error is said as a sign-in. An error *mid-turn* is said as
it is: the turn may have done part of its work.

## Which CLIs, and how each starts

| CLI | ACP | How it starts | Taskuary's tools |
|---|---|---|---|
| gemini | native | `gemini --acp` (GEMINI_CLI_TRUST_WORKSPACE=true) | session/new `mcpServers` |
| qwen | native | `qwen --acp` | session/new `mcpServers` |
| cursor | native | `cursor-agent acp` | session/new `mcpServers` (not installed here: unverified) |
| copilot | native | `copilot --acp` | session/new `mcpServers` |
| opencode | native | `opencode acp` - his own and an AI card's (its config by OPENCODE_CONFIG) | session/new `mcpServers` |
| devin | native | `devin acp` | its folder's own `.devin/mcp_config.local.json` (`mcp_file`): 3000.10.21 starts no server session/new hands it |
| kimi | native | `kimi acp` | session/new `mcpServers` (its published reference; not installed here: unverified) |
| grok | native | `grok agent --no-leader stdio` - it asks only where its own settings say so, so its agents start on `ask` rules in a home of their own (`home_files`) with `yoloMode: false` (`acp_meta`) | session/new `mcpServers`, called through its `use_tool` (acp.plain_call) |
| claude | **adapter** | `@agentclientprotocol/claude-agent-acp@0.101.0` driving the owner's `claude` binary | session/new `mcpServers` |
| codex | **adapter** | `@agentclientprotocol/codex-acp@2.5.0` driving the owner's `codex` binary | CODEX_CONFIG `mcp_servers.taskuary.*` (a held call needs its tool_timeout_sec) |
| muse | argv only | — | none - marker lines (`muse acp` exists; neither its mcpServers nor a per-session file is documented) |

Every ACP session is handed Taskuary's server by one function, `agenttools.acp_servers`, from the one place that opens a
session, `agents._acp_open`; what differs per CLI is data in its `clis.KNOWN` row (`acp`, `acp_env`, `acp_model_arg`,
`mcp_file`) or its adapter row (`own_mcp`). A CLI that starts none of the servers session/new hands it names the file of
its own it reads them from (`mcp_file`, under the session's folder): `agenttools.own_file` puts Taskuary's entry there as
the session opens - every value a `${VAR}` the CLI expands from the session's environment, so no token is written - and
puts the file back as it was when the session closes.

The adapters live in `clis.ADAPTERS`, not in `clis.KNOWN`'s rows, so a pinned version never lands in a saved
connection. Each row names the package (**pinned**: an adapter is a protocol translator, and a new release is a new
set of update shapes to check), the binary on PATH a global install provides, the environment variable that points
it at the owner's own CLI, and the session mode that makes it ask.

**The @zed-industries packages are renamed.** `@zed-industries/claude-code-acp` (0.16.2) and
`@zed-industries/codex-acp` (0.16.0) are both marked deprecated on npm in favour of the `@agentclientprotocol`
ones, and the old claude adapter (Agent SDK 0.2.44) failed `session/new` with "Internal error" against Claude
Code 2.1.318. The old codex adapter still started.

**Starting.** With the adapter installed globally (`npm i -g @agentclientprotocol/claude-agent-acp
@agentclientprotocol/codex-acp`) its own command is used; otherwise `npx -y <pkg>@<version>`. Measured on the owner's
Windows machine, three warm starts each, to a session ready for a prompt:

| | npx (cached) | the package run by node directly |
|---|---|---|
| claude-agent-acp | 5.0–6.0 s (median 5.3) | 2.7–3.3 s (median 3.2) |
| codex-acp | 2.9–4.5 s (median 3.4) | 1.0–1.1 s (median 1.1) |

npx costs about 2.3 s per start. A first-ever start also downloads the package (14.5 s for claude's). A kept
conversation pays the start once (below), and `warm_cli` pays it before the first turn.

**Signing in: nothing new.** The claude adapter runs the Claude Agent SDK, which runs the CLI named by
`CLAUDE_CODE_EXECUTABLE` — set to the owner's resolved `claude` — with its own login, settings and hooks (the SDK
loads `user`, `project` and `local` setting sources). The codex adapter starts `codex app-server` from `CODEX_PATH`,
set to the owner's `codex`, which reads `~/.codex/auth.json`. Both answered with the owner's existing subscription
sign-in (`_auth/status_update` names the plan) and advertise API-key methods only as alternatives. Neither needed an
API key. Node: the claude adapter declares `node >= 22`; it ran on the machine's Node 20.10.

## What each adapter supports

| | claude-agent-acp 0.101.0 | codex-acp 2.5.0 |
|---|---|---|
| model | config option `model` (category `model`): `opus`, `sonnet`, `haiku`, `fable`, `default` and full ids | config option `model`: `gpt-6.1-sol`, `gpt-6-astra`, … |
| effort | config option `effort` (category `thought_level`): low … max | config option `reasoning_effort` (`thought_level`): low … ultra |
| mode | `default`, `acceptEdits`, `plan`, `auto`, `bypassPermissions` | `read-only`, `workspace-write`, `agent`, `agent-full-access` |
| resume | `session/resume` (no replay) and `session/load` | `session/resume` and `session/load` |
| other | fork, list, close, delete; `_meta.claudeCode.options` takes Agent SDK options | fork, list, close, delete; `CODEX_CONFIG` takes session config |

Model and effort are set with `session/set_config_option`, found by **category**, so either spelling works. Our model
id is matched to the agent's own spelling quietly (`agents.offered_model`): the same id, else it without a date or `[1m]`
suffix, else Claude's family alias (`claude-opus-5-5` → `opus`), else the offered id that begins ours or that ours
begins (Codex). An effort goes to the nearest one offered (`offered_effort`). Either is a debug line, never a step in the
owner's chat; only a model the agent has nothing near is said, in plain words ("claude-opus-5-5 is not available on this
claude sign-in, so this ran on sonnet"), and it is never sent to fail the session. A native CLI keeps its `--model` flag.

**What a turn used.** Both adapters answer `session/prompt` with the turn's own `usage` — `inputTokens` (the cache left
out, as Anthropic counts), `cachedReadTokens`, `cachedWriteTokens`, `outputTokens` — and name its model in
`_meta.quota.model_usage`; codex-acp's `usage` is null when Codex reported none. Their `usage_update` notifications are
the context window's fill, not a count. `aiusage.acp_turn` reads the answer (`ACPClient.last_turn`) and, when it carries
no count, the CLI's own log by the session id (the CLI's own id) from the turn's start (`sessionrecord.cli_usage`). A
general turn notes it into the call's meter, so it lands on its route row as the argv road's does; a coding session's
turns are added onto its session's row (`aiusage.coding_turn`).

Resume prefers `session/resume`, which continues the conversation without replaying it. `session/load` replays the
whole thread as `session/update`s first, so its updates are muted; traced, they read as this turn's work. The ids are
the CLI's own (Claude session ids, Codex thread ids), so a conversation started on argv resumes over ACP and back.

**The mode is what makes it ask.** Claude's `default` asks for every tool the owner's own settings do not already
allow; measured, Read, Glob, Grep, Bash, PowerShell, Edit, WebFetch and WebSearch each asked. Codex's
`workspace-write` runs commands in Codex's sandbox without asking, and blocks and then asks for whatever needs the
network or a folder outside the workspace; `agent-full-access` would ask for nothing. A folder named by its 8.3 short
name made Codex's Windows sandbox deny even `Get-ChildItem`, so the folder is passed by its long name.

**Why Codex is not run as Claude is - no sandbox, every command asked.** codex-acp 2.5.0 has four modes and no other
(`dist/index.js`, `_AgentMode`): `read-only` and `workspace-write` (approval `on-request`, Codex's sandbox), `agent`
(the same sandbox, Codex's own reviewer answering instead of the client) and `agent-full-access` (no sandbox, approval
`never`). The adapter sends the mode's approval policy and sandbox policy with every turn, so an `approval_policy` or
`sandbox_mode` in `CODEX_CONFIG` is overridden: "ask for every command, no sandbox" cannot be asked of it. Without the
sandbox nothing reaches `acpgate`, and a send or a push would run unheld - so Codex stays in `workspace-write`.

**What the sandbox costs, and the road round it.** A Chrome launched from inside Codex's sandbox dies ("Auto-launch
failed: CDP response channel closed", measured on Windows 2026-11-14), so the agent's own `agent-browser open` never
opens a page there. Claude's shell hook launches Taskuary's browser from the server at the agent's first navigate
(`browserview.on_demand`); a CLI with no such hook asks for the same launch with `taskuary --browser <url>`
(`browserview.ask_open`), then drives the browser that is up with `agent-browser`. Nothing is launched on a turn that
never asks.

## What the argv carried, over ACP

`make_cli_llm` builds Taskuary's tools and the owner's send filter into argv. The adapters take them another way
(`agents.claude_acp_options`, `agents.codex_acp_config`):

| argv | claude adapter | codex adapter |
|---|---|---|
| Taskuary's MCP server | `--mcp-config <file>` passed through as Claude's own flag (SDK `extraArgs`), so the CLI expands `${TASKUARY_TOKEN}` from its environment — no token written (verified: listed by the adapter's `/mcp`) | `-c mcp_servers.taskuary.*` as the same dotted keys in `CODEX_CONFIG`; headers still named by env var (verified: a server given this way is listed by codex-acp's `/mcp`) |
| the owner's send tools left out | `--disallowedTools` → `disallowedTools` | `-c mcp_servers.<s>.disabled_tools=[…]` → `CODEX_CONFIG` |
| the agent's instructions | `--append-system-prompt-file` → `systemPrompt: {preset: claude_code, append}` | in the prompt, as on argv |
| the browser hold | `--settings` → `settings` | — |
| bypass, print mode, output format, model, resume | the protocol's own: dropped | the protocol's own: dropped |

## Permissions: Taskuary's rules answer

`session/request_permission` goes to `acpgate.answerer`, on the pump thread (an unanswered request is a hang):

- **Taskuary's own tools** (the `taskuary` MCP server) are allowed: none of them sends; a propose tool lights a button.
- **Any other MCP tool** runs only when the send filter judged it not to send (`sendfilter.verdicts`, the verdicts that
  build `--disallowedTools` and `disabled_tools`). One it has not judged, or a server it does not know, is refused:
  fail closed, as the send filter is.
- **A shell step that goes out or deletes outside the agent's folder** is held through `shellgate.check`, onto the task
  as a proposal for the owner's Approve.
- **A command Codex asks to run outside its sandbox** is judged as any other command is (presspolicy): a build, a
  script or a fetch runs; what destroys, ships or speaks for him is held as the same card.
- **Everything else** — reads, edits in its folder, searches, a page fetched — is allowed, as the bypass allowed it.
- The answer is always **allow once**, never "allow always": "don't ask again for commands that start with git" would
  stop the next call reaching us. A rule that raises refuses.
- A no is **the step's answer, never the turn's end**. It is the reject that lets the turn go on (codex-acp's "No,
  continue without running it", claude-agent-acp's `reject`), and its words reach the agent mid-turn. Where an
  adapter's only reject cancels the turn (codex-acp's `cancel`: a file change, a command asked outside its sandbox),
  the no - his own, Taskuary's, or his press that did the act - rides on the answer (`acp.SAID`). The same session then
  goes on from those words (`acp.prompt`) for as long as the agent does something it had not done. Only his Stop ends it.

Each answer is a `permission` event in the run trace (`{tool_call_id, answer, why}`) and a log line. The step a held
call ends as reads **held for the owner**, not "failed": the tracer shows Taskuary's words for a call it did not
allow, not the adapter's "the user refused". What the rules hold goes to the owner's buttons (step 3, `permissions.ask`) with
Developer mode on; with it off, the Approve card.

## What the owner sees

`agents.ACPSteps` turns `session/update` into the trace events the argv road emits (`tool_call`, `tool_result`,
`progress` text and thinking, `live`), so `website/src/agentSteps.js` draws the same steps whichever road a run took.
`tests/test_agent_steps_backends.py` records one invented turn as each backend speaks it — claude's stream-json,
codex's JSONL, opencode, gemini over ACP, and **both adapters in their measured shapes** — and
`website/test/agentSteps.test.mjs` asserts all six render to the same plain steps.

**A helper is a session of its own** (2026-12-29). Taskuary says it can take subagent sessions (`clientCapabilities.subagents`,
in the protocol since November 2026), so an agent that hands work to helpers tells when each one starts, waits, stops and starts
again, and what it does meanwhile. Before, Codex's adapter kept a helper's work to itself, and Claude's ended the call that
started a background helper as the helper began, so its row read done while it worked. `taskuary/acphelpers.py` is the one place
that reads a helper's session. It says it in the shape every road already draws: the call that started the helper, and the
helper's calls naming it. A helper's words are its report, never the lead agent's answer, and its mode and plan never change the
lead's. The chat's rows keep when a call began and ended (`at`, `end`), so the page draws what ran side by side as one run, and
how long each part took, the same at work, afterwards and after a reload (`agentSteps.beside`).

An update is not a step:

- **Claude's adapter announces a call with no input** and a generic title ("Read File", "Terminal"), then streams the
  input key by key in `tool_call_update`s. Traced at once that read "Read a file" with no file, then the same call
  again. A call is held until its input **settles** — a permission asked for it, a status that says it runs or ran, or
  the next thing the agent does — and traced once, by the tool's own name (`Read`, `Bash`, `mcp__taskuary__my_task`)
  with its whole input, exactly as stream-json names it.
- **Codex's adapter** announces a command running with its input and streams its output as terminal deltas (collected
  as the step's result); announces a web search with an empty query and fills it at the end (`openPage` is a page
  read, `search` a web search); and asks for a file read with its own kind and the command wrapped in a shell. The ask
  only fills gaps.
- Words and thoughts arrive a token at a time and are traced as whole paragraphs. **The answer is what it said after
  its last tool call**, as claude's `result` and codex's last message are on argv; its earlier words are steps.
- At the end of the turn every open call ends — done at a normal end, not done at any other — so no step spins.
- Every ACP kind reads in plain words (`tests/fixtures/agent_steps/kinds_acp.json`): read "Read store.py", edit "Edited
  budget.py", delete "Deleted notes.txt", move "Moved README.md to docs/", search "Searched files for 'approvedTotal'"
  or "Searched the web for '…'", execute by what the command did, the command behind its row ("Checked which files changed"), think by its title, fetch "Read
  docs.northwind.example/budget/review" (never the query string), another server's tool by what it did there ("Looked up the pull request in GitHub").
  A title an adapter made of its tool and what the tool was handed (`grep -n "round" src`, "Searching for: sales tax", a bare `read`) is taken apart by
  its shape (`website/src/callTitles.js`) and said the same way for every agent. A title in the agent's own words is kept, in the tense of the step:
  "Checking CI run status", "Checked CI run status", "Tried to check CI run status". A shell `rm`, `mv`,
  `Rename-Item` or `Add-Content` now reads as what it did on every road. Claude's `ToolSearch` — loading a tool it has
  not loaded yet — is plumbing, not a step.

## A kept conversation

A general agent's task and the Assistant keep their conversation open between turns (`keep_alive`); on argv that is
one claude process in `clipool`. Over ACP it is one connection: `acp.Conversation` in the same pool, so the idle clock,
`MAX_LIVE`, New chat (`clipool.close`) and shutdown close it like a process. A different launch (command, folder,
environment's names, options, mode) or another conversation's id opens a new one; a turn that fails part-way drops it
and is never sent again on it. `warm_cli` opens it before the first turn.

## Live check, 2026-11-06

One general-agent turn through each adapter on the real road (`make_cli_llm` → `run_cli` → `run_acp`), in a temp
`TASKUARY_HOME`, asked "List the files in this folder and say how many there are" over three files:

| | session ready | first token | done | steps |
|---|---|---|---|---|
| claude (warm) | 3.6 s | 8.0 s | 8.7 s | Glob `*` (permission: allowed) → "There are 3 files" |
| claude (first start) | 21.2 s | 25.9 s | 26.6 s | the same |
| codex | 3.5 s | 8.3 s | 18.3 s | one PowerShell `Get-ChildItem`, sandboxed, no ask → "There are 3 files" |

## Step 2: coding sessions over ACP

*Built 2026-11-06 (`taskuary/acpcoding.py`).* A coding task on **claude or codex** opens as one ACP connection
in the task's checkout instead of the CLI's TUI in a pty. `terminal.open_session` decides (`acpcoding.wanted`: a task's session, the
owner's own - `origin.launch_mode` `full` - a CLI with an adapter) and everything it already builds is the launch:

- **the argv, carried over**: the pane's flags after the binary - Taskuary's MCP server, `--disallowedTools`, the theme/hooks
  `--settings` file for claude; the `-c` keys for codex - go through `agents.acp_launch` exactly as a general run's do. The model and
  effort the router chose (`brainroute.for_session`) are session options (`_acp_gears`), so `--model`/`--effort`/`-m` are dropped.
- **the seed** `seed_text` built for the pane - the ask, the mail, the repo, the coding profile's rules - is the first `session/prompt`,
  recorded as a `user_message_chunk` with `_meta.taskuary = 'brief'`. A quiet resume sends nothing: the agent is back at its prompt.
- **resume** is the agent's own conversation by its own id (`session/resume`, else `session/load`), so a conversation a pty held
  continues over ACP, and back. Each session keeps its own updates, so a resumed one never stands in for the turns before it.
- **the start is not the request's**: `open_session` returns at once and the connection opens on the session's own thread.

**What the owner sees.** Every `session/update` goes to `codingchat.record_update` (stamped `_at` as it arrives), and the coding chat
draws it with the log road's own rows (`codingChat.stepsFromAcp`): words, the work folded into "N steps", each edit its own
"Edited ledger.py (+1 −0)" row opening on its numbered diff, the plan as one checklist (the turn's newest). The box sends a prompt; one
written while a turn runs goes **into that turn** where the adapter advertised mid-turn input at `initialize` (`_meta.steering.supported`,
both claude-agent-acp 0.101.0 and codex-acp 2.5.0): a `_session/steering` request with `idleBehavior: promptRequired`, so an idle
session takes nothing and the words become the next `session/prompt`. Where it is not advertised, or the turn ended meanwhile, it waits
and goes in, with anything else that waited, as **one** prompt when the turn ends - the waiting room's notes too, drawn as the owner's
own lines with Taskuary's framing as its brief. **Stop** (a ✕ while a turn runs,
`POST /api/tasks/<id>/agent/cancel`) is `session/cancel`: the turn ends, the session stays. A permission is acpgate's: the rules
answer first, what they hold is the owner's Allow/Reject card in the chat and on a bound channel (`permissions.ask`).

**The Terminal toggle** shows the session's commands and their output: `$ git status`, then what it printed - streamed for Codex
(`_meta.terminal_output_delta`), the call's own result for Claude (its fenced block unwrapped) - with the agent's words between them.
`codingchat.live_of` says `terminal: false` until a command has printed, and the toggle is not offered: never a blank pane. Typing
into it and Enter is a prompt; ^C is Stop.

**One registry entry, the pty's shape.** `ACPCoding` sits in `terminal.SESSIONS` with a `Term`'s fields and methods, so what reads a
coding session reads it unchanged:

| Reader | What it reads | Over ACP |
|---|---|---|
| Board, Wall, task page (`terminal.listing`, `for_task`, `info`) | sid, cli, phase, waiting, files, the witness's card | `transport: 'acp'`; phase is the turn (working while one runs); its card from the calls (tool, files, plan, last words) |
| blackboard, peers, `briefing`, `note_peers` | `t.files()`, `t.cwd`, `t.argv` | git's dirty files plus every file an edit's diff named; and `touching` - `path:line` from the calls' locations, said to peers |
| waiting room, relays, devphone `tell_agent`, agent channels | `waitroom.state`, `term.tell`/`type_into` | a prompt, never keys; delivered the moment the turn ends (`waitroom.later`) |
| workerstate, hand raise | worker events, `screen_asking` | the turn's start and end written as a hook would (`hooks._events` UserPromptSubmit/Stop - Codex's hooks do not run over ACP; Claude's, when they reach the session, are not doubled); no screen, so no chooser |
| questions on the card (`answer_form`), `screen`, `asking_lines` | the TUI's screen | the answers are its next prompt; the "screen" is its last words |
| wrap-up (`harvest`, `transcript_for`), `keep` | the rendered scrollback | its turns themselves (`transcript_text`) |
| hooks (`hooks.receive`) | argv[0] names the CLI; `ext_id` | argv is the pane's; `ext_id` is the ACP session id - Claude's own session id, Codex's thread id |
| landing, proof, selfclose | `cwd`, `started_ts`, `n` | the same fields |

`terminal.is_acp(t)` is the one test, and it is `is True`: a test's `Mock` answers every attribute.

**No fallback.** An adapter that does not get as far as a session - it does not start, fails `initialize`, or `session/new` fails,
a sign-in included - takes the session out of the registry and runs nothing: no pty opens in its place, where no step would be asked
for before it ran. The task says why and the way on (`ACPCoding._not_started`), and the owner's next line starts it again. A turn
that fails part-way is said and not retried.

**Still in a pty**: a stranger's task on a CLI with no reviewer (read-only: its floor is the command line's), a native-ACP CLI (gemini, qwen, cursor, copilot, devin -
their coding road over ACP is not checked yet), argv-only CLIs (muse, opencode, kimi), a plain shell, and the CLI install and sign-in
terminals.

### A stranger's task over ACP keeps its floor

A task that runs as a stranger's (`origin.stranger`) takes the ACP road only where its CLI's adapter carries the CLI's own reviewer as a
session mode (`clis.ADAPTERS` `reviewer`: claude-agent-acp's `auto`). The floor is written as rules where it is enforced - `gate.py`, above
`theirs` - and is one more input to the one check point every ACP call meets (`gate.tool_call` → `gate._floor`), for every adapter:

| Part of the floor | Over ACP | Where |
|---|---|---|
| Its own folder | read and written with no ask: the session's folder, its stranger folder, its mail's files | `floor.inside` |
| Never | Taskuary's home, another stranger's folder, sign-ins, a network or process path, its token by name, Taskuary's address, a file a later session runs - refused, written on the task (`floor_denied`) | `floor.check`, asked by the gate and, before every call the reviewer passed, by the settings file's PreToolUse hook |
| Everything else its CLI asks | his one card at that call (`cli_safety_ask`, which no standing yes answers); Approve lets that call run inside its wall and grants no folder; with no call waiting nothing runs - Taskuary never runs a stranger's line as him | `gate._floor`, `shellgate.perform` |
| Tools | Taskuary's server alone in `session/new`, on the task-bound token (`agenttools.STRANGER_TOOLS`); a call of any other MCP server is refused; `--strict-mcp-config` rides to the CLI | `agenttools.acp_servers`, `gate._floor` |
| Launch | the reviewer mode or no start at all (`agents.in_mode`, asked as it opens and after its model is set), a trimmed environment with that token and none of his, no adapter started ahead, its own folder, a resume of its own conversation alone | `agents.acp_launch`, `acpcoding.ACPCoding._launch`, `llm.make_cli_llm` |

Its settings file is handed to the adapter without the PermissionRequest hook (`agents._asks_off`): over ACP that ask is
`session/request_permission`, answered by the gate - one road per ask.

**What stays on the command line**: a stranger's task on a CLI with no reviewer (`origin.launch_mode` `look` - codex and every other). Its
floor there is the CLI's own read-only sandbox (codex `--sandbox read-only`) or no tools at all (claude `--tools ''`). codex-acp offers no
session mode that holds it inside Taskuary's wall - there its commands are asked one by one, and no rule soundly tells a line that reads
from one that writes - so `acpcoding.wanted`, `agents._acp_road` and `agents.acp_launch` each refuse it. The classifier, the drafter and a
look with no tools (`no_hands`) stay on argv as before. Pinned by `tests/test_stranger_acp_floor.py`.

A task that becomes a stranger's after its session started keeps today's rule on both transports: the waiting room types nothing into
a session started `full` (`waitroom.full_on_stranger`), and peers' notes wait the same way. Pinned by `tests/test_acp_coding.py`.

### Live check, 2026-11-06

`terminal.open_session` on the real road, a temp `TASKUARY_HOME` (its hooks pointed at a port nothing listens on), a temp git repo with
one file, the task "add a one-line comment to the top of the file ledger.py", the adapters through `npx` (not installed globally):

| | session ready | first words | done | calls | updates | asks (all allowed by the rules) |
|---|---|---|---|---|---|---|
| claude | 6.0 s | 47.9 s | 50.1 s | 5: read the context, Edit, Read, check + commit, clean up + `taskuary --done` | 85 | 4 (Bash ×3, Edit) |
| codex | 7.4 s | 12.1 s | 120.1 s | 17, its sandboxed tries and their escalated reruns among them | 293 | 5 (`git add`, `git commit`, and `taskuary` reaching the network) |

Each made the edit and committed it; the chat drew it as `Edited ledger.py (+1 −0)` with the one added line over the file's first
lines. The Board row read `transport: acp`, `phase: parked`, "claude is waiting on you", with `ledger.py` as its file. `taskuary
--done` failed in both, as it should with no server behind the temp home. The first check found one bug: a checkout named by its 8.3
short name left the paths absolute on the card - fixed (the folder by its long name).

### Not built in step 2

- **The plan** was not exercised live - neither CLI wrote one for a one-line edit; the checklist is pinned by the unit test and by a
  pytest whose fake agent writes one during a coding turn (`test_the_plan_it_writes_is_in_the_coding_chat`).
- **`fs` and `terminal` client capabilities**: not advertised; the agent keeps its own hands and shell.
- **Native-ACP CLIs for coding** (gemini `--acp` and the rest): their general road works; the coding road is claude and codex.

### Idle

A coding session over ACP nobody has spoken to for the general agent's idle period (`clipool.IDLE_SECONDS`, 30 minutes) closes
**quietly**, as the general agent's does (`acpcoding.idle_out`, `general.idle_out`): no line in the chat, no report, the task untouched,
the chat drawn as it was. Never while a turn runs, notes wait, or a question is the owner's. The next input - the box, a waiting-room
note, a relayed mail - brings it back as the same run (its sid) on `session/resume` (`acpcoding.wake`), one wake at a time. A pty still
holds its CLI until it is closed.

## Risks

- **Adapter releases change update shapes.** Pinned for that reason; a bump re-records the two fixtures from a live run.
- **Copilot's ACP is public preview** since January.
- **Hooks**: Claude's still run (the SDK loads user settings). Codex's `--dangerously-bypass-hook-trust` has no
  `CODEX_CONFIG` spelling, so Codex hooks the owner never approved stay skipped on this road, as they were before
  that flag.
- **A protocol error is a new failure mode** — said on the task at start (nothing ran), and failing loudly mid-turn.

## Deliberately not built

- coding sessions over ACP on a native-ACP CLI (gemini, qwen, cursor, copilot, devin)
- the `fs` and `terminal` client capabilities
- a stranger's read-only task (`look`) over ACP: no adapter mode carries its floor
