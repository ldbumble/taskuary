// A TASK'S AGENT SCRIPT, TO SEND BY HAND (the owner, 2026-12-24: "report a problem should be able to choose task then copy script with private
// stuff taken out"): he picks the task, reads what its agent did as the server scrubbed it (bugreport.script), and copies it. Nothing is sent.
import React, { useEffect, useState } from "react";
import { Autocomplete, Box, Button, Checkbox, FormControlLabel, TextField, Typography } from "@mui/material";
import api from "./api";
import { copyText } from "./CopyCorner.jsx";
import { DIM } from "./theme.jsx";
import { ButtonBar } from "./ButtonBar.jsx";
import { openReplay } from "./replayOpen.js";

const said = (e, or) => (typeof e?.response?.data?.detail === "string" ? e.response.data.detail : or);

export default function AgentScript({ disabled, onAnalysis, onScript }) {
  const [share, setShare] = useState(false);
  const [analysis, setAnalysis] = useState(null), [include, setInclude] = useState(false), [loading, setLoading] = useState(false);
  const generation = React.useRef(0);
  useEffect(() => () => { generation.current++; }, []);
  const choose = (_e, value) => {
    generation.current++;
    setShare(false); onScript("");
    setTask(value); setText(null); setAnalysis(null); setInclude(false); setLoading(false); onAnalysis("");
  };
  const analyze = async () => {
    const id = ++generation.current;
    setLoading(true); setNote("");
    try {
      const { data } = await api.post("/api/bug-report/analyze", null, { params: { task: task.TaskId } });
      if (generation.current !== id) return;
      setAnalysis(data.text || null); setNote(data.note || "");
    } catch { if (generation.current === id) setNote("Analysis unavailable. You can still report the problem."); }
    finally { if (generation.current === id) setLoading(false); }
  };
  const [q, setQ] = useState(""), [found, setFound] = useState(null), [task, setTask] = useState(null), [text, setText] = useState(null), [note, setNote] = useState("");
  useEffect(() => {
    let live = true;
    const t = setTimeout(() => api.get("/api/tasks", { params: q.trim() ? { q } : {} })
      .then(({ data }) => { if (live) setFound((data.data || []).slice(0, 50)); }).catch(() => { if (live) setFound([]); }), q.trim() ? 200 : 0);
    return () => { live = false; clearTimeout(t); };
  }, [q]);
  useEffect(() => {
    setText(null); setNote(task ? "Preparing the script…" : "");
    if (!task) return undefined;
    let live = true;
    api.get("/api/bug-report/script", { params: { task: task.TaskId } }).then(({ data }) => { if (live) { setText(data.text || ""); setNote(""); } })
      .catch((e) => { if (live) setNote(said(e, "The script could not be read. Choose the task again.")); });
    return () => { live = false; };
  }, [task]);
  const copy = () => copyText(text).then(() => setNote("Copied."), () => setNote("The clipboard refused it - select the text and copy it yourself."));
  return <Box data-tq-agent-script="" sx={{ mt: 2.5 }}>
    <Typography sx={{ fontSize: 13.5, fontWeight: 600, mb: 0.5 }}>Agent script</Typography>
    <Typography sx={{ color: DIM, fontSize: 13, mb: 1 }}>Inspect a task locally. Only the sections you check below are added to the report.</Typography>
    <Autocomplete disabled={disabled} size="small" options={found || []} loading={!found} value={task} onChange={choose} filterOptions={(x) => x}
      onInputChange={(_e, v, why) => { if (why !== "reset") setQ(v); }} getOptionLabel={(o) => `${o.ref} ${o.Title || ""}`}
      isOptionEqualToValue={(a, b) => a.TaskId === b.TaskId} noOptionsText="No task like that."
      renderOption={(props, o) => <li {...props} key={o.TaskId} style={{ fontSize: 13 }}>{o.ref} {o.Title}</li>}
      renderInput={(params) => <TextField {...params} label="Choose a task" />} />
    {task && text !== null && <>
      <Typography sx={{ color: DIM, fontSize: 13, my: 1 }}>Analysis sends event types, outcomes and error categories to your configured AI. Messages, commands and tool results stay out of that request.</Typography>
      {analysis === null && <Button variant="outlined" size="small" disabled={disabled || loading} onClick={analyze}>{loading ? "Analyzing…" : "Analyze with AI"}</Button>}
      {analysis !== null && <>
        <TextField fullWidth multiline minRows={4} maxRows={12} label="Agent analysis" disabled={disabled} value={analysis}
          onChange={(e) => { setAnalysis(e.target.value); if (include) onAnalysis(e.target.value); }} />
        <FormControlLabel label="Include this analysis in the report" control={<Checkbox checked={include} disabled={disabled}
          onChange={(e) => { setInclude(e.target.checked); onAnalysis(e.target.checked ? analysis : ""); }} />} />
      </>}
      <Typography sx={{ color: DIM, fontSize: 12.5, my: 1 }}>
        Review the script before sharing. Names, commands and error messages can still contain private details. Remove anything sensitive here. Edits only affect this copy.</Typography>
      <textarea disabled={disabled} rows={9} value={text} onChange={(e) => { setText(e.target.value); if (share) onScript(e.target.value); }}
        aria-label="Agent script" style={{ width: "100%", boxSizing: "border-box", padding: 8, resize: "vertical",
        font: "12px ui-monospace, Consolas, monospace", color: "inherit", background: "transparent", border: "1px solid var(--tq-line, #8884)", borderRadius: 4 }} />
      <FormControlLabel label="Include this script in the report" control={<Checkbox checked={share} disabled={disabled}
        onChange={(e) => { setShare(e.target.checked); onScript(e.target.checked ? text : ""); }} />} />
      <ButtonBar sx={{ px: 0, pb: 0 }}><Button disabled={!text.trim()} onClick={copy}>Copy script</Button><Button onClick={() => openReplay(task.TaskId)}>Play it back</Button></ButtonBar>
    </>}
    {note && <Typography role="status" sx={{ color: DIM, fontSize: 12.5, mt: 0.75 }}>{note}</Typography>}
  </Box>;
}
