Common questions about getting started, connecting accounts, and reviewing what Taskuary does.

## How is Taskuary different from Hermes Agent, Grok and other assistants?

Most assistants start when you type to them. Taskuary starts with the work already coming in: what
arrives in your mail, your chats and the systems you connect is sorted onto one rail, each piece
of work that needs doing becomes a task with its own agent, and every write - a reply, a post, a
change to a connected system - waits as a card until you press it. It runs on your own computer.

The table compares what each vendor's own pages say today. "Not stated" means we found no page of
theirs that says it, not that the feature is missing.

<div class="wide">

| | Taskuary | Hermes Agent | OpenClaw | Grok (app and Grok Bot) | ChatGPT | Claude (app, Cowork, Claude Code) | Microsoft 365 Copilot | Gemini with Workspace | Lindy |
|---|---|---|---|---|---|---|---|---|---|
| **Where it runs** | Your computer | Your computer or server; optional Hermes Cloud | Your computer or server | xAI's cloud; Grok Bot on a cloud computer | OpenAI's cloud | Cowork on Anthropic's servers; Claude Code on your computer or in Anthropic's cloud | Microsoft's cloud | Google's cloud | Lindy's cloud |
| **Where your data lives** | A SQLite file under `~/.taskuary/`; there is no Taskuary server | Files and SQLite under `~/.hermes/` | On your hardware | xAI's cloud; location not stated | OpenAI's systems; Enterprise and Edu can choose a region | Your Claude account; Claude Code also keeps transcripts on your computer | With your other Microsoft 365 content | Google's infrastructure | Lindy's cloud, encrypted; region not stated |
| **What starts the work** | Work arriving from your sources, sorted as it lands; or your own line | Your prompt, a chat message, a cron job | A chat message, a Gmail arrival, a scheduled automation | Your chat; Automations; Grok Bot also on Slack mentions | Your prompt; scheduled tasks; on paid plans, events such as new Gmail mail | Your prompt; scheduled tasks; Claude Code also GitHub events | Your prompt; scheduled prompts; Cowork also a matching email or Teams message | Your prompt; scheduled actions | Your ask; arriving email; routines on a schedule or event |
| **Sources it reads** | Outlook, Gmail and IMAP mail; Teams, Slack, WhatsApp, Telegram and other chats; trackers and repositories; databases and reports; any MCP server | Chat apps, email, MCP; Google Workspace through a skill | Chat apps, Gmail, MCP, plugins | Gmail, Calendar, Drive, Outlook, Teams, SharePoint, Salesforce, custom MCP | Drive, SharePoint, Outlook, Teams, Slack, GitHub, Notion and other connected apps | Google Workspace, Microsoft 365, Slack, remote MCP servers; local files in Claude Code | Your mail, calendar, chats, meetings and files through Microsoft Graph | Gmail, Calendar, Drive, Docs, Keep, Tasks, some third-party apps | Gmail or Outlook, calendar, Slack, Drive, Notion, MCP, many integrations |
| **Which AI it uses** | Your choice: Anthropic, OpenAI, Azure OpenAI, OpenRouter, xAI, a local model; your own Claude Code, Codex or other CLI subscription; your organisation's HIPAA AI | Many providers and local models; sign-in with some subscriptions | Hosted and local models; some subscription sign-ins | Grok models | OpenAI models | Claude models | Cowork: GPT, Claude and Grok models, as your admin allows | Gemini models | You pick the model per task; models not named |
| **Approval before it writes** | Every write is a card you press; you can give a routine step or a trusted repository a standing yes | Asks before dangerous shell commands (configurable); before sends, not stated | Command approvals configurable; before sends, not stated | Grok Bot shows a card before actions that need you; "Ask first" rules | Can ask before acting, by setting; event tasks pause for approval | Asks before Gmail sends by default; per-tool Always ask or Allow; Claude Code asks before commands and edits | Cowork asks before sending mail, posting in Teams or editing files | Task asks before sending, buying or submitting a form | Actions with outside impact wait for your OK; drafts are never sent unapproved |
| **Uses a browser** | Yes, with the optional `agent-browser` tool; acts that cannot be undone wait for you | Yes | Yes | Yes, Grok Bot | Yes, a cloud browser | Yes: Cowork's browser, Claude in Chrome | Yes: Cowork in your Edge (admin turns it on) | Yes: Task, in Chrome or a cloud browser | Yes |
| **Scheduled work** | Reports, the Advisor and routines | Cron jobs | Automations | Automations | Scheduled tasks | Scheduled tasks | Scheduled prompts | Scheduled actions | Routines |
| **On your phone** | Your Assistant over WhatsApp or Telegram, while your computer runs Taskuary | Through messaging apps | iOS and Android apps; messaging apps | iOS and Android apps | iOS and Android apps | iOS and Android apps | Copilot app for iOS and Android | Gemini mobile app | iMessage or SMS, a phone line, an iOS app |
| **Open source** | Yes, MIT | Yes, MIT | Yes, MIT | Not stated | Not stated | Claude Code: all rights reserved; the app, not stated | Not stated | Not stated | Not stated |
| **Price** | Free; you pay your AI provider, or nothing with a local model | Free; Hermes Cloud plans from $20 a month | Free | X subscription, free to $200 a month; Grok Bot from Premium, $30 | Free; Plus $20; Pro from $100; Business $20-25 a user | Free; Pro $20; Max from $100; Team $20-25 a seat | $30 a user a month, yearly; Copilot Business from $21 | Free; AI Pro $19.99; Workspace from $7 a user | Free trial credits; Team from $29.99 a user |

</div>

When another tool is the better pick:

- **You want an assistant to talk to, not a work list.** If your work does not arrive as mail and
  messages to sort, a chat assistant - ChatGPT, Claude, Grok, Gemini - asks less of you to start.
- **Your company lives in Microsoft 365 or Google Workspace and wants it run centrally.** Copilot
  and Gemini come with the suite, its admin controls and its data agreements; nothing to install.
- **You want one open agent to shape yourself.** Hermes Agent and OpenClaw are open frameworks
  with many chat channels and skills; Taskuary is a finished app with one way of doing the work.

Sources, checked 2026-12-11:
Hermes Agent [repository](https://github.com/NousResearch/hermes-agent), [messaging](https://hermesagent.com/docs/user-guide/messaging), [providers](https://hermesagent.com/docs/integrations/providers), [security](https://hermesagent.com/docs/user-guide/security), [browser](https://hermesagent.com/docs/user-guide/features/browser), [cron](https://hermesagent.com/docs/user-guide/features/cron), [memory](https://hermesagent.com/docs/user-guide/features/memory), [Hermes Cloud](https://hermesagent.com/cloud);
OpenClaw [repository](https://github.com/openclaw/openclaw), [channels](https://docs.openclaw.ai/channels), [model providers](https://docs.openclaw.ai/concepts/model-providers), [exec approvals](https://docs.openclaw.ai/tools/exec-approvals), [browser](https://docs.openclaw.ai/tools/browser), [cron jobs](https://docs.openclaw.ai/automation/cron-jobs), [Gmail](https://docs.openclaw.ai/automation/gmail-pubsub), [iOS](https://docs.openclaw.ai/platforms/ios), [Android](https://docs.openclaw.ai/platforms/android);
Grok [Grok Bot](https://docs.grok.com/grok-bot/overview), [Grok Bot setup](https://docs.grok.com/grok-bot/get-started), [approvals](https://docs.grok.com/grok-bot/approvals-security-and-privacy), [connectors](https://docs.grok.com/grok/connectors), [Automations](https://grok.com/news/grok-automations), [apps](https://docs.grok.com/grok/overview), [pricing](https://docs.grok.com/x-subscription/pricing);
ChatGPT [Work](https://help.openai.com/en/articles/11752874-chatgpt-agent), [scheduled tasks](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt), [connectors](https://help.openai.com/en/articles/11487775-connectors-in-chatgpt), [data](https://help.openai.com/en/articles/7039943-how-openai-handles-data-in-consumer-services), [residency](https://help.openai.com/en/articles/9903489-data-residency-and-inference-residency-for-chatgpt), [Plus](https://help.openai.com/en/articles/6950777-what-is-chatgpt-plus), [Pro](https://help.openai.com/en/articles/9793128-about-chatgpt-pro-tiers), [Business](https://help.openai.com/en/articles/8792828-what-is-chatgpt-business);
Claude [Cowork](https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork), [Cowork on mobile](https://support.claude.com/en/articles/15520349-use-claude-cowork-on-web-desktop-and-mobile), [connectors](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities), [Google Workspace](https://support.claude.com/en/articles/10166901-use-google-workspace-connectors), [Claude in Chrome](https://support.claude.com/en/articles/12012173-get-started-with-claude-in-chrome), [Claude Code](https://code.claude.com/docs/en/overview), [routines](https://code.claude.com/docs/en/routines), [permissions](https://code.claude.com/docs/en/permissions), [data](https://code.claude.com/docs/en/data-usage), [licence](https://github.com/anthropics/claude-code/blob/main/LICENSE.md), [pricing](https://claude.com/pricing);
Microsoft [privacy](https://learn.microsoft.com/en-us/copilot/microsoft-365/microsoft-365-copilot-privacy), [Cowork](https://learn.microsoft.com/en-us/microsoft-365/copilot/cowork/use-cowork), [Cowork FAQ](https://learn.microsoft.com/en-us/microsoft-365/copilot/cowork/cowork-faq), [Cowork models](https://learn.microsoft.com/en-us/microsoft-365/copilot/cowork/cowork-models), [Cowork browser](https://learn.microsoft.com/en-us/microsoft-365/copilot/cowork/cowork-local-browser), [scheduled prompts](https://support.microsoft.com/en-us/microsoft-365-copilot/schedule-your-most-used-copilot-prompts), [pricing](https://www.microsoft.com/en-us/microsoft-365-copilot/pricing), [enterprise](https://www.microsoft.com/en-us/microsoft-365-copilot/enterprise);
Gemini [scheduled actions](https://support.google.com/gemini/answer/16316416), [Task](https://support.google.com/gemini/answer/16596215), [Workspace privacy](https://knowledge.workspace.google.com/admin/gemini/generative-ai-in-google-workspace-privacy-hub), [plans](https://gemini.google/subscriptions/), [Workspace pricing](https://workspace.google.com/pricing);
Lindy [overview](https://www.lindy.ai/), [security](https://www.lindy.ai/security), [routines](https://docs.lindy.ai/teammate/routines), [integrations](https://docs.lindy.ai/integrations/overview), [email drafts](https://docs.lindy.ai/features/inbox-management/email-drafting), [iMessage and SMS](https://docs.lindy.ai/features/imessage-sms), [pricing](https://www.lindy.ai/pricing).
Taskuary's own column is this documentation: [Start here](index#choosing-the-ai-setup), [Connections](connections), [Reports](reports), [On your phone](phone).

## Does every message become a task?

Taskuary can file a message as **FYI**, draft a reply, put work on your list, or route it to an
agent. It can also watch a thread someone else is handling. Your rules and corrections help
decide what happens next. See [How triage works](how-it-works#what-triage-actually-decides).

## What do I approve?

An agent can prepare a reply or propose a change to a connected system. Review the action on
its card and approve it when you're ready. A saved permission can apply across tasks. You can also configure scheduled reports and routines,
and the private phone Assistant can answer you in that chat. See
[Action approvals](how-it-works#reviewing-an-action), [Reports and routines](reports), and
[On your phone](phone).

## Does it run locally?

Yes. Taskuary is an app on your own machine, not a service you sign up for. It keeps everything
in a SQLite file under `~/.taskuary/` and serves its interface at `http://127.0.0.1:7787`, for you
only. There is no Taskuary account and no Taskuary server: nothing you connect passes through us.

On Windows, [download Taskuary for Windows](https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe) - the installer - and run it.
Anywhere with Python 3.10+, it is `pip install taskuary`. Docker works too. From there, **Set up
Taskuary** walks four steps: who you are, one AI, one work source, and a first read. See
[Start here](index#install-on-windows).

To look before connecting anything, `taskuary --demo` runs the real interface over invented work
and cannot reach a real system.

## Can I install Taskuary on my phone?

Install and run Taskuary on your computer first. The Windows download is a desktop installer.
For phone access, connect WhatsApp or Telegram, then choose your private Assistant chat under
**Settings → Phone & chats**. Your computer needs to be running Taskuary to answer. See
[On your phone](phone).

## Is the WhatsApp connection official? Could my account be restricted?

Taskuary uses Baileys, an unofficial connection that links your WhatsApp account like a
WhatsApp Web session. WhatsApp can restrict the linked account or change how linked sessions work.
Local hosting, using WhatsApp only to bring in messages, and approving replies do not remove that risk.
Meta's official WhatsApp Business API is a separate product. Taskuary's built-in WhatsApp
connector uses Baileys even if you already have a Business API account.

Keep a primary or business-critical number disconnected. If you choose to try the integration,
use a separate number you can afford to lose. You can start with email only, and Telegram is
another option for using the Assistant from your phone. See [On your phone](phone) and
[WhatsApp's guidance on account restrictions](https://faq.whatsapp.com/1848531392146538/).

## Does it need internet access? What can the browser reach?

Taskuary itself only talks to the services you connect — your mailbox, your chat, your trackers and
the AI you chose. With a [local model](#do-i-need-to-buy-tokens), the AI calls never leave the machine.

When an agent needs a website, it drives a real browser on your machine (the optional
`agent-browser` tool), so it reaches whatever your machine can reach, over your network and VPN.
The page shows live beside the agent's terminal. The agent never sees a password or a 2FA code: you
press **Take over** and sign in yourself, or Taskuary types a sign-in you gave it (and, if you kept
the site's authenticator key, its code). A click that would pay, send or delete waits for your
**Approve**. Sites it should only *read* can go through
a search or reader connector instead, with no browser at all. See
[When the agent opens a browser](tasks-and-agents#when-the-agent-opens-a-browser).

## Do I need to buy tokens?

No Taskuary tokens or seats exist: the app is free and open source (MIT). The AI is the only thing
that costs, and you bring your own, in whichever of these you already pay for:

| You have | Taskuary uses |
|---|---|
| An API key (Anthropic, OpenAI, Azure OpenAI, OpenRouter) | the key, billed per use by that provider |
| A ChatGPT plan | **Sign in with ChatGPT**, billed to the plan under a weekly cap you set |
| A coding CLI subscription (Claude Code, Codex and others) | the CLI, with a light model for routine mail |
| None of these | Ollama or another local model server, at no cost per message |

Triage reads many messages and wants a small cheap model; coding wants a strong one. They can be
different. See [Choosing the AI setup](index#choosing-the-ai-setup).

## How can I tell whether I hit an AI usage limit?

If Taskuary opens, go to **Connections**, open the AI connection you use, and press **Test**.
If the result points to a limit, check usage or billing with that provider. For **Sign in with
ChatGPT**, check the weekly allowance for Taskuary in ChatGPT settings. If Taskuary itself
won't open, collect `taskuary.log` from the `~/.taskuary/` folder after a launch attempt.
See [Choosing the AI setup](index#choosing-the-ai-setup).

## Will you sign a BAA? Can it handle patient data?

There is no Taskuary service holding your data, so there is nothing for us to sign a BAA for —
the data stays on your machine and in the systems you already use. The agreements that matter are
the ones you hold with whoever *does* receive data:

- **The AI provider.** A hosted model receives the text of what it reads. If that can include PHI,
  use a provider and account under your organisation's BAA (Azure OpenAI and the enterprise tiers
  of the major providers offer one), or a local model, which sends nothing out.
- **Your mail and other systems.** Taskuary reads them with your own sign-in, so the BAA you
  already hold with them still applies.

Before a prompt reaches a hosted model, Taskuary replaces recognisable credentials with
placeholders. PHI may still be present. Ask your compliance team to review the full workflow
before connecting patient data, including the device, model, connected services, access controls,
and any required BAAs. Choosing a local model or signing a BAA with a model provider addresses
only part of that review. See [What leaves your machine](index#what-leaves-your-machine) and
[HHS guidance on HIPAA and cloud computing](https://www.hhs.gov/hipaa/for-professionals/special-topics/health-information-technology/cloud-computing/index.html).

## Can it be trained on our software?

Not by retraining a model — it learns the way a new hire does, by being given the material and
corrected on the job:

- **Your documents.** The Knowledge base indexes folders on the machine, SharePoint libraries, the
  folders and pages of your connected Google Drive, OneDrive, Box, Notion and Obsidian, and the files
  you add to it (manuals, SOPs, policies). Agents, the Assistant and reply drafts are handed the passages that
  bear on the work. See [Connections](connections#data-and-report-sources).
- **Your systems.** Connect what has an API; for what only has a web screen, the agent works it in
  the browser while you watch.
- **Your jobs.** The first time an agent does a kind of job, it can draft a skill — what
  the job is, when to use it, and how it is done. Approve it and the agent on the next job
  like it reads it. See [Brains and skills](tasks-and-agents#brains-and-skills).
- **Your judgment.** Each verdict you correct becomes a lesson for the next message like it. See
  [How it works](how-it-works).

All of it lives in files on your machine that you can read, edit or delete. Taskuary trains no
model on it.
