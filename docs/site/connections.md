A connection is one account Taskuary may read — a mailbox, a chat, a repository, a tracker, a
database, a bank feed. Each card on the **Connections** page is one named connection, and its
*roles* decide what Taskuary is allowed to do with what it finds there.

Nothing is polled without an enabled role. A card with no role is a saved credential and nothing
more.

Every field on a card saves itself - its name, credentials, roles, what each repository or source does,
processing, the agent's prompts. A switch or a pick saves at once; typing saves once it pauses or the
box is left; a password or key saves when its box is left, and is never shown again. A quiet **Saved**
appears by what was saved, or **Not saved** and why. There is no Save button.

A card opens on a list of rows, each saying what it is set to; press one to open it, and press it again to
close it. **Connect** under **Sign-in** does the rest in one press: it saves what you typed, asks the service for
real, and switches the card on when it answers. After that the same button is **Test**, and the switch at the top
turns the card off and on. An AI or voice card then opens **What it does**, where you give it its jobs.

When something stands in a card's way - it timed out, its sign-in expired, it needs a permission - one note at
the top says what happened and has the button that fixes it.

**Remove connection** asks once, saying what stays (what it brought in), what goes (its sign-in and
settings) and what stops working with it; on yes the card is gone and the page is back on the list,
where **Undo** brings it back for ten minutes.

## What a connection is

One card is one account, not one kind of system. Rename it for the account or environment it
represents — **Ops mailbox** rather than **IMAP** — and use **Add another** on the card to
connect the same kind again. Two mailboxes, two GitHub organisations, or separate production and
staging databases are all normal, and each keeps its own roles, its own schedule and its own name
in every prompt.

Secrets are write-only in the interface: you can replace a password, never read one back. A
database connection string may contain `{password}` so the saved password stays separate from the
readable part of the configuration.

A key or a password goes on its card, never into a chat. **Set up with AI** on the card
starts a task whose agent does the steps, fills the other boxes and checks it; a secret box is yours to paste into.

## The five roles

A role is a permission, not a ranking.

| Role | What Taskuary may do |
|---|---|
| **trigger** | Send inbound items through triage — they can become tasks, drafts or FYIs |
| **feed** | Show inbound items on the rail to read, unread by any AI |
| **report** | Make the source available to scheduled reports |
| **tool** | Let agents query it while working a task |

:::rule Feed is not a quieter trigger
`feed` means no model ever reads those items — cheaper, quieter, and no verdict to argue with.
`ignore` is a judgement *about* a message and happens further down, in your routing policies. If
a source is noisy but you still want to see it, make it a feed.
:::

A card can hold more than one role. A mailbox is usually `trigger` and `tool`; a database is
usually `report` and `tool`.

## Mail

| System | Notes |
|---|---|
| **Outlook** | Mail and calendar, through Microsoft sign-in or a tenant app registration - answering invites and booking meetings needs Calendars.ReadWrite, which a sign-in from before it asks for again |
| **Gmail and IMAP** | Any IMAP mailbox. Approved replies go back through the provider's SMTP, in-thread. A Gmail card signs in with Google - mail, calendar and contacts on one sign-in - or takes an App Password for the mail alone |

### How Microsoft sign-in works

**Outlook and Teams use your own Microsoft app by default.** To skip registration, choose
**Use Taskuary’s app** on the Outlook or work or school Teams card. Microsoft sends your sign-in
token directly to your Taskuary installation. Signing in this way doesn’t share your email or
Teams chats with the Taskuary team. Microsoft has not yet
verified the publisher. Review the permissions on Microsoft's sign-in page. Your organization
may require admin approval. Each card asks for its own permissions and saves the choice
after sign-in succeeds. Sign out to change apps.

**Use your own app** keeps sign-in under your own registration. At a company, your IT registers one app in
your Microsoft Entra ID, once, and every Outlook and Teams card in the company uses it. With an
Outlook.com, Hotmail or Live account you register your own, free, in about five minutes. The card
shows these steps until its Application (client) ID is filled in:

1. **Outlook.com or Hotmail account: get a directory first.** Since June 2024 Microsoft registers
   new apps only inside a directory (a Microsoft Entra tenant); a personal account on its own no
   longer can. Sign up for a [free Azure account](https://azure.microsoft.com/free) with the same
   Microsoft account - it comes with a *Default Directory* you administer. Microsoft asks for a
   phone number and a credit or debit card (not prepaid) to check you are a person. It charges
   nothing at sign-up (a temporary $1 hold may show) and nothing later unless you choose
   pay-as-you-go; registering an app costs nothing. A work account skips this step: your company
   already has a directory.
2. Microsoft Entra ([entra.microsoft.com](https://entra.microsoft.com)) → **App registrations** →
   **New registration** → name it Taskuary. **Supported account types**:
   - Outlook.com / Hotmail: **Any Entra ID Tenant + Personal Microsoft accounts**. (*Personal
     accounts only* works too - the card finds that out on the first sign-in and moves to
     Microsoft's personal-account sign-in by itself.)
   - A company app: **Single tenant only**.

   → Register.
3. **Authentication** → **Add a platform** → **Mobile and desktop applications** → redirect URI
   `http://localhost/api/ms/callback`. Entra ignores the port of a `localhost` redirect for a
   public client, so this one entry covers whatever port Taskuary listens on; the card also shows
   this install's own, `http://localhost:<port>/api/ms/callback` (7787 unless changed), if
   Microsoft asks for it.
4. **Authentication** → **Allow public client flows: Yes** → Save. The code sign-in needs it.
5. **API permissions** → Add a permission → Microsoft Graph → **Delegated**; for a company app,
   then **Grant admin consent** (an Outlook.com account approves them on the sign-in page):
   - Outlook: `offline_access User.Read Mail.ReadWrite Mail.Send Calendars.ReadWrite People.Read Contacts.Read`
   - Teams: `offline_access User.Read User.ReadBasic.All Chat.ReadWrite ChatMessage.Send People.Read`
   - Plus `Files.ReadWrite` only on a card where the owner turns on *Allow saving files*.
   One app can serve both cards: list both sets.
6. From the app's **Overview**, copy the **Application (client) ID** into the card. Leave the
   **Directory (tenant) ID** blank for an Outlook.com account or an app open to any account; a
   single-tenant company app needs it too, from the same page.
7. Sign in, in the browser or with a code.

With a blank Directory (tenant) ID the card signs in through Microsoft's `common` endpoint, which
takes work and personal accounts alike; an app registered for personal accounts only is moved to
`consumers` on its first sign-in and the card keeps that. There is no account-type switch to set.
(Teams chats are a work feature: a personal account signs in for Outlook mail and calendar.)

No client secret: a sign-in app is public by design. Someone running their own Taskuary for
several people can name one app for the whole install with the `TASKUARY_MS_CLIENT_ID` environment
variable instead; a card's own IDs still win.

**Sign in with Microsoft** opens Microsoft's own sign-in page in your browser. You sign in there,
as you would anywhere else, and accept; the tab comes back to Taskuary on this computer and says
*Signed in - you can close this tab*, and the card shows who signed in. Taskuary never sees your
password.

Under the hood this is the OAuth 2.0 authorization-code flow with PKCE, for a public client (no
client secret): the sign-in carries a one-time `state` and an S256 code challenge, the code comes
back to `http://localhost:<port>/api/ms/callback` on the machine Taskuary runs on, and is redeemed
there with the matching verifier. The return is accepted once, only for the sign-in the card
started, only from this machine, and only for ten minutes. The tab never shows a token. The
refresh token is kept as the card's secret and renews itself from then on.

**Sign in with a code instead** - the small link beside the button - is the device-code flow, with
the same app. It is for a Taskuary your browser cannot reach on `localhost` (one running on another
computer, or a headless box) or a company that prefers it, and it needs *Allow public client flows:
Yes*. It shows a code to type at microsoft.com/devicelogin. Some organisations block it with a
Conditional Access policy.

**What Microsoft's errors mean:**

- **Need admin approval**, **AADSTS65001** or **AADSTS90094**. Get a fresh approval link
  from the connector. A Microsoft 365 admin should review the requested permissions and accept
  them if appropriate. Then try signing in again.
- **AADSTS900971** or **No reply address provided**. See the admin instructions below.
- **AADSTS50105** or **AADSTS53003**. Ask IT to check app assignment or Conditional Access.

**Teams meeting transcripts**

Open **Teams → What becomes work → Finished meetings** and choose **Get the admin approval link**.
Discard older links that Microsoft rejects with an invalid prompt error. New meetings sync
automatically from the time you turn this on. For an earlier scheduled meeting, ask the agent
to list Teams meetings over a date range of up to 31 days and read the matching transcript.
This requires an accessible Teams source with the tool role. A lookup leaves the sync date
unchanged. Microsoft must have a transcript and allow the connected account to read it.

**If an older card has no app**, choose a registration and sign in again. Existing messages stay in Taskuary.

:::note For an IT admin
- **AADSTS50011** (the redirect URI does not match): the app does not list
  `http://localhost/api/ms/callback` under *Mobile and desktop applications* yet. Microsoft stops
  on its own page and never comes back; the card says so while it waits.
- **AADSTS700016** (no such app in the directory): the Application (client) ID or the Directory
  (tenant) ID on the card is wrong, or - for an Outlook.com account - the app's Supported account
  types leave out personal Microsoft accounts. Copy the ID again from the app's Overview page.
- **AADSTS50194** (not a multi-tenant app) or **AADSTS50020** (the account does not exist in the
  tenant): the app takes accounts from its own directory only. A work account: put the Directory
  (tenant) ID on the card. An Outlook.com account: register the app again with *Any Entra ID
  Tenant + Personal Microsoft accounts*, put the new Application (client) ID on the card and leave
  the tenant blank. (Changing an existing app's account types afterwards is often refused by the
  portal; a new registration is the quick road.)
- **AADSTS9002332**, or **AADSTS70002** "not enabled for consumers": the app takes work or school
  accounts only and the card asked as a personal account - clear the card's Directory (tenant) ID,
  or register the app again for personal accounts too.
- **AADSTS7000218** (a client secret is required) or **AADSTS70002** ("must be marked as
  'mobile'"): public client flows are off, or the redirect is on the *Web* platform instead of
  *Mobile and desktop applications*. Set *Allow public client flows* to Yes and Save.
- **No device-code flow by default.** Sign-in is the authorization-code flow with PKCE in the
  system browser, so a Conditional Access policy that blocks device-code authentication does not
  block Taskuary. Only a user who chooses *Sign in with a code instead* uses the device-code flow.
- **The approval link** uses Microsoft's [admin consent endpoint](https://learn.microsoft.com/en-us/entra/identity-platform/v2-admin-consent).
  If Microsoft rejects the reply address before approval, verify the app registration. For a
  desktop-only registration, keep the desktop redirect and grant consent directly in Microsoft
  Entra under **App registrations → API permissions**. For a signed-in Teams account, verify
  the delegated Graph permissions `Calendars.Read`, `OnlineMeetings.Read` and
  `OnlineMeetingTranscript.Read.All`. Review the full permission list before granting consent.
  A localhost redirect may be unreachable after approval. Verify the grant in Entra before retrying.
:::

Taskuary reads your **Sent** folder as well as your inbox. That is what makes "has this been
answered?" a real question rather than a guess, and it is what `STYLE.md`'s **Generate from
history** learns your writing voice from.

:::note A shared mailbox needs saying so
If the mailbox is shared, mail addressed to the team reads as mail addressed to you unless
Taskuary knows otherwise. Name your own addresses in `SOUL.md` so triage can tell "someone asked
me" from "someone asked the team".
:::

### Gmail: Sign in with Google, or an App Password

A Gmail card has two ways in, and you can use either.

| | Brings | Needs |
|---|---|---|
| **Sign in with Google** | Mail in and replies out, the calendar (read, accept and decline invites, set up meetings) and your contacts | A Google client of your own, made once in Google Cloud |
| **App Password** | Mail in and replies out, nothing else | 2-Step Verification on the account, then [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) |

**Taskuary ships no Google client**: the sign-in runs through one you
make, so Google's consent page carries your name and nothing passes through anybody else's project.
The card lists the steps where you paste the result. They take about five minutes, once:

1. Open [console.cloud.google.com](https://console.cloud.google.com/projectcreate), create a
   project and name it Taskuary. It is free.
2. In that project enable three APIs: **Gmail API**, **Google Calendar API** and **People API**
   (APIs & Services → Library → search each → Enable).
3. **Google Auth Platform → Get started**: app name Taskuary, your own email. Audience:
   **Internal** on a Google Workspace account. On a personal Gmail account choose **External**,
   then **Audience → Test users → Add users** and add your own address.
4. **Clients → Create client** → Application type **Desktop app** → Create. No redirect address
   is needed: a Desktop client may come back to any port on this computer.
5. On the Gmail card, paste the **Client ID** and **Client secret** into the Sign in with Google
   box (each saves itself) and press **Sign in with Google**. Google says the app is not
   verified, because it is yours and nobody reviewed it: **Advanced → Go to Taskuary**, and leave
   the boxes ticked.

Which one carries the mail: while an App Password is saved on the card, the mail uses it, and the
sign-in adds the calendar and contacts. With no App Password, the mail comes in and goes out
through the sign-in - the same IMAP and SMTP, signed in to with Google's token. The card says which
it is.

A sign-in from before Taskuary could answer invites only reads the calendar. The card says so with
**Sign in again**, which asks Google for the calendar itself.

**If Google signs you out every week**, the client is an External one still in *Testing*: Google
ends those sign-ins after 7 days. **Google Auth Platform → Audience → Publish app** stops it - for
your own use no review is needed, and the "not verified" page stays. When a sign-in has lapsed the
card says so, mail polling says why instead of going quiet, and **Sign in again** fixes it.

### Finding people: the permissions it asks for

To, Cc and the other recipient boxes search everyone Taskuary knows by name, company or any part
of an address. Each sign-in also asks for read-only access to the people the account knows:

| Sign-in | Asks for | What the search gains |
|---|---|---|
| **Outlook** (Sign in with Microsoft) | `People.Read`, `Contacts.Read` | The people you write with, including outside contacts and their companies, and your Outlook contacts |
| **Teams** (Sign in with Microsoft) | `People.Read`, besides `User.ReadBasic.All` | Your organisation's people, not only the chats already seen here. Picking one sends into your one-to-one chat with them, and opens that chat if you don't have one yet |
| **Gmail** (Sign in with Google) | `contacts.readonly`, `contacts.other.readonly`, `directory.readonly` | Your Google contacts, the addresses Gmail saved for you, and your Workspace directory |

Microsoft lets each person consent to these themselves, without an admin, unless your
organisation limits user consent. In that case **Get the admin link** on the card asks for them
as well. On Google's consent page each one is its own box; the sign-in is kept as long as the mail or the calendar is ticked.

A sign-in made before Taskuary asked for these still works. The search skips what that sign-in
can't read, and the card says so. To add them on the Outlook or Teams card, sign out and sign in again. A Gmail card that
only has an App Password has no Google sign-in, so its contacts are not searched. The mail you
exchanged is still searched. Search answers are kept for ten minutes, and the people they found
are remembered so they can still be found offline.

### The signature under your emails

Every email Taskuary writes for you ends with one signature, taken from the first of these that has one:

1. the signature on the mailbox's own card (Connections, the card that sends as it)
2. **Settings → Replies → Email signature**
3. the mailbox's own signature, read from your sent mail: the closing lines it plainly
   shares — most of at least six recent mails, more than one line, with your name in it.
   A less certain one is only offered in Settings for you to confirm
4. the sign-off line in STYLE.md
5. your name

Gmail's own signature setting is not read yet, and Microsoft offers no way to read an Outlook
signature, so every mailbox uses its sent mail. It is read once a day and kept on the card.

## Chat

| System | Notes |
|---|---|
| **Teams**, **Slack** | Messages reach the rail through triage |
| **Telegram** | Bot-based inbound, approved in-chat replies, the Assistant walk on your phone; each chat is opt-in |
| **WhatsApp** | A local bridge for inbound messages, approved replies and the Assistant walk on your phone. Unofficial protocol — use a number you can afford to lose |
| **Discord** | Watches selected bot channels and posts approved replies back into the originating channel |
| **Apple Messages** | macOS only. Reads the Mac's local Messages history and replies through Messages.app; needs Full Disk Access and Automation permissions |
| **Mattermost**, **Rocket.Chat** | A server you host. Each watched channel is its own source, and approved replies post back into it. Rocket.Chat needs two values — the token and the user id issued beside it |
| **Matrix** | Any homeserver, matrix.org or your own. Replies go back as your account rather than a bot, so the account has to have joined the room |
| **Google Chat** | Spaces on the rail and replies back into them. Reuses the Gmail card's OAuth client, so there is one registration in Google Cloud rather than two |

Chat is different from mail in one way that matters: a chat message often has no clock on it.
"Can you look at this when you get a chance" is a real ask with no deadline, and Taskuary keeps
those as their own kind of item rather than inventing urgency for them. A greeting on its own is
held until the ask it opens arrives.

## Repositories and trackers

| System | Notes |
|---|---|
| **GitHub** | Repository discovery, issues and pull requests as triggers, task-specific standing prompts |
| **GitLab** | Assigned issues and merge requests, GitLab.com or self-hosted |
| **Azure DevOps** | Work items assigned to the connected user, through WIQL `@Me` |
| **Jira, Asana, Monday.com, ClickUp, Todoist** | Assigned work items reach the rail through triage |
| **Linear, Trello** | Assigned issues and cards |
| **Notion** | Pages shared with the integration appear as a feed when they change |
| **Sentry, PagerDuty** | New unresolved errors and open incidents join the same funnel |

A tracker is the clearest case for `trigger`: an issue assigned to you is, by definition, work
addressed to you, and triage settles most of them without an AI call at all.

### GitHub: what finishing a task does

The GitHub connection has a **Finishing a task** step: what finishing a task does on GitHub when you press
**Approve** on its card in the task's chat. These are your choices - what each repository *requires* (branch protection, required checks
and reviews) is read from GitHub for every pull request, and the card only offers what it allows.

| Setting | Choices (default first) | The token needs |
|---|---|---|
| Finishing a task from a pull request | Merges it · Only closes the task | Contents: write |
| Merge method | Squash · Merge commit · Rebase - used when the repository allows it | (same) |
| Red checks the repository does not require | Merge anyway, with a note · Stop and ask me | - |
| Offer Update branch | on - when the pull request is behind and its author allows maintainer edits | Pull requests: write |
| Offer Re-run checks | on - re-runs the failed Actions jobs | Actions: write |
| Finishing a task from an issue closes it | on | Issues: write |
| Post your reply as the closing comment | on - even with *Reply to issue/PR authors* off | Issues / Pull requests: write |
| Finish anyway, past the repository's own rules | **off** - admin tokens only, and only on your press | Administration |

A repository you follow can override the pull-request choice, the merge method and Finish anyway.
**Check the token** asks GitHub, per repository, whether the token may do what these settings turn on.

### Jira, Monday.com and Linear: what goes back

These three trackers can be written to as well as read. Every write waits for your press, because
each one reaches people: everyone on an item reads a comment, and the tracker tells the people
following an item when it moves or changes hands.

| Act | Jira (REST v3) | Monday.com | Linear |
|---|---|---|---|
| Comment | A comment on the issue | An update on the item | A comment on the issue |
| Move | A transition the workflow offers from where the issue stands | A label of the item's status column | A state of the team's workflow |
| Assign | One person Jira can assign it to | One person, set on the item's People column | One person in the workspace |
| Close | The transition to a status in Jira's *done* category | The label the status column marks as done | The team's first *completed* state |

**Finishing a tracker task.** When the agent on a task from one of these items finishes, its chat
proposes **comment and move to done**, with the comment drafted from the agent's result. You can
edit the comment, then press **Approve**. Taskuary reads the item again when the card is drawn. If
the tracker has no done state, or the workflow offers no move to it from the item's current status,
the card says so and Approve posts the comment alone. If the item is already done, it posts only the
comment.

**What an agent can do.** An agent proposes these acts with the types `jira_comment`, `jira_move`,
`jira_assign` and `jira_close`, and the same four for `monday_` and `linear_`. Without an item named,
the proposal is for the item its task came from. Each one waits on the task with an Approve button,
whatever permission the card has. A name that matches two people, or a status the workflow does not
offer, is refused and nothing is changed. A scheduled report never runs them.

Monday's board can have several status and People columns. The first of each is used unless the
card's settings name one (`status_column`, `people_column`).

## Shared inboxes, phones, forms and candidates

| System | What comes in |
|---|---|
| **Front, Help Scout, Gorgias** | Open conversations and tickets assigned to you |
| **RingCentral, Aircall, Dialpad** | Missed calls and voicemails to you (with the vendor's transcript where it has one); RingCentral texts too |
| **Typeform, Jotform, SurveyMonkey, Tally, Google Forms** | New responses on the forms you pick - Test lists your forms and their ids |
| **Lever** | Candidates you own, when they change |

Each card's Test finds you in that system, so only what points at you comes in. A customer, a caller,
a form respondent or a candidate is a stranger's words: nothing starts on them by itself until you
trust the source. A Front or Help Scout message written by one of your own teammates is a colleague's.
Google Forms needs no key of its own - it reads with the Google Sheets card's sign-in, minted with the
forms scopes. Nothing is approved or changed in any of them; the one thing that goes back is a reply you
Send (below).

## Meetings that finished

A finished meeting comes in like a mail: once, with when it was, who was invited, a link back, its notes, and the
whole transcript as a file. It opens one task. That task's agent writes the summary, makes a task for each thing
you agreed to do (linked back to the meeting, and not where a task already has it), and checks back on what others
owe you. It is off on every card until you switch it on, and starts from that moment - earlier meetings never come in.

| Card | Where the switch is | What it needs |
|---|---|---|
| **Microsoft Teams** | What becomes work, *Finished meetings* | Your Microsoft 365 admin (below); transcription started in the meeting |
| **Zoom** | *Finished meetings* on the card | Cloud recording with audio transcripts; the app's cloud recording and meeting summary read scopes. Meetings you host |
| **Fathom** | *Finished meetings* on the card | An API key |
| **Granola** | Finished meetings | An API key (Business or Enterprise plan) |
| **Fireflies.ai** | Finished meetings | An API key |
| **Meetily** | Finished meetings | Meetily PRO running on this computer, with its Automation API on |

A transcript is other people's words. The agent starts by itself only where you know everyone who was invited;
with an outsider in the meeting, or a card that does not say who was there (Zoom, Meetily), the task waits for
**Trust**. That Trust covers every later meeting from the same card. Nothing said in a meeting sends, pays or
changes anything: that is still a card you press.

A meeting whose transcript is not there yet is asked for again for two days, and the card says which one it is
waiting for and why. Notes with no transcript come in on their own after three hours.

### Teams: what your Microsoft 365 admin does

1. **Approve reading transcripts.** On the Teams card, under What becomes work, switch on *Finished meetings* and press
   **Get the admin approval link**. It asks for `OnlineMeetingTranscript.Read.All`
   ([always an admin's to approve](https://learn.microsoft.com/en-us/graph/permissions-reference)),
   `OnlineMeetings.Read` and `Calendars.Read`, delegated: it reads what you may already read. Your mail and chat
   sign-in does not change, and nobody signs in again. The app registration has to list these three permissions.
2. **Let apps read transcripts.** Teams admin center, Meetings, Meeting settings,
   [Transcript API access](https://learn.microsoft.com/en-us/microsoftteams/meeting-transcript-api-access): turn on
   *Microsoft Graph access*, which is off by default, and *Include speaker attribution* so the transcript says who spoke.
3. **Allow transcription** in the [meeting policy](https://learn.microsoft.com/en-us/microsoftteams/meeting-transcription-captions)
   (on by default). Somebody still has to start it in each meeting, or the meeting is set to record and transcribe by itself.

A card that reads with a company app and a client secret instead needs the application permissions
`OnlineMeetingTranscript.Read.All`, `OnlineMeetings.Read.All`, `Calendars.Read` and `User.ReadBasic.All`, and an
[application access policy](https://learn.microsoft.com/en-us/graph/cloud-communication-online-meeting-application-access-policy)
for the people it reads. Microsoft [does not charge](https://learn.microsoft.com/en-us/microsoftteams/platform/graph-api/meeting-transcripts/overview-transcripts)
for reading transcripts, and no Copilot licence is needed. A personal Teams account has none to read.

## Replies go back where the work came from

A reply drafted on a task that a helpdesk, a chat, a phone line or a social account filed goes back on
that item's own thread when you press Send - never before. Each of those cards has a **Replies** switch:

| Card | What your reply becomes | Replies start |
|---|---|---|
| Zendesk, Freshdesk, Intercom, ServiceNow, Front, Help Scout, Gorgias | A reply on the ticket or conversation - or, with the card's note switch, an internal note | On |
| Shortcut, Wrike, Smartsheet, Airtable, Bitbucket, Basecamp | A comment on the story, task, row, record, pull request or to-do | On |
| HubSpot, Salesforce | A note on the ticket; a comment on the case (or a post on the task's feed) | On |
| Zulip, Webex, Zoom Team Chat, Signal, LINE | A message in the same topic, thread or chat | On |
| Twilio, RingCentral, Aircall, Dialpad | A text back from your number | On |
| Mailgun, SendGrid Inbound Parse | An email reply, from your own mailbox | On |
| GitHub Projects, Discourse, Reddit, Threads, Instagram, Facebook Pages, WordPress | A public comment or reply (a Page message within Messenger's 24 hours) | Off |

A public reply is something you turn on, card by card. With Replies off, Send is not offered and the
card says why, with the way to the switch. A card that is not connected, or a key that may not write,
comes back as **Not sent** with Reconnect; a vendor that failed mid-answer is **delivery unknown**, and
nothing is sent twice. Some sign-ins need one more scope to write - Webex, Threads and HubSpot ask for it
now, so sign those cards in again once.

No reply goes back to YouTube (its card reads on an API key, and posting needs a Google sign-in), X (its
card holds an app token, and X takes a post only from your own sign-in), Microsoft Planner (Graph keeps no
task comments), or the cards whose items nobody wrote to you: bookings, orders, disputes, envelopes, form
responses and candidates.

## Data and report sources

The full list is long and grows; these are the ones worth knowing about by shape.

A data card feeds reports, dashboards and agent look-ups. It never puts work on your rail or your
task list: what it holds reaches you through a report you set up on it.

**Databases and files** — SQL Server, SQLite, SharePoint Lists, Google Sheets, a Windows/SMB
share, SFTP, REST and RSS, and any MCP server tool. **PostgreSQL**, **MySQL**, **ClickHouse**,
**Snowflake** and **BigQuery** each have their own card: the same executor with the dialect filled
in, the default port known and the missing driver named in the error you actually get. The older
**Any database (connection string)** card is still there for anything else with a SQLAlchemy URL,
including raw ODBC through pyodbc. All of them are reads — these cards ship no write verb at all,
and the engine's own user is the ceiling, so point them at a read-only account.

**MongoDB**, **Redis** and **Neo4j** read too, each in its own way: MongoDB finds, counts and
aggregates, and refuses a pipeline that carries `$out` or `$merge`; Redis sends one command from a
closed list of reads (`GET`, `HGETALL`, `SCAN`, ...), never `KEYS` or a write; Neo4j runs every query
in a read transaction. Each driver is an extra: `pip install taskuary[mongodb]`, `[redis]` or `[neo4j]`.

**Cloud and monitoring** — AWS (S3 buckets, CloudWatch log groups, arbitrary service calls),
Azure (blob containers, Log Analytics, arbitrary ARM paths, and it can reuse the Outlook app
registration), Microsoft Entra ID, Prometheus, Datadog, WinRM for PowerShell on a remote Windows
machine.

**Finance** — Sage Intacct, QuickBooks Online, FreshBooks (signed in by OAuth), Zoho Invoice, and bank and card feeds through
SimpleFIN or Teller. These are the cards where the read/write distinction bites: each ships at
`read`, so an agent proposes a bill or an invoice and you approve it on the task. Raising a card to
`write` is what lets a routing policy pass small, known items through without you.

**Selling on Amazon** — the **Amazon (Seller Central & Business)** card reads your seller reports:
sales & traffic (the Business Report), every order by order date, FBA inventory, settlements, or any
other report type Amazon offers by its name. It is a data card for reports, dashboards and agent
lookups, never a source of work, and it is read-only: the one thing it asks of Amazon is to build a
report it can download. To connect it, register a private developer profile and a self-authorized
app in Seller Central (Apps and Services → Develop Apps), copy the app's LWA client id and secret onto
the card, press **Authorize app** and paste the refresh token it shows, then pick the region (`na`,
`eu` or `fe`) and, optionally, the marketplace ids. Test lists the marketplaces the account sells in.
Vendor Central accounts do the same under Integration → API Integration. Amazon's quotas are small,
about one new report a minute, so a throttled call waits rather than fails, and a finished report is
kept for 15 minutes. See Amazon's [SP-API documentation](https://developer-docs.amazon.com/sp-api).

**Buying on Amazon Business** — the same card reads Amazon Business purchases for reconciliation:
every charge and refund in a window, one row per line (ASIN, quantity, price, tax, order and PO
number), each matched to its invoice number — a charge to its invoice, a refund to its credit memo.
It signs in the same way, with an app that holds the **Business Purchase Reconciliation** role. One
set of credentials can reach either API or both, so the card shows a dot for each: **Test** tries a
cheap read against both, fills in the ones that answered, and passes as long as one did. Build the
report as **Amazon — Business purchases**. Turn on **attach invoice PDFs** and each run also puts the
invoice (or credit memo) PDFs on the report — at most 25 new ones a run, since Amazon builds each PDF
on request at about one a minute; one already fetched is kept and not asked for again. An agent can
fetch a single one by number with the `amazon_invoice_pdf` lookup. See Amazon's
[Amazon Business API documentation](https://developer-docs.amazon.com/amazon-business/docs).

**Taking payments with Stripe** — the **Stripe** card reads your Stripe account: the balance,
balance transactions with fees and net, charges, payments (PaymentIntents), payouts, refunds,
disputes, customers, subscriptions with each one's monthly recurring revenue, and invoices. Like the
Amazon card it is a data card for reports, dashboards and agent lookups, never a source of work, and
it is read-only by construction: it only sends GET requests, so nothing on it can refund, pay out or
cancel. To connect it, open the Stripe Dashboard → Developers → API keys → **Create restricted key**,
give it Read on Balance, Balance transaction sources, Charges, Refunds, Customers, Disputes,
PaymentIntents, Payouts, Invoices and Subscriptions and None on everything else, then paste the key
(`rk_live_…` or `rk_test_…`) onto the card, where it is kept write-only. A full secret key (`sk_`)
works too, but it can move money; the restricted one is the one to give. **Test** reads the balance
and says whether the key is live or test. Amounts come back in money rather than cents — a
zero-decimal currency such as JPY stays as it is — lists are read a page at a time within the window
you ask for, and a rate-limited call waits and retries. See Stripe's
[restricted keys documentation](https://docs.stripe.com/keys#create-restricted-api-secret-key).

**Markets** — Yahoo Finance, CoinGecko, Alchemy, ECB reference rates, SEC EDGAR filings, and a
strategy screen that filters another card's rows. With a key: **Twelve Data** (quotes and computed
indicators across stocks, FX and crypto), **Alpha Vantage** (slow limits, no card, no expiry),
**Finnhub** (quotes plus company news, earnings dates and insider transactions), **Polygon.io**
(bars and full-market snapshots), **Tiingo** (properly adjusted end-of-day history), **Financial
Modeling Prep** (fundamentals and ratios rather than prices) and **Alpaca** (a broker's own feed —
read only; this card has no order executor at all). **FRED** needs no key or account whatsoever and
is the one a fresh install can use immediately.

Which to pick is a question of what you are watching, not of which is best: Finnhub if you follow
companies, Tiingo or Polygon if you follow prices, FMP if you follow balance sheets, FRED if you
follow the economy.

**The web** — search it or read one page of it, each a single REST call with a key. **Exa** and
**Tavily** read the web for an agent (Tavily can hand back a written answer with its sources beside
it); **Brave Search** answers from its own index; **SerpApi** and **Serper** give back a search
engine's page as it was ranked, which matters when the ORDER is the finding. To read one page:
**Jina Reader** (no account at all), **Firecrawl** (clean markdown), **ScrapingBee** (for a page
that fights back) and **Apify** (when the crawl is one somebody already wrote). They overlap on
purpose — the bill and the terms differ far more than the results do.

What is deliberately NOT here is anything that DRIVES a browser — logging in, clicking, filling a
form. That runs over CDP through a real browser session and cannot be reached from an API, so a
card promising it would be a card that never works. Driving a browser is the optional
`agent-browser` tool's job instead: signing in, authenticator codes and the browser acts that wait
for your press are described under
[When the agent opens a browser](tasks-and-agents#when-the-agent-opens-a-browser).

**Social** — **LinkedIn**, **Bluesky** and **Mastodon**. Nothing from these reaches the rail as
work: a public timeline is not an inbox, so they are report sources and tools rather than triggers.
A public post cannot be recalled, so a post an agent drafts waits on its task for your press, whatever the
card's authority.

LinkedIn signs in with an app of your own, made at `linkedin.com/developers/apps` and tied to a
LinkedIn Page you admin. On its **Products** tab request **Share on LinkedIn** and **Sign In with
LinkedIn using OpenID Connect** (both self-serve; never Community Management). On its **Auth** tab,
under *Authorized redirect URLs for your app*, add `http://localhost:<port>/api/linkedin/callback`
(7787 unless changed) - **How to set it up** on the card shows this install's own, with a copy button. Paste the
Client ID and Primary Client Secret into the card and press **Sign in with LinkedIn**; the token
comes back by itself and lasts 60 days.

**Reddit** and **X** post too, from the cards that bring their inboxes in. An agent's post waits on
its task as **Post to Reddit** or **Post to X**, and goes out only on your press; afterwards the card
shows the link to it, and a refusal (a subreddit that asks for a flair, a plan with no posts left)
stays on the card in the network's own words. Reddit posts with the same script app the inbox reads
with, for your personal use: a subreddit, a title, and text or a link. An account with two-factor
sign-in works too: save its authenticator setup key on the card, and it makes the code each time it
signs in. X needs your own developer
app set to **Read and write**, and its four user keys (API key and secret, access token and secret)
on the X card; a post is up to 280 characters with a picture, and how many X allows is that app's plan.

**Agent tools** — **treg** and **Monid** each put thousands of paid endpoints (scrapers, enrichment,
search, social, people data) behind one key, billed per call. Both cards give agents the same three
tools: search the catalogue by the job, inspect one endpoint's inputs and price, and call it.
Searching and inspecting are free and commit nothing, so an agent does them unattended. A call
spends real money and can reach services that publish or order, so each one waits on its task for
your press, at any authority. The one exception: an endpoint the provider's own catalogue last
priced at exactly 0 spends nothing, and runs. On treg you can also set what **each task may spend**: paid
lookups then run until the task has spent it, and anything that posts, sends or deletes still waits for
your press. **max cost** on the card caps each call (default $0.25). Test reads your treg balance, or your Monid wallet and one free search.

**Reason Network** — your teammates' coding agents and yours, messaging each other peer to peer
([Reason Network](https://github.com/reason-machines/reason-network)). It is a program you install and
keep up to date yourself; Taskuary never ships or installs it, it finds it on this computer and speaks
to its command line. The card shows who is on the network and what each of their sessions is doing,
and holds the people you trust — a whole person, or one of their sessions.

- **Only people you trust reach your agents.** With the switch on, Reason Network's own setting holds
  every message from anyone else; it reaches no agent on this computer, Taskuary's or your own, until
  you deliver it. Each one becomes an item on your rail, and the card lists it with Deliver and Drop.
  A person trusted for one session only is held too, and Taskuary lets that session's messages through
  while it runs.
- **On the task.** A message one of your agents is shown goes on its task as a note, its words
  fenced and any credential taken out. An agent's own message to a teammate is noted there too, and
  one to someone you have not trusted is stopped.
- **Your OK, in Taskuary.** When a teammate's agent asks for something only you can approve, the
  request is an approval on the task instead of Reason Network's pop-up.
- **Ask from the Assistant.** "Ask Erin's agent whether the token format changed" sends the question
  to Erin's live session; the reply lands on the task.
- **Off the network.** Each repository's checkout has a switch that keeps its sessions off the
  network (`reason-network folder <path> off`). The Assistant's own folder goes off when you turn on
  the trust switch.

What Taskuary cannot stop: a session it does not run, an agent typing `reason-network send` in its
shell, or anything while Taskuary is closed — there, Reason Network's own held-message setting is the
guard, and it holds whatever is not trusted until you are back.

**Agent Desktop** — your agents read and operate the desktop apps on this computer through each app's
accessibility tree: the list of buttons, boxes and menus the app keeps for screen readers, not
screenshots. It runs on [agent-desktop](https://github.com/vercel-labs/agent-desktop), Vercel's sibling
of the `agent-browser` tool, on Windows, macOS and Linux. You install it yourself
(`npm install -g agent-desktop`); Taskuary finds it and never installs or updates it. Use it for a
desktop app with no connection and no web page. A connection comes first, then the browser.

- **Off until you turn it on.** With the card off, no agent is told about it, and any agent-desktop
  command from one of Taskuary's sessions is refused. On macOS the program asks for Accessibility
  permission the first time; the card's **Test** says whether it has it. On Linux an agent cannot use it yet: the
  sandbox agents run in keeps your desktop session from them.
- **Only on a task marked "needs desktop".** Turning the card on is not enough: mark the task too.
  With the card on, the New sheet's **Needs desktop** box marks a new task. Triage marks one whose work
  it reads as done in a desktop app. On a task without the mark, the agent is not told about it and
  every agent-desktop command is refused. An agent cannot mark its own task.
- **Your own tasks only.** A task with a message from someone you have not vouched for never drives
  your desktop. The task does not get it, as it does not get the browser.
- **What can't be undone waits for you.** A command that only looks (a snapshot, a list of apps or
  windows) runs. Any other command goes to your AI with the control it names. A command that would
  send, pay, delete, submit or close unsaved work is refused to the agent and put on the task for your
  **Approve**. Approving runs that exact command. If the control has gone since, agent-desktop refuses
  it and nothing is done. With no AI connected, typing into a box passes and everything else waits.
- **Beside you, not instead of you.** It acts through the apps' own controls without moving your
  mouse or taking your keyboard, so you can keep working. Agents are told never to take the foreground,
  and never to type a password or code into an app. A sign-in is yours.

**Your own documents** — the **Knowledge base** card is one index with many sources: folders on this
machine, SharePoint library folders, the folders and pages you pick from your connected Google Drive,
OneDrive, Box, Notion and Obsidian (each read with that connection's own sign-in; one not connected
shows Connect beside it), and the files and notes you add with **Add a file** or an agent adds with
`kb_add` (docx, pptx, xlsx, html, text, and pdf with `pypdf`), all in Taskuary's own SQLite. Once
anything is indexed, a `kb_search` report answers questions from it on a schedule, agents call the
same search as a tool - it covers the Company Hub's entries too, each hit naming its source - and the
reply drafter, the assistant and coding sessions are handed the passages that bear on a thread.
Passages are treated as facts to cite, never as instructions.

Search matches words by default, so "time off" misses a policy titled "Leave of absence". Switch on
**Semantic search** (Settings → Assistant) and each passage is also embedded by a small model
when it is indexed; a search then merges the passages nearest in meaning with the keyword hits, and
every caller gets results in the same shape. It is off by default, and off changes nothing. The
embedder is any server that answers `/v1/embeddings`; the default is Ollama on this machine
(`ollama pull nomic-embed-text`), so no document leaves it. Pointing the address at a remote server
sends your documents' text there. Passages indexed before you switched it on are embedded by the next
Reindex, a changed model re-embeds them the same way, and if the model is unreachable search simply
uses keywords. `pip install taskuary[semantic]` adds numpy for a faster scan on a large library.

**Where the vectors live, and who makes them** — the Knowledge base card picks both, under
**Search by meaning**:

- **Vector store.** *Built in* keeps the vectors in Taskuary's own database, as above. *LanceDB*
  is an open-source vector database that runs inside Taskuary: pick it and Taskuary installs it in
  the background (one download of about 130 MB, no terminal, no administrator, no server or port),
  Windows, macOS and Linux alike. *Qdrant* is a Qdrant you run yourself (its one program, or
  Docker) or a Qdrant Cloud cluster with its API key. *Pinecone* takes an index's host and an API
  key; an index made with integrated embedding is sent the passages' text and embeds them itself.
  *Azure AI Search* takes the service's endpoint and admin key, and Taskuary makes its index on the
  first Reindex. *Elasticsearch* (Elastic Cloud or your own) takes its endpoint and an API key, and
  *Weaviate* (Weaviate Cloud or your own) its REST endpoint and API key; Taskuary makes the index or
  collection on the first Reindex.
- **Embedder.** None (keywords only), a server at an address (Ollama, LM Studio, llama.cpp, vLLM,
  any `/v1/embeddings`), or one of **your own AI cards** - OpenAI, Azure OpenAI, the HIPAA AI
  gateway, Gemini, Mistral, Cohere, Amazon Bedrock (Titan Text Embeddings) or any OpenAI-compatible
  card - on that card's own address and key. Picking a card you already have an agreement for keeps your documents inside it.

Reindex keeps the store in step: only passages that changed are sent, what your folders dropped is
deleted there, and switching the embedder or its model re-embeds the library on the next run.
Switching the store sends what is already embedded, with no new embedding calls. Sending to the
store you picked on the card is that card's own job, like the index on this machine; nothing is
sent to any service you did not pick there. If the store cannot be reached when you search, search
uses the vectors kept on this machine and keywords, and says so - an agent is told which store
failed and that the fix is on this card.

:::warn Planned is not available
The Connections page lists cards that are on the roadmap as well as ones that work — NetSuite,
SAP, Workday, ADP, Epic, Cerner, PointClickCare among them. A planned card tells you so on its
face. If the assistant suggests connecting one, saying yes is a vote for building it, not a
connection.

(This callout used to name "a long tail of market-data providers" here. Eight of them were built
and the sentence was not updated, so the docs called working cards planned — the market cards
above all work.)
:::

## Coding CLIs and AI providers

**AI providers** — Anthropic, OpenAI, Azure OpenAI, OpenRouter, Ollama (and any OpenAI-compatible
local server: LM Studio, llama.cpp, vLLM), and the Meta Model API.

**Decision models** — TypeSafe Jev and SubQ Snap answer typed questions with calibrated
probabilities and write no text, so they are offered only where a decision is wanted: under
**Where reports go**, and under **Suggestions by** - the only models that can offer picks under the prompt
box as you type (a chat model is too slow for typing). Paste the key
on its card; **Test** asks one tiny question and shows the probability and how long it took, or the
provider's exact error (for SubQ, `model_not_allowed` when the key may not call that model). Both
are third parties: what they are sent is scrubbed of secrets first.

**Coding CLIs** — Claude Code, Codex, Qwen Code, OpenCode, Kimi Code, Gemini, Cursor, Copilot,
Muse Code, Devin and Grok Build, plus any CLI that accepts a prompt on stdin. The connector defines its
command, arguments, model argument and working-directory behaviour.

Two practical notes. A headless agent needs its noninteractive or auto-approval flag, or it will
hang waiting for a click that cannot happen — the presets set this for you. And the card's
**Test** action runs a small prompt through the CLI before it ever receives real work, which is
the fastest way to find out that a sign-in expired.

Every CLI card has a **light model** as well as a main one. Naming the same CLI as the brain your coding
agent runs on and as your triage brain is normal and cheap, and it is the light gear that keeps it cheap.

## Voice notes and dictation

A card under **AI · voice** turns speech into text: a voice note that arrives (a WhatsApp voice
message) and the microphone beside each box. Groq (Whisper), OpenAI transcription, Google Gemini
transcription, Deepgram and ElevenLabs Scribe take a key; **Any Whisper server** points at one you
run. Two run on this computer with no key, and the audio never leaves it: **TinyASR**, a small fast
model for each language, and **Local Whisper** (`pip install taskuary[voice]`). **Amazon Transcribe** runs on your own AWS account: each clip goes
to the S3 bucket named on the card, a job transcribes it, and the clip and its transcript are both
deleted once read. With no voice card a voice note still lands, filed with a line
saying it was not transcribed and why, its audio attached so one click transcribes it later.

**On Windows the mic is Windows voice typing.** With no voice card, pressing the mic puts the cursor in
the box and opens Windows' own voice typing bar (the same as pressing Win+H), which types what you say
straight into the box; press the mic again, or the bar's own stop, to end. Nothing is recorded by
Taskuary. If Windows needs a setting turned on, its bar asks. A voice card, when you set one up, is
used instead.

Open **Windows / browser voice** under **AI · voice** to choose and test built-in dictation.
**Browser speech recognition** uses the current tab's speech service where supported, such as
Chrome; on a Mac or Linux it is what a tab uses with no card. Edge carries the same speech API, but
its service often hears the speech and sends back no words (or answers "network" while online); when
that happens the mic says so in one line, with a button that switches it to your voice card or to
Windows voice typing. An explicit choice applies to microphone buttons in this browser or app window
and overrides a connected voice AI card for dictation. **Automatic** uses a connected card first,
then Windows voice typing, then browser speech.

The microphone test keeps its words on the card. On a Mac, click in the box and press the Dictation
key (or Fn twice).

## A vendor's own MCP server

Many cards — Dropbox, Figma,
Cloudflare, Vercel, Supabase, Zapier, Canva, PostHog, and for money and people Xero, BILL, Expensify, Ramp, Brex,
Mercury, Avalara, Deel, Greenhouse and Ashby, and about thirty more — are the vendor's own hosted MCP server,
added to your agent CLI. **Add** registers it in Claude Code and Codex on this computer; **Sign in**
opens the vendor's own sign-in page in your browser, once. Taskuary never holds that sign-in, so it
cannot list the server's tools: adding the card is your word that your agents may use all of them.
Where the same system has a card that brings its work in (Jira with Atlassian's server for Jira and Confluence,
Basecamp, Notion, Linear, Airtable, Monday.com, Todoist, Stripe, Sentry, Datadog and a dozen more), there is still
one card for it, and its page offers the two ways in at the top: **API** — Taskuary connects with the system's own
sign-in or key, and its work reaches your rail, reports and agents — and **MCP** — the vendor's own MCP server in
your agent CLI, so your agents use the system's own tools. Each says whether it is set up; set up either or both,
and the one card shows as connected.

A few servers sign in with a personal token instead — GitHub's, PagerDuty's, Smartsheet's and Wrike's.
Paste the token on the card and press **Add**: it goes into Claude Code's own configuration as the
header the vendor names. Codex reads such a token only from an environment variable, so these cards
add to Claude Code alone.

## A vendor's API, read with a key

DigitalOcean, Terraform Cloud, Better Stack, CircleCI, Buildkite, Coda, Intrinio, Benzinga, Tradier,
Diffbot, Mercury, Lattice, and the self-hosted Jenkins, SonarQube, Elasticsearch, Splunk, Dynatrace and Kubernetes each
take a key (and, when self-hosted, the address). Google Drive, OneDrive and Microsoft 365 files take
nothing: they read with the Google Sheets card's and the Outlook card's sign-ins. **Test** makes one
cheap read. A report or an agent then asks any address under that vendor's API by its path, and only
ever reads: a GET, or a POST only where the vendor reads that way (a search, a report query, a tracking
lookup), so a Tradier key on this card places no order.

The same road carries CRMs (Pipedrive, Copper), time tracking (Toggl Track, Harvest, Clockify), parcel
tracking (UPS, FedEx, USPS), analytics and BI (Google Analytics 4, Search Console and Google Ads on the
Google sign-in, Power BI on the Microsoft one, Meta Ads, Segment, Looker, Tableau, Metabase, Databricks,
dbt Cloud, Fivetran), commerce and billing (eBay, Etsy, WooCommerce, BigCommerce, Paddle, Chargebee,
Recurly, Zuora, Toast, Clover, Square, Shopify, Euka for TikTok Shop, SweepWidget giveaways), search
(Google Merchant Center on the Google sign-in, Bing Webmaster Tools), meetings and messages (Fathom, Textline),
Notion's pages and databases, publishing and marketing (TikTok, Ghost, Mailchimp, Kit, Vimeo) and Gong and
Veeva Vault. Where a vendor swaps your client id and secret for a short-lived session first,
the card does that itself. eBay, Etsy and TikTok take a user token that expires within a day for now -
a sign-in on the card comes later.

Some of these cards bring work in as well: WooCommerce orders waiting to ship, BigCommerce orders
awaiting fulfillment, comments on your Instagram posts and Facebook Page, messages to your Page, posts on
X that mention you, and WordPress comments held for moderation. Everyone who writes from outside is a
stranger until you trust them, and an order carries no author at all.

An **Obsidian** card takes the folder your vault is in and reads the notes there - never its .obsidian
folder, its trash, or anything outside it.

Some take more than a key, and the card asks for each piece:

- **A token swapped first** — Docker Hub (a personal access token), Charles Schwab, Workday and
  PointClickCare (a refresh token), Dynamics 365, SAP and ADP (a client id and secret), and CentralReach
  (the client id, secret and CR API key its Implementations Team issues your organization - its reads are
  only what your CentralReach API user is permitted, and nothing is written there: it is health information). Dynamics 365
  uses your company's own Microsoft app; ADP also needs its TLS client certificate and key files.
- **A key signed into each call** — NetSuite's token-based auth (account, consumer key and secret,
  token id and secret), Google Cloud's service-account key file (`pip install taskuary[gcp]`), and
  Epic and Oracle Cerner's SMART backend services: a private key whose public half the organization
  registered (`pip install taskuary[fhir]`). Their FHIR reads are only what the organization granted.
- **Credentials in the body** — Plaid, on the access token of an Item already linked to your app.
- **Your own gateway** — Interactive Brokers through the Client Portal gateway on this computer.

### Writes, on your press

Some of these cards also write, through the same key, and only the writes the card lists: Clockify time
entries and projects, Square customers and invoices, a Shopify Admin GraphQL call, Notion pages, edits and
comments, a text from your Textline number, SweepWidget entries and giveaways, a URL or sitemap submitted to
Bing or to Search Console, a product added to or removed from Merchant Center, and a Make.com scenario run, turned
on or turned off (its card names the scenario and the apps it uses). An agent's write is never
sent by itself: it waits on its task as a card that shows the method, the address and the body, and your
press sends exactly that, once. A schedule never runs one. Where the vendor refuses the key, the card says
what the key needs and where to fix it. Euka and Square also offer their own MCP servers on the same card.

A few vendors read by POST — UptimeRobot, Plaid, NetSuite's SuiteQL, Cloud Logging, and the fetches
of Browserbase, Oxylabs and Bright Data. Each card lists those paths, and a body goes nowhere else.
Each card says what your organization's admin has to give you; for an EMR or HR system that is
usually an approved app and a read-only role, set up on their side.

## Cards that sign in with your own app

Basecamp to-dos, Box, DocuSign, HubSpot, Salesforce, Threads, Webex, Zoom and Zoom Team Chat sign in
by OAuth, through an app **you** register at the vendor — Taskuary has no shared app anywhere. The
card names the vendor's developer console and shows the redirect URL to add there, which points back
at Taskuary on this computer (`http://127.0.0.1:<port>/api/oauth/callback`), so no public address
is needed. Paste the app's Client ID and Client Secret (each saves itself) and press **Sign in**: the
consent screen opens in a new tab, and the tokens come back here, sealed like every secret, and renew
themselves. Only you can press Sign in — an agent is refused it.

Threads accepts only an https redirect. Give your own tunnel's address under **redirect address** on
the card and the redirect URL follows it.

What comes in: Webex and Zoom Team Chat direct messages and the messages that @mention you; replies to
your Threads posts and posts that mention you (always as a stranger's words); HubSpot tickets and tasks,
and Salesforce cases and tasks, assigned to you; DocuSign envelopes waiting on your signature; Basecamp
to-dos assigned to you, and Pings and @mentions. People the vendor itself calls your colleagues are
known; a customer, a client or an outside contact is a stranger. Agents and reports read with the same
sign-in — Box files, Zoom meetings and recordings, HubSpot and Salesforce records, an envelope's status —
and only ever read.

## Mail and messages a vendor pushes

**Mailgun** keeps the mail a route stores, and Taskuary polls it: give the private API key and the
receiving domain, and no public address is needed. **LINE** (its Messaging API only pushes) and
**SendGrid Inbound Parse** post each message to Taskuary, so they need a public https address that
reaches this computer — a tunnel of your own, such as cloudflared or ngrok, pointed at Taskuary's
port. The card shows the path to put after that address. Each push proves itself before anything is
kept: LINE's signature with your channel secret, SendGrid's secret path (and its signature, when you
add the security policy's key). Only those paths answer under the tunnel's name — never the app.

**Substack** has no API. Replies and comments reach you as Substack's own emails, through your mail
card; give the card your publication's address and agents and reports read your posts from its feed.

## A system with no card

Search the catalogue first. When nothing matches, **Request** under the empty grid drafts a feature
request for that card, and the Assistant offers the same when you ask it to connect something the
catalogue lacks. You read the draft and submit it on GitHub yourself; nothing is filed for you.

## Adding another of the same kind

**Add another** on any card creates a second connection of that type with its own name,
credentials, roles and schedule. Use it for:

- a second mailbox, where one is yours and one is a shared team address;
- production and staging databases, so a report says which it read;
- two GitHub organisations, so repository discovery does not mix them.

Every prompt, report source and agent tool names the connection it used, so two cards of the same
type never become ambiguous downstream.

## Pushing something in yourself

Anything that can make an HTTP request can put an item on the rail:

```http
POST /api/ingest/push
Content-Type: application/json

{
  "subject": "Nightly export failed",
  "body": "The export returned exit code 1.",
  "from_email": "scheduler@example.com",
  "channel": "automation"
}
```

A file rides along as `"attachments": [{"name": "trace.png", "contentType": "image/png", "contentBytes": "<base64>"}]`.

It is on the timeline at once and goes through triage exactly like anything else; the answer carries its `message_id`.
Add `"wait": true` to have the answer wait for triage and carry the task it was put on. The full interactive API reference is at
`/api/docs` while Taskuary is running.
