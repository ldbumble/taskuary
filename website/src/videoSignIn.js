// A VIDEO TOOL'S SIGN IN (the owner, 2026-11-08: one press, then "Signed in"): the button's state from the card's (videotools.state) -
// "" with no MCP server added (or none at all: a skill), "out" / "signing" / "in" by what each CLI that has it says, "demo" in the demo.
// ...and Taskuary's own sign-in (remotemcp.held_state, `held`), which every agent reaches the server by: signed in only once it is too
export const signState = (st) => {
  if (!st?.url) return "";
  if (st.demo) return "demo";
  const on = [...Object.values(st.clis || {}), ...(st.held ? [st.held] : [])].filter((v) => v.here !== false && v.added);
  return !on.length ? "" : on.every((v) => v.signed_in) ? "in" : on.some((v) => v.signing_in) ? "signing" : "out";
};
export const SIGN_LABEL = { out: "Sign in", signing: "Signing in…", in: "Signed in" };

export function toolGuide(card) {
  if (card.type === "video_use") return [
    "Install Claude Code and ffmpeg on this computer. Add your ElevenLabs key on the ElevenLabs Scribe card.",
    "Press Install on this card. Taskuary downloads the video-use skill and installs its dependencies.",
    "Wait for Installed, then start a new Claude Code session.",
  ];
  const name = card.title;
  if (card.mcp.header) return [
    `Install Claude Code. Open the ${name} documentation below and create a personal token with only the permissions you need.`,
    "Paste it in Personal token on this card and press Connect. Taskuary saves the token and configures Claude Code on this computer.",
    "Check the Taskuary and Claude Code rows. Start a new terminal session to use the connection.",
  ];
  return [
    card.mcp.terminal_only ? `Install Codex or Claude Code. ${name} allows these terminals to connect directly. Taskuary agents cannot use that sign-in.`
      : `Have your ${name} login ready. Taskuary can connect directly. Installed copies of Claude Code and Codex also get their own sign-ins.`,
    `Press Connect on this card.${card.type === "vidova" ? " This also installs the Vidova skills for Claude Code." : ""} Complete each browser prompt for the account you want to use.`,
    `Return here to check which apps are connected. If access is denied, check the account and your organization's app permissions in ${name} before retrying.`,
  ];
}

export async function connectTool(api, id, current, token) {
  const url = `/api/connectors/${id}/tool`;
  if (current.token && token.trim()) {
    await api.post("/api/connectors", { ConnectorId: id, Secret: token.trim() });
  }
  const setup = (await api.post(url)).data;
  if (!setup.url || setup.token || signState(setup) !== "out") return setup;
  const login = (await api.post(url + "/sign-in")).data;
  return { ...setup, ...login, said: [...(setup.said || []), ...(login.said || [])] };
}
