Common questions about getting started, connecting accounts, and reviewing what Taskuary does.

## How is Taskuary different from Hermes Agent, Grok and other assistants?

**Taskuary turns incoming messages into tasks and prepares the agent's prompt automatically.**
Connect an AI and a work source. Inbox triage, task creation and handoff are built in.
You decide [which agents can start automatically](tasks-and-agents#what-an-agent-is-doing).

Say a customer emails about a failed export, a teammate adds a screenshot in Slack and the
customer replies with the missing date. Taskuary can group all three into one task and give
the agent the conversation and files. You don't have to build a workflow or paste the thread
into a prompt.

Features vary by plan, permissions and connected apps. Scroll across to compare assistants.

<div class="wide comparison" role="region" aria-label="Assistant comparison" tabindex="0">

| Feature | Taskuary | Hermes Agent | OpenClaw | Grok Bot | ChatGPT | Claude | Microsoft 365 Copilot | Gemini with Workspace | Lindy |
|---|---|---|---|---|---|---|---|---|---|
| **Inbox triage** | Automatic sorting and drafts | Built-in triage skill | Set up a workflow | Set up a routine | Set up a task | Run or schedule a task | Outlook can prioritize mail | AI Inbox surfaces to-dos | Automatic sorting and drafts |
| **From message to agent** | Automatic task and prompt. Auto-start you can turn off. | Run or schedule the skill | Set a trigger and instructions | Set a trigger and instructions | Set a trigger and instructions | Run or schedule a task | Set a trigger and instructions | Hand off a to-do or set up an agent | Automatic drafts. Set up other routines. |
| **Model options** | Multiple providers and local models | Multiple providers and local models | Multiple providers and local models | Multiple providers | OpenAI models | Claude models | Multiple providers | Gemini models | Multiple providers |
| **Model picker** | Yes | Yes | Yes | No | Yes | Yes | Yes | Yes | Yes |
| **Example sources** | Gmail, Slack | Gmail, Slack | Gmail, Slack | Gmail, Slack | Gmail, Slack | Gmail, Slack | Outlook, Teams | Gmail, Chat | Gmail, Slack |
| **Approval controls** | Configurable action approvals | Configurable command approvals | Configurable command approvals | Configurable action approvals | Configurable action approvals | Configurable action approvals | Configurable action approvals | Confirmation for some actions | Configurable action approvals |
| **Browser actions** | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| **Scheduled work** | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| **Phone access** | Messaging apps | Messaging apps | Mobile app or messaging apps | Mobile app | Mobile app | Mobile app | Mobile app | Mobile app | Messaging apps |
| **Where it runs** | Self-hosted | Self-hosted or cloud | Self-hosted | Cloud | Cloud | Local or cloud | Cloud | Cloud | Cloud |
| **Task history** | On your host | On your host if self-hosted | On your host | Cloud | Cloud | Cloud or local CLI history | Cloud | Cloud | Cloud |
| **Open-source license** | AGPL-3.0-only | MIT | MIT | None listed | None listed | None listed | None listed | None listed | None listed |
| **Pricing** | Free to self-host | Free to self-host | Free to self-host | [Paid plan](https://docs.grok.com/x-subscription/pricing) | [Free and paid plans](https://chatgpt.com/pricing/) | [Free and paid plans](https://claude.com/pricing) | [Per user and usage](https://www.microsoft.com/en-us/copilot/pricing/business) | [Workspace plans](https://workspace.google.com/pricing) | [Per user and usage](https://www.lindy.ai/pricing) |

</div>

[Grok Bot](https://docs.grok.com/grok-bot/faq) chooses a first-party or third-party model per task.
[Copilot Cowork](https://learn.microsoft.com/copilot/cowork/cowork-models) offers automatic and
manual selection. Claude includes Cowork and Claude Code. Browser access can require an extra
tool, an extension or admin approval. Approval controls vary by action.

Self-hosting means the software runs on your computer or server. Model calls and hosting can
still cost money. The history row describes where the assistant keeps its records. Connected
services and hosted models can also process data.

<details>
<summary>Sources and product documentation · Checked December 15, 2026</summary>

- **Taskuary** [Setup](index#choosing-the-ai-setup) · [Triage](how-it-works#what-triage-actually-decides) · [Agent starts](tasks-and-agents) · [Connections](connections) · [Routines](reports) · [Phone](phone)
- **Hermes Agent** [Inbox triage](https://hermesagent.com/docs/user-guide/skills/bundled/email/email-email-inbox-triage) · [Project](https://github.com/NousResearch/hermes-agent) · [Messaging](https://hermesagent.com/docs/user-guide/messaging) · [Models](https://hermesagent.com/docs/integrations/providers) · [Approvals](https://hermesagent.com/docs/user-guide/security) · [Browser](https://hermesagent.com/docs/user-guide/features/browser) · [Schedules](https://hermesagent.com/docs/user-guide/features/cron) · [Memory](https://hermesagent.com/docs/user-guide/features/memory) · [Cloud](https://hermesagent.com/cloud) · [Local models](https://hermesagent.com/docs/user-guide/local-models)
- **OpenClaw** [Inbox workflow](https://docs.openclaw.ai/tools/lobster) · [Project](https://github.com/openclaw/openclaw) · [Channels](https://docs.openclaw.ai/channels) · [Models](https://docs.openclaw.ai/concepts/model-providers) · [Approvals](https://docs.openclaw.ai/tools/exec-approvals) · [Browser](https://docs.openclaw.ai/tools/browser) · [Schedules](https://docs.openclaw.ai/automation/cron-jobs) · [Gmail](https://docs.openclaw.ai/cli/webhooks) · [iOS](https://docs.openclaw.ai/platforms/ios) · [Android](https://docs.openclaw.ai/platforms/android) · [Storage](https://docs.openclaw.ai/help/faq/where-things-live-on-disk)
- **Grok Bot** [Triggers](https://docs.grok.com/grok-bot/routine-triggers) · [Overview](https://docs.grok.com/grok-bot/overview) · [Plans](https://docs.grok.com/grok-bot/get-started) · [Approvals](https://docs.grok.com/grok-bot/approvals-security-and-privacy) · [Connectors](https://docs.grok.com/grok-bot/apps) · [Mobile](https://docs.grok.com/grok-bot/mobile)
- **ChatGPT** [Browser](https://help.openai.com/en/articles/20001280-using-cloud-browser-in-chatgpt) · [Agent](https://help.openai.com/en/articles/11752874-chatgpt-agent) · [Tasks](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt) · [Apps](https://help.openai.com/en/articles/11487775-connectors-in-chatgpt) · [Data](https://help.openai.com/en/articles/7039943-how-openai-handles-data-in-consumer-services) · [Approvals](https://help.openai.com/en/articles/20001495-managing-app-permissions-in-chatgpt)
- **Claude** [Inbox triage](https://claude.com/resources/guides/claude-cowork-product-guide/popular-use-cases) · [Cowork](https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork) · [Mobile](https://support.claude.com/en/articles/15520349-use-claude-cowork-on-web-desktop-and-mobile) · [Connectors](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities) · [Gmail](https://support.claude.com/en/articles/10166901-use-google-workspace-connectors) · [Browser](https://support.claude.com/en/articles/12012173-get-started-with-claude-in-chrome) · [Code](https://code.claude.com/docs/en/overview) · [Schedules](https://code.claude.com/docs/en/routines) · [Permissions](https://code.claude.com/docs/en/permissions) · [Data](https://code.claude.com/docs/en/data-usage) · [License](https://github.com/anthropics/claude-code/blob/main/LICENSE.md) · [Model picker](https://support.claude.com/en/articles/14554922-claude-code-user-faq)
- **Microsoft 365 Copilot** [Inbox priority](https://support.microsoft.com/en-us/outlook/copilot-outlook/prioritize-my-inbox) · [Data](https://learn.microsoft.com/en-us/copilot/microsoft-365/microsoft-365-copilot-privacy) · [Cowork](https://learn.microsoft.com/en-us/microsoft-365/copilot/cowork/use-cowork) · [FAQ](https://learn.microsoft.com/en-us/microsoft-365/copilot/cowork/cowork-faq) · [Models](https://learn.microsoft.com/en-us/microsoft-365/copilot/cowork/cowork-models) · [Browser](https://learn.microsoft.com/en-us/microsoft-365/copilot/cowork/cowork-local-browser) · [Schedules](https://support.microsoft.com/en-us/microsoft-365-copilot/schedule-your-most-used-copilot-prompts)
- **Gemini** [AI Inbox handoff](https://support.google.com/workspace-studio/answer/18992393?hl=en) · [Schedules](https://support.google.com/gemini/answer/16316416) · [Browser](https://support.google.com/gemini/answer/16596215) · [Data](https://knowledge.workspace.google.com/admin/gemini/generative-ai-in-google-workspace-privacy-hub) · [Models](https://gemini.google/subscriptions/) · [Model picker](https://support.google.com/gemini/thread/472706487/understanding-auto-in-the-gemini-model-picker)
- **Lindy** [Inbox triage](https://www.lindy.ai/product) · [Overview](https://www.lindy.ai/) · [Security](https://www.lindy.ai/security) · [Routines](https://docs.lindy.ai/teammate/routines) · [Apps](https://docs.lindy.ai/integrations/overview) · [Drafts](https://docs.lindy.ai/features/inbox-management/email-drafting) · [Messaging](https://docs.lindy.ai/features/imessage-sms) · [Model picker](https://www.lindy.ai/changelog)

</details>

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

On a Mac, download the app for an [Apple chip](https://github.com/ldbumble/taskuary/releases/latest/download/Taskuary-Mac-Apple.dmg) or an [Intel processor](https://github.com/ldbumble/taskuary/releases/latest/download/Taskuary-Mac-Intel.dmg), open it and drag Taskuary to Applications. The first time, macOS says it can't check the app: close that message, open System Settings, then Privacy & Security, and press Open Anyway.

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

No Taskuary tokens or seats exist: the app is free and open source under the [GNU AGPLv3](https://github.com/ldbumble/taskuary/blob/master/LICENSE). The AI is the only thing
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
- **Your jobs.** Taskuary can save routes after a long session on a big site of yours, and add new paths beside the old ones when a task finishes.
  You can undo changes from the task. Skills you write, import or edit require your approval for changes.
  See [Brains and skills](tasks-and-agents#brains-and-skills).
- **Your judgment.** Each verdict you correct becomes a lesson for the next message like it. See
  [How it works](how-it-works).

All of it lives in files on your machine that you can read, edit or delete. Taskuary trains no
model on it.
