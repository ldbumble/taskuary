# fix-burst: three dead ends from twenty mails in one burst (2026-12-10)

Branch `fix-burst`, off origin/master `10a00fa`. Invented people only.

## 2. Trust did not carry to the next arrival - FIXED (`2be665f`)
- Cause: `ingest.started()` read the audit ("a start was set going since the task last opened"). After his Trust started
  the agent and that start ended with no conversation kept, every later mail from the trusted sender on that open task stopped
  there: `reply_to_agent` returned silently, `first_agent` read it as an agent on its way ("no conversation to carry on").
- Fix: deleted `started()`. An agent on its way is `turnend.starting`, set by `_spawn` the moment a start goes and cleared when
  it is through - `live_agent` already reads it. Trust itself was right: per mailbox and address (`senders.vouch`), so a new
  thread from them is trusted too.
- Test: `tests/test_reply_needs_agent.py::test_a_trusted_senders_next_mail_after_the_first_start_ended_goes_to_an_agent`
  (both verdicts, same thread and a new thread). Its in-flight neighbour now holds its start in flight as the real `_spawn` does.
- Not done: the "origin agent read an untrusted mail in full while the task's agent was held" check across roads.

## 3. A task whose agent died at start was left dead - FIXED (`7052024`)
- Cause: `agents.engine_failed` turned a signed-out CLI of his into a plain RuntimeError, so nothing queued it: "agent stopped",
  nothing to press. An AI card's engine already had the one road (`harness.NotReady` -> `queue_retry` on `harness.WAITING`
  -> `ready_again`).
- Fix: a signed-out CLI is that `NotReady`, keyed by its name, with Sign it in as its fix. `record_cli_test(ok)` (his Test,
  the background recheck of a failed mark, the CLI answering again) calls `ready_again`, which releases a task waiting on that
  name. When a task first comes to wait, each agent that handed it work (`peers` HANDED) is told it is not done, and why.
  Handing work while it waits is answered `not_done`.
- Tests: `test_failed_agent_is_a_failure.py::...cli_signed_out_at_start...`, `test_peers.py::...whose_agent_cannot_start...`.

## 1. A reply card that waits is not drawn - NOT REPRODUCED, no change
Driven through the real routes (`World`, /api/mcp + /conversation) with these orders: a reply then a CLI question, a question
then a reply, each answered or open; a burst mail after the card; his own mail after it; an ask_owner card, then a reply
queued behind it, then his press, his typed answer, or nothing. In every one the header and the chat agreed: both read
`cardqueue.state` through `store._stands`. The live shape (header says ready to send, a question `ask:<id>` drawn answered,
no letter) needs its records - the review row, its chatlog `r:<id>` row and that row's State/View - before a fix.
Seen on the way, not checked further: with no live session, an answer typed in the box to an `ask_owner` card left that card
pending and set aside the reply queued behind it.

## Runs
Related suites green. `tests/test_acp_road.py` has 5 curl/powershell cases that fail the same way on master (environment).
