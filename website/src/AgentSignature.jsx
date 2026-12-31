import React, { useEffect, useRef, useState } from "react";
import { Box, Button, Chip, TextField, Typography } from "@mui/material";
import { colors, crew, outfits, renderMascot } from "../../site/email/mascots.js";
import { BORDER, BRAND, DIM, INK, PANEL } from "./theme.jsx";

function Portrait({ pet, size = 32, look = crew[pet][3], tone = crew[pet][4] }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    if (!window.URL.createObjectURL) return;
    let live = true, url;
    renderMascot(`${pet}/${look}-${tone}.gif`).then((blob) => {
      if (live) setSrc(url = window.URL.createObjectURL(blob));
    });
    return () => { live = false; if (url) window.URL.revokeObjectURL(url); };
  }, [pet, look, tone]);
  return <img alt="" src={src || undefined} width={size} height={size} style={{ display: "block", imageRendering: "pixelated" }} />;
}

export function SignatureTable({ table, pet, agent, first, base, look, tone }) {
  const accent = colors[tone];
  const [title, ...details] = base.split("\n");
  const lead = first || !base;
  return (
      <table ref={table} role="presentation" cellPadding="0" cellSpacing="0" style={{ borderCollapse: "collapse", width: "auto", maxWidth: "100%" }}>
        <tbody><tr>
          <td style={{ paddingRight: 12 }}><Portrait pet={pet} look={look} tone={tone} size={84} /></td>
          <td style={{ paddingLeft: 14, borderLeft: "2px solid " + accent, font: "13px/19px Arial,sans-serif", color: "#474960", overflowWrap: "anywhere" }}>
            <div style={{ fontSize: 19, lineHeight: "24px", fontWeight: 700, color: "#23233c" }}>{lead ? agent : title}</div>
            {!lead && details.map((line, i) => <div key={i}>{line}</div>)}
            <div style={{ fontWeight: 600, color: accent }}>
              {!lead && `Drafted with ${agent}, my `}
              <a href="https://taskuary.com" target="_blank" rel="noopener noreferrer"
                style={{ color: accent, textDecoration: "underline" }}>Taskuary</a> AI assistant
            </div>
            {lead && base && base.split("\n").map((line, i) => <div key={i}>{line}</div>)}
          </td>
        </tr></tbody>
      </table>
  );
}

function SignaturePreview({ pet, agent, first, base, plain, look, tone, saved = false, bare = false, children }) {
  const [animated, setAnimated] = useState(true);
  const table = useRef(null);
  const [status, setStatus] = useState("");
  useEffect(() => { setStatus(""); }, [plain, pet, look, tone]);
  const copy = async () => {
    try {
      const html = table.current.cloneNode(true);
      // Local blob URLs only work inside this window. Use the public mascot for email clients.
      html.querySelector("img").src = `https://taskuary.com/email/${pet}/${look}-${tone}.gif`;
      await navigator.clipboard.write([new window.ClipboardItem({
        "text/html": new Blob([html.outerHTML], { type: "text/html" }),
        "text/plain": new Blob([plain], { type: "text/plain" }),
      })]);
      setStatus("Signature copied");
    } catch { setStatus("Allow clipboard access and try again."); }
  };
  return <>
    <Box data-saved-animation={saved ? "" : undefined} sx={{ display: "grid", gridTemplateRows: saved ? "1fr" : "auto 1fr", minWidth: 0, gap: 1.5,
      "@container signature (max-width: 955px)": { gridColumn: "1 / -1" } }}>
    {!saved && <Box sx={heading}>Preview
      <Box sx={{ display: "flex", gap: 0.5 }}>
        {["Animated", "Plain text"].map((label, i) => <Chip key={label} label={label} size="small" clickable
          aria-pressed={animated === !i} color={animated === !i ? "primary" : "default"} onClick={() => setAnimated(!i)} />)}
      </Box>
    </Box>}
    <Box sx={{ bgcolor: animated ? "#fff" : PANEL, px: 2, py: 1.5, display: "grid", alignItems: "center", minHeight: saved ? 84 : 142,
      minWidth: 0, gridTemplateColumns: "minmax(0,1fr)", borderRadius: 2, border: `1px solid ${BORDER}` }}>
      {!saved && <Box data-tq-signature-preview="" hidden={animated} sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere", fontSize: 13 }}>{plain}</Box>}
      <Box hidden={!animated}>
      <SignatureTable table={table} pet={pet} agent={agent} first={first} base={base} look={look} tone={tone} />
      </Box>
    </Box>
    </Box>
    <Box sx={{ gridColumn: "1 / -1", borderTop: `1px solid ${BORDER}`, pt: 1.5, display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center",
      "@container signature (max-width: 700px)": { display: "grid", gridTemplateColumns: "auto 1fr",
        "& > [role=status], & > [role=alert], & > button:last-child": { gridColumn: "1 / -1" } } }}>
      <Typography role="status" sx={{ fontSize: 12.5, color: DIM, flex: "1 1 265px" }}>
        {status || (bare ? "This goes under the emails your agents write. You see it on each one before it is sent." : "Check the animated signature on the email card before sending.")}
      </Typography>
      {children}
      {!bare && <Button size="small" variant="outlined" onClick={copy}>Copy animated signature</Button>}
    </Box>
  </>;
}

const heading = { display: "flex", justifyContent: "space-between", alignItems: "center", minHeight: 24, fontSize: 13, fontWeight: 600 };
// Only the artwork is local. The name and contact details stay in the signature.
const styleKey = "taskuary.signature.artwork";
function readArtwork() {
  try {
    const art = JSON.parse(localStorage.getItem(styleKey));
    if (art && Object.hasOwn(crew, art.pet) && outfits.includes(art.look) && Object.hasOwn(colors, art.tone)) return art;
  } catch { /* storage is optional */ }
  return null;
}
// Recognize only our own credit lines so changing mascots doesn't stack signatures.
const credit = /^(?:Drafted with (.+), my Taskuary AI assistant|Prepared by (.+) · Taskuary AI assistant)$/;
export function cardArtwork(footer, art = readArtwork()) {
  if (!footer) return null;
  const lines = footer.split(/\r?\n/);
  const first = lines[0].match(credit)?.[2];
  const agent = first || lines.at(-1).match(credit)?.[1];
  if (!agent) return null;
  const named = Object.keys(crew).find((key) => crew[key][0] === agent);
  const saved = art && (art.custom || art.pet === named) ? art : null;
  const pet = saved?.pet || named || "pip";
  return { agent, first: !!first, base: (first ? lines.slice(1) : lines.slice(0, -1)).join("\n").trim(),
    pet, look: saved?.look || crew[pet][3], tone: saved?.tone || crew[pet][4] };
}
const fields = { person: "Your name", role: "Job title", org: "Company", email: "Email", phone: "Phone", site: "Website" };

function personalDetails(block, profile) {
  if (!block) return { person: profile.name, role: profile.role, org: profile.org };
  const lines = block.split("\n");
  const details = { person: lines.shift() };
  const extra = [];
  for (const line of lines) {
    if (!details.email && !details.phone && /^\S+@\S+ · .+$/.test(line)) [details.email, details.phone] = line.split(" · ", 2);
    else if (!details.email && /^\S+@\S+$/.test(line)) details.email = line;
    else if (!details.phone && /^\+?[\d ()-]{6,}$/.test(line)) details.phone = line;
    else if (!details.site && /^(https?:\/\/|www\.|[\w-]+\.\w+\b)/i.test(line)) details.site = line;
    else if (!details.role && !details.org && line.includes(" · ")) {
      const [role, ...org] = line.split(" · ");
      details.role = role;
      details.org = org.join(" · ");
    } else if (line === profile.org && !details.org) details.org = line;
    else extra.push(line);
  }
  details.extra = extra.join("\n");
  return details;
}

// ONE SIGNATURE ON THE SCREEN (the owner, 2026-12-31, on "Is this you?": "why 2 signatures?"): the box to type in (`plain`), or the one with the agent in it as
// it will look - never the same lines twice. `bare`: setup's, without what is only for pasting it somewhere else
export default function AgentSignature({ value, profile = {}, onUse, disabled, children, plain = null, bare = false }) {
  const [open, setOpen] = useState(false);
  const [pet, setPet] = useState("pip");
  const [outfit, setOutfit] = useState("");
  const [color, setColor] = useState("");
  const look = outfit || crew[pet][3], tone = color || crew[pet][4];
  const [name, setName] = useState("");
  const [first, setFirst] = useState(false);
  const [details, setDetails] = useState({});
  const [art, setArt] = useState(readArtwork);
  const applied = useRef(null);
  const lines = (value || "").trim().split(/\r?\n/);
  const top = lines[0].match(credit), bottom = lines.at(-1).match(credit);
  const savedAgent = top?.[2] || bottom?.[1];
  const namedPet = Object.keys(crew).find((key) => crew[key][0] === savedAgent);
  const savedArt = art && (art.custom || art.pet === namedPet) ? art : null;
  const savedPet = savedArt?.pet || namedPet || "pip";
  const block = lines.slice(top ? 1 : 0, bottom ? -1 : undefined).join("\n").trim();
  const join = (parts, separator) => parts.map((s) => s?.trim()).filter(Boolean).join(separator);
  const contacts = join([details.email, details.phone], details.extra?.trim() ? " · " : "\n");
  const base = join([details.person, join([details.role, details.org], " · "), contacts, details.site, details.extra], "\n");
  const start = () => {
    const saved = applied.current?.preview === value ? applied.current : null;
    setPet(savedAgent ? savedPet : "pip");
    setName(savedAgent || "Pip");
    setFirst(Boolean(top?.[2]));
    setDetails(saved?.details || personalDetails(block, top || bottom ? {} : profile));
    setColor(savedAgent && savedArt?.tone || "");
    setOutfit(savedAgent && savedArt?.look || "");
    setOpen(true);
  };
  if (!open && savedAgent) return <SignaturePreview saved bare={bare} pet={savedPet} agent={savedAgent} first={!!top?.[2]}
    base={block} plain={value} look={savedArt?.look || crew[savedPet][3]} tone={savedArt?.tone || crew[savedPet][4]}>
    {children}
    <Button size="small" disabled={disabled} onClick={() => onUse(block)}>{`Remove ${savedAgent}`}</Button>
    <Button size="small" variant="contained" disableElevation disabled={disabled} onClick={start}>{bare ? "Edit signature" : "Edit agent signature"}</Button>
  </SignaturePreview>;
  if (!open) return <>{plain}<Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
    <Button size="small" disabled={disabled} onClick={start} sx={{ gap: 0.75 }}>
      <Portrait pet="pip" />{bare ? "Add your agent to it" : "Create an agent signature"}
    </Button>
    {children}
  </Box></>;

  const agent = name.trim() || crew[pet][0];
  const preview = (first ? `Prepared by ${agent} · Taskuary AI assistant\n${base.trim()}`
    : `${base.trim()}\nDrafted with ${agent}, my Taskuary AI assistant`).trim();
  const rows = preview.split("\n").map((s) => s.trim()).filter(Boolean);
  const tooLong = rows.length > 6 || rows.some((s) => s.length > 70) || rows.join(" / ").length > 300;
  const wrap = { display: "flex", flexWrap: "wrap", gap: 0.75, alignItems: "center" };
  const column = { display: "grid", gap: 1.5, alignContent: "space-between", minWidth: 0 };
  return <Box component="section" data-agent-editor="" aria-label="Agent signature" sx={{ container: "signature / inline-size", color: INK }}>
    <Box sx={{ display: "grid", gridTemplateColumns: "1fr 1fr 1.08fr", gap: 2.25,
      "@container signature (max-width: 955px)": { gridTemplateColumns: "repeat(2,minmax(0,1fr))" },
      "@container signature (max-width: 630px)": { gridTemplateColumns: "minmax(0,1fr)" } }}>
    <Box sx={column}>
      <Box sx={heading}>Your details</Box>
      <Box sx={{ display: "grid", gridTemplateColumns: "repeat(2,minmax(0,1fr))", gap: 1.5 }}>
        {Object.entries(fields).map(([key, label]) => <TextField key={key} size="small" label={label}
          value={details[key] || ""} onChange={(e) => setDetails({ ...details, [key]: e.target.value })}
          InputLabelProps={{ shrink: true }} inputProps={{ "aria-label": label, style: { fontSize: 13 } }} />)}
      </Box>
      <TextField size="small" label="Additional lines (optional)" multiline value={details.extra || ""}
        onChange={(e) => setDetails({ ...details, extra: e.target.value })} />
    </Box>
    <Box sx={{ ...column, containerType: "inline-size" }}>
    <Box sx={heading}>Your agent
    <Box sx={wrap}>
      {["You first", "Agent first"].map((label, i) => <Chip key={label} label={label} size="small" clickable
        aria-pressed={first === !!i} color={first === !!i ? "primary" : "default"} onClick={() => setFirst(!!i)} />)}
    </Box>
    </Box>
    <Box sx={{ display: "grid", gridTemplateColumns: "repeat(6, minmax(0,1fr))", gap: 0.5,
      "@container (max-width: 285px)": { gridTemplateColumns: "repeat(3, minmax(0,1fr))" } }}>
      {Object.entries(crew).map(([key, [label]]) => <Button key={key} size="small" aria-pressed={pet === key}
        variant={pet === key ? "outlined" : "text"} sx={{ flexDirection: "column", textTransform: "none", minWidth: 0, py: 0.5,
          bgcolor: pet === key ? BRAND.tint : undefined }}
        onClick={() => { setPet(key); if (!name.trim() || name === crew[pet][0]) setName(label); }}><Portrait pet={key} />{label}</Button>)}
    </Box>
    <Box sx={wrap}>
      <TextField select size="small" label="Outfit" value={look} SelectProps={{ native: true }}
        onChange={(e) => setOutfit(e.target.value)} sx={{ minWidth: 105, mr: 0.5 }}>
        {outfits.map((key) => <option key={key} value={key}>{key[0].toUpperCase() + key.slice(1)}</option>)}
      </TextField>
      {Object.entries(colors).map(([key, hex]) => <Box key={key} component="button" type="button" aria-label={key}
        aria-pressed={tone === key} title={key} onClick={() => setColor(key)}
        sx={{ cursor: "pointer", bgcolor: hex, width: 22, height: 22, borderRadius: "50%", p: 0, border: 0,
          outline: tone === key ? "2px solid " + hex : undefined, outlineOffset: 2 }} />)}
    </Box>
      <TextField size="small" label="Agent name" placeholder={crew[pet][0]} value={name} onChange={(e) => setName(e.target.value)} inputProps={{ maxLength: 32 }} />
    </Box>
    <SignaturePreview bare={bare} pet={pet} agent={agent} first={first} base={base} plain={preview} look={look} tone={tone}>
    {tooLong && <Typography color="error" role="alert" sx={{ fontSize: 12 }}>Shorten your signature to 6 lines, 70 characters per line and 300 total including separators.</Typography>}
      <Button size="small" onClick={() => setOpen(false)}>Cancel</Button>
      <Button size="small" variant="contained" disableElevation disabled={disabled || tooLong}
        onClick={() => {
          const artwork = { pet, look, tone, custom: agent !== crew[pet][0] };
          setArt(artwork);
          try { localStorage.setItem(styleKey, JSON.stringify(artwork)); } catch { /* keep it for this session */ }
          applied.current = { preview, details };
          onUse(preview); setOpen(false);
        }}>Use signature</Button>
    </SignaturePreview>
    </Box>
  </Box>;
}
