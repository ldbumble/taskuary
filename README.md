# Taskuary

[![CI](https://github.com/ldbumble/taskuary/actions/workflows/ci.yml/badge.svg)](https://github.com/ldbumble/taskuary/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/taskuary.svg?cacheSeconds=300&release=0.5.0.30&asof=0.5.0.30-live)](https://pypi.org/project/taskuary/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab.svg)](https://github.com/ldbumble/taskuary)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/ldbumble/taskuary/blob/master/LICENSE)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/ldbumble/taskuary/badge)](https://scorecard.dev/viewer/?uri=github.com/ldbumble/taskuary)
[![GitHub stars](https://img.shields.io/github/stars/ldbumble/taskuary?style=social)](https://github.com/ldbumble/taskuary)

**Six inboxes. What actually needs you?**

Taskuary brings email, chats and tickets into one work list. It groups related messages, sets aside routine updates and lets AI agents get started on work you delegate.

**[Try a guided request](https://taskuary.com/demo/?demo=guided)** · [Explore the sample inbox](https://taskuary.com/demo/) · [Run locally](#run-locally) · [Docs](https://taskuary.com/docs/) · [简体中文](https://github.com/ldbumble/taskuary/blob/master/README.zh-CN.md)

The browser demo uses fictional messages and prepared agent work. Review a suggested reply and see a simulated send. No sign-in, inbox connection or AI key is needed.

[![Three messages from Teams, Gmail and WhatsApp come together as one task. An agent builds a weekly vendor spending dashboard.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/taskuary-in-motion.webp)](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/Taskuary.mp4)

[▶ Watch with sound · 18s](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/Taskuary.mp4) · [Windows installer](https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe)

If you’d like more people to find Taskuary, **[⭐ give it a star on GitHub](https://github.com/ldbumble/taskuary)**.

## Who decides what goes to an agent?

You can let agents investigate routine requests while keeping code changes for manual handoff. Taskuary checks the source, sender, conversation and your rules. Open **Came from** to see why a message landed where it did.

| When a message arrives | What happens |
| --- | --- |
| It changes an existing request | The new message can join the original task, alongside its files, decisions and checklist. |
| An agent can do the work | General and coding agents have separate auto-start settings. Eligible work can begin while you’re away. You can also choose **Send to agent** yourself. |
| It needs a person | It stays on your list. If a colleague has taken it on, choose **Watch it** to follow the thread. |
| It’s a newsletter, a thank-you or a routine update | It can go to **FYI** without opening a task. |
| The sender is unknown or the message looks like an attempt to steer the AI | Automatic work is held for your review. |

**Six messages, three approvals**

With auto-start enabled for these requests, agents gather the files, investigate the gap and draft a reply. You review each proposed send and can edit or dismiss it before anything goes out.

<picture>
  <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/triage-mobile.png">
  <img src="https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/triage.png" alt="Three emails become one audit task. Agents prepare the audit files, explain a 4,180 gap and draft a WhatsApp reply to Sam. You decide which to send. A Teams thank-you goes to FYI.">
</picture>

## What do you come back to?

Open **Reconcile the August GL export** in the [sample inbox](https://taskuary.com/demo/). The agent compared the bank feed with the export and found four transfers that explain the gap. You can inspect the work and decide what to tell the person who asked.

By default, GitHub issues wait for you to start an agent. You can enable automatic starts for trusted contributors per repository. Here, the agent reproduced a failed import, fixed it and ran the tests. The decision left for you is whether to open a pull request.

![The coding agent reproduces an import failure, fixes it, runs nine tests and asks about opening a pull request.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-code.png)

When someone asks for a public post, you can check the account, audience, wording and chart together. The list on the left keeps your other tasks in view.

![A selected email opens a LinkedIn draft with its audience, chart and publishing controls.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-post.png)

## What if the answer comes tomorrow?

An agent can wait for a particular person or set a time to check back. If a supplier confirms the shipment but leaves out the tracking number, the agent can pick up the same task with the original request, your instructions and the missing detail still in view.

Use **Mark done** when you’re finished. A later request can reopen that task. Sending a reply and closing the task are separate decisions.

[Walk through the demo](https://taskuary.com/docs/tour) · [How routing works](https://taskuary.com/docs/how-it-works) · [Tasks and agents](https://taskuary.com/docs/tasks-and-agents)

<details>
<summary>Explore the virtual office in Game view</summary>

Switch to **Game** in the [full demo](https://taskuary.com/demo/). The same work list becomes an office you can walk through. Visit the Agent Floor to see work in progress, then head to the Meeting Room to see who needs an answer.

[![Animated tour of Taskuary’s Game view, moving between the Agent Floor, Meeting Room and Memory Archive.](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/hero.webp?v=smooth)](https://taskuary.com/demo/)

</details>

## Run locally

Taskuary is open source and runs on your computer. Explore the built-in demo with fictional data and prepared agent sessions. No accounts or AI keys required.

**[Windows installer](https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe)** or Python 3.10+

```bash
python -m pip install taskuary
taskuary --demo
```

Stop the demo with Ctrl+C. Run `taskuary` for your own workspace. Open **Connections**, start with one inbox and check a familiar request before enabling automatic starts.

Choose **Claude Code, Codex, Gemini**, an API provider or a local model. Agents run on Windows and macOS. Linux supports the inbox and reports. Provider charges may apply.

Before connecting work accounts, review [what reaches your AI provider](https://github.com/ldbumble/taskuary/blob/master/docs/PRIVACY.md) and [how approvals and saved permissions work](https://taskuary.com/docs/security). You can revoke saved permissions in **Settings → Agent permissions**.

## Contribute

[Ask a question](https://github.com/ldbumble/taskuary/discussions) · [Report a bug](https://github.com/ldbumble/taskuary/issues/new/choose) · [Development setup](https://github.com/ldbumble/taskuary/blob/master/CONTRIBUTING.md) · [Good first issues](https://github.com/ldbumble/taskuary/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) · [Releases](https://github.com/ldbumble/taskuary/releases) · [Code of conduct](https://github.com/ldbumble/taskuary/blob/master/CODE_OF_CONDUCT.md) · [Report a vulnerability](https://github.com/ldbumble/taskuary/blob/master/SECURITY.md)

Early release **v0.5.0.30**. Breaking changes are possible before 1.0.

<details>
<summary>Daily PyPI installs</summary>

![Daily installs of taskuary from PyPI, mirror traffic excluded](https://raw.githubusercontent.com/ldbumble/taskuary/stats/downloads.svg)

</details>
