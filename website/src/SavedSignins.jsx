// THE SIGN-INS KEPT FOR THE BROWSER AGENT (Settings -> Agent permissions, signin.py): each site the owner ticked "Save to vault for next
// time" for on a fill page, when it was saved and last used - and Remove, which forgets the sealed password AND that site's cookies in the
// browser's kept state. ONE VAULT (the owner, 2026-11-23): an account an agent made is a row here like one he typed - its user name, the task
// that made it, "not signed in with yet" until a sign-in with it went in, and its password shown on his own press (Show password).
// ...and its AUTHENTICATOR KEY (the owner, 2026-10-25: "Yes: TOTP codes in the sign-in vault"): kept here or on the fill page, sealed like
// the password, so the server types the site's code after it. Write-only - the row says one is kept, never what it is.
import React, { useEffect, useState } from "react";
import { Box, Button, TextField, Typography } from "@mui/material";
import api from "./api";
import { ago } from "./timeWords.js";
import { BORDER, DIM, FAINT, INK } from "./theme.jsx";
import { UndoLine, removeNow } from "./Removed.jsx";

// A SIGN-IN SAVED AHEAD OF TIME (the owner, 2026-11-03: "we probably should have space on connector to fill out what the system requires"):
// the site, its user name and password - and its authenticator key if it has one - sealed the way the fill page's Save to vault keeps them.
// The boxes empty once it is kept; nothing typed is ever shown back.
function AddSignin({ onSaved }) {
  const [open, setOpen] = useState(false), [f, setF] = useState({ site: "", user: "", password: "", key: "" });
  const [busy, setBusy] = useState(false), [err, setErr] = useState(""), [said, setSaid] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const save = async (e) => {
    e.preventDefault();
    if (busy || !f.site.trim() || !f.password) return;
    setBusy(true); setErr(""); setSaid("");
    try {
      const { data } = await api.post("/api/signins", f);
      setF({ site: "", user: "", password: "", key: "" }); setOpen(false); setSaid(`Saved your ${data.site} sign-in to the vault.`); onSaved?.();
    } catch (x) { setErr(x?.response?.data?.detail || "That sign-in was not saved - try again."); }
    finally { setBusy(false); }
  };
  if (!open) return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 0.75 }}>
      <Button size="small" variant="outlined" data-tq-signin-add-open="" onClick={() => { setOpen(true); setSaid(""); }}
        sx={{ color: INK, borderColor: BORDER, textTransform: "none" }}>Add a sign-in</Button>
      {said && <Typography role="status" sx={{ color: FAINT, fontSize: 12.5 }}>{said}</Typography>}
    </Box>
  );
  return (
    <Box component="form" data-tq-signin-add="" onSubmit={save} autoComplete="off"
      sx={{ display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" }, py: 1, maxWidth: 560 }}>
      <TextField size="small" label="Site" placeholder="portal.example.com" value={f.site} onChange={set("site")} autoFocus
        inputProps={{ spellCheck: false, "data-tq-signin-site": "" }} sx={{ gridColumn: "1 / -1" }} />
      <TextField size="small" label="User name" value={f.user} onChange={set("user")} autoComplete="off" inputProps={{ spellCheck: false }} />
      <TextField size="small" label="Password" type="password" value={f.password} onChange={set("password")} autoComplete="new-password" />
      <TextField size="small" label="Authenticator setup key (optional)" type="password" value={f.key} onChange={set("key")} autoComplete="off"
        inputProps={{ spellCheck: false }} sx={{ gridColumn: "1 / -1" }} />
      <Typography sx={{ gridColumn: "1 / -1", color: FAINT, fontSize: 12 }}>
        Kept sealed on this computer. Taskuary types it into the page of that site when an agent signs in there - the agent never sees it.</Typography>
      {err && <Typography role="alert" sx={{ gridColumn: "1 / -1", color: "var(--tq-danger, #a33b3b)", fontSize: 12.5 }}>{err}</Typography>}
      <Box sx={{ gridColumn: "1 / -1", display: "flex", gap: 1 }}>
        <Button size="small" variant="contained" disableElevation type="submit" disabled={busy || !f.site.trim() || !f.password}>
          {busy ? "Saving…" : "Save to vault"}</Button>
        <Button size="small" onClick={() => { setOpen(false); setErr(""); setF({ site: "", user: "", password: "", key: "" }); }}
          sx={{ color: DIM, textTransform: "none" }}>Cancel</Button>
      </Box>
    </Box>
  );
}

export default function SavedSignins() {
  const [rows, setRows] = useState(null), [err, setErr] = useState(""), [busy, setBusy] = useState(""), [what, setWhat] = useState("");
  const [keyFor, setKeyFor] = useState(""), [key, setKey] = useState(""), [keyErr, setKeyErr] = useState("");
  // A REFUSED PRESS IS SAID ON ITS OWN ROW (2026-10-26): a refused Remove replaced the whole list with its error until a reload, and a
  // refused Remove authenticator key said nothing - its box, where keyErr is drawn, is not open on a row that has a key
  const [rowErr, setRowErr] = useState({ site: "", text: "" });
  // ...A ROW IS AN ACCOUNT - a site and a user name (2026-12-18: a site keeps several): `id` is what the page knows a row by, `at` its routes
  const at = (r, tail = "") => `/api/signins/${encodeURIComponent(r.site)}${tail}?user=${encodeURIComponent(r.user || "")}`;
  const load = () => api.get("/api/signins").then(({ data }) => { setRows((data?.data || []).map((r) => ({ ...r, id: `${r.site} ${r.user || ""}` }))); setErr(""); })
    .catch((e) => setErr(e?.response?.data?.detail || "The saved sign-ins could not be read - Taskuary did not answer."));
  useEffect(() => { load(); }, []);
  const [shown, setShown] = useState({});
  const reveal = async (r) => {
    const site = r.id;
    if (shown[site]) return setShown({ ...shown, [site]: "" });
    setRowErr({ site: "", text: "" });
    try { const { data } = await api.get(at(r, "/password")); setShown({ ...shown, [site]: data.password }); }
    catch (e) { setRowErr({ site, text: e?.response?.data?.detail || "The password could not be shown - try again." }); }
  };
  const remove = async (r) => {
    const site = r.id;
    setBusy(site); setWhat("remove"); setRowErr({ site: "", text: "" });
    // ...ONE PRESS, AND AN UNDO LINE (the owner, 2026-11-15: no question - commit ad38e36bc took one back - but a way to take it back, as a
    // removed task has): the server keeps the sealed sign-in for the line's minutes (recentlydeleted.remove_signin), and removeNow says so
    try { await removeNow(() => api.delete(at(r)), "signin", r.site); await load(); }
    catch (e) { setRowErr({ site, text: e?.response?.data?.detail || "That sign-in was not removed - try again." }); }
    finally { setBusy(""); }
  };
  const saveKey = async (r, value) => {
    const site = r.id;
    setBusy(site); setWhat("key"); setKeyErr(""); setRowErr({ site: "", text: "" });
    try { await api.post(at(r, "/code"), { key: value }); setKeyFor(""); setKey(""); await load(); }
    // a mistyped key is said under its box, and the box keeps what was typed to fix it - a refused removal, with no box, on its row
    catch (e) {
      if (value) setKeyErr(e?.response?.data?.detail || "The authenticator key was not saved - try again.");
      else setRowErr({ site, text: e?.response?.data?.detail || "The authenticator key was not removed - try again." });
    }
    finally { setBusy(""); }
  };
  if (err && !rows) return <Typography variant="body2" role="alert" sx={{ color: "var(--tq-danger, #a33b3b)", py: 1.5 }}>{err}</Typography>;
  // ...and with none, one quiet line: an owner checking nothing is kept found no trace of the feature at all (2026-10-25)
  const forgetAddress = async (r, destination) => {
    setBusy(r.id);
    setRowErr({ site: "", text: "" });
    try {
      await api.post(`/api/signins/${encodeURIComponent(r.site)}/forget-address`, { account: r.user, saved: r.saved, destination });
      await load();
    } catch (e) { setRowErr({ site: r.id, text: e.response?.data?.detail || "Could not remove this address." }); }
    finally { setBusy(""); }
  };
  const undo = <UndoLine kinds={["signin"]} onRestored={load} sx={{ mt: 1, mb: 0.5 }} />;
  if (!rows?.length) return <Box data-tq-saved-signins="" sx={{ py: 1.5 }}>
    {undo}
    <Typography variant="body2" sx={{ color: FAINT, fontSize: 12.5 }}>
      No saved sign-ins. A sign-in you type in the agent browser is kept here once it goes through - or add one now.</Typography>
    <AddSignin onSaved={load} /></Box>;
  return (
    <Box data-tq-saved-signins="" sx={{ py: 1.5 }}>
      <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13.5, mb: 0.5 }}>Saved sign-ins</Typography>
      <AddSignin onSaved={load} />
      {undo}
      {rows.map((r) => (
        <Box key={r.id} sx={{ py: 1, borderBottom: `1px solid ${BORDER}` }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography noWrap sx={{ fontSize: 13, color: INK }} title={r.site}>{r.site}{r.user ? ` · ${r.user}` : ""}</Typography>
              <Typography variant="caption" sx={{ color: FAINT, display: "block" }}>
                {r.ref ? `made by the agent on ${r.ref}` : r.by === "agent" ? "made by an agent" : "saved"} {ago(r.saved * 1000)} · {r.confirmed
                  ? (r.used ? `last used ${ago(r.used * 1000)}` : "not used yet") : "not signed in with yet"}
                {r.code ? " · authenticator code" : ""}</Typography>
              {r.origin && <Typography variant="caption" sx={{ display: "block", overflowWrap: "anywhere" }}>Saved for {r.origin}</Typography>}
              {r.allowed?.map(dest => <Box key={dest} sx={{ fontSize: 12, overflowWrap: "anywhere" }}>
                Also allowed on {dest} <Button size="small" disabled={busy === r.id} onClick={() => forgetAddress(r, dest)}>Forget address</Button>
              </Box>)}
              {shown[r.id] && <Typography data-tq-signin-password="" sx={{ fontSize: 12.5, color: INK, fontFamily: "monospace", userSelect: "all" }}>
                {shown[r.id]}</Typography>}
            </Box>
            <Button size="small" disabled={busy === r.id} sx={{ color: DIM, textTransform: "none" }} onClick={() => reveal(r)}
              title="Shows the saved password here until you hide it">{shown[r.id] ? "Hide password" : "Show password"}</Button>
            <Button size="small" disabled={busy === r.id} sx={{ color: DIM, textTransform: "none" }}
              onClick={() => r.code ? saveKey(r, "") : (setKeyFor(keyFor === r.id ? "" : r.id), setKey(""), setKeyErr(""))}
              title={r.code ? "Forgets the authenticator key - the site's code is then yours to type"
                : "Keep the site's authenticator key, so Taskuary types its code after the password"}>
              {r.code ? "Remove authenticator key" : "Add authenticator key"}</Button>
            <Button size="small" variant="outlined" disabled={busy === r.id} onClick={() => remove(r)} sx={{ color: DIM, borderColor: BORDER }}
              title="Forgets the saved password and signs the browser out of this site - Undo puts the saved sign-in back">{busy === r.id && what === "remove" ? "Removing…" : "Remove"}</Button>
          </Box>
          {rowErr.site === r.id && rowErr.text && (
            <Typography variant="body2" role="alert" data-tq-signin-err="" sx={{ color: "var(--tq-danger, #a33b3b)", mt: 0.5, fontSize: 12.5 }}>{rowErr.text}</Typography>
          )}
          {keyFor === r.id && !r.code && (
            <Box component="form" data-tq-signin-key="" sx={{ display: "flex", gap: 1, alignItems: "flex-start", mt: 1 }}
              onSubmit={(e) => { e.preventDefault(); if (key.trim()) saveKey(r, key.trim()); }}>
              <TextField size="small" type="password" autoComplete="off" autoFocus value={key} onChange={(e) => setKey(e.target.value)}
                placeholder="Setup key - the code under &quot;Can't scan the QR code?&quot;" error={!!keyErr} helperText={keyErr || " "}
                inputProps={{ "aria-label": `Authenticator key for ${r.site}`, spellCheck: false }} sx={{ flex: 1 }} />
              <Button size="small" variant="outlined" type="submit" disabled={!key.trim() || busy === r.id}
                sx={{ color: INK, borderColor: BORDER }}>{busy === r.id ? "Saving…" : "Save"}</Button>
            </Box>
          )}
        </Box>
      ))}
    </Box>
  );
}
