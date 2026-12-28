// HIS ANSWER TO WHAT AN AGENT ASKS GOES THE ROAD ITS QUESTION CAME BY, wherever he gives it - the task's own chat or MetaChat (Codex's review,
// 2026-12-27: MetaChat had a road of its own, and after a restart its choice failed on "no live worker" where the chat's started the agent again).
import api from "./api.js";

// ...a chat agent's question, one kept after its agent came to rest and a coding agent's are answered by his next line (general.take_line); a
// request with buttons, or a worker's on another run, by the worker's own answer (workerstate.answer)
export const isLine = (q, { sid = "", coding = false } = {}) => !!q.resting || (!!sid && String(q.sid) === String(sid)) || (coding && q.kind !== "approval_needed");
export const sayLine = (tid, text, more = {}) => api.post(`/api/tasks/${tid}/assistant/messages`, { text, ...more }, { timeout: 0 });
// `target`: the one question these words answer - one that no longer waits refuses them (409), and nothing is opened or sent. -> whether it was
// taken as the answer: words that are none of a request's buttons are his next line (workerstate.LINE), and the request stays lit
export const answerAgent = async (tid, q, text, where, target) => {
  const at = target ? { target } : {};
  if (isLine(q, where)) { await sayLine(tid, text, at); return true; }
  const { data } = await api.post(`/api/tasks/${tid}/worker/answer`, { request_id: q.request_id, text, ...at });
  return data?.state !== "line";
};
