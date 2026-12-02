# The words on taskuary.com

Every piece of text on the landing page, pulled out of the code and laid out as plain
writing. **Edit this file (or a copy of it) freely — you cannot break the site from here.**
Nobody has to touch HTML: whoever owns the repo pastes the approved wording back into
`site/index.html`, slot by slot, using the numbers below.

## Read this first (about "the login")

There isn't one, and that is not a permissions problem — there is no account to hand over.
taskuary.com is a single hand-written file (`site/index.html`) that Cloudflare re-publishes
every time it changes in GitHub. No CMS, no admin panel, no "edit page" button. The only
accounts involved are GitHub (where the file lives) and Cloudflare (which serves it), and
neither is a place you'd want to write copy.

Three ways to work, easiest first:

1. **This document.** Rewrite the slots below, send it back, it gets pasted in. No tools,
   no account, no markup. This is the recommended path and the reason this file exists.
2. **GitHub account.** An invite to the repo lets you edit this one file in the browser and
   get a private preview link of the real page before anything goes live. Still shaped like
   a developer tool, but it's one file and a pencil icon.
3. **Move the site onto Webflow/Framer** so there's a genuine visual editor. Honest cost:
   the animated hero is a custom renderer borrowed from the app itself and no page builder
   will host it as-is, so this means rebuilding the page. Not worth it at v0.3.

**To see the product before writing about it, you do not need a login either:**
<https://taskuary.com/demo/> is the real app running on invented work, in the browser,
no install and no sign-up.

## How to use the slots

Each slot has the text that's on the page now, and a suggested rewrite. The suggestions are
a first pass in one direction — *the product is that your work keeps moving and nothing gets
dropped; the agents are how, not what* — written to be argued with, not accepted. Strike
them out and write your own.

Keep roughly within the lengths noted; they're what the layout holds without reflowing badly.

---

## The copy as it stands (2026-12-02 - "Agents do the work. You approve." voice)

What it is: **AI agents that do your work; you approve what leaves** - the line the README and the agent design open
with. Refreshed against the product as it is today: an agent works each item as it arrives, every email, post and
merge waits as a card for one press, and the page names only what the repo confirms. Still left out on purpose:
**"HIPAA Certified"** (there is no official HIPAA certification and Taskuary has had no compliance audit; "HIPAA AI"
below is the name of an AI connection, not a claim) and **"Free in beta, limited time"** (it is MIT licensed and free).

| # | Slot | Now |
|---|---|---|
| 1a | Headline | `Agents do the work.` / accent `You approve.` |
| 1b | Under it | `Mail, chats, tickets and reports arrive in one list, and an agent works each one.` (bold) then `It reads the thread, looks things up, drafts the reply, builds the sheet, fills in the form. Where the next step is yours, it hands you one card to edit and press: Send, Post, Merge. Nothing is sent in your name until you press it.` |
| 1c | Button / line under | `Download today` / `Windows · or pip install taskuary on macOS and Linux · try it in your browser` |
| 1d | Four promises | `Runs on your computer` - Your data stays with you. · `Private by design` - Only what a task needs goes to your AI. Saved passwords are never shown to it. · `Free and open source` - No subscription. · `Minutes to set up` - Pick your AI and an inbox. |
| 2 | Three steps | `01 · IT ARRIVES` Everything in one place - Email, Teams, Slack, WhatsApp, tickets and reports - one list, sorted by what each needs from you. · `02 · IT GETS WORKED` An agent on each task - As it arrives, an agent reads the thread, looks things up and does the work. · `03 · IT GETS DONE` You press the last button - Every email, post and merge waits as a card. Edit it, press it, or say no. |
| 3 | What it does | `Everything people ask of you, in one list.` / Sorted as it arrives, worked by an agent, waiting on your press. |
| 3a-f | Six cards | Nothing goes out without you (`Every email, message and post is a card you can edit, send or turn down. What you typed is what goes.`) · Watch the work happen (`Each task is one chat: what the agent did, what it found, and the one step that needs you.`) · Reports in plain English (`"Every Monday, unpaid invoices over 30 days, to me and Erin." Read from your systems and sent on schedule.`) · Tell it once (`"Not our task." "Ray owns the ledger now." Every agent knows from then on, and your edits teach it how you write.`) · Uses the AI you have (`Claude Code, Codex or Gemini on your own plan, an API key, a local model, or your organisation's HIPAA AI: Gemini 4 Neon for hard work, Hydrogen for quick work.`) · Your data stays home (`Runs on your computer and keeps your data in one folder there. Only what a task needs goes to the AI you choose; with a local model, nothing leaves.` + a Privacy link) |
| 4 | Download | `Download today.` / One app, three ways to install. Everything stays in one folder on your computer. New to it? Start here. |
| 5 | Open source | `Built in the open.` / MIT licensed, and doing its author's own work every day. · Where it is: `One program on your computer, your data in one folder` · `15,000+ tests, run on Windows every push and on macOS every release` |
| 6 | Bottom strip | links incl. Privacy (docs/PRIVACY.md) · `it arrives → it gets worked → you approve` |
| - | Tab title / previews | `Taskuary — AI agents that do your work. You approve what leaves.` · search and social preview: `AI agents that work your mail, chats and tickets. Each one does the work and hands you one card to press: Send, Post, Merge. Free, open source, runs on your computer with the AI you already have.` |

The package description (`pyproject.toml`) and the CLI help still carry the earlier "AI work partner ... in the right
order" line; bring them in step when this copy is approved.
