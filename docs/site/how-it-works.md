An email can open a task. A later chat can add a missing detail. The agent reads the task's source material and uses its tools to do the work. Taskuary keeps the conversation and the actions together so you can see what changed.

## The work rail

Every connection with a *trigger* or *feed* role lands on one rail beside the Assistant. An email
from a vendor, a pull request, a Teams message, this morning's spend report and a failed nightly
export are one list, sorted by what they need from you: **Tasks**, **For later**, **Reports**,
**Advisor** and **FYI**. The filter at the top narrows it to one source or kind.

Tasks is every open task, an agent working on it or not - a ring spins round the icon of one an
agent is working, and the row stays where it is when the agent asks or stops. An urgent row is
shaded in its place, an important one wears a quieter mark, and Next reaches both in their places
like any other row. A thread or a step gone quiet past that person's usual day is *slipped*, inside
Tasks, with Chase, Let it go, They answered elsewhere and Remind me under it (see
[The Advisor](advisor#what-was-not-followed-up)).

A finished or closed item gets no row: the rail is what still wants something from you, never a
history. Open a row and it goes on the table as its task - **Came from** and **Agent**, the agent's
one chat - with what triage decided and why. See [The work rail](tasks-and-agents#the-work-rail) for
what puts a row there and what takes it off.

## What triage actually decides

Messages first pass through checks for duplicates, connection roles and your rules. A feed can bring in material to read without starting work. An item that needs triage is evaluated against its thread, related tasks and your earlier decisions.

Triage has no action tools. It helps decide where the message belongs, who sent it and whether it needs work. A message may be filed as **FYI**, join existing work, open a task, or become something to watch while another person handles it. Settings and sender trust affect whether an agent starts. [Security](security) explains what happens when a sender is unknown or a message looks dangerous.

The task's agent reads the original request. It can add, reword, combine and check off to-dos as the request changes. An instruction in a document or message might be malicious. Check a new recipient or unexpected request for data before acting.

## When work resumes

An agent can wait for a specific person or set a checkback. A reply from that person can bring the task back even if the message is only a progress update. A scheduled checkback gives the agent a reason to return. The time passing alone cannot establish whether someone kept a promise.

For example, if you told a supplier you would send an updated workbook on Friday, a Friday checkback can bring the task back. A draft is still pending. Check the sent record to see whether the workbook actually went.

## Reviewing an action

A draft shows the recipients, wording and attachments. Review these on the card before **Send**. Ask for a revision in the same chat if anything changed. Some actions support [saved permissions](security) across tasks. Remove one in **Settings → Agent permissions** to restore the usual checks.

:::rule Sending and closing
**Send** delivers the reply. **Mark done** closes the task. Where offered, **Send and close** combines those steps. An agent finishing its turn does not close the task. [Tasks and agents](tasks-and-agents#who-is-allowed-to-close-it) covers the separate states.
:::

## Correcting it teaches it

The moves on an item are not decoration. Pressing one that disagrees with triage writes what it
says about you into `LEARNED.md`, which the classifier reads on the next message — so the
correction applies to the next message *like* this one, rather than becoming a rule about this one
sender. `TRIAGE.md` itself changes only when you edit it or generate it again.

Every verdict is evidence. Editing a draft teaches voice; rejecting one teaches what should not
be drafted; **Not for me** teaches where your responsibility ends. What a verdict says about you
goes into `LEARNED.md` as one line under `## What you care about`, in words - the kind of work and
why ("You handle vendor invoice disputes yourself - not agent work"), ending `(about: …)` when it
holds only for one sender or topic - so future triage, and the routing judge of a report, can judge
whether a new message is genuinely similar. A line is written only when it adds something: a verdict
that repeats what is already there writes nothing, and one that sharpens an older line replaces it.
**Undo** takes the line back out. What you tell the Assistant ("I don't care about the legacy export
any more") goes in as you said it. `LEARNED.md` is the one memory: there is no separate notes page or
table.

Repeated patterns become lessons in `LEARNED.md`, one section per subject: `## Your people`,
`## What you care about`, `## How you work` and `## What to bring up`. Each reader
takes the sections that help it - triage, and a report's routing judge, read the whole of it on
every decision (your people for priority only), the Advisor your people, what you care about and how
you work, and the Assistant all of it. What you promised is not memory: it is owed, on the task it
was made on (Tasks and agents, What is owed). An agent's brief carries only the lines
about the people on its own task and reads the rest when it needs it (its `owner_memory` tool, or
`taskuary --memory`); on a stranger's task it gets none of it. Nothing is learned from a button press. How you write
is kept in `STYLE.md` under `## By recipient`, for the drafter - with the instruction you typed into
Redraft, once you have typed the same one twice for the same person. Each machine-written line
carries its evidence:

```text
- John drops greetings and signs off in one word. [s:4 | ev: rv12,rv15,rv31 | seen: 2026-08-19]
```

- `s` is strength. A line starts at 2 under Watching, where nothing reads it, and is in use at 4 or
  more, supported by at least three episodes across two people or threads. Contradictions weaken
  it; stale hypotheses decay.
- `ev` names the verdicts that taught it, so you can go and read them.
- `seen` is the last date on which it held.

Delete a learned line and it stays gone: the next reflection cannot write it back unless its
evidence grows threefold. Reword one and your wording stays. Lines you write yourself carry no
machine tag and are never rewritten. An inferred rule that would *hide* work waits in Proposed rules
until you adopt it, and switching off a note it rested on takes it back there. Each reader takes its
section's lines closest to the message first, within a budget; a line that did not fit is recorded
as over budget, never cut in half. The opening screen says how many lines went into use this week
and are still in use.
`SOUL.md` always outranks `LEARNED.md`. There is no switch that turns learning off: a line you
disagree with is taken back with **Wrong**, **Forget** or **Undo**.

**Correcting it where you read it.** **About you → Memory** reads `LEARNED.md` as plain sentences, one per
line, each with Keep, Wrong and Forget and a faint note of when it was learned and from what. The file itself
(open it from a search, or its **What changed** link) has three views: the text you edit, **What changed** and
**Visualize**. Visualize draws the five subjects, each saying who reads
it, with your people under the person each line is about and a link to that person's page where
the ledger keeps one; then Watching and Proposed. On a learned line, here and on its newest row in
What changed, three words correct it: **Keep** makes it yours, in its words, and nothing rewrites
it; **Wrong** takes it out for good - no reflection writes it back, whatever evidence comes;
**Forget** takes it out for now - it comes back only if its evidence grows threefold. A line you
wrote yourself takes Forget alone. None of this needs an AI; with none connected the page says
"Connect an AI to learn how you work", since nothing new is learned until one is.

## Three brains, one voice

Three always-on models do the thinking, and you talk to one voice. They are split by what each is
allowed to read and to do, not by where they run.

| | What it does | What it reads | When | Acts? |
|---|---|---|---|---|
| **Triage** | Routes incoming material, matches it to existing tasks or goal steps and flags suspicious requests | `TRIAGE.md`; the first 2,500 characters of `SOUL.md` and of `JOB.md`; `LEARNED.md`'s promoted lines; routing memory; the skill menu; the recent open tasks; the open goals and their steps | every poll | makes rows; never sends |
| **The assistant** | The voice and the hands: walks the rail, runs set-up, connects things, moves things (assign, route, close, later) through a button or by asking the model for the verb | `COUNSEL.md`, `SOUL.md` and `JOB.md` whole and `LEARNED.md`'s lines in use, on every page; the one item on the table and the page you asked about; `STYLE.md` and the rest when you ask about them | on a turn | moves things; never does the work, never proposes |
| **The Advisor** | The brain on the clock: the Advisor report, the morning brief and reflection say what is late, what was not followed up, what worked, which system is worth connecting | the head of `SOUL.md` and `JOB.md`, `COUNSEL.md`; your work as the hub sees it; the calendar; the knowledge base; the sources it watches; its own notes; `LEARNED.md`'s promoted lines and the last month of the outcome ledger with the pages of the people it names. At reflection: `LEARNED.md` whole, hypotheses too, and the outcome ledger | on its schedule and when the app opens; reflection at launch and after three corrections; and on the event - an agent stop or ask (or an agent cut off by a close, heard at the next launch), a reply, an attached mail, a PR, a close, a missed day, a report - one small prompt that leaves a line and a pill on that item | never; it leaves a line, an idea row or a proposal |

The workers (the coding agent, the general agent) are the fourth kind and not always on: they do
the work a task names, in a session you can watch. `COUNSEL.md` is the voice for the assistant and
the Advisor both. The split is a budget: the heavy reader works off the request path, on the
clock; the voice that answers on a turn reads the one item on the table, and never recomputes what
the Advisor computed.

**The outcome ledger** is the Advisor's newest input. Every other store is written at the moment
you click: the documents say what they say, `LEARNED.md` is what you do when you correct, and the
verdict and routing memories stop at the verdict. Nothing recorded what you did next, or what the
world did after Taskuary acted. The ledger does: one row per action the app took or proposed - a
reply sent, a task closed, an agent stopping and your next move in your own words, a pull request
merged, a promise made, a sender ignored - and a once-a-day sweep fills in what came of it from
facts already in the store: did more mail arrive on the thread, did the task reopen, did the
person deliver and when, did the ignored sender's mail become work anyway. No model runs in the
sweep. What the facts mean is reflection's: it reads the resolved rows as evidence (`out` ids,
beside the `mem`, `rv` and `task` ids above) and writes what you do into `LEARNED.md` with the same
grammar and the same decay - "a green PR from the coding agent is merged as it stands". A derived line never
acts on its own: the Advisor weighs it when it words an idea or a proposal, and deleting it
from `LEARNED.md` is the whole undo. The whole of it - every input, the two clocks, the ledger's
row kinds and verdicts - is on [The Advisor](advisor).

## The documents that govern it

Taskuary's behaviour is plain Markdown under **About you → Docs**. These are not configuration files
around the edges — they are what the models are actually told.

![The eight operator documents and who reads them: TRIAGE, STYLE and JOB can be generated from three months of your mail; SOUL, CODING and COUNSEL you write; LEARNED and DIGEST write themselves](img/operator-docs.svg "Three are read out of your mailbox, three you write, two write themselves.")

| Document | Purpose | Read by |
|---|---|---|
| `SOUL.md` | The constitution: rules, voice, escalation lines, repository map | triage, replies, the assistant |
| `JOB.md` | What your job is: mission, responsibilities, who you serve, the cadences, what to protect. It weighs importance, never intent | triage, the assistant, the morning brief |
| `TRIAGE.md` | What makes something a task, a reply, a watch or an FYI | triage |
| `STYLE.md` | Greeting, tone, length, phrasing | reply drafts |
| `COUNSEL.md` | How the assistant speaks, and how readily it takes a position | the assistant, the morning brief, replies |
| `LEARNED.md` | What was learned from what you do, one section per subject; always below `SOUL.md` | triage (`What you care about`), the Advisor, agents and the Assistant (the sections that help each) |
| `DIGEST.md` | The current morning brief | you |
| Skills | One folder per kind of job with its `SKILL.md`: a name, a description of what the job is and when to use it, and how it is done | triage and every agent (the names and descriptions), and the agent that chooses one (the whole text) |

Skills are the ones that grow, by themselves. Once a task is over, Taskuary reads what the agent did and
what you corrected — your lines, your edits to its drafts, what you turned down — and rewrites the skill
the task used, or saves a new one for a kind of job that will come again (a card charge to post as a
bill, a new hire to set up). No card asks you first: a quiet line at the foot of that task's chat says
"Updated the skill … from your corrections" or "Saved a new skill …", with the change a press away and
**Undo**.

**Generate from history** on `TRIAGE.md`, `STYLE.md` and `JOB.md` bootstraps all of this from your
last three months of mail: it compares what arrived with what you actually answered, reads how you
write from your sent folder, and reads what your job is from both directions at once — who writes to
you, who you write to, what recurs and on what rhythm. Each writes its result into a marked block,
leaving anything you wrote outside that block alone.

## Where the rest of the workspace fits

- **Chat** — the work rail and the Assistant, with the task on the table; what goes out waits in
  the task's chat with its own Send.
- **Game** — the same items as a line at your desk, one at a time in the rail's order. Each card has the buttons the chat has, and
  nothing is sent until you press Send. What you deal with leaves, the next one steps up, and five make a round.
- **Board** (Developer mode) — every agent and its session, full screen: **Columns** of queued,
  working, waiting and completed tasks, the **Wall** of live terminals side by side, and **Live handoffs**.
- **Reports** — connected data on a schedule, routines and skills; see [Reports and the Advisor](reports).
- **Hub** — what agents have learned, by topic, so knowledge survives past one job.
- **About you** — your initials in the top right corner: who you are, the documents above, and what Taskuary has learned about you (Memory).
- **Settings** — everything else; see the [Settings reference](settings).
