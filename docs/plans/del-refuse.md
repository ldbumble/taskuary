# del-refuse: audit-in-the-way deletions 4 and 5 (2026-12-11, on origin/integrate)

**4. Refuse → raise with the fact.** One helper, `card.fact(store, rid, *lines)`, puts a true line on the card after its heading, once,
and hands the same lines back as `on_card`. Every refusal below now raises its card with that line on it. His press still decides each card.
- Reply or email to someone whose mail is on another task: "TQ-x also owes them an answer" (`wrapup.theirs`, `slots.draft`).
- Reply to an automated sender: "nobody may read a reply". A reply with nobody behind it stays the result; the "say nothing" clause is gone.
- An address the mail doesn't know: marked as a guess. Who writes from that domain, or that person's real address, is said on the card.
- A letter with a [BLANK], or only a greeting and sign-off: the blank is named on the card.
- A second letter to an answered message: a FOLLOW_UP card, with "a reply to X already went at HH:MM" on it. The exact same words already sent are still refused (press once).
- A post or letter naming a picture it does not carry: "names x.png, not attached". `validate` no longer checks this, so his press never re-checks it.
- "PROPOSAL REFUSED" task comments: gone. The tool answer and the audit row stay.
- ask_owner over 300/80 chars: kept whole and wrapped. An unbacked `sources` claim is drawn unbacked, not refused.
- new_task where he never spoke: started, no card. One triage reads as another task's work: started, with "TQ-x looks like the same work" as a fact. The `remember` cap of 5 a day: deleted.
- A meeting on a read-only calendar: the invite card, the fact on it, Connect beside it until write access is granted (`calwrite.connect_of`).
- check_back on a done task: accepted; its due time reopens the task.
- Landing: the agent's `land` keeps its own pick and is never rewritten to a `pr`.

**5. Side writers out.** Deleted: `outbox.draft_message`/`subject_for` and their prompts (a routine's draft step now sends what its AI step wrote,
via `{{s2}}`). Deleted: `concierge.moves_on`, `asks.not_just_said`, and `wrapup.report_from_transcript` with its two prompts (the report is the agent's last words, locked rule 6).

**Lost, for the owner to weigh:** the transcript model was the only thing that set the "work lives in another repository" ending, so `asks_to_move` went with it.
**Not done:**
- compose.py: the audit's lines point at the owner-driven Reports builder, not at a mail writer.
- Landing's "no Push card" refusal: the landing card is no review row, and the page hides it outside Developer mode.
- The meeting road's other "Tell the owner" refusals (answer-invite, share, an unreadable calendar) go through `calwrite.draft`, which his own buttons use too.
**Dead now, in files outside this run:** the `start_task` action (proposals.py, sink.py), selfclose's `asks` branches, `memory.has_said` (used by tests only), and responder's BREVITY helpers.
Forced, outside this run's files: `shellgate.check` answered a held step whose card the queue refused with a press-wait on no card. The deleted comment's write had been waking it, and the invariants' timeline caught it (I4); the refusal is now the call's answer.
No locked contract test pinned any of these behaviours, and tests/contract is untouched.
