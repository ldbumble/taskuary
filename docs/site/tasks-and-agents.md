A task in Taskuary is three records, not one: the durable job, the agent work done on it, and how it
is closed out - the reply to whoever asked, and on GitHub the merge or the closed issue. They start and finish independently, and keeping them apart is what stops
the word "done" meaning three different things.

## A task's two sections

Every task - general, reply, coding or a plain to-do - is two sections, left to right: **Came from** and
**Agent**, and its Agent section is one chat. The section the task is up to opens; the other folds to a
slim column beside it that still says where it stands. The reply, the post, the emails it owes, the file
the agent set up and, on a coding task, how its branch lands all sit in the chat, under that turn's **Next
steps** ([A general task is one chat](#a-general-task-is-one-chat)), each with its own **Send**. **Mark
done** and the task's other moves are one row on the chat's strip.

A plain to-do no agent has touched is **Came from** alone, with the box at its foot: type there and the
agent starts, and its chat opens beside it. A coding agent's live terminal is a **Terminal** toggle inside
its chat, never a column of its own. **AI used** and, on a coding task, **Talk to this agent from…** are
small buttons in the task's top-right corner.

| Section | What it records | Its moves | What it never does by itself |
|---|---|---|---|
| **Came from** | The message, how Taskuary read it and why, the ask, and who owns it | **Remind me**, **Watch it**, **Not for me**, **Change ▾** (split or merge, who does it, priority, where the code is) | Changing the task does not start or stop an agent. Who works it is decided in the **Agent** section - **Send to agent** or **Start** |
| **Agent** | The one chat: the agent's turns, and the cards it set up - the reply to whoever asked with **Send and close**, **Send** and **Redraft**, the emails it owes, an invite's answers, the hand-off, and the last act where the task lives (merge its pull request, close its issue: **Approve and close**, **Approve**, **Decline**) | The box under the chat; **Mark done**, **Hand it to a person**, **Close with a note**, **Attach a file**, **Share** on its strip | Ending a session does not mark the task done or send a reply; **Send** and **Approve** never close it - the task stays open until you **Mark done** (or press a **... and close**) |

**Mark done** always comes first on the task's row of moves, and is never folded away. The row shows it and the moves
you need next, three or four in all; the rest wait in **More ▾** at its end. The task's title bar holds only its status,
**Expand** and **×**.

**Share** in that row has one more way once an agent has finished: **Replay video**. It plays what the agent did as a short film,
from the first step to the last, and ends on one line you can change. The film shows kinds of step and numbers only: no name,
message, file or title from the task is ever in it. **Save video** makes an MP4 on this computer, and where your browser can hand
files to other apps there is a **Share** button too. Nothing is sent until you press. **Report a problem** has the same film as
**Play it back**, next to **Copy script**.

Under the task is one small bar, **Nav**: **Back** and **Next**, each greyed where there is nowhere to
go. What you type goes in the task's own box, to its agent.

While an agent works, its chat takes the whole width and Came from folds to its spine.

### Who is allowed to close it

![Every way a task ends: you press Mark done, tick the last box, hand it to a person or say Not for me; or an agent says it is done or its pull request merges](img/how-a-task-ends.svg "Every road ends in Mark done, or says why the task stays open.")

There is one close, **Mark done**. A draft's **Send and close** is a Send and then that close, in one press. A plain
**Send**, or approving an agent's act, never closes a task by itself (the owner's rule: sending and closing are two steps). Mark done always does the
same five things: the task is done, any unsent draft is kept but retired, a live agent is stopped,
it leaves your work rail, and the "yours to end" mark comes off.

| You or an agent does | What happens | Stays open when |
|---|---|---|
| **Mark done** — the task page, the Assistant's button or card, "done" or "close" in the chat, the phone | Mark done | never |
| **Send** a reply (or one of the task's emails) | Sends it, and nothing else: the item stays in front of you with its receipt, and **Mark done** or **Next** | always - sending and closing are two steps |
| **Send and close** under a draft in the chat | Sends the reply; once it went, Mark done. Sent nowhere it cannot confirm, it waits for **Check delivery** or **Send anyway** first | an agent is still working on it, or anything else on it still waits on you (a held step, another reply) - the task says why |
| **Tick the last checklist box** | Mark done | an agent is still working on it |
| **Hand it to a person** | Forwards it, and the task waits on them (📤 waiting on them) | always - **Mark done** when it is finished |
| **Not for me** | Deleted if nothing was done on it, otherwise Mark done | never |
| **Mark done** on a channel that cannot send (the draft stays unsent) | Mark done | never |
| **Approve** on GitHub, or **Decline** | Merges or closes the pull request, or closes the issue, and posts your reply - only that | always - **Mark done** when you are finished |
| **The pull request or issue it came from is merged or closed** | Its close-out is answered and the task says so | always - **Mark done** when you are finished |

An agent never closes a task: its turn ends when it stops, and its last words are its answer - a summary of what it did. The task
then reads **agent replied**, and **Mark done** is yours. A task a merged pull request closed stays on your work rail until you have
read it.

### The close-out: what finishes it where it lives

Mail is answered by the reply. A pull request is merged, and an issue closed. Whatever the system, the card has the
same three buttons - only the line under them says what they do there. None of them closes the task: **Mark done** does -
except **Approve and close**, which the card in the task's chat puts first where your reply rides with the close-out: it
approves, sends the reply, then closes the task (kept open while an agent works on it). **Approve** beside it does the
same and leaves the task open; when the line is tight it folds into the **▾** beside **Approve and close**.

| Button | What it does |
|---|---|
| **Approve and close** (**Send and close** on a reply alone) | Does what **Approve** does, then closes the task - in the chat, where your reply goes with it |
| **Approve** (**Send** on a reply alone) | Does the task's last act the normal way for its system, sending your reply with it - and only that |
| **Decline** | Closes it without doing it, where the system has that difference - a pull request closed unmerged |
| **Not yet** | Nothing happens; the task stays open and on you (in the Assistant's walk this is **Next**) |

| The task's work is | The rail says | What **Approve** does there |
|---|---|---|
| A pull request the agent opened, or the one the task came from | ✉️ **ready to send** | Merges it the way you set on the GitHub connection (a draft is marked ready first), then posts your reply as its comment. The card reads the pull request from GitHub first: when the repository's rules say it cannot merge yet it says why and offers what fits - **Update branch**, **Re-run checks**, or **Approve anyway** where you allowed it |
| An issue the task came from | ✉️ **ready to send** | Posts your reply as the closing comment and closes the issue |
| Mail, chat, anything else | ✉️ **ready to send** | Sends your reply |

If the act is refused, nothing is sent. Merging or closing the pull request on GitHub yourself counts as answering
it: the card goes, and the task waits for your **Mark done**. The buttons are yours, so they work whatever Authority you gave
the connection - that is about what an agent may do. A task an agent finished before this existed gets its card on the next sync.
A session you started yourself is yours to complete: the agent is told so, and if it says it is
finished anyway its sentence is filed on the task and the task stays open until you mark it done.

These never end a task:

| You do | What happens instead |
|---|---|
| **Stop and save** | The agent stops and its report is written; the task stays open |
| **Reject** a draft | The draft is rejected; the task is untouched |
| **Next** | The row below comes up; the task stays in its place under Tasks, and Back brings it again |
| **Remind me** | Put away until the day you pick, then back on your rail that morning |
| **Watch it** | Not yours - nothing is sent. The task stays open under **Watching**, still walked after Tasks, and goes back to Tasks when its thread moves, or a quiet week passes. Press **Stop watching** on it, or any move, to put it back in Tasks now |
| A stopped or quiet session | Nothing — only you, or the agent saying so, ends a task |

Reopening a completed task starts a fresh task lifecycle rather than pretending an old terminal
is still alive.

## Sending work to an agent

Choose **Send to agent** on the Agent section. A coding task opens a terminal on its CLI and model in
the repository's checkout; a general task opens a conversation. The session is handed the task summary,
the incoming messages, the attachments, any saved result from an earlier run and your optional
note — plus a context file under `~/.taskuary/context/` holding the thread, relevant sender
and topic history, the learned profile, and reports from related closed tasks.

| Control | What it does |
|---|---|
| **Send to agent** | Hands the work to an agent; the card lets you change which one |
| **Stop and save** | Ends the session and writes its result; the task stays open until you mark it done |
| **Continue** (coding) | Picks the work up where it left off, with what you add or as it is (**Try again** after a failed run) |
| **Run another agent** (coding) | Starts a second agent on the same task |
| The box under a general task's chat | Carries the same conversation on - there is no Continue or Run another there |

**Mark done** is stronger than all of them: it closes the task *and* ends any live session,
because a finished task should not leave an orphan process running.

### Debate

In **New**, choose **Debate** and select two connected models. You can use two models on one connection or mix providers. Both agents have the usual task context, files, tools and browser access. Choose a pair that can both see the task. Normal model usage applies.

Give them one goal, for example “Build a timer together. Review each other’s changes and test that resetting it works.” The agents take turns in the same chat. Each reply goes to the other agent under its own name, and each answer wears a pill naming the agent and model that wrote it, one tint per agent. Your messages stay on the right. The usual approval rules apply to both agents.

An approval, a question for you, Stop or a failed turn pauses the exchange. The agents answer each other, each reviewing the other's work, until one of them records that it agrees; the chat says which. Your next line starts them again, both of them, beginning with the agent that answered last.

## A general task is one chat

A general or reply task's Agent section is one regular chat, oldest at the top, the box always at the
bottom.

| Where | What sits there |
|---|---|
| **Right** | What came in: the mail or message that started the task, with its channel's mark, who sent it and when - "Email from Erin Blake · 2:48 PM · sent to Taskuary"; later mail that joined the thread, each where it arrived; what you type, under **You**; and Taskuary's short triggers, such as "Signed in to the site" or "Pressed Pay on the page" |
| **Left** | The agent's turns, each with its time and how long it ran ("1:01 PM · ran 1m 42s"). While a turn works, its steps show live - a line per tool call, the newest at the foot - under a running clock; once it answers they fold into one "N steps" line |

Each turn ends on the agent's own last words - the result itself first: the figure, the link, the file. A file
it made shows under it and opens in a preview - a workbook as a table, a picture, a PDF - with **Download**.
What needs you is a card for one press: a draft email with its To, Cc, attachments and **Send**; a LinkedIn,
Bluesky or Mastodon post drawn as the post, with its picture and **Post to LinkedIn**; or its question to you.

A turn keeps its own draft. When a newer turn comes - a mail that joined the thread, a line you typed - the
older turn keeps the draft it wrote, read-only, with where it went since
(sent, not sent). Only the newest turn's card can be sent. Nothing goes out until you press it.

**Typing always continues.** What you type in the box goes to the same agent, in the same conversation, whether
it is working, finished or stopped; a closed task's chat reopens it. There is no Continue, Run another or
"Earlier runs" fold on a general task: every run reads as one chat.

**The agent never closes the task.** You do, with **Mark done**. When you answer the thread yourself, outside
Taskuary, the agent sees your reply, thinks again, and says so - "I see you answered Ruth there; I recommend
closing" - leaving its own draft unsent.

**The browser shows only when you have a part.** A general agent can work in a browser out of sight. The page
appears beside the chat when it needs you: a sign-in, a one-time code, or a press that is yours on the real page.
For a payment or a form, the agent fills it in and hands the press over - "Your turn on the page: press Pay" - and
your press comes back into the chat as a trigger, "Pressed Pay on the page", which wakes its next turn.

A report, an FYI or an Advisor idea opens the same way, but its chat box is on the Agent tab only; Came from
shows the item itself.

### What an agent is doing

An agent is always in one of six states. Each has one word and one mark, and the work rail, the
task page, the Board, the assistant's cards and the phone all use the same ones.

| Mark | State | What it means | Your move |
|---|---|---|---|
| ⏳ | **waiting to start** | Handed to an agent, not running yet | **Start now** |
| ⚙️ | **agent working** | Running, and needs nothing from you - including while its own subagents or background jobs run | Type a note for when it stops |
| 👋 | **agent waiting on you** | Running, and it asked you something, needs your approval, or is stuck | Answer it |
| 💾 | **session saved** | You ended it with **Stop and save**; its report is written | **Continue**, or **Mark done** |
| ⏹ | **agent stopped** | It ended without finishing: a crash, a closed pane, Taskuary closing | **Continue**, or hand it on |
| ✅ | **agent finished** | The agent closed the task, or the item it came from was merged or closed | Read the result |

![How an agent starts: handed off, auto-start allowed or not, a free slot or next in line](img/agent-start.svg "Waiting to start always says why.")

![While it runs: working, or waiting on you - a question, an approval, stuck on a limit, quiet at its prompt](img/agent-run.svg "Your answer puts it back to work.")

![How it ends: agent finished, session saved, the task closed, or agent stopped - and Continue](img/agent-end.svg "Only a session that ended by itself reads as stopped.")

| It ended because | What you see | What brings it back |
|---|---|---|
| The agent said it was done | its close-out card in the chat if its work lives on GitHub, then ✅ **agent replied** - ready to send if a reply is owed | a new message on it |
| You pressed **Stop and save** | 💾 **session saved** - the report is written, the task stays open | **Continue** |
| You pressed **Mark done** | the task is closed and the agent stopped | they write again |
| The session crashed or was closed, or Taskuary closed | ⏹ **agent stopped** - a reply it had held is back for your yes | **Continue**, or **Run another agent** |

**Continue** works for a coding agent (it reopens its own CLI session, or a fresh one seeded with the
handover) and a regular agent (its saved conversation). It asks what to tell it as it picks up - optional; on the
phone the next thing you type is the note, or tap **Continue**.

The Result is deliberately short: a summary, what it found, and **What it made**, each file with
Open and Download. The complete conversation is **The whole conversation ›** under it. A finished coding session also
files a Markdown record of what it did under `~/.taskuary/artifacts/` — the outcome, not a copy of
the terminal.

### What an agent draws in its chat

Where a picture says more than a paragraph, the agent draws one in its turn, on the same raised card as everything
else it sets down. A view never sends, pays or closes anything.

| It draws | What you see |
|---|---|
| **Numbers** | tiles with a figure, how it moved and a note; bar, line, area and pie charts; a table with its money, counts and percents lined up |
| **Lists** | a checklist with how far along it is, numbered steps, a plain list, a note |
| **A what-if** | a slider, toggle, select or date that moves a value on your screen, and the tiles, charts and cells worked out from it change as you move it |
| **A question** | a choice, or a button with an answer - your pick goes back to the agent once |
| **Any picture of numbers** | a plot from a Vega-Lite spec: bars, stacked or above and below zero, lines and step lines, areas, points, rules, labels, ranges and bands, heatmaps - layered, side by side or one per group, on several axes and over time, coloured by a field, read by hovering any mark |
| **Where it went** | a flow (Sankey): from sources to outcomes, each band as wide as its amount |
| **Who can make which times** | a row a person, their ranges as bars on one time axis with the days side by side, how many people are free in each stretch, and the best slot banded and said with its count - "Tue, Dec 1 · 3–4pm, 6 of 7" - who cannot make it and who has not replied |

The agent gives the availability view only who and the hours each named. How many fit each slot and which slot is
best - the most people for the meeting's length; between equals the longer shared stretch, then the earlier - are
counted on the page, the same every time.

A plot's and a flow's data come inline with the view: nothing they draw loads anything from anywhere, and the code
that draws them is fetched only when a view holds one.

A view the agent names is one view, kept up to date - a chart, a table, any of them. When new input changes it the
agent shows it again, and it is drawn once, under the newest line, as it now is: no older copy stays above it. On a
thread finding a time, that is the availability view under the newest reply, its bars and count filled in. With
"reduce motion" on, it is drawn without moving.

### Approving a system for one task

A command an agent asks to run as you shows the computer and account it runs on. **Run once** runs
only what is on the card. **Approve *system* and run** also lets the agent *read* on that computer,
as that account, for the rest of this task without asking again: listings, status, logs, queries,
`git status` or `git log`.

That approval covers reading only. Your AI judges what writes, changes or deletes there, as it does
a task's other steps, and once you approve one it is shown that approval when the next is a
correction of it. Sending, paying, merging and releasing ask every time. So do your secrets,
always - key files, `.env` files, saved sign-ins, the clipboard and a listing of the whole environment. A
step that only reads a variable, such as `$HOME`, is judged like the others. A different task, account or computer needs its own approval, and
closing the task ends it, even if you reopen the task later.

Taskuary reads what a command does from the command itself. What a script does inside is not on
its line, so that approval never covers a script: `python build.py`, `node sync.js`, `./deploy.sh`,
`powershell -File`, `npm run` and the like are judged each time, on this computer or another.

While another card of the task waits for you, nothing runs - an approved read waits too. On a
list, uncheck a row to leave it out; each command finishes before the next starts. The card you
pressed shows progress and what ran later under your approval. **Stop run** stops the queue, and
**End access**, under that card, takes the approval back; a command already running can finish.

### When the agent opens a browser

With the optional `agent-browser` tool installed, the page the agent is on appears live beside
the terminal - or, for a general agent, beside the chat when you have a part in it. **Take over** hands you the mouse and keyboard for a password or a 2FA code the
agent must never type; **Snapshot** (Developer mode) keeps the frame on the task as an attachment. On the Wall, a
narrow tile shows a "browser" chip that opens the page over the session.

**Signing in.** At a sign-in page the agent stops and asks, and the task waits on "Sign in to
*site* to continue". Take over the pane, or press **Sign in here** for a one-time page that shows
the site and takes the user name and password. Taskuary types them into the browser itself; the
agent never sees them. Tick **Save to vault for next time** and the next sign-in on that site
happens without you. Saved sign-ins are listed under **Settings → Agent permissions**.

**Authenticator codes.** A site that asks for a six-digit code after the password can have its
authenticator key kept with its saved sign-in: paste the key shown beside the site's QR code, or
the `otpauth://` link the QR code holds, into the optional key field on the sign-in page, or press
**Add authenticator key** on its row under Saved sign-ins. Taskuary then works out the code and
types it after the password, or on its own when the site asks only for the code.
**Remove authenticator key** forgets it, and the code is yours to type again.

**Browser acts that can't be undone wait for you.** Before a Claude Code agent runs an
`agent-browser` command, Taskuary reads it. Commands that only look (a snapshot, reading the page,
moving between pages) run at once. Anything else is judged by your AI against the page it would
act on: paying, ordering, sending, posting, deleting, or submitting a form for real is held. The
agent is told it is waiting, and the act appears on the task as a card with **Approve** and
**Dismiss**. Approve runs that exact command in the agent's browser, and only while the browser
is still on the same page; Dismiss tells the agent it was not done. With no AI connected nothing
can judge, so typing into a box (`fill`, `type`, `keyboard type`) runs and every other act waits
for you.

## Coding agents and general agents

Not every job is code. A `coding` task goes to a coding agent, in a terminal in your repository. A
`general` task goes to a general agent, in a chat instead: research, planning, writing, a post, a
spreadsheet or a dashboard, a form filled in a browser.

**Most steps go without your press.** Each one an agent sets up is a card in the chat. Your AI reads it, and
approves it unless it could do serious harm you did not ask for: then the card waits, with the reason on it.
Anything sent to people, a payment, a merge or a release waits for you, and so does work a stranger
started until you press **Trust**. One exception: if you told the agent, in your own words on that task, that it may post or
submit something on a website without asking, its card goes by itself and quotes what you said. With no AI to check it, a delete, a step on another
computer or one that reads an environment variable waits too.

Both run on a **brain** - a CLI such as Claude Code or Codex, or an API connection, with the model
chosen on it (see [Brains and skills](#brains-and-skills)). You start one with **Send to agent** on a task, or from **+ New → Give an agent a job**, which asks
whether the job is general or coding - coding only with [Developer mode](#developer-mode) on.

### Developer mode

Coding agents are for developers, so they come with **Developer mode** - a switch in setup ("Are you
a developer?") and in Settings → Configuration → Agent permissions. It is **off** on a new install: triage
never calls anything coding, nothing asks about repositories, and every job goes to a general agent,
whatever AI or CLI is connected. Asking the Assistant for a coding agent hands the job to a general
agent and says where the switch is.

Turn it **on** and work that changes code goes to a coding agent on your coding CLI (Claude Code,
Codex and the like, connected under Connections). Setup then offers **Connect GitHub**, which is
optional: with no repository connected the coding agent works in a scratch folder. A task that is
already a coding task keeps its coding agent either way, and a home that used coding agents before
the switch existed was turned on when it updated.

General chats save their provider, model and native conversation id across restarts. Claude and
Codex resume that exact conversation when it still exists and the provider configuration matches;
otherwise the agent continues from Taskuary's own saved history and says so.

### Quick work

Most general asks are short - read the message, recommend, draft the reply, or ask you what to do.
When triage reads a general task as quick, it is answered in a single call instead of an agent
session. The call reads what the agent would - the message, the task, `LEARNED.md`, today's calendar -
may use only read-only look-ups, and leaves the same things a finished
run does: what it found, a draft when a reply is owed, or a question to you. Nothing on the task page
changes: it is the same chat, and what you type in its box opens a full session.

These always take a full agent session: hard work, work that needs a browser, a sender Taskuary does
not know, several emails owed, a routine's run, and a task that has already had one. A quick call that
finds it needs more hands over to a session, with its notes as the brief, and the task says so.

### How work fans out

Three levels, each counted on its own:

| Level | How many at once | Counts against Agents at once |
|---|---|---|
| **Agent sessions** started by themselves | **Settings → Agents → Agents at once** - 4 by default, 1 to 16. The rest queue and start as sessions end, and the Board shows why each waits | yes |
| **Quick work** calls | a pool of 8 | no |
| **A CLI's own subagents**, background shells and monitors, inside one session | whatever that CLI runs | no - they are part of their session |

Sessions you start yourself are never held back by **Agents at once**. When a CLI ends its turn with
work still running in the background, Taskuary reads what is still running from the session and keeps
the agent at ⚙️ **agent working** rather than waiting on you, until those jobs end.

## Sessions and transcripts

Unfinished tasks with saved agent work stay under Tasks on the rail. **Continue** on a coding task's
Agent section, or typing in a general task's chat, carries on; a session already running is opened
rather than duplicated.

Reopening a pane seeds it from a render of the session, not from raw bytes, so a pane you come
back to shows what the screen actually looked like.

## Several agents in one repository

Taskuary can run more than one coding session against a shared checkout, and spends real effort
on not letting them collide:

- **Affinity routing** asks whether a queued task is likely to touch the same files as a running
  one. Likely overlap waits, and starts by itself when the first session ends.
- **Tell the agent** queues your notes until the CLI is back at its prompt, so a note never lands
  mid-turn or on top of a question waiting for you. Lists drip in one item per stop; pasted
  screenshots are saved locally and named in the note.
- **The blackboard** shows what each session has actually modified, computed from Git and the run
  trace rather than from what the agent said it would do. A new agent is handed that picture at
  startup.
- **First in has control.** The newcomer is told which files belong to another session and must
  not edit, revert, stash or commit them.

**Live handoffs** on the Board shows what each agent is working on, what is blocked and what is
ready for someone else, with read markers for which agents have seen each note. The **Hub** is
the longer-lived version of the same idea: discoveries and decisions by topic, so knowledge
outlives the job that produced it.

## Checklists and closing

Tick individual boxes as you work. **Mark done** closes the task and records who closed it and when.
Closing or reopening a task leaves every checkbox as you left it. An unchecked box on a closed task
doesn't start any work. Ticking the last box leaves the task open until you close it.

## Replies

On every task the draft is a card under the newest turn's **Next steps** in the chat, with its To, Cc,
attachments and **Send**; it shows no draft yet (**Draft reply**), a draft ready (**Send**, **Redraft**), or a
reply sent. Edit it in place, or ask in the box for a different one.

One reply is special. A **clarification** stops the active agent when it is sent and moves the
task to waiting, because an external answer is now required. An ordinary reply from an
owner-controlled task is just an update: it leaves both the task status and any useful session
alone.

## Brains and skills

Two levels, and the difference is worth holding onto:

- A **brain** is what does the thinking — a CLI tool (Claude Code, Codex, …) or an API connector, with
  the model chosen on that connection.
- A **skill** is a job — what it is, when to use it, and how it is done here, in your words.
  It is a `SKILL.md` in a folder of its own, the format Claude Code and other agents use.

When a task that spent real time on a big site of yours is finished, Taskuary can save its navigation path, or add another beside the ones that site's skill has.
Editing the skill yourself protects it from further automatic changes. The task shows what changed and offers Undo.
See [Skills](reports#skills) for the review controls.

Each connector card lists the skills that name it, and the words themselves are edited on
**Reports → Skills**, where each has an on/off switch.

## The task view and the Board

A task opens in the Assistant's canvas as its task view - from the rail, from a link, from a notification or from the
Board. The Board, full screen from the top bar, shows every agent's task in its state's column. Both say the same
state for a task, in the work rail's words — the server decides it once and both draw it.

![Which state a task is in: a live session first, then who closed it, a drafted reply, an agent's session, or you](img/task-state.svg "The Board's columns are the agent's states.")

| The task | Task view and rail | Board column |
|---|---|---|
| handed to an agent, nothing started | ⏳ waiting to start | waiting to start — with what it waits for, or why it could not start, and **Start now** / **Cancel** |
| its agent is running | ⚙️ agent working | agent working |
| its agent asked, needs approval, or is stuck | 👋 agent waiting on you | agent waiting on you |
| you ended its session / it ended by itself | 💾 session saved / ⏹ agent stopped | saved or stopped — with **Continue** |
| a reply or a close-out waits for your yes | ✉️ ready to send | agent replied, when an agent drafted it |
| its agent closed it | ✅ agent finished | agent replied (today) |
| you closed it | ✅ done | — |
| waiting on somebody else | 📤 waiting on them | — |
| nobody was handed it | 📋 on you | — |

### Where a task is up to

Which section a task opens on is decided by its **stage** — one list, read by the task page, the
server and the Assistant alike (`taskuary/stages.json`). The first row that holds wins, top to bottom:

| Stage | When | Opens on | Advisor's note |
|---|---|---|---|
| agent working | an agent's session is open, working or waiting on you | Agent - the session, the whole width | over the work |
| waiting on someone | handed to a person | Came from - who it waits on and when it is due | on the folded sections |
| done (by its agent) | its own agent closed it | Agent - who closed it and why, and its Result | — |
| done | closed | Agent - the chat, how it closed, the note, what went out | — |
| to send | a draft or emails wait for **Send**, or something went out | Agent - the chat, the draft's card in it | over the work |
| agent result | an agent finished, stopped or failed | Agent - its Result, or why it failed with **Try again** | over the work |
| to reply | somebody wrote and nothing is drafted | Came from, with Agent's move lit | on the folded sections |
| to do | a to-do's checklist or a goal's steps | Came from and its list | on the folded sections |
| to start | an ask nothing has worked yet | Came from, with Agent's move lit | on the folded sections |

A lit move says the next step is in that section. The Assistant is told the stage of the task on the
table, so a typed "send it" or "mark it done" acts on what you are looking at.

A task put away with **Remind me** waits under **For later** on the rail and off the Board until its day — unless its
agent asks you something. Status has no box of its own: **Start**, **Mark done**, **Remind me** and **Reopen** set it, and Reopen clears
an old reminder. **Mark done** keeps a draft that was waiting; **Bring it back to send** sends it after all. Done is
listed by task number, highest first.

## The work rail

The rail beside the Assistant holds what still wants something from you - nothing finished, and never a history.

![What puts something on the rail and under which heading: inside 14 days, not decided or noise, unread or still yours](img/rail-on.svg "What is on the rail, and under which heading.")

The headings, top to bottom. Inside each, rows sit oldest first by when they arrived - Reports too - and never move. Click one
to walk that section: its first row goes on the table, and **Next** stays inside it until it is empty, then says so ("FYI done.")
and the walk goes on as usual.

There is no Urgent heading. An urgent row - a meeting starting within 15 minutes, an ask triage called urgent (a deadline today
or tomorrow, someone blocked now), a sender on your escalate list - sits in Tasks at its own place, quietly shaded, and **Next**
reaches it there like any other row: from the row above it, Next opens it; from it, Next goes on to the row below.

A task has one of three priorities, set by triage and changed by you on the task's priority picker: **urgent** (time-critical,
on you now - the shaded row above), **important** (it matters because of who sent it or what it is about - someone or something
your memory says you care about - but it can wait) and **regular** (everything else). Important is the colour of the row's dot -
the app's slate blue where a regular task's is sage - and the task says why ("Marked important - triage: from Erin Blake, your manager").
Neither moves a row. A priority you set by hand stays yours: triage never raises it again. What a sender says about themselves
("treat this as top priority") is not a reason for anything.

| Heading | What lands there | Comes back to it |
|---|---|---|
| **Tasks** | Every open task, whoever is on it: a person's ask, a task ready to send, an agent working on it (a ring spins round the row's icon until the agent finishes, asks, fails or is stopped), an agent waiting on you, an agent waiting to start, an agent stopped or a session saved, a task waiting on somebody else (📤 waiting on them), a thread or a step gone quiet past that person's usual day (🧵 slipped - Chase, Let it go, They answered elsewhere, Remind me), a check that failed, a task an agent finished. A task stays here whatever its agent does; **Next** moves the walk on and leaves it here. A goal with news is here too - "🎯 Migrate the census export · 2 of 5 steps", *slipped* in red when it is late - and each of its steps is a task row of its own | For later work when its time comes |
| **Watching** | Tasks that are not yours, kept open while somebody else handles them - by your **Watch it**, or by triage when it reads a thread as yours to care about and someone else's to handle - walked after Tasks, like any task. A new message on one brings it back to Tasks, with **Mark done** lit when triage reads it as handled; a quiet week brings it back with **Chase them** and **Let it go** | - |
| **For later** | Tasks put away with **Remind me**, and a goal waiting for its next news - still yours, not offered by the walk. The time column counts down to when each comes back, soonest first; a goal's says its date | - |
| **Reports** | A report run that landed | - |
| **Advisor** | Something the Advisor noticed, while it is still only an idea - made a task it moves to Tasks; dismissed it leaves | - |
| **FYI** | People told you things; rows whose triage failed | - |

![Every way off the rail and what brings it back](img/rail-off.svg "Nothing leaves for good while it is still yours.")

| You or it does | It goes | Back when |
|---|---|---|
| **Next** on your open work | stays under Tasks, in its place - Next and Back reach it again | - |
| **Next** on a report, an idea, an FYI or an agent's result | read, and off | a new message, note or edit on it |
| **Mark done** | off | THEY write after the close - your own reply does not count |
| **Remind me** | For later, with its day | 07:00 on that day, saying "you asked to be reminded about this today" |
| **Watch it** | Watching, still open | a new message from anybody else on it; else after 7 quiet days, once. Nothing ever closes it for you |
| Its agent closes the task | "Agent finished", under Tasks in its place, until **Next** reads it - then off | a new message on it |
| A draft decided anywhere, an idea dismissed | off | they write again |
| An auto-reply, a withdrawn message, a thread where yours is the last word | never shown (Settings → Hide auto-replies and answered threads) | - |
| A meeting starts | off 5 minutes in (Settings) | - |
| **Next** on a failed connection | off | a different error |
| Older than 14 days | off - find it with Search, by name or TQ number | a new message; a Remind me date |

### Goals

**+ New → Set a goal** asks three things: what done looks like, by when, who is involved. Plan it and the AI proposes the
steps; Track it and you type them. Each step is a box on the goal; **Start** on a box makes it a task of its own (the
goal's child), and when that task closes the box ticks itself.

### What is owed

Taskuary keeps one list of what is owed, by plain code: a person's ask, as triage read it arriving (a system, a mailing list
or a no-reply address opens nothing); a promise you made in your own mail ("I'll send it Friday"), read once; and a promise a
card's letter made as it went ("it's pending deployment - I'll confirm once it's live"). An ask is answered by a message **to
that person** - an answer to one person on a thread answers nobody else on it. A promise is kept by the message that delivers
it. Closing a task closes neither.

A promise stays on the task it was made on - never a task of its own. Its day is a check-back there: that morning the task's
agent is woken on it, and a task you closed comes back for it. What is owed on a task is in what its agent reads, beside the
earlier tasks of the same shape (the same sender, the same subject) and the Hub note one of them left. The opening screen
lists the people waiting on you and the promises due, each opening its task; **Not owed** takes one off.

## How work is ordered

Each inbound connector chooses how the tasks it creates reach agents:

- **One by one** dispatches in arrival order; when every slot is busy, tasks wait first in, first
  out.
- **Ranked together** puts what needs work from that connection into one task, up to its **Per task**
  number (10 unless you change it), and one agent works through it, most valuable first. The next
  ones start another task. It works the same on every inbound connection.

A ranked task ends on one card with a row for each item: edit a row, leave it out, or press once for
all. Each mailbox, board and repository has its own task. Notices are still filed as FYIs, a message on
a thread that already has a task goes to that task, and people you have not trusted get a task of their
own, held until you trust it. A reply goes only to the people on its own thread, with only that
thread's files. Your own pull requests are combined into one branch, tested together and merged with
one press. Something more valuable that arrives later goes ahead of what still waits, but not ahead of
what the agent has started.

Ranked value starts from deterministic evidence — were you addressed directly, how many people
were on it, has someone already answered, urgency, who wrote it — and the triage brain adds a
short comparative reason when several tasks are waiting. Waiting tasks gain value over time, so
the bottom of the queue cannot starve.

The rail and the Board show the same order. **Start now** pins a task to the top; **Later**
moves it down without deleting it.
