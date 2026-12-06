// THE TASK'S CHAT AS IT STANDS IN THE THEME THE PAGE IS IN: the theme it says, how bright the page behind it is (0-1), the contrast of a card's
// words against the card (null with no card drawn), and what the page threw since it loaded.
((tid) => {
  const rgb = (c) => { const n = (c.match(/[\d.]+/g) || []).map(Number), unit = c.startsWith("color("); return n.length > 3 && n[3] === 0 ? null : n.slice(0, 3).map((v) => (unit ? v : v / 255)); };
  const lum = (c) => { const [r, g, b] = c.map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const behind = (e) => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c) return c; } return [1, 1, 1]; };
  const frames = document.querySelectorAll(`[data-tq-task-page="${tid}"] .tq-turn-frame`), frame = frames[0];
  const a = frame && lum(rgb(getComputedStyle(frame).color) || [0, 0, 0]), b = frame && lum(behind(frame));
  return { theme: document.documentElement.getAttribute("data-theme") || "", frames: frames.length, page: lum(behind(document.body)),
    contrast: frame ? (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) : null, errors: [...(window.__tqErrors || [])] };
})
