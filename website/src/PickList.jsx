// A SHORT PICK LIST (2026-12-29): a few pickers were still the browser's own list, with its own arrow, height and menu, beside the app's Select
// everywhere else. One small Select in the app's look: `options` are { value, label, disabled }, `onPick` gets the value itself. A press in its
// menu is the menu's - it reaches a row or a card it stands on through React, so it stops here. `native`: the same box over the browser's own menu
import React from "react";
import { MenuItem, Select } from "@mui/material";
import { selSx } from "./theme.jsx";

export default function PickList({ value, options, onPick, disabled = false, name, native = false, height = 28, sx, ...rest }) {
  return <Select size="small" native={native} displayEmpty value={value} disabled={disabled} onChange={(e) => onPick(e.target.value)} onClick={(e) => e.stopPropagation()}
    {...(native ? { inputProps: { "aria-label": name } } : { SelectDisplayProps: { "aria-label": name } })} MenuProps={{ onClick: (e) => e.stopPropagation(), slotProps: { paper: { sx: { maxHeight: 340 } } } }}
    sx={{ ...selSx, borderRadius: 1, height, minWidth: 0, maxWidth: "100%", "& .MuiSelect-select": { py: 0, pl: 1.25, ...(native ? { height } : {}) }, "& .MuiSelect-icon": { fontSize: 18 }, ...sx }} {...rest}>
    {options.map((o) => native ? <option key={o.value} value={o.value} disabled={!!o.disabled}>{o.label}</option> : <MenuItem key={o.value} value={o.value} disabled={!!o.disabled}>{o.label}</MenuItem>)}
  </Select>;
}
