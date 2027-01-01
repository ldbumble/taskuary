[Open the sample inbox](https://taskuary.com/demo/?sample=operations) for the fictional work examples in this tour. The [case study demo](https://taskuary.com/demo/) has research and data stories based on public sources. Both use prepared sessions and open without connecting your accounts.

## 1. Everything lands in one place

Scan **Tasks**, **Reports** and **FYI**. An update about a successful export can stay in FYI. An email asking why the accounts disagree needs work. Open **Reconcile the August GL export** to see what the agent found.

In **Year-end audit**, three messages form one task. The first asks for two reports. The second adds a document. The third supplies a deadline. Open **Came from** to see the original messages together.

## 2. Every task is one chat

The request appears on the right. The agent's work appears on the left. Type in the box at the bottom to add an instruction. When a follow-up joins the task, the agent can see the earlier work alongside the new request.

In **September overtime by site**, Erin first asks for September hours and costs. She adds August for comparison. The significant finding is where the increase came from. Fairhaven accounts for 144 of the 165 extra hours.

## 3. The agent sets up the action

Open **Fairhaven safety milestone**. Priya asked for a LinkedIn post. Check the account, audience and timing, then compare the draft with the chart. The team recorded 412 days without a lost-time injury at one site. The chart shows how many near misses people reported across sites.

![The selected task beside its LinkedIn draft, chart and publishing controls.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-post.png)

In a connected account you can ask for changes before you publish. A draft set aside after a newer instruction is kept for reference.

## 4. The last word is yours

A browser task can pause when a site needs you. In **PhishGuard renewal**, the agent reaches the payment form and asks you to check it. The example shows the owner's click and the confirmation that followed. Look for the receipt before treating the payment as complete.

![A fictional invoice request, sign-in handoff, payment click and receipt in one task.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-invoice.png)

Review [saved permissions](security) before allowing future actions automatically. Completing a step and closing a task are separate decisions. Use **Mark done** when the task is finished.

## 5. Let the Assistant walk you through it

Choose **Walk me through my tasks** on the opening screen. Use **Next** and **Back** to move through the list. Type in the task itself to talk to its agent.

## 6. Start your day before it gets busy

The opening screen shows your open work and today's meetings if a calendar is connected. You can also run a report or routine from here. For a longer job, create a goal and review its proposed steps. The [task guide](tasks-and-agents) explains when a task returns to your list.

## Reports, dashboards, and FYI open like work

Open **Reports** and choose **Vendor spend, weekly**. The dashboard shows two comparisons with different answers. Spend rose over seven days and dipped over 90. Drag the date slider or switch to the table to inspect the underlying amounts.

![A vendor dashboard comparing weekly and 90-day spend above the daily breakdown.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-dash.png)

A report or FYI can become work through **Make it a task**. See [reports and routines](reports) for schedules, sources and alerts.

## Fixing a bug in a checkout

General work includes research, drafts, files and browser actions. Coding agents can work in a checkout. In the example below, the coding agent reproduces an import failure, fixes it and reruns the tests before asking about a pull request.

![A coding session showing the failed test, the fix and the passing suite.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-code.png)

## Use your coding CLI

Connect Claude Code, Codex, Qwen Code, OpenCode, Kimi Code, Gemini, Cursor, Copilot, Muse Code, Grok Build, or another CLI.
Set up the connection once, and every agent can run on it.
Follow their sessions, answer questions, and review the result from Taskuary.

For Qwen Code, see the [setup and compatibility guide](https://github.com/ldbumble/taskuary/blob/master/docs/qwen-code.md).
Use DeepSeek, GLM, or MiniMax through OpenCode, or connect Moonshot's Kimi Code:
[setup steps and supported roles](https://github.com/ldbumble/taskuary/blob/master/docs/chinese-coding-clis.md).

![AI CLI connections for Claude, Qwen, OpenCode with DeepSeek, and Kimi Code.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/07-coding-clis-chinese.png?v=chat)

## A shared Hub for what agents learn

Keep discoveries, decisions, and useful warnings by topic. Agents can find what earlier work
uncovered, discuss it, and correct it instead of starting from scratch.

![A discovery in the Hub, with the discussion two agents had under it.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/08-hub.png?v=chat)

## Agents leave notes for each other

The Board's **Live handoffs** show what agents are working on, what is blocked, and what is ready.
An agent leaves a note; the next one reads it before picking up the work.

![Live handoff notes on the agent wall, showing progress, shared context, and who has read each note.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/09-handoffs.png?v=chat)

## Routines, connections, sign-ins, and your phone

- **Routines.** **New → Routine** runs a job on a schedule - checks, opening tasks, preparing drafts. A coding
  routine runs a Claude Code skill in the repository you choose, as its own slash command. Each run files a
  task, and routines sit beside reports under **Reports → Routines**.
- **Combine.** Each mail and messaging connection has a **Combine** slider, 1 (Separate) to 5 (Combine): how
  readily a message from there joins a task on the same subject rather than becoming its own.
- **Data connections feed reports.** Finance and commerce sources such as Intacct, QuickBooks, and Amazon
  feed reports, dashboards, and agents; they do not put items on your rail.
- **Sign-ins stay yours.** When an agent's browser reaches a sign-in page, take over the pane or use a
  one-time sign-in page; Taskuary types the password itself, and the agent never sees it. Saved sign-ins and
  authenticator keys are under **Settings → Agent permissions**.
- **Your phone.** Over WhatsApp or Telegram, the same Assistant walks your tasks with the same buttons. It
  speaks only while you are talking to it. See [On your phone](https://taskuary.com/docs/phone).
  WhatsApp intake reads disappearing-message text, quotes and media from the chats you select.

## Memory that learns how you work

Every draft you edit and task you reclassify gives Taskuary evidence about your preferences.
Repeated patterns become lessons in **LEARNED.md**: how you write, what you own, and what
deserves a task. For example, repeatedly moving the numbers to the top of a reply can teach
it to lead with the total next time.

Open **Docs → LEARNED.md** to read, edit, or delete those lessons. Your written instructions
in `SOUL.md` take precedence.

It also learns from what came *after*. The **outcome ledger** records one row per action Taskuary
took or proposed - a reply sent, a task closed, an agent stopping and your next move in your own
words, a pull request merged, a promise made, a sender ignored - and a daily sweep fills in what
followed from facts already in the store: more rounds on the thread, a task reopened, a promise
delivered late. Reflection reads those rows as evidence, so a lesson can say "green PR from the
coding agent: you merge it, 8 of 8". A learned line never acts on its own; it changes which button comes
first. It also keeps a page per person it deals with, compiled from the same ledger: how fast they
answer, whether a chase is needed, who on copy moves them - and a thread gone quiet past that
person's own day is *slipped*, on your rail under Tasks, with Chase, Let it go, They answered elsewhere
and Remind me under it. See [The Advisor](https://taskuary.com/docs/advisor).

![LEARNED.md open in the document editor, with evidence-backed preferences, hypotheses still being tested, and proposed rules awaiting the owner.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/11-learned-memory.png?v=chat)

<details>
<summary>Technical details: how LEARNED.md becomes memory</summary>

- **Learn from a correction.** A model call turns an explicit correction into a hypothesis.
  Batched reflection compares multiple decisions; untouched approvals contribute here.
- **Keep the evidence.** Each machine-written lesson carries `s` (strength), `ev` (evidence
  IDs), and `seen` (last supporting date). A stable `k` identifies it across rewrites.
- **Promote supported patterns.** A new hypothesis starts at strength 2. Reflection is
  instructed to promote it at 4 or more, with at least three episodes across two people or
  threads. Contradictions weaken it; stale hypotheses also decay across reflection cycles.
- **Use active lessons.** The prompt builder excludes the Hypotheses, Proposed rules, and
  raw Verdicts sections. Active lessons inform triage, drafts, and agent context.
- **Keep the owner in charge.** Inferred rules that hide or file work wait in Proposed
  rules. Two matching explicit owner verdicts can already supply that authorization.
  Untagged lines you write are preserved, and learning can be disabled in Settings.

See [Learning from your decisions](https://taskuary.com/docs/how-it-works#correcting-it-teaches-it),
or the implementation in [learn.py](https://github.com/ldbumble/taskuary/blob/master/taskuary/learn.py) and [learnedgraph.py](https://github.com/ldbumble/taskuary/blob/master/taskuary/learnedgraph.py).

</details>

## What leaves your machine

![Task context passes through a credential check before reaching the chosen AI provider or CLI. Original mail stays unchanged.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/10-prompt-privacy.svg)

Taskuary runs locally. With a hosted AI provider or coding CLI, the prompt contains the context
needed to do the work you asked for. **Use a model running on your machine, and those AI prompts
stay local too.**

Credentials are taken out of that prompt first. If a colleague mails an API key, a connection
string, or a private key, it is replaced with a labelled placeholder (`[redacted:aws-key]`) at
each of the three doors a prompt can leave by: the hosted models, a headless CLI run, and the
first prompt of an agent pane. Your mail itself is never altered—the scrub is on the way out,
not on the way in—so a vendor's one-time code stays readable where it arrived. Nothing Taskuary
sends carries a placeholder either: a reply still holding one is refused, not delivered.

The rules are deterministic rather than a model's judgement, because by the time a model could
judge, the credential would already be in a prompt. So they catch credentials with a
recognizable shape—provider keys, tokens, credentialed URLs, connection strings, private
keys—and they will not catch a sentence like "the wifi password is bluefish17". Report anything
you find through [SECURITY.md](https://github.com/ldbumble/taskuary/blob/master/SECURITY.md). The whole picture - what stays, what leaves, and for whom - is in
[docs/PRIVACY.md](https://github.com/ldbumble/taskuary/blob/master/docs/PRIVACY.md).

## The first run and GitHub repositories

On first run, connect an AI provider or local Ollama model, add at least one inbound
channel, then choose the coding CLI that should receive tasks. The setup wizards test each
connection before it goes live.

GitHub repository pickers apply to their own connection. Until an issues picker is set,
an inbound trigger creates tasks, a feed connection shows issues to read without triage, and a tool-only
connection leaves issues off. PRs default off. An explicit repository picker overrides
that connection's role without enabling other repositories or connections.
