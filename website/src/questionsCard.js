// THE AGENT'S QUESTIONS, ONE CARD (taskuary/proposals.py 'questions'; the owner, 2026-11-26: an agent that interviews him asks on one card,
// answered together with one press). Its data read for the one review card (Artifact ReviewCard): each question a field of type `ask` - a pick
// where the agent gave choices - and, once pressed, the same fields read-only with what he answered.
// ...A QUESTION WITH NO CHOICES IS THE QUESTION ALONE (the owner, 2026-11-29: "we don't need the line or the button over here since you have to
// write prompt to move on .. it should just be question in card (unless there is multiple choice where they can choose answer)"): his answer is
// his line in the chat's own box, which answers every question still open on the card (taskuary/workerstate.line_answers). ONE RULE for the
// press: Send answers is drawn only where every question has choices - the picks alone answer the card. Where any has none, the box answers it,
// and the picks he made go with his line, each to its own question (heldPick, withPicks; taskuary/proposals.by_line for a card he picked on).
export const isAsks = (p) => p?.action === "questions";
// ...NEVER A BOX ON THE CARD (the owner, 2026-12-14, of the own-words choice that opened one: "just remove it, it's confusing, we have box on
// bottom anyway"): his own words are his line in the chat's box; an `other` a saved card still carries draws nothing (taskuary/proposals.asks_of)
// ...a question answered with a file (`file`): its card opens the chat box's own paperclip (AgentSummary.OneBox `door`)
export const BOX_ATTACH = "tq-box-attach";
export const asksOf = (p) => (isAsks(p) && Array.isArray(p.questions) ? p.questions : []).filter((q) => q && String(q.question || "").trim())
  .map((q) => ({ question: String(q.question).trim(), choices: (Array.isArray(q.choices) ? q.choices : []).map(String).filter(Boolean),
    file: q.file === true }));
// ...what he answered, in the questions' order: the receipt's (proposals.receipt: result.answers) once pressed
export const answersOf = (receipt) => (Array.isArray(receipt?.result?.answers) ? receipt.result.answers : []).map((a) => String(a?.answer ?? ""));
export const answeredAny = (answers) => (answers || []).some((a) => String(a || "").trim());
// `answers`: his, by place; `onChange(i, value)`: given only while the card waits. `said`: his answer is his own line in the chat (typed in the
// box, or the card's press, which is that line) - the card marks each question answered and never draws his words a second time (walk 28 Q1)
export const askFields = (p, answers = [], onChange = null, said = false) => asksOf(p).map((q, i) => ({ key: `ask-${i}`, type: "ask", label: q.question, choices: q.choices, file: q.file,
  value: String(answers[i] ?? ""), editable: !!onChange, ...(said ? { said: true } : {}), ...(onChange ? { onChange: (v) => onChange(i, v) } : {}) }));
// ...a questions card answered by his line in the chat (proposals.by_line marks its receipt)
export const byLine = (receipt) => !!receipt?.result?.by_line;
export const picksAnswer = (p) => { const qs = asksOf(p); return qs.length > 0 && qs.every((q) => q.choices.length > 0); };
// ...AND HIS CLICK ON A CHOICE IS THE PRESS (the owner, 2026-12-04: "Click on multiple choice options should be considered press"): on a card the
// picks answer, the click that leaves no question unanswered sends them all, once. No Send on the card: a question with no choices is answered in
// the chat's box. ONE rule, both cards
export const pickSends = (p, answers = []) => picksAnswer(p) && asksOf(p).every((q, i) => String(answers[i] ?? "").trim());
// ...his click, on either card: `pick(p, answers, i, v, send)` records it and returns his answers; the click that answers the card calls
// `send(answers)`, once - a second click after it went does nothing; `again()` after a send that failed lets his next click press it again
export const picker = () => { let went = false;
  return { pick: (p, answers, i, v, send) => { const n = Object.assign([...(answers || [])], { [i]: v });
    if (!went && pickSends(p, n)) { went = true; send(n); } return n; }, again: () => { went = false; } }; };
// ...its head by its count (walk 35: one question stood under "The agent has a few questions"), unless the agent named the card
export const asksTitle = (p) => String(p?.title || "").trim() || (asksOf(p).length === 1 ? "The agent has a question" : "The agent has a few questions");
export const asksLine = (p) => { const n = asksOf(p).length, s = n === 1 ? "" : "s";
  // ...never where to type (the owner, 2026-12-14: "Any question should not say fill out box no? you can just answer in the current message the
  // agent box"): a question with no choices is answered in the chat's own box, as in the plain CLI - nothing on the card says so
  return picksAnswer(p) ? `${n} question${s} · ${n === 1 ? "your pick goes to the agent" : "your picks go to the agent together"}` : `${n} question${s}`; };
// the answers as the press sends them: one per question, trimmed, "" where he left one empty
export const answersFor = (p, answers = []) => asksOf(p).map((q, i) => String(answers[i] ?? "").trim());
// ...AND A QUESTION THE AGENT ASKED IN WORDS IS THE SAME CARD (taskuary/chatlog.py asked_in; the owner, 2026-11-27: "shouldn't all questions if
// possible be a card? Like survey question"): one turn's questions as the card's data, what he answered by place, whether any still waits - and
// his answers as the one line the agent hears, as if typed in the box: the answer alone for one, numbered for several (workerstate.split_answers)
export const askedCard = (qs) => ({ action: "questions", questions: (qs || []).map((q) => ({ question: q.text, choices: q.choices || [] })) });
export const askedOpen = (qs) => (qs || []).some((q) => q.open);
export const askedAnswers = (qs) => (qs || []).map((q) => String(q.answer ?? ""));
export const answerLine = (qs, answers = []) => {
  const a = answersFor(askedCard(qs), answers);
  return a.length === 1 ? a[0] : a.map((x, i) => (x ? `${i + 1}. ${x}` : "")).filter(Boolean).join("\n");
};
// ...A PICK ON A CARD THE BOX ANSWERS GOES WITH HIS LINE (a question asked in words - ask_owner - has no card row to hold it): by its question,
// until that question is answered; his line in the box is then each picked question's pick and the rest his words, numbered as answerLine says
// ...by that one asking of it (`target`, workerstate.ask_id), never its words' id, which another task's or tomorrow's question shares; his own words are
// always in the line, and his picks are held until it was taken (`taken`): one that did not go sends them again
const PICKS = new Map();
export const heldPick = (target, v) => { if (String(v || "").trim()) PICKS.set(target, v); else PICKS.delete(target); };
export const withPicks = (qs, line) => {
  const open = (qs || []).filter((q) => q.open), picked = open.filter((q) => PICKS.has(q.target));
  if (!picked.length) return { text: line, taken: () => {} };
  const text = answerLine(open, open.map((q) => PICKS.get(q.target) ?? line));
  return { text: picked.length === open.length ? `${text}\n${line}` : text, taken: () => picked.forEach((q) => PICKS.delete(q.target)) };
};
