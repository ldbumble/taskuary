// Browser preference only: changing appearance must not refetch work or restart an agent.
// LIGHT UNTIL HE PICKS DARK (the owner, 2026-12-31: "default should light mode as well not dark mode"), whatever the computer's own setting is.
export const THEME_KEY = "taskuary.theme";
const valid = (v) => v === "light" || v === "dark" ? v : null;

export function createThemeController({ root = document.documentElement, storage = () => localStorage,
  events = window } = {}) {
  let choice = null, mode;
  try { choice = valid(storage().getItem(THEME_KEY)); } catch { /* private/embedded browsers can deny storage */ }
  const listeners = new Set();
  const apply = () => {
    const next = choice || "light";
    root.dataset.theme = next;
    root.style.colorScheme = next;
    if (next === mode) return;
    mode = next;
    listeners.forEach((f) => f());
  };
  const changed = (e) => {
    if (e.key !== THEME_KEY && e.key !== null) return;
    try { if (e.storageArea && e.storageArea !== storage()) return; } catch { return; }
    choice = valid(e.newValue); apply();
  };
  apply();
  return {
    getSnapshot: () => mode,
    toggle: () => {
      choice = mode === "dark" ? "light" : "dark";
      try { storage().setItem(THEME_KEY, choice); } catch { /* keep the in-memory choice usable */ }
      apply();
    },
    subscribe: (f) => {
      if (!listeners.size) events.addEventListener("storage", changed);
      listeners.add(f);
      return () => {
        listeners.delete(f);
        if (!listeners.size) events.removeEventListener("storage", changed);
      };
    },
  };
}
