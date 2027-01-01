# A factory for office work that learns its owner

Proposal, 2026-12-31. Builds on [nightly learning in Memory](nightly-memory.md) and the [Swarm trial](swarm-product-trial.md).

**The goal:** the owner says what they want. Agents do it, somebody checks it, the owner decides what only they can decide, and the same correction is never needed twice.

Coding factories already work this way: a goal, a builder, a test the builder cannot see, and a score. Office work has the first two. This adds the test and the score, and both come from the owner's own past.

## What we measured first

We replayed 61 moments from eight days of one owner's real work. In each, an agent had just handed something back and the owner had typed a line. Two judges who did not know which agent was which scored the results.

**Does memory change what an agent does next?** Barely.

| The agent had | Score out of 122 |
|---|---|
| Its instructions and the task, no memory | 44 |
| Separate lessons, learned night by night | 48 |
| One page about the owner, rewritten nightly | 49 |
| Today's memory | 50 |

**What would have prevented the owner's line?**

| Cause | Of 61 |
|---|---|
| The agent had not checked, or stopped before finishing | 24 |
| Nothing: it was simply the owner's next request | 16 |
| It missed something already said on the task | 7 |
| A tool or a sign-in did not work | 7 |
| It did not know how this owner likes things | 4 |
| It did not know a fact about a system | 3 |

**Does a second reader help?** Yes. A fresh agent saw each message before the owner did, without knowing what came next.

- It held back 15 of the 22 messages the owner went on to complain about. For 11, doing what it asked would have spared the complaint.
- It also held back 15 of the other 39. In 14 of those the extra work was judged worth doing anyway.
- Telling it about the owner made no difference.

**Limits.** One owner, eight days, one try per case. The first test used written next moves, not agents with real tools. The judges were models. This is enough to choose what to build first, not to promise a number.

## How the parts fit

| Step | Who | What is new |
|---|---|---|
| 1. Goal | The owner, in their words | Nothing |
| 2. Work | The task's agent | Nothing |
| 3. Second look | The coordinator in MetaChat | It already sends a wrong draft back to its agent. It does the same with a result that is not finished or not shown to be true |
| 4. Decision | The owner, on one card | It says what was checked |
| 5. Learn | The nightly reflection | It asks why each correction was needed, and puts the answer where it belongs |
| 6. Improve | A swarm, now and then | It proposes one change and proves it on past work before the owner sees it |

The second look belongs to the coordinator because that is a chief of staff's job. Taskuary's code still never judges whether a turn is finished. Sending a result back does wake an agent without a line from the owner, which the locked rules do not list today, so it needs the owner's OK (below).

## One correction, four places it can go

Memory is only one of them. Each night, for each correction, ask what would have prevented it:

| What was missing | Where it goes | Example |
|---|---|---|
| How this person decides | Memory | Try it before asking; ask only when two answers are both likely |
| A fact about a system | Hub | The export uses the shared connection, not a separate program |
| A step in a recurring job | That job's skill, as a card | Check the dates inside the files before running the month |
| A tool that failed, or unclear instructions | An issue for the people who build Taskuary | The page's menu could not be opened |

Most corrections belong to none of them. That is a good answer.

## What to keep from the nightly plan, and what to drop

Keep: reading quiet days too, reading the whole exchange, tradeoffs rather than habits, three separate jobs before a lesson is used, and never treating a lesson as permission.

Change:

- **Note a lesson the first time, use it after three.** In ten nights the strict rule put two lessons into use. The owner's most repeated correction was noted once, too narrowly, and never added up. Group by the choice behind it, not by the topic.
- **Keep one short list, and let the agent judge what applies.** Matching lessons to a task's title misses exactly the general ones worth having.
- **Drop** the reserved slots for old examples. Counting repeats on the noted lesson does the same job.

Two faults were fixed already: the reflection could not see its newest lessons, so it wrote the same one again, and old promises rode into every task.

## The score

**How often does the owner have to write back to get finished work?** Count it per finished job, each week. It needs no new screen: the weekly report can carry one line.

The past gives a private test set. Keep a few dozen of the owner's own corrections on their own computer, never in this repository. Before a change to instructions, a skill or memory ships to them, replay those moments with and without it. Keep the change only if it does better. The agent that wrote the change never sees the test moments.

## Build order

1. **Second look at results in MetaChat.** Measure it for a week: what was sent back, whether it helped, how long it added.
2. **Nightly "why was this needed".** Same job, same number of model calls, better question and four destinations.
3. **The weekly line and the private test set.**
4. **A swarm that improves one thing.** It picks the most common cause, proposes one change, proves it on the test set, and puts up one card with the before and after.

Each step is useful alone. Stop after any of them if the score does not move.

## Not now

No workflow language, no new service, no dashboard, no automatic changes to skills or instructions, no sharing of one person's lessons with another.

## For the owner to decide

1. May the coordinator send an unfinished result back to its agent, once, before showing it? This adds one thing that may wake an agent (locked rule 3).
2. Should the same second look run on ordinary tasks outside MetaChat? It would catch more, and every result would take a little longer.
3. May a swarm open a pull request for a proven improvement by itself, or only put up a card?
