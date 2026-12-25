// A JOB OUT TO ANOTHER TASKUARY, AND ONE IN (the owner, 2026-12-21: "I theoretically can pass this on, export it, send it to another ...
// same with the skills"). Out: what the pack WILL hold is listed first - its pages, anything withheld and why, the skills to send with
// it - and his press downloads one zip, which also opens as a folder in Obsidian. In: the server reads the zip and shows every page as
// new, the same as his, or differing from his; saved only by his press on exactly that (taskuary/hubpack.py: `shown` is its hash). A page
// he has is kept unless he ticks theirs; nothing comes in verified; its skills come in switched off.
import React, { useEffect, useRef, useState } from "react";
import { Box, Button, Checkbox, Dialog, DialogContent, DialogTitle, MenuItem, Select, Typography } from "@mui/material";
import { ButtonBar } from "./ButtonBar.jsx";
import api from "./api.js";
import { DIM, FAINT, INK, mono } from "./theme.jsx";
import { plural } from "./timeWords.js";

const failure = (e) => e?.response?.data?.detail || e?.message || "That did not work.";
const dataOf = (f) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result || "")); r.onerror = () => no(r.error); r.readAsDataURL(f); });
const Line = ({ on, onChange, children, note, disabled }) => (
  <Box component="label" sx={{ display: "flex", alignItems: "center", gap: 0.5, cursor: disabled ? "default" : "pointer", minWidth: 0 }}>
    <Checkbox size="small" checked={!!on} disabled={disabled} onChange={(e) => onChange?.(e.target.checked)} sx={{ p: 0.4, ml: "-3px" }} />
    <Typography sx={{ fontSize: 12.5, color: INK, minWidth: 0 }} noWrap>{children}</Typography>
    {note && <Typography sx={{ fontSize: 11.5, color: FAINT, flexShrink: 0 }}>{note}</Typography>}
  </Box>
);
// ...its text folded under it, on the words' own edge and smaller than them: it stood at the box's edge, larger than the entry it belongs to (2026-12-25)
const LOOK = { "& details": { ml: "23px", mb: 0.5, fontSize: 12, color: DIM }, "& summary": { width: "fit-content", cursor: "pointer", color: "var(--tq-link, #41525f)" },
  "& pre": { ...mono, fontSize: 11.5, lineHeight: 1.5, m: 0, mt: 0.5, mb: 1, p: 1, borderRadius: "8px", bgcolor: "var(--tq-inset, #f1ede5)", color: INK } };
const Head = ({ children }) => <Typography sx={{ fontSize: 12, fontWeight: 600, color: DIM, mt: 1.5, mb: 0.5 }}>{children}</Typography>;
const STATE = { new: "new", same: "the same as yours", differs: "differs from yours", "removed here": "you removed it - left out" };

export default function HubPack({ onDone }) {
  const [mode, setMode] = useState("");            // "" closed | "out" | "in"
  const [plan, setPlan] = useState(null), [skills, setSkills] = useState({});
  const [pages, setPages] = useState({}), [scope, setScope] = useState("");
  const selected = (plan?.pages || []).filter((p) => pages[p.id] && p.workstream === scope);
  const [file, setFile] = useState(null), [seen, setSeen] = useState(null), [take, setTake] = useState({});
  const [busy, setBusy] = useState(false), [error, setError] = useState(""), [said, setSaid] = useState("");
  const pick = useRef(null);
  const close = () => { setMode(""); setPlan(null); setPages({}); setSkills({}); setScope(""); setSeen(null); setFile(null); setTake({}); setError(""); };
  useEffect(() => {
    if (mode !== "out") return;
    api.get("/api/hub/pack", { params: { plan: true } }).then((r) => setPlan(r.data)).catch((e) => setError(failure(e)));
  }, [mode]);
  const download = async () => {
    setBusy(true); setError("");
    try {
      const names = Object.keys(skills).filter((k) => skills[k]);
      const r = await api.get("/api/hub/pack", { params: { ids: selected.map((p) => p.id).join(",") || "none", workstream: scope, skills: names.join(",") || undefined, reviewed: selected.map((p) => p.hash).join(",") }, responseType: "blob" });
      const url = URL.createObjectURL(r.data), a = document.createElement("a");
      a.href = url; a.download = /filename="([^"]+)"/.exec(r.headers?.["content-disposition"] || "")?.[1] || "hub-pack.zip";
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      setSaid(`Downloaded ${plural(selected.length, "page")}${names.length ? ` and ${plural(names.length, "skill")}` : ""}`); close();
    } catch (e) { setError(failure(e)); }
    setBusy(false);
  };
  const read = async (e) => {
    const f = e.target.files?.[0]; e.target.value = ""; setError("");
    if (!f) return;
    try {
      const sent = { name: f.name, data: await dataOf(f) };
      const { data } = await api.post("/api/hub/pack", { file: sent });
      setFile(sent); setScope(Object.keys(data.destinations || {}).length ? "__choose__" : ""); setSeen(data); setMode("in");
    } catch (err) { setError(failure(err)); setMode("in"); }
  };
  const save = async () => {
    setBusy(true); setError("");
    try {
      const { data } = await api.post("/api/hub/pack", { file, save: true, workstream: scope, shown: seen.shown, take: Object.keys(take).filter((k) => take[k]) });
      setSaid(`Imported: ${data.added} added, ${data.updated} replaced, ${data.kept} left as they were${data.skills.length ? `, ${plural(data.skills.length, "skill")} switched off until you turn them on` : ""}`);
      close(); onDone?.();
    } catch (e) { setError(failure(e)); }
    setBusy(false);
  };
  const Err = !!error && <Typography sx={{ fontSize: 12.5, fontWeight: 600, color: "var(--tq-danger, #6b2733)", mt: 1 }}>✗ {error}</Typography>;
  return <>
    <Button size="small" data-tq-hub-pack-out="" onClick={() => setMode("out")} sx={{ fontSize: 11.5, color: FAINT, minWidth: 0 }}
      title="the Hub and the skills you pick, as one zip for another Taskuary - it opens as a folder in Obsidian too">export</Button>
    <Button size="small" data-tq-hub-pack-in="" onClick={() => pick.current?.click()} sx={{ fontSize: 11.5, color: FAINT, minWidth: 0 }}
      title="a pack from another Taskuary - shown first, saved by your press">import</Button>
    <input ref={pick} type="file" hidden accept=".zip" onChange={read} />
    {said && <Typography variant="caption" data-tq-hub-pack-said="" sx={{ color: DIM, flexBasis: "100%" }}>{said}</Typography>}
    <Dialog open={mode === "out"} onClose={busy ? undefined : close} fullWidth maxWidth="sm" data-tq-view="hub_pack_out" data-tq-view-label="Export the Hub as a pack">
      <DialogTitle>Export the Hub</DialogTitle>
      <DialogContent>
        {!plan ? <Typography sx={{ fontSize: 13, color: DIM }}>{error ? "" : "reading what it would hold…"}</Typography> : <>
          <Typography sx={{ fontSize: 13, color: DIM }}>
            Choose the entries to share. Expand a preview to check the exact text, including comments and evidence.
          </Typography>
          <Head>Workstream</Head>
          <Select displayEmpty SelectDisplayProps={{ "aria-label": "Export workstream" }} value={scope} sx={{ fontSize: 12.5, maxWidth: "100%" }} onChange={(e) => { setScope(e.target.value); setPages({}); setSkills({}); }}>
            {[...new Set(["", ...plan.pages.map((p) => p.workstream), ...plan.skills.map((s) => s.workstream || "")])].map((w) => <MenuItem key={w} value={w}>{w || "Unassigned"}</MenuItem>)}
          </Select>
          <Head>{selected.length} entries selected</Head>
          <Box sx={{ maxHeight: "34vh", overflowY: "auto" }}>
            {plan.pages.filter((p) => p.workstream === scope).map((p) => <Box key={p.id} sx={LOOK}>
              <Line on={pages[p.id]} onChange={(v) => setPages((m) => ({ ...m, [p.id]: v }))} note={p.topic}>{p.title}</Line>
              <details><summary>Preview</summary><pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{p.preview}</pre></details>
            </Box>)}
          </Box>
          {!!plan.withheld.length && <>
            <Head>Left out: {plural(plan.withheld.length, "entry", "entries")}</Head>
            {plan.withheld.map((w) => <Typography key={w.id} data-tq-hub-pack-withheld={w.id} sx={{ fontSize: 12.5, color: INK }}>#{w.id} {w.title} <span style={{ color: FAINT }}>- {w.why}</span></Typography>)}
          </>}
          {!!plan.skills.length && <>
            <Head>Skills to send with it</Head>
            <Box sx={{ maxHeight: "34vh", overflowY: "auto" }}>
              {plan.skills.filter((s) => !s.workstream || s.workstream === scope).map((s) => <Line key={s.slug} on={skills[s.slug]} onChange={(v) => setSkills((m) => ({ ...m, [s.slug]: v }))}>{s.slug}</Line>)}
            </Box>
          </>}
        </>}
        {Err}
      </DialogContent>
      <ButtonBar>
        <Button variant="contained" data-tq-hub-pack-download="" disabled={busy || !plan || (!selected.length && !Object.values(skills).some(Boolean))} onClick={download}>{busy ? "Packing…" : "Download the pack"}</Button>
        <Button onClick={close} disabled={busy}>Cancel</Button>
      </ButtonBar>
    </Dialog>
    <Dialog open={mode === "in"} onClose={busy ? undefined : close} fullWidth maxWidth="sm" data-tq-view="hub_pack_in" data-tq-view-label="Import a Hub pack">
      <DialogTitle>Import a Hub pack</DialogTitle>
      <DialogContent>
        {seen && <>
          <Typography sx={{ fontSize: 13, color: DIM }}>
            Nothing is saved until you press Import. What comes in reads as observed, not verified, and gives an agent no permission.
          </Typography>
          <Head>Import into</Head>
          <Select displayEmpty SelectDisplayProps={{ "aria-label": "Import workstream" }} value={scope} sx={{ fontSize: 12.5, maxWidth: "100%" }} onChange={(e) => { setScope(e.target.value); setTake({}); }}>
            <MenuItem value="__choose__" disabled>Choose a workstream</MenuItem>
            <MenuItem value="">Unassigned (shared across workstreams)</MenuItem>
            {Object.entries(seen.destinations || {}).map(([id, name]) => <MenuItem key={id} value={id}>{name}</MenuItem>)}
          </Select>
          <Head>{plural(seen.pages.length, "entry", "entries")}</Head>
          <Box sx={{ maxHeight: "34vh", overflowY: "auto" }}>
            {seen.pages.map((p) => <Box key={p.id} sx={LOOK}>{p.state === "differs"
              ? <Line key={p.id} disabled={scope !== p.localScope} on={take[p.id]} onChange={(v) => setTake((m) => ({ ...m, [p.id]: v }))} note={scope !== p.localScope ? "Different workstream, keeping yours" : "Select to replace your version"}>{p.title}</Line>
              : <Line key={p.id} on={p.state === "new"} disabled note={STATE[p.state]}>{p.title}</Line>}
              <details><summary>Review text</summary>
                {p.state === "differs" && <><strong>Your version</strong><pre style={{whiteSpace: "pre-wrap"}}>{p.local}</pre></>}
                <strong>Incoming</strong><pre style={{whiteSpace: "pre-wrap"}}>{p.preview}</pre>
              </details></Box>)}
          </Box>
          {!!seen.skills.length && <>
            <Head>{plural(seen.skills.length, "skill")} - saved switched off, marked imported</Head>
            {seen.skills.map((s) => <Typography key={s.slug} sx={{ fontSize: 12.5, color: INK }}><span style={mono}>{s.slug}</span> · {s.existing ? "Already imported" : s.description}</Typography>)}
          </>}
        </>}
        {Err}
      </DialogContent>
      <ButtonBar>
        <Button variant="contained" data-tq-hub-pack-save="" disabled={busy || !seen || scope === "__choose__"} onClick={save}>{busy ? "Importing…" : "Import"}</Button>
        <Button onClick={close} disabled={busy}>Cancel</Button>
      </ButtonBar>
    </Dialog>
  </>;
}
