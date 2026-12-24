Reports are how Taskuary reads the systems you work in. The Advisor is a report with a different
job: instead of filing what it read, it decides whether any of it is worth your attention. They
share one builder, which is why they share one page here.

## A report is a pipeline

One report is one saved configuration under **Reports** - the sidebar's button, browsed in the canvas - built in four steps.

| Step | What it decides |
|---|---|
| **Pipeline** | The title, the sources it reads, and the one prompt that reads all of them |
| **Test & preview** | Test calls a single source; Preview runs the whole pipeline, AI pass included, filing nothing |
| **Where each run goes** | The route card: show it under Reports, alert and send, each every run, ask the AI, when a rule trips, or never - and, under a Reports line that waits on a condition, whether triage judges the run when it fires |
| **Schedule & save** | How often it runs |

Sources at the top, one prompt at the bottom. Every source runs on its own connection and query,
the results are stacked under labelled headers, and the prompt sees all of them at once. One
source failing is named in the bell; the others are filed and sent as usual.

:::rule Connections owns the credential, Reports owns the question
You do not configure a connection here. A source names the connector card its credentials live
on. That separation is why the same database can answer five different reports without five
copies of its password.
:::

## Sources

A source card carries a type, an optional label, whatever that type needs to run, and a row cap.
The type picker is grouped by where the data lives: this computer, files and sheets, databases,
AWS, Azure, Microsoft 365, monitoring, corporate systems, the AI itself, the web, and Taskuary's
own data.

Four things are worth knowing:

- **label** is how the prompt refers to that data. Two queries against the same database are two
  sources, and without labels the prompt cannot tell them apart.
- **my own system** says the source reads a system you own. It starts on for databases and corporate
  systems like Intacct and QuickBooks, and off for news, the web, social timelines and REST
  addresses. A report whose every source is on is trusted, and so are the tasks it opens; one source
  off makes it a stranger's. See [Security](security).
- **max rows** is blank by default, and blank means 200 — a cap nobody chose. When a run is
  capped the headline says so, so the AI can never describe a truncated slice as complete.
- **Test — show me the data** returns the exact text a scheduled run would hand the prompt. Use
  it before assembling the rest of the pipeline.

Drag cards to reorder them; duplicate one to ask the same connection a second question.

### Reading web pages through Monid (optional)

A **Reader** source fetches a public page as Markdown, through Jina by default. To fetch through Monid
instead, connect the **Monid** card (Connections → Agent tools) and choose **Monid (pay per call)** on
each Reader source that should use it - in report JSON, `"reader_backend": "monid"` on the `reader`
source. It spends from the Monid wallet with the card's key, and stops when the card is off. Reader
sources and Jina Reader tool calls you already have stay on Jina. See the [Monid docs](https://docs.monid.ai).

## Letting the AI write the source cards

A source card asks you to know things first: which of thirty-odd types your data sits behind,
what that type's config keys are called, and the query language of whatever is on the other end.
Nobody remembers that a GL entry's amount is `AMOUNT` but a bill's is `TOTALENTERED`. So you can
describe what you want instead, in three places:

| Where | What it writes |
|---|---|
| **Describe the report you want**, top of Reports | A whole report — type, query, prompt and schedule — dropped into the builder |
| **let AI fill this in**, on any source card | That one card, in the type it is already set to |
| **Describe what the Advisor should keep an eye on** | Every source the ask needs, plus the instruction to judge them by |

Four things keep this from being a wish machine:

1. **It may only choose a type whose connection actually exists.** The catalogue is built from
   this install's live connectors, so it cannot answer "connect to Salesforce" — only tell you
   that nothing here reaches Salesforce and what you would have to connect.
2. **The config keys come from the executors' own docstrings**, so a composed card cannot drift
   from the keys the code really reads.
3. **It reads the real schema before writing a query** — an object's field list, a table's
   columns, which `LOCATIONID` the site you named actually has. Up to three look-ups per ask,
   each a real call whose result goes back to the model.
4. **It is allowed to say it does not know.** Questions come back as questions, at most three,
   each answerable in a few words. A guessed `WHERE` clause on a finance report is silently wrong
   forever; a question costs five seconds.

Everything it writes is checked before you see it: a real type, a connected one, and the keys
that type needs to run at all. Nothing is saved — a composed card lands in the boxes you would
have filled in by hand, and **Preview** runs it for real so you look at actual rows before
anything is scheduled.

## The AI pass

The prompt at the bottom of the pipeline turns rows into prose. Leave it empty and the raw rows
file as they are.

- Write a concrete instruction — "Summarise spend by site; flag any vendor above 10k or new this
  month" — not "summarise the data".
- **Brain**: the AI that sorts your mail writes it by default; any connector with a saved key can be picked
  per report. A saved pick that has lost its key stays visible and disabled rather than silently
  vanishing.
- With a prompt set but no AI connector active, the raw data files and the builder says so.
- A summary that fails, or comes back empty, is a failed run - the report exists for the summary.
- When one column is a measure worth plotting, the model that just read every row says so and the
  run hands back a bar chart beside the text.

## Explore Taskuary at a glance

Open **Taskuary at a glance** under Reports. Its cards use saved records from this installation. Choose a date range or drag the slider. The channel filter applies to sources with a channel column. **Waiting on you** reflects open work at the time of the run, regardless of the date range.

- **Inbox activity** shows when each channel was busiest. Choose a cell or the peak to inspect its messages. Longer ranges group several days per column.
- **Agent outcomes** compares the chosen period with the preceding period of equal length. Select a bar to inspect its sessions. With all dates selected, or without earlier records, only current totals appear.
- **Recently completed** groups finished tasks by day. Collapse a date or select a task to open it.

When creating a dashboard, try asking for “a heatmap of messages by channel, a comparison of agent outcomes with the previous week, and a timeline of completed tasks.” Each view needs a dated source. Use **Table** for exact chart values.

## Where a run goes

Every report has one route card: four lines, and each line is **every run**, **ask the AI** (a
sentence the judge answers yes or no to), **when a rule trips** (a number or words - no AI), or
**never**.

![When a report runs: app start, its own clock, Run due now, or run by hand - one run at a time, and a switched-off connection fails the run](img/report-runs.svg "A manual run is extra: it never uses up the schedule.")

![Where a run goes: a failure goes to the bell; otherwise each line of the card answers every run, the AI, a rule, or never](img/report-goes.svg "No answer from the judge counts as yes.")

| Line | every run | ask the AI | when a rule trips | never |
|---|---|---|---|---|
| **Show it under Reports** | A row under Reports | A row when the judge says your sentence holds | A row when the rule trips | No row: a task, or nothing |
| **Alert** | Reaches you right away on your channel, no Review | When the judge says so | When the rule trips | Never |
| **Send** | Out to its people, through Review unless set to send without asking | When the judge says so | When the rule trips | Never |
| **Triage** | Triage judges the run: whether it needs a task | When the judge says so | When the rule trips | Never - the default: a row, never a task |

| Rule | Trips when |
|---|---|
| anything came back | at least one row, or the headline's number is above 0 |
| nothing came back | no rows |
| fewer than N · more than N | the headline's number - rows, or the total a money report leads with |
| it mentions · it never mentions | the words, anywhere in the result |

- **Send it somewhere** — email, Teams, Telegram, WhatsApp, iMessage or Discord. It waits on
  the task for approval by default. "Send it without asking" is the one place in Taskuary where
  that gate can be switched off, and it is deliberate.
- **Who gets it, asked in the chat** — "send this report to gail@northwind.example every run"
  brings up the report with that address in its **to — who gets it** box, ready for your Save; the
  Assistant never saves a send for you. A name works when exactly one person by it has written to
  you. When it is not sure who - nobody by that name, or two people who share it - it asks you one
  question and fills in nothing.
- **Let triage judge it when it fires** is a switch under a Reports line that asks the AI or waits
  for a rule, and it is off unless you turn it on: most reports are news to read, and a daily summary
  never reaches triage. On, a run that meets the condition goes to triage, which reads it against
  `TRIAGE.md` and the report's own **Make it a task when…** sentence and decides whether it needs a
  task - a bug found, a job that did not run - or is a row to read. Nothing is made for what an open
  task already covers. A triage condition set apart from the Reports line's is kept, and the card says so.
- **A run about a task you already have** never becomes a second task and is never put on that task:
  it stays a row under Reports, and the task gets one note that the report mentions it - one a day
  per report.
- **A failed run** is in the bell, top right, and nowhere else: no row, never a task, never an alert,
  never sent to anyone. It clears itself when a run works again. A send or an alert that did not go
  is in the bell the same way, until the next one goes.
- **A mute** covers the alert and the morning brief as well as the rail.
- **Who judges** is one setting for every report, under Settings › How mail is sorted › Where runs
  go; blank means the brain that writes the report. **try it on the last 5 runs** shows what the
  card would have done, without posting anything.

Under each report row, the last run shows what it read, what came out, and the error when it
failed.

## Schedules

Pick one or more: every N minutes, daily at `HH:MM`, a five-field cron, or on app start. No
clock at all means the report runs only when you press Run now, and its row wears a red border that says so. A slot missed while the app was closed
fires once on reopen. Reports have their own clock: turning the mail poll or the startup
catch-up off does not stop them.

| Button | What it does |
|---|---|
| **Run due now** | Every report that is owed, and nothing else |
| **Run now** on a row, or top of its builder | That report, now. It does not use up "once a day" or move the next slot |
| **The switch** on a row, or top of its builder | Takes the report off its clock, and puts it back on. Off, it still runs when you press Run now; saving an edit never switches it back on |
| **Remove report**, top of its builder | Removes it at once; **Recently deleted** on the shelf brings it back for 30 days |

Run now and the switch sit on the report's row on the shelf and again at the top of its builder,
beside Remove report - the same buttons, doing the same thing. A dashboard's are on its row; a
routine's own page carries its Run now and its switch.

Ask the Assistant to "run it" or "pause it" with a report's builder open and it presses that
builder's own Run now or switch, and you watch it happen in the chat.

A scheduled run that fails is tried again at its next scheduled time, never in between. A report runs one at a time; a second
Run now while it runs is told so.

:::note Once a day means once a day
"At most once a day" caps the scheduled runs of the whole report. If the 08:00 slot has already
produced today's run, opening the app at 09:00 does not produce a second one.
:::

## The Advisor

The Advisor is a report of type `assistant`. It runs on its own schedule and when the app
opens, and it posts an idea on the rail **only** when it finds something worth saying: an unanswered
reply, context for an upcoming meeting, a task gone quiet, a pattern across incoming work, or
something in the systems it watches that does not look right. Each suggestion names its evidence
and carries the same words everywhere it shows up - the Assistant chat, the work rail
and your phone. What it reads, its two clocks and the outcome ledger it learns from are on
[The Advisor](advisor); this section is the report that runs it.

| Word | What it does to the idea |
|---|---|
| **Make a task** | A task on your own list; no agent starts. If triage already opened one for it, that task is the answer - never a second. |
| **Send to agent** | An agent takes it - a coding or a non-coding one, as its kind says. |
| **Remind me** | Put away until the day you pick; it comes back that morning. |
| **Not for me** | Put down: the Advisor does not raise it again, reworded or not - only something new on that thread brings a follow-up back. |
| **Next** | Move on; the idea stays as it is. |

Marking the row done on the rail puts the idea down as handled. An idea never reopens a task that
is already done - new work it notices becomes a new task, carrying what it saw.

Its pipeline is itself, so its Pipeline step looks different from every other report:

- **Systems and data views to check** — source cards owned by this check alone. Anything a report
  can read belongs here, and no saved report needs to stand behind it: the Advisor pulls each
  one silently and files no intermediate report.
- **…and pull these saved data views too** — existing reports it should also read. A report can
  stay switched off as a standalone schedule and still be pulled here.
- **What should the Advisor surface?** — one instruction over all of the above plus its own
  view of your work.

Every post records what it reviewed and leaves a note for its next check, so it does not research
the same silence twice or repeat a suggestion you have seen or put down. Each Advisor report keeps
its own ideas: one report's open idea never silences another's.

Four things shape it:

- `COUNSEL.md` in About you → Docs — how it speaks, and how readily it takes a position.
- The **Advisor** report — what it watches, its schedule, its model.
- **Settings → Advisor** — thresholds such as how long a reply or task must be quiet.
- **The outcome ledger** — what came of what Taskuary did: a reply that got more rounds, a close
  that reopened, a promise delivered late, your own next move after an agent stopped. Resolved
  once a day from the store's own facts; reflection reads it as evidence. See
  [Three brains, one voice](how-it-works#three-brains-one-voice).

Delete the Advisor report to switch it off. Its **Preview** shows exactly what a run would hand
the model, which is the fastest way to find out whether a watched source returns what you think
it does.

The morning brief is a separate report of type `digest`: it writes `DIGEST.md` and opens on the
morning card daily. Deleting that report turns the brief off.

### Ideas it raises

Beyond what it watches, the Advisor looks at the shape of your own work and occasionally raises
an **idea**: a system your mail keeps naming that nothing here reads, for instance - at most one
such system per run, and never one it has raised before. The app's own health (a report failing
run after run, a connection erroring) is raised the same way, and counts toward the post's
lines like everything else.

## Routines

A routine is a job that writes or keeps state - posting bills, bumping dependencies, driving a
portal - rather than a check that reads. **Every run of a routine is a task**, whatever started
it: its schedule, **Run now**, the assistant, or you from your phone. The run never becomes a row
under Reports and never goes through triage; its agent works it like any other task.

- A run that did its job closes its own task. With something for you to read - a table, a file, a finding - it stays under
  Tasks until you press Next; with nothing new it leaves your list. One that waits on you, was only partly done, or that you
  wrote on stays open. The next run opens the same task again.
- A routine runs on the assistant, or on the coding agent when it has a folder to work in.
- A routine with a **folder** (`cwd`) runs in that folder. If the folder is gone, the task says so
  and nothing starts.
- A routine runs on the **same brain as your general agents** (Settings → How mail is sorted →
  General agent), on its main model. For a hard job, the editor's **Model** row picks a stronger
  model from that CLI's own list and an **Effort** level - only the levels that CLI and model take
  (Claude Code's `--effort`, Codex's `model_reasoning_effort`). A CLI with no effort setting shows
  no Effort box; an effort it cannot take is left out and the task says why. The task's header
  says what it **Runs on**.
- One run at a time: a scheduled run that comes round while the last one is still working is not
  started, and **Run now** takes you to the run that is. A run that is only waiting for your yes
  does not hold the next one back.
- The task shows where it came from: the routine's mark, **Routine · its name** and
  **Started by** - its schedule (with the clock, e.g. "Mondays 08:00"), you, the assistant, or your
  phone - in the header and under **Came from**, with a link back to the routine.
- **A mail can start it.** Describe, in words, the mail that should start it under **Start when a
  mail like this arrives** ("a vendor sends an invoice for something we ordered"). Triage is shown
  every such routine beside your skills; when a mail is one, that routine runs and its run is
  the mail's task, with the mail filed on it. Its steps read the mail as `{{mail.from}}`,
  `{{mail.subject}}` and `{{mail.body}}` - as data, never pasted into a query. Approvals work as on
  any run. A routine that hands to an agent is not started by a sender who may not start one by
  themselves; that mail becomes a task of its own that says which routine it matched.
- A new routine's first scheduled run is its next slot - saving one on a Wednesday does not run a
  Monday job straight away. **Run now** runs it now.
- A run of steps with nothing waiting on it is done when its last step runs; a draft it wrote
  waits on its own task, which the step names.

### Rules as code: a script step

A rule that is the same on every run - a threshold, a match between two lists, arithmetic over
rows - does not need a model to re-judge it each time. Add a source step of type **Python script
on this computer**: the script reads the earlier step's rows on stdin, prints JSON rows (or CSV,
or plain text), and an **AI judgment** step after it reads what it printed.

An example: step 1 reads the open invoices from an export, step 2 is the script that adds a 2% late
fee to every invoice more than thirty days old, step 3 asks the AI which customers to write to.

```python
import json, sys
rows = [json.loads(line) for line in sys.stdin if line.strip()]
print(json.dumps([{"invoice": r["invoice"], "fee": round(r["amount"] * 0.02, 2)} for r in rows if r["days"] > 30]))
```

- Paste the script into the step, or point the step at **your own `.py` file**. It runs with
  Python's standard library, in an empty temporary folder, for at most its time limit (120 seconds
  unless you set another, 900 at most). A non-zero exit fails the step, with the script's last
  error lines as the reason.
- **Only what you saved runs.** Nothing an earlier step read is ever pasted into the script or
  its path - it arrives as data on stdin. The script is not an agent tool: no agent's call can run
  one. The Assistant cannot create or change one for you; it opens the editor, where you read the
  script before saving. A repair after a failed run never rewrites a script by itself - it waits
  for your yes.
- When the composer drafts a routine from your words and a rule fits, it writes the script for
  you; you read it in the editor before you save.
- An agent that wrote a script while doing a job you will have again can offer to keep it: a
  **Save this as a routine** card with the script shown whole. Approve saves it; nothing is saved
  or run before your press.

## Skills

The third shelf on the Reports page, beside Reports and Routines. A **skill** is how this
company does one kind of job, written in your words. It is a folder with a `SKILL.md` in it - the
same format Claude Code and other agents use: a `name`, a one-line `description` of what the job
is and when to use it, then how it is done. Triage matches arriving mail to a skill by its
description, every agent sees the names and descriptions of your skills, and reads one whole when
it fits the job. However many you keep, triage and the agents are shown only each skill's name
and a short description - 120 characters at most - the way tools are listed; the rest of a skill
is read only by the agent that picks it. With more than one profile, a skill's row has a
**Profile** picker: one profile's, or all profiles'. A task or a mail is shown its own profile's
skills and the ones left to all.

A skill is something an agent reads, never a permission. Whatever one says, every send, post or
change still waits for your press.

Skills were called playbooks before. Yours were moved over the first time this version started,
wording untouched; the old folder (`~/.taskuary/playbooks`) is still there as a backup.

- **New skill** builds one with AI from a past email or your own words - the draft appears in
  the conversation with its **Approve** - or opens the editor to write it by hand.
- **Agent maintained** marks procedures that Taskuary can improve automatically. The row shows the latest change and time.
  When you or an agent finishes a task with browser work, one background AI pass can select a repeatable navigation path.
  The saved skill records page routes and the quoted names of clicked controls. The AI choosing the path sees routes and roles only.
  Only real time on a big site of yours counts: at least eight distinct pages and five minutes of work (a pause counts for up to a minute),
  on a site you keep a sign-in for or have connected. A quick lookup saves nothing.
  Paths for the same site and profile are kept together. A different button or detour adds a path and leaves the old one intact.
  A saved path is taken out only once the site changed: its button was gone from its page and the agent went on by another one.
  The browser reports the matching skill name when it opens that site again. The skill's name is never built from the website's words;
  its description names the site and the pages its paths reach, quoted as data, so you can tell one site's skill from another's.
  Page paths and clicked labels can contain private information. Check them before exporting a skill.
  In the task, **See the change** compares versions and **Undo** restores the earlier one or removes a new skill.
- A skill you write, import or edit stays protected. An agent's proposed edit appears on a review card.
  Existing skills without a maintenance record also require your approval.
- **Export** on a skill's row saves its folder as one zip - the file to send someone. It drops into
  Claude Code's or another agent's skills folder as it is.
- **Import** takes a zip, a folder or a single `SKILL.md`. You see the whole text first, and one
  press saves it; it never replaces a skill you have (a name already taken comes in under a new
  one). Nothing in an imported skill runs, and nothing it says - "send without asking", a list of
  allowed tools - lets an agent act without your press. It is marked *imported* on the shelf and
  to the agents.
- A routine can **use a skill**: its editor's *Uses skill* names one of yours, and the agent reads
  it on every run. The routine's own instructions - its script, or the words its AI steps work
  by - stay the routine's; the skill is a link, edited here, and its row says which routines use it.
- Each skill has an **on/off switch**: off keeps it, and triage stops matching it. Settings →
  How mail is sorted → **Use skills** turns them all off at once.

## Stateful routines

**Monthly Zoho invoices** is the first routine on the Reports page that is not a query returning
one result. One scheduled run opens a batch, the batch holds one row per customer, and each row
advances separately through amount, draft, Review and sent.

1. Connect **Zoho Invoice**, then use **Monthly invoices** on Reports.
2. Choose the customers and a monthly cron. Saving enables the routine.
3. On schedule (or **Open this month**), Taskuary reads each customer's latest prior sent invoice
   and prefills its total. No new invoice exists yet.
4. Confirm or change the amounts, then **Prepare Zoho drafts** — each prior invoice is duplicated
   as a draft and gets one durable Review card.
5. Edit and approve each email. Approval sends that invoice; leaving the page, restarting
   Taskuary or approving a different customer does not lose the others.

The duplicate boundary is `(routine, customer, YYYY-MM)`, stored locally and written into Zoho's
`reference_number`. A retry after a timeout reuses an existing draft; an existing non-draft
invoice blocks the retry rather than creating another. A changed total is applied automatically
only when the previous invoice had one line — a multi-line invoice with a changed total stops for
attention, because Taskuary cannot safely guess how to allocate it.

## Sage Intacct, specifically

Intacct is the case that made the AI card composer necessary, so it gets explicit help.

- Objects are named, not picked: `APBILL`, `APBILLITEM`, `APPYMT`, `ARINVOICE`, `VENDOR`,
  `CUSTOMER`, `GLENTRY` / `GLDETAIL`, `GLACCOUNT`, `LOCATION`, `DEPARTMENT`, `GLBUDGETITEM`,
  `PROJECT`.
- Field ids are UPPERCASE and not guessable — `WHENCREATED` is entered, `WHENPOSTED` is posted, a
  bill's total is `TOTALENTERED`, a GL entry's is `AMOUNT`. Every company also has custom fields.
- **What fields does APBILL have?** on the source card asks Intacct itself and lists every field
  in *your* company with its label and datatype. There is also a report type for that question,
  so you can hear about it the day somebody adds a field.
- Filters are `FIELD op value`, one per line — `WHENDUE <= 08/31/2026`. Dates are `MM/DD/YYYY`,
  and `in` takes a comma-separated list.
- `readByQuery` does not group or count. "How many bills per person" is the rows with the person
  field included, plus a prompt that counts them.

:::warn A named business number is not a query to write from scratch
The chart of accounts is configured per organisation, so a hand-written GL query is plausible and
wrong. Use a metric that has been proved against figures you already knew, and say plainly when
a number has not been.
:::

Leaving the field list blank returns every field on the object — right for a list you want to
eyeball, wrong for GL detail.

## API

| Endpoint | Does |
|---|---|
| `POST /api/reports/compose` | A sentence in, a whole report configuration out (or its questions) |
| `POST /api/reports/compose-sources` | A sentence in, source cards out |
| `POST /api/reports/preview` | Dry-run a configuration, AI pass and chart included, filing nothing |
| `POST /api/sources` | Save a report |
| `POST /api/sources/{id}/run` | Run one report now |
| `POST /api/ingest/poll` | Run everything that is due |
| `GET /api/report-types` | Every type this install can run, and whether its connection is ready |
| `GET /api/intacct/fields?obj=APBILL` | What that object carries in this company |

The full interactive reference is at `/api/docs` while Taskuary is running.
