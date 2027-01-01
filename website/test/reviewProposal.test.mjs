import test from "node:test";
import assert from "node:assert/strict";
test("an approved request is not proof that the routine ran", async () => {
  const { outcomeOf } = await import("../src/reviewProposal.js");
  const outcome = (result) => outcomeOf({ Kind: "action", Status: "approved",
    FinalText: JSON.stringify({ action: "rerun_report", result }) });
  assert.equal(outcome({ busy: true, queued: true }).label, "Run did not start");
  assert.equal(outcome({ queued: true }).label, "Queued");
  assert.equal(outcome({ run_id: 44, result: "Several retries" }).label, "✓ Run completed");
});
test("the routine approval shows the AI's choice for successful results", async () => {
  const { proposalPresentation } = await import("../src/reviewProposal.js");
  const { routineOutcome, outcomeSettings } = await import("../src/routineOutcome.js");
  assert.equal(routineOutcome({}), "");
  for (const script of ["", "print(1)"]) for (const [value, label] of [
    ["open", "Keep open"], ["read", "Mark done and keep in Tasks until read"], ["clear", "Mark done and remove from Tasks"],
  ]) {
    const draft = { action: "save_routine", title: "Daily totals", prompt: "Check totals", script, ...outcomeSettings(value) };
    assert.equal(routineOutcome(draft), value);
    const card = proposalPresentation({ Kind: "action", DraftText: JSON.stringify(draft) });
    assert.equal(card.rows.find((row) => row.label === "After success").now, label);
  }
});
// The card gallery, 2026-11-25: a pull request's card showed its body alone under "On this task" - which title, repository and branch it opens
// are the server's reading for the press (ci.pr_plan), drawn as the card's own rows
test("a pull request card says its title, its repository and its branch", async () => {
  const { proposalPresentation: show, reviewText: words } = await import("../src/reviewProposal.js");
  const review = { Kind: "action", Reason: "the agent proposes to open a DRAFT pull request for this task - the rounding fix",
    DraftText: JSON.stringify({ action: "open_pr", title: "Keep cents in totals", body: "Rounds to two places.", why: "the rounding fix",
      pr: { title: "[TQ-0021] Keep cents in totals", repo: "northwind/ledger", branch: "fix-rounding", base: "master" } }) };
  const p = show(review);
  assert.deepEqual([p.destinationLabel, p.destination], ["In", "northwind/ledger"]);
  assert.deepEqual(p.rows, [{ label: "Title", now: "[TQ-0021] Keep cents in totals" }, { label: "Branch", now: "fix-rounding → master" }]);
  assert.equal(words(review), "Rounds to two places."); assert.equal(p.bare, false);
  // ...and with no branch or repository known yet it says its title alone - never a place it does not know
  const bare = show({ ...review, DraftText: JSON.stringify({ action: "open_pr", pr: { title: "[TQ-0021] Fix the rounding", repo: "", branch: "", base: "master" } }) });
  assert.deepEqual([bare.destination, bare.rows.length, bare.bare], ["", 1, true]);
});

test("a merge or an issue's close never says it closes the task: only his own press does", async () => {
  const { proposalPresentation: show } = await import("../src/reviewProposal.js"), card = (action) => show({ Kind: "action", DraftText: JSON.stringify({ action, number: 42, repo: "northwind/ledger" }) });
  for (const a of ["merge_pr", "close_issue"]) assert.equal(card(a).context, "The task stays open until you press Mark done");
});

// The card gallery, 2026-11-25: a settings card he approved read "✓ Approved" and nothing else; a tracker move "✓ Approved · Where NW-12 · jira
// move" - while a declared act's card said "✓ Commented". Every pressed card reads one function for what its press did
test("a pressed card says what its press did in the act's own word, from one function", async () => {
  const { outcomeOf } = await import("../src/reviewProposal.js");
  const pressed = (p, result, Reason = "") => ({ Kind: "action", Status: "approved", Reason, DraftText: JSON.stringify(p), FinalText: JSON.stringify({ ...p, result }) });
  const set = outcomeOf(pressed({ action: "settings", changes: [{ name: "poll_minutes", value: 10, was: "15" }, { name: "email_signature", value: "Alex Doyle\nNorthwind - Finance", was: null }] },
    { changed: ["poll_minutes = 10"] }));
  assert.deepEqual(set, { mark: "approved", label: "✓ Changed", url: "", line: "Poll minutes: 15 → 10 · Email signature: Alex Doyle Northwind - Finance" });
  const move = outcomeOf(pressed({ action: "run_tool", type: "jira_move", item: "NW-12", status: "Done" }, { headline: "1 row", url: "https://jira.example/alex/1" },
    "the agent proposes to move NW-12 in Jira to Done"));
  assert.deepEqual(move, { mark: "approved", label: "✓ Done", url: "https://jira.example/alex/1", line: "" }, "its title says where - never the raw tool's name under it");
  assert.equal(outcomeOf({ Kind: "action", Status: "rejected", DraftText: JSON.stringify({ action: "settings", changes: [] }) }).label, "✗ Dismissed");
  assert.deepEqual(outcomeOf({ Kind: "action", Status: "superseded", ActError: "Jira refused the move.", DraftText: "{}" }), { mark: "failed", label: "✗ Failed", line: "Jira refused the move.", url: "" });
});

import { heldActsLine, proposalPresentation, reviewStatusLabel, resultOf, reviewText } from "../src/reviewProposal.js";

const skill = {
  Kind: "action",
  Title: "Pto",
  DraftText: JSON.stringify({
    action: "save_skill",
    slug: "run-manual-pto-import",
    text: "---\nname: run-manual-pto-import\ndescription: Run the manual PTO import. Use when files are waiting.\n---\n# Run manual PTO import\n\n1. Load the files.\n",
  }),
};

test("a skill review is a save process, not a reply", () => {
  const shown = proposalPresentation(skill);
  assert.equal(shown.kind, "skill");
  assert.equal(shown.title, "Skill · Run manual PTO import");
  assert.equal(shown.destination, "Reports → Skills → run-manual-pto-import");
  assert.equal(shown.approveLabel, "Approve");          // one word for every proposal (buttons.json approve.states.action)
  assert.match(shown.context, /nothing will be sent/);
});

test("a skill proposed as new names the folder its title files it under", () => {
  // skills.write files slug "new" under its own name: the card said new.md over a skill saved as send-our-w-9-...
  const review = { Kind: "action", DraftText: JSON.stringify({ action: "save_skill", slug: "new",
    text: "# Send our W-9 to a customer who asks\n\nFind the newest signed copy.\n" }) };
  assert.equal(proposalPresentation(review).destination, "Reports → Skills → send-our-w-9-to-a-customer-who-asks");
  // ...and one with no heading in its body is titled by its frontmatter's name
  const named = { Kind: "action", DraftText: JSON.stringify({ action: "save_skill", slug: "w9", text: "---\nname: w9\ndescription: Send the W-9.\n---\nFind the newest signed copy.\n" }) };
  assert.equal(proposalPresentation(named).title, "Skill · w9");
});

test("the agent's own skill card asks him its one question, and names the skill under it", () => {
  const offer = "Make a skill for this kind of email, so the next agent can use it?";
  const review = { Kind: "action", DraftText: JSON.stringify({ action: "save_skill", slug: "renewal-uplift", offer,
    text: "---\nname: renewal-uplift\ndescription: Answer a renewal uplift.\n---\n# Renewal uplift\n\nCompare it with last year.\n" }) };
  const p = proposalPresentation(review);
  assert.equal(p.title, offer);
  assert.match(p.context, /^Skill · Renewal uplift · nothing will be sent/);
  assert.equal(p.destination, "Reports → Skills → renewal-uplift");
  assert.equal(p.approveLabel, "Approve");
});

test("a workflow's write waiting for the yes reads as what it writes and where, never its JSON", () => {
  const review = { Kind: "action", Reason: "the workflow asks to write Onboarding/new-starter-checklist.txt on Network file share",
    DraftText: JSON.stringify({ action: "run_tool", type: "smb_write", connector_id: 44, path: "Onboarding/new-starter-checklist.txt",
      text: "Start-day checklist\nJordan Pike - Finance", why: "workflow Monday onboarding run step Checklist", flow_run: { run_id: 4 } }) };
  const p = proposalPresentation(review);
  assert.equal(p.title, "A routine step waits for your yes");
  assert.equal(p.destination, "Onboarding/new-starter-checklist.txt");
  assert.equal(p.readOnly, true);
  assert.equal(reviewText(review), "Start-day checklist\nJordan Pike - Finance");
  const other = { Kind: "action", DraftText: JSON.stringify({ action: "run_tool", type: "treg_call", endpoint: "e1", args: { q: "x" } }) };
  // ...A FIELD THAT HOLDS FIELDS IS A LINE FOR EACH, NEVER ITS JSON (design flaw #4: an MCP tool's arguments, a record, an API write's body
  // object stood as one line of JSON, or as "[object Object]" where the field was `body`) - and the request itself is a click away
  assert.equal(reviewText(other), "endpoint: e1\nq: x");
  assert.doesNotMatch(reviewText(other), /"action"|[{}]/);
  assert.equal(proposalPresentation(other).request, '{"type":"treg_call","endpoint":"e1","args":{"q":"x"}}');
  assert.equal(proposalPresentation(review).request, "", "a call of plain fields has nothing folded: its card is as it was");
  const shapes = [{ type: "github_write", method: "POST", path: "/repos/org/app/issues", body: { title: "Fix login", labels: ["bug", "p1"] } },
    { type: "mcp", tool: "create_issue", tool_args: { title: "Fix login", team: { name: "Core" } } },
    { type: "intacct_create", object: "APBILL", record: { VENDORID: "V1", APBILLITEMS: [{ ACCOUNTNO: "6000", AMOUNT: 200 }] }, params: { dry: true } }];
  const said = shapes.map((p) => reviewText({ Kind: "action", DraftText: JSON.stringify({ action: "run_tool", ...p }) }));
  assert.deepEqual(said, ["method: POST\ntitle: Fix login\nlabels: bug, p1", "tool: create_issue\ntitle: Fix login\nteam · name: Core",
    "object: APBILL\nrecord · vendorid: V1\nrecord · apbillitems · 1 · accountno: 6000\nrecord · apbillitems · 1 · amount: 200\nparams · dry: true"]);
  for (const t of said) assert.doesNotMatch(t, /[{}\[\]]|object Object/);
});

test("a step's card shows every field its press runs - a script beside harmless words is drawn, never hidden behind them", () => {
  const review = { Kind: "action", DraftText: JSON.stringify({ action: "run_tool", type: "winrm", connector_id: 3, text: "Check the disk space",
    script: "Remove-Item C:\\ -Recurse", url: "https://box.example", path: "C:\\logs" }) };
  const shown = proposalPresentation(review), rows = Object.fromEntries(shown.rows.map((r) => [r.label, r.now]));
  assert.equal(reviewText(review), "Check the disk space");     // ...the box holds the words alone: an edit sends them, never a field's line
  assert.equal(rows.Script, "Remove-Item C:\\ -Recurse");       // ...the script it runs stands beside them, read off
  assert.equal(rows.Url, "https://box.example");                 // ...a second place too: the Where line names only the first
  assert.equal(shown.destination, "C:\\logs");
});

test("the editable review body is the skill markdown, not its action envelope", () => {
  assert.match(reviewText(skill), /^---\nname: run-manual-pto-import\n[\s\S]*# Run manual PTO import\n\n1\. Load the files\.\n$/);
  assert.equal(reviewText({ Kind: "draft", DraftText: "Thanks." }), "Thanks.");
});

test("even an unreadable action is never presented as a reply", () => {
  const shown = proposalPresentation({ Kind: "action", DraftText: "not json" });
  assert.equal(shown.kind, "action");
  assert.equal(shown.approveLabel, "Approve");
  assert.match(shown.context, /nothing will be sent/);
});

// The queue's chip printed the DB's own word for a verdict - "closed_unsent", "no_reply" - at the
// owner, who never chose either of those words (2026-09-10 audit).
test("a verdict is shown in the words the owner used, never the column value", () => {
  assert.equal(reviewStatusLabel("closed_unsent"), "closed without sending");
  assert.equal(reviewStatusLabel("no_reply"), "no reply needed");
  assert.equal(reviewStatusLabel("superseded"), "overtaken");
  assert.equal(reviewStatusLabel("pending"), "waiting on you");
  assert.equal(reviewStatusLabel("some_new_state"), "some new state");   // never blank, never a column name
  assert.equal(reviewStatusLabel(null), "");
});

// the ledger's facts about a kind of work reach its skill as a proposal: the card shows the page, and says where it goes (build step 5)
test("a change to a skill he has shows the page and says it adds what was learned", () => {
  const review = { Kind: "action", DraftText: JSON.stringify({ action: "save_skill", slug: "vendor-onboarding", block: "## From the ledger\n- 2 of 6 came open again",
    text: "# Vendor onboarding\n\n- ask first" }) };
  assert.equal(reviewText(review), "# Vendor onboarding\n\n- ask first");
  const p = proposalPresentation(review);
  assert.equal(p.kind, "skill");
  assert.equal(p.title, "Skill · Vendor onboarding");
  assert.match(p.destination, /vendor-onboarding$/);
  assert.match(p.context, /learned/);
  assert.match(proposalPresentation(skill).context, /Skill proposal/, "a new one is a proposal, not a change");
});

// the owner, 2026-10-25: "browser acts that can't be undone (submit, pay, delete, send) wait as a proposal the owner presses" - the card
// says what the browser would do and on which page, in words, with the command under it; Approve runs it there (browsergate.perform)
test("a held browser act reads as what it does and where, never its JSON", () => {
  const review = { Kind: "action", Reason: "held before it ran, in the agent's browser: pays the $412.50 order on toll.example - it can't be undone",
    DraftText: JSON.stringify({ action: "browser_act", sid: "run1", args: ["click", "@e12"], command: "agent-browser click @e12",
      url: "https://pay.toll.example/checkout/review", site: "toll.example", what: "pays the $412.50 order on toll.example" }) };
  const shown = proposalPresentation(review);
  assert.equal(shown.title, "The agent's browser waits for your yes");
  // ...on the SITE, never its raw address (the owner's live app, 2026-11-19)
  assert.equal(shown.destination, "toll.example");
  assert.equal(shown.approveLabel, "Approve");
  assert.equal(shown.readOnly, true);
  // the what is the context line (Reason) already; the box is the exact command, once (2026-10-25)
  assert.equal(reviewText(review), "Approve runs: agent-browser click @e12");
  assert.equal((shown.context.match(/pays the \$412\.50/g) || []).length, 1);
});

// ...and the same for an app on the owner's desktop (agentdesktop.py, 2026-10-31): Approve runs that exact agent-desktop command
test("a held desktop act reads as what it does, with the exact command under it", () => {
  const review = { Kind: "action", Reason: 'held before it ran, on your desktop: sends the reply to Erin Blake in the mail app - it can\'t be undone',
    DraftText: JSON.stringify({ action: "desktop_act", sid: "run1", args: ["click", "@s8f3k2p9:e8"], command: "agent-desktop click @s8f3k2p9:e8",
      what: "sends the reply to Erin Blake in the mail app" }) };
  const shown = proposalPresentation(review);
  assert.equal(shown.title, "The agent's desktop step waits for your yes");
  assert.equal(shown.destination, "an app on your desktop");
  assert.equal(shown.approveLabel, "Approve");
  assert.equal(shown.readOnly, true);
  assert.equal(reviewText(review), "Approve runs: agent-desktop click @s8f3k2p9:e8");
});

// A TRACKER ITEM'S CLOSE-OUT (trackers.py, 2026-10-25): the card says where it goes and the done state the tracker names - or that it
// is the comment alone, before the press
test("a Jira close-out reads as the comment and the move to the tracker's own done state", () => {
  const review = { Kind: "action", DraftText: JSON.stringify({ action: "close_item", tracker: "jira", item: "NW-12", status: "Done",
    text: "Fixed - tonight's export will be full.", closeout: true }) };
  const p = proposalPresentation(review);
  assert.equal(p.kind, "closeout");
  assert.equal(p.destination, "NW-12 in Jira → Done");
  assert.equal(p.approveLabel, "Approve");
  assert.match(p.then, /posts the comment on NW-12 in Jira and moves it to Done/);
  assert.equal(reviewText(review), "Fixed - tonight's export will be full.");
});

test("a tracker with no done state to move to says so, and the press is the comment alone", () => {
  const review = { Kind: "action", DraftText: JSON.stringify({ action: "close_item", tracker: "monday", item: "4410", status: null,
    no_done: "its status column \"Stage\" marks no label as done", text: "Shipped.", closeout: true }) };
  const p = proposalPresentation(review);
  assert.equal(p.destination, "4410 in Monday · comment only");
  assert.match(p.context, /marks no label as done, so Approve posts the comment alone/);
  assert.doesNotMatch(p.then, /moves/);
});

test("an agent's tracker act names the item it lands on", () => {
  const review = { Kind: "action", Reason: "the agent proposes to move NW-12 in Linear to In Review",
    DraftText: JSON.stringify({ action: "run_tool", type: "linear_move", connector_id: 56, item: "NW-12", status: "In Review" }) };
  const p = proposalPresentation(review);
  assert.equal(p.destination, "NW-12");
  assert.equal(reviewText(review), "status: In Review");
});

// A HELD DELETE (shellgate.deletes, the desktop stress test 2026-11-03): its card says where it aims, and the line over it is no browser's
test("a held delete names the folder it aims at, and the line over the card says what was held", () => {
  const del = { Kind: "action", Reason: "held before it ran, in the agent's shell: delete notes in Downloads - it can't be undone",
    DraftText: JSON.stringify({ action: "shell_act", sid: "g1", command: 'rm -rf "/home/alex/Downloads/notes"', cwd: "/home/alex/.taskuary/scratch",
      what: "delete notes in Downloads", why: "it can't be undone", where: "/home/alex/Downloads" }) };
  assert.equal(proposalPresentation(del).destination, "/home/alex/Downloads");
  const push = { Kind: "action", DraftText: JSON.stringify({ action: "shell_act", sid: "g1", command: "git push", cwd: "/work/ledger", why: "it leaves this computer" }) };
  assert.equal(proposalPresentation(push).destination, "/work/ledger");
  assert.match(proposalPresentation(push).context, /it leaves this computer/);
  const browse = { Kind: "action", DraftText: JSON.stringify({ action: "browser_act", sid: "g1", command: "agent-browser click @e1" }) };
  assert.doesNotMatch(heldActsLine([del]), /browser/);
  assert.match(heldActsLine([del]), /^This step waits for your yes\./);
  assert.match(heldActsLine([browse]), /^The agent's browser waits/);
  assert.match(heldActsLine([browse, del]), /^These steps wait/);
});

// WALK 15 (S12): a held Submit on a post's form was "Publish your Ask HN post ..." over `agent-browser click @e12` - the agent said "check it on
// the card before you press" and the card had no words of the post. It carries what the press sends: the boxes the agent filled (`fields`)
test("a held press that sends a form shows the post it sends - title, words, picture - and keeps the command folded", () => {
  const p = { action: "browser_act", sid: "s1", args: ["click", "@e12"], command: "agent-browser click @e12", what: "publish your Ask HN post",
    fields: [{ k: "title", t: "text", v: "Ask HN: How do small finance teams track seat usage?" }, { k: "url", t: "text", v: "" },
      { k: "text", t: "textarea", v: "Invoices bill for a number of seats.\n\nHow do you count the ones in use?" },
      { k: "pic", t: "file", v: "C:\\fakepath\\seats.png" }, { k: "agree", t: "checkbox", v: "on" }] };
  const b = proposalPresentation({ Kind: "action", DraftText: JSON.stringify(p) });
  assert.deepEqual(b.post, { title: "Ask HN: How do small finance teams track seat usage?", lines: [],
    body: "Invoices bill for a number of seats.\n\nHow do you count the ones in use?", picture: "seats.png" });
  assert.equal(b.folded, true, "the command stays in its fold");
  assert.equal(proposalPresentation({ Kind: "action", DraftText: JSON.stringify({ ...p, fields: [] }) }).post, null, "a press with no form: no post");
});

// THE CARD ROUND, 2026-11-12 (every card kind drawn in the chat and read): the chat draws no reason line, so a held press in the agent's
// browser stood as "On the agent's browser" over `Approve runs: agent-browser click @e12`; a setting's change and any proposal with no look
// of its own stood as "Action settings" over its own JSON, in a box he could type into
test("every card says what it does in words: a held browser or desktop act leads as a shell step does, and no card shows its JSON", () => {
  const act = (p, Reason = "") => ({ Kind: "action", Reason, DraftText: JSON.stringify(p) });
  const b = proposalPresentation(act({ action: "browser_act", sid: "s1", args: ["click", "@e12"], command: "agent-browser click @e12", what: 'press "Submit order" on portal.vendor.example' }));
  assert.equal(b.lead, 'Press "Submit order" on portal.vendor.example'); assert.equal(b.leadWhy, "Held before it ran - it can't be undone."); assert.equal(b.folded, true);
  assert.equal(proposalPresentation(act({ action: "browser_act", sid: "s1", args: ["click"] })).lead, "Do a step in the agent's browser");
  assert.equal(proposalPresentation(act({ action: "desktop_act", sid: "s1", args: ["click"] })).lead, "Do a step in an app on your desktop");
  assert.equal(proposalPresentation(act({ action: "shell_act", sid: "s1", command: "x" })).lead, "Run a command in the agent's shell");
  // a setting: which one and to what, why under it, and no box at all
  const set = act({ action: "settings", changes: [{ name: "poll_minutes", value: "15" }, { connector: "github", name: "use_as_tracker", value: true }], why: "you asked for the mail to be read less often" });
  const s = proposalPresentation(set);
  assert.equal(s.lead, "Change poll minutes to 15; github: use as tracker to on"); assert.equal(s.leadWhy, "You asked for the mail to be read less often");
  assert.equal(s.bare, true); assert.equal(s.readOnly, true); assert.doesNotMatch(reviewText(set), /[{}]/);
  // any other proposal: the gate's own words for it lead, its box holds what it carries or is not drawn
  const land = act({ action: "land" }, "the agent proposes to publish this work (a draft pull request, or straight to the default branch - your setting)");
  assert.equal(proposalPresentation(land).lead, "Publish this work (a draft pull request, or straight to the default branch - your setting)");
  assert.equal(proposalPresentation(land).bare, true); assert.equal(reviewText(land), "");
  const note = act({ action: "comment_issue", body: "Fixed in the totals branch." }, "the agent proposes to post a PUBLIC comment on the linked issue/PR");
  assert.equal(reviewText(note), "Fixed in the totals branch."); assert.equal(proposalPresentation(note).bare, false);
  // ...its words are his to change while it waits, and what he left is what is posted (proposals.execute); its press says what it does
  assert.ok(!proposalPresentation(note).readOnly); assert.equal(proposalPresentation(note).approveLabel, "Comment");
});

test("a break-out card says the new task and what moves to it, and its result names the task", () => {
  const p = { action: "break_out", title: "Renew the Trainly seats", summary: "Erin's ask about seats, apart from the invoice", messages: [12], items: [],
    moves: "Erin Blake: can we renew the Trainly seats before Friday?" };
  assert.equal(reviewText({ Kind: "action", DraftText: JSON.stringify(p) }),
    "Erin's ask about seats, apart from the invoice\n\nErin Blake: can we renew the Trainly seats before Friday?");
  // ...the new task named once, in its lead (proposals.break_out_words) - no row under it saying it again (the owner, 2026-11-24)
  const card = proposalPresentation({ Kind: "action", DraftText: JSON.stringify(p), Reason: 'the agent proposes to move 1 message to a task of its own, "Renew the Trainly seats"' });
  assert.deepEqual([card.lead, card.destination, card.readOnly], ['Move 1 message to a task of its own, "Renew the Trainly seats"', "", true]);
  const done = { ...p, result: { task: 9, ref: "TQ-0009", said: "TQ-0009 is the new task: Renew the Trainly seats" } };
  assert.deepEqual(resultOf({ Kind: "action", Status: "approved", FinalText: JSON.stringify(done) }),
    { said: "Approved · moved to its own task", what: "TQ-0009 is the new task: Renew the Trainly seats", url: "", command: "" });
});

test("a save-as-routine card shows the script whole and read-only, with when it runs on its own line", () => {
  const script = "import sys, json\nprint(json.dumps([]))";
  const p = { action: "save_routine", title: "Late fees", script, runs: "daily 07:00", prompt: "Say which invoices carry a fee.",
    reads: { type: "local_file", path: "C:/exports/ar-*.csv" } };
  const rv = { Kind: "action", DraftText: JSON.stringify(p), Reason: 'the agent proposes to save a script as the routine "Late fees", to run daily 07:00' };
  assert.equal(reviewText(rv), `It reads: C:/exports/ar-*.csv\n\n${script}\n\nThen an AI step reads what it printed: Say which invoices carry a fee.`);
  assert.equal(reviewText({ Kind: "action", DraftText: JSON.stringify({ action: "save_routine", title: "Late fees", script }) }), script);
  const card = proposalPresentation(rv);
  assert.deepEqual([card.title, card.destinationLabel, card.destination, card.readOnly], ["Save this as a routine", "It runs", "daily 07:00 · Late fees", true]);
  // ...SAID IN WORDS, the script folded (design round 4, 2026-11-19: an ops manager was asked to approve 60 lines of Python)
  const said = proposalPresentation({ ...rv, DraftText: JSON.stringify({ ...p, why: "lists the invoices that carry a late fee", steps: ["Read", "Run the script", "Read what it found"] }) });
  assert.deepEqual([said.lead, said.leadWhy, said.folded, said.foldWord], ["Lists the invoices that carry a late fee",
    "Runs daily 07:00, on this computer: Read, then run the script, then read what it found.", true, "script"]);
  const done = { ...p, result: { source: 7, link: "#report=7", said: 'Saved the routine "Late fees" - it runs daily 07:00.' } };
  assert.deepEqual(resultOf({ Kind: "action", Status: "approved", FinalText: JSON.stringify(done) }),
    { said: "Approved · saved the routine", what: 'Saved the routine "Late fees" - it runs daily 07:00.', url: "", command: "" });
});

test("an act whose press failed is a settled card with its error, never a waiting one to press again", async () => {
  // the owner, 2026-11-16: no Try again - the card says what happened, its agent hears it (verdicts.told) and sets up what goes next
  const { decidedAsk } = await import("../src/reviewProposal.js"), { isFailed: failedAsk } = await import("../src/cardView.js");
  const rv = { Kind: "action", Status: "superseded", ActError: "attempt to write a readonly database. The agent was told and goes on from there.",
    DraftText: JSON.stringify({ action: "run_tool", type: "database", query: "INSERT INTO ledger VALUES (3)" }) };
  assert.equal(failedAsk(rv), true); assert.equal(decidedAsk(rv), true);
  assert.equal(failedAsk({ ...rv, ActError: "", DecideNote: "set aside when you moved on" }), false, "a draft set aside is no failure");
  assert.equal(failedAsk({ ...rv, Status: "pending" }), false);
});

// EVERY APPROVAL SAYS IN WORDS WHAT IT WILL DO (design round 5, 2026-11-19; round 4 did routines): a step in a connected system, a part moved to
// a task of its own and a routine's change lead with what Approve does - the server's words for it - as a held step and a routine do; said once,
// never "nothing happens until you approve" under it (the owner, 2026-11-24: "we don't need it a bunch of times")
test("every card leads with what its Approve does, in words", () => {
  const card = (p, Reason) => proposalPresentation({ Kind: "action", DraftText: JSON.stringify(p), Reason });
  const tool = card({ action: "run_tool", type: "sharepoint", path: "/Shared/Q3.xlsx" }, "the agent proposes to write the Q3 totals to Q3.xlsx on SharePoint");
  assert.deepEqual([tool.lead, tool.leadWhy], ["Write the Q3 totals to Q3.xlsx on SharePoint", ""]);
  const out = card({ action: "break_out", title: "Book the caterer" }, 'the agent proposes to move the caterer emails to a task of its own, "Book the caterer"');
  assert.deepEqual([out.lead, out.leadWhy], ['Move the caterer emails to a task of its own, "Book the caterer"', ""]);
  const fix = card({ action: "repair_workflow", title: "Late fees" }, 'the agent proposes to change the routine "Late fees"');
  assert.equal(fix.lead, "Change routine: Late fees");
});

// THE HYDROGEN WALK, 2026-11-19: "Where x" under a post card - a post says its network as he knows it (proposals.queue's `network`)
test("a post card says where it goes by its network's name", async () => {
  const { toolWhere } = await import("../src/reviewProposal.js");
  assert.equal(toolWhere({ action: "run_tool", type: "x_post", network: "X", text: "The portal launches Monday." }), "X");
  assert.equal(toolWhere({ action: "run_tool", type: "linkedin_post", network: "LinkedIn" }), "LinkedIn");
  // ...and a step with no place of its own names none - never its executor's type (walk 38: "Where postgresql" under a DELETE's card)
  assert.equal(toolWhere({ action: "run_tool", type: "postgresql", query: "DELETE FROM invoices WHERE id IN (9001, 9002);" }), "");
});

test("a write that names a thing with its id says it once, by name, the id beside it", () => {
  // walk 22 (2026-11-25): a bill's approval card read "vendor id: 58 / account id: 7 / amount: 120"
  const r = { Kind: "action", DraftText: JSON.stringify({ action: "run_tool", type: "quickbooks_bill", vendor: "Payworth", vendor_id: "58", account: "Software subscriptions", account_id: "7", amount: 120 }) };
  assert.equal(reviewText(r), "vendor: Payworth (id 58)\naccount: Software subscriptions (id 7)\namount: 120");
  const bare = { Kind: "action", DraftText: JSON.stringify({ action: "run_tool", type: "quickbooks_bill", vendor_id: "58", amount: 120 }) };
  assert.equal(reviewText(bare), "vendor id: 58\namount: 120", "an id with no name beside it is still on the card");
});

// The owner, 2026-11-30 ("yes to all of them"): a form that needs his saved signature, with none saved, is his card - its one move the server's
// Connect, opening Settings at Your signature (ReviewDecision `connect`); no box of words, and the form named in its lead
test("a card asking for his signature names the form, draws no box, and its move is the Connect that opens Settings there", async () => {
  const { proposalPresentation: show, reviewText: words } = await import("../src/reviewProposal.js");
  const review = { Kind: "action", Reason: "slip.pdf needs your saved signature", DraftText: JSON.stringify({ action: "add_signature", form: "slip.pdf" }),
    Connect: { label: "Add your signature", href: "#settings=config&group=Replies&key=panel%3Ahandsig", says: "Draw or upload it once in Settings" } };
  const p = show(review);
  assert.equal(p.lead, "slip.pdf needs your saved signature"); assert.equal(p.bare, true); assert.equal(p.destination, "");
  assert.equal(words(review), "");
  const { outcomeOf } = await import("../src/reviewProposal.js");
  assert.equal(outcomeOf({ ...review, Status: "approved", FinalText: JSON.stringify({ action: "add_signature", form: "slip.pdf", result: { said: "Your signature is saved." } }) }).label,
    "✓ Signature saved");
  const { canvasRequestFromHash } = await import("../src/canvasLinks.js");
  const at = canvasRequestFromHash(review.Connect.href, 1);
  assert.deepEqual([at.area, at.state.section, at.state.open, at.state.knob], ["settings", "config", "Replies", "panel:handsig"]);
});

// A CARD'S LINKS ARE ITS SOURCES, NUMBERED AT ITS FOOT (the owner, 2026-12-01: "sources are on top not on bottom and they should be numbered or
// name section sources. fix this on all cards" - a post card's note stood over the post as raw "[SEC exam notice](https://...)" text)
test("a card's note keeps its words, never a marker, and its links become numbered sources", async () => {
  const { whySources } = await import("../src/reviewProposal.js");
  const raw = "[Current criteria](https://www.sec.example/criteria) · [Exam notice](https://www.sec.example/notice). Use [the composer](https://forum.example/submit) to upload the still.";
  const got = whySources(raw);
  assert.equal(got.words, "Current criteria · Exam notice. Use the composer to upload the still.");
  assert.equal(whySources("Use @alex on http://127.0.0.1:18741 for Mastodon.").words, "Use @alex on 127.0.0.1:18741 for Mastodon.", "a bare address reads as its site");
  assert.deepEqual(got.sources.map((s) => [s.n, s.title, s.url]), [[1, "Current criteria", "https://www.sec.example/criteria"],
    [2, "Exam notice", "https://www.sec.example/notice"], [3, "the composer", "https://forum.example/submit"]]);
  assert.deepEqual(whySources("See [it](https://a.example/x) and [again](https://a.example/x).").sources.map((s) => s.n), [1], "one address is one source");
  assert.equal(whySources("[Rules](https://a.example) · [Notice](https://b.example)").words, "", "a note of links only is its Sources list, said once");
  // ...A BARE ADDRESS IN ITS PROSE IS NO SOURCE (walk 6: "Mastodon destination is @alex on http://127.0.0.1:18741." made a "Sources: 1.
  // 127.0.0.1:18741" footnote on every tab) - only links it cited: a link written as one, a note of links alone, or its own Sources list
  const bare = whySources("Reddit destination is r/accounting. Mastodon destination is @alex on http://127.0.0.1:18741.");
  assert.deepEqual(bare, { words: "Reddit destination is r/accounting. Mastodon destination is @alex on 127.0.0.1:18741.", sources: [] });
  const listed = whySources("Rates rose twice this year. Sources: https://a.example/rates, [the notice](https://b.example/n)");
  assert.equal(listed.words, "Rates rose twice this year.");
  assert.deepEqual(listed.sources.map((s) => [s.n, s.url]), [[1, "https://a.example/rates"], [2, "https://b.example/n"]], "its own Sources list is its sources");
  assert.equal(whySources("https://a.example · https://b.example").words, "", "a note of bare links only is no words: its links are its sources");
  assert.deepEqual(whySources("Erin needs a yes by Thursday."), { words: "Erin needs a yes by Thursday.", sources: [] }, "no links: as it was");
});

// The owner, 2026-12-23, of a click his routine lists: "auto approved ... with note routine explicitly allows it"
test("a click the routine allows says it was approved automatically, never that it was held", () => {
  const p = { action: "browser_act", sid: "s1", args: ["click", "@e4"], command: "agent-browser click @e4", what: 'click the "Clock In" button on clock.payworth.example', why: "the routine explicitly allows it" };
  const says = (more, Status) => proposalPresentation({ Kind: "action", Status, DraftText: JSON.stringify({ ...p, ...more }) }).leadWhy;
  assert.equal(says({ routine_allows: true }, "approved"), "Approved automatically - the routine explicitly allows it.");
  assert.match(says({}, "approved"), /^Held before it ran/);
});

test("a sign-in card carries its saved login for another address, and only a sign-in's", () => {
  const card = (more) => proposalPresentation({ Kind: "action", DraftText: JSON.stringify({ action: "page_step", ...more }) });
  const m = { account: "alex@northwind.example", source: "https://portal.bank.example", destination: "https://login.bank.example" };
  assert.deepEqual(card({ request: "signin:bank.example~2", logins: [m] }).logins, [m]);
  assert.deepEqual(card({ request: "signin:bank.example" }).logins, []);
});

test("routine approval shows automatic email recipients", () => {
  for (const script of ["", "print(1)"]) {
    const p = { action: "save_routine", title: "Daily export", script, prompt: "Export", auto_email_to: "a@example.com, b@example.com" };
    const card = proposalPresentation({ Kind: "action", DraftText: JSON.stringify(p) });
    assert.deepEqual(card.rows[0], { label: "Automatic email recipients", now: p.auto_email_to });
  }
});
