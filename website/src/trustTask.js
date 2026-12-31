// ONE TRUST PRESS (the owner's live app, 2026-12-03: Trust pressed again and again on a held task, and nothing reached the server). Four
// buttons said Trust - the row's move, the pills under Came from, the held chat's line, a kept arrival's line - on two roads (an operation
// and the task's own route) with three busy states. Every one of them is this call now: the task's own route (server.task_trust), which
// records the trust, lifts the hold and starts the agent on what was held. `scope` "org": everyone at the sender's organisation.
import api from "./api.js";
import { pressStarts } from "./trustStart.js";

// `data-tq-trust-press` on a button: a press that acts on the task as it stands on the server, whatever copy the page drew it from - so a
// kept copy never holds it back (TaskPage holdKept): one that no longer names who wrote is refused by the server (`seen`)
export const TRUST_PRESS = { "data-tq-trust-press": "" };

// ...and the turn it starts stands under it from the press (trustStart.js) - let go where its answer says nothing started, or it failed
// ...`seen`: the messages the pressed Trust was drawn for (senders.unvouched) - others there by now, and the server trusts nobody and says so
// ...and one that cannot name them is refused here: sent without, it trusted whoever was there by then
export const trustTask = (tid, scope = "", seen = "", also = null) => seen
  ? pressStarts(tid, () => api.post(`/api/tasks/${Number(tid)}/trust`, null, { params: { ...(scope ? { scope } : {}), seen, ...(also ? { also: also.map((x) => x.tid).join(",") } : {}) } }).then((r) => r.data))
  : Promise.reject(new Error("Nobody was trusted - this page is out of date. Reload it and press again."));
