# Contributing to Taskuary

## License for contributions

By submitting a contribution, you agree to license it under the [GNU Affero General Public License, version 3 only](LICENSE). You retain your copyright. Identify any third-party material and include its license and attribution. See [NOTICE](NOTICE) for the earlier MIT terms.

## Pick a first change

- **Docs** — Follow the [guided demo](https://taskuary.com/demo/?demo=guided) and compare it with [Start here](docs/site/start-here.md). If a step is confusing, record the screen and expected action using fictional data, then edit the Markdown. Run `npm ci` in `website/` once, then `npm run build:docs` there. Include generated changes under `site/docs/` and any change to `site/sitemap.xml`.
- **Python** — Trace an existing report through [the GraphQL tests](tests/test_reports_graphql.py). Reproduce an uncovered response shape with a mock before changing the executor.
- **UI** — Reproduce a problem in the sample workspace and add a regression in [website/test](website/test). Run the relevant Node test and check the changed screen at narrow and desktop widths.

Check [open issues](https://github.com/ldbumble/taskuary/issues) for existing work. For a new connector or a large change, describe the use case and scope first. Small fixes can go straight to a PR. Use [Discussions](https://github.com/ldbumble/taskuary/discussions) for setup questions.

## Dev setup

Fork the repository and clone your fork. From the repository root, use Python 3.10+.

```bash
python -m venv .venv
```

Activate with `source .venv/bin/activate` on macOS or Linux, or `.\.venv\Scripts\Activate.ps1` in PowerShell.

```bash
python -m pip install -e ".[dev]"
python -m pytest -q tests/test_reports_graphql.py tests/test_docs_manifest.py
taskuary --demo
```

The demo uses fictional data. Stop with Ctrl+C before running other commands. Add optional extras only for the integration you are working on.

For UI work, use Node 22.12+ and start in the repository root.

```bash
cd website && npm ci
npm test
npm run build        # builds into taskuary/web/ to look at it (do NOT commit it)
# Run taskuary --demo in a second terminal and use the URL it prints.
node render_check.mjs http://127.0.0.1:7787
```

The headless checks use the first Chrome or Edge browser that `website/browser.mjs` finds
through `puppeteer-core` (a devDependency — no browser is downloaded). `website/shot_*.mjs`
regenerate the README screenshots against a demo dataset:
`TASKUARY_HOME=/tmp/demo python website/seed_demo.py`, start the server on that home, then
`node website/shot_timeline.mjs http://127.0.0.1:7787`. To use another browser, set
`PUPPETEER_EXECUTABLE_PATH` to its executable.

## Repo map

| path | what lives there |
|------|------------------|
| `taskuary/live.py` | one WebSocket bus — Timeline/Board/Studio refetch on `feed-changed` / `task-changed` / `run-tail` |
| `taskuary/store.py` | SQLite store — schema, seeds, one dict-shaped contract (MemoryStore for tests) |
| `taskuary/testing.py` | picture factory for regression tests — named Timeline/Board states, `inbound()` for ingest |
| `taskuary/ingest.py` / `triage.py` / `routing.py` / `policy.py` | the funnel: dedupe → policy → route → AI triage |
| `taskuary/agents.py` / `wrapup.py` | CLI agents: live-streamed runs, diffs, the agent report contract |
| `taskuary/channels.py` | Outlook / Teams / Slack / GitHub connectors + live Test probes |
| `taskuary/reports.py` | scheduled report executors (**start here** — see below) |
| `taskuary/llm.py` | AI connectors (Anthropic / OpenAI / Azure) → one `llm(system, user)` callable |
| `taskuary/server.py` | the FastAPI API |
| `Dockerfile` / `docker-compose.yml` | the no-Python-on-the-host path |
| `website/src/` | React 18 + MUI 6 UI (Vite) |
| `tests/` | offline unit tests — no network, no credentials |

## Propose a report connector

Check [the registry](taskuary/reports.py) and [declarative API reads](taskuary/apireads.json) before proposing a new source. GraphQL already ships. Follow `run_graphql` from its `REGISTRY` entry to its `FIELDS` in [ReportsView.jsx](website/src/ReportsView.jsx). The [offline tests](tests/test_reports_graphql.py) show how to exercise success and errors without credentials.

For a new source, include an invented input and expected summary, describe required permissions, and follow the existing URL and credential handling. Test empty results and failure responses. Keep optional imports local to the connector.

## Ground rules

- **Tests must pass offline.** `python -m pytest -q` uses MemoryStore and mocks — never
  real credentials or network. New behavior needs a test.
- **Timeline / Board / Review chips get a named picture.** `taskuary.testing.Factory`
  builds the graph the JOINs actually show (`pending_draft`, `running`, `filed_fyi`,
  `old_done`, ...). Pin the chip in `tests/test_factory.py`; do not INSERT a bare task
  row and hope the feed agrees. Ingest tests use `inbound()` (the dict
  `ingest_message` accepts). Load a realistic db with
  `python -m taskuary.testing desk` or `load 2000` against `TASKUARY_HOME`
  (`docker compose --profile regression run --rm desk` seeds a separate
  `taskuary-regression` volume, never the live `taskuary-data`). The CLI
  refuses a home that already has tasks unless you pass `--force`.
- **Match the code style you see** — dense, screen-fitting, comments say *why* not *how*.
  Don't run black/autopep8; there is no format check on purpose.
- **`taskuary/web/` is generated** — never hand-edit it, and leave it, `site/demo/` and
  `site/docs/` out of your pull request. GitHub builds your source to check it, and a release commits the built files.
- **UI changes**: run `render_check.mjs` and include a screenshot in the PR.
- **Update the README** when behavior users can see changes.
- PRs run selected Python checks and web checks. The full suite also runs on a schedule. Run focused tests locally and record the commands in your PR. See [CI](.github/workflows/ci.yml) for the current matrix. First-time fork runs may wait for maintainer approval.

## Reporting bugs and proposing features

Use the [issue forms](https://github.com/ldbumble/taskuary/issues/new/choose) with fictional examples. Remove tokens, addresses, private messages and local paths from screenshots and logs. Report suspected vulnerabilities [privately](SECURITY.md).
