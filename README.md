# Taskuary

[![CI](https://github.com/ldbumble/taskuary/actions/workflows/ci.yml/badge.svg)](https://github.com/ldbumble/taskuary/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/taskuary.svg?cacheSeconds=300&release=0.5.1.50&asof=0.5.1.49-live)](https://pypi.org/project/taskuary/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab.svg)](https://github.com/ldbumble/taskuary)
[![License: AGPL-3.0-only](https://img.shields.io/badge/license-AGPL--3.0--only-blue.svg)](https://github.com/ldbumble/taskuary/blob/master/LICENSE)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/ldbumble/taskuary/badge)](https://scorecard.dev/viewer/?uri=github.com/ldbumble/taskuary)
[![GitHub stars](https://img.shields.io/github/stars/ldbumble/taskuary?style=social)](https://github.com/ldbumble/taskuary)

**Taskuary brings email, chats and tickets into one task list.** AI agents can investigate requests, gather files and draft replies. You review the work and decide what to send.

**[Try the demo](https://taskuary.com/demo/)** · [Run locally](#run-locally) · [Documentation](https://taskuary.com/docs/) · [简体中文](https://github.com/ldbumble/taskuary/blob/master/README.zh-CN.md)

[![Taskuary turns a supplier email into a cost analysis and a draft reply. Play the 18-second demo with sound.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/taskuary-in-motion.webp)](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/Taskuary.mp4 "Watch with sound (18 seconds)")

## Try the demo

Your bakery’s supplier is raising butter prices by 9%. In the demo’s first task, an agent calculates that the increase will cost you $180 a month, or $540 over the winter. It drafts a request for a fixed price. You can edit the reply and simulate sending it.

The demo uses fictional data and simulated agent sessions. You don’t need an account or an AI key.

To try a different example step by step, open the [guided request](https://taskuary.com/demo/?demo=guided) or [follow the tour](https://taskuary.com/docs/tour).

- Open **Bakery - how did the autumn quarter go?** to review the supplier’s email alongside the bakery’s quarterly results.
- Open **Reconcile the August GL export** to see why the bank feed and general ledger differ by 4,180. The agent traced the difference to four transfers.

<details>
<summary>Run the demo on your computer</summary>

With Python 3.10 or later, run these commands in a terminal.

```bash
python -m pip install taskuary
taskuary --demo
```

Press Ctrl+C in the terminal to stop the demo.

</details>

<details>
<summary>Clear your list in Game view</summary>

In the [sample inbox](https://taskuary.com/demo/), switch to **Game**. Everything waiting on you stands in a line at your desk, one real task at a time. Send the reply, hand it to an agent or mark it done, and the next one steps up. Five make a round.

[![Taskuary’s Game view being played: a line of people at your desk, a reply sent, tasks marked done and a round finished.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/hero.webp?v=line)](https://taskuary.com/demo/)

</details>

## How Taskuary sorts messages

Taskuary checks where a message came from, who sent it, what’s already in the conversation and which rules you’ve set. Open **Came from** on a task to see the original messages.

| When a message arrives | What happens |
| --- | --- |
| A follow-up adds details to a request | Taskuary can add it to the original task alongside the files, decisions and checklist. |
| An agent can handle the request | On work from people you know, an agent can start by itself. You can turn that off, separately for general and coding agents, and choose **Send to agent** yourself. |
| You need to act | The task stays on your list. If a colleague takes it over, choose **Watch it** to follow the conversation. |
| It’s a newsletter, a thank-you or a routine update | The message can go to **FYI** without creating a task. |
| The sender is unknown or the message contains suspicious instructions for the agent | Taskuary waits for your review before starting an agent. |

### Six messages, three decisions

When reviewing an email, choose **Change** to edit the recipient or **Cc** and **Bcc** to copy someone. Apply or cancel each edit before sending. The Send button shows separate counts for Cc and Bcc.

In the example below, three audit emails become one task. Agents gather the audit files, investigate a discrepancy in the accounts and draft a WhatsApp reply. You can review, edit or dismiss each proposed message. A thank-you on Teams goes to **FYI**.

<picture>
  <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/triage-mobile.png">
  <img src="https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/triage.png" alt="Three emails become one audit task. Agents prepare the audit files, explain a 4,180 gap and draft a WhatsApp reply to Sam. You decide which to send. A Teams thank-you goes to FYI.">
</picture>

[How routing works](https://taskuary.com/docs/how-it-works)

## Review an agent’s work

**GitHub issues.** By default, you choose when to start a coding agent. You can enable automatic starts for trusted contributors in each repository. In this example, the agent reproduced an import failure, fixed it and ran the tests. You decide whether to open a pull request.

![The coding agent reproduces an import failure, fixes it, runs nine tests and asks about opening a pull request.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-code.png)

**Social posts.** Check the LinkedIn account, audience, wording and chart before you publish.

![A selected email opens a LinkedIn draft with its audience, chart and publishing controls.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-post.png)

### Follow up on a request

An agent can wait for someone to reply or check back at a specific time. If a supplier confirms a shipment but leaves out the tracking number, the agent can return to the original task and draft a follow-up asking for it.

Sending a reply leaves the task open. Choose **Mark done** when you’re finished. A later request can reopen the same task.

[More about tasks and agents](https://taskuary.com/docs/tasks-and-agents)

## Run locally

Taskuary is open source. The inbox and reports run on Windows, macOS and Linux. Running agents requires Windows or macOS.

### Install on Windows

[Download and run the installer](https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe), then open Taskuary from the Start menu. You don’t need to install Python separately.

### Install with Python

If you have Python 3.10 or later, you can install Taskuary from a terminal and open your workspace.

```bash
python -m pip install taskuary
taskuary
```

### Set up your workspace

1. Choose **Claude Code**, **Codex**, **Gemini**, an API provider or a local model. Your provider may charge for usage.
2. Before connecting a work account, review [what your AI provider receives](https://github.com/ldbumble/taskuary/blob/master/docs/PRIVACY.md) and [how approvals and saved permissions work](https://taskuary.com/docs/security).
3. Open **Connections** and add one inbox. Gmail with an app password is the quickest. Outlook and work or school Teams offer Acropora Email (publisher verification pending) alongside the default [register your own Microsoft app](https://taskuary.com/docs/connections#how-microsoft-sign-in-works).
4. Agents start by themselves on work from people you know. To start each one yourself, turn off auto-start in **Settings**. You can also set a daily limit on AI calls there. No limit is set at first.

Replies stay drafts until you press **Send**. Payments, merges and releases wait for your press too. Your AI approves a task's other steps, and holds what could do serious harm. You can also save a permission, or let a report or routine send to people you list. Direct actions on connected repositories and scheduled deliveries use their own permissions.

On a GitHub or GitLab repository you connect, a coding agent can push, comment and open pull requests without asking. Set that connection to **read** in **Settings → Agent permissions** to approve each one. You can revoke saved permissions there too.

## Get help or contribute

[Ask a question](https://github.com/ldbumble/taskuary/discussions) · [Report a bug](https://github.com/ldbumble/taskuary/issues/new/choose) · [Report a vulnerability](https://github.com/ldbumble/taskuary/blob/master/SECURITY.md)

[Development setup](https://github.com/ldbumble/taskuary/blob/master/CONTRIBUTING.md) · [Good first issues](https://github.com/ldbumble/taskuary/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) · [Code of conduct](https://github.com/ldbumble/taskuary/blob/master/CODE_OF_CONDUCT.md)

Current version **v0.5.1.50**. Check the [release notes](https://github.com/ldbumble/taskuary/releases) before upgrading. Breaking changes are possible until 1.0.

<details>
<summary>Daily PyPI installs</summary>

![Daily installs of taskuary from PyPI, mirror traffic excluded](https://raw.githubusercontent.com/ldbumble/taskuary/stats/downloads.svg)

</details>

## License

Taskuary is distributed under the [GNU Affero General Public License, version 3 only](https://github.com/ldbumble/taskuary/blob/master/LICENSE). Earlier MIT-licensed code retains its [original terms](https://github.com/ldbumble/taskuary/blob/master/LICENSE-MIT). See [notices](https://github.com/ldbumble/taskuary/blob/master/NOTICE) and [source for each release](https://github.com/ldbumble/taskuary/releases).
