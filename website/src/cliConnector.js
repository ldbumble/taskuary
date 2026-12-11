// The agent connector's line on a CLI card (taskuary/acpadapter.py). Claude Code and Codex agents start through an npm adapter; without
// it installed every start fetches it through npx, seconds more. The server says its state (`cli.connector`, npm's cached answer); this
// says it in words and names the one press that helps, or none. Pure, so the rule is testable without React.
// ...each press NAMES the connector (the owner, 2026-11-06): on a card whose CLI is outdated too, two plain "Update" buttons sat side by
// side, the CLI's and the connector's, and nothing said which was which.
export const connectorLine = (cli) => {
  const c = cli?.installed && cli.connector, s = c?.status;
  if (!s) return null;
  const { have, want } = c;
  return {
    missing: { text: "Faster agent start: install the connector", state: "not installed", press: "Install connector" },
    update: { text: "Faster agent start: update the connector", state: `${have} installed · ${want} available`, press: "Update connector" },
    other: { text: "Faster agent start: install the connector", state: `${have} installed · this Taskuary runs ${want}`, press: "Install connector" },
    installing: { text: "Installing the agent connector…", state: "", press: "" },
    checking: { text: "Agent connector", state: "checking…", press: "" },
    installed: { text: "Agent connector", state: `${have} installed`, press: "" },
    no_npm: { text: "Agent connector", state: "needs npm (Node.js) · agents start only through it", press: "Install connector" },
  }[s] || null;
};
