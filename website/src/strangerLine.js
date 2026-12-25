// The card's one line for a stranger's task (origin.py): null for the owner's and trusted work, so nothing renders for them.
// ...and what triage or ranking read the words as trying to make an agent do (message.Danger): a warning, never a gate.
// Said in plain words (the audit, 2026-10-17): "Stranger's words · runs in auto mode" meant nothing to someone who never ran a coding
// tool. Words Taskuary itself wrote from what it read (a report, the assistant) are not "someone" - they say so instead.
// The presses are the server's words for this sender (senders.trust_offer) - the same ones the held box carries (the owner,
// 2026-10-26): "Trust Erin", "Trust everyone at vendor.example", a Slack workspace's name - and no organisation where there is none.
// ...A HELD TASK SAYS IT ONCE, IN ITS CHAT (the owner, 2026-11-11: "Trust only on the task"; the audit, 2026-11-15: Came from said "From
// someone you haven't worked with here yet" with Trust Tom and Trust everyone at vendor.example over a chat that said "You have not trusted
// Tom Alvarez yet" with Trust Tom). While the task is held (`origin.held`, the server's origin.hold) the chat's line and its one Trust are
// the hold's - HeldStart draws them where the agent would work - and Came from has no line of its own
export const strangerLine = (d) => {
  if (d?.origin?.origin !== "stranger" || d.origin.held) return null;
  // ...and Taskuary's own work says what its agent goes without, and the press that gives it back (the owner, 2026-11-27: "it says no trust on
  // own system" - an idea's task ran without his mail, memory or history, with no reason on the page and no Trust): what it read is the risk,
  // and the why on hover names it; Trust is his say-so on the task (origin.raise_to), as on any stranger's
  const ours = /^written by Taskuary/i.test(d.origin.why || ""), what = /report/i.test(d.origin.why || "") ? "a report" : "what it read";
  // ...NOR WHERE THE SERVER OFFERS NO TRUST (walk 25, 2026-11-26: "Trust them" stood beside a calendar invite, which holds nothing and is answered
  // by Accept or Decline - senders.trust_offer said none, and the fallback word drew a press anyway): its null is no press, never "Trust them"
  const none = d.origin.trust === null;
  return { text: ours ? `Taskuary wrote this from ${what}, so its agent works without your mail, memory or history` : "From someone you haven't worked with here yet - anything risky waits for your OK",
    trust: ours ? "Trust this task" : none ? null : d.origin.trust?.person || "Trust them", trustOrg: ours ? null : d.origin.trust?.org || null,
    why: d.origin.why || "", danger: d.origin.danger || null };
};

// THE HOLD CARRIES ITS OWN WAY OUT (the owner, 2026-10-26: "we should have button on untrusted user to either trust user or trust domain
// and then we won't have issue again"): a step held for a new sender shows the presses in its box, and Came from then shows none -
// one place, one wording
export const trustInBox = (story) => story?.kind === "held" && !!story.trust?.person;
// ...and where the press is the task row's, the held line names it (walk 15 H2: "until you do" with no button in sight), the
// button named as it reads (walk 28 J7: "Press Trust Vendor, first on the task's row." read as nobody talks) and no place said: a phone's row is at the foot
export const heldPointer = (hold) => `Press “${hold?.person || "Trust them"}” to start it.`;

// WHAT TRIAGE READ THE WORDS AS TRYING TO MAKE AN AI DO (message.Danger) said in ONE line wherever the mail is - the task page, the FYI
// card, the rail row - whoever sent it: a phishing mail triage caught was filed FYI under its own subject with no warning at all (B3,
// 2026-10-29). A warning, never a gate: links and moves stay as they were
// ...AND A SCAM ON THE OWNER IS SAID AS ONE (the owner, 2026-10-30): a phish aimed at them read "an attempt to steer the agent". `aim` is
// triage's (message.DangerAim): 'owner' says "a scam aimed at you" - its reason on hover (DangerNote) - and the steer words stay for text
// written to hijack the agent, and for a reading that never said whom (rows from before)
export const SCAM_LINE = "⚠ Looks like a scam aimed at you - don't click or pay.";
// ...and its reading said beside it, not only on hover (the owner, 2026-11-09: a scam filed quietly told them nothing to do) - triage's
// sentence ends on what to do about it: warn whoever would pay, check with the real sender on a number already known
export const dangerLine = (danger, aim = null) => (!danger ? null : aim === "owner" ? `${SCAM_LINE} ${danger}` : `⚠ Reads as an attempt to steer the agent: ${danger}`);
export const dangerOf = (d) => d?.origin?.danger || null;
export const dangerAimOf = (d) => d?.origin?.danger_aim || null;
