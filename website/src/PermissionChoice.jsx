import React, { useRef, useState } from "react";
import { Box } from "@mui/material";

// Only a server-issued scope can be saved. Keep the opt-in on the review the owner saw.
export function usePermissionChoice(id, offer) {
  const [selected, select] = useState("");
  const key = offer?.signature && id ? String(id) + "/" + offer.signature : "";
  const checked = !!key && key === selected;
  // Keep only the label for layout. An expired offer must never authorize a later press.
  const seen = useRef(null);
  if (key) seen.current = { id, label: offer.label };
  const label = key ? offer.label : seen.current?.id === id ? seen.current?.label : null;
  return {
    payload: verb => checked && verb === "approve" ? { always: true } : {},
    field: (disabled, settled = false) => label ? <Box component="label" data-tq-save-permission={settled || !key ? undefined : ""}
      sx={{ display: "flex", visibility: settled || !key ? "hidden" : "visible", gap: 0.75, alignItems: "baseline", fontSize: 12.5, lineHeight: 1.4, overflowWrap: "anywhere", py: 0.5 }}>
      <input type="checkbox" disabled={!!disabled || settled || !key} checked={checked} onChange={e => select(e.target.checked ? key : "")} />
      <span>Always allow across tasks &mdash; {label}</span>
    </Box> : null,
  };
}
