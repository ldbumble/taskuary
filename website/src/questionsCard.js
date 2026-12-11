// THE AGENT'S QUESTIONS, ONE CARD (taskuary/proposals.py 'questions'; the owner, 2026-11-26: an agent that interviews him asks on one card,
// answered together with one press). Its data read for the one review card (Artifact ReviewCard): each question a field of type `ask` - a pick
// where the agent gave choices - and, once pressed, the same fields read-only with what he answered.
// ...A QUESTION WITH NO CHOICES IS THE QUESTION ALONE (the owner, 2026-11-29: "we don't need the line or the button over here since you have to
// write prompt to move on .. it should just be question in card (unless there is multiple choice where they can choose answer)"): his answer is
// his line in the chat's own box, which answers every question still open on the card (taskuary/workerstate.line_answers). ONE RULE for the
// press: Send answers is drawn only where every question has choices - the picks alone answer the card. Where any has none, the box answers it,
// and the picks he made go with his line, each to its own question (heldPick, withPicks; taskuary/proposals.by_line for a card he picked on).
export const isAsks = (p) => p?.action === "questions";
// ...AND A CHOICE THAT IS HIS OWN WORDS (the owner, 2026-11-30: "If you write change something it should be input box to type in what"): the
// agent marks it (`other`, its label - taskuary/agenttools ask_owner); picked, a box opens on the card, and his words are the answer, said
// with its label ("Change something - <his words>"). Picked and left empty it answers nothing: the label alone is no answer
export const OTHER_SEP = " - ";
// ...a question answered with a file (`file`): its card opens the chat box's own paperclip (AgentSummary.OneBox `door`)
export const BOX_ATTACH = "tq-box-attach";
export const asksOf = (p) => (isAsks(p) && Array.isArray(p.questions) ? p.questions : []).filter((q) => q && String(q.question || "").trim())
  .map((q) => ({ question: String(q.question).trim(), choices: (Array.isArray(q.choices) ? q.choices : []).map(String).filter(Boolean),
    other: String(q.other || "").trim(), file: q.file === true }));
// ...whether answer `v` is the question's own-words choice: picked (the label alone, nothing written yet) or written ("label - words")
export const isOther = (q, v) => !!q?.other && (String(v ?? "") === q.other || String(v ?? "").startsWith(q.other + OTHER_SEP));
export const otherWords = (q, v) => (isOther(q, v) ? String(v).slice(q.other.length + OTHER_SEP.length) : "");
export const withWords = (q, w) => (String(w ?? "").length ? `${q.other}${OTHER_SEP}${w}` : q.other);
// ...a card with its own-words choice picked and nothing written: no Send until he writes what
export const unwritten = (p, answers = []) => asksOf(p).some((q, i) => isOther(q, answers[i]) && !otherWords(q, answers[i]).trim());
// ...what he answered, in the questions' order: the receipt's (proposals.receipt: result.answers) once pressed
export const answersOf = (receipt) => (Array.isArray(receipt?.result?.answers) ? receipt.result.answers : []).map((a) => String(a?.answer ?? ""));
export const answeredAny = (answers) => (answers || []).some((a) => String(a || "").trim());
// `answers`: his, by place; `onChange(i, value)`: given only while the card waits. `said`: his answer is his own line in the chat (typed in the
// box, or the card's press, which is that line) - the card marks each question answered and never draws his words a second time (walk 28 Q1)
// `pics`: the card's one attachments (promptImages): his own-words box is the shared prompt box, his files go with his answers
export const askFields = (p, answers = [], onChange = null, said = false, pics = null) => asksOf(p).map((q, i) => ({ key: `ask-${i}`, type: "ask", label: q.question, choices: q.choices, other: q.other, file: q.file,
  value: String(answers[i] ?? ""), editable: !!onChange, ...(said ? { said: true } : {}), ...(onChange ? { onChange: (v) => onChange(i, v), pics } : {}) }));
// ...a questions card answered by his line in the chat (proposals.by_line marks its receipt)
export const byLine = (receipt) => !!receipt?.result?.by_line;
export const picksAnswer = (p) => { const qs = asksOf(p); return qs.length > 0 && qs.every((q) => q.choices.length > 0 || !!q.other); };
// ...AND HIS CLICK ON A CHOICE IS THE PRESS (the owner, 2026-12-04: "Click on multiple choice options should be considered press"): on a card the
// picks answer, the click that leaves no question unanswered - none waiting on his own words - sends them all, once. Send is drawn only where he
// has to TYPE: its own-words choice picked, its box open (`typed`); a question with no choices has none (the box answers it). ONE rule, both cards
export const pickSends = (p, answers = []) => picksAnswer(p) && asksOf(p).every((q, i) => String(answers[i] ?? "").trim() && !isOther(q, answers[i]));
export const typed = (p, answers = []) => picksAnswer(p) && asksOf(p).some((q, i) => isOther(q, answers[i]));
// ...his click, on either card: `pick(p, answers, i, v, send)` records it and returns his answers; the click that answers the card calls
// `send(answers)`, once - a second click after it went does nothing; `again()` after a send that failed lets his next click press it again
export const picker = () => { let went = false;
  return { pick: (p, answers, i, v, send) => { const n = Object.assign([...(answers || [])], { [i]: v });
    if (!went && pickSends(p, n)) { went = true; send(n); } return n; }, again: () => { went = false; } }; };
// ...its head by its count (walk 35: one question stood under "The agent has a few questions"), unless the agent named the card
export const asksTitle = (p) => String(p?.title || "").trim() || (asksOf(p).length === 1 ? "The agent has a question" : "The agent has a few questions");
export const asksLine = (p) => { const n = asksOf(p).length, s = n === 1 ? "" : "s";
  // ...where any is answered in the box, each such question says so under it (Artifact Ask): the lead says only what the questions do not
  return picksAnswer(p) ? `${n} question${s} · ${n === 1 ? "your pick goes to the agent" : "your picks go to the agent together"}`
    : asksOf(p).some((q) => q.choices.length) ? `${n} question${s} · pick a choice or answer in the box below` : `${n} question${s}`; };   // ...each says under it that the box answers it: said twice, the lead read as noise (the design judge, 2026-12-11)
// the answers as the press sends them: one per question, trimmed, "" where he left one empty
export const answersFor = (p, answers = []) => asksOf(p).map((q, i) => (isOther(q, answers[i]) && !otherWords(q, answers[i]).trim() ? "" : String(answers[i] ?? "").trim()));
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
const PICKS = new Map();
export const heldPick = (rid, v) => { if (String(v || "").trim()) PICKS.set(rid, v); else PICKS.delete(rid); };
export const withPicks = (qs, line) => {
  const open = (qs || []).filter((q) => q.open);
  if (!open.some((q) => PICKS.has(q.request_id))) return line;
  const a = open.map((q) => PICKS.get(q.request_id) ?? line);
  for (const q of open) PICKS.delete(q.request_id);
  return answerLine(open, a);
};
