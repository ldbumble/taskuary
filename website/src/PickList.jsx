// A SHORT PICK LIST (2026-12-29): a few pickers were still the browser's own list, with its own arrow, height and menu, beside the app's Select
// everywhere else. One small Select in the app's look: `options` are { value, label, disabled }, `onPick` gets the value itself. A press in its
// menu is the menu's - it reaches a row or a card it stands on through React, so it stops here
import React from "react";
import { MenuItem, Select } from "@mui/material";
import { selSx } from "./theme.jsx";

export default function PickList({ value, options, onPick, disabled = false, name, height = 28, sx, ...rest }) {
  return <Select size="small" displayEmpty value={value} disabled={disabled} onChange={(e) => onPick(e.target.value)} onClick={(e) => e.stopPropagation()}
    SelectDisplayProps={{ "aria-label": name }} MenuProps={{ onClick: (e) => e.stopPropagation(), slotProps: { paper: { sx: { maxHeight: 340 } } } }}
    sx={{ ...selSx, borderRadius: 1, height, minWidth: 0, maxWidth: "100%", "& .MuiSelect-select": { py: 0, pl: 1.25 }, "& .MuiSelect-icon": { fontSize: 18 }, ...sx }} {...rest}>
    {options.map((o) => <MenuItem key={o.value} value={o.value} disabled={!!o.disabled}>{o.label}</MenuItem>)}
  </Select>;
}
