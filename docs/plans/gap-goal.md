# gap-goal: a task's goal, stored once and at the head of every turn (2026-12-10)

Base `origin/gap-mail` (no `origin/integrate` yet). Branch `gap-goal`. The owner: "the original email is a Goal so the agent loop
should try to accomplish it and its updates along the way of an email chain or chat".

## Built
- **One field, one writer, one reader.** `task.Goal`, written by `store.create_task` alone (`_goal`): what triage read the arrival to
  be - its own `title`, no new model call - or his exact words where he started the task (`OriginBase='owner'`), else the task's name.
  It is no `TASK_COL`, so a retitle (`refines`), a later mail or his line cannot reset it. Read by `store.goal_of` / `goal_line`.
  Tasks made before the column get it once from their own row (the same rule, in SQL).
- **Every turn is headed with it, once** (`The task: ...`), then what changed since, as the events already say it:
  a conversation said afresh by its brief (`general.prompt_parts`: the chat road of Claude's CLI, Codex's CLI and an AI card alike;
  `terminal.seed_text` for a coding seed); every later turn by `general.on_goal` - a chat's (`turn_events`), an ACP coding
  session's (`ACPCoding._begins`), a line typed at a CLI's prompt (`waitroom._deliver`). Said once however many doors a turn passes.
- **Deleted in its place:** the brief's `TITLE:` line and the `TASK` label, his first line where it IS the goal (the conversation's
  copy and the closing ask), the seed's `ASK/OBJECTIVE` where his words are the goal. `SUMMARY:` stays only where it is not the goal.
- Never on a stranger's task (as its title was not) nor the Assistant's own chat. No sentence of instruction was added anywhere.

## Measured (fixture: `tests/test_carry_on.py` mail, triage title "Draft the pilot plan for the new box")
- First turn's user prompt: 227 chars before, 227 after. A task he starts (75-char ask, title 23): 152 before, 110 after.
- A later mail's turn of a kept conversation: 182 before, 230 after - the goal line itself (+48); it was not told the goal at all.

## Tests
`tests/test_carry_on.py::GoalTests`: a task filed from mail, three later mails (one retitling it) and his line - every turn headed
with the goal once and each update once; the ACP and typed-CLI roads and the seed; his own words as the goal said once. Fails on the base.
Three asserts in `tests/test_acp_coding.py` and one in `tests/test_waitroom.py` pinned a later turn's exact words: now with its goal.
Ran: the touched modules, `tests/contract`, `test_contract_lock.py` green; `test_card_invariants.py` seeds 3, 4, 13, 14, 16, 17 red
here and on `origin/gap-mail` alike (the base's known red).

## Left (honest list)
- **Rail, header and phone do not draw it yet.** `Goal` rides every task row the server already sends, and `store.goal_of` is the one
  reader, but no `website/src` file was touched and nothing was built or recorded: they still draw `Title`. His to say whether the
  rail's name becomes the goal (it changes what he sees - asked first, rule 6).
- An item-started task (an Advisor idea, an FYI, a report) has the item's title as its goal; his words are its first update (rule 12's
  order holds: the item, then his words). Triage's `thread.your_part` was not used: it was dropped from turns on 2026-11-09 as stale.
- A typed coding turn's goal shows in that session's kept brief line (it is what was typed).
- The roads were tested at their turn builders, not by driving a real CLI per road; `batch.seed` and a stranger's file are unchanged.
