import { label } from "./buttons.js";
import { routineOutcome, routineOutcomes } from "./routineOutcome.js";
import { decided, notDone, stepState, viewOf } from "./cardView.js";
import { whyFailed } from "./stepWhy.js";
import { asksLine, asksOf, asksTitle, isAsks } from "./questionsCard.js";
import { deliveryChannel } from "./replyDelivery.js";

export const proposalFrom = (review) => {
  if (review?.Kind !== "action") return null;
  try {
    const proposal = JSON.parse(review.DraftText || "");
    return proposal?.action ? proposal : null;
  } catch {
    return null;
  }
};
// WHAT HE NEEDS TO KNOW TO PRESS IS ON THE CARD (the owner, 2026-11-27: "only say things if it needs me in the card"): the agent's `why` for it -
// a letter's kept on its review (DraftWhy), an act's in what it proposes. Drawn by the card that does not say it in its lead
// ...AND ITS LINKS ARE ITS SOURCES, NUMBERED AT THE CARD'S FOOT (the owner, 2026-12-01: "sources are on top not on bottom and they should be
// numbered or name section sources. fix this on all cards"): a markdown link stands in the note as its words, a bare address as its site - never
// a marker (walk 4, 2026-12-03: "Use @alex on [1] for Mastodon" read as a footnote nobody wrote); each is listed once under Sources. Read by the
// link's grammar, never by what the words mean. -> {words, sources: [{n, title, url}]}
// ...ONLY THE LINKS IT CITED ARE SOURCES (walk 6: "@alex on http://127.0.0.1:18741" in a post's why stood on every tab as "Sources: 1.
// 127.0.0.1:18741"): a link written as one, a note of links alone, or what follows its own "Sources:" - a bare address in its prose is its words
const LINK = /\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s)\]]+[^\s)\].,;:!?])/g, LISTED = /\s*\bSources?\s*:\s*([\s\S]*)$/i;
const site = (url) => url.replace(/^https?:\/\/(www\.)?/, "");
export const whySources = (text) => {
  const sources = [], at = (title, url) => { let s = sources.find((x) => x.url === url);
    if (!s) sources.push(s = { n: sources.length + 1, title: title || site(url), url }); return s.title; };
  const all = String(text || ""), m = all.match(LISTED), list = m && m[1].match(LINK) ? m[1] : "", prose = list ? all.slice(0, m.index) : all;
  const only = !/[A-Za-z]{2}/.test(prose.replace(LINK, ""));
  const words = prose.replace(LINK, (_, t, u, bare) => (u || only ? at(t, u || bare) : site(bare)));
  list.replace(LINK, (_, t, u, bare) => at(t, u || bare));
  // ...a note that is only its links says nothing the Sources list does not: no words over the card
  return { words: only ? "" : words.trim(), sources };
};
export const cardWhy = (r) => { const w = String(r?.DraftWhy || proposalFrom(r)?.why || r?.post?.why || "").split(/\s+/).join(" ").trim(); return w && w[0].toUpperCase() + w.slice(1); };

// WHAT A CARD IS, IN PLAIN WORDS, over its fields: a reply by its channel, an email, an invite or an invite's answer, a share. A calendar card is
// headed by its act (walk 32: a meeting invite set up on a mail's thread was headed "Reply" over Send invite)
const BY = { email: "by email", outlook: "by email", gmail: "by email", whatsapp: "on WhatsApp", teams: "on Teams", slack: "on Slack", telegram: "on Telegram",
  sms: "by text", github: "on GitHub" };
export const cardHead = (r, meta = {}, email = false) => { const by = BY[deliveryChannel(r)];
  return meta.share ? `Share ${meta.share.title || "a dashboard"}` : meta.kind === "calendar" ? (meta.act === "schedule" ? "Meeting invite" : "Answer to an invite")
    : r?.Kind === "slot" || (email && !r?.MessageId) ? "Email" : `Reply${by ? ` ${by}` : ""}`; };

// THE CLOSE-OUT (the owner, 2026-09-27): what finishes a task where it lives - merge the PR the agent opened, close
// the issue it came from. Its text is the summary a merge is squashed with, or the comment the issue closes with.
// ONE SET OF WORDS FOR EVERY SYSTEM (the owner, 2026-09-27: "if we have button to close out per system it will be
// endless"): Approve / Decline / Remind me (the task's own - 2026-10-02: "not yet is really remind me later"). Only `then` - what it does THERE - differs; a new connector adds a line.
// ...and Approve is the one word for every proposal (buttons.json: approve's `action` state) - "Merge & close", "Run action" and
// "Save skill" were three more names for the same press
const APPROVE = label("approve", "action");
export const CLOSEOUT = {
  merge_pr: { label: APPROVE, busy: "merging…", then: "merges the pull request on GitHub", reject: null,
    // the other answer, where the system has one: the work is not wanted - the PR closes unmerged
    alt: { verb: "close_pr", label: "Decline", busy: "declining…", then: "closes the pull request without merging it" } },
  close_issue: { label: APPROVE, busy: "closing…", then: "closes the issue on GitHub", reject: null },
  // a Jira, Monday or Linear item (trackers.py, 2026-10-25): the comment, then the move to the tracker's own done state
  close_item: { label: APPROVE, busy: "closing…", then: "posts the comment and moves the item to done", reject: null },
};
const TRACKER = { jira: "Jira", monday: "Monday", linear: "Linear" };
export const closeoutOf = (review) => CLOSEOUT[proposalFrom(review)?.action] || null;

// a skill's file name from its title - skills.slugify's rule: lower case, every other run of characters one "-", cut, trimmed
const slugify = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").slice(0, 60).replace(/^-+|-+$/g, "");

// a proposal whose words ARE a skill's SKILL.md - one raised before skills learned from the work by themselves (skill_learn.py): only ever drawn
// now as the record it is, greyed where it stood, never pressed
export const PAGES = new Set(["save_skill"]);

// a tool run's place (proposals.WHERE_KEYS, the same order) and what it carries: the text it writes, the query or script it runs,
// else its other settings one per line - the plumbing (the action, the run it belongs to, the connection id) left out
const WHERE_KEYS = ["path", "to", "folder", "table", "url", "bucket", "key", "container", "blob", "channel", "list", "database", "item"];
const PLUMBING = new Set(["action", "type", "flow_run", "connector_id", "why", "network", "image_sha256", "checked"]);
const whereKey = (p) => (p?.network ? "" : WHERE_KEYS.find((x) => p?.[x]) || "");
// ...THE PLACE ALONE (walk 38: "Where postgresql" under a card whose lead names the connection by its own name): never its executor's type
export const toolWhere = (p) => {
  if (p?.network) return String(p.network);            // ...a post says its network as he knows it (proposals.queue), never "x post"
  const k = whereKey(p);
  return k ? String(p[k]) : "";
};
// ...EVERY FIELD THE PRESS RUNS IS ON THE CARD (red team F1): a `script` beside harmless `text` was never drawn and ran at the press. The box
// holds the words alone - the words are what an edit sends - and every other field it runs stands beside them as a read-only row (toolFacts).
// Only the plumbing, and the place the "Where" line already names, are left out
const BODY_KEYS = ["text", "body", "message", "query", "script"];
const bodyKey = (p) => BODY_KEYS.find((x) => p?.[x] != null && p[x] !== "" && typeof p[x] !== "object");   // ...words, never a field that holds fields: an API write's `body` object read "[object Object]"
// ...A BODY THAT IS CODE (a query, a script, a held command), read off which field carries it: drawn whole, as code (codeBox.js)
export const codeBody = (p) => ["shell_act", "browser_act", "desktop_act"].includes(p?.action) ? !!p.command
  : p?.action === "run_tool" ? ["query", "script"].includes(bodyKey(p)) : p?.action === "save_routine" && !!p.script;
// ...AND A THING NAMED WITH ITS ID IS ONE ROW, BY NAME (reports.CHECKS; walk 22, 2026-11-25: "vendor id: 58 / account id: 7" was all a bill's card
// said): "Vendor: Payworth (id 58)" - the id still on the card, beside what it is the id of
// ...AND A FIELD THAT HOLDS FIELDS IS A ROW FOR EACH, IN WORDS (design flaw #4: an MCP tool's arguments, a record, an API write's body stood as
// one line of JSON): every value it carries under its own name ("Title", "Items 1 · amount"), a list of plain values as one row - nothing the
// press runs left out. Its holder's name leads only where two fields hold some
const leaves = (v, path) => (v && typeof v === "object"
  ? (Array.isArray(v) && v.every((x) => x == null || typeof x !== "object") ? (v.length ? [[path, v.join(", ")]] : [])
    : Object.entries(v).flatMap(([k, x]) => leaves(x, [...path, Array.isArray(v) ? String(+k + 1) : k])))
  : v === "" || v == null ? [] : [[path, v]]);
const facts = (p) => { const k = bodyKey(p), w = whereKey(p), said = (v) => (typeof v === "string" ? v : JSON.stringify(v));
  const named = (x) => x.endsWith("_id") && p[x.slice(0, -3)] != null && p[x.slice(0, -3)] !== "";
  const mine = Object.entries(p || {}).filter(([x, v]) => x !== k && x !== w && !PLUMBING.has(x) && v !== "" && v != null && !named(x));
  const several = mine.filter(([, v]) => typeof v === "object").length > 1, words = (x) => String(x).replace(/_/g, " ");
  return mine.flatMap(([x, v]) => (typeof v === "object"
    ? leaves(v, []).map(([path, leaf]) => ({ label: upFirst([...(several || !path.length ? [x] : []), ...path].map(words).join(" · ")), now: said(leaf) }))
    : [{ label: upFirst(words(x)), now: said(v) + (p[`${x}_id`] != null && p[`${x}_id`] !== "" ? ` (id ${said(p[`${x}_id`])})` : "") }])); };
export const toolFacts = (p) => (bodyKey(p) ? facts(p) : []);
export const toolBody = (p) => { const k = bodyKey(p); return k ? String(p[k]) : facts(p).map((f) => `${f.label.toLowerCase()}: ${f.now}`).join("\n"); };
// ...and THE REQUEST ITSELF, as the press runs it, a click away (ReviewDecision's fold) - where it holds more than words and a place
export const toolRequest = (p) => (Object.values(p || {}).some((v) => v && typeof v === "object" && v !== p.flow_run)
  ? JSON.stringify(Object.fromEntries(Object.entries(p).filter(([x]) => !["action", "flow_run", "why", "checked"].includes(x)))) : "");

// A CHANGE'S CARD (workflows.change_card): its new words to edit ({key, label, was, now}) and the facts it changes besides ({label, was, now}),
// led by the title and why it changes in one line
const changeOf = (title, p) => ({ title, lead: title, leadWhy: p?.why ? upFirst(String(p.why).replace(/[.\s]*$/, ".")) : "", destination: "",
  texts: Array.isArray(p?.texts) ? p.texts : [], bare: Array.isArray(p?.texts), ...afterOf(p) });
// ...and the routine as the press leaves it (workflows.after: [{label, now, was?}]) - a fact said there is not said twice as a row above it
export const afterOf = (p) => { const after = Array.isArray(p?.after) ? p.after : [], said = new Set(after.map((a) => a.label));
  return { after, rows: (Array.isArray(p?.rows) ? p.rows : []).filter((r) => !said.has(r.label)) }; };
const onOff = (v) => (v === true || v === "1" ? "on" : v === false || v === "0" ? "off" : String(v ?? ""));
// ...each switch a settings card changes, as it was and as it will be: its rows while it waits, and what it says it changed once pressed
const settingRows = (p) => (Array.isArray(p?.changes) ? p.changes : []).filter((c) => c && c.name)
  .map((c) => ({ label: `${c.connector ? `${c.connector}: ` : ""}${upFirst(String(c.name).replaceAll("_", " "))}`, was: c.was == null ? "" : onOff(c.was), now: onOff(c.value) }));
const rowSaid = (x) => (x.was ? `${x.was} → ${x.now}` : x.now);
export const reviewText = (review) => {
  const proposal = proposalFrom(review);
  if (CLOSEOUT[proposal?.action]) return proposal.text || "";      // never the JSON envelope: an empty box sends nothing extra
  // a workflow repair reads as what was wrong and what changes, never the step list's JSON (flow.repair)
  // ...a change's new words - its boxes are its own fields (texts); the box itself is drawn only for a card filed before them
  if (["repair_workflow", "change_setup", "change_skill"].includes(proposal?.action))
    return Array.isArray(proposal.texts) ? proposal.texts.map((t) => t.now).join("\n\n") : [proposal.why, proposal.changes].filter(Boolean).join("\n\n");
  if (proposal?.action === "run_tool") return toolBody(proposal);
  // a part of the task going to a task of its own (proposals.break_out): the new task's title, what it is, and each thing that moves
  if (proposal?.action === "break_out") return [proposal.summary, proposal.moves].filter(Boolean).join("\n\n");
  // a script to keep as a routine (proposals 'save_routine'): what feeds it, the script whole, and what the AI step is asked about its output
  if (proposal?.action === "save_routine" && !proposal.script) return [String(proposal.prompt || ""), proposal.based_on ? `Built from: ${proposal.based_on}` : ""].filter(Boolean).join("\n\n");
  if (proposal?.action === "save_routine") return [
    proposal.reads ? `It reads: ${toolWhere(proposal.reads) || String(proposal.reads.type || "").replace(/_/g, " ")}` : "", String(proposal.script || ""),
    proposal.prompt ? `Then an AI step reads what it printed: ${proposal.prompt}` : ""].filter(Boolean).join("\n\n");
  // the WHAT is the context line already (proposals.queue's Reason); the box is the exact command Approve runs, once - with no AI the card
  // said "agent-browser click @e12" three times over (2026-10-25)
  if (["browser_act", "shell_act", "desktop_act"].includes(proposal?.action)) return proposal.command ? `Approve runs: ${proposal.command}` : proposal.what || "";
  if (["page_step", "add_signature"].includes(proposal?.action)) return "";             // ...his step is the card's own line: no box of words under it
  if (isAsks(proposal)) return "";                              // ...and its questions are its fields (questionsCard.js)
  if (PAGES.has(proposal?.action) && proposal.text) return proposal.text;
  // ...AND NO CARD SHOWS ITS OWN JSON (the card round, 2026-11-12: a setting's change stood as `{"action": "settings", "changes": [...]}` in a
  // box he could type into): any other proposal's box holds what it carries, in words - or nothing, and the card draws no box (`bare`)
  return proposal ? toolBody(Object.fromEntries(Object.entries(proposal).filter(([k]) => k !== "changes"))) : review?.DraftText || "";
};
// a setting's change in words: "poll minutes to 15" (proposals.setting_changes: {name, value} or {connector, name, value})
export const changeWords = (p) => (Array.isArray(p?.changes) ? p.changes : []).filter((c) => c && c.name)
  .map((c) => `${c.connector ? `${c.connector}: ` : ""}${String(c.name).replaceAll("_", " ")} to ${c.value === true ? "on" : c.value === false ? "off" : String(c.value)}`).join("; ");
// ...and what any proposal does, as the server worded it for its card (proposals.queue's Reason: "the agent proposes to <what> - <why>"),
// without the lead that names who asked
const saysOf = (review) => String(review?.Reason || "").replace(/^the (agent proposes|workflow asks) to /, "").trim();
// ...AS EVERY CARD'S LEAD, one road (design round 5, 2026-11-19; round 4 did routines): what Approve does in words, bold over the card, and that
// nothing happens before it - a step in a connected system, a part moved out, a routine's change and any other proposal alike
// ...said once (the owner, 2026-11-24: "it says on top it changes 3 times ... we don't need it a bunch of times"): no "nothing happens until you
// approve" under it - nothing on any card acts before its press, and the press says what it does
const leadOf = (review) => { const says = saysOf(review); return says ? { lead: upFirst(says), leadWhy: "" } : {}; };

// THE LINE OVER A HELD STEP'S CARD IN THE CHAT, said for what was held: a held delete read "The agent's browser waits for your yes" (2026-11-03)
export const heldActsLine = (reviews = []) => {
  const kinds = new Set(reviews.map((r) => proposalFrom(r)?.action));
  const only = (k) => kinds.size === 1 && kinds.has(k);
  if (only("browser_act")) return "The agent's browser waits for your yes. Approve runs exactly this in its browser; Dismiss tells the agent it was not done.";
  if (only("desktop_act")) return "An app on your desktop waits for your yes. Approve runs exactly this; Dismiss tells the agent it was not done.";
  return `${reviews.length > 1 ? "These steps wait" : "This step waits"} for your yes. Approve runs exactly what is shown; Dismiss tells the agent it was not done.`;
};

// what a held step does, in words, and why it waits: the lead over its card, the command itself folded (`folded`)
const upFirst = (x) => (x ? x[0].toUpperCase() + x.slice(1) : x);
// ...ONE LOOK FOR EVERY HELD STEP (the card round, 2026-11-12: a held press in the agent's browser stood in the chat as "On the agent's browser"
// over `Approve runs: agent-browser click @e12` - what it would press was the reason line the chat does not draw): a shell step, a browser
// act and a desktop act each lead with what they do
const HELD = { shell_act: ["Run a command in the agent's shell", "it leaves this computer"], browser_act: ["Do a step in the agent's browser", "it can't be undone"],
  desktop_act: ["Do a step in an app on your desktop", "it can't be undone"] };
export const heldLead = (p) => {
  const about = String(p?.about || "").trim(), what = String(p?.what || "").trim(), [lead, why] = HELD[p?.action] || HELD.shell_act;
  // ...A HELD COMMAND IS TITLED BY WHAT THIS RUN DOES, read off the command by its grammar (the owner, 2026-12-01: two runs' cards were one
  // title, "same approval twice?") - the agent's own words lead only a step the gate read no words of (gate.words)
  const own = p?.action === "shell_act" && what;
  return { lead: upFirst(own ? what : about || what) || lead,
    leadWhy: `Held before it ran - ${p?.why || why}${about && what ? `: it would ${what}` : ""}.${p?.near ? ` Beside the button on the page: "${p.near}".` : ""}`, folded: !!p?.command };
};

// ...AND A HELD PRESS THAT SENDS A FORM SHOWS WHAT IT SENDS (walk 15 S12: "check it on the card before you press" over a card that showed only
// `agent-browser click @e12`): the boxes the agent filled on that page, kept with the card (browsergate `fields`) - its short lines first, the
// first as the title, then its long words, and the picture a file box holds where the task made it. Null when the form holds nothing to read
const FAKE = /^.*[\\/]/;
export const heldPost = (p) => {
  const fs = (Array.isArray(p?.fields) ? p.fields : []).filter((f) => f && !["checkbox", "radio", "hidden", "password"].includes(f.t) && !f.aside && String(f.v ?? "").trim());
  const lines = fs.filter((f) => f.t !== "textarea" && f.t !== "file").map((f) => String(f.l || f.v).trim()), body = fs.filter((f) => f.t === "textarea").map((f) => String(f.v)).join("\n\n");
  const picture = String(fs.find((f) => f.t === "file")?.v || "").replace(FAKE, "");
  return lines.length || body || picture ? { title: lines[0] || "", lines: lines.slice(1), body, picture } : null;
};

// ...a skill's other files, by name, and what of its frontmatter nothing here reads (skillshare.pack)
const skillRows = (k) => [
  ...((k?.files || []).length ? [{ label: "With it", now: k.files.map((f) => f.name).join(", ") }] : []),
  ...((k?.ignored || []).length ? [{ label: "Not used here", now: k.ignored.join(", ") }] : [])];
// ...and the skill's SKILL.md as the press saves it (proposals.carried: its box in `texts`), drawn while it waits - a card without it showed the
// skill's name and files but not the words its Approve saves
const skillBox = (p) => (Array.isArray(p?.texts) ? { texts: p.texts } : {});
// A CARD'S BOX IS ITS OWN WORDS, NEVER AN EMPTY ONE (the owner, 2026-12-10, on a skill change drawn as its marked words over an empty box: "card
// for edit should not have box"): where its words stand in their own boxes (texts), or it has none he could change, it draws no other
const boxed = (review, p) => (!p || p.bare != null ? p : { ...p, bare: !!p.texts?.length || (!!p.readOnly && !reviewText(review).trim()) });
export const proposalPresentation = (review) => boxed(review, present(review));
const present = (review) => {
  if (review?.Kind !== "action") return null;
  const proposal = proposalFrom(review);
  const co = CLOSEOUT[proposal?.action];
  // A TRACKER ITEM'S CLOSE-OUT (2026-10-25): where it goes, and the done state the tracker itself names - or, where it names none or its
  // workflow has no move there, that it is the comment alone, said before the press
  if (co && proposal.action === "close_item") {
    const sys = TRACKER[proposal.tracker] || "the tracker", at = `${proposal.item || ""} in ${sys}`;
    return {
      kind: "closeout", why: review.About ? "" : cardWhy(review),
      title: review.Title || review.Subject || `Close ${proposal.item || "the item"} in ${sys}`,
      context: proposal.no_done ? `${proposal.no_done}, so ${APPROVE} posts the comment alone`
        : `${APPROVE} comments on ${proposal.item || "the item"} and moves it to ${proposal.status || "done"}`,
      destinationLabel: "Close",
      destination: proposal.no_done ? `${at} · comment only` : `${at} → ${proposal.status || "its done state"}`,
      approveLabel: co.label,
      then: proposal.no_done ? `posts the comment on ${at}` : `posts the comment on ${at} and moves it to ${proposal.status || "done"}`,
      busyLabel: co.busy,
      rejectLabel: co.reject,
      alt: null,
      placeholder: proposal.no_done ? "Write the comment to post" : "No comment - only the move to done",
    };
  }
  if (co) {
    const pr = proposal.action === "merge_pr";
    return {
      kind: "closeout",
      title: review.Title || review.Subject || (pr ? "Merge the pull request" : "Close the issue"),
      // ...what its agent wrote for him to decide by (dropped on a lone merge card until 2026-12-27); an item's own card says it with what others wrote (aboutOf)
      why: review.About ? "" : cardWhy(review),
      // ...one of a batch's (batch.merging names it) never says "the task closes" - it holds the others too
      // ...and it never says the task closes: only his own press does that (proposals.closed_out), and one told so found it on his list still (the twenty-second new user, 2027-01-01)
      context: pr && proposal.title ? "" : `The task stays open until you press ${label("close")}`,
      destinationLabel: pr ? "Merge" : "Close",
      destination: pr ? `${proposal.repo || ""}#${proposal.number || ""}` : proposal.number ? `${proposal.repo || ""}#${proposal.number}` : "the GitHub issue this task came from",
      approveLabel: co.label,
      then: co.then,
      busyLabel: co.busy,
      rejectLabel: co.reject,
      alt: co.alt || null,
      placeholder: pr ? "No summary - GitHub writes the merge message" : "No comment - the reply carries it",
    };
  }
  if (PAGES.has(proposal?.action)) {
    const title = (String(proposal.text || "").match(/^#\s+(.+)$/m) || String(proposal.text || "").match(/^name:\s*(.+)$/m))?.[1]?.trim();
    // "new" (or none) is filed under its own name (skills.write -> slugify), so that is the folder it names: the card said new.md
    // over a W-9 skill the approve then saved as send-our-w-9-to-a-customer-who-asks (walk 2026-10-21)
    const given = String(proposal.slug || "").trim();
    const slug = (given && given !== "new" ? given : slugify(title)) || "skill";
    const amend = !!(proposal.block || proposal.lessons || proposal.was_text);          // a change to one he has, not a new one
    const learned = !!(proposal.block || proposal.lessons), used = Array.isArray(proposal.used_by) ? proposal.used_by : [];
    return {
      kind: "skill",
      // ...an agent's own offer asked him in one line, and named the skill under it
      title: proposal.offer && !amend ? String(proposal.offer) : amend && !learned ? `Change skill: ${title || slug}` : title ? `Skill · ${title}` : "New skill",
      context: learned ? "What was learned about this kind of work, added to its skill · nothing is sent"
        : amend ? "Proposed · the skill changes only if you approve"
        : proposal.offer ? `Skill · ${title || slug} · nothing will be sent to the conversation`
        : "Skill proposal · nothing will be sent to the conversation",
      destinationLabel: "Save to",
      destination: `Reports → Skills → ${slug}`,         // where skills live (SkillShelf.jsx)
      // ...the page it replaces, where there is one (proposals.change_card): the box marks where this one changes it
      // ...and a new one against nothing, so all of it reads as added (the owner, 2026-11-26)
      was: String(proposal.was_text || ""),
      // ...its agent's own change to a page he has leads with why, in one line, as a routine's change does (changeOf)
      ...(amend && !learned ? { lead: `Change skill: ${title || slug}`, leadWhy: proposal.why ? upFirst(String(proposal.why).replace(/[.\s]*$/, ".")) : "" } : {}),
      ...(used.length ? { rows: [{ label: "Used by", now: used.join(", ") }] } : {}),
      approveLabel: APPROVE,
      busyLabel: "saving…",
      rejectLabel: "Discard proposal",
    };
  }
  // A TOOL RUN IN WORDS (the owner, 2026-10-21): what it will write, send or run, and where - never the proposal's JSON. The
  // sentence with the connection's own name is the server's (proposals.tool_words, the review's Reason); this is the place and the
  // content, read-only - an edit to them was never what ran (proposals.execute runs the proposal as queued)
  if (proposal?.action === "run_tool") return {
    kind: "action",
    title: proposal.flow_run ? "A routine step waits for your yes" : "Run a step in a connected system",
    context: review.Reason || "Proposed action · nothing will be sent to the conversation",
    ...leadOf(review),
    destinationLabel: "Where",
    destination: toolWhere(proposal),
    // ...what its system was asked, by name, leads the rows (apiwrites.check)
    rows: [...(proposal.checked?.rows || []).map(([label, now]) => ({ label, now })), ...toolFacts(proposal)],
    request: toolRequest(proposal),
    approveLabel: APPROVE,
    busyLabel: "running…",
    rejectLabel: "Dismiss",
    readOnly: true,
  };
  // A HELD BROWSER ACT (browsergate.py, 2026-10-25): what the agent's browser would do and on which page, in words - Approve runs that
  // exact command there, so the words are read-only like a tool run's
  // A STEP ON THE AGENT'S PAGE ONLY HE CAN DO (pagestep.py, the owner 2026-11-25: "the browser should be treated like a card, so only one at a
  // time"): what he does and on which site, in the words it was handed over with - its press is his I'm done, the step's own hand-back
  // A FORM THAT NEEDS HIS SAVED SIGNATURE (handsign.asked, the owner 2026-11-30): its one move is the server's Connect, opening Settings at Your
  // signature (ReviewDecision `connect`); his save there settles it, and its agent signs
  if (proposal?.action === "add_signature") return {
    kind: "action",
    title: "Your signature, for the form",
    context: "",
    lead: `${proposal.form || "This form"} needs your saved signature`,
    destination: "",
    approveLabel: "Sign it now",
    busyLabel: "handing back…",
    rejectLabel: "Dismiss",
    readOnly: true, bare: true,
  };
  if (proposal?.action === "page_step") return {
    kind: "action",
    title: "Your step on the agent's page",
    context: "",
    // ...a sign-in the fill page can type says that way too, on this card alone (`fill`: ReviewDecision's FillLink)
    lead: upFirst(String(proposal.what || "A step on the page only you can do")), fill: !!proposal.fill, accounts: Array.isArray(proposal.accounts) ? proposal.accounts.map(String) : [],
    // ...said as the page stands, on the card (ReviewDecision.PageLine): never "open beside this card" over no page
    page: true, request: proposal.request || "", logins: Array.isArray(proposal.logins) ? proposal.logins : [],
    destinationLabel: "On",
    destination: proposal.site || "",
    approveLabel: "I'm done",
    busyLabel: "handing back…",
    rejectLabel: "Dismiss",
    readOnly: true, bare: true,
  };
  if (proposal?.action === "browser_act") return {
    kind: "action",
    title: "The agent's browser waits for your yes",
    context: review.Reason || "Held before it ran · it can't be undone",
    ...heldLead(proposal),
    // ...one its routine lists is pressed for him, and says so (the owner, 2026-12-23: "with note routine explicitly allows it")
    ...(proposal.routine_allows ? { leadWhy: `${review.Status === "approved" ? "Approved automatically - the" : "The"} routine explicitly allows it.` } : {}),
    destinationLabel: "On",
    // ...the SITE, never its raw address (the owner's live app, 2026-11-19: "On https://app.box.example/folder/..." under the step)
    // ...by the name the server gives it (its `name`: signin.site_name - a bare address by its page's title), never "127.0.0.4"
    destination: proposal.name || proposal.site || proposal.url || "the agent's browser",
    post: heldPost(proposal),
    approveLabel: APPROVE,
    busyLabel: "running…",
    rejectLabel: "Dismiss",
    readOnly: true,
  };
  // ...AND A HELD SHELL STEP (shellgate.py, the owner 2026-10-28): a push, a merge, a public post, a publish or a mail the agent tried to
  // run - Approve runs that exact command in the folder it was held in
  // ...LEADING WITH WHAT IT DOES AND WHY, in words (the owner, 2026-11-09: a card that was only "Approve runs: <a long PowerShell line>"): the
  // agent's own words for the call where it gave any, else what the gate read it as; the raw line folded under "Show the command"
  if (proposal?.action === "shell_act") return {
    kind: "action",
    title: "The agent's step waits for your yes",
    context: review.Reason || `Held before it ran · ${proposal.why || "it leaves this computer"}`,
    ...heldLead(proposal),
    destinationLabel: "In",
    // a delete names the folder it aims at (shellgate.deletes): a general agent's own scratch folder told the owner nothing (2026-11-03)
    destination: proposal.where || proposal.cwd || "the agent's folder",
    approveLabel: APPROVE,
    busyLabel: "running…",
    rejectLabel: "Dismiss",
    readOnly: true,
  };
  // ...AND A HELD DESKTOP ACT (agentdesktop.py, 2026-10-31): what an app on the owner's desktop would do - Approve runs that exact command
  if (proposal?.action === "desktop_act") return {
    kind: "action",
    title: "The agent's desktop step waits for your yes",
    context: review.Reason || "Held before it ran · it can't be undone",
    ...heldLead(proposal),
    destinationLabel: "On",
    destination: "an app on your desktop",
    approveLabel: APPROVE,
    busyLabel: "running…",
    rejectLabel: "Dismiss",
    readOnly: true,
  };
  // A PUBLIC COMMENT ON GITHUB (proposals 'comment_issue'): where it goes, its words his to change while it waits - what he left in the box is
  // what is posted (proposals.execute) - and its press named by what it does
  if (proposal?.action === "comment_issue") return {
    kind: "action",
    title: "Comment on GitHub",
    context: review.Reason || "Nothing is posted until you press Comment",
    destinationLabel: "On",
    destination: proposal.repo ? `${proposal.repo}${proposal.number != null ? `#${proposal.number}` : ""}` : "the issue or pull request this task came from",
    approveLabel: "Comment",
    bare: !reviewText(review).trim(),
    busyLabel: "Commenting…",
    rejectLabel: "Dismiss",
  };
  // A PULL REQUEST SAYS WHAT IT OPENS (the card gallery, 2026-11-25: its body alone, under "On this task"): its title, the repository and the
  // branch into its base, as the server read them for the press (ci.pr_plan) - its body the box, read-only as it goes
  if (proposal?.action === "open_pr" && proposal.pr) return {
    kind: "action",
    title: "Open a draft pull request",
    context: review.Reason || "Proposed · nothing is opened until you approve",
    ...leadOf(review),
    destinationLabel: "In",
    destination: proposal.pr.repo || "",
    rows: [{ label: "Title", now: proposal.pr.title }, ...(proposal.pr.branch ? [{ label: "Branch", now: `${proposal.pr.branch} → ${proposal.pr.base}` }] : [])],
    approveLabel: APPROVE,
    busyLabel: "Opening PR…",
    rejectLabel: "Dismiss",
    readOnly: true,
    bare: !String(proposal.body || "").trim(),
  };
  // A PART OF THE TASK THAT IS ANOTHER MATTER (proposals.break_out, the owner 2026-11-10): the new task's title leads, what moves is read-only -
  // Approve runs the task page's own split with exactly those messages and to-dos
  if (proposal?.action === "break_out") return {
    kind: "action",
    title: "Move this part to a task of its own",
    context: review.Reason || "Proposed · nothing moves until you approve",
    ...leadOf(review),
    destination: "",
    approveLabel: APPROVE,
    busyLabel: "moving…",
    rejectLabel: "Dismiss",
    readOnly: true,
  };
  // A SCRIPT THE AGENT WROTE ON THE JOB, KEPT AS A ROUTINE (proposals 'save_routine', the owner 2026-11-10) - Approve saves exactly that as a
  // routine (workflows.save_script_routine) and runs nothing. SAID IN WORDS (design round 4, 2026-11-19: an ops manager was asked to approve
  // 60 lines of Python): what it does, when and where it runs, its steps - the script folded under "Show the script"
  // ...and a routine or report built from its instructions (no script): what it will do, and the skill or template it was built from, cited
  const adds = proposal?.adds_skill;
  const automaticEmail = proposal?.auto_email_to ? [{ label: "Automatic email recipients", now: String(proposal.auto_email_to) }] : [];
  const resultRows = proposal?.kind !== "report" && routineOutcome(proposal)
    ? [{ label: "After success", now: routineOutcomes[routineOutcome(proposal)] }]
    : [];
  // ...a routine or report built from its instructions (no script): what it will do, and the skill or template it was built from, cited -
  // and the skill it uses, where its press adds it to his skills, in its own box on this one card (adds_skill)
  if (proposal?.action === "save_routine" && !proposal.script) return {
    kind: "action",
    title: `Create the ${proposal.kind || "routine"}${proposal.title ? ` "${proposal.title}"` : ""}`,
    context: review.Reason || "Proposed · nothing is saved until you approve",
    lead: upFirst(String(proposal.why || proposal.title || "A routine")),
    leadWhy: `Runs ${proposal.runs || "when you run it"}${adds ? ` · uses the skill ${adds.slug}, ${adds.into ? "changed" : "added to your skills"} by this press` : proposal.skill ? ` · uses your skill ${proposal.skill}` : ""}${proposal.based_on ? ` · built from ${proposal.based_on}` : ""}.`,
    rows: [...resultRows, ...automaticEmail, ...(proposal.clicks ? [{ label: "Clicks without asking", now: String(proposal.clicks) }] : []), ...(adds ? skillRows(adds) : [])], ...skillBox(proposal),
    destinationLabel: "Done when",
    destination: proposal.done_when && proposal.done_when !== proposal.prompt ? String(proposal.done_when) : "",
    approveLabel: APPROVE,
    busyLabel: "saving…",
    rejectLabel: "Dismiss",
    readOnly: true,
  };
  if (proposal?.action === "save_routine") return {
    kind: "action",
    title: "Save this as a routine",
    rows: [...resultRows, ...automaticEmail],
    context: review.Reason || "Proposed · nothing is saved or run until you approve",
    lead: upFirst(String(proposal.why || proposal.title || "A routine")),
    leadWhy: `Runs ${proposal.runs || "when you run it"}, on this computer${Array.isArray(proposal.steps) && proposal.steps.length
      ? `: ${proposal.steps.map((s, i) => (i ? String(s).toLowerCase() : String(s))).join(", then ")}` : ""}.`,
    folded: true, foldWord: "script",
    destinationLabel: "It runs",
    destination: `${proposal.runs || "when you run it"} · ${proposal.title || ""}`,
    approveLabel: APPROVE,
    busyLabel: "saving…",
    rejectLabel: "Dismiss",
    readOnly: true,
  };
  // ...a run's own repair, or its agent's change to the routine it runs (workflows.change_of): one card, the steps change only on Approve
  // ...EACH AS WHAT IT WILL BE (the owner, 2026-11-24: "to edit text it should show the edited text?"): its new words, each set its own box,
  // marked where they change (workflows.change_card: texts), what else changes read off (rows), and why in one line - never "old -> new"
  if (proposal?.action === "repair_workflow") return {
    kind: "action",
    context: proposal.flow_run ? "A step failed · the AI wrote a fix · the steps change only if you approve" : "Proposed · the routine changes only if you approve",
    ...changeOf(proposal.flow_run ? `Repair routine: ${proposal.title || "its steps"}` : `Change routine: ${proposal.title || "this routine"}`, proposal),
    approveLabel: APPROVE,
    busyLabel: "saving…",
    rejectLabel: "Dismiss",
  };
  // ...and one of his skills changed the same way (proposals 'change_skill', the owner 2026-12-17: "don't ever edit skills automatically"): his
  // SKILL.md beside the new one in its one box (adds_skill), saved only on Approve - his edit of it what is saved
  if (proposal?.action === "change_skill") return {
    kind: "action",
    context: "Proposed · the skill changes only if you approve",
    ...changeOf(`Change skill: ${adds?.slug || "your skill"}`, proposal),
    ...(skillRows(adds).length ? { rows: skillRows(adds) } : {}),
    approveLabel: APPROVE,
    busyLabel: "saving…",
    rejectLabel: "Dismiss",
  };
  // ...and a report's or dashboard's own setup changed the same way (workflows.setup_change): its question, schedule or name, old -> new
  if (proposal?.action === "change_setup") return {
    kind: "action",
    context: `Proposed · the ${proposal.kind || "report"} changes only if you approve`,
    ...changeOf(`Change ${proposal.kind || "report"}: ${proposal.title || `this ${proposal.kind || "report"}`}`, proposal),
    approveLabel: APPROVE,
    busyLabel: "saving…",
    rejectLabel: "Dismiss",
  };
  // THE AGENT'S QUESTIONS, ASKED TOGETHER (proposals 'questions'): each its own field, one press that sends every answer
  if (isAsks(proposal)) return {
    kind: "questions",
    title: asksTitle(proposal),
    lead: asksTitle(proposal),
    leadWhy: asksLine(proposal),
    destination: "",
    asks: asksOf(proposal),
    approveLabel: "Send answers",
    busyLabel: "sending your answers…",
    rejectLabel: "Dismiss",
    readOnly: true,
    bare: true,
  };
  // A SETTING THE AGENT ASKS TO CHANGE (proposals 'settings'): which one and to what, in words, and why - Approve changes exactly that
  if (proposal?.action === "settings") return {
    kind: "action",
    title: "Change a setting",
    context: review.Reason || "Proposed · nothing changes until you approve",
    lead: Array.isArray(proposal.changes) && proposal.changes.some((c) => c && "was" in c) ? `Change ${proposal.changes.length > 1 ? "settings" : "a setting"}`
      : `Change ${changeWords(proposal) || "a setting"}`,
    leadWhy: proposal.why ? upFirst(String(proposal.why)) : "",
    destination: "",
    // ...each switch as it is and as it will be, read off - a fact, never words to type over (proposals.change_card: `was`)
    rows: settingRows(proposal),
    approveLabel: APPROVE,
    busyLabel: "saving…",
    rejectLabel: "Dismiss",
    readOnly: true,
    bare: true,
  };
  // ...AND ANY OTHER PROPOSAL SAYS WHAT IT DOES IN THE SERVER'S OWN WORDS FOR IT (the card round, 2026-11-12: "Action · land" over the proposal's
  // JSON): its lead is what the gate wrote on the review, its box what it carries - none where it carries nothing
  const says = saysOf(review), act = String(proposal?.action || "proposed action").replaceAll("_", " ");
  const said = leadOf(review);
  return {
    kind: "action",
    title: review.Subject || review.Title || upFirst(says) || "Proposed action",
    context: "Proposed action · nothing will be sent to the conversation",
    // ...and where its lead says it, no "Action · open pr" row under that - the proposal's own key is not a place
    ...(says ? { ...said, destinationLabel: "On", destination: "this task" } : { destinationLabel: "Action", destination: act }),
    approveLabel: APPROVE,
    busyLabel: "running…",
    rejectLabel: "Dismiss",
    readOnly: true,
  };
};

// The DB's own word for a verdict is not a sentence in English: the queue's chip printed
// "closed_unsent" and "no_reply" straight out of the row (2026-09-10 audit). An unknown status still
// shows rather than disappearing - a blank chip would hide a state nobody has named yet.
export const REVIEW_STATUS = {
  pending: "waiting on you", held: "on hold", approved: "sent", edited: "edited & sent",
  rejected: "rejected", no_reply: "no reply needed", closed_unsent: "closed without sending",
  superseded: "overtaken",
};
export const reviewStatusLabel = (status) => REVIEW_STATUS[status] || String(status || "").replace(/_/g, " ");

// AN APPROVED ACT'S CARD IS ITS RESULT (the owner, 2026-11-09: "once i approve it should say sent and what to do next, not a new prompt"): what
// it did in words, its link, and the command it ran folded - read off the receipt the server keeps (proposals.receipt). Null while it waits
const VERB = { shell_act: "ran", browser_act: "ran on the page", desktop_act: "ran", comment_issue: "commented", close_issue: "closed",
  merge_pr: "merged", land: "landed", open_pr: "opened the pull request", push_direct: "pushed", close_item: "closed", run_tool: "done",
  break_out: "moved to its own task", save_routine: "saved the routine", repair_workflow: "changed the routine", change_setup: "changed it", settings: "changed",
  change_skill: "changed the skill", save_skill: "saved the skill", questions: "answered", add_signature: "signature saved" };
// ...and what it kept at the press: the proposal as he left it, with what it did (proposals.receipt) - null before
export const receiptOf = (review) => { try { return JSON.parse(review?.FinalText || "") || null; } catch { return null; } };
export const resultOf = (review) => {
  const phase = review && viewOf(review).execution;
  if (Object.hasOwn(EXECUTION, phase)) return { ...EXECUTION[phase], execution: phase, url: "", command: String(proposalFrom(review)?.command || "") };
  if (review?.Kind !== "action" || !["approved", "edited"].includes(review?.Status)) return null;
  let p = {};
  try { p = JSON.parse(review.FinalText || review.DraftText || "{}") || {}; } catch { p = {}; }
  // ...a link read off what it said keeps none of the quote or bracket around it (the Claude walk, 2026-11-19: "...ledger.git/'")
  const r = p.result || {}, url = r.url || (/https?:\/\/[^\s'"<>()\]]+/.exec(String(r.said || "")) || [""])[0].replace(/[.,)]+$/, "");
  const execution = !review.view && r.execution;
  if (p.action === "rerun_report" && r.busy) return { mark: "failed", said: "Run did not start", what: "The task was busy. No new result was produced.", url: "" };
  if (r.queued === true && !r.refused && !execution) return { mark: "handed", said: "Queued", what: "Completion has not been confirmed.", url: "" };
  if (p.action === "rerun_report" && r.run_id && r.result) return { said: "Run completed", what: `Run #${r.run_id}`, url: "" };
  if (Object.hasOwn(EXECUTION, execution)) return { ...EXECUTION[execution], execution, url: "", command: String(p.command || "") };
  // ...a yes the page refused (browsergate._perform's `refused`) is over, and did nothing: it never reads "ran on the page"
  if (r.refused) return { said: "Approved · not done", what: String(r.refused), url: "", command: String(p.command || "") };
  // ...a settings card by the switches it changed, each to what ("Poll minutes: 15 → 10")
  const set = p.action === "settings" ? settingRows(p).map((x) => `${x.label}: ${rowSaid(x)}`.replace(/\s+/g, " ")).join(" · ") : "";
  // ...and what came of a step on the page where the server says it (pagestep.fact: his sign-in, kept for next time) - on the card, never a chat line
  const what = String(r.fact || p.about || p.what || set || r.performed || r.commented || r.closed || r.merged || (r.task || r.source ? r.said : "") || "").trim();
  return { said: `Approved · ${VERB[p.action] || "done"}`, what, url, command: String(p.command || ""), ...(r.run ? { run: String(r.run) } : {}) };
};
const EXECUTION = {
  released: { said: "Approved", what: "Waiting for the command result." },
  running: { said: "Running", what: "The command is in progress." },
  unknown: { said: "Not confirmed", what: "This action may have taken effect. Check the destination before trying again." },
};
// WHAT A PRESS DID, ON EVERY CARD THAT TOOK ONE, FROM ONE FUNCTION (the card gallery, 2026-11-25: a settings card he approved read "✓ Approved"
// and nothing of what changed; a tracker move "✓ Approved · Where NW-12 · jira move" - while a declared act's card read "✓ Commented"): its mark
// says what it did in the act's own word ("✓ Changed", "✓ Opened the pull request"), its line what and where, its link. A card he dismissed, or
// whose press failed, says that. {mark, label, line, url} - PassedCard and ReviewDecision both draw this
// ...and one his press HANDED to its agent is not done yet: it says so in the server's words (card.view), never that it ran
export const outcomeOf = (review) => {
  const v = viewOf(review);
  if (v.state === "handed") return { mark: "handed", label: "Handed to the agent", line: v.words.replace(/^Handed to the agent - /, ""), url: "" };
  // ...an act of the agent's that put a post up reads as the post it was (cardqueue.went_result: walk 5, its own Post click read "Ran on the page")
  if (v.post === "posted" && v.mark === "approved") return { mark: "approved", label: `✓ ${v.words.replace(/ - https?:\/\/\S+?(?=\.?$|\. )/, "").replace(/\.$/, "")}`, url: v.url, line: "" };
  const done = resultOf(review), p = done && proposalPresentation(review), title = p?.lead || p?.title || "";
  if (done?.mark) return { mark: done.mark, label: done.said, line: done.what, url: "" };
  if (done?.execution) return { mark: "handed", label: done.said, line: done.what, url: "" };
  const same = (a, b) => String(a || "").trim().toLowerCase() === String(b || "").trim().toLowerCase();
  // ...what it did where that is more than its title; else where, for a step held on a page or in a folder - a tool run's sentence names its place
  if (done) return { mark: "approved", label: `✓ ${upFirst(done.said.replace(/^Approved · (?!not done)/, ""))}`, url: done.url,
    line: (!same(done.what, title) && done.what) || (p?.destination && proposalFrom(review)?.action !== "run_tool" ? `${p.destinationLabel} ${p.destination}` : "") };
  return notDone(review);
};

// ONE CARD FOR A TURN'S HELD STEPS (the owner, 2026-11-09: "this should be one action button and one card. make it smaller and more
// combined"): the shell steps one agent turn had held (shellgate.turn_of - the owner's last line when it held them) are one action. One title,
// why it waits said once, the folder once, the steps numbered, every command under one "Show the commands", one Approve that runs them in order
// (the one decide door) and one Dismiss. A step held after the owner wrote again is another turn's card. Each item: { key, reviews }
export const isHeldStep = (r) => proposalFrom(r)?.action === "shell_act";
// ...a proposal the owner pressed, kept as its pressed card (PassedCard) - a merge or a close among them (locked rule 10: the owner's app, 2026-12-27: an approved merge left a blank where its card stood)
// ...and one whose press FAILED (verdicts: settled with its error, the owner 2026-11-16 - no Try again): the error is its line, its agent sets up what goes next
export const decidedAsk = (r) => decided(r) && !isHeldStep(r);
const turnKey = (r) => { const p = proposalFrom(r); return p?.turn == null ? `rv${r.ReviewId}` : `${r.TaskId}|${p.sid || ""}|${p.turn}|${p.where || p.cwd || ""}`; };
// ...AND A STEP HELD AFTER HIS PRESS ON THAT CARD IS A NEW CARD (walk 30: his press failed, the agent held curl.exe in its stead, and it was
// stacked on the failed card - two steps of one name over words saying "a new action card"): a card he pressed shows its result where it
// stands, and what is held after it is the next card, in the turn that held it (taskuary/cardqueue.py _units: the same rule)
const settledBy = (x, r) => x.Status !== "pending" && !!x.DecidedAt && String(x.DecidedAt) <= String(r.CreatedAt || "");
export const heldGroups = (rows) => {
  const out = [], at = new Map();
  for (const r of rows || []) {
    if (!isHeldStep(r)) { out.push({ key: `rv${r.ReviewId}`, reviews: [r] }); continue; }
    const k = turnKey(r), g = at.get(k);
    if (g && !g.reviews.some((x) => settledBy(x, r))) g.reviews.push(r); else { const n = { key: `held:${r.ReviewId}`, held: true, reviews: [r] }; at.set(k, n); out.push(n); }
  }
  return out;
};
// ...what the card says: its title, the one why, the folder, each step's words and state, and how its press ended
export const READ_ALLOWED = "Allowed - agents may read that folder from now on";
// ...THE FOLDER BY ITS NAME, where the step really runs (the judge's walk, 2026-11-19: a push card read "In C:\Users\...\scratch" while its
// command went into the ledger checkout): the folder a leading `cd` names, else the one it was held in - its last name only, and Taskuary's own
// work folder said as the agent's
const lastName = (p) => String(p || "").replace(/["']/g, "").replace(/[\\/]+$/, "").split(/[\\/]/).pop();
export const folderSaid = (p) => {
  const into = /^\s*cd\s+(?:\/d\s+)?("[^"]+"|'[^']+'|\S+)\s*(?:&&|;)/i.exec(String(p?.command || ""))?.[1];
  // ...a folder under Taskuary's scratch is the agent's own, its task's work folder too (walk 38: "In TQ-0001")
  const at = into || p?.where || p?.cwd || "", name = lastName(at);
  return !name || /[\\/]scratch([\\/]|$)/i.test(`/${at.replace(/["']/g, "")}`) ? "the agent's own folder" : name;
};
const runOn = (steps) => steps.some((s) => s.result?.run && !s.result?.url);

// An old receipt identifies the operation but cannot tell us which saved token ran.
// ...EVERY ACT GITHUB REFUSED THE CARD'S TOKEN FOR HAS ITS WAY PAST (locked rule 2; the owner's report, 2026-12-18: a merge refused for the
// token's access stood with GitHub's words alone) - the permission named where the act says it, else the token's access to check
export function githubAccessHelp(command, error) {
  if (!/resource not accessible by personal access token/i.test(error)) return null;
  const repos = new Set(Array.from(command.matchAll(/(?:^|\s)(?:--repo(?:=|\s+)|-R\s+)["']?([\w.-]+\/[\w.-]+)(?=["'\s]|$)/g), m => m[1]));
  const repo = repos.size === 1 ? repos.values().next().value : undefined;
  if (/\bstatusCheckRollup\b/i.test(error)) {
    // A rollup denial identifies the query, not a specific missing token permission.
    const prs = new Set(Array.from(command.matchAll(/\bgh\s+pr\s+(?:checks|view)\s+(\d+)(?=\s|$)/gi), m => m[1]));
    const help = { repo, checks: true };
    if (repo && prs.size === 1 && !repo.split("/").some(part => /^\.{1,2}$/.test(part))) {
      help.checksUrl = `https://github.com/${repo}/pull/${[...prs][0]}/checks`;
    }
    return help;
  }
  const create = /\(createPullRequest\)/i.test(error) ||
    (!/\(mergePullRequest\)/i.test(error) && /^gh\s+pr\s+create\b[^\r\n;&|]*$/i.test(command.trim()));
  return create ? { repo, permission: "Pull requests", access: "Read and write" } : { repo };
}
const runOf = (r) => { try { return String(JSON.parse(r.FinalText || "{}")?.result?.run || ""); } catch { return ""; } };
// A poll and Stop can settle in either order. A late live snapshot cannot restart this run.
export const mergeRun = (prev, next) =>
  prev?.running === false && next?.running && prev.run === next.run ? prev : next;

export const heldCard = (reviews) => {
  const rs = [...(reviews || [])].sort((a, b) => a.ReviewId - b.ReviewId), ps = rs.map((r) => proposalFrom(r) || {});
  const n = rs.length, lead = (p) => heldLead(p).lead;
  const whys = [...new Set(ps.map((p) => p.why || "it leaves this computer"))];
  // ...a step whose press FAILED is over and its agent's (shellgate.approve_steps, the owner 2026-11-10: "no idea what this is. it's broken"):
  // settled with its error kept, never waiting under a lit Approve
  const steps = rs.map((r, i) => {
    const result = resultOf(r);
    return { id: r.ReviewId, text: lead(ps[i]), command: String(ps[i].command || ""),
      state: result?.execution === "finished" ? "ran" : result?.execution || stepState(r), result, error: viewOf(r).error };
  });
  const outstanding = steps.find(s => s.state === "unknown") || steps.find(s => ["running","released","queued"].includes(s.state));
  const waiting = steps.filter((s) => s.state === "waiting"), ran = steps.filter((s) => s.state === "ran");
  // ...the step a press failed on, in one sentence: the card's own "Step 2 failed:" leads it, never a second "The held step failed:" after it
  // ...the agent's retry after it is a card of its own (heldGroups), saying its own outcome (walk 21: one card read "Failed" over a post that went)
  const bad = steps.find((s) => s.state === "failed") || waiting.find((s) => s.error), k = steps.indexOf(bad) + 1;
  // ...the one line that says what went wrong (stepWhy.whyFailed), never a program's traceback (the walk, 2026-11-22: "It failed: Read tq3 in Temp
  // failed: Traceback (most recent call last):") - its agent hears the whole of it (verdicts.told)
  const why = bad ? whyFailed((bad.error || bad.result?.said || "").replace(/^The held step failed:\s*/, "")).replace(/^Why: /, "") : "";
  const pressed = waiting.length ? null : bad ? "failed" : outstanding ? "handed" : ran.length ? "approved" : "dismissed";
  // ...and "held before it ran" is said only while that is how it stands (the owner's report, 2026-12-18: a merge his press ran, refused by
  // GitHub, read "Held before it ran" over its failure) - a card that ran and failed says that, with the error and its way past, alone
  return { title: n > 1 ? `${lead(ps[0])} - ${n} steps` : lead(ps[0]), why: pressed === "failed" ? "" : `Held before it ran - ${whys.join("; ")}.`,
    // ...WHAT IT DOES IN ITS AGENT'S WORDS, WHAT HE DECIDES BY (the owner, 2026-12-28: "you don't bring anything to user without that") - it was kept
    // with the card and never drawn, so a merge and a deploy read "Run this command as you"
    about: [...new Set(ps.map((p) => String(p.about || "").trim()))].filter((x) => x && !(n === 1 ? [lead(ps[0])] : ps.map(lead)).includes(upFirst(x))).join("\n"),
    folder: folderSaid(ps[0]), place: ps[0].where || ps[0].cwd || "", steps, waiting: waiting.map((s) => s.id), pressed,
    // ...a step's act running now, wherever it was pressed (card.state_of `pressed`)
    going: rs.some((r) => viewOf(r).state === "pressed"),
    // ...and one queued behind its agent's turn runs nothing yet: the server's words for it, till a step of the card really runs
    queued: ((on) => (on.length && on.every((r) => viewOf(r).queued) ? viewOf(on[0]).words : ""))(rs.filter((r) => viewOf(r).state === "pressed")),
    execution: outstanding?.state, stamp: outstanding?.result.said,
    accessHelp: bad && githubAccessHelp(bad.command, bad.error),
    // ...a read outside the task's folders runs nothing: its yes lets the task read there (readgate.ALLOWED, the owner 2026-11-16)
    // ...one his press started that runs on says nothing of its own here: the run's own card under it says running, or how it ended (HeldSteps CommandRun)
    said: pressed === "approved" ? (ps.every((p) => !p.command && p.reads?.length) ? READ_ALLOWED : runOn(steps) ? "" : n > 1 ? `${ran.length} of ${n} ran` : "it ran")
      : pressed === "handed" ? outstanding.result.what
      : pressed === "failed" ? (n > 1 ? `${ran.length} of ${n} ran, step ${k} failed` : "it failed")
      : pressed === "dismissed" ? "nothing was run" : ran.length ? `${ran.length} of ${n} ran` : "",
    url: ran.map((s) => s.result?.url).filter(Boolean).at(-1) || "",
    // ...what his press KEPT RUNNING for the task (serve.py: a server): its card reads it live - running, its link, its output, Stop
    // ...and one his press started that runs on (serve.watch), however it ended: its output and how it ended stay on the card
    run: rs.map(runOf).filter(Boolean).at(-1) || "", tid: rs[0]?.TaskId,
    // ...and how it stands, as the card's own view carries it (card.run_of) - drawn at once, before its first live read
    runAt: rs.map((r) => viewOf(r).run).filter(Boolean).at(-1) || null,
    error: !bad ? "" : n > 1 ? `Step ${k} failed: ${why}` : `It failed: ${why}` };
};
// ...and once pressed it stays in the turn, pressed, until the owner writes again (general.press_lines draws it as a line from then on)
export const keptHeld = (reviews, comments) => {
  const last = (comments || []).filter((c) => c.ActorType === "assistant_user").map((c) => String(c.CreatedAt || "")).sort().at(-1) || "";
  return (reviews || []).filter((r) => isHeldStep(r) && r.Status !== "pending" && String(r.DecidedAt || "") > last);
};
