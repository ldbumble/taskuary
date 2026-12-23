import { asUtc, clock, dayLabel } from "./dates.js";
import { plural, span } from "./timeWords.js";
// When the Timeline asks the sync status again by itself: never, at rest. A sync that starts or ends says so on the socket
// (store.set_setting('ingest_status') pushes ingest-status, and the observer reads at once), and a socket that was down says hello as it
// comes back (live.js) - the idle page's own look every 30 s was 2 reads a minute for nothing (the owner, 2026-12-09: "if code is running
// for no reason it should be fixed"). A running sync is still followed closely: one that died with the app is healed by its read.
export const syncStatusDelay = ({ running = false } = {}) => (running ? 2000 : null);

// A refused press remains visible until a later full fetch. The first status only establishes a baseline.
export function afterFetch(previous, finishedAt) {
  const at = finishedAt || 0;
  if (previous.at === undefined) return { ...previous, at };
  return at > previous.at ? { at, syncErr: "" } : previous;
}

// One face for the sync clock, so the Timeline's caption and the pipe's chip can never disagree
// about when the mail was last read. `lastAt` is a real Date (built from the SERVER's clock, not
// from parsing a UTC string as local time - that read "in 3h" on an east-coast box).
export const syncPhaseLabel = phase => ({ fetching: 'Reading sources', triaging: 'Organizing',
  checking: 'Checking updates', running_reports: 'Running reports' }[phase] || 'Syncing');

export const syncFace = ({ busy = false, what = "", every = 10, lastAt = null, nextIn = null, terse = false, checked = false, started = false } = {}) => {
  if (busy) return what && !terse ? what : "syncing…";
  if (!every) return terse ? "sync off" : "background sync off";
  const at = lastAt ? clock(lastAt) : "—";
  const verb = started ? 'check started' : checked ? 'checked' : 'synced';
  // terse is the narrowed sidebar's one line (2026-09-29): the whole time must fit, so a started check says just that. A source
  // that could not be read rode it in red (2026-10-22) until the owner moved it to the bell (2026-10-23): a clock, never an error
  // ...and a check started but not yet heard back from says nothing at rest: "started 7:50 PM" named no thing that started (audit, 2026-11-05)
  if (terse) return started ? "" : `${verb} ${at}`;
  const nxt = nextIn == null ? "" : nextIn <= 0 ? " · next sync due now" : ` · next in ${Math.floor(nextIn / 60)}:${String(nextIn % 60).padStart(2, "0")}`;
  return `${verb} ${at}${nxt}`;
};

// WHAT A SYNC IS BRINGING IN, from the server's own numbers (the owner, 2026-11-10: "we need the app to say how far back it's going and
// next to the word sync show brin[g]ing in emails count"): `back` = the hours a connection read for the first time reaches back,
// `landed` = how many came in so far (server._reading). A first read says how far back it goes; any sync its count once it has one;
// and the count it ended on stays a moment after (`brought`). '' = nothing of its own to say, and the clock's words stand.
const lastOf = (h) => span(h * 60, true).replace(/^1 /, "");      // "the last 3 days", "the last day"
// HOW FAR BACK A NEW CONNECTION'S FIRST SYNC GOES, its card's own choice (the owner, 2026-11-10: "first sync should be 3 days.. or you can
// make drop down"): these, and the window the server says it will use now (`ReadsBack`, channels.first_read_hours) where that is another
export const FIRST_DAYS = [1, 3, 7, 14, 30];
export const backChoices = (now = 0) => [...new Set([...FIRST_DAYS, Number(now) || 0])].filter((d) => d > 0).sort((a, b) => a - b).map((d) => [d, span(d * 1440, true)]);
// A CARD'S SYNC NOW SAYS WHAT IT PULLS AND WHAT IT GOT (the owner, 2026-11-20: "the Sync now button in connector ... doesn't show what it
// syncs, how far back, how many messages"). Before the press: from where - `what`, its chats or its mailboxes - and how far back: the first
// read's window (`readsBack` days, ReadsBack), else since its last check. After it: the card's last read (`LastRead`, channels.read_line).
const when = (s) => { const d = dayLabel(s), t = clock(asUtc(s)); return d && d !== "Today" ? `${d.replace(/,.*$/, "")} ${t}` : t; };
export const syncAsk = ({ what = "", readsBack = 0, lastAt = "" } = {}) =>
  `Pulls in new messages from ${what || "this connection"} - ${readsBack ? `going back ${span(readsBack * 1440, true)} the first time`
    : lastAt ? `everything since its last check, ${when(lastAt)}` : "everything waiting for it"}.`;
export const readSaid = (r, noun = "chat") => !r?.n ? "" : [plural(r.n, "message"), r.chats ? `from ${plural(r.chats, noun)}` : "",
  r.hours ? `in the last ${lastOf(r.hours)}` : r.since ? `since ${when(r.since)}` : ""].filter(Boolean).join(" ")
  + ` - ${r.tasks ? plural(r.tasks, "new task") : "no new task from them yet"}`;
export const broughtLine = (n, hours) => (hours ? `brought in ${n} from the last ${lastOf(hours)}` : n ? `brought in ${n}` : "");
export const syncLine = ({ busy = false, phase = "", what = "", landed = 0, back = 0, brought = null } = {}) => {
  if (!busy) return brought ? broughtLine(brought.n || 0, brought.hours || 0) : "";
  if (phase && phase !== "fetching") return landed ? [`brought in ${landed}`, what.replace(/^syncing( · )?/, "")].filter(Boolean).join(" · ") : "";
  return back ? `going back ${span(back * 60, true)}${landed ? ` · bringing in ${landed}…` : "…"}` : landed ? `bringing in ${landed}…` : "";
};

// The rail has room for one short status. Keep the full explanation in its tooltip.
export function syncRowStatus({ feedErr, syncErr, syncUnknown,
  busy, phase, what, landed, back, brought, every, lastAt, started }) {
  const error = feedErr ? "Feed error · Retry" : syncErr ? "Sync failed"
    : syncUnknown ? "Status unknown" : "";
  // The AI failing to sort is said by the notifications at the top right, never here (problems.thinking).
  if (error) {
    const detail = [feedErr, syncErr, syncUnknown && "Sync status unavailable — rechecking"]
      .filter(Boolean).join(" · ");
    return { label: error, detail, error: true };
  }
  const clock = syncFace({ every, lastAt, started, checked: true, terse: true });
  if (busy) {
    const progress = syncLine({ busy, phase, what, landed, back });
    const label = landed ? syncLine({ busy, landed, phase })
      : back && progress ? `Last ${span(back * 60, true)}`
      : phase ? syncPhaseLabel(phase) : what === "check finished" ? "Check finished" : clock;
    return { label, detail: progress || what || "" };
  }
  if (brought?.n) return { label: broughtLine(brought.n), detail: syncLine({ brought }) };
  return { label: clock, detail: "" };
}
