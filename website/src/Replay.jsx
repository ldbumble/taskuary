// THE REPLAY POPUP (the owner, 2026-12-25: "a share button ... it has to be very cool"): a finished task's film (replayFilm.js) plays as it opens,
// large, with nothing over it; under it the one sentence it ends on, his to change, and the video to save or share. What plays here is all
// anyone gets: the film is handed kinds and numbers only (replayFacts.js). Nothing leaves before his press.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Box, Button, Dialog, IconButton, TextField, Typography } from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import ReplayIcon from "@mui/icons-material/Replay";
import { ButtonBar } from "./ButtonBar.jsx";
import api from "./api";
import { label } from "./buttons.js";
import { saveFile, withQuery } from "./fileSave.js";
import { useOverlay } from "./overlays.js";
import { DIM } from "./theme.jsx";
import { HEADLINE_N, filmFacts, headlineOf, replayFacts } from "./replayFacts.js";
import { H, W, filmOf, frameAt, posterAt } from "./replayFilm.js";
import { makeVideo } from "./replayVideo.js";

const lookNow = () => (document.documentElement.dataset.theme === "dark" ? "dark" : "light");
const calm = () => !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const FACES = ["600 40px 'Space Grotesk'", "500 40px 'Space Grotesk'", "500 25px 'IBM Plex Sans'", "600 25px 'IBM Plex Sans'"];
const failOf = (e, or) => (typeof e?.response?.data?.detail === "string" ? e.response.data.detail : e?.message || or);

function Player({ film, look, run, paused, onEnd }) {
  const ref = useRef(null), held = useRef({ film, look }), end = useRef(onEnd); held.current = { film, look }; end.current = onEnd;
  const at = useRef(0), fine = useRef(1);
  const draw = useCallback((t) => {
    const el = ref.current; if (!el) return;
    const w = Math.max(1, Math.round(el.clientWidth * Math.min(2, window.devicePixelRatio || 1) * fine.current)), h = Math.round((w * H) / W);
    if (el.width !== w || el.height !== h) { el.width = w; el.height = h; }
    frameAt(el.getContext("2d", { alpha: false }), held.current.film, t, held.current.look, w / W);
  }, []);
  useEffect(() => { at.current = run ? 0 : posterAt(held.current.film); draw(at.current); }, [run, draw]);
  useEffect(() => {
    if (!run || paused) return undefined;
    let id = 0, was = performance.now(), late = 0;
    // ...a beat the machine missed is a beat late, never a jump; one that keeps missing them plays it less finely, and rests on it whole
    const step = (now) => { const { length } = held.current.film; late = now - was > 28 ? late + 1 : 0; if (late > 8 && fine.current > 0.4) { fine.current *= 0.7; late = 0; } at.current = Math.min(length, at.current + Math.min(0.05, (now - was) / 1000)); was = now; draw(at.current);
      if (at.current < length) id = requestAnimationFrame(step); else { fine.current = 1; draw(length); end.current?.(); } };
    id = requestAnimationFrame(step); return () => cancelAnimationFrame(id);
  }, [run, paused, draw]);
  // ...his words, the theme and the window's size are drawn where it stands
  useEffect(() => { draw(at.current); }, [film, look, draw]);
  useEffect(() => { const ro = new ResizeObserver(() => draw(at.current)); ro.observe(ref.current); return () => ro.disconnect(); }, [draw]);
  return <canvas ref={ref} data-tq-replay-film="" role="img" aria-label={`Replay: ${film.facts.headline}`} style={{ display: "block", width: "100%", aspectRatio: `${W} / ${H}` }} />;
}

export default function Replay({ task, onClose }) {
  const open = !!task; useOverlay(open, onClose);
  const [facts, setFacts] = useState(undefined), [why, setWhy] = useState(""), [words, setWords] = useState(""), [look, setLook] = useState(lookNow), [run, setRun] = useState(0), [over, setOver] = useState(false);
  const [busy, setBusy] = useState(""), [part, setPart] = useState(0), [note, setNote] = useState(""), made = useRef(null), alive = useRef(0);
  useEffect(() => {
    if (!open) return undefined;
    let live = true; const me = alive.current += 1;
    setFacts(undefined); setWhy(""); setWords(""); setNote(""); setBusy(""); setOver(false); setRun(0); setLook(lookNow()); made.current = null;
    const faces = Promise.all(FACES.map((f) => document.fonts?.load?.(f))).catch(() => {});
    Promise.all([api.get(`/api/tasks/${task}/conversation`, { params: { level: "everything" } }), faces]).then(([{ data }]) => { if (!live) return; setFacts(replayFacts(data?.items)); if (calm()) setOver(true); else setRun(1); })
      .catch((e) => { if (live) setWhy(failOf(e, "The replay could not be read. Try again.")); });
    return () => { live = false; if (alive.current === me) alive.current += 1; };
  }, [open, task]);
  const film = useMemo(() => (facts ? filmOf(filmFacts(facts, words)) : null), [facts, words]);
  const again = () => { setOver(false); setRun((n) => n + 1); };
  // the video of exactly what plays: made once for these words and this look, kept for the next press
  const video = async () => {
    const key = `${look}:${film.facts.headline}`; if (made.current?.key === key) return made.current;
    const me = alive.current, bytes = await makeVideo(film, look, { onFrame: (p) => setPart(p), stopped: () => alive.current !== me }); if (!bytes) return null;
    setPart(1); const { data } = await api.post(`/api/tasks/${task}/replay`, bytes, { headers: { "Content-Type": "application/octet-stream" }, timeout: 0 });
    return alive.current === me ? (made.current = { key, ...data }) : null;
  };
  const press = async (what, f) => { setBusy(what); setNote(""); setPart(0); const me = alive.current;
    try { const v = await video(); if (v) await f(v); } catch (e) { if (alive.current === me) setNote(failOf(e, "The video could not be made. Try again.")); } finally { if (alive.current === me) setBusy(""); } };
  const save = () => press("save", async (v) => setNote((await saveFile(v)) || "Saved to your downloads."));
  const share = () => press("share", async (v) => {
    const { data } = await api.get(withQuery(v.url, "download=true"), { responseType: "blob" }), file = new File([data], v.name, { type: "video/mp4" });
    // ...a browser opens its share sheet only on a fresh press, and making the video can outlast one: made now, the next press opens it
    try { await navigator.share({ files: [file], title: film.facts.headline }); } catch (e) { if (e?.name === "NotAllowedError") setNote("The video is ready. Press Share again."); else if (e?.name !== "AbortError") throw e; } });
  const canShare = useMemo(() => { try { return !!navigator.canShare?.({ files: [new File(["x"], "x.mp4", { type: "video/mp4" })] }); } catch { return false; } }, []);
  const doing = part < 1 ? `Making the video… ${Math.round(part * 100)}%` : "Finishing the video…";
  return <Dialog open={open} onClose={onClose} fullWidth maxWidth={false} aria-label="Replay" PaperProps={{ "data-tq-replay": "", sx: { width: "min(1040px, calc(100vw - 32px), calc((100vh - 220px) * 16 / 9))", minWidth: "min(560px, calc(100vw - 32px))", m: 2, overflow: "hidden" } }}>
    <Box sx={{ position: "relative", bgcolor: "var(--tq-inset, #ebe7e0)", aspectRatio: `${W} / ${H}`, flexShrink: 0 }}>
      {film ? <Player film={film} look={look} run={run} paused={!!busy} onEnd={() => setOver(true)} />
        : <Box role="status" sx={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: DIM, fontSize: 14, px: 4, textAlign: "center" }}>{why || (facts === null ? "Only finished work can be played back, and there is none on this task yet." : "")}</Box>}
      <IconButton size="small" aria-label="Close" onClick={onClose} sx={{ position: "absolute", top: 10, right: 10, color: DIM }}><CloseIcon fontSize="small" /></IconButton>
      {over && film && <IconButton size="small" aria-label="Play again" title="Play again" onClick={again} sx={{ position: "absolute", top: 10, right: 46, color: DIM }}><ReplayIcon fontSize="small" /></IconButton>}
    </Box>
    {film && <>
      <Box sx={{ px: 3, pt: 2.25, pb: 1.5 }}>
        <TextField fullWidth size="small" label="Ending line" value={words} placeholder={headlineOf(facts)} InputLabelProps={{ shrink: true }} inputProps={{ maxLength: HEADLINE_N }} disabled={!!busy}
          onChange={(e) => { setWords(e.target.value); setNote(""); if (!over) { setRun(0); setOver(true); } }} />
        <Typography sx={{ color: DIM, fontSize: 12.5, mt: 1 }}>Names, messages and files stay out of it. What plays here is all anyone sees.</Typography>
      </Box>
      <ButtonBar sx={{ pb: 2.25 }}>
        <Button variant="contained" onClick={save} disabled={!!busy}>{busy === "save" ? doing : "Save video"}</Button>
        {canShare && <Button onClick={share} disabled={!!busy}>{busy === "share" ? doing : label("share_result")}</Button>}
        {note && <Typography role="status" sx={{ color: DIM, fontSize: 12.5, ml: 0.5 }}>{note}</Typography>}
      </ButtonBar>
    </>}
  </Dialog>;
}
