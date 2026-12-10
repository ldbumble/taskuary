# fix-runcard: a pressed command's call waits at its card until its run ends

**The owner, 2026-12-10:** he approved a held `python run_report.py`; its run card read "Running · 19 s", "Nothing printed yet.", Stop -
and under that still-running card the agent's own steps drew ("reading run-NNNN-<id>.log, and 1 more"). "the agent result while running
should put on the card."

**The flaw (locked rules 2, 3, 10):** `shellgate.perform` answered his press at once for a run that outlived `serve.GRACE`, with
"Started at HH:MM, as you - its output goes to run-<id>.log". The card was `approved`, so `agenttools.wait_for` read it settled and let the
propose call go with that sentence: the agent went on by itself, tailing the log in its shell under a card still at work. Two roads said what
the run printed - the run card and the agent's tail.

**The fix, one road:**
- `serve.runs_on(run)` - a kept run at work whose end is not yet told (`ended` marks `told` once `shellgate.ran_out` has run, in a
  `finally`). `agenttools.runs_on(card)` reads it off the card's pressed result; `wait_for`'s `settled` and `handed_on` both use it, so
  the call stays held at the card (nothing drawn under it, no turn started) until the run ends. A server still answers once it listens.
- `ran_out` tells its end once: success through `_ended(..., on=...)`, which now tells it even where a call holds (the card's own sentence
  carries no end) - `browsergate._tell` turns it into the held call's answer; failure on the card (`review_unhanded`, `failed_as`);
  Stop as "The owner pressed Stop ... before it ended: ...". With no call left (restart, session gone) it is one wake, as before.
- What it printed: `serve.printed` - the log's last `serve.OUT` (20 000) characters; `came_of(..., left, log)` says how many were left
  out and names the log only then.
- Deleted: the log's name in the press's answer ("Started at ... its output goes to ..."), "its whole output is in <log>" in every
  answer, and the log in the card's error.

**Unbuffered output:** `serve._start` already sets `PYTHONUNBUFFERED=1` (since 436b3d3); a Python started with `-I`/`-E` ignores it.
The 19 s of nothing could not be reproduced here (Linux); if it recurs, look at the Windows PowerShell road's handling of a child's pipe.

**Tests** (`tests/test_shell_gate.py`, real `serve.run`, the MCP door, his page's Approve): held command -> press -> the run prints
-> the call still waits, nothing told -> it ends with 0 / 3 -> one answer, exit code and both lines, no log name; Stop -> answered with
his Stop and what it printed; session gone mid-run -> one wake with the result. All four fail on the old code.
