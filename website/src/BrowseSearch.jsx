// THE SEARCH BOX AT THE HEAD OF A PAGE (2026-12-25): Settings, Connections and Hub each drew their own - 48, 34 and 44px high, one with no
// glass, one in small letters - so the page seemed to jump from tab to tab. One box, one height, the one words' size.
// ...AND IT KNOWS ITS PAGE'S FILTER WORDS (the owner, 2026-12-25: "All searches"), suggested under it as they are typed, by the code the search for
// everything uses (searchWords.js, SearchField.jsx). It narrows this page where it stands; the top line's box finds anything from anywhere, and is
// what "/" opens on every page.
import React, { useState } from "react";
import SearchIcon from "@mui/icons-material/Search";
import CloseIcon from "@mui/icons-material/Close";
import { Box } from "@mui/material";
import { SearchLine, WordRows, useWords } from "./SearchField.jsx";
import { FAINT, PANEL } from "./theme.jsx";

const NONE = [];
export function BrowseSearch({ value, onChange, name, words = NONE, onOpen = null, small = false, sx }) {
  const [up, setUp] = useState(false), [at, setAt] = useState(null);
  const change = (v) => { setUp(true); setAt(null); onChange(v); };
  const box = useWords(value, change, words, 8), rows = up ? box.rows : NONE, now = at ?? (box.keyed ? 0 : -1);
  const key = (e) => {
    if (e.nativeEvent?.isComposing) return;
    const n = rows.length;
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && (n || box.rows.length)) { e.preventDefault(); if (!up) setUp(true); else setAt(e.key === "ArrowDown" ? (now + 1) % n : now < 1 ? n - 1 : now - 1); }
    // ...Enter on plain words has nothing to do - the page answered as they were typed - but put the suggestions away
    else if (e.key === "Enter") { e.preventDefault(); if (n && now >= 0) box.pick(rows[now]); else setUp(false); }
    else if (e.key === "Tab" && !e.shiftKey && n && value.trim()) { e.preventDefault(); box.pick(rows[Math.max(now, 0)]); }
    // ...Esc puts the suggestions away first, the words next; with neither it is the page's own
    else if (e.key === "Escape" && (n || value)) { e.preventDefault(); e.stopPropagation(); if (n) setUp(false); else change(""); }
  };
  return (
    <Box sx={{ position: "relative", mt: 1.5, ...sx }} onFocus={() => { setUp(true); onOpen?.(); }} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) { setUp(false); setAt(null); } }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, height: small ? 32 : 36, pl: "11px", pr: 0.5, boxSizing: "border-box", border: "1px solid var(--tq-border-strong, #cbc4b8)", borderRadius: "9px", bgcolor: PANEL, fontSize: 13, transition: "border-color .12s ease",
        "&:hover": { borderColor: "var(--tq-muted, #a39b8e)" }, "&:focus-within": { borderColor: "var(--tq-link, #55697a)" }, "@media (max-width: 599.95px)": { height: 40, fontSize: 16 } }}>
        <SearchIcon aria-hidden sx={{ fontSize: 17, color: FAINT, flexShrink: 0 }} />
        <SearchLine {...box.line} onKeyDown={key} onClick={() => setUp(true)} placeholder={name} aria-label={name} data-tq-browse-search="" role="combobox" aria-expanded={rows.length > 0} aria-autocomplete="list"
          aria-controls="tq-page-words" aria-activedescendant={rows[now] ? `tq-page-word-${now}` : undefined} sx={{ height: 24, "@media (max-width: 599.95px)": { "& input::placeholder": { fontSize: 14 } } }} />
        {!!value && <Box component="button" type="button" aria-label="Clear search" data-tq-search-clear="" onMouseDown={(e) => e.preventDefault()} onClick={() => box.set("")}
          sx={{ display: "flex", p: 0.75, border: 0, bgcolor: "transparent", color: FAINT, cursor: "pointer", borderRadius: "6px", "&:hover": { color: "var(--tq-text, #262521)" } }}><CloseIcon sx={{ fontSize: 15 }} /></Box>}
      </Box>
      {rows.length > 0 && <Box id="tq-page-words" role="listbox" aria-label="Filters" data-tq-page-words="" sx={{ position: "absolute", zIndex: 6, top: "calc(100% + 6px)", left: 0, width: "min(340px, 100%)", maxHeight: 336, overflowY: "auto", py: 0.75, bgcolor: PANEL,
        border: "1px solid var(--tq-lift-edge, #dcd6cd)", borderRadius: "10px", boxShadow: "var(--tq-lift, 0 8px 24px rgba(38,37,33,.14))" }}>
        <WordRows rows={rows} at={now} id="tq-page-word" onPick={box.pick} onHover={setAt} /></Box>}
    </Box>
  );
}
