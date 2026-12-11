Common questions about getting started, connecting accounts, and reviewing what Taskuary does.

## How is Taskuary different from Hermes Agent?

Taskuary starts with the work already coming in. It brings connected sources into one view,
sorts incoming items by what needs attention, and keeps the original conversation, the agent's
work, and any approval together. For example, a vendor's invoice request can land as a task
with a drafted reply ready for review. A receipt you only need to read can stay in **FYI**.

Hermes Agent is a general-purpose assistant with tools for chat, coding, browsing, and scheduled
work. You can set up similar workflows in Hermes. Taskuary has a work rail beside the Assistant,
and opening a task brings up its own canvas with the source conversation, the agent's work, and
the actions waiting for your approval.
See [How it works](how-it-works) and the [Hermes Agent documentation](https://hermesagent.com/docs/).

## Does every message become a task?

Taskuary can file a message as **FYI**, draft a reply, put work on your list, or route it to an
agent. It can also watch a thread someone else is handling. Your rules and corrections help
decide what happens next. See [How triage works](how-it-works#what-triage-actually-decides).

## What do I approve?

An agent can prepare a reply or propose a change to a connected system. Review the action on
its card and approve it when you're ready. You can also configure scheduled reports and routines,
and the private phone Assistant can answer you in that chat. See
[Action approvals](how-it-works#nothing-sends-itself), [Reports and routines](reports), and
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

- **Your documents.** The Knowledge base indexes folders on the machine and SharePoint libraries
  (manuals, SOPs, policies). Agents, the Assistant and reply drafts are handed the passages that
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
