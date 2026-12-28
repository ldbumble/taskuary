// ONE LINE OF HIS TO A TASK'S AGENT, from whichever screen he gives it (general.take_line): named here, so the page and the server hold one line by one
// name. `target`: the one question these words answer (workerstate.ask_id) - the server knows by which road that agent hears its answer, and refuses
// (409) words for one that no longer waits, with nothing opened or sent
import api from "./api.js";
export const lineName = () => `l${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
export const sayLine = (tid, { text, files = [], id = lineName(), target = null, ...more }) =>
  api.post(`/api/tasks/${tid}/assistant/messages`, { text, attachments: files, line_id: id, ...(target ? { target } : {}), ...more }, { timeout: 0 }).then((r) => r.data);
// -> whether it was taken as the answer: words that are none of a request's buttons are his next line (workerstate.LINE), and the request stays lit
export const answerAgent = async (tid, target, text) => (await sayLine(tid, { text, target }))?.state !== "line";
