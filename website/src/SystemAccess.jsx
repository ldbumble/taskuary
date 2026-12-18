import React, { useEffect, useState } from "react";
import { Button } from "@mui/material";
import api from "./api";
import { onLive } from "./live.js";
import { proposalFrom } from "./reviewProposal.js";
import { disclosure, folderLine, GRANT_SAID } from "./systemAccess.js";
export { disclosure };

export function SystemScope({ scope, bulk = false }) {
  if (!scope.once) return null;
  return <div data-tq-system-scope="" style={{ fontSize: 13, lineHeight: 1.55, marginBlock: 8, overflowWrap: "anywhere" }}>
    {scope.all.map(s => <div key={s.scope}><strong>{s.system} · {s.account}</strong> · {s.transport}
      {bulk && " · Rows " + s.rows.join(", ")}{s.existing && " · Already approved"}</div>)}
    {!bulk && Object.entries(scope.shown).map(([rid, p]) => <div key={rid}>{folderLine(p)}</div>)}
    {scope.label && <div data-tq-system-grant="">{GRANT_SAID}</div>}
    {bulk && <div>Rows run in order. A failed row won’t stop the next one.</div>}
  </div>;
}

export function AccessHistory({ rows }) {
  const tid = rows[0]?.TaskId;
  const ids = rows.map(r => String(r.ReviewId));
  const enabled = !!tid && rows.some(r => proposalFrom(r)?.system_offer && r.Status !== "pending");
  const [data, set] = useState(null), [error, setError] = useState("");
  const [refresh, reload] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let gone = false, timer;
    async function read() {
      try {
        const res = await api.get("/api/reviews/systems/" + tid);
        if (gone) return;
        set(res.data);
        if (res.data.runs?.some(r => ["queued","running"].includes(r.state))) timer = setTimeout(read, 1500);
      } catch { if (!gone) setError("Could not load system access."); }
    }
    read();
    const off = onLive("task-changed", ev => {
      if (ev?.type === "hello" || Number(ev?.task_id) === Number(tid)) {
        clearTimeout(timer);
        timer = setTimeout(read, 250);
      }
    });
    return () => { gone = true; clearTimeout(timer); off?.(); };
  }, [enabled, tid, refresh]);
  if (!enabled) return null;
  const send = async path => {
    try { await api.post(path); setError(""); reload(n => n + 1); }
    catch { setError("Could not confirm the change. Check access before continuing."); }
  };
  const grants = data?.grants?.filter(g => ids.includes(String(g.review))) || [];
  const attempts = new Set(data?.runs?.filter(r => ids.includes(String(r.review))).map(r => r.attempt));
  return <div style={{ fontSize: 13, overflowWrap: "anywhere" }}>
    {error && <div role="alert">{error}</div>}
    {rows.map(r => r.AccessError && <div key={r.ReviewId} role="alert">{r.AccessError}</div>)}
    {grants.map(g => <div key={g.id} data-tq-access="">
      <strong>{g.system} · {g.account}</strong> approved for this task
      <Button size="small" onClick={() => send("/api/reviews/systems/" + tid + "/" + g.id + "/end")}>End access</Button>
    </div>)}
    {[...attempts].map(id => {
      const run = data.runs.filter(r => r.attempt === id);
      const live = run.some(r => ["queued","running"].includes(r.state));
      return <div key={id}>
        {live && <Button size="small" onClick={() => send("/api/reviews/activity/" + run[0].batch + "/" + id + "/stop")}>Stop run</Button>}
        <details><summary>{run.length} automatic command{run.length > 1 ? "s" : ""} · {live ? "Running" : run.map(r => r.state).join(" · ")}</summary>
          {run.map((r,i) => <div key={i}><code>{r.command}</code> · {r.state}
            {r.exit != null && " · exit " + r.exit}{r.secs != null && " · " + r.secs + " s"}
            {r.output && <pre style={{ whiteSpace: "pre-wrap", maxHeight: 200, overflow: "auto" }}>{r.output}</pre>}</div>)}
        </details>
      </div>;
    })}
  </div>;
}
