// THE CHAT'S TWO SIDES AND ITS TWO WIDTHS (the owner, 2026-12-05: "inputs are right side, outputs left side"; "lock these no regression
// please"). LOCKED: test/chatLayout.test.mjs is hashed in tests/contract/LOCK.
//  - HIS LINES - typed, a routine's or a report's prompt, the item a task started from, his answers - are one right-side bubble (GeneralWorkspace
//    ConvLine, generalWorkspace.css .tq-aui-user), BUBBLE of the chat wide at most.
//  - WHAT COMES BACK - words, cards, files, views - stands on the left; every card and artifact but a dashboard is CARD wide, "a drop wider than
//    half" the chat (appTheme.css .tq-turn-frame), never wider than the chat: what is wider inside it scrolls or wraps in its own box (tableFit.js).
//  - A dashboard alone takes the chat's whole width (.tq-dash-canvas.tq-turn-wide).
// The CSS holds these as --tq-turn-item and --tq-bubble-w (appTheme.css); CSS_VARS is what they must read.
export const CARD = { share: 0.7, floor: 420 }, BUBBLE = { share: 0.7 };
export const CSS_VARS = { "--tq-turn-item": `min(100%, max(min(100%, ${CARD.floor}px), ${CARD.share * 100}cqw))`, "--tq-bubble-w": `${BUBBLE.share * 100}%` };
// ...in pixels, for a chat `chat` px wide
export const cardPx = (chat) => Math.min(chat, Math.max(Math.min(chat, CARD.floor), CARD.share * chat));
export const bubblePx = (chat) => BUBBLE.share * chat;

// A WIDTH HELD INLINE IS ONLY EVER UNDER ITS OWN CAP, never `max-width: none` (the lock pins it). NO LINE OR CARD OF THE CHAT HOLDS ONE NOW: a
// card drawn while the browser pane narrowed the chat kept that px once it folded (the owner's live app, 2026-12-11) - every frame is the chat's
// share in CSS (--tq-turn-item), so it follows the chat
export const keptWidth = (w) => (w ? { width: w, flexShrink: 0 } : {});
