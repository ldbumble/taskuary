# fix-cards: six findings of the walk of 2026-12-10

Branch `fix-cards` on `origin/walk-1210`. The walk: 20 arrivals at once, his opening line "go through it with me", HIPAA AI over ACP.
Each fix has a test that failed on the old code. Nothing an agent is told grew; `tests/contract` and the locked rules are untouched.

## Fixed
1. **Two replies to one person, on two tasks.** A reply to a mail another task holds was refused with "an email to them from this task is
   kind email with `to`" - the way round, offered by the refusal itself. Now one check, `wrapup.theirs`, read by both letter doors
   (`_agent_reply`, `slots.draft`): a reply to that mail, or an email to its sender alone, is answered not done, `next` = add_to_task with
   that task. An email is refused only where the other task is live, in the same profile, its newest mail is theirs and no answer of his
   followed; a letter to them and others, or once he has answered, goes as before. A mail on a task that is closed is still answered by an
   email from here, and says so (`tests/test_answers_mid.py`, its older test changed to both cases). Test: `test_agent_toolbox.py::test_a_letter_to_a_thread...`.
2. **"mN is not placed yet" answered at once.** `wrapup.joined` now waits for triage's placement (`wrapup.placed`, 30 s at most, ended by
   shutdown), then answers by where the mail is. Past the bound the old answer stands. Test: `...::test_a_reply_to_a_mail_triage_is_still_reading...`.
3. **A card with no words beside the agent's reply.** The filer is `ingest.owe_reply` (triage's "reply owed", kind `draft`, no text).
   `_agent_reply` read only the newest pending reply and compared people by raw address, so it missed the one owed when (a) a letter to
   someone else stood, or (b) the reply was owed a chat line and written to the same person's mail. Now it takes the reply pending to
   this person, written or not, and `_person` reads a name and an address as one person (people.keys). Test: `test_one_card.py::test_the_agents_reply_is_the_reply_triage_owed...`.
5. **"propose() got an unexpected keyword argument 'deploy'".** Not the schema: the landing door (`server.agent_propose_land`) passed
   `landing.propose` a `deploy` it no longer takes, so every `kind: git` with `how` rebase / merge / discard failed, its `next` the same
   call again. The keyword is deleted in its three places. Test over every tool and every choice its schema lists, through the real
   doors: `...::test_every_choice_a_tools_schema_offers_is_one_its_handler_takes`. A static pass over every keyword a call hands a
   function of the package (326 files) found no other.
6. **`tools/realloop/presses.py`.** Its wake count was already the new rule 3 (facd0b1); what was left of the old one - the `then=`
   evidence, `judge`'s `rv`, `expect_wakes`, `_world(met=)` - is deleted. A press refused because his later line set the card aside is
   now right (nothing went, nobody woken; a send would be `press-aside`), and a card set aside while it was kept behind another is not
   pressed: it was never on his screen (rule 10). Test: `test_realloop_presses.py::test_a_press_refused_because_his_later_line...`.

## Not fixed
4. **A pending card not drawn: not reproduced.** Through the real code the card is drawn in every shape tried: a turn that failed with
   its card waiting (the walk's record exactly: state failed, answer `comment-N`, which is the turn's answer field, not leaked words); a
   propose step still in_progress at a held card; a reply written into triage's placeholder; a placeholder filed before or after it.
   What does hide a pending card, by design: (i) a task a stranger started draws no Send until Trust (`chatlog._serve`, `origin.keeps_him`) -
   the likely WhatsApp case, an unknown number; then the question is fix-starts': why its agent ran before Trust; (ii) a call behind
   another card of its task waits at its own call and has raised nothing yet - a propose "in_progress" at the walk's end with no card
   of its own is that (rule 3); (iii) `tools/real_walk.py` keeps the last 14 drawn items, so a card higher up reads as not drawn.
   To settle it on the walked copy: `origin.keeps_him(tid)`, whether row `r:<rid>` is in `chatlog`, and the task's other pending reviews.
   One real fault found on the way and fixed by 3: a placeholder filed after the agent's card made the header read "reply owed".

## For the other branches
- **fix-starts** (`ingest.py`, not touched here): `owe_reply` still files the text-less `draft`; its check `not store.pending_review(tid)`
  misses an agent's `email` card and a reply to a hidden message, so one can be filed after the agent's card. The whole fix is for "a
  reply is owed" to be a fact of the task, not a review row. `ingest.py:1812` still imports `wrapup._person`.
- The reply road names the other task as `mN is on TQ-nnnn`; the email road names the same mail, never an address.

## Tests
Related files with `tests/contract`, `tests/test_contract_lock.py` and `tests/test_core_simple_spec.py`: 2,391 passed. Every test file
that touches a reply or an email card (80 files): 2,683 passed after the closed-task case above. Not run: the full suite, the website,
a live walk. The package grew by about 30 lines net (the check, the wait); the fixes for 5 and 6 delete more than they add.
