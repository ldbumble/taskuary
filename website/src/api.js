// One axios instance for the whole UI; the local server
// needs no auth (localhost) - if [server].token is set, put it in localStorage.
import axios from "axios";
import demoApi, { DEMO } from "./demoApi.js";
import { keepDetail } from "./apiError.js";
import { staleToken, UNLINKED_EVENT } from "./unlinked.js";
import { record, recordAction } from "./lastError.js";
import { answered, asked, movesSync, noteWrite, noteSetup } from "./wrote.js";
import { TAB, sawRead } from "./liveSeq.js";
import { FYI_HEADER, fyiBatch } from "./fyiBatch.js";
import { PREFER, hear, isPress, pressed, working } from "./pressRoad.js";
const api = axios.create({ baseURL: "" });
api.interceptors.request.use((c) => {
  const t = localStorage.getItem("taskuary_token");
  if (t) c.headers["X-Taskuary-Token"] = t;
  c.headers["X-Taskuary-Tab"] = TAB;    // the wake-ups this page's own writes cause say so (liveSeq.js)
  c.headers[FYI_HEADER] = String(fyiBatch());   // how many fyi this screen reads together (fyiBatch.js)
  if (isPress(c)) { c.headers.Prefer = PREFER; hear(readPress); }   // a press never holds its request: its result comes by push (pressRoad.js)
  recordAction(c.method, c.url);         // the shape of each write, for "Report this bug" (lastError.js)
  asked(); return c;
});
// A string to render, and the structure to act on, both kept - see apiError.js for why one
// without the other put a red banner over a refusal the app already knew how to absorb.
// A write to what the sync caption shows, answered or refused, asks its status again (wrote.movesSync).
const wrote = c => { if (movesSync(c)) noteWrite(); };
const readPress = (id) => api.get(`/api/presses/${id}`, { validateStatus: () => true }).then((r) => ({ status: r.status, data: r.data }));
// ...a press answered "working" settles with what came of it, as the answer or the refusal its request would have been
// ...within the patience its caller gave it (`timeout`), counted from the press as it always was: past it the press is unanswered, not failed
const later = (r) => Promise.race([pressed(r.data.press), new Promise((_, no) => { if (r.config.timeout > 0) setTimeout(no, r.config.timeout); })]).then(({ status, data }) => {
  wrote(r.config); noteSetup(r.config);
  const res = { ...r, status, data };
  if (status < 400) return res;
  const e = new axios.AxiosError(`Request failed with status code ${status}`, status < 500 ? "ERR_BAD_REQUEST" : "ERR_BAD_RESPONSE", r.config, r.request, res);
  record(e);
  return Promise.reject(keepDetail(e));
}, () => Promise.reject(new axios.AxiosError(`timeout of ${r.config.timeout}ms exceeded`, "ECONNABORTED", r.config, r.request)));
api.interceptors.response.use((r) => { sawRead(r); answered(); wrote(r.config); noteSetup(r.config); return working(r) ? later(r) : r; }, (e) => {
  answered(); wrote(e?.config);
  const stale = staleToken(e, localStorage);
  if (stale === "renewed") { if (!window.__tqRenewing) { window.__tqRenewing = true; window.location.reload(); } }
  else if (stale) window.dispatchEvent(new Event(UNLINKED_EVENT));
  record(e);
  return Promise.reject(keepDetail(e));
});
// taskuary.com/demo is this same bundle with no server behind it: every call is answered from
// a recording of a real --demo instance instead (demoApi.js). One swap, here, so no component
// has to know which it is talking to.
export default DEMO ? demoApi : api;
