// ONE DOWNLOAD FOR EVERY FILE (the owner, 2026-12-01: "I love the ui on the export button on items or share ... very clean. We should do
// something like this on our export/download buttons"): one quiet button. A file the server can write as other kinds (fileSave.exportsOf)
// opens a small menu at it - each row its kind's tile and name, the file's own kind first ("original"); one that is only itself saves at
// the press and looks the same. A document can also go to Google Drive, on the Share road (sharing.gdrive), where /api/shares/ways says Drive is connected.
// `save` is the caller's useSave press, so what came of it (savedLine, the error) shows where that caller shows it. `files`: several, each
// saved as itself (Download all); neither `file` nor `files`: the press is `save()` itself (a skill's zip).
import React, { useState } from "react";
import { Button, IconButton, Menu, MenuItem } from "@mui/material";
import FileDownloadOutlinedIcon from "@mui/icons-material/FileDownloadOutlined";
import KeyboardArrowDownIcon from "@mui/icons-material/KeyboardArrowDown";
import api from "./api";
import { exportsOf, withQuery } from "./fileSave.js";
import { shareBody, sharedNote } from "./share.js";
import { ALERT_INK, ALERT_TINT, ASSISTANT, BRAND, DIM, FAINT, INK, PALETTE, mono } from "./theme.jsx";

const NEUTRAL = ["var(--tq-tint-neutral, #efece6)", DIM];
const TONE = { docx: [BRAND.tint, BRAND.ink], pptx: [BRAND.tint, BRAND.ink], drive: [BRAND.tint, BRAND.ink], pdf: [ALERT_TINT, ALERT_INK],
  xlsx: [ASSISTANT.tint, ASSISTANT.ink], xlsm: [ASSISTANT.tint, ASSISTANT.ink], csv: [ASSISTANT.tint, ASSISTANT.ink], tsv: [ASSISTANT.tint, ASSISTANT.ink],
  png: ["var(--tq-tint-brass, #ede7da)", PALETTE.brass], jpg: ["var(--tq-tint-brass, #ede7da)", PALETTE.brass], jpeg: ["var(--tq-tint-brass, #ede7da)", PALETTE.brass] };
const TAG = { docx: "DOC", pptx: "PPT", xlsx: "XLS", xlsm: "XLS", markdown: "MD", jpeg: "JPG", drive: "G" };
const Tile = ({ ext }) => {
  const [bg, fg] = TONE[ext] || NEUTRAL;
  return <span data-tq-export-tile={ext} style={{ width: 26, height: 20, borderRadius: 4, background: bg, color: fg, flexShrink: 0, display: "grid", placeItems: "center",
    fontSize: 8.5, fontWeight: 700, letterSpacing: 0.4, ...mono }}>{(TAG[ext] || ext || "?").toUpperCase().slice(0, 4)}</span>;
};

// a document's words, as Markdown, posted to Drive as the Share menu posts a result - what came of it is that menu's own line
const toDrive = (f) => async () => {
  const { data: text } = await api.get(withQuery(f.url, "to=md"), { responseType: "text", transformResponse: (x) => x });
  const { data } = await api.post("/api/shares", shareBody({ kind: "file", title: f.title || f.name, text }, "gdrive"));
  return sharedNote("gdrive", data, false);
};

export default function ExportMenu({ file, files, save, label = files ? "Download all" : "Download", icon = false, sx, ...rest }) {
  const [at, setAt] = useState(null), [drive, setDrive] = useState(false), [busy, setBusy] = useState(false);
  const rows = file ? exportsOf(file) : [], menu = rows.length > 1, doc = rows.some((r) => r.to === "docx");
  // ...the pressed button says it is at it until the file is saved or refused (the owner, 2026-12-28)
  const run = (go) => { setBusy(true); Promise.all(go()).finally(() => setBusy(false)); };
  const press = (e) => {
    if (!menu) return run(() => (files ? files.map((f) => save(f)) : [save(file)]));
    setAt(e.currentTarget);
    if (doc) api.get("/api/shares/ways").then(({ data }) => setDrive(!!data?.gdrive?.ok), () => setDrive(false));
  };
  const pick = (go) => { setAt(null); run(() => [save(go)]); };
  const all = [...rows.map((r) => ({ ...r, go: r.to ? { ...file, url: withQuery(file.url, `to=${r.to}`) } : file, hint: r.to ? "" : "original" })),
    ...(drive ? [{ to: "drive", ext: "drive", word: "Google Drive", hint: "", go: toDrive(file) }] : [])];
  const down = <FileDownloadOutlinedIcon sx={{ fontSize: icon ? 16 : 15 }} />;
  return <>
    {icon
      ? <IconButton size="small" aria-label={label} title={label} disabled={busy} onClick={press} sx={{ color: FAINT, "&:hover": { color: INK }, ...sx }} {...rest}>{down}</IconButton>
      : <Button size="small" startIcon={down} endIcon={menu ? <KeyboardArrowDownIcon sx={{ fontSize: "15px !important", ml: -0.5 }} /> : null}
          aria-haspopup={menu ? "menu" : undefined} aria-expanded={menu ? !!at : undefined} disabled={busy} onClick={press}
          sx={{ flexShrink: 0, minWidth: 0, "& .MuiButton-startIcon": { mr: 0.5 }, ...sx }} {...rest}>{busy ? "Downloading…" : label}</Button>}
    {menu && <Menu open={!!at} anchorEl={at} onClose={() => setAt(null)} anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
      transformOrigin={{ vertical: "top", horizontal: "right" }} slotProps={{ paper: { sx: { minWidth: 200, borderRadius: 2, mt: 0.5 } }, list: { dense: true, sx: { py: 0.5 } } }}>
      {all.map((r) => <MenuItem key={r.to || "own"} dense data-tq-export={r.to || "own"} onClick={() => pick(r.go)} sx={{ gap: 1.25, py: 0.75, fontSize: 13, color: INK }}>
        <Tile ext={r.ext} /><span style={{ flex: 1 }}>{r.word}</span><span style={{ fontSize: 11.5, color: FAINT }}>{r.hint}</span></MenuItem>)}
    </Menu>}
  </>;
}
