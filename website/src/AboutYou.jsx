// About you: what the system knows about its owner, gathered on one page - every identity a
// connector learned (with where it came from), the facts only you can add, what the agents are
// actually told, and a generated avatar. Backed by taskuary/whoami.py.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Box, Button, CircularProgress, TextField, Typography } from "@mui/material";
import ShuffleIcon from "@mui/icons-material/Shuffle";
import CheckIcon from "@mui/icons-material/Check";
import api from "./api";
import { PANEL, PANEL2, BORDER, DIM, FAINT, INK, REST } from "./theme.jsx";
import { ChannelIcon } from "./ui.jsx";
import { Md } from "./md.jsx";
import { ABOUT_SECTIONS, secId } from "./settingsMap.js";
import { PROFILE_CHANGED } from "./profileAvatar.js";
import { WorkstreamsSection, parseWorkstreams } from "./FirstRunAbout.jsx";
import { changedRows } from "./aboutWork.js";
import { loadWorkstreams } from "./Workstream.jsx";

// WHAT YOU WORK ON, CHANGED LATER (the owner, 2026-11-06): setup's own list, saved as it is changed (no Save button) - only the rows
// touched, so a workstream the mail proposed and nobody answered stays unanswered; setup's grouping still running is read again
// `first`: read with the page (AboutYou), so its rows are there as it is drawn - null where that read failed
function AboutWorkstreams({ first }) {
  const [d, setD] = useState(first), [text, setText] = useState(first?.text || ""), [msg, setMsg] = useState("");
  const was = useRef(parseWorkstreams(first?.text)), timer = useRef(null);
  const load = useCallback(() => api.get("/api/about/workstreams")
    .then(({ data }) => { setD(data); setText(data.text || ""); was.current = parseWorkstreams(data.text); })
    .catch((e) => setMsg(e?.response?.data?.detail || "could not read what you work on")), []);
  useEffect(() => { if (!first) load(); return () => clearTimeout(timer.current); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (d?.state !== "running") return undefined; const id = setTimeout(load, 3000); return () => clearTimeout(id); }, [d, load]);
  const save = async (v) => {
    const rows = changedRows(was.current, parseWorkstreams(v));
    if (!rows.length) return;
    try { await api.put("/api/about/workstreams", { items: rows }); was.current = parseWorkstreams(v); loadWorkstreams(true); setMsg("Saved"); }
    catch (e) { setMsg(e?.response?.data?.detail || "save failed"); }
  };
  const change = (v) => { setText(v); setMsg(""); clearTimeout(timer.current); timer.current = setTimeout(() => save(v), 700); };
  // ADD A PROFILE (the owner, 2026-11-26): named here, with one profile too - it is how he gets a second; its accounts are tagged on their cards
  const [adding, setAdding] = useState(null), sending = useRef(false);
  const add = async () => {
    const name = String(adding || "").trim();
    if (!name) return setAdding(null);
    // ...Enter, then the box losing focus while that add is under way, is one add: the second said "there is already a profile" over the first's yes
    if (sending.current) return undefined;
    sending.current = true;
    try {
      const { data } = await api.post("/api/about/workstreams", { name });
      setD(data); setText(data.text || ""); was.current = parseWorkstreams(data.text); loadWorkstreams(true); setAdding(null); setMsg("Saved");
    } catch (e) { setMsg(e?.response?.data?.detail || "could not add it"); }
    sending.current = false;
    return undefined;
  };
  return (
    <Box data-tq-about-workstreams="" sx={{ mb: 3 }}>
      {/* ...with two kept they are his PROFILES, each with its own accounts, job section and what was learned under it (2026-11-26) */}
      <Typography sx={{ fontSize: 11.5, color: FAINT, mb: 1 }}>{parseWorkstreams(text).filter((r) => r.kept && r.keep !== false).length > 1 ? "Your profiles" : "What you work on"}</Typography>
      {!d ? <CircularProgress size={16} /> : <WorkstreamsSection d={d} text={text} onChange={change}
        later="What you work on is still being read from your mail - it fills in on its own." />}
      {d && d.state !== "running" && (adding === null
        ? <Box component="button" type="button" data-tq-add-profile="" onClick={() => { setMsg(""); setAdding(""); }}
          sx={{ minHeight: 36, mt: 0.75, p: 0, border: 0, bgcolor: "transparent", cursor: "pointer", font: "inherit", fontSize: 12.5, color: FAINT, "&:hover": { color: INK, textDecoration: "underline" } }}>Add a profile</Box>
        : <Box sx={{ mt: 0.75, display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
          <TextField size="small" autoFocus value={adding} placeholder="Profile name" onChange={(e) => setAdding(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") add(); if (e.key === "Escape") setAdding(null); }} onBlur={add}
            inputProps={{ "aria-label": "Profile name", maxLength: 60 }} sx={{ width: 260, "& .MuiInputBase-root": { fontSize: 13.5 } }} />
          {/* ...saved as it is named, like the list above - no button (Enter, or leaving the box) */}
          <Typography variant="caption" sx={{ color: FAINT }}>Enter adds it. Then pick it on each connection that is this profile's.</Typography>
        </Box>)}
      {msg && <Typography variant="caption" sx={{ color: msg === "Saved" ? FAINT : "var(--tq-danger, #6b2733)", display: "block", mt: 0.5 }}>{msg}</Typography>}
    </Box>
  );
}

const [S_YOU, S_CHANNEL, S_TOLD] = ABOUT_SECTIONS;   // the rail's sub-entries scroll to these three

const svgUri = (svg) => `data:image/svg+xml;utf8,${encodeURIComponent(svg || "")}`;
const CHANNEL_LABEL = { email: "Email", teams: "Microsoft Teams", telegram: "Telegram", whatsapp: "WhatsApp", slack: "Slack", github: "GitHub" };
// what a connector learned reads GREEN; what you typed here reads grey - honest about the source
const TYPED = "you typed it here";
export default function AboutYou() {
  const [p, setP] = useState(null);
  const [err, setErr] = useState("");
  const [preview, setPreview] = useState(null);       // {svg, style, seed} not yet kept
  // ...and the top bar's corner draws the same face: a new name or avatar redraws it (ProfileButton)
  const changed = () => window.dispatchEvent(new Event(PROFILE_CHANGED));
  const load = useCallback(async () => {
    try { setP((await api.get("/api/whoami")).data); setErr(""); }
    catch (e) { setErr(e?.response?.data?.detail || "could not load your profile"); }
  }, []);
  const [work, setWork] = useState(undefined);        // ...what he works on, with it: read after, it opened under the page and pushed it down
  useEffect(() => { load(); api.get("/api/about/workstreams").then(({ data }) => setWork(data), () => setWork(null)); }, [load]);
  const save = async (fields) => { try { setP((await api.patch("/api/whoami", fields)).data); changed(); } catch (e) { setErr(e?.response?.data?.detail || "save failed"); } };
  const saveOwner = async (name, email) => {
    try { await api.put("/api/owner", { name: name || p.facts.owner_name || "the owner", email }); load(); changed(); }
    catch (e) { setErr(e?.response?.data?.detail || "save failed"); }
  };
  const shuffle = async (style) => {
    const seed = Math.random().toString(36).slice(2, 10);
    const { data } = await api.get("/api/whoami/avatar", { params: { style: style || preview?.style || p.facts.owner_avatar_style || "monogram", seed } });
    setPreview(data);
  };
  const keep = async () => { if (preview) { await save({ owner_avatar_style: preview.style, owner_avatar_seed: preview.seed }); setPreview(null); } };
  if (!p || work === undefined) return err ? <Typography sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography> : <CircularProgress size={22} sx={{ m: 4 }} />;
  const f = p.facts;
  const activeStyle = preview?.style || f.owner_avatar_style || "monogram";
  const byChannel = p.identities.reduce((acc, i) => { (acc[i.channel] = acc[i.channel] || []).push(i); return acc; }, {});
  // no width of its own: every settings page is as wide as the shell's column (2026-09-18)
  return (
    <Box>
      {err && <Typography variant="body2" sx={{ color: "var(--tq-danger, #6b2733)", mb: 1 }}>{err}</Typography>}

      {/* the card: avatar, name, the line under it */}
      <Box id={secId("about", S_YOU)} sx={{ display: "flex", gap: 3, alignItems: "flex-start", p: 2.5, border: `1px solid ${BORDER}`, borderRadius: 3, bgcolor: PANEL2, mb: 3, flexWrap: "wrap" }}>
        <Box sx={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 1 }}>
          <Box component="img" alt="your avatar" src={svgUri(preview ? preview.svg : p.avatar)}
            sx={{ width: 128, height: 128, borderRadius: 4, boxShadow: "0 6px 18px rgba(40,30,20,.14)" }} />
          <Box sx={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 0.5, width: 128 }}>
            {p.styles.map((s) => (
              <Box key={s} component="button" type="button" aria-pressed={activeStyle === s} onClick={() => shuffle(s)}
                sx={{ px: 0.9, py: 0.25, minHeight: 32, borderRadius: 99, cursor: "pointer", fontSize: 11, fontWeight: 600, userSelect: "none", textAlign: "center", fontFamily: "inherit",
                  bgcolor: activeStyle === s ? "var(--tq-inset, #eae4d8)" : "var(--tq-panel, #fff)",
                  border: `1px solid ${BORDER}`, color: "var(--tq-link, #55697a)" }}>{s}</Box>
            ))}
          </Box>
          <Box sx={{ display: "flex", gap: 0.5 }}>
            <Button size="small" startIcon={<ShuffleIcon sx={{ fontSize: 14 }} />} onClick={() => shuffle()} sx={{ fontSize: 11.5, textTransform: "none" }}>Generate another</Button>
            {preview && <Button size="small" variant="contained" disableElevation startIcon={<CheckIcon sx={{ fontSize: 14 }} />} onClick={keep} sx={{ fontSize: 11.5, textTransform: "none" }}>Keep</Button>}
          </Box>
        </Box>
        <Box sx={{ flex: 1, minWidth: 280 }}>
          <TextField variant="standard" value={f.owner_name} placeholder="Your name" onChange={(e) => setP({ ...p, facts: { ...f, owner_name: e.target.value } })}
            onBlur={(e) => saveOwner(e.target.value.trim(), f.owner_email)} onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
            inputProps={{ "aria-label": "Your name", style: { fontSize: 24, fontWeight: 600, color: INK, letterSpacing: "-.01em" } }} fullWidth />
          <Box sx={{ display: "flex", gap: 1, mt: 0.75, flexWrap: "wrap" }}>
            <TextField variant="standard" value={f.owner_title} placeholder="role or title" onChange={(e) => setP({ ...p, facts: { ...f, owner_title: e.target.value } })}
              onBlur={(e) => save({ owner_title: e.target.value.trim() })} inputProps={{ "aria-label": "Role or title", style: { fontSize: 13, color: DIM } }} sx={{ width: 220 }} />
            <TextField variant="standard" value={f.owner_company} placeholder="company" onChange={(e) => setP({ ...p, facts: { ...f, owner_company: e.target.value } })}
              onBlur={(e) => save({ owner_company: e.target.value.trim() })} inputProps={{ "aria-label": "Company", style: { fontSize: 13, color: DIM } }} sx={{ width: 220 }} />
          </Box>
          {/* the one owner fact worth editing here - your address, which the docs fill in as {{owner}}.
              Everything per-channel lives in its own card below, never as a loose field. */}
          <TextField variant="standard" value={f.owner_email} placeholder="you@yourdomain.com"
            onChange={(e) => setP({ ...p, facts: { ...f, owner_email: e.target.value } })}
            onBlur={(e) => saveOwner(f.owner_name, e.target.value.trim())} onKeyDown={(e) => e.key === "Enter" && e.target.blur()}
            inputProps={{ "aria-label": "Email address", style: { fontSize: 13, color: DIM } }} sx={{ width: 300, mt: 0.75 }} />
          <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.25 }}>your owner address — agents sign as this</Typography>
          <TextField variant="standard" fullWidth multiline value={f.owner_bio} placeholder="a line about you — what you own, how you like things done; the agents read this"
            onChange={(e) => setP({ ...p, facts: { ...f, owner_bio: e.target.value } })} onBlur={(e) => save({ owner_bio: e.target.value.trim() })}
            inputProps={{ "aria-label": "About you", style: { fontSize: 13, color: INK, lineHeight: 1.5 } }} sx={{ mt: 1.5 }} />
        </Box>
      </Box>

      <AboutWorkstreams first={work} />

      {/* who you are on each channel, with provenance */}
      <Typography id={secId("about", S_CHANNEL)} sx={{ fontSize: 11.5, color: FAINT, mb: 1 }}>Who you are, per channel</Typography>
      <Typography variant="body2" sx={{ color: DIM, mb: 1.5 }}>
        Everything a connector has learned about you, and where it learned it. Nothing here is guessed from mail — it is what you signed in as,
        typed under Sources, or set as the chat that pings you.
      </Typography>
      {!p.identities.length && <Typography variant="body2" sx={{ color: FAINT, mb: 2 }}>Nothing yet — connect a mailbox or a chat and it shows up here.</Typography>}
      {/* one card per channel: the value leads, the kind is a small label, and where it came from
          is a quiet chip right beside it - green when read live off a connector, grey when typed */}
      {Object.entries(byChannel).map(([ch, rows]) => (
        <Box key={ch} sx={{ mb: 1.5, bgcolor: PANEL, border: `1px solid ${BORDER}`, borderRadius: 2.5, overflow: "hidden",
          boxShadow: REST }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: 2, py: 1.1, borderBottom: `1px solid ${BORDER}`,
            background: "linear-gradient(180deg,var(--tq-panel, #fffefc),var(--tq-panel, #fbf9f6))" }}>
            <ChannelIcon channel={ch} sx={{ fontSize: 17 }} />
            <Typography sx={{ fontWeight: 600, fontSize: 13.5, color: INK }}>{CHANNEL_LABEL[ch] || ch}</Typography>
            <Box sx={{ flex: 1 }} />
            <Typography sx={{ fontSize: 11.5, color: FAINT }}>{rows.length}</Typography>
          </Box>
          {rows.map((r, i) => {
            const live = r.source !== TYPED;
            return (
              <Box key={i} sx={{ display: "grid", gridTemplateColumns: "96px minmax(0,1fr) auto", gap: 1.75, alignItems: "center",
                px: 2, py: 1, borderTop: i ? "1px solid var(--tq-border, #efeae2)" : 0 }}>
                <Typography sx={{ fontSize: 12, color: FAINT, "&::first-letter": { textTransform: "uppercase" } }}>{r.kind}</Typography>
                <Typography noWrap sx={{ fontSize: 13, color: INK, fontWeight: r.primary ? 700 : 500 }}
                  title={r.value + (r.name ? ` · ${r.name}` : "")}>
                  {r.value}{r.name ? <Box component="span" sx={{ color: FAINT }}>{`  ·  ${r.name}`}</Box> : null}
                  {r.primary ? <Box component="span" sx={{ color: "var(--tq-warning, #6b5f45)", fontSize: 11, ml: 0.75 }}>★ owner</Box> : null}
                </Typography>
                <Typography title={r.source} sx={{ justifySelf: "end", fontSize: 11, whiteSpace: "nowrap", maxWidth: 220,
                  overflow: "hidden", textOverflow: "ellipsis", borderRadius: 99, px: 1, py: 0.25,
                  color: live ? "var(--tq-success, #4c6450)" : FAINT, bgcolor: live ? "var(--tq-inset, #eef3ec)" : "var(--tq-panel, #f4f1ec)",
                  border: `1px solid ${live ? "var(--tq-border, #cddac9)" : BORDER}` }}>{r.source}</Typography>
              </Box>
            );
          })}
        </Box>
      ))}

      {/* honesty about the gap between "known here" and "told to the agents" */}
      <Typography id={secId("about", S_TOLD)} sx={{ fontSize: 11.5, color: FAINT, mt: 3, mb: 1 }}>What the agents are told about you</Typography>
      <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>
        Every agent reads this about you, word for word, before it starts. Change it on the Docs page.
      </Typography>
      {/* ...as a page reads, never the file's raw text in a code block (the walk, 2026-11-21) */}
      <Box data-tq-told-agents="" sx={{ fontSize: 13, color: INK, bgcolor: PANEL2, border: `1px solid ${BORDER}`, borderRadius: 2, px: 2, py: 1 }}>
        <Md text={String(p.told_to_agents || "").replace(/<!--[\s\S]*?-->/g, "").trim()} />
      </Box>
    </Box>
  );
}
