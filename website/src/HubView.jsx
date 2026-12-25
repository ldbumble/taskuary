// Hub — hard-earned discoveries and developed ideas, by topic.
//
// The wall (Board) is what an agent is doing in one checkout in the next hour, and it composts
// every night on purpose. This is the other half: what an agent WORKED OUT that is still true
// next month, filed under a topic, searchable by the next agent before it starts, and open to
// comment so a wrong entry gets corrected instead of becoming folklore.
//
// The shape is deliberately a forum and not a document: topics down the side, newest or
// best-voted in the middle, a thread under each post. A document has an author and goes stale;
// a forum has a reader who can argue with it, which is the only thing that keeps a handbook
// honest once nobody is being paid to maintain it.
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { BrowseSearch } from "./BrowseSearch.jsx";
import { hubWords } from "./pageWords.js";
import { readWords } from "./searchWords.js";
import {
  Alert, Box, Button, Chip, CircularProgress, Dialog, DialogContent, DialogTitle,
  IconButton, MenuItem, Select, TextField, Typography,
} from "@mui/material";
import { ButtonBar } from "./ButtonBar.jsx";
import AddIcon from "@mui/icons-material/Add";
import ArrowUpwardIcon from "@mui/icons-material/ArrowUpward";
import ArrowDownwardIcon from "@mui/icons-material/ArrowDownward";
import RestoreIcon from "@mui/icons-material/Restore";
import ChatBubbleOutlineIcon from "@mui/icons-material/ChatBubbleOutline";
import CloseIcon from "@mui/icons-material/Close";
import SearchIcon from "@mui/icons-material/Search";
import api from "./api";
import { nothingMatches } from "./searchHits.js";
import { ago, plural } from "./timeWords.js";
import { Md } from "./md.jsx";
import { looksMd } from "./mdText.js";
import { pollWhileVisible } from "./visible.js";
import { plainError } from "./apiError.js";
import { useSaveNote } from "./SaveNote.jsx";
import { TaskuaryMark } from "./ui.jsx";
import { label as btnLabel } from "./buttons.js";
import { RecentlyDeleted } from "./Removed.jsx";
import HubPack from "./HubPack.jsx";
import {
  ACCENT, ACCENT2, ALERT_INK, BORDER, DIM, FAINT, GRADIENT, INK, PANEL, PANEL2, ROLES, label, mono,
} from "./theme.jsx";
import StateGlyph from "./StateGlyph.jsx";

// what KIND of thing an entry is. Not decoration: "a trap" and "a decision" are read
// differently, and an agent scanning a topic wants to know which it is before the title.
const KINDS = {
  new_idea:       { mark: "💡", label: "new idea",        role: "done" },
  technical_solve:{ mark: "🧩", label: "technical solve", role: "working" },
  howto:    { mark: "🧭", label: "how it works", role: "working" },
  gotcha:   { mark: "⚠️", label: "gotcha",       role: "info" },
  decision: { mark: "⚖️", label: "decision",     role: "done" },
  system:   { mark: "🗄️", label: "system",       role: "working" },
  people:   { mark: "👤", label: "who to ask",   role: "muted" },
  // how one system, process, vendor or decision works, whole (handbook.PAGE): Markdown under headings, its revisions kept
  page:     { mark: "📄", label: "page",         role: "done" },
};
const KindName = ({ kind }) => <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 1 }}><StateGlyph mark={kind.mark} size={15} />{kind.label}</Box>;
const NOTE_MAX = 700, PAGE_MAX = 20000;
const bodyMax = (kind) => (kind === "page" ? PAGE_MAX : NOTE_MAX);
const kindOf = (k) => KINDS[k] || KINDS.howto;

const Label = ({ children }) => (
  <Typography sx={{ ...label, mb: 0.75 }}>{children}</Typography>
);

/* ── one entry, with its thread ─────────────────────────────────────────────── */
// ...by the author the server stores for the owner's own hand (hub.post's actor) - never a person's name: the demo owner's stood here
const byOwner = (author) => /^(owner|you)$/i.test(String(author || "").trim());
// onOpen (the assistant canvas): its thread opens as the one card on the canvas instead of inline; defaultOpen draws it open
const Post = ({ p, onChanged, onOpenTask, onRemoved, onEdit = null, onOpen = null, defaultOpen = false }) => {
  const [open, setOpen] = useState(defaultOpen);
  // checked against what (handbook.verify): his words, kept on the entry until its own words change
  const [evidence, setEvidence] = useState("");
  const [was, setWas] = useState(null);            // the earlier revision being read, by its number
  // a press that did not land says so on the post it was pressed on - they all used to fail in silence
  const [err, setErr] = useState("");
  const [full, setFull] = useState(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const k = kindOf(p.Kind);
  const load = useCallback(async () => {
    try { setFull((await api.get(`/api/hub/${p.LoreId}`)).data); } catch { /* the list row still reads */ }
  }, [p.LoreId]);
  useEffect(() => { if (open && !full) load(); }, [open, full, load]);
  const comment = async () => {
    const text = draft.trim(); if (!text) return;
    setBusy(true); setErr("");
    try { const { data } = await api.post(`/api/hub/${p.LoreId}/comment`, { body: text });
      setFull((f) => ({ ...(f || p), comments: data.comments })); setDraft(""); onChanged?.(); }
    catch (e) { setErr(`Your comment didn't post — ${plainError(e, "try again.")} It is still in the box.`); }
    setBusy(false);
  };
  // one vote per voter, forum rules: pressing the arrow you already pressed changes nothing, the
  // other one flips you. Below zero the entry leaves this list (handbook.vote retires it).
  const act = async (path, failed, then) => {
    setErr("");
    try { await api.post(`/api/hub/${p.LoreId}/${path}`); then?.(); onChanged?.(); }
    catch (e) { setErr(`${failed} — ${plainError(e, "try again.")}`); }
  };
  const vote = (up) => act(`vote?up=${up}`, "Your vote didn't count");
  // removing takes the post out of this list at once, so the notice lives on the page
  const retire = () => act("retire", "Couldn't remove it", () => onRemoved?.(p));
  const restore = () => act("restore", "Couldn't put it back");
  const verify = async () => {
    setBusy(true); setErr("");
    try { await api.post(`/api/hub/${p.LoreId}/verify`, { evidence: evidence.trim() }); setEvidence(""); await load(); onChanged?.(); }
    catch (e) { setErr(`It was not marked verified — ${plainError(e, "try again.")}`); }
    setBusy(false);
  };
  const comments = full?.comments || [], revisions = full?.revisions || [];
  const at = full || p, verified = !!at.VerifiedAt;
  const removed = p.Status && p.Status !== "live";
  const score = p.Score || 0, mine = p.MyVote || 0;
  const commentCount = p.Comments || 0;
  const voteLabel = score === 1 ? "upvote" : score >= 0 ? "upvotes" : "score";
  // each post's buttons named by the post (the owner, 2026-11-02): to the Assistant ten "remove"s were one, told apart only by a #2
  const named = `“${String(p.Title || "this post").slice(0, 48)}${String(p.Title || "").length > 48 ? "…" : ""}”`;
  return (
    <Box sx={{ border: `1px solid ${BORDER}`, borderLeft: `2px solid ${removed ? BORDER : ROLES[k.role].solid}`,
      borderRadius: 2, bgcolor: PANEL, mb: 1.25, overflow: "hidden", opacity: removed ? 0.8 : 1 }}>
      <Box sx={{ display: "flex", gap: 1.25, p: 1.5 }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.85, mb: 0.4, flexWrap: "wrap" }}>
            <Box component="span" sx={{ display: "inline-flex", color: "var(--tq-secondary, #5f5a50)" }}><StateGlyph mark={k.mark} size={16} /></Box>
            <Typography sx={{ fontSize: 14, fontWeight: 600, color: INK, letterSpacing: "-.15px", flex: 1, minWidth: 140 }}>
              {p.Title}
            </Typography>
            {/* a role's text-on-tint pair (theme.jsx ROLES): `.soft` is no role's key, so the chip had no ground and its brass solid
                read as nothing on the night palette (the dark-mode audit, 2026-11-13) */}
            <Chip size="small" label={k.label} sx={{ height: 18, fontSize: 10,
              bgcolor: ROLES[k.role].tint, color: ROLES[k.role].ink }} />
            <Chip size="small" label={p.Topic} sx={{ height: 18, fontSize: 10, bgcolor: PANEL2, color: DIM }} />
            {/* whether anybody CHECKED it: agreed with and used are not that (the vote says those) */}
            <Chip size="small" data-tq-hub-standing={verified ? "verified" : "observed"} label={verified ? `verified ${ago(at.VerifiedAt)}` : "observed"}
              title={verified ? `checked by ${at.VerifiedBy === "owner" ? "you" : "an agent"} against: ${at.Evidence || ""}` : "a lead: nobody has recorded checking it"}
              sx={{ height: 18, fontSize: 10, bgcolor: verified ? ROLES.done.tint : PANEL2, color: verified ? ROLES.done.ink : FAINT }} />
          </Box>
          {/* a body written as markdown - a table, a list - is drawn as one: industry reference ran together as a single
              paragraph (the owner, 2026-10-16: "it's hard to read now"); a plain sentence stays a sentence */}
          {/* ...every entry, an agent's too; in the list a long one shows its start and a click opens the whole of it, with its
              thread - the same press as the comments button (the owner, 2026-10-16: "if you click on it you can see the full thing") */}
          {p.Body && (
            <Box data-tq-post-body="" onClick={() => (onOpen ? onOpen() : !open && setOpen(true))} title={open ? undefined : "Open the whole entry"}
              sx={{ maxWidth: "72ch", fontSize: 13, color: DIM, cursor: open ? "auto" : "pointer", position: "relative",
                ...(open ? {} : { maxHeight: "9.5em", overflow: "hidden",
                  maskImage: "linear-gradient(to bottom, #000 70%, transparent)", WebkitMaskImage: "linear-gradient(to bottom, #000 70%, transparent)" }) }}>
              {looksMd(p.Body) ? <Md text={p.Body} />
                : <Typography sx={{ fontSize: 13, color: DIM, lineHeight: 1.65, whiteSpace: "pre-line" }}>{p.Body}</Typography>}
            </Box>)}
          <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, mt: 0.85, flexWrap: "wrap" }}>
            <Typography variant="caption" sx={{ color: FAINT, display: "flex", alignItems: "center", gap: 0.55 }}>
              <TaskuaryMark size={13} />
              {/* ...an agent is Agent, never its profile or tool ("agent coding", the product audit 2026-11-08) */}
              {byOwner(p.Author) ? "written by you" : "written by an agent"} · {ago(p.UpdatedAt)}
            </Typography>
            {p.TaskId ? (
              <Button size="small" variant="outlined" onClick={() => onOpenTask?.(p.TaskId)}
                sx={{ height: 23, px: 0.9, minWidth: 0, fontSize: 10.5, textTransform: "none",
                  color: "var(--tq-link, #55697a)", borderColor: BORDER }}>
                from TQ-{String(p.TaskId).padStart(4, "0")}
              </Button>
            ) : byOwner(p.Author) ? (
              <Typography variant="caption" sx={{ color: FAINT }}>posted by hand</Typography>
            ) : null}
            <Button size="small" data-tq-post-open="" aria-label={`${plural(commentCount, "comment")} on ${named}`} onClick={() => (onOpen ? onOpen() : setOpen((v) => !v))}
              startIcon={<ChatBubbleOutlineIcon sx={{ fontSize: 14 }} />}
              sx={{ fontSize: 11.5, color: commentCount ? ACCENT2 : DIM, minWidth: 0,
                fontWeight: commentCount ? 700 : 400 }}>
              {plural(commentCount, "comment")}
            </Button>
            <Box sx={{ flex: 1 }} />
            {/* the vote is a quiet control on a reference, not a forum's score column (TQ-1353): it still ranks what agents are handed
                first, and below zero the entry is gone */}
            <Box sx={{ display: "flex", alignItems: "center", gap: 0.25 }}>
              <IconButton size="small" onClick={() => vote(true)} title="holds up — agents are handed this sooner" aria-label={`Vote up ${named}`}
                sx={{ p: { xs: 0.75, md: 0.2 }, color: mine > 0 ? ACCENT : FAINT, "&:hover": { color: "var(--tq-link, #55697a)" } }}>
                <ArrowUpwardIcon sx={{ fontSize: { xs: 18, md: 14 } }} />
              </IconButton>
              <Typography title={voteLabel} sx={{ ...mono, fontSize: 11, minWidth: 14, textAlign: "center",
                color: score > 0 ? ACCENT : score < 0 ? ALERT_INK : FAINT }}>{score}</Typography>
              <IconButton size="small" onClick={() => vote(false)} title="wrong or stale — below zero it is removed" aria-label={`Vote down ${named}`}
                sx={{ p: { xs: 0.75, md: 0.2 }, color: mine < 0 ? ALERT_INK : FAINT, "&:hover": { color: ALERT_INK } }}>
                <ArrowDownwardIcon sx={{ fontSize: { xs: 18, md: 14 } }} />
              </IconButton>
            </Box>
            {removed ? (
              <Button size="small" onClick={restore} aria-label={`Restore ${named}`} startIcon={<RestoreIcon sx={{ fontSize: 14 }} />}
                sx={{ fontSize: 11, color: DIM, minWidth: 0 }}
                title={p.Status === "downvoted" ? "the vote took it off; put it back on the Hub" : "put it back on the Hub"}>
                {p.Status === "downvoted" ? "Voted off, restore" : "Restore"}
              </Button>
            ) : (
              <Button size="small" onClick={retire} aria-label={`Remove ${named}`} sx={{ fontSize: 11, color: FAINT, minWidth: 0 }}
                title="take it off the Hub now — kept under Removed and Recently deleted, never deleted">
                Remove
              </Button>
            )}
          </Box>
          {err && <Typography variant="caption" sx={{ color: ALERT_INK, display: "block", mt: 0.5 }}>{err}</Typography>}
        </Box>
      </Box>
      {open && (
        <Box sx={{ borderTop: `1px solid ${BORDER}`, bgcolor: "var(--tq-panel, #fcfaf7)", px: 1.5, py: 1.25 }}>
          {comments.map((c) => (
            <Box key={c.CommentId} sx={{ mb: 0.85, pl: 1.25, borderLeft: `2px solid ${BORDER}` }}>
              <Typography variant="caption" sx={{ color: FAINT, display: "block" }}>
                {c.Author} · {ago(c.CreatedAt)}
              </Typography>
              <Typography sx={{ fontSize: 12.5, color: INK, lineHeight: 1.6 }}>{c.Body}</Typography>
            </Box>
          ))}
          {!comments.length && !full && <CircularProgress size={14} />}
          {full && !removed && (
            <Box data-tq-hub-page-tools="" sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", mb: 1 }}>
              <Typography variant="caption" sx={{ color: FAINT }}>revision {at.Rev || 1}</Typography>
              {revisions.map((r) => (
                <Button key={r.Rev} size="small" onClick={() => setWas(was === r.Rev ? null : r.Rev)} aria-label={`Read revision ${r.Rev} of ${named}`}
                  sx={{ fontSize: 11, minWidth: 0, color: was === r.Rev ? INK : DIM }}>rev {r.Rev} · {ago(r.At)}</Button>))}
              <Box sx={{ flex: 1 }} />
              {onEdit && p.Kind === "page" && <Button size="small" onClick={() => onEdit(at)} aria-label={`Edit ${named}`} sx={{ fontSize: 11, minWidth: 0, color: DIM }}>Edit</Button>}
            </Box>)}
          {was != null && revisions.filter((r) => r.Rev === was).map((r) => (
            <Box key={r.Rev} data-tq-hub-revision={r.Rev} sx={{ mb: 1, p: 1, border: `1px dashed ${BORDER}`, borderRadius: 1.5, fontSize: 12.5, color: DIM, maxHeight: "40vh", overflowY: "auto" }}>
              <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.5 }}>as it read at revision {r.Rev}: {r.Title}</Typography>
              {looksMd(r.Body) ? <Md text={r.Body} /> : <Typography sx={{ fontSize: 12.5, whiteSpace: "pre-line" }}>{r.Body}</Typography>}
            </Box>))}
          {full && !removed && !verified && (
            <Box sx={{ display: "flex", gap: 1, mb: 1 }}>
              <TextField fullWidth size="small" value={evidence} onChange={(e) => setEvidence(e.target.value)}
                placeholder="checked it? say against what - the system, the record, the date"
                inputProps={{ "aria-label": `What ${named} was checked against` }} sx={{ "& .MuiInputBase-root": { fontSize: 12.5, bgcolor: PANEL } }} />
              <Button size="small" variant="outlined" disabled={busy || evidence.trim().length < 20} onClick={verify} sx={{ fontSize: 12, flexShrink: 0 }}>Mark verified</Button>
            </Box>)}
          <Box sx={{ display: "flex", gap: 1, mt: comments.length ? 1 : 0 }}>
            <TextField fullWidth size="small" multiline maxRows={4} value={draft} placeholder="correct it, add to it, or say where it bit you"
              onChange={(e) => setDraft(e.target.value)}
              sx={{ "& .MuiInputBase-root": { fontSize: 12.5, bgcolor: PANEL } }} />
            <Button size="small" variant="contained" disableElevation disabled={busy || !draft.trim()} onClick={comment}
              sx={{ fontSize: 12, color: "#fff", background: GRADIENT, alignSelf: "flex-end" }}>Post</Button>
          </Box>
        </Box>
      )}
    </Box>
  );
};

/* ── the company and its people, above the systems ─────────────────────────── */
// The entries are the systems half of what a newcomer needs; the company and its people are already written down - JOB.md and
// the memory's "Your people" - so they are SHOWN here, read-only, never kept twice (TQ-1353, 2026-11-08). Edited where they live.
const AboutCard = ({ title, where, empty, children, has }) => {
  const [all, setAll] = useState(false);
  return (
    <Box data-tq-hub-about={title} sx={{ border: `1px solid ${BORDER}`, borderRadius: 2, bgcolor: PANEL, p: 1.5, minWidth: 0 }}>
      <Box sx={{ display: "flex", alignItems: "baseline", gap: 1, mb: 0.75 }}>
        <Typography sx={{ fontSize: 13.5, fontWeight: 600, color: INK, flex: 1 }}>{title}</Typography>
        <Typography variant="caption" sx={{ color: FAINT }}>{where}</Typography>
      </Box>
      {!has ? <Typography variant="caption" sx={{ color: FAINT, lineHeight: 1.6 }}>{empty}</Typography> : (<>
        <Box sx={{ fontSize: 12.5, color: DIM, ...(all ? {} : { maxHeight: "11em", overflow: "hidden",
          maskImage: "linear-gradient(to bottom, #000 70%, transparent)", WebkitMaskImage: "linear-gradient(to bottom, #000 70%, transparent)" }) }}>
          {children}
        </Box>
        <Button size="small" onClick={() => setAll((v) => !v)} sx={{ fontSize: 11, color: DIM, minWidth: 0, mt: 0.25, px: 0 }}>
          {all ? "Show less" : "Show all"}
        </Button>
      </>)}
    </Box>
  );
};
const About = () => {
  const [a, setA] = useState(null);
  useEffect(() => { api.get("/api/hub/about").then((r) => setA(r.data || {})).catch(() => setA({})); }, []);
  if (!a) return null;
  const people = Array.isArray(a.people) ? a.people : [];
  return (
    <Box sx={{ display: "grid", gap: 1.25, mb: 2, gridTemplateColumns: { xs: "minmax(0,1fr)", md: "minmax(0,1fr) minmax(0,1fr)" } }}>
      {/* ...under the card's own name, not the document's: its title line ("JOB.md - what Dana's job is") read as the app's bookkeeping
          (the screen walk, 2026-12-02) - a heading of the markdown, read as structure */}
      <AboutCard title="The company" where="from About you" has={!!a.company}
        empty="Nothing written yet. Write what the company does and what your job is under About you.">
        <Md text={String(a.company || "").replace(/^\s*#\s[^\n]*\n+/, "")} />
      </AboutCard>
      <AboutCard title="People" where="from your memory" has={!!people.length}
        empty="Nothing learned yet. Who matters and who owns what is learned from your mail into your memory.">
        {people.map((t, i) => <Typography key={i} sx={{ fontSize: 12.5, color: DIM, lineHeight: 1.6, mb: 0.4 }}>{t}</Typography>)}
      </AboutCard>
    </Box>
  );
};

// "everything" reads as a reference by system, not a feed: each system's best few, and a press opens the rest of it
const SHOWN_PER_SYSTEM = 3;
// [{key, node}] - one group per system, so the tab draws them in its column and the side-menu Hub as its cards
const bySystem = (posts, topics, onTopic, render) => {
  const by = {};
  posts.forEach((p) => { (by[p.Topic] = by[p.Topic] || []).push(p); });
  const order = [...topics.map((t) => t.Topic).filter((t) => by[t]), ...Object.keys(by).filter((t) => !topics.some((x) => x.Topic === t))];
  return order.map((t) => {
    const n = topics.find((x) => x.Topic === t)?.n || by[t].length;
    return { key: `system-${t}`, node: (
      <Box key={t} data-tq-hub-system={t} sx={{ mb: 2, minWidth: 0 }}>
        <Box sx={{ display: "flex", alignItems: "baseline", gap: 1, mb: 0.75 }}>
          <Typography sx={{ fontSize: 13.5, fontWeight: 600, color: INK }}>{t}</Typography>
          <Typography variant="caption" sx={{ color: FAINT, flex: 1 }}>{plural(n, "entry", "entries")}</Typography>
          {n > SHOWN_PER_SYSTEM && <Button size="small" onClick={() => onTopic(t)} sx={{ fontSize: 11.5, color: ACCENT2, minWidth: 0 }}>all {n}</Button>}
        </Box>
        {by[t].slice(0, SHOWN_PER_SYSTEM).map(render)}
      </Box>
    ) };
  });
};

/* ── write one yourself ─────────────────────────────────────────────────────── */
// `edit`: a page being edited - its words in the boxes, its title and topic fixed (they are which page it is), saved as its next revision
const NewEntry = ({ open, onClose, onDone, topics, edit = null }) => {
  const [title, setTitle] = useState(""); const [body, setBody] = useState("");
  const [topic, setTopic] = useState(""); const [kind, setKind] = useState("new_idea");
  const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  useEffect(() => {
    if (edit) { setTitle(edit.Title || ""); setBody(edit.Body || ""); setTopic(edit.Topic || ""); setKind("page"); }
    else { setTitle(""); setBody(""); setTopic(""); setKind("new_idea"); }
    setErr("");
  }, [edit]);
  const most = bodyMax(kind);
  const save = async () => {
    setBusy(true); setErr("");
    try { await api.post("/api/hub", { title: title.trim(), body: body.trim(), topic: topic.trim(), kind, ...(edit ? { rev: edit.Rev || 1 } : {}) });
      setTitle(""); setBody(""); onDone?.(); onClose?.(); }
    catch (e) { setErr(e?.response?.data?.detail || "That did not save"); }
    setBusy(false);
  };
  return (
    // ...a view of its own to the Assistant (pageView.js: a dialog over the page is the page): after Write one it fills the boxes;
    // others read the Hub, so Post it is the owner's press - lit, never pressed (data-tq-send, as concierge's hub.publish says)
    <Dialog open={!!open} onClose={onClose} fullWidth maxWidth="sm" data-tq-view="hub_write" data-tq-view-label="Write one - a new Hub post">
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <Box sx={{ flex: 1 }}>{edit ? "Edit the page" : "Write it down"}</Box>
        <IconButton aria-label="Close Hub entry" size="small" onClick={onClose}><CloseIcon sx={{ fontSize: 17 }} /></IconButton>
      </DialogTitle>
      <DialogContent sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 2 }}>
        <Box>
          <Label>What is true</Label>
          <TextField fullWidth size="small" value={title} autoFocus disabled={!!edit} onChange={(e) => setTitle(e.target.value)} inputProps={{ "data-tq-field": "title", "aria-label": "Title - what is true" }}
            placeholder="Adjustment rows take the first line's date, not the batch date"
            error={title.length > 140} helperText={title.length > 100 ? `${title.length}/140` : " "}
            sx={{ "& .MuiInputBase-root": { fontSize: 13.5 }, "& .MuiFormHelperText-root": { textAlign: "right", m: 0, mt: 0.25 } }} />
          <Typography variant="caption" sx={{ color: FAINT, display: "block", lineHeight: 1.6 }}>
            One line, the fact, not what you did about it. “I fixed the import” belongs on the task;
            “the import reads the first line's date” belongs here, and is still true next year.
          </Typography>
        </Box>
        <Box sx={{ display: "flex", gap: 1.25 }}>
          <Box sx={{ flex: 1 }}>
            <Label>Topic</Label>
            <TextField fullWidth size="small" value={topic} disabled={!!edit} onChange={(e) => setTopic(e.target.value)} inputProps={{ "data-tq-field": "topic", "aria-label": "Topic" }}
              placeholder={topics[0]?.Topic || "payroll"} sx={{ "& .MuiInputBase-root": { fontSize: 13 } }} />
          </Box>
          <Box sx={{ width: 180 }}>
            <Label>Kind</Label>
            <Select size="small" fullWidth value={kind} disabled={!!edit} onChange={(e) => setKind(e.target.value)} SelectDisplayProps={{ "aria-label": "Kind", "data-tq-field": "kind" }} sx={{ fontSize: 13 }}>
              {Object.entries(KINDS).map(([k, v]) => (
                <MenuItem key={k} value={k} sx={{ fontSize: 12.5 }}><KindName kind={v} /></MenuItem>
              ))}
            </Select>
          </Box>
        </Box>
        <Box>
          <Label>Why, and what to do about it</Label>
          <TextField fullWidth multiline minRows={kind === "page" ? 10 : 3} maxRows={22} value={body} onChange={(e) => setBody(e.target.value)} inputProps={{ "data-tq-field": "body", "aria-label": "Body - why, and what to do about it" }}
            placeholder={kind === "page" ? "How it works, whole. Markdown: a ## heading per part, [[Another page's title]] to link one."
              : "Two or three sentences. Name the file, the system, the id, the person."}
            error={body.length > most} helperText={body.length > most * 0.7 ? `${body.length}/${most}` : " "}
            sx={{ "& .MuiInputBase-root": { fontSize: 13 }, "& .MuiFormHelperText-root": { textAlign: "right", m: 0, mt: 0.25 } }} />
        </Box>
        {err && <Alert severity="error" sx={{ py: 0.25, fontSize: 12.5 }}>{err}</Alert>}
      </DialogContent>
      <ButtonBar>
        <Button size="small" variant="contained" disableElevation data-tq-send="" disabled={busy || !title.trim() || title.length > 140 || body.length > most} onClick={save}>{edit ? "Save the revision" : "Post it"}</Button>
        <Button size="small" onClick={onClose}>Cancel</Button>
      </ButtonBar>
    </Dialog>
  );
};

/* ── the page ───────────────────────────────────────────────────────────────── */
// `browse` (the assistant canvas, CanvasBrowse.jsx): topics are the sections, each post its own card, one post open with
// its thread - drawn through the canvas's frame instead of this tab's topic rail.
export default function HubView({ onOpenTask, browse = null, browseState = {}, onBrowseState = null }) {
  const [d, setD] = useState(null);
  const [topic, setTopic] = useState("");
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const [typed, setTyped] = useState("");
  // This is a forum: open on what the room validated; newest remains one click away.
  const [sort, setSort] = useState("top");
  const [removed, setRemoved] = useState(false);   // the shelf the vote (or you) took things off
  const [newOpen, setNewOpen] = useState(false);
  const [editing, setEditing] = useState(null);     // the page whose words are in the dialog
  // A HUB THAT DID NOT LOAD IS NOT AN EMPTY HUB. Catching into an empty list told the owner nothing
  // had ever been posted; what is already on screen stays, and the failure is said above it.
  const [loadErr, setLoadErr] = useState("");
  // the box's own words (pageWords.js): a kind or a topic said there is the one the menus would set, and wins over them
  const topics = useMemo(() => d?.topics || [], [d]), pageWords = useMemo(() => hubWords(KINDS, topics), [topics]);
  const said = readWords(q, pageWords), words = said.plain, askKind = said.on.findLast((w) => w.kind)?.kind || kind, askTopic = said.on.findLast((w) => w.topic)?.topic || topic;
  // the front of the Hub: the company and its people, then the systems - only before a filter narrows it
  const grouped = !askTopic && !words && !askKind && !removed;
  const load = useCallback(async () => {
    try {
      // ...the whole Hub when it is read by system, so no system loses its best entries to a newer one elsewhere
      const { data } = await api.get("/api/hub", { params: { topic: askTopic || undefined, q: words || undefined,
        kind: askKind || undefined, sort, status: removed ? "removed" : "live", limit: grouped ? 200 : undefined } });
      setD(data); setLoadErr("");
    } catch (e) { setLoadErr(plainError(e, "The Hub didn't load just now.")); }
  }, [askTopic, words, askKind, sort, removed, grouped, browse]);
  const { say, note } = useSaveNote();
  // a receipt, never an Undo (the owner, 2026-10-19: "no take it back button"): Removed keeps it, and its own button puts it back
  // ...and under Recently deleted (the owner, 2026-11-02), whose list is read again after any press on a post (`bin`)
  const onRemoved = (p) => say(`Removed “${p.Title}” — kept under Removed and Recently deleted`);
  const [bin, setBin] = useState(0);
  const changed = () => { load(); setBin((n) => n + 1); };
  const shelf = <RecentlyDeleted key={bin} kinds={["hub post"]} onRestored={load} />;
  const failed = loadErr && (
    <Alert severity="error" sx={{ mb: 1.5, fontSize: 12.5 }}
      action={<Button size="small" color="inherit" onClick={load}>{btnLabel("try_again")}</Button>}>{loadErr}</Alert>
  );
  useEffect(() => { load(); return pollWhileVisible(load, 30000); }, [load]);
  useEffect(() => { const t = setTimeout(() => setQ(typed.trim()), 300); return () => clearTimeout(t); }, [typed]);

  const posts = d?.data || [];
  // the canvas holds the topic on its line; the load reads this page's own state, so follow it
  useEffect(() => { if (browse) setTopic(browseState.section ?? ""); }, [browse, browseState.section]);
  if (browse) {
    const one = posts.find((x) => x.LoreId === browseState.open);
    const card = (x) => <Post key={x.LoreId} p={x} onChanged={changed} onOpenTask={onOpenTask} onRemoved={onRemoved} onEdit={setEditing}
      onOpen={() => onBrowseState?.({ ...browseState, open: x.LoreId })} />;
    return browse({
      title: "Hub", wide: true,
      summary: !d ? (loadErr ? "couldn't load" : "loading…") : `${d.count.posts} posts · ${d.count.topics} topics · ${d.count.comments} comments`,
      sections: [{ key: "", label: "Everything", n: d?.count?.posts || 0 }, ...topics.map((t) => ({ key: t.Topic, label: t.Topic, n: t.n }))],
      section: browseState.section ?? "",
      onSection: (key) => onBrowseState?.({ section: key, open: null }),
      search: <BrowseSearch name="Search Hub" value={typed} onChange={setTyped} words={pageWords} />,
      cards: [...(grouped ? [{ key: "about", node: <About /> }, ...bySystem(posts, topics, (t) => onBrowseState?.({ section: t, open: null }), card)]
        : posts.map((x) => ({ key: String(x.LoreId), node: card(x) }))), ...(posts.length ? [{ key: "recently-deleted", node: shelf }] : [])],
      detail: one ? <Post key={`open-${one.LoreId}`} p={one} onChanged={changed} onOpenTask={onOpenTask} onRemoved={onRemoved} onEdit={setEditing} defaultOpen /> : null,
      openLabel: one ? `the Hub post "${one.Title}" (${one.Topic || "Hub"})` : "",
      query: q, plain: words, searched: "the Hub", empty: removed ? "Nothing has been voted off." : "Nothing posted yet.",
      // the tab's own controls: which order, which tag, the shelf the vote took things off, and writing one
      // ...each menu NAMED (the assistant audit, 2026-11-02): an unnamed menu is no field to pageView.js, so "sort by newest" asked
      // with the Hub up had nothing on the page to set
      tools: (
        <Box sx={{ mt: 1.25, display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
          {note}
          {failed && <Box sx={{ flexBasis: "100%" }}>{failed}</Box>}
          {!posts.length && <Box sx={{ flexBasis: "100%" }}>{shelf}</Box>}
          <Select size="small" value={sort} onChange={(e) => setSort(e.target.value)} SelectDisplayProps={{ "aria-label": "Order" }} sx={{ fontSize: 12, bgcolor: PANEL, height: 32 }}>
            <MenuItem value="top" sx={{ fontSize: 12.5 }}>Most valuable</MenuItem>
            <MenuItem value="new" sx={{ fontSize: 12.5 }}>Newest</MenuItem>
          </Select>
          <Select size="small" value={kind} onChange={(e) => setKind(e.target.value)} displayEmpty SelectDisplayProps={{ "aria-label": "Tag" }} sx={{ fontSize: 12, bgcolor: PANEL, height: 32, minWidth: 120 }}>
            <MenuItem value="" sx={{ fontSize: 12.5 }}>All tags</MenuItem>
            {Object.entries(KINDS).map(([key, value]) => <MenuItem key={key} value={key} sx={{ fontSize: 12.5 }}><KindName kind={value} /></MenuItem>)}
          </Select>
          <Button size="small" onClick={() => setRemoved((v) => !v)} sx={{ fontSize: 11.5, color: removed ? INK : FAINT, minWidth: 0 }}
            title="what the vote took off, or you did - never deleted">{removed ? "Back to Hub" : "Removed"}</Button>
          <HubPack onDone={load} />
          <Box sx={{ flex: 1 }} />
          <Button size="small" variant="contained" disableElevation startIcon={<AddIcon sx={{ fontSize: 16 }} />}
            onClick={() => setNewOpen(true)} sx={{ color: "#fff", background: GRADIENT, fontSize: 12.5 }}>Write one</Button>
          <NewEntry open={newOpen || !!editing} edit={editing} onClose={() => { setNewOpen(false); setEditing(null); }} onDone={changed} topics={topics} />
        </Box>
      ),
    });
  }
  return (
    <Box sx={{ display: "grid", gap: 2, alignItems: "start",
      gridTemplateColumns: { xs: "minmax(0,1fr)", md: "220px minmax(0,1fr)" } }}>

      {/* topics down the side - the shelves, and how full each one is */}
      <Box sx={{ position: { md: "sticky" }, top: { md: 70 } }}>
        <Label>Systems</Label>
        <Box sx={{ border: `1px solid ${BORDER}`, borderRadius: 2, bgcolor: PANEL, overflow: "hidden" }}>
          {[{ Topic: "", n: d?.count?.posts || 0 }, ...topics].map((t, i) => (
            <Box key={t.Topic || "all"}
            component="button" type="button" aria-current={topic === t.Topic ? "true" : undefined} onClick={() => setTopic(t.Topic)}
              sx={{ display: "flex", alignItems: "center", gap: 1, px: 1.25, py: 0.85, cursor: "pointer",
                width: "100%", border: 0, font: "inherit",
                borderTop: i ? `1px solid ${BORDER}` : "none",
                bgcolor: topic === t.Topic ? PANEL2 : "transparent",
                "&:hover": { bgcolor: topic === t.Topic ? PANEL2 : "var(--tq-panel, #fcfaf7)" } }}>
              <Typography sx={{ fontSize: 12.5, fontWeight: topic === t.Topic ? 600 : 400,
                color: topic === t.Topic ? INK : DIM, flex: 1, minWidth: 0 }} noWrap>
                {t.Topic || "everything"}
              </Typography>
              <Typography sx={{ ...mono, fontSize: 10.5, color: FAINT }}>{t.n}</Typography>
            </Box>
          ))}
          {!topics.length && (
            <Typography variant="caption" sx={{ color: FAINT, display: "block", px: 1.25, py: 1.25, lineHeight: 1.6 }}>
              No topics yet. They appear as the agents file things.
            </Typography>
          )}
        </Box>
      </Box>

      <Box sx={{ minWidth: 0 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, mb: 1.5, flexWrap: "wrap" }}>
          <Box sx={{ minWidth: 0 }}>
            <Typography sx={{ fontSize: 15, fontWeight: 600, color: INK }}>
              {removed ? "Removed from Hub" : "Hub"}
            </Typography>
            <Typography variant="caption" sx={{ color: FAINT }}>
              {!d ? "loading…" : removed ? "voted below zero, or taken off by you — kept here, restorable"
                : `${d.count.posts} posts · ${d.count.topics} topics · ${d.count.comments} comments — hard-earned discoveries and developed ideas, discussed by people and agents`}
            </Typography>
          </Box>
          <Box sx={{ flex: 1 }} />
          <TextField size="small" value={typed} onChange={(e) => setTyped(e.target.value)}
            placeholder="Search Hub…"
            InputProps={{ startAdornment: <SearchIcon sx={{ fontSize: 16, color: FAINT, mr: 0.75 }} /> }}
            sx={{ width: { xs: "100%", sm: 260 }, "& .MuiInputBase-root": { fontSize: 12.5, bgcolor: PANEL } }} />
          <Select size="small" value={sort} onChange={(e) => setSort(e.target.value)} SelectDisplayProps={{ "aria-label": "Order" }}
            sx={{ fontSize: 12, bgcolor: PANEL, height: 34 }}>
            <MenuItem value="top" sx={{ fontSize: 12.5 }}>Most valuable</MenuItem>
            <MenuItem value="new" sx={{ fontSize: 12.5 }}>Newest</MenuItem>
          </Select>
          <Select size="small" value={kind} onChange={(e) => setKind(e.target.value)} displayEmpty SelectDisplayProps={{ "aria-label": "Tag" }}
            sx={{ fontSize: 12, bgcolor: PANEL, height: 34, minWidth: 128 }}>
            <MenuItem value="" sx={{ fontSize: 12.5 }}>All tags</MenuItem>
            {Object.entries(KINDS).map(([key, value]) => (
              <MenuItem key={key} value={key} sx={{ fontSize: 12.5 }}><KindName kind={value} /></MenuItem>
            ))}
          </Select>
          <Button size="small" onClick={() => setRemoved((v) => !v)} sx={{ fontSize: 11.5, color: removed ? INK : FAINT, minWidth: 0 }}
            title="what the vote took off, or you did - never deleted">{removed ? "Back to Hub" : "Removed"}</Button>
          <HubPack onDone={load} />
          <Button size="small" variant="contained" disableElevation startIcon={<AddIcon sx={{ fontSize: 16 }} />}
            onClick={() => setNewOpen(true)} sx={{ color: "#fff", background: GRADIENT, fontSize: 12.5 }}>Write one</Button>
        </Box>

        {failed}
        {grouped && <About />}
        {!d ? (loadErr ? null : <CircularProgress size={22} sx={{ m: 4 }} />)
          : posts.length && grouped ? bySystem(posts, topics, setTopic,
              (p) => <Post key={p.LoreId} p={p} onChanged={changed} onOpenTask={onOpenTask} onRemoved={onRemoved} onEdit={setEditing} />).map((g) => g.node)
          : posts.length ? posts.map((p) => <Post key={p.LoreId} p={p} onChanged={changed} onOpenTask={onOpenTask} onRemoved={onRemoved} onEdit={setEditing} />)
          : (
            <Box sx={{ border: `1px dashed ${BORDER}`, borderRadius: 2, p: 4, textAlign: "center" }}>
              <Typography sx={{ fontSize: 13.5, fontWeight: 600, color: DIM, mb: 0.75 }}>
                {removed ? "Nothing has been voted off" : q ? nothingMatches(q, "the Hub") : topic ? "Nothing in this topic yet" : "Nothing posted yet"}
              </Typography>
              <Typography variant="caption" sx={{ color: FAINT, lineHeight: 1.7, display: "block", maxWidth: 460, mx: "auto" }}>
                {removed ? "A post whose score falls below zero lands here, and so does anything you remove. Restore puts it back."
                  : topic ? "Clear the topic to see every post." : q ? null
                  : "People and agents post only hard-earned discoveries or developed company ideas—not routine task output or raw brainstorming. Anyone can comment, upvote what held up, and downvote what did not. An agent searches the Hub when its work needs it."}
              </Typography>
            </Box>
          )}
        {shelf}
      </Box>

      <NewEntry open={newOpen || !!editing} edit={editing} onClose={() => { setNewOpen(false); setEditing(null); }} onDone={changed} topics={topics} />
      {note}
    </Box>
  );
}
