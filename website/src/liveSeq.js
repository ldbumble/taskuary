// WHICH WRITES A READ HAS SEEN, AND WHOSE THEY WERE (the load-once pass, 2026-10-27; server: live.seq / live.TAB). Every wake-up about a
// durable write carries `seq`, stamped once the write committed, and every answer says the newest stamp there was as its read began
// (X-Taskuary-Seq; a rail's own `live_seq`). A read stamped at least an event's seq began after that write committed and holds it, so
// the page need not read again for it - the rail reloaded 1.5 s after every press, its own answer already in hand. A wake-up with no
// stamp is never covered: the safe error is one read too many, never one too few.
// `by`: the tab whose request made the write. This page names itself on every request (api.js), so it knows the bursts that are only
// its own presses - whose answers it draws itself - from everything else (a new arrival), which it reads at once.
export const TAB = `t${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36)}`;
export const mine = (ev) => !!ev?.by && ev.by === TAB;
export const stampOf = (ev) => (Number.isFinite(ev?.seq) ? ev.seq : null);
// the stamp an answer was read at (axios lower-cases headers), or null
export const seqOf = (res) => { const v = res?.headers?.["x-taskuary-seq"]; return v != null && v !== "" && Number.isFinite(+v) ? +v : null; };
// `seen`: the newest stamp a read the page holds was taken at; `meta.seq`: the newest write of the burst (null: one was unstamped)
export const covers = (seen, meta) => meta?.seq != null && seen != null && seen >= meta.seq;
// what an answer's own writes were stamped (server live.wrote), as a wake-up's meta: null where it does not say, which is never covered
export const wroteBy = (answer) => ({ seq: Number.isFinite(answer?.wrote) ? answer.wrote : null });
// THE OLDEST READ THIS PAGE HOLDS: the lowest stamp any answer came with (api.js) - and the rail's that index.html asked before the bundle
// ran (`__tqSeq`: null until it answers, which covers nothing). A socket whose first hello is stamped no later was up before every one of
// them began: what was written since came by push, and nothing is read again for it (live.js)
let low = Infinity;
export const sawRead = (res) => { const s = seqOf(res); if (s != null) low = Math.min(low, s); };
export const oldestRead = (w = globalThis) => ("__tqSeq" in w ? (w.__tqSeq == null ? null : Math.min(low, w.__tqSeq)) : low);
export const __testOldest = (v) => { low = v; };
