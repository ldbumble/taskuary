// BROWSING THE APP IN THE CANVAS (the canvas redesign, docs/superpowers/specs/2026-09-29-assistant-canvas-redesign-design.md):
// Connections, Settings, Reports and Hub are walked by clicks that never wait on a model. One pattern for all four:
//   1. SECTIONS - the sidebar button posts a card of section chips;
//   2. THE LIST - a chip shows that section's cards in a grid;
//   3. ONE - a card hides the rest of its list and opens its real detail in place, with today's controls; Back returns.
// Each view keeps its own data and its own controls - it is handed a `browse` render prop and draws its groups, cards and
// detail through BrowseFrame instead of its tab's rail. Every step is client state: nothing above it in the scroll
// changes, and nothing asks the server for the rail. The open card is the conversation's subject (onOpenCard, in words).
import React, { useEffect, useLayoutEffect, useRef } from "react";
import AddIcon from "@mui/icons-material/Add";
import BarChartIcon from "@mui/icons-material/BarChart";
import PowerOutlinedIcon from "@mui/icons-material/PowerOutlined";
import TravelExploreIcon from "@mui/icons-material/TravelExplore";
import TuneIcon from "@mui/icons-material/Tune";
import { openAppLink } from "./appLinks.js";
import { SIDE_NAV } from "./sideNav.js";
import { Box, Typography, Tabs, Tab, IconButton, useMediaQuery } from "@mui/material";
import { BORDER, DIM, FAINT, INK, PANEL, ROLES } from "./theme.jsx";
import { nothingMatches } from "./searchHits.js";
import { Empty } from "./ui.jsx";
import { lazyView } from "./lazyView.jsx";
// each area is its own chunk, all asked for as soon as this one runs (lazyView): a deep link lands without a second wait
const ConnectorsView = lazyView(() => import("./ConnectorsView.jsx"));
const ReportsView = lazyView(() => import("./ReportsView.jsx"));
const SettingsView = lazyView(() => import("./SettingsView.jsx"));
const HubView = lazyView(() => import("./HubView.jsx"));
import NewSheet from "./NewSheet.jsx";

const tabIcons = { new: AddIcon, reports: BarChartIcon, connections: PowerOutlinedIcon, hub: TravelExploreIcon, settings: TuneIcon };
const chipSx = (on) => ({ height: 30, px: 1.6, borderRadius: 99, border: `1px solid ${on ? "#55697a" : BORDER}`, cursor: "pointer",
  bgcolor: on ? "#55697a" : PANEL, color: on ? "#fff" : "var(--tq-secondary, #4d4a43)", fontFamily: "inherit", fontSize: 12, fontWeight: 600, whiteSpace: "nowrap" });

// MANY SECTIONS ARE ONE ROW ON A PHONE (2026-12-27): Connections' 21 stood in eleven lines and what is connected began at the foot of the screen. The
// row slides under a finger, from edge to edge of its box, and fades out on the side that has more (edges, below) - wide enough that something is
// always fading there: at 375px a narrow fade fell on the gap between two chips, and the row read as two. A mouse in a narrow window has the
// app's bar. A handful of sections (Settings, Reports) wrap as they did, and so does every page on a desk
const MANY = 8, slideSx = { "@media (max-width: 599.95px)": { flexWrap: "nowrap", overflowX: "auto", overscrollBehaviorX: "contain", mx: -2, mt: 1, mb: -0.5, py: 0.5, px: 2,
  maskImage: "linear-gradient(90deg, transparent, rgb(0 0 0 / .65) calc(var(--tq-more-left, 0px) * .3), #000 var(--tq-more-left, 0px), #000 calc(100% - var(--tq-more-right, 56px)), rgb(0 0 0 / .65) calc(100% - var(--tq-more-right, 56px) * .3), transparent)",
  "& > [data-tq-browse-group]": { flexWrap: "nowrap", flexShrink: 0, gap: 0.75 }, "& button": { flexShrink: 0 },
  "@media (pointer: coarse)": { scrollbarWidth: "none", "&::-webkit-scrollbar": { display: "none" } } } };

const FADE = 56, edges = (el) => { const left = el.scrollLeft, right = el.scrollWidth - el.clientWidth - left;
  for (const [k, more] of [["left", left], ["right", right]]) el.style.setProperty(`--tq-more-${k}`, `${Math.max(0, Math.min(FADE, more))}px`); };

// The frame every area draws through. sections: [{key, label, n}]; cards: [{key, title, sub, badge, icon, onOpen}];
// detail: the view's own element for the one open card, or null. `openLabel` names the open card for the assistant. `lands`: the detail brings
// a place inside it into view itself (a search hit's setting, appLinks.focusPlace) - the frame moves nothing, so the press is one move
export function BrowseFrame({ title, area = "", summary, sections: allSections = [], section, onSection, note, cards = [], detail = null,
  openLabel = "", openKey = null, search = null, tools = null, onOpenCard, live = true, empty = null, query = "", plain = "", searched = "", onReopen = null, wide = false, noneAction = null,
  onePage = false, lands = false }) {
  // ONE WAY TO SAY A PAGE'S BOX FOUND NOTHING (verify, 2026-10-20): a page that forgot to pass its own line said "Nothing here." under
  // the words typed - Settings did. `query` is the box's words; while there are any, the frame says it, the way the search does
  const none = String(query || "").trim() ? nothingMatches(query, searched || title) : empty || "Nothing here.";
  // ...and a page with nothing opened on it still says WHERE the owner is: a question typed over the Connections wall went to the
  // assistant with no context at all, and "which AI agent tool do I need for this thing to work" was answered about the app in
  // general (the owner, 2026-10-01: "the open field should be the top of query ... that is current context")
  const sectionLabel = allSections.find((s) => s.key === section)?.label || "";
  const where = `the ${title} page${sectionLabel ? `, ${sectionLabel} section` : ""} - nothing opened on it yet`;
  useEffect(() => { if (live) onOpenCard?.(detail ? openLabel : where); }, [live, detail, openLabel, where, onOpenCard]);
  // a card opened, or a section picked, is brought into view - the conversation above it does not move
  const root = useRef(null), one = useRef(null);
  const opened = !!detail;
  // ...the picker collapses under a CARD opened from a list; a section that IS its one page (About you's You, Phone & chats) keeps its siblings
  const folded = opened && !onePage;
  // ...once per card opened: `openKey` names WHICH card, where openLabel carries its status too - a Connections card's label is its status
  // line, so every switch flipped, Test or reload on it scrolled the page back to the card's top (TQ-1320). Pages without one key on the label
  const which = openKey ?? openLabel;
  const landsAt = useRef(lands); landsAt.current = lands;
  useEffect(() => { if (live && opened && !landsAt.current) one.current?.scrollIntoView({ block: "start", behavior: "smooth" }); }, [live, opened, which]);
  useEffect(() => { if (live && section != null && !landsAt.current) root.current?.scrollIntoView({ block: "start", behavior: "smooth" }); }, [live, section]);
  // ...the lit chip stands in the middle of a row that slides: at once when the page or the whole picker comes up, moved there when it is pressed.
  // Only the row moves, never the page
  // Phones already have a scrollable section row. Limit only the wrapped desktop catalogue.
  const phone = useMediaQuery("(max-width:599.95px)");
  const [expanded, setExpanded] = React.useState(false);
  const compact = !phone && area === "connections" && allSections.length > MANY && !folded;
  const sections = compact && !expanded
    ? allSections.filter((s, i) => i < 4 || s.key === section)
    : allSections;
  const chips = useRef(null), many = sections.length > MANY, lit = useRef(null);
  useLayoutEffect(() => {
    const box = chips.current;
    const place = (behavior) => {
      if (!many || !box) return;
      edges(box);
      const chip = box.querySelector('[aria-pressed="true"]');
      if (!chip || box.scrollWidth <= box.clientWidth + 1) return;
      const a = box.getBoundingClientRect(), b = chip.getBoundingClientRect();
      box.scrollTo({ left: box.scrollLeft + (b.left + b.width / 2) - (a.left + a.width / 2), behavior });
    };
    place(lit.current === folded && !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "smooth" : "auto");
    lit.current = folded;
    // ...and again when the row's own width changes: a phone turned on its side, a window drawn narrow
    if (!many || !box || typeof ResizeObserver === "undefined") return;
    let width = box.clientWidth;
    const seen = new ResizeObserver(() => { if (box.clientWidth !== width) { width = box.clientWidth; place("auto"); } });
    seen.observe(box);
    return () => seen.disconnect();
  }, [many, section, folded, sections.length]);
  return (
    <Box ref={root} data-tq-view-label={detail ? openLabel : where} sx={{ display: "flex", flexDirection: "column", gap: 1.25, scrollMarginTop: "54px" }}>
      {/* 1. sections */}
      <Box sx={{ border: `1px solid ${BORDER}`, borderRadius: "12px", bgcolor: PANEL, px: 2, py: 1.75 }}>
        <Box sx={{ display: "flex", alignItems: "baseline", gap: 1.25, flexWrap: "wrap" }}>
          <Typography component="h2" sx={{ fontSize: 15, fontWeight: 600, color: INK }}>{title}</Typography>
          {!folded && !!summary && <Typography sx={{ fontSize: 12, color: DIM }}>{summary}</Typography>}
        </Box>
        {/* ...A CARD OPEN COLLAPSES THE PICKER (the design walk, 2026-11-20: an open connection card sat under all 21 chips): the box, the page's
            own tools and the other sections step aside, and the lit chip alone stays - pressed, it is the list again */}
        {!folded && search}
        {/* what the tab offered beside its list - Run due now, Write one, the filters: the tab is gone, so it is here */}
        {!folded && tools}
        {/* a note with no list under it yet (a link to something that is gone) is said here, where it is seen */}
        {!!note && section == null && <Typography sx={{ mt: 1.25, fontSize: 12.5, color: "var(--tq-danger, #7a2f3c)", lineHeight: 1.5 }}>{note}</Typography>}
        {!!sections.length && (
          // ...the shelves (each with its count) and the presses that make a new one (none) each a group that wraps as one: "+ New skill"
          // stood alone on a line of its own under the other three (the walk, 2026-11-21)
          <Box ref={chips} onScroll={many ? (e) => edges(e.currentTarget) : undefined} data-tq-browse-chips={many && !folded ? "slides" : ""} sx={{ display: "flex", flexWrap: "wrap", gap: 1, mt: 1.5, ...(many && !folded ? slideSx : {}) }}>
            {/* ...and a group with nothing in it is not drawn: empty, it still took its gap - Settings' chips stood 8px off the page's edge */}
            {[true, false].filter((shelf) => sections.some((s) => (!folded || s.key === section) && (s.n != null) === shelf)).map((shelf) => <Box key={String(shelf)} data-tq-browse-group={shelf ? "shelves" : "new"} sx={{ display: "flex", flexWrap: "wrap", gap: 1 }}>
              {sections.filter((s) => (!folded || s.key === section) && (s.n != null) === shelf).map((s) => (
                <Box key={s.key} component="button" type="button" data-tq-browse-chip={s.key} aria-pressed={section === s.key}
                  onClick={() => onSection(s.key)} sx={{ ...chipSx(section === s.key),
                    ...(!shelf && area === "reports" ? { borderRadius: 1, fontWeight: 600, color: section === s.key ? "#fff" : INK } : {}) }}>
                  {s.label}{s.n != null ? ` · ${s.n}` : ""}
                </Box>
              ))}
            </Box>)}
            {compact && <Box component="button" type="button" aria-expanded={expanded}
              onClick={() => setExpanded((value) => !value)} sx={{ ...chipSx(false), fontWeight: 600 }}>
              {expanded ? "Show fewer" : `All categories (${allSections.length})`}
            </Box>}
          </Box>
        )}
      </Box>

      {/* 3. one - the view's own detail, in place of its list */}
      {detail && (
        <Box ref={one} data-tq-browse-one="" tabIndex={-1} sx={{ scrollMarginTop: "54px", outline: "none", border: `1px solid ${BORDER}`, borderRadius: "12px", bgcolor: PANEL, overflow: "hidden" }}>
          {/* NO BACK CRUMB OVER IT (the design walk, 2026-11-20: four Backs on one screen - the head's arrow, "Back to TQ-...", the bar's Back and
              "< Email" here). The bar's Back is the one: opening a card is a step of the address, so Back returns to the list */}
          <Box sx={{ p: { xs: 1, sm: 1.75 } }}>{detail}</Box>
        </Box>
      )}

      {/* 2. the list */}
      {!detail && section != null && (
        <>
          {!!note && <Typography sx={{ fontSize: 12.5, color: DIM, lineHeight: 1.55, px: 0.5 }}>{note}</Typography>}
          {/* a tab whose list is ROWS (Reports, Hub) keeps them rows - `wide`; cards (Connections, Settings) sit in a grid */}
          <Box sx={{ display: "grid", gap: 1, gridTemplateColumns: wide ? "minmax(0, 1fr)" : { xs: "minmax(0, 1fr)", sm: "repeat(auto-fill, minmax(240px, 1fr))" } }}>
            {cards.map((c) => c.node ? (
              <Box key={c.key} data-tq-browse-card={c.key} sx={{ minWidth: 0 }}>{c.node}</Box>
            ) : (
              <Box key={c.key} component="button" type="button" data-tq-browse-card={c.key} data-tq-ahead={area ? `${area}-card` : undefined} disabled={!c.onOpen} onClick={c.onOpen}
                sx={{ display: "flex", alignItems: "flex-start", gap: 1.25, textAlign: "left", p: 1.5, border: `1px solid ${BORDER}`, borderRadius: "10px",
                  bgcolor: PANEL, cursor: c.onOpen ? "pointer" : "default", fontFamily: "inherit", minWidth: 0, opacity: c.onOpen ? 1 : 0.7,
                  "&:hover": c.onOpen ? { borderColor: "var(--tq-border, #b9c3cb)" } : {} }}>
                {c.icon}
                <Box sx={{ minWidth: 0, flex: 1 }}>
                  <Typography sx={{ fontSize: 13, fontWeight: 600, color: INK, lineHeight: "20px", overflowWrap: "anywhere" }}>{c.title}</Typography>
                  {!!c.sub && <Typography sx={{ fontSize: 11.5, color: DIM, lineHeight: 1.45, display: "-webkit-box", WebkitLineClamp: 2,
                    WebkitBoxOrient: "vertical", overflow: "hidden" }}>{c.sub}</Typography>}
                  {/* what it stands at, a line each: the name on the left, the value on the right edge - every card's values in one column to run an eye down */}
                  {!!c.facts?.length && <Box component="span" data-tq-browse-facts="" sx={{ display: "grid", gap: "3px", mt: 0.75 }}>
                    {c.facts.map((f) => <Box key={f.label} component="span" sx={{ display: "flex", gap: 1.5, justifyContent: "space-between", fontSize: 12, lineHeight: "18px", minWidth: 0 }}>
                      <Box component="span" sx={{ color: DIM, flexShrink: 0 }}>{f.label}</Box>
                      <Box component="span" title={f.value || undefined} sx={{ color: INK, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{f.value}</Box>
                    </Box>)}</Box>}
                </Box>
                {!!c.badge && <Box component="span" sx={{ flexShrink: 0, fontSize: 11, fontWeight: 600, color: c.badgeInk || FAINT }}>{c.badge}</Box>}
              </Box>
            ))}
            {!cards.length && <Box data-tq-browse-empty="" sx={{ gridColumn: "1 / -1" }}><Empty words={none} /></Box>}
            {/* ...and what the page offers when the words typed found nothing (Connections: Request <name>) */}
            {!cards.length && String(query || "").trim() && noneAction && <Box sx={{ px: 1, pb: 1, mt: -2, gridColumn: "1 / -1" }}>{noneAction}</Box>}
            {/* ...and the way on from a page that has nothing: the same words, asked of the whole app */}
            {!cards.length && !!plain && <Box component="button" type="button" data-tq-search-on="" onClick={() => openAppLink(`#search=${encodeURIComponent(plain)}`)}
              sx={{ gridColumn: "1 / -1", justifySelf: "center", mx: 1, mt: noneAction ? 0.5 : -2, p: 0, border: 0, bgcolor: "transparent", font: "inherit", fontSize: 12.5, color: "var(--tq-link, #55697a)", cursor: "pointer", "&:hover": { textDecoration: "underline" } }}>Search everything for “{plain}”</Box>}
          </Box>
        </>
      )}
    </Box>
  );
}

// a card with no open detail says so: an earlier card's subject must not stay "this" in the conversation's words
const NoSubject = ({ onOpenCard }) => { useEffect(() => { onOpenCard?.(null); }, [onOpenCard]); return null; };

// One browse card on the chat line: which area, and its state ({section, open}) - the view keeps the rest.
// `live` is false once a newer browse card is posted, so only one detail is ever mounted.
export default function CanvasBrowse({ area, savedNew, onTab, state, onState, live, onOpenCard, onNavigate, onOpenTask, onReopen, onClose }) {
  const frame = (props) => <BrowseFrame {...props} area={area} live={live} onOpenCard={onOpenCard} onReopen={onReopen} />;
  const common = { browse: frame, browseState: state, onBrowseState: onState };
  // THE OPEN TAB STANDS WHOLE IN ITS ROW: Material scrolls it in, then its two arrows come up and take the room - on a phone Settings was a sliver of
  // green at the edge. Once they are up, whatever is still cut comes in
  const row = useRef(null);
  useEffect(() => {
    const bring = (again) => {
      const box = row.current?.querySelector(".MuiTabs-scroller");
      // Arrow keys move focus before Enter selects a tab. Keep that focus visible while the arrows settle.
      const focused = box?.querySelector('[role="tab"]:focus');
      const tab = focused || box?.querySelector('[aria-selected="true"]');
      if (!tab) return;
      const a = box.getBoundingClientRect(), b = tab.getBoundingClientRect(), off = b.right > a.right + 1 ? b.right - a.right : b.left < a.left - 1 ? b.left - a.left : 0;
      const still = again || focused || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      if (off) box.scrollBy({ left: off, behavior: still ? "auto" : "smooth" });
    };
    // ...and once more, at once: a page scrolling to its top as it comes up can stop that move half way (320px: Connections stayed a sliver). Not after
    // a press on the row, which is the owner's own
    const t = setTimeout(() => bring(false), 360), u = setTimeout(() => bring(true), 1200), strip = row.current, his = () => clearTimeout(u);
    strip?.addEventListener("pointerdown", his);
    // ...and whenever the row itself gets narrower: a window made smaller, or the list opened beside it, left the open tab cut at the edge
    const box = strip?.querySelector(".MuiTabs-scroller"); let width = box?.clientWidth || 0;
    const seen = box && typeof ResizeObserver !== "undefined" ? new ResizeObserver(() => { const w = box.clientWidth; if (w && w < width) bring(true); width = w || width; }) : null;
    seen?.observe(box);
    return () => { clearTimeout(t); clearTimeout(u); strip?.removeEventListener("pointerdown", his); seen?.disconnect(); };
  }, [area, live]);
  if (!live) return null;                // ...a page put down is not drawn: the one that replaced it is the view (funnelPile.pastView)
  // NEW is the one area that starts something: the card is the sheet's own form, in the conversation, and closing it
  // takes the line away (an earlier browse card folds to its title; this one has nothing left to read once it is closed)
  const tabs = SIDE_NAV.some((n) => n.key === area);
  const draft = area === "new" ? state : savedNew;
  return (
    <Box data-tq-browse={area} onKeyDown={(e) => {
      if (e.key === "Escape" && !e.defaultPrevented && !e.nativeEvent.isComposing &&
          e.currentTarget.contains(e.target) && !e.target.closest("input, textarea, [contenteditable], [data-tq-new]")) {
        e.stopPropagation(); onClose?.();
      }
    }}>
      {tabs && <Box ref={row} sx={{ position: "sticky", top: "calc(-1 * var(--tq-body-top, 0px))", zIndex: 3, display: "flex", alignItems: "center", gap: 1,
        bgcolor: PANEL, mb: 0.5, pt: 1.25, pb: 0.75 }}>
        {/* QUIET PILLS (2026-12-28): five folder tabs, each in its own box and the open one solid green, stood heavier than the page they open. The names
            alone now, and a soft gray under the one that is open. The row stands at the very top of the chat (its own top space taken back above): held
            that space lower, it lay over the first line of the page's box and cut its corners off. 54px is this row and the gap under it */}
        <Tabs value={area} aria-label="Workspace" variant="scrollable" scrollButtons="auto" allowScrollButtonsMobile
          onChange={(_, next) => onTab(next)} sx={{ flex: 1, minWidth: 0, minHeight: 34, position: "relative", isolation: "isolate",
            "--tq-tab-scroll-button": "40px",
            "& .MuiTabs-indicator": { display: "none" },
            "& .MuiTabs-scrollButtons": { width: "var(--tq-tab-scroll-button)" },
            // Fade clipped names from above so the selected pill and keyboard focus ring can sit above the fade.
            "&::before, &::after": { position: "absolute", top: 0, bottom: 0, width: 14, pointerEvents: "none", zIndex: 1 },
            "&:has(.MuiTabs-scrollButtons:not(.Mui-disabled) ~ .MuiTabs-scroller)::before": {
              content: '""', left: "var(--tq-tab-scroll-button)", background: `linear-gradient(to right, ${PANEL}, transparent)`,
            },
            "&:has(.MuiTabs-scroller ~ .MuiTabs-scrollButtons:not(.Mui-disabled))::after": {
              content: '""', right: "var(--tq-tab-scroll-button)", background: `linear-gradient(to left, ${PANEL}, transparent)`,
            },
            "& .MuiTab-root": { minWidth: 0, minHeight: 34, px: { xs: "13px", lg: "16px" }, py: 0.5, isolation: "isolate",
              textTransform: "none", fontSize: 13, fontWeight: 600, color: DIM, opacity: 1, transition: "color .15s", "& svg": { fontSize: 17, mr: 0.75 },
              "&::before": { content: '""', position: "absolute", inset: "0 3px", borderRadius: 99, zIndex: -1, transition: "background-color .15s" },
              "&:hover": { color: INK, "&::before": { bgcolor: `color-mix(in srgb, ${INK} 4%, transparent)` } },
              "&.Mui-selected, &.Mui-focusVisible": { zIndex: 2 },
              "&.Mui-selected": { color: INK, "&::before": { bgcolor: `color-mix(in srgb, ${INK} 9%, transparent)` } },
              "&.Mui-focusVisible::before": { outline: `2px solid ${INK}`, outlineOffset: -2 } } }}>
          {SIDE_NAV.map(({ key, label }) => <Tab key={key} value={key} label={label} data-tq-nav={key}
            icon={React.createElement(tabIcons[key])} iconPosition="start"
            id={`workspace-tab-${key}`} aria-controls={`workspace-panel-${key}`} />)}
        </Tabs>
        <IconButton size="small" aria-label="Return to your work" onClick={onClose} sx={{ color: DIM, width: 28, height: 28 }}>&times;</IconButton>
      </Box>}
      {area === "new" && <NoSubject onOpenCard={onOpenCard} />}
      {draft && <div hidden={area !== "new"} role="tabpanel" id="workspace-panel-new" aria-labelledby="workspace-tab-new">
        <NewSheet key={JSON.stringify([draft.kind, draft.text, draft.channel, draft.to, draft.meeting])} inline open active={area === "new"} onClose={onClose}
          onOpenTask={onOpenTask} initialKind={draft.kind || "chat"} initialHow={draft.how || ""} initialText={draft.text || ""}
          initialChannel={draft.channel || ""} initialTo={draft.to || ""} initialMeeting={draft.meeting || null}
          line={draft.line} />
      </div>}
      {area !== "new" && <div role={tabs ? "tabpanel" : undefined} id={`workspace-panel-${area}`}
        aria-labelledby={tabs ? `workspace-tab-${area}` : undefined}>
      {area === "connections" && <ConnectorsView onNavigate={onNavigate} {...common} />}
      {area === "reports" && <ReportsView onOpenTask={onOpenTask} {...common} />}
      {area === "settings" && <SettingsView onNavigate={onNavigate} {...common} />}
      {/* ...and About you - docs, skills, memory - the same view on its own page (the owner, 2026-11-06) */}
      {area === "about" && <SettingsView key="about" area="about" onNavigate={onNavigate} {...common} />}
      {area === "hub" && <HubView onOpenTask={onOpenTask} {...common} />}
      </div>}
    </Box>
  );
}
export const AREA_TITLES = { new: "New", connections: "Connections", reports: "Reports", settings: "Settings", about: "About you", hub: "Hub" };
