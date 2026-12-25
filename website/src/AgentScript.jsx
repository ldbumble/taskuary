// A TASK'S AGENT SCRIPT, TO SEND BY HAND (the owner, 2026-12-24: "report a problem should be able to choose task then copy script with private
// stuff taken out"): he picks the task, reads what its agent did as the server scrubbed it (bugreport.script), and copies it. Nothing is sent.
import React, { useEffect, useState } from "react";
import { Autocomplete, Box, Button, TextField, Typography } from "@mui/material";
import api from "./api";
import { copyText } from "./CopyCorner.jsx";
import { DIM } from "./theme.jsx";
import { ButtonBar } from "./ButtonBar.jsx";
import { openReplay } from "./replayOpen.js";

const said = (e, or) => (typeof e?.response?.data?.detail === "string" ? e.response.data.detail : or);

export default function AgentScript() {
  const [q, setQ] = useState(""), [found, setFound] = useState(null), [task, setTask] = useState(null), [text, setText] = useState(""), [note, setNote] = useState("");
  useEffect(() => {
    let live = true;
    const t = setTimeout(() => api.get("/api/tasks", { params: q.trim() ? { q } : {} })
      .then(({ data }) => { if (live) setFound((data.data || []).slice(0, 50)); }).catch(() => { if (live) setFound([]); }), q.trim() ? 200 : 0);
    return () => { live = false; clearTimeout(t); };
  }, [q]);
  useEffect(() => {
    setText(""); setNote(task ? "Preparing the script…" : "");
    if (!task) return undefined;
    let live = true;
    api.get("/api/bug-report/script", { params: { task: task.TaskId } }).then(({ data }) => { if (live) { setText(data.text || ""); setNote(""); } })
      .catch((e) => { if (live) setNote(said(e, "The script could not be read. Choose the task again.")); });
    return () => { live = false; };
  }, [task]);
  const copy = () => copyText(text).then(() => setNote("Copied."), () => setNote("The clipboard refused it - select the text and copy it yourself."));
  return <Box data-tq-agent-script="" sx={{ mt: 2.5 }}>
    <Typography sx={{ fontSize: 13.5, fontWeight: 600, mb: 0.5 }}>Agent script</Typography>
    <Typography sx={{ color: DIM, fontSize: 13, mb: 1 }}>Everything the agent did on one task, to copy and send yourself. It is not added to the report.</Typography>
    <Autocomplete size="small" options={found || []} loading={!found} value={task} onChange={(_e, v) => setTask(v)} filterOptions={(x) => x}
      onInputChange={(_e, v, why) => { if (why !== "reset") setQ(v); }} getOptionLabel={(o) => `${o.ref} ${o.Title || ""}`}
      isOptionEqualToValue={(a, b) => a.TaskId === b.TaskId} noOptionsText="No task like that."
      renderOption={(props, o) => <li {...props} key={o.TaskId} style={{ fontSize: 13 }}>{o.ref} {o.Title}</li>}
      renderInput={(params) => <TextField {...params} label="Choose a task" />} />
    {text && <>
      <textarea readOnly rows={9} value={text} aria-label="Agent script" style={{ width: "100%", boxSizing: "border-box", marginTop: 10, padding: 8, resize: "vertical",
        font: "12px ui-monospace, Consolas, monospace", color: "inherit", background: "transparent", border: "1px solid var(--tq-line, #8884)", borderRadius: 4 }} />
      <Typography sx={{ color: DIM, fontSize: 12.5, my: 0.75 }}>
        Passwords, mail, and the names and addresses Taskuary knows are taken out. A name only the agent came across can still be in it, so read it before you send it.</Typography>
      <ButtonBar sx={{ px: 0, pb: 0 }}><Button onClick={copy}>Copy script</Button><Button onClick={() => openReplay(task.TaskId)}>Play it back</Button></ButtonBar>
    </>}
    {note && <Typography role="status" sx={{ color: DIM, fontSize: 12.5, mt: 0.75 }}>{note}</Typography>}
  </Box>;
}
