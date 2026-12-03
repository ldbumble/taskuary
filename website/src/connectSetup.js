// WHICH CARD A CONNECTION'S SETUP IS - one answer for the Connections page (ConnectorsView.ConnectionCard). `data`: the data cards' table, `tools`: the agent tools'.
// `inline`: a mailbox under a card is the short form (one Connect that signs in, tests and reads), as on the first run.
const OWN = { mssql: "mssql", winrm: "winrm", reason_network: "reason", agent_desktop: "desktop" };
export const MAIL_CARDS = ["outlook", "gmail", "imap"];
export const cardKind = (type, { data = {}, tools = new Set() } = {}, inline = false) =>
  OWN[type] || (tools.has(type) ? "tool" : data[type] ? "data" : inline && MAIL_CARDS.includes(type) ? "mail" : "channel");
