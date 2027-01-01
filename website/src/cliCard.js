// The AI CLI agents card on Connections, said from the CLIs themselves (/api/cli/connections). It wore "Installed" and the live
// border whatever was connected, so with every CLI disconnected it still read as in use (the owner, 2026-10-15: "i disconnected
// the cli tools but still shows installed???"). Connected is what makes it on; installed alone is off, and says so. And connected
// is a saved connection to a CLI that IS here: one to a CLI nobody installed read "Connected: Claude Code" on a fresh install (2026-10-20)
export const cliCardOf = (clis) => {
  if (!clis) return {};
  const on = clis.filter((c) => c.configured && c.installed), here = clis.filter((c) => c.installed);
  if (on.length) return { state: "on", desc: `Connected: ${on.map((c) => c.label || c.name).join(", ")}` };
  // ...none here: the card's own line stands, what one would do for him (connectorLines.js)
  return { state: "off", ...(here.length ? { desc: `${here.length} installed on this computer, none connected yet` } : {}) };
};

// AN OPTIONAL TOOL THAT IS BEHIND npm's latest (clis.tools `update`, checked once a day; the owner, 2026-11-07) - one quiet line on its card,
// with the command to run: Taskuary never installs or updates agent-browser or agent-desktop itself. "" when it is current or unknown
// AN AI CARD'S OWN PRESS FOR ITS HARNESS (harness.line; the owner, 2026-12-01: "If something doesn't work you go to card to try to reinstall"):
// Install where it is not here and can be, Update where it is and has an updater - the one installer every CLI card presses. null: no press
export const harnessPress = (h) => {
  const verb = h?.installed ? (h.updatable ? "update" : "") : h?.installable ? "install" : "";
  return verb ? { verb, label: `${verb === "update" ? "Update" : "Install"} ${h.label}`, ing: verb === "update" ? "Updating…" : "Installing…",
                  loud: verb === "install" || !!h.fault } : null;
};

// WHAT DISCONNECT ALSO ENDS, said before the press: a tool whose sign-in the agents share with his terminal is signed out there too
// (clisetup.signs_out), once its Undo has passed (recentlydeleted.UNDO_SECONDS) or at the next Connect
export const disconnectLine = (c) => (c?.configured && c.signs_out === "terminal"
  ? `Disconnect also signs ${c.label || c.name} out in your own terminal, about ten minutes later or when you connect it again.` : "");

export const toolUpdateLine = (t) => (t?.installed && t.update
  ? `Update available: ${t.name} ${t.version} is here, ${t.update} is out - run ${String(t.install || `npm install -g ${t.name}`).replace(/\s*$/, "")}@latest` : "");
