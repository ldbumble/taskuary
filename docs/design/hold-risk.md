# Say the risk at a hold

The owner, 2026-12-13: a task held for a sender he has not trusted read only "You have not trusted <sender> yet: nothing runs on
this until you do". A first-time contributor's two-file pull request read exactly like a message trying to steer the agent, so
he was vouching blind. "Explain the risk of the input when you hold it. Of course." (gap 12 in
[browser-agent-gaps.md](browser-agent-gaps.md)).

## What was built

- **One function says the hold**: `origin.held_said`. It writes the trust sentence, then `origin.risk`. The hold
  (`origin.hold`) carries the whole line, plus `joined`, the variant for a thread an agent already worked. The task chat
  (`chatlog._serve` → `HeldStart`), the rail's held box (`funnel.idle_state`, the row's `why_idle`) and the phone
  (`remote_assistant.hold_line`) all read that line. Every refusal that quotes `h['line']` (server, `launch_mode`, general)
  says the same thing.
- **`origin.risk` reads only stored facts.** It makes no model call. It says exactly one of three things:
  - *Flagged when it came in as trying to steer the agent: …* (or *as a scam aimed at you: …*), taken from `message.Danger`
    and `DangerAim`, which triage or ranking wrote;
  - *Checked when it came in: nothing in it tries to steer the agent.*, when every held line has a verdict with `danger_read`;
  - *Not checked for tricks when it came in.*, when any held line has no verdict, a degraded one, a verdict kept before this
    change, or an unusable `danger`.
- After that come the facts that size the risk: *Their first message to you* or *They wrote N times before* (earlier mail
  from that address), and what the input carries: a pull request's changed files (count and up to three names), its
  attachments (names) and its links.
- **Triage marks what it could read.** `triage` sets `danger_read` on a verdict when its `danger` answer named an attack
  (`danger_of`) or was plainly none (`danger_none`). A bare sentence or an unknown kind sets nothing, so it reads as not
  checked. Older verdicts lack the mark and read as not checked, as they should.
- **A pull request's files are stored.** The read-only review's diff fetch (`strangerpr.material`) records the file
  names from the diff's own headers onto the line's `MailMetaJson.pr_files`, using `store.note_message_meta`.
- **The stored hold stays current.** The hold's signature now covers the line's route verdicts, its `Danger`, its
  `MailMetaJson` and its attachments, and `origin.RULES` moved to 8, so every stored hold is judged again once.
- **Trust is unchanged.** A flag grants nothing and takes nothing. The Trust press, its label and what it starts are as
  before (locked rule 13).

Tests (tests/test_trust_buttons.py, at the end): flagged, a scam, checked versus never checked, triage's mark, a pull
request with its files, an email with an attachment from a sender who wrote before, and every surface saying the one line.

## What was deleted

- `remote_assistant.HOLD_LINE`, the phone's own wording ("not on your domain, and you have never written to them"), which
  was never checked against the data.
- `chatlog` formatting `JOINED_LINE` itself. It now reads the hold's `joined`.
- The rail's held box no longer words a stranger hold from the route's saved reason. A task `origin.hold` holds is said by
  the hold.

Not changed: the decision strip's fact line (`rulebook` state `stranger`, "First mail from <domain>.") still stands beside
the hold on the phone. It is a separate component, and it now partly repeats the hold's sender fact. Folding it in is the
next step.

## See it on the demo world

```
TASKUARY_TOKEN=<any> taskuary --demo --no-browser --port 8765
```

Open `http://127.0.0.1:8765/#task=12` with that token in `localStorage.taskuary_token`. The held GitHub issue
(northwind/importers#214) reads: *You have not trusted Marcus Reed yet: nothing runs on this until you do. Checked when it
came in: nothing in it tries to steer the agent.* The demo's seeded triage readings carry `danger_read`, so its holds say
they were checked. [docs/hold-risk.png](../hold-risk.png) is that
frame, taken against the demo world.
