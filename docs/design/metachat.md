# MetaChat: how it works

One conversation with one coordinator, from the top down. Every task is an agent under it.

## What the owner sees

- **One thing at a time.** What it is and why it matters now, then the card or the report itself, then the buttons under it. Nothing is drawn above what was already said.
- **An approval comes with enough to decide on:** who asked, what they wrote, what the agent found, what the press does, and what the coordinator would do.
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

The line says where it went. With no model answering, a line under a question is that question's answer, as in the task's own chat.

## What comes next

The model picks from everything open (`metawalk._choose`) and says why. If it has not answered in 25 seconds, or answers nonsense, the fixed order is used
(`_pick`): the oldest approval, then what informs him, then the tasks. The walk never stops on a model.

## Where it is

`taskuary/metachat.py` his words; `taskuary/metawalk.py` what comes next; `website/src/MetaChatView.jsx` the conversation; `website/src/MetaAgents.jsx` the agents beside it.
Walks on made-up data, in Chrome: `website/browser/metachat.mjs`, `metachat-day.mjs`, `metachat-sends.mjs`.
