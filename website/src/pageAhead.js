// THE READS EACH PAGE OPENS ON, asked for as the pointer (or the keyboard) reaches what opens it - so they are here by the press (readAhead.js)
import api from "./api";
import { DEMO } from "./demoApi.js";
import { readAhead } from "./readAhead.js";

// ...in the words the page itself asks in: test/readAhead.test.mjs holds each to its view's own source
export const PAGE_READS = {
  new: ["/api/desktop", "/api/send-targets"],
  reports: ["/api/sources", "/api/report-types", "/api/connectors", "/api/reports/last-runs"],
  connections: ["/api/connectors", "/api/sources", "/api/report-types", "/api/cli/connections"],
  hub: ["/api/hub?sort=new&status=live&limit=200", "/api/hub/about"],
  about: ["/api/whoami", "/api/about/workstreams"],
  board: ["/api/tasks?active=1"],
  settings: ["/api/settings", "/api/ai/defaults"],
  "settings-card": ["/api/policies", "/api/settings", "/api/brains", "/api/mailboxes", "/api/connectors"],
};
export const pageAhead = (page) => { if (!DEMO) readAhead(PAGE_READS[page] || [], api.ahead); };

const pageOf = (el) => { const b = el?.closest?.("[data-tq-nav], [data-tq-ahead]"); return b?.getAttribute("aria-selected") !== "true" && (b?.dataset.tqAhead || b?.dataset.tqNav); };   // ...not the page already open
export const installPageAhead = (doc = document) => {
  const on = (e) => pageAhead(pageOf(e.target));
  for (const type of ["pointerover", "pointerdown", "focusin"]) doc.addEventListener(type, on, { passive: true });
};
