// THE CHAT'S TWO SIDES AND ITS TWO WIDTHS (the owner, 2026-12-05: "inputs are right side, outputs left side"; "lock these no regression
// please"). LOCKED: test/chatLayout.test.mjs is hashed in tests/contract/LOCK.
//  - HIS LINES - typed, a routine's or a report's prompt, the item a task started from, his answers - are one right-side bubble (GeneralWorkspace
//    ConvLine, generalWorkspace.css .tq-aui-user), half the chat wide at most ("right side input prompts should be 50 max", 2026-12-25) - on a phone,
//    where half is a few words a line, up to `narrow` of it.
//  - WHAT COMES BACK - words, cards, files, views - stands on the left; every card and artifact but a dashboard is CARD wide, "a drop wider than
//    half" the chat (appTheme.css .tq-turn-frame), never wider than the chat: what is wider inside it scrolls or wraps in its own box (tableFit.js).
//  - A dashboard alone takes the chat's whole width (.tq-dash-canvas.tq-turn-wide).
// The CSS holds these as --tq-turn-item and --tq-bubble-w (appTheme.css); CSS_VARS is what they must read.
export const CARD = { share: 0.7, floor: 420 }, BUBBLE = { share: 0.5, narrow: 0.7, floor: 300 };
export const CSS_VARS = { "--tq-turn-item": `min(100%, max(min(100%, ${CARD.floor}px), ${CARD.share * 100}cqw))`, "--tq-bubble-w": `max(${BUBBLE.share * 100}%, min(${BUBBLE.narrow * 100}%, ${BUBBLE.floor}px))` };
// ...in pixels, for a chat `chat` px wide
export const cardPx = (chat) => Math.min(chat, Math.max(Math.min(chat, CARD.floor), CARD.share * chat));
export const bubblePx = (chat) => Math.max(BUBBLE.share * chat, Math.min(BUBBLE.narrow * chat, BUBBLE.floor));

// A WIDTH HELD INLINE IS ONLY EVER UNDER ITS OWN CAP, never `max-width: none` (the lock pins it). NO LINE OR CARD OF THE CHAT HOLDS ONE NOW: a
// card drawn while the browser pane narrowed the chat kept that px once it folded (the owner's live app, 2026-12-11) - every frame is the chat's
// share in CSS (--tq-turn-item), so it follows the chat
export const keptWidth = (w) => (w ? { width: w, flexShrink: 0 } : {});
