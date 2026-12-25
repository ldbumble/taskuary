// THE SEARCH BOX AT THE HEAD OF A PAGE (2026-12-25): Settings, Connections and Hub each drew their own - 48, 34 and 44px high, one with no
// glass, one in small letters - so the page seemed to jump from tab to tab. One box, one height, the one words' size.
import React from "react";
import SearchIcon from "@mui/icons-material/Search";
import { Box } from "@mui/material";
import { FAINT, INK, PANEL } from "./theme.jsx";

export const BrowseSearch = ({ value, onChange, name }) => (
  <Box sx={{ position: "relative", mt: 1.5 }}>
    <SearchIcon aria-hidden sx={{ position: "absolute", left: 11, top: 9.5, fontSize: 17, color: FAINT, pointerEvents: "none" }} />
    <Box component="input" type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={`${name}…`} aria-label={name} data-tq-browse-search=""
      sx={{ display: "block", width: "100%", boxSizing: "border-box", height: 36, pl: "36px", pr: 1.25, border: "1px solid var(--tq-border-strong, #cbc4b8)", borderRadius: "9px", fontFamily: "inherit", fontSize: 13,
        color: INK, bgcolor: PANEL, outline: "none", transition: "border-color .12s ease", "&::placeholder": { color: "var(--tq-muted, #767168)", opacity: 1 },
        "&:hover": { borderColor: "var(--tq-muted, #a39b8e)" }, "&:focus": { borderColor: "var(--tq-link, #55697a)" },
        "@media (max-width: 599.95px)": { height: 40, fontSize: 16, "&::placeholder": { fontSize: 14 } } }} />
  </Box>
);
