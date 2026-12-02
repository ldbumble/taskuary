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

## The copy as it stands (2026-12-02 - the owner's draft: "Your proactive work partner. Not another chat box.")

His words, in the page's own design, with every claim made true: no **"HIPAA-Certified"** (there is no official HIPAA
certification and Taskuary has had no compliance audit; "HIPAA AI" is the name of an AI connection, not a claim), no
**"100% local" / "never leaves your machine"** (it runs on your computer and keeps your data there; only what a task
needs goes to the AI you choose, and with a local model nothing does), and "never changes a system on its own" kept to
what is true: writes to his connected systems wait for his press. Every system named is in `taskuary/connectorcatalog.json`.

| # | Slot | Now |
|---|---|---|
| 1a | Headline | `Your proactive work partner.` / accent `Not another chat box.` |
| 1b | Under it | `Taskuary connects to your emails, chats, Slack, WhatsApp, Teams, texts, calendar invites, PDFs, spreadsheets, tickets and notifications` (bold) then `— turning every inflow into a prioritized task list, thinking through the next step with you, and waiting for your click before anything goes out.` |
| 1c | Button / line under | `Download today` / `Windows · or pip install taskuary on macOS and Linux · try it in your browser` |
| 1d | Four promises | `Runs on your computer` - Your data stays there. · `Built for sensitive work` - A HIPAA AI option for healthcare, legal and finance. · `Zero prompt engineering` - It starts working before you ask. · `Minutes to set up` - Engineered with real depth, never vibe-coded. |
| 2 | Three steps | `01 · INFLOW` Every inflow, one workspace - Emails, chats, texts, calendar invites, tickets, documents and notifications become one prioritized task list. · `02 · TASKUARY` It thinks through the next step - Taskuary sorts and preps each task: reads the thread, checks your files and calendar, drafts the reply. · `03 · YOU` Review it and press Send - Edit the card if you like, or say no. Nothing goes out until you press it. |
| 3 | Why Taskuary | `Simple to set up. Built with real engineering depth.` / Anyone can use it on day one, and developers can inspect the architecture underneath. Built over months of real-world beta testing by engineers with decades of experience. |
| 3a-f | Six cards | Hard-coded control (`Nothing leaves without your click. Taskuary never sends an email, posts a message or changes one of your connected systems on its own: it sits in a clean approval card until you review it and press Send.`) · All your tools (`Every inflow, one workspace. Connects to the tools you already use — Outlook, Gmail, Slack, Teams, WhatsApp, SMS, calendars, spreadsheets, CRMs and local files — without changing how your team works.`) · Zero prompt engineering (`It starts working before you ask. You don't have to know how to “talk to AI”: every email, chat, text, calendar invite, ticket, document or notification becomes a task that Taskuary sorts and preps for you.`) · Not vibe-coded (`Months of testing, decades of craft. This isn't a weekend prototype: Taskuary was engineered over months of rigorous beta testing by programmers with decades of experience, built for reliability.`) · Built for healthcare, legal and finance (`For work where privacy is non-negotiable: run it on your organisation's HIPAA AI, or on a local model. Or use Claude Code, Codex or Gemini on your own plan.`) · Local. Fully yours. (`Most AI tools live on someone else's cloud server. Taskuary runs on your own computer and keeps your mail, chats, client records and credentials there. Only what a task needs goes to the AI you choose; with a local model, nothing leaves.` + a Privacy link) |
| 3x | In action | `Taskuary in action` / See how Taskuary turns everyday inflow across your tools into finished, ready-to-approve work. · three app mocks, each inflow → what Taskuary worked out → the card that waits on the press: **Daily inflow** (Paula Vance asks to move Thursday's call; free slots; a calendar invite card, Send) · **Confidential intake** (a referral PDF from referrals@clinic.example, matched in a read-only EMR, only the referral went to the AI; a reply card, Send) · **Cross-system prep** (14 open QuickBooks bills against a vendor statement, CRM call notes, a brief for the 2:00 PM review; a `Bill for Payworth · $4,180 on QuickBooks` card, Enter the bill) |
| 3y | FAQ | Do I need to know how to write AI prompts? · Can Taskuary send emails or messages without me? (`Never. Every outgoing email, message, CRM update or financial entry is held in an approval card until you click Send.`) · Is it safe for health and financial data? (`It is built for it. Taskuary runs on your computer and keeps your data there, off third-party clouds. Only what a task needs goes to the AI you choose: your organisation's HIPAA AI, or a local model, where nothing leaves at all.`) · Is this just another vibe-coded wrapper? |
| 4 | Download | `Ready to put Taskuary to work?` / Download Taskuary for your computer today: one app, three ways to install, everything in one folder on your computer. New to it? Start here. |
| 5 | Open source | `Built in the open.` / MIT licensed, and doing its author's own work every day. · Where it is: `One program on your computer, your data in one folder` · `15,000+ tests, run on Windows every push and on macOS every release` · Get involved: `Star the project on GitHub to follow our engineering updates. Open an issue if something is off.` |
| 6 | Bottom strip | links incl. Privacy (docs/PRIVACY.md) · `your proactive work partner, on your computer` |
| - | Tab title / previews | `Taskuary — Your proactive, local work partner` · search preview: `Your proactive work partner. Not another chat box. Taskuary turns your email, chats, texts, calendar invites, files, tickets and notifications into a prioritized task list, thinks through the next step with you, and waits for your click before anything goes out. Runs on your computer.` |

The package description (`pyproject.toml`) and the CLI help still carry the earlier "AI work partner ... in the right
order" line; bring them in step when this copy is approved.
