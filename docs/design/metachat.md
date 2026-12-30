# MetaChat: how it works

One conversation with one coordinator, from the top down. Every task is an agent under it.

## What the owner sees

- **One thing at a time.** What it is and why it matters now, then the card or the report itself, then the buttons under it. Nothing is drawn above what was already said.
- **An approval comes with enough to decide on:** who asked, what they wrote, what the agent found, what the press does, and what the coordinator would do.
  What was said of a card is dropped where the card changed while the model was thinking.
- **Trust is asked once a person.** The card names everybody the press trusts, the other tasks it starts and what follows from then on (`origin.trust_covers`); if any of it changed since, nobody is trusted and it says so.
- **A mix.** Approvals, finished work, FYIs, reports and ideas take turns, so a person who leaves their tasks undone still hears the rest.
- **Beside it, the agents at work:** what each is on, what it is working with, and the steps behind it. To look at only; nothing there is pressed.

## What changes something

Only a press on a card or a button in the conversation. Being on screen reads nothing. Words never close, read, send or put away anything: "next" moves on and
leaves what was shown unread, and "yes, close them" to a list of old tasks closes none of them.

A thing passed by without a press becomes one line, still waiting, and comes round again whole, at the foot.

## Where his words go

One box, and it speaks to the coordinator (`metachat._go`). In order:

1. They name a task, or are an answer pressed on a card: to that task's agent.
2. The quick model reads the line with what stood before him as he began it (`metawalk.asks`): the answer to the question there, a move on, his old tasks, or none of these.
3. The coordinator answers, passes his words on to the task they are about, or starts a new one with them. A new task's agent also hears what was said here just before.

The line says where it went. A line no model read answers no question.
A line with a file is read by the coordinator, which sees the file; the quick model never takes it for an answer. Read again after a restart, a line that had made a task is that task.

## What comes next

The model picks from everything open (`metawalk._choose`) and says why. If it has not answered in 25 seconds, or answers nonsense, the fixed order is used
(`_pick`): approvals and news take turns, then the tasks. A typed "next" shares the one 25 seconds with what it brings up. The walk never stops on a model.

## Where it is

`taskuary/metachat.py` his words; `taskuary/metawalk.py` what comes next; `website/src/MetaChatView.jsx` the conversation; `website/src/MetaAgents.jsx` the agents beside it.
Walks on made-up data, in Chrome: `website/browser/metachat.mjs`, `metachat-day.mjs`, `metachat-sends.mjs`.
