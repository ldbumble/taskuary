// A JOB OUT TO ANOTHER TASKUARY, AND ONE IN (the owner, 2026-12-21: "I theoretically can pass this on, export it, send it to another ...
// same with the skills"). Out: what the pack WILL hold is listed first - its pages, anything withheld and why, the skills to send with
// it - and his press downloads one zip, which also opens as a folder in Obsidian. In: the server reads the zip and shows every page as
// new, the same as his, or differing from his; saved only by his press on exactly that (taskuary/hubpack.py: `shown` is its hash). A page
// he has is kept unless he ticks theirs; nothing comes in verified; its skills come in switched off.
import React, { useEffect, useRef, useState } from "react";
import { Box, Button, Checkbox, Dialog, DialogContent, DialogTitle, Typography } from "@mui/material";
import { ButtonBar } from "./ButtonBar.jsx";
import api from "./api.js";
import { DIM, FAINT, INK, mono } from "./theme.jsx";
import { plural } from "./timeWords.js";

const failure = (e) => e?.response?.data?.detail || e?.message || "That did not work.";
const dataOf = (f) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result || "")); r.onerror = () => no(r.error); r.readAsDataURL(f); });
const Line = ({ on, onChange, children, note, disabled }) => (
  <Box component="label" sx={{ display: "flex", alignItems: "center", gap: 0.5, cursor: disabled ? "default" : "pointer", minWidth: 0 }}>
    <Checkbox size="small" checked={!!on} disabled={disabled} onChange={(e) => onChange?.(e.target.checked)} sx={{ p: 0.4 }} />
    <Typography sx={{ fontSize: 12.5, color: INK, minWidth: 0 }} noWrap>{children}</Typography>
    {note && <Typography sx={{ fontSize: 11.5, color: FAINT, flexShrink: 0 }}>{note}</Typography>}
  </Box>
);
const Head = ({ children }) => <Typography sx={{ fontSize: 12, fontWeight: 600, color: DIM, mt: 1.5, mb: 0.5 }}>{children}</Typography>;
const STATE = { new: "new", same: "the same as yours", differs: "differs from yours", "removed here": "you removed it - left out" };

export default function HubPack({ onDone }) {
  const [mode, setMode] = useState("");            // "" closed | "out" | "in"
  const [plan, setPlan] = useState(null), [skills, setSkills] = useState({});
  const [file, setFile] = useState(null), [seen, setSeen] = useState(null), [take, setTake] = useState({});
  const [busy, setBusy] = useState(false), [error, setError] = useState(""), [said, setSaid] = useState("");
  const pick = useRef(null);
  const close = () => { setMode(""); setPlan(null); setSeen(null); setFile(null); setTake({}); setError(""); };
  useEffect(() => {
    if (mode !== "out") return;
    api.get("/api/hub/pack", { params: { plan: true } }).then((r) => setPlan(r.data)).catch((e) => setError(failure(e)));
  }, [mode]);
  const download = async () => {
    setBusy(true); setError("");
    try {
      const names = Object.keys(skills).filter((k) => skills[k]);
      const r = await api.get("/api/hub/pack", { params: { skills: names.join(",") || undefined }, responseType: "blob" });
      const url = URL.createObjectURL(r.data), a = document.createElement("a");
      a.href = url; a.download = /filename="([^"]+)"/.exec(r.headers?.["content-disposition"] || "")?.[1] || "hub-pack.zip";
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      setSaid(`Downloaded ${plural(plan.pages.length, "page")}${names.length ? ` and ${plural(names.length, "skill")}` : ""}`); close();
    } catch (e) { setError(failure(e)); }
    setBusy(false);
  };
  const read = async (e) => {
    const f = e.target.files?.[0]; e.target.value = ""; setError("");
    if (!f) return;
    try {
      const sent = { name: f.name, data: await dataOf(f) };
      const { data } = await api.post("/api/hub/pack", { file: sent });
      setFile(sent); setSeen(data); setMode("in");
    } catch (err) { setError(failure(err)); setMode("in"); }
  };
  const save = async () => {
    setBusy(true); setError("");
    try {
      const { data } = await api.post("/api/hub/pack", { file, save: true, shown: seen.shown, take: Object.keys(take).filter((k) => take[k]) });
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
      <DialogTitle sx={{ pb: 0.5 }}>Export the Hub</DialogTitle>
      <DialogContent>
        {!plan ? <Typography sx={{ fontSize: 13, color: DIM }}>{error ? "" : "reading what it would hold…"}</Typography> : <>
          <Typography sx={{ fontSize: 13, color: DIM }}>
            {plural(plan.pages.length, "entry", "entries")} go in one zip, each a Markdown file under its topic. Mail, chats, your memory, task
            numbers and removed entries stay here. Once it is downloaded it is out of this app.
          </Typography>
          {!!plan.withheld.length && <>
            <Head>Left out: {plural(plan.withheld.length, "entry", "entries")} that read as holding a credential or a personal identifier</Head>
            {plan.withheld.map((w) => <Typography key={w.id} sx={{ fontSize: 12.5, color: INK }}>#{w.id} {w.title}</Typography>)}
          </>}
          {!!plan.skills.length && <>
            <Head>Skills to send with it</Head>
            <Box sx={{ maxHeight: "34vh", overflowY: "auto" }}>
              {plan.skills.map((s) => <Line key={s.slug} on={skills[s.slug]} onChange={(v) => setSkills((m) => ({ ...m, [s.slug]: v }))}>{s.slug}</Line>)}
            </Box>
          </>}
        </>}
        {Err}
      </DialogContent>
      <ButtonBar>
        <Button variant="contained" data-tq-hub-pack-download="" disabled={busy || !plan || !plan.pages.length} onClick={download}>{busy ? "Packing…" : "Download the pack"}</Button>
        <Button onClick={close} disabled={busy}>Cancel</Button>
      </ButtonBar>
    </Dialog>
    <Dialog open={mode === "in"} onClose={busy ? undefined : close} fullWidth maxWidth="sm" data-tq-view="hub_pack_in" data-tq-view-label="Import a Hub pack">
      <DialogTitle sx={{ pb: 0.5 }}>Import a Hub pack</DialogTitle>
      <DialogContent>
        {seen && <>
          <Typography sx={{ fontSize: 13, color: DIM }}>
            Nothing is saved until you press Import. What comes in reads as observed, not verified, and gives an agent no permission.
          </Typography>
          <Head>{plural(seen.pages.length, "entry", "entries")}</Head>
          <Box sx={{ maxHeight: "34vh", overflowY: "auto" }}>
            {seen.pages.map((p) => p.state === "differs"
              ? <Line key={p.id} on={take[p.id]} onChange={(v) => setTake((m) => ({ ...m, [p.id]: v }))} note="differs from yours - tick to take theirs; yours is kept as the revision before">{p.title}</Line>
              : <Line key={p.id} on={p.state === "new"} disabled note={STATE[p.state]}>{p.title}</Line>)}
          </Box>
          {!!seen.skills.length && <>
            <Head>{plural(seen.skills.length, "skill")} - saved switched off, marked imported</Head>
            {seen.skills.map((s) => <Typography key={s.slug} sx={{ fontSize: 12.5, color: INK }}><span style={mono}>{s.slug}</span> · {s.description}</Typography>)}
          </>}
        </>}
        {Err}
      </DialogContent>
      <ButtonBar>
        <Button variant="contained" data-tq-hub-pack-save="" disabled={busy || !seen} onClick={save}>{busy ? "Importing…" : "Import"}</Button>
        <Button onClick={close} disabled={busy}>Cancel</Button>
      </ButtonBar>
    </Dialog>
  </>;
}
