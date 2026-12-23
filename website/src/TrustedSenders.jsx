import { busyButton } from "./busyButton.js";
// WHO YOU TRUSTED (Settings -> Agent permissions; the readiness review, 2026-11-14): a Trust press was kept for good and nothing listed or undid
// it. Each sender and organisation the owner trusted (senders.trusted), with Remove: their next message waits behind Trust again - and each
// routine step he always approved (flow.standing_list), whose next write waits for his press once removed - and each folder he let agents into
// (sandboxsetup.folder_list), whose Remove takes the wall's opening off it again.
import React, { useEffect, useState } from "react";
import { Box, Button, MenuItem, Pagination, TextField, Typography } from "@mui/material";
import api from "./api";
import { BORDER, DIM, FAINT, INK } from "./theme.jsx";

const id = (r) => `${r.kind}:${JSON.stringify(r.key)}`;

export default function TrustedSenders() {
  const [rows, setRows] = useState(null), [err, setErr] = useState(""), [busy, setBusy] = useState("");
  const [folder, setFolder] = useState(""), [access, setAccess] = useState("read");
  const add = async () => {
    setBusy("folder"); setErr("");
    try {
      await api.post("/api/trusted/folder", { folder: folder.trim(), access });
      setFolder(""); setAccess("read"); await load();
    } catch (e) { setErr(e?.response?.data?.detail || "Could not save this folder. Check the path and try again."); }
    finally { setBusy(""); }
  };
  const load = () => api.get("/api/trusted").then(({ data }) => { setRows(data?.data || []); setErr(""); })
    // a server older than this page (or the public demo) has no list to show: nothing, rather than an error over a page of knobs
    .catch((e) => (e?.response?.status === 404 ? setRows([]) : setErr(e?.response?.data?.detail || "Who you trusted could not be read - Taskuary did not answer.")));
  useEffect(() => {
    load();
    window.addEventListener('routine-paused', load);
    return () => window.removeEventListener('routine-paused', load);
  }, []);
  const remove = async (r) => {
    setBusy(id(r));
    try { await api.post("/api/trusted/remove", { kind: r.kind, key: r.key }); window.dispatchEvent(new Event("routine-permissions-changed")); await load(); }
    catch (e) { setErr(e?.response?.data?.detail || "That was not taken back - try again."); }
    finally { setBusy(""); }
  };
  if (!rows && !err) return null;
  const groups = {};
  for (const r of rows || []) {
    const title = categories[r.kind] || "Other permissions";
    (groups[title] ??= []).push(r);
  }
  return (
    <Box data-tq-trusted="" sx={{ py: 1.5 }}>
      <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13.5 }}>Saved permissions</Typography>
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.5 }}>
        Remove a permission to restore the usual approval rules.</Typography>
      <Typography sx={{ fontSize: 13, fontWeight: 600, mt: 1 }}>Allow folder access</Typography>
      <Typography variant="caption" sx={{ color: DIM }}>All agents can access this folder and its subfolders across tasks.</Typography>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", py: 1 }}>
        <TextField size="small" label="Full folder path" value={folder} onChange={e => setFolder(e.target.value)} disabled={!!busy} sx={{ flex: 1, minWidth: 180 }} />
        <TextField select size="small" label="Access" value={access} onChange={e => setAccess(e.target.value)} disabled={!!busy} sx={{ minWidth: 156 }}>
          <MenuItem value="read">Read only</MenuItem><MenuItem value="write">Read and write</MenuItem>
        </TextField>
        <Button disabled={!!busy || !folder.trim()} onClick={add} {...busyButton(busy === "folder", "Saving permission")} variant="outlined">{busy === "folder" ? "Saving..." : "Allow folder"}</Button>
      </Box>
      {err && <Typography role="alert" color="error" variant="body2">{String(err)}</Typography>}
      {Object.entries(groups).map(([title, entries]) => (
        <PermissionGroup key={title} title={title} entries={entries} busy={busy} remove={remove} />
      ))}
    </Box>
  );
}

const categories = {
  wall_folder: "Folders",
  agent_permission: "Agent permissions",
  routine_write: "Routine approvals",
  pressed_once: "Approved actions",
  org: "Trusted organizations",
  person: "Trusted senders",
};
const pageSize = 8;

function PermissionGroup({ title, entries, busy, remove }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const term = query.trim().toLowerCase();
  const matches = entries.filter(r => [r.label, r.via].some(value => value?.toLowerCase().includes(term)));
  const pages = Math.ceil(matches.length / pageSize);
  const current = Math.min(page, pages || 1);
  return (
    <Box component="details" onToggle={e => setOpen(e.currentTarget.open)} sx={{ borderTop: `1px solid ${BORDER}` }}>
      <Box component="summary" sx={{ cursor: "pointer", py: 1, color: INK, fontWeight: 600, fontSize: 13 }}>
        {title} <Box component="span" sx={{ color: DIM, fontWeight: 400 }}>({entries.length})</Box>
      </Box>
      {open && <>
        {(entries.length > pageSize || query) && (
          <TextField fullWidth size="small" type="search" label={`Search ${title.toLowerCase()}`} value={query}
            onChange={e => { setQuery(e.target.value); setPage(1); }} sx={{ my: 1 }} />
        )}
        {!matches.length && <Typography role="status" variant="body2" sx={{ py: 1 }}>No matches</Typography>}
        {matches.slice((current - 1) * pageSize, current * pageSize).map(r => (
          <Box key={id(r)} data-tq-trusted-row="" sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 1, borderBottom: `1px solid ${BORDER}` }}>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography sx={{ fontSize: 13, color: INK, overflowWrap: "anywhere" }} title={r.label}>{r.label}</Typography>
              {r.via && <Typography variant="caption" noWrap sx={{ color: FAINT, display: "block" }}>{r.via}</Typography>}
            </Box>
            <Button size="small" variant="outlined" disabled={!!busy} onClick={() => remove(r)} {...busyButton(busy === id(r), "Removing permission")} sx={{ color: DIM, borderColor: BORDER }}>
              {busy === id(r) ? "Removing…" : "Remove"}</Button>
          </Box>
        ))}
        {pages > 1 && <Pagination size="small" count={pages} page={current} onChange={(_, n) => setPage(n)}
          siblingCount={0} aria-label={title} sx={{ py: 1 }} />}
      </>}
    </Box>
  );
}
