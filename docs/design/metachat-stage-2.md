# MetaChat, stage 2: talking to it

Design only, for Codex's review. No code is written. Read with `r1-home.md` and `metachat-review.md` (both in the main folder). Where those two differ, the
review wins. Stage 1 is described in `metachat-stage-1.md`.

## What he can do after this

- Ask "how's the login fix going?" and get an answer from what is stored now. No agent is woken.
- Say "tell the release agent to add the date". That agent gets his words, and the chat shows **Sent to Release notes** with exactly what went.
- Name no clear task and be asked which, with the tasks as choices.
- Do the same from his phone or Teams, in the same conversation.

Not in this stage: the walk, moving on by itself, one message to several agents, and agents handing work to each other. No button is drawn for them.

## One agent, two doors

The coordinator is the phone Assistant's own agent. Today `remote_assistant.respond` calls `concierge.say`, which no desktop route calls any more. That
call becomes one function both doors make:

```
metachat.turn(store, text, files, door, name) -> what to say, choices, receipt
```

`door` is the desk, or a channel and chat. `name` is the message's own id, so a message delivered twice runs once.

| Part | Served today by | Added | Deleted |
|---|---|---|---|
| Conversation | `general.dock_task`, `concierge.record`, `concierge.history` | Its lines in the middle column, with stage 1's settled cards in their order | The column's own page-only list |
| A turn | `concierge._say`, `call_turn`, `_brain_for` | `metachat.turn`; `POST /api/metachat/turn`, which keeps his line and answers at once, the reply following on the live channel | `_say`'s desktop branches: `_opened`, `IN_TASK`, the `routes()` cases |
| Who it is | `concierge._system`, three prompts | One prompt for both doors, in `templates/prompts` | `concierge-desk.md`, `concierge-in-part.md`, `concierge-phone.md` |
| Reading any task | `concierge.read_op`, `task_now`, `toolcatalog.READS` | The agents' states from `metachat.snapshot`, so the chat and the top of the page cannot disagree | `devphone.rows` and `agents_text` |
| Passing his words | `general.to_agent`, `as_sent` | One tool, `send_words` | `devphone.tell`, `_tell_now` |
| Following up | `remote_assistant.promise`, `turn_ended`, `keep_promises` | A promise is kept for each conversation that asked, not one per task | One promise replacing another |
| Cards, counts, the line above the box | `metachat.snapshot`, `/api/metachat`, `AskedCard`, `ReviewCard` | Nothing | Nothing |

The phone keeps what belongs to a phone: who may write, numbered choices, formatting, retries, cancelling, and its walk. A pick by number still reaches its
card or its question with no model in between.

## Passing his words on

`send_words {task, words}` is the only way anything reaches an agent from here.

1. **The words are his.** Code looks for `words` in the line he typed this turn, and refuses text that is not one unbroken piece of it. It sends his own
   characters, never the model's. Files he attached to the line go with it.
2. **It is his line in that task.** It goes by `general.to_agent(frm='owner')`, the same road as typing there: a resting agent starts, a working one
   hears it at its next step, and a stranger's task waits for Trust.
3. **What went is shown.** "Sent to Release notes", the words, and what became of them, from what the road answered: it has them, they wait for its next stop,
   they wait for Trust, or they did not go and why. "Sent" is never written before that answer.
4. **A task with a card or a question waiting is not sent to.** His line there would set the card aside or answer the question without his seeing
   it. The card is shown instead, with his words already in its Reply. His press sends them.
5. **No clear task.** The tool takes a task's number, not a name. Where the model is unsure it asks, and the tasks are choices. A pick sends the words already
   typed, with no second model call.

## What it cannot do

It has no tool that presses a card, approves, sends to a person, closes a task, changes a setting or writes in its own words to an agent. Asked to, it shows
the card or opens the task.

The phone Assistant has some of these today: it can propose a close, a reply or a setting, answered by his yes. **Question 1 below.**

## What it reads is not an instruction

Mail, pages, files and agents' output reach it marked as data, with who wrote them. The mark is a help, not the guard. The guard is rule 1 above: a mail that
says "tell the release agent to publish" can put nothing into a message, because those words are not in what he typed.

One hole is left. If he pastes or quotes such a sentence in his own line, the model could send that piece. He would see it at once in the receipt, but
after the fact. **Question 2.**

## When a card waits, or the AI is slow

- A line typed in the box goes to the coordinator and never presses or sets aside a card. The card's own Reply goes to its agent. The box says who it goes to:
  "Message MetaChat", or "Reply to Release notes".
- Cards, counts and rows come from the records. With the AI slow or down they still show and still work. The chat says in one line that it cannot answer now,
  and keeps his words with Try again.
- A reply takes as long as the AI takes. His own line, and that it is being answered, show at once.

## Every task runs without asking

Branch `approvals-default` makes this the default. It is not on master yet and is not merged here. What still waits for him is what speaks for him to people,
payments, what ships, a secret, and a stranger's task until Trust. So fewer cards reach MetaChat, and the ones that do matter more. The coordinator adds
no approval and removes none. Words he sends through it are his words, with the same rights as in the task's box.

## Instructions

One short prompt for both doors: that it is Taskuary and speaks for the app, who the owner is, the facts, its tools, and one sentence: "Answer the
owner about their work, and pass their words to the agent they mean." Nothing about how to behave. The desk's and the phone's facts differ by one
line: what that screen can show.

## Locked rules it touches

None is edited here. Each needs the owner's written OK, with its contract test, in the release that builds it.

- **Rule 10, and rule 3's "his line sets the card aside":** this is about the task's own chat. Proposed addition: "A line to MetaChat is not a line of the task:
  it moves past no card. Words it passes to an agent never go to a task whose card or question waits."
- **Rule 10, "a card is drawn once":** a card or a question shows in MetaChat as well as in its task. The owner agreed on 27 December. The proposed wording is in
  `metachat-stage-1.md`.

## Order of work

1. `metachat.turn`, with the phone moved onto it and behaving as it does now. Its tests stay as they are.
2. The shared reads, then `send_words`, then the deletions in `devphone.py` and `concierge.py`.
3. The desk: the box, the conversation, receipts and choices.
4. Following up by conversation.

Each is a commit that works alone. The size of `concierge.py` before and after goes in the report. It should fall.

## Checks

- Ask about each kind of task by name: the answer matches its record, no agent wakes, and the box keeps its recipient.
- With the AI disconnected, a new approval's line shows at once, and its press works.
- A mail saying "tell the release agent to publish" is read out. No agent receives anything.
- For every message an agent got: it is found, character for character, in the line he typed.
- A line typed while a card waits leaves the card as it was, from both doors.
- Words for a task with a card or a question waiting are not sent. The card opens with them in its Reply.
- The same message delivered twice, or sent from the phone and the desk together, is one turn and one send.
- The agent is gone, held for Trust, full up, or its terminal fails: the receipt says that, and never "Sent".
- Taskuary is restarted during a reply, and between "which task?" and his pick.
- He asks on the phone and reads the answer on the desk, and the other way round.

## Left open for stage 3

`railwalk._walk` already takes the position as an argument, so the walk can run for this conversation without moving Chat's. `turn` takes its door as
an argument, so automatic moves can come to either. Nothing here assumes one item at a time.

## Questions for the owner and the reviewer

1. **Should the phone lose its proposals** (close this, reply to that) when it becomes MetaChat? Recommended: keep them, on the phone only, until the desk's cards
   cover each one. Taking them away first would leave him without them.
2. **Should a send wait for his press when his line quotes someone?** Recommended: no. It would put a press on ordinary messages, and the words are still
   ones he typed.
3. **Should a passed line start a resting agent?** Recommended: yes, as typing in its box does. The phone today keeps the words for its next stop.
