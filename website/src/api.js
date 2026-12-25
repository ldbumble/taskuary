// One axios instance for the whole UI; the local server
// needs no auth (localhost) - if [server].token is set, put it in localStorage.
import axios from "axios";
import demoApi, { DEMO } from "./demoApi.js";
import { keepDetail } from "./apiError.js";
import { staleToken, UNLINKED_EVENT } from "./unlinked.js";
import { record, recordAction } from "./lastError.js";
import { answered, asked, isWrite, movesSync, noteWrite, noteSetup } from "./wrote.js";
import { TAB, sawRead } from "./liveSeq.js";
import { FYI_HEADER, fyiBatch } from "./fyiBatch.js";
import { letGo, takeAhead, takeEarly } from "./readAhead.js";
const api = axios.create({ baseURL: "" });
// A READ ALREADY ASKED FOR IS THE ANSWER (readAhead.js): a page's first load finds it here, before its first paint. One that failed is
// asked again, and a write lets every one of them go - as it is sent, and again once it has landed (wrote, below)
const send = axios.getAdapter(api.defaults.adapter);
api.defaults.adapter = (c) => {
  if (isWrite(c)) letGo();
  const p = c.method === "get" && !c.responseType ? takeAhead(axios.getUri(c)) : null;
  return p ? p.catch(() => send(c)) : send(c);
};
api.ahead = (url) => api.get(url, { adapter: send, timeout: 10000 });
api.interceptors.request.use((c) => {
  const t = localStorage.getItem("taskuary_token");
  if (t) c.headers["X-Taskuary-Token"] = t;
  c.headers["X-Taskuary-Tab"] = TAB;    // the wake-ups this page's own writes cause say so (liveSeq.js)
  c.headers[FYI_HEADER] = String(fyiBatch());   // how many fyi this screen reads together (fyiBatch.js)
  recordAction(c.method, c.url);         // the shape of each write, for "Report this bug" (lastError.js)
  asked(); return c;
});
// A string to render, and the structure to act on, both kept - see apiError.js for why one
// without the other put a red banner over a refusal the app already knew how to absorb.
// A write to what the sync caption shows, answered or refused, asks its status again (wrote.movesSync).
const wrote = c => { if (isWrite(c)) letGo(); if (movesSync(c)) noteWrite(); };
api.interceptors.response.use((r) => { sawRead(r); answered(); wrote(r.config); noteSetup(r.config); return r; }, (e) => {
  answered(); wrote(e?.config);
  const stale = staleToken(e, localStorage);
  if (stale === "renewed") { if (!window.__tqRenewing) { window.__tqRenewing = true; window.location.reload(); } }
  else if (stale) window.dispatchEvent(new Event(UNLINKED_EVENT));
  record(e);
  return Promise.reject(keepDetail(e));
});
// ...index.html's own reads, begun before the socket was up: counted as this page's, with the stamps they were taken at (live.js)
if (typeof window !== "undefined") takeEarly(window, performance.timeOrigin, (p) => { asked(); p.then(sawRead, () => {}).then(answered); });
// taskuary.com/demo is this same bundle with no server behind it: every call is answered from
// a recording of a real --demo instance instead (demoApi.js). One swap, here, so no component
// has to know which it is talking to.
export default DEMO ? demoApi : api;
