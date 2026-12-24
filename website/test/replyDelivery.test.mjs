import test from "node:test";
import assert from "node:assert/strict";

import { bareAddresses, deliveryCc, deliveryChannel, deliveryFiles, deliveryMeta, drawnEnvelope, deliveryTo, emailThread, needsAddress, replyContext, sentTo } from "../src/replyDelivery.js";

const deliver = (obj) => ({ Deliver: JSON.stringify(obj) });

test("email thread uses the answered message even when a newer one exists", () => {
  const r = { MessageId: 8, AnswersMid: 4, FromName: "Alex", OriginalLink: "https://mail.example/4",
    OriginalSentAt: "2026-12-23 14:11:00", Subject: "Reports", ...deliver({ kind: "reply", mode: "reply_all", subject: "Revised" }) };
  assert.deepEqual(emailThread(r, { MessageId: 8, FromName: "Sam", SourceLink: "https://mail.example/8" }),
    { label: "Reply all · Original from Alex", subject: "Reports", sentAt: r.OriginalSentAt, href: r.OriginalLink });
  assert.equal(emailThread({ ...r, ...deliver({ attachments: [{}] }) }, { MessageId: 4, SourceLink: "javascript:void(0)" }).href, "");
  assert.equal(emailThread({ ...r, ...deliver({ kind: "reply", mode: "reply_to" }) }).label, "Reply · Original from Alex");
});

test("original author stays separate from Reply-To and an edited To on reread", () => {
  for (const to of ["desk@example.org", "team@example.org"]) {
    const review = { MessageId: 4, FromName: "Alex", FromEmail: "alex@example.org",
      ...deliver({ kind: "reply", mode: "reply_to", to: [to] }) };
    assert.equal(deliveryTo(review), to);
    assert.deepEqual(drawnEnvelope(review).to, [to]);
    assert.equal(emailThread(review).label, "Reply · Original from Alex");
  }
});

test("new and moved mail never advertise a thread, even with Re: and a source message", () => {
  const r = { MessageId: 4, SourceName: "a@example.org", OriginalLink: "https://mail.example/4" };
  assert.deepEqual(emailThread({ ...r, ...deliver({ channel: "email", subject: "Re: Report" }) }), { label: "New email" });
  assert.match(emailThread({ ...r, From: "b@example.org", ...deliver({ kind: "reply" }) }).label, /^New email/);
});

// red team round 6: the press named only the To it drew - a copy, a subject, a mailbox or a file changed since went under the words he read
test("a press carries the whole envelope its card drew, each file by its content", () => {
  const r = deliver({ channel: "email", to: ["erin@northwind.example"], cc: ["gail@northwind.example"], bcc: ["erin@northwind.example"], subject: "Q3 figures", mailbox: "alex@northwind.example",
    seen: 4, attachments: [{ name: "q3.xlsx", path: "C:/x/q3.xlsx", size: 9, sha256: "ab12" }] });
  assert.deepEqual(drawnEnvelope(r), { to: ["erin@northwind.example"], cc: ["gail@northwind.example"], bcc: ["erin@northwind.example"], subject: "Q3 figures", mailbox: "alex@northwind.example",
    attachments: [{ name: "q3.xlsx", sha256: "ab12" }] });
  assert.deepEqual(drawnEnvelope({}), { to: null, cc: null, bcc: null, subject: null, mailbox: null, attachments: [] });
  // ...and the From row its read gave it, a reply's too: a task moved to another profile since leaves from another mailbox
  assert.equal(drawnEnvelope({ From: "alex@harbor.example" }).from, "alex@harbor.example");
  assert.equal(drawnEnvelope({ From: null }).from, null);
  assert.equal(drawnEnvelope({ MessageId: 3, AnswersMid: 7 }).answers, 7);
  assert.equal(drawnEnvelope({ MessageId: 3, AnswersMid: null }).answers, 3);
  assert.equal(drawnEnvelope({ MessageId: null }).answers, null);
});

test("a missing, empty or broken Deliver blob reads as no envelope", () => {
  assert.deepEqual(deliveryMeta(null), {});
  assert.deepEqual(deliveryMeta({}), {});
  assert.deepEqual(deliveryMeta({ Deliver: "" }), {});
  assert.deepEqual(deliveryMeta({ Deliver: "null" }), {});
  assert.deepEqual(deliveryMeta({ Deliver: "{not json" }), {});
  assert.deepEqual(deliveryMeta(deliver({ to: "erin@northwind.example" })), { to: "erin@northwind.example" });
});

test("to is taken from Deliver, a list joined with commas and empty entries dropped", () => {
  assert.equal(deliveryTo(deliver({ to: "erin@northwind.example" })), "erin@northwind.example");
  assert.equal(deliveryTo(deliver({ to: "  gail@northwind.example  " })), "gail@northwind.example");
  assert.equal(
    deliveryTo(deliver({ to: ["erin@northwind.example", "", null, "gail@northwind.example"] })),
    "erin@northwind.example, gail@northwind.example",
  );
});

test("without a to, the reply goes back to the sender, then the conversation", () => {
  const sender = { FromName: "Erin Blake", FromEmail: "erin@northwind.example", ConversationId: "conv-1" };
  assert.equal(deliveryTo(sender), "Erin Blake <erin@northwind.example>");
  assert.equal(deliveryTo({ ...sender, FromEmail: "" }), "Erin Blake");
  assert.equal(deliveryTo({ ...sender, FromName: "" }), "erin@northwind.example");
  assert.equal(deliveryTo({ ConversationId: "conv-1" }), "conv-1");
  assert.equal(deliveryTo({}), "this conversation");
  assert.equal(deliveryTo({ ...sender, ...deliver({ to: [] }) }), "Erin Blake <erin@northwind.example>");
});

test("a redrafted email keeps the sender's name on the To line: the envelope's bare address is matched to the review's sender", () => {
  const erin = { FromName: "Erin Blake", FromEmail: "Erin@northwind.example" };
  assert.equal(deliveryTo({ ...erin, ...deliver({ kind: "reply", to: ["erin@northwind.example"] }) }), "Erin Blake <erin@northwind.example>");
  assert.equal(deliveryTo({ ...erin, ...deliver({ to: ["erin@northwind.example", "gail@northwind.example"] }) }),
    "Erin Blake <erin@northwind.example>, gail@northwind.example");
  assert.equal(deliveryTo({ ...erin, ...deliver({ to: "Erin B <erin@northwind.example>" }) }), "Erin B <erin@northwind.example>");
  // ...and the To box and its save take the addresses back out
  assert.deepEqual(bareAddresses("Erin Blake <erin@northwind.example>, gail@northwind.example"), ["erin@northwind.example", "gail@northwind.example"]);
  assert.deepEqual(bareAddresses(""), []);
  assert.deepEqual(bareAddresses('erin, Gail <gail@northwind.example>'), ["erin", "gail@northwind.example"]);
  assert.deepEqual(bareAddresses('erin; Gail <gail@northwind.example>'), ["erin", "gail@northwind.example"]);
  assert.deepEqual(bareAddresses(['Blake, Erin <erin@northwind.example>', 'gail@northwind.example']), ["erin@northwind.example", "gail@northwind.example"]);
  assert.deepEqual(bareAddresses('"Blake, Erin" <erin@northwind.example>; "Colton, Ray, Jr." <ray@northwind.example>, gail@northwind.example'),
    ["erin@northwind.example", "ray@northwind.example", "gail@northwind.example"]);
});

test("attachments without a name and empty cc entries are dropped", () => {
  const review = deliver({
    attachments: [{ name: "invoice.pdf" }, { size: 10 }, null, { name: "" }, { name: "notes.txt" }],
    cc: ["paula@northwind.example", "", null],
  });
  assert.deepEqual(deliveryFiles(review), [{ name: "invoice.pdf" }, { name: "notes.txt" }]);
  assert.deepEqual(deliveryCc(review), ["paula@northwind.example"]);
  assert.deepEqual(deliveryFiles(deliver({ attachments: "invoice.pdf" })), []);
  assert.deepEqual(deliveryCc(deliver({ cc: "paula@northwind.example" })), []);
  assert.deepEqual(deliveryFiles({}), []);
  assert.deepEqual(deliveryCc({}), []);
});

test("a chat reply names the room it lands in; an email says only who it goes to", () => {
  const erin = { FromName: "Erin Blake", FromEmail: "erin@northwind.example" };
  assert.equal(replyContext({ ...erin, Channel: "email" }), "Erin Blake <erin@northwind.example>");
  assert.equal(replyContext({ ...erin }), "Erin Blake <erin@northwind.example>");
  assert.equal(replyContext({ FromName: "Erin Blake", Channel: "Slack", SourceName: "#ops" }), "Erin Blake in #ops");
  assert.equal(replyContext({ FromName: "Erin Blake", Channel: "teams" }), "Erin Blake in Teams");
  assert.equal(replyContext({ FromName: "Omar Keller", Channel: "telegram" }), "Omar Keller in Telegram");
  assert.equal(replyContext({ FromName: "Erin Blake", Channel: "whatsapp" }), "Erin Blake in the chat");
  // a chat's address is no name, and a one-to-one chat named after the person is no room (the stress run, 2026-11-05)
  assert.equal(replyContext({ FromName: "Ray Colton", FromEmail: "15550000332@s.whatsapp.net", Channel: "whatsapp", SourceName: "Ray Colton" }), "Ray Colton");
  assert.equal(replyContext({ FromName: "Ray Colton", FromEmail: "15550000332@s.whatsapp.net", Channel: "whatsapp", SourceName: "Northwind ops" }), "Ray Colton in Northwind ops");
});

// AN EMAIL OF ITS OWN SAYS ITS OWN ENVELOPE (the walks, 2026-11-18): Erin asked by Teams chat, the agent's email went to gail@, and the card and
// its receipt read "To Erin Blake" / "Sent to Erin Blake" - the chat's sender, not the address the send used. The envelope's channel and To decide
test("an email set up on a chat's task names the address it goes to, never the chat's sender", () => {
  const chat = { FromName: "Erin Blake", FromEmail: "erin@teams.example", Channel: "teams", SourceName: "Erin Blake" };
  const email = { ...chat, Deliver: JSON.stringify({ channel: "email", to: ["gail@northwind.example"] }) };
  assert.equal(replyContext(email), "gail@northwind.example");
  assert.equal(sentTo(email), "gail@northwind.example");
  assert.equal(replyContext(chat), "Erin Blake");                                   // ...a reply in the chat itself is still the chat's
});

// "To: <a bank's name>" on an agent's email (the owner, 2026-11-09): a To with no address asks for one; a reply to a mail has no To
test("an envelope whose To holds no address needs one - an address, or no To at all, does not", () => {
  assert.equal(needsAddress(deliver({ channel: "email", to: [] })), true);
  assert.equal(needsAddress(deliver({ channel: "email", to: ["Northwind Bank"] })), true);
  assert.equal(needsAddress(deliver({ channel: "email", to: ["treasury@northwind-bank.example"] })), false);
  assert.equal(needsAddress(deliver({ kind: "reply" })), false);
  assert.equal(needsAddress({}), false);
});

test("versions of one card's words are a pick on it by their labels: the box holds one, a pick puts another in, his own words say so", async () => {
  // walk 22 (2026-11-25): "Yes - Thursday" and "No - keep Friday" stood as one card holding only the last; 2026-11-27: `versions` carry labels
  const { versionPick, versionsOf } = await import("../src/replyDelivery.js");
  const vs = versionsOf({ Versions: JSON.stringify([{ label: "Yes", text: "Yes - Thursday." }, { label: "Decline", text: "No - Friday." }]) });
  assert.deepEqual(vs, [{ label: "Yes", text: "Yes - Thursday." }, { label: "Decline", text: "No - Friday." }]);
  assert.deepEqual(versionsOf({ Versions: JSON.stringify(["a", "b"]) }), [{ label: "Version 1", text: "a" }, { label: "Version 2", text: "b" }]);
  assert.deepEqual(versionsOf({ Versions: null }), []); assert.deepEqual(versionsOf({ Versions: "[\"one\"]" }), []);
  // ...drawn as visible choices, as every card with choices draws them (the owner, 2026-11-29) - never a "Your words ▾" menu
  let picked = null; const [f] = versionPick(vs, "Yes - Thursday.", true, (t) => { picked = t; });
  assert.equal(f.label, "2 draft options");
  assert.equal(versionPick(vs, "", true, () => {}, "sent")[0].hint, "Only the draft below will be sent.");
  assert.equal(versionPick([...vs, vs[0]], "", true, () => {}, "posted")[0].label, "3 draft options");
  assert.equal(versionPick(vs, "", true, () => {}, "posted")[0].hint, "Only the draft below will be posted.");
  assert.equal(f.type, "picks"); assert.equal(f.value, 0); assert.deepEqual(f.choices.map((c) => c.label), ["Yes", "Decline"]);
  f.onChange(1); assert.equal(picked, "No - Friday.");
  // ...his own words light none, and add no choice of their own
  const [mine] = versionPick(vs, "Yes, but at 3.", true, () => {}); assert.equal(mine.value, -1); assert.deepEqual(mine.choices.map((c) => c.label), ["Yes", "Decline"]);
  // ...a pick puts the version in exactly as its agent wrote it - nothing put under it (the owner, 2026-12-11: "email signs like posts")
  const [one] = versionPick(vs, "No - Friday.", true, (t) => { picked = t; });
  assert.equal(one.value, 1); one.onChange(0); assert.equal(picked, "Yes - Thursday.");
  assert.deepEqual(versionPick([], "x", true, () => {}), []);
});

test("duplicate draft words keep one choice and a stable selection after reloading", async () => {
  const { versionsOf, versionPick } = await import("../src/replyDelivery.js");
  const row = { Versions: JSON.stringify([{ label: "First", text: "A" }, { label: "Copy", text: " A " }, { label: "Other", text: "B" }]) };
  let draft = "A";
  const draw = () => versionPick(versionsOf(row), draft, true, (text) => { draft = text; })[0];
  assert.deepEqual(draw().choices.map((c) => c.label), ["First", "Other"]);
  draw().onChange(1);
  draw().onChange(1);
  assert.equal(draft, "B");
  assert.equal(draw().value, 1);
  assert.deepEqual(versionsOf({ Versions: JSON.stringify(["A", "A"]) }), []);
});

// the owner's live app, 2026-12-07: an email the agent set up on a chat's task was drawn as that chat's reply - To alone, no Cc row, no Bcc,
// under "Send, copying 1". The card is the road its press takes: a reply goes back where its message came, anything else by its envelope
test("an email set up on a chat's or a report's task is an email card; a reply is its message's channel", () => {
  assert.equal(deliveryChannel({ Channel: "assistant", ...deliver({ channel: "email", to: ["erin@northwind.example"], cc: ["gail@northwind.example"] }) }), "email");
  assert.equal(deliveryChannel({ Channel: "whatsapp", ...deliver({ channel: "email", to: ["erin@northwind.example"] }) }), "email");
  assert.equal(deliveryChannel({ Channel: "Email", ...deliver({ kind: "reply", to: ["erin@northwind.example"] }) }), "email");
  assert.equal(deliveryChannel({ Channel: "teams", ...deliver({ kind: "reply", channel: "email" }) }), "teams");
  assert.equal(deliveryChannel({ Channel: "slack" }), "slack");
  assert.equal(deliveryChannel({}), "");
});
