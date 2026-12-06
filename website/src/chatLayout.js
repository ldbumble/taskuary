// THE CHAT'S TWO SIDES AND ITS TWO WIDTHS (the owner, 2026-12-05: "inputs are right side, outputs left side"; "lock these no regression
// please"). LOCKED: test/chatLayout.test.mjs is hashed in tests/contract/LOCK.
//  - HIS LINES - typed, a routine's or a report's prompt, the item a task started from, his answers - are one right-side bubble (GeneralWorkspace
//    ConvLine, generalWorkspace.css .tq-aui-user), BUBBLE of the chat wide at most.
//  - WHAT COMES BACK - words, cards, files, views - stands on the left; every card and artifact but a dashboard is CARD wide, "a drop wider than
//    half" the chat (appTheme.css .tq-turn-frame), never wider than the chat: what is wider inside it scrolls or wraps in its own box (tableFit.js).
//  - A dashboard alone takes the chat's whole width (.tq-turn-wide).
// The CSS holds these as --tq-turn-item and --tq-bubble-w (appTheme.css); CSS_VARS is what they must read.
export const CARD = { share: 0.7, floor: 420 }, BUBBLE = { share: 0.75 };
export const CSS_VARS = { "--tq-turn-item": `min(100%, max(min(100%, ${CARD.floor}px), ${CARD.share * 100}cqw))`, "--tq-bubble-w": `${BUBBLE.share * 100}%` };
// ...in pixels, for a chat `chat` px wide
export const cardPx = (chat) => Math.min(chat, Math.max(Math.min(chat, CARD.floor), CARD.share * chat));
export const bubblePx = (chat) => BUBBLE.share * chat;

// A LINE OR A CARD KEEPS THE WIDTH IT WAS FIRST DRAWN AT (Artifact useKeptWidth: the browser pane opening beside the chat never reflows it) - only
// ever UNDER its own cap, never `max-width: none`: held over it, a line first drawn in an item's own box stood the chat's whole width, and a card
// first drawn in a wider window ran off the screen (09d2c89b7)
export const keptWidth = (w) => (w ? { width: w, flexShrink: 0 } : {});
