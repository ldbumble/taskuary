"""WHAT A CLICK READS THAT ONLY A PROCESS OR THE NETWORK CAN TELL, KEPT BEHIND IT (the owner, 2026-12-08: a restart's rail took 20 s and a task
open 6 s - the rail spawned Devin to list its models, a task open listed an AI card's models over the network, the Assistant's chat refreshed a
ChatGPT sign-in to do the same - "slowness is a design flaw"). A request reads what is kept; this clock keeps it:
  - each AI card's model list (llm.refresh_models) - again where the card changed, from any process,
  - the lists a CLI gives only by being run (climodels.refresh),
  - each AI card's harness, looked at where it or its CLI changed (harness.look_all_soon),
  - what an AI card's access code has spent (llm.refresh_spend), the tools' versions (clis.refresh_versions), each mailbox's signature
    (signatures.refresh_due), whether an account may save files (sharing.refresh),
  - the calendar the rail's meetings come from (assistant.refresh_agenda), which MCP tools send (sendfilter.refresh).
At the start, every LOOK seconds for what changed, everything again every EVERY seconds and when soon() is called (a card tested, a CLI
installed). Never on a frozen copy or the demo: it reaches out."""
import threading, time

from loguru import logger

EVERY = 600         # seconds between full refreshes - a model list or a CLI's catalogue changes rarely
LOOK = 5            # seconds between looks at what changed
_WAKE = threading.Event()
_STARTED: list = []


def tick(store, sigs: dict, full: bool) -> None:
    "One pass: `full` asks everything again; else only what changed since `sigs` (card -> what it was asked as), which it keeps."
    from . import assistant, calendar, clis, clisetup, climodels, deps, harness, llm, sandbox, sendfilter, sharing, signatures, terminal
    from .readonce import connectors
    jobs = [('harness looks', lambda: harness.look_all_soon(store)), ('the calendar', lambda: (assistant.refresh_agenda(store), calendar.refresh(store)))]
    slow = [('the wall', lambda: sandbox.why_not(fresh=True)), ('cli models', climodels.refresh), ('cli accounts', lambda: clisetup.refresh_accounts(store)), ('tool versions', clis.refresh_versions), ('signatures', lambda: signatures.refresh_due(store))]
    jobs += [('share checks', lambda: sharing.refresh(store)), ('card packages', lambda: deps.ensure(store)), ("sessions' files", terminal.look_all_files),
             ('send filter', lambda: sendfilter.refresh(store))]
    for name, f in (slow if full else []) + jobs:
        try: f()
        except Exception as e: logger.info(f'kept lists: {name} not refreshed - {e}')
    for c in connectors(store):
        if c.get('Type') not in llm.AI_TYPES or not c.get('Active'): continue
        sig = (c.get('ConfigJson'), c.get('HasSecret'))
        if full or sigs.get(c['ConnectorId']) != sig:
            sigs[c['ConnectorId']] = sig
            try: llm.refresh_models(store, c['ConnectorId']); llm.refresh_spend(store, c['ConnectorId'])
            except Exception as e: logger.info(f"kept lists: card {c['ConnectorId']}'s models not read - {e}")


def soon() -> None:
    "Everything asked again on the clock's thread, now (a card tested, a CLI installed)."
    _WAKE.set()


def start(store) -> None:
    "The clock, once per process."
    if _STARTED: return
    _STARTED.append(store)
    from . import cliinstall
    cliinstall.ON_DONE.append(lambda name: soon())          # ...a CLI installed or updated: its lists asked again now
    def run():
        last, sigs = None, {}
        while True:
            full = _WAKE.is_set() or last is None or time.monotonic() - last >= EVERY
            if full: _WAKE.clear(); last = time.monotonic()
            try: tick(store, sigs, full)
            except Exception as e: logger.info(f'kept lists: a pass failed - {e}')
            _WAKE.wait(LOOK)
    threading.Thread(target=run, daemon=True, name='kept-lists').start()
