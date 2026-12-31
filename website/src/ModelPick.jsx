// ONE MODEL PICKER for every box on the "Which AI does what" page (the owner, 2026-11-23): a model is picked from its AI's OWN list
// and saved as its id. An AI card's list is what its provider serves this key (/api/ai/models/<id>, the list the card's Test reads);
// a CLI's is its own catalogue (the server's `choices`). A typed box is left only where no list could be read.
import React, { useEffect, useState } from "react";
import { Autocomplete, Box, TextField, Typography } from "@mui/material";
import api from "./api";
import { FAINT } from "./theme.jsx";
import { idOf, offList } from "./aiCards.js";
import { SETUP_CHANGED } from "./wrote.js";

// the cards' own lists, {<id>: [...]}, read once per card while the page is open; a failed read leaves that card out (its static list, or the
// typed box). The AI chooser on a task and in New reads its cards' models here too (SwitchAi)
// ...ASKED ONCE A FEW MINUTES PER CARD, not on every view that draws a chooser (the owner, 2026-12-03: "opening a task is just loading a
// transcript"): each task opened asked every card's provider for its list again, a call off this computer per card per open
const CARD_MODELS_MS = 600000, cardModels = new Map();           // id -> { at, p: the read, models }
// ...and read again once a card or a setting moves (wrote.movesSetup): its key or its address may serve another list now
if (typeof window !== "undefined") window.addEventListener(SETUP_CHANGED, () => cardModels.clear());
const cardRead = (id) => {
  const e = cardModels.get(id);
  if (e && Date.now() - e.at < CARD_MODELS_MS) return e;
  const rec = { at: Date.now(), models: null };
  rec.p = api.get(`/api/ai/models/${id}`).then((r) => { if (r.data?.error) throw new Error(r.data.error); rec.models = r.data?.models || []; return rec.models; })
    .catch(() => { if (cardModels.get(id) === rec) cardModels.delete(id); return null; });   // ...a failed read is not kept
  cardModels.set(id, rec);
  return rec;
};
export function useCardModels(connectors = [], on = true) {
  const key = on ? [...new Set(connectors.filter(Boolean).map(String))].sort().join(",") : "";
  const held = () => Object.fromEntries((key ? key.split(",") : []).map((id) => [id, cardModels.get(id)?.models]).filter(([, m]) => m));
  const [live, setLive] = useState(held);
  useEffect(() => {
    setLive(held());
    if (!key) return;
    let ok = true;
    for (const id of key.split(",")) cardRead(id).p.then((m) => ok && m && setLive((x) => (x[id] === m ? x : { ...x, [id]: m })));
    return () => { ok = false; };
  }, [key]);   // eslint-disable-line react-hooks/exhaustive-deps
  return live;
}
export const useModels = (connector, on = true) => useCardModels([connector], on)[String(connector)] || null;

// `owed`: a box that must name a model and names none - its list opens by itself once read, and a list of exactly one is that one
export default function ModelPick({ value, models, connector, ready = true, disabled, placeholder, label, ai, onSave, width = 260, owed = false }) {
  const live = useModels(connector, ready);
  const list = live?.length ? live : (models || []).map(idOf).filter(Boolean);
  const [v, setV] = useState(value || "");
  const [open, setOpen] = useState(false);
  useEffect(() => setV(value || ""), [value]);
  useEffect(() => { if (!owed || value || !live?.length) return; if (live.length === 1) onSave(live[0]); else setOpen(true); }, [owed, live]);  // eslint-disable-line react-hooks/exhaustive-deps
  const commit = (next) => { const id = idOf(next); if (id !== (value || "")) onSave(id); };
  const name = (o) => { const m = (models || []).find((x) => idOf(x) === o); return (typeof m === "object" && m?.label) || o || ""; };
  const off = offList(value, live);
  return (
    <Box>
      <Autocomplete freeSolo={!list.length} forcePopupIcon openOnFocus size="small" open={open} onOpen={() => setOpen(true)} onClose={() => setOpen(false)} options={list} value={v || null} disabled={!ready || !!disabled}
        getOptionLabel={name} onInputChange={(_e, next) => !list.length && setV(next)}
        onChange={(_e, next) => { setV(idOf(next)); commit(next); }} onBlur={() => !list.length && commit(v)}
        sx={{ minWidth: `min(100%, ${width}px)` }} renderInput={(p) => <TextField {...p} label={label} placeholder={placeholder}
          sx={{ bgcolor: "var(--tq-panel, #fff)" }} inputProps={{ ...p.inputProps, style: { fontSize: 12.5 } }} />} />
      {off && <Typography variant="caption" data-tq-model-off-list="" sx={{ color: FAINT, display: "block", mt: 0.5, maxWidth: width + 80 }}>
        {`${value} is not a model ${ai || "this AI"} lists - pick one of its own.`}</Typography>}
    </Box>
  );
}
