// WHICH PROFILE IS THIS UNDER (the owner, 2026-11-01 and 2026-11-26): someone who runs a day job, a side business and a personal life
// over the same apps keeps a profile for each, as a browser does. With two or more, a task says which it is under - a quiet word, and
// a picker that moves it - and a connection card says whose account it is. With one, none of this is drawn: the server lists none
// (workstreams.shown). The code's word for a profile is `workstream`.
import React, { useEffect, useState } from "react";
import { Box, Typography } from "@mui/material";
import LayersIcon from "@mui/icons-material/LayersOutlined";
import api from "./api";
import { profileShown } from "./connectorCatalog.js";
import PickList from "./PickList.jsx";
import { BORDER, DIM, FAINT } from "./theme.jsx";

const ALL = { value: "", label: "All profiles" };

let cache = null;          // one read per page load: the list changes only through the setup screen or an Advisor card
export const loadWorkstreams = (fresh = false) => {
  if (!cache || fresh) cache = api.get("/api/workstreams").then(({ data }) => data.data || []).catch(() => { cache = null; return []; });
  return cache;
};
export const useWorkstreams = () => {
  const [xs, setXs] = useState([]);
  useEffect(() => { let live = true; loadWorkstreams().then((d) => live && setXs(d)); return () => { live = false; }; }, []);
  return xs;
};

// the label: the workstream's name, quiet - it is context, not a control
export const WorkstreamLabel = ({ name, slug, sx = {} }) => {
  const xs = useWorkstreams();
  const shown = name || xs.find((w) => w.slug === slug)?.name;
  if (!shown) return null;
  return (
    // ...cut short on a narrow rail it ends in "…" and says its whole name on hover (the owner, 2026-11-08: "this is cut off??") - it was clipped
    // mid-word by the row's edge with nothing to say what it was
    <Box component="span" data-tq-workstream={slug || ""} title={`Profile: ${shown}`}
      sx={{ display: "inline-flex", alignItems: "center", gap: 0.4, fontSize: 11, color: FAINT, border: `1px solid ${BORDER}`,
        borderRadius: 1, px: 0.6, py: 0.05, lineHeight: 1.5, whiteSpace: "nowrap", minWidth: 0, maxWidth: "45%", ...sx }}>
      <LayersIcon sx={{ fontSize: 12, flexShrink: 0 }} />
      <Box component="span" sx={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis" }}>{shown}</Box>
    </Box>
  );
};

// the picker on the task: the workstream it is under, and a select that moves it
export const WorkstreamSelect = ({ taskId, value, onDone }) => {
  const xs = useWorkstreams();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  if (xs.length < 2) return null;
  const pick = async (slug) => {
    setBusy(true); setErr("");
    try { await api.put(`/api/tasks/${taskId}/workstream`, { workstream: slug }); onDone?.(slug); }
    catch (e) { setErr(e?.response?.data?.detail || "Could not move it"); }
    setBusy(false);
  };
  return (
    <Box data-tq-workstream-picker="" sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap", mt: 0.5 }}>
      <LayersIcon sx={{ fontSize: 15, color: DIM }} />
      <Typography variant="caption" sx={{ color: DIM, fontWeight: 600 }}>profile</Typography>
      <PickList name="which profile" value={value?.slug || ""} disabled={busy} onPick={pick} sx={{ maxWidth: 200 }}
        options={[...(value?.slug ? [] : [{ value: "", label: "not placed yet…" }]), ...xs.map((w) => ({ value: w.slug, label: `${w.name}${w.personal ? " (personal)" : ""}` }))]} />
      {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography>}
    </Box>
  );
};

// WHOSE A SKILL IS (the owner, 2026-11-26): one profile's, or every profile's - a task or a mail is offered its own profile's skills and
// the ones left to all. On the skill's row, saved as it is picked; not drawn while there is one profile.
export const SkillProfile = ({ skill, reload }) => {
  const xs = useWorkstreams();
  if (xs.length < 2 || !skill?.slug) return null;
  const pick = async (slug) => { try { await api.put(`/api/skills/${skill.slug}/workstream`, { workstream: slug }); } catch { /* the reload says what stands */ } reload?.(); };
  return (
    <PickList data-tq-skill-profile={skill.slug} name={`${skill.title}: which profile`} value={skill.profile || ""} onPick={pick} sx={{ flexShrink: 0 }}
      options={[ALL, ...xs.map((w) => ({ value: w.slug, label: w.name }))]} />
  );
};

// WHOSE ACCOUNT A CONNECTION IS (the owner, 2026-11-26): one profile's, or every profile's - a task's agent uses its own profile's
// accounts and the ones left to all. Saved as it is picked, like everything on a connection card; not drawn while there is one profile.
export const AccountProfile = ({ conn, reload }) => {
  const xs = useWorkstreams();
  const [err, setErr] = useState("");
  const [picked, setPicked] = useState(null);     // his pick on this card, shown at once (profileShown) - back to the row's own where the save failed
  if (xs.length < 2 || !conn?.ConnectorId) return null;
  const pick = async (slug) => {
    setErr(""); setPicked({ id: conn.ConnectorId, slug });
    try { await api.put(`/api/connectors/${conn.ConnectorId}/workstream`, { workstream: slug }); reload?.(); }
    catch (e) { setPicked(null); setErr(e?.response?.data?.detail || "Could not save it"); }
  };
  return (
    <Box data-tq-account-profile="" sx={{ display: "flex", alignItems: "center", gap: 0.75, mb: 1.75 }}>
      <Typography variant="caption" sx={{ color: DIM }}>Profile</Typography>
      <PickList name="Profile" value={profileShown(conn, picked)} onPick={pick} options={[ALL, ...xs.map((w) => ({ value: w.slug, label: w.name }))]} />
      {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography>}
    </Box>
  );
};
