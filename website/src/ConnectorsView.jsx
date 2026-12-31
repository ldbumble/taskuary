// Connectors, Stripe-style like Settings: a searchable landing of grouped category cards
// (AI · Messaging · Developer · Local & data), each drilling into a detail page with a
// setup WIZARD (stepper) plus Sources/management. All connectors live here - channel
// connectors (Outlook, Teams, Slack, GitHub), cloud AI APIs (Anthropic, OpenAI, Azure
// OpenAI - wired into intent triage), AI CLI agents, and scheduled report connections.
import ConnectionTabs from "./ConnectionTabs.jsx";
import React, { isValidElement, createContext, useCallback, useEffect, useRef, useState } from "react";
import { BrowseSearch } from "./BrowseSearch.jsx";
import { connectionWords } from "./pageWords.js";
import { passes, readWords } from "./searchWords.js";
import { sectionOr } from "./browseSection.js";
import BuiltinVoice from "./BuiltinVoice.jsx";
import ThisComputer, { readThisComputer, thisComputerDesc } from "./ThisComputer.jsx";
import { siteParts } from "./siteLinks.js";
import {
  Alert, Autocomplete, Box, Button, Chip, CircularProgress, IconButton, InputAdornment, MenuItem, Popover, Radio, Select,
  Slider, Switch, TextField, Typography,
} from "@mui/material";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import CheckIcon from "@mui/icons-material/Check";
import AddIcon from "@mui/icons-material/Add";
import BoltIcon from "@mui/icons-material/Bolt";
import SearchIcon from "@mui/icons-material/Search";
import SyncIcon from "@mui/icons-material/Sync";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import RestartAltIcon from "@mui/icons-material/RestartAlt";
import TerminalIcon from "@mui/icons-material/Terminal";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import api from "./api";
import ModelPick from "./ModelPick.jsx";
import { connectTool, signState, toolGuide } from "./videoSignIn.js";
import { removeWords, usedBy } from "./connectorUses.js";
import { nothingMatches } from "./searchHits.js";
import { NoCard } from "./NoCard.jsx";
import { PANEL, PANEL2, BORDER, DIM, FAINT, INK, RISE, label, mono } from "./theme.jsx";
import { ChannelIcon, Choices, StatusDot, timeAgo, Crumb, Empty, FilterPills, SideRail, Confirm, ConfirmDelete } from "./ui.jsx";
import { UndoLine, removeNow } from "./Removed.jsx";
import { AllowFiles, GoogleFiles, MS_FILES_HINT } from "./FileAccess.jsx";
import { GoogleCalendar } from "./GoogleCalendar.jsx";
import { hasLogo, Logo } from "./logos.jsx";
import NumberedSteps from "./NumberedSteps.jsx";
import { keySteps } from "./aiSteps.js";
import { CliConnectionsPage } from "./AgentsPanel.jsx";
import { TerminalPane } from "./TerminalView.jsx";
import BrowserPane from "./BrowserPane.jsx";
import { WAITING_META, waitingIn } from "./waitingMeta.js";
import { browseSummary, CATALOGUE, NOT_SET_UP, PRESETS, cardState, cardStatus, dataStatus, reportUses, CONNECTED, connectedFirst, describe, neverSetUp, sectionName, matchCards, onceEach, oneCardPerSystem, oneCardPerType, oneOf, placedCard, cardNameFor, plannedFor, presetBody, presetOf, presetsLeft, repliesOf, repliesOn, waysOf } from "./connectorCatalog.js";
import { lineOf } from "./connectorLines.js";
import { FREE_KEY, KEY_AT } from "./aiShelf.js";
import { settingsOf } from "./actionCard.js";
import { isPollField, pollSecondsField } from "./pollFields.js";
import { githubInboundValue } from "./githubInbound.js";
import { ALWAYS, ENDS, HI, LO, MARKS, SAYS, clampLevel, combines, defaultLevel, kindOf } from "./combineLevel.js";
import { useSaveNote } from "./SaveNote.jsx";
import { AccountProfile } from "./Workstream.jsx";
import { CardHead, CardNote, CardRows, ConnectPress, DoneMark, Fold, LAND, StepList, useRows } from "./CardRows.jsx";
import { CardJobs, MoreSettings } from "./CardJobs.jsx";
import { jobsValue } from "./cardJobs.js";
import { fixOf, headState, troubleOf, turnsOnAfterCheck } from "./cardTrouble.js";
import { SAVED_BOX, fieldWords } from "./fieldWords.js";
import { plainError } from "./apiError.js";
import { namesRestart, pairAgain, restartBridge, startBridge } from "./waBridge.js";
import { waLine, waPair } from "./waStatus.js";
import { ACCESS } from "./agentAccess.js";
import { DraftProvider, Tick, useBoxesSave, useCardDraft, useSaveConnector, useSaveSource } from "./ConnectorDraft.jsx";
import { cfgPatch, editedBoxes, savedKey, syncState } from "./connectorDraft.js";
import { AI_SHELF, needsGateway } from "./aiShelf.js";
import { cliCardOf, toolUpdateLine } from "./cliCard.js";
import { HarnessPress } from "./cliInstall.jsx";
import SavedSignins from "./SavedSignins.jsx";
import { label as btnLabel } from "./buttons.js";
import { noun, place, placeName } from "./words.js";
import { plural } from "./timeWords.js";
import { backChoices, broughtLine, readSaid, syncAsk } from "./syncTiming.js";
import { openAppLink } from "./appLinks.js";
import { lightField, lightStep } from "./connectorStep.js";
import { FOCUS_RING, pressable } from "./pressable.js";
import { validEmail } from "./recipientOptions.js";
import { chatsError, readChats, waLabel, waMatches, waPhone, waSaid } from "./waChats.js";
import { PEOPLE_MISSING } from "./peopleSearch.js";
import ReasonPanel from "./ReasonNetwork.jsx";
import { DESKTOP_HOW } from "./newTask.js";
import SetupWithAi from "./SetupWithAi.jsx";
import { CopyButton, CopyValue } from "./CopyCorner.jsx";
import { guideName, stepParts } from "./guideValues.js";
import { READ_META, READ_TYPES } from "./apiReads.js";
import { cardKind, MAIL_CARDS } from "./connectSetup.js";
import schema from "../../taskuary/settings_schema.json";   // the saved sign-ins' search words, the ones Settings finds the vault by

// opens Connections > AI CLI agents from inside a card - the door the "no AI app here" line points at
const AgentsDoor = createContext(null);
// ...the card's own guide and fields go with it: they live here, with its form (META), and the Assistant builds from them on the server
function useAiWalk({ conn, steps = [], fields = [], secretLabel = "", agentSteps = [], reload }) {
  return { conn, reload, ctx: { guide: steps, fields, secret_label: secretLabel || "", agent_steps: agentSteps } };
}

// SET UP WITH AI, ON THE CARD (the owner, 2026-11-13): the Assistant fills in what it knows, runs the card's Test, fixes and tests again, and
// asks for what only the owner can do - a secret is always theirs to paste into its own box (SetupWithAi, taskuary/build.py)
function AiWalkButton({ ai }) {
  return <SetupWithAi kind="connection" refId={ai.conn.ConnectorId} ctx={ai.ctx} onDone={() => ai.reload?.()} />;
}

// the door at the card's foot
const AiSetup = (props) => {
  const ai = useAiWalk(props);
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1, alignItems: "flex-start", maxWidth: 720 }}>
      <AiWalkButton ai={ai} />
    </Box>
  );
};

const GATEWAY_HINT = "Paste the address you were sent with your access code.";

/* ── connector metadata: channel + AI connectors (rows in the connector table) ── */
const META = {
  outlook: { group: "Messaging", channel: "email", srcLabel: "Mailboxes", srcPh: "someone@yourdomain.com",
    fields: [["Directory (tenant) ID", "tenant_id"], ["Application (client) ID", "client_id"]],
    secretLabel: "client secret (tenant app only)",
    desc: "Connect your work or Outlook.com mailbox using Taskuary’s app or your own Microsoft app.",
    howto: ["Use Taskuary’s app or your own. To use your own Microsoft app, follow these steps. An Outlook.com or Hotmail account first signs up for a free Azure account with that same account (Microsoft registers apps only inside a directory since June 2024; it asks for a phone and a credit or debit card to verify you, and charges nothing). Then Microsoft Entra → App registrations → New registration - Supported account types \"Any Entra ID Tenant + Personal Microsoft accounts\" for an Outlook.com account, single tenant for a company app; Authentication → Add a platform → Mobile and desktop applications → redirect URI {ms_redirect} (Entra ignores the port of a localhost redirect, so it covers whatever port Taskuary runs on); Allow public client flows: Yes; API permissions → Microsoft Graph → Delegated: {ms_scopes} → Grant admin consent (a company app; an Outlook.com account approves them on the sign-in page instead). No client secret - a sign-in app is public by design.",
      "Copy the app's Application (client) ID into the card (the Directory (tenant) ID too for a single-tenant company app; blank otherwise), then sign in - either in the browser (Sign in with Microsoft: Microsoft's page opens, you sign in with your own account and the tab hands you back to Taskuary) or with a code (Sign in with a code instead: a code for microsoft.com/devicelogin, for a Taskuary the browser cannot reach on localhost - some organisations block that one). Both use the same app. That is mail, sending and calendar for your mailbox.",
      "AADSTS50011 on Microsoft's page: the app does not list {ms_redirect} under Mobile and desktop applications yet. AADSTS700016: the client or tenant ID on the card is wrong. AADSTS50020 / AADSTS50194 with an Outlook.com account: the app was registered for one directory only - register it again for personal accounts too. AADSTS7000218: Allow public client flows is off. \"Need admin approval\": IT has not granted admin consent yet - the card's approval link does it too, once for everyone.",
      "Tenant app (admins - for Teams chat reading and for mailboxes other than your own): the same App registrations → New registration, then API permissions → APPLICATION permissions Mail.Read (Mail.ReadWrite for Outlook drafts on approve and for marking mail read or filing it there) and Calendars.Read (Calendars.ReadWrite to answer invites and book meetings from Taskuary) → Grant admin consent; Certificates & secrets → New client secret. Enter the two IDs and paste the secret under Admin?; blank = the server's AZURE_* env vars.",
      "Mailboxes: signing in adds your own automatically. A tenant app reads every mailbox you add as a UPN under Sources.",
      "Connect acquires a real Graph token and reports exactly what failed if anything - and whether the calendar can be read. Then mail flows through the same triage funnel as everything else."],
    // written FOR the agent: it starts the browser sign-in through the API and hands the owner the link (a code only if they ask)
    agent: ["Default to the owner's app. If the owner chooses Taskuary’s app, select “Use Taskuary’s app” on this card and start Microsoft sign-in without requesting app IDs. For a custom app, check MsApp on GET {base}/api/connectors{hdr}. If it is empty, the registration is the owner's (or their company IT's) to do - the steps are on the card, including the free Azure account an Outlook.com account needs first - ask the owner for the Application (client) ID (and the Directory (tenant) ID only for a single-tenant company app); never invent one.",
      "Start the sign-in: POST {base}/api/connectors/{cid}/ms/signin{hdr} with JSON {\"client_id\": \"<id>\"} plus \"tenant_id\" for a single-tenant company app (the card keeps them). It returns url and a flow id. Tell the owner: open <url> in the browser on this computer, sign in with their own Microsoft account and Accept - the tab comes back to Taskuary by itself. Only if the owner's browser cannot reach this Taskuary on localhost: add \"code\": true - it returns user_code and verification_uri; tell them to open <verification_uri> and enter <user_code>.",
      "Poll POST {base}/api/connectors/{cid}/ms/poll{hdr} with JSON {\"flow\": \"<flow>\"} every 5 seconds. status pending = keep waiting; status ok = the card is connected as them and their mailbox was added as a source; status error = read detail (it names what to fix in the app). If the error carries admin_consent_url, give the owner that link to forward to their Microsoft 365 admin, and start again once the admin has approved.",
      "Run Test (POST {base}/api/connectors/{cid}/test{hdr}), turn the connector on (POST {base}/api/connectors{hdr} with {\"ConnectorId\": {cid}, \"Active\": true}) and say SETUP DONE."] },
  teams: { group: "Messaging", channel: "teams", srcLabel: "Users / chat ids", srcPh: "user UPN, e.g. jsmith@yourcompany.com",
    fields: [["Directory (tenant) ID", "tenant_id"], ["Application (client) ID", "client_id"],
      pollSecondsField("teams")],
    secretLabel: "client secret",
    desc: "Connect your work or school Teams account using Taskuary’s app or your organization’s Microsoft app.",
    howto: ["Use Taskuary’s app or your own. For your own app, enter its client ID and, for single-tenant registrations, its tenant ID, then sign in in the browser - or with a code when the browser cannot reach Taskuary. That is your chats - read, and answered as you. A second organisation's Teams is a second card: Add another Teams account, and sign that one in.",
      "No sign-in of its own: a Teams card reads through the Outlook card signed in as the SAME account (the user named under Sources) - never another account's Outlook card.",
      "Admins - a tenant app instead: the two IDs above plus a client secret under Admin?. App-only chat reading is a Microsoft PROTECTED API: the tenant needs Microsoft-approved Chat.Read.All - until that approval is granted, Connect shows the 403 telling you so - and an app cannot post into a chat, so replies need the sign-in.",
      "Add the user whose chats to ingest as a UPN under Sources. Your UPN (User Principal Name) is your Microsoft 365 sign-in address - usually just your work email. Find it in Teams: click your profile picture, it's the address under your name. Or run `whoami /upn` in a terminal on a work Windows machine, or check Azure Portal → Users → your account → User principal name.",
      "A specific chat id works too (Teams web: open the chat, the 19:...@thread.v2 part of the URL).",
      "Connect probes an actual chat read for the first Teams source, not just the token.",
      "Finished meetings come in with their transcripts once you switch them on under What becomes work. Your Microsoft 365 admin approves it with the link there, and turns on Transcript API access in the Teams admin center (Meetings, Meeting settings); somebody has to start transcription in the meeting."],
    agent: ["The usual road is the owner's own sign-in on this card through their company's own Microsoft app. If they choose Taskuary’s app, select “Use Taskuary’s app” on this card and start Microsoft sign-in without requesting app IDs. Otherwise, if the card's MsApp is '', ask for the app's Application (client) ID and Directory (tenant) ID and send them with POST {base}/api/connectors/{cid}/ms/signin{hdr} as on the Outlook card - or tell the owner to enter them and press Sign in with Microsoft. Only if they are a Microsoft 365 admin who wants a tenant app instead: tenant_id + client_id + secret with the Microsoft-approved Chat.Read.All application permission - do not invent a registration.",
      "Find the owner's UPN yourself when you can: on a domain-joined Windows machine run `whoami /upn`; otherwise ask - it is usually their work email. Add it with POST {base}/api/sources{hdr} and JSON {\"Channel\": \"teams\", \"Address\": \"<upn>\", \"ConnectorId\": {cid}, \"Active\": true}.",
      "Run Test (POST {base}/api/connectors/{cid}/test{hdr}). A 403 naming Chat.Read.All means the tenant has not been granted the protected API - report that as the blocker, it is not something to retry. Otherwise turn the connector on and say SETUP DONE."] },
  slack: { group: "Messaging", channel: "slack", srcLabel: "Channel IDs", srcPh: "C0123456789",
    fields: [pollSecondsField("slack")], secretLabel: "Slack bot token (a code that starts with xoxb-)",
    desc: "Brings in the Slack channels you pick, with a code Slack gives you, called a bot token.",
    howto: ["Create a Slack app (api.slack.com/apps) → OAuth & Permissions → bot token scopes: channels:history, channels:read.",
      "Install the app to your workspace and invite the bot to the channels to ingest (/invite @yourbot).",
      "Paste the xoxb- bot token under Sign-in (write-only).",
      "Add each channel ID under Sources (channel → View details → ID at the bottom).",
      "Connect authenticates and probes a real channel read."],
    agent: ["The Slack app is the owner's to create (api.slack.com/apps: bot token scopes channels:history and channels:read, install to the workspace). Ask them for the xoxb- bot token and save it as Secret.",
      "List the channels yourself instead of asking for IDs: GET https://slack.com/api/conversations.list?types=public_channel,private_channel&limit=200 with header Authorization: Bearer <token>. Show the owner names, ask which to watch, and add each chosen id with POST {base}/api/sources{hdr} and JSON {\"Channel\": \"slack\", \"Address\": \"<channel id>\", \"ConnectorId\": {cid}, \"Active\": true}.",
      "Remind the owner the bot must be invited into each of those channels (/invite @bot) or the read will fail; then Test (POST {base}/api/connectors/{cid}/test{hdr}), turn the connector on, SETUP DONE."] },
  telegram: { group: "Messaging", channel: "telegram", srcLabel: "Chat IDs — only chats flipped ON become work", srcPh: "-1001234567890",
    fields: [["Taskuary chat id", "assistant_chat", "",
      "Your own private chat with the bot — Taskuary walks you through your work there. Easier picked on Settings → Phone & chats"],
      pollSecondsField("telegram")],
    secretLabel: "bot token (from @BotFather)",
    desc: "A Telegram bot as an inbound channel - approved chats come into your list; approved replies go back into the same chat. Unknown chats never become work: a bot is public.",
    howto: ["Message @BotFather in Telegram → /newbot → copy the token.",
      "Paste the token under Sign-in (write-only) and Connect.",
      "Finding a chat id is automatic: message your bot (or add it to a group) and Sync — the chat appears under Sources with its chat id, switched OFF. Flip on the ones that are yours; messages flow from then on.",
      "Everything else stays out by design — anyone can find and message a public bot, and an unapproved stranger must never be able to put tasks on your board.",
      "For a group: add the bot to it and disable its privacy mode (@BotFather → /setprivacy) so it sees messages."],
    agent: ["Ask the owner for the bot token from @BotFather (/newbot, or /token for an existing bot) and save it as Secret; Test (POST {base}/api/connectors/{cid}/test{hdr}).",
      "Chat ids are discovered, never typed: ask the owner to send any message to the bot (or add it to the group and post there), then run a sync yourself with POST {base}/api/ingest/poll{hdr} and GET {base}/api/sources{hdr} - the chat appears as a telegram source, switched OFF.",
      "Read the new sources back to the owner and ask which are theirs; flip those on with POST {base}/api/sources{hdr} and JSON {\"SourceId\": <id>, \"Active\": true}. Never flip on a chat the owner did not name - a bot is public and strangers must not be able to put tasks on the board.",
      "For a group, remind them to disable the bot's privacy mode (@BotFather > /setprivacy) or it will not see messages. Turn the connector on and say SETUP DONE."] },
  // "Chats", its why in the step's own text (srcNote): the label was a paragraph of JIDs (the setup sweep, 2026-10-28)
  whatsapp: { group: "Messaging", channel: "whatsapp", srcLabel: "Chats", srcPh: "15551234567@s.whatsapp.net",
    srcNote: "Only the chats switched on here come in. There is no catch-all: a paired phone sees every chat you are in, which is far too much to take. One typed by hand is a person's number@s.whatsapp.net or a group's address ending @g.us.",
    fields: [["Bridge address (blank = this computer)", "bridge_url", "http://127.0.0.1:8977"],
      ["Taskuary chat", "assistant_chat", "15551234567@s.whatsapp.net",
       "Your private Message yourself chat - Taskuary walks you through your work there"],
      pollSecondsField("whatsapp")],
    secretLabel: null,
    desc: "Your own WhatsApp, through a small bridge Taskuary runs on this computer - chats come into your list, and the replies you approve go back into the chat.",
    howto: ["Three steps, all in the Pair with your phone box above. 1 - Node 18+ on this machine (Windows: `winget install OpenJS.NodeJS.LTS`, or nodejs.org). The box checks for it and tells you if it is missing; nothing else to install.",
      "2 - The bridge starts by itself once Node is there (first time it fetches its dependency, Baileys - a minute or two). 3 - The QR appears; on your phone: WhatsApp → Linked devices → Link a device → scan. The box turns green when the phone accepts.",
      "Leave the bridge running (it survives closing the browser; a reboot stops it - the box starts it again when you open this card). Connect confirms the pairing; it does not authorize any chat for you.",
      "Nothing comes in until you enable it under Sources. Add * only if you deliberately want every DIRECT chat. Otherwise add exact chat JIDs. Groups are always opt-in, even when * is enabled.",
      "WhatsApp links the whole account; its server does not offer per-chat subscriptions. Taskuary sends your active source list into Baileys so unapproved chats are acknowledged without decrypting their text or downloading media. WhatsApp may still show a linked-device sync notice after a reconnect, so the bridge backs off and pauses after repeated unstable reconnects instead of flooding your phone.",
      "Unofficial protocol (WhatsApp Web) - use a number you would risk; business-critical numbers belong on the official API."],
    // written FOR the agent: the machine-side work is its own; the phone is the owner's
    agent: ["Do NOT run node bridge.mjs yourself: it is a server and never returns - an agent that ran it in the foreground sat on it for five minutes. Taskuary starts it: POST {base}/api/connectors/{cid}/wa/bridge/start{hdr}. It installs the bridge's dependency when missing (a few minutes on a slow line) and launches the bridge detached.",
      "Poll GET {base}/api/connectors/{cid}/wa/status{hdr} every 5 seconds and read manager.phase: installing → starting → running; bridge becomes true when it answers. If phase is failed, read manager.detail - node missing means the owner installs Node 18+ from nodejs.org (the one install that is theirs); anything else, report it and stop.",
      "If connected is false: do NOT print the QR here (a terminal QR is too big to scan) and do NOT ask for a phone number. The card above this terminal draws the bridge's QR itself and redraws it as it rotates - tell the owner to scan it from the phone: WhatsApp > Linked devices > Link a device. Poll GET http://127.0.0.1:8977/status every 5 seconds until connected is true. Only if the owner SAYS they would rather type a code: ask for the number, restart the bridge with --phone <digits only>, and relay pairingCode from /status.",
      "Run the connector Test (POST {base}/api/connectors/{cid}/test{hdr}); it confirms pairing and authorizes nothing by itself.",
      "Ask which individual chats the owner wants. Each group and direct chat must be selected separately. Only future messages will come in. GET {base}/api/connectors/{cid}/wa/chats{hdr} lists groups the paired account belongs to plus direct chats Taskuary or the bridge has seen; add each wanted JID with POST {base}/api/sources{hdr} and JSON {\"Channel\": \"whatsapp\", \"Address\": \"<jid>\", \"ConnectorId\": {cid}, \"Active\": true}. Groups always require their exact JID.",
      "Turn the connector on (POST {base}/api/connectors{hdr} with {\"ConnectorId\": {cid}, \"Active\": true}), remind the owner the bridge must stay running, and say SETUP DONE."] },
  imessage: { group: "Messaging", channel: "imessage", srcLabel: "Chat ids (optional — blank takes every chat)", srcPh: "iMessage;-;+15551234567",
    fields: [["Look back this many days on first sync (blank = from now on)", "lookback_days", "", "Only read on the FIRST sync — years of private history never import by accident"],
      pollSecondsField("imessage")],
    secretLabel: null,
    desc: "The Mac's own Messages — iMessage, SMS and RCS that reach this machine. Chats come into your list, approved replies go back into the same chat through Messages.app. macOS only.",
    howto: ["No token: Messages.app is the account. Taskuary reads the history macOS already keeps on this Mac (~/Library/Messages/chat.db) and asks Messages.app to send.",
      "Reading needs Full Disk Access — a macOS permission, granted to the app Taskuary was launched from (Terminal, iTerm, your IDE, or the python binary itself). Connect tells you which one it detected, and Settings usually needs that app relaunched before it takes.",
      "System Settings → Privacy & Security → Full Disk Access → switch on (or + and add) the app Connect named, then Connect again. A real read of the database is the proof — not the checkbox.",
      "Sending needs Automation: the first reply makes macOS ask whether that app may control Messages. Allow it. Connect never sends anything.",
      "New messages from the moment of the first sync; the optional look-back here reads a few days of history instead. Chat ids under Sources LIMIT which chats come in — blank means every chat that reaches this Mac.",
      "macOS 13 and later; macOS 12 best effort. On Linux and Windows the card stays here but Connect says it needs a Mac."],
    agent: ["Check the platform first (`uname -s`). Not a Mac: say so and stop - there is nothing to set up here.",
      "Run Test (POST {base}/api/connectors/{cid}/test{hdr}) and read detail: it names the HOST that needs Full Disk Access (Terminal, iTerm, the IDE, or the python binary). That permission is the owner's to grant: System Settings > Privacy & Security > Full Disk Access, switch on (or + and add) exactly that app, then relaunch it. Ask them to do that and Test again until the read succeeds.",
      "Ask whether every chat should come in or only some; for some, add chat ids as sources (POST {base}/api/sources{hdr}, Channel imessage). Ask if they want history: lookback_days in ConfigJson reads that many days on the first sync; blank is from now on. Turn the connector on, SETUP DONE - and tell them the first reply will make macOS ask for Automation permission, which they should allow."] },
  gmail: { group: "Messaging", channel: "email", srcLabel: "Mailbox", srcPh: "you@gmail.com",
    fields: [["Email address", "address"],
      // the install's own Google client: drawn in the card's Sign in with Google box (G_APP_KEYS), never under Sign-in
      ["Client ID", "google_client_id", "", "From your Desktop client in Google Cloud - it ends .apps.googleusercontent.com"],
      ["Client secret", "google_client_secret", "", "From the same client."]],
    secretLabel: "App Password - or Sign in with Google, above",
    desc: "A Gmail or Google Workspace mailbox - mail comes into your list, replies back over Gmail's own SMTP, in-thread. Sign in with Google for the mail, calendar and contacts together, or use an App Password for the mail alone.",
    howto: ["Two ways in. Sign in with Google brings the mail, the calendar and the contacts; an App Password brings the mail alone. Enter the mailbox address under Sign-in either way.",
      "Sign in with Google needs a Google client of your own - the box at the top of this card lists the steps: a Google Cloud project, the Gmail, Calendar and People APIs enabled, the consent screen with yourself as a test user, and a Desktop app client whose ID and secret go into the box.",
      "Then press Sign in with Google and leave Google's boxes ticked. With no App Password saved, mail comes in and replies go out through that sign-in; invites are accepted and declined, and meetings set up, on the same one.",
      "Or an App Password: turn on 2-Step Verification, then myaccount.google.com -> Security -> App passwords -> app: Mail, and paste the 16 characters under Sign-in (write-only). While one is saved the mail uses it.",
      "Connect logs in and adds the mailbox as a source; new mail flows in on the next sync. Replies you approve are sent from this same address over SMTP, threaded into the conversation.",
      "If Google signs you out every week, the client is still in Testing: Google Auth Platform -> Audience -> Publish app. The card says when a sign-in has lapsed, with Sign in again."],
    agent: ["Ask for the Gmail address and save it as address in ConfigJson.",
      "Ask which way in the owner wants. Sign in with Google (mail, calendar, contacts) is theirs to do on the card: its box lists the steps to make a Desktop client in Google Cloud, takes the client ID and secret, and the Sign in with Google press opens Google - you cannot press it or approve for them. Wait until GET {base}/api/connectors/{cid}/google/calendar{hdr} answers connected true.",
      "Or the App Password, mail only, which is also theirs to create (myaccount.google.com > Security > 2-Step Verification on, then App passwords > Mail). Ask them to paste the 16 characters here, save it as Secret, and never echo it back.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}) logs in and adds the mailbox as a source. Turn the connector on, SETUP DONE."] },
  imap: { group: "Messaging", channel: "email", srcLabel: "Mailbox", srcPh: "you@yourdomain.com",
    fields: [["Email address", "address"], ["Incoming mail server (e.g. imap.yourdomain.com)", "imap_host"],
             ["Incoming port (blank = 993; 143 or 1143 upgrade with STARTTLS)", "imap_port"],
             ["Outgoing mail server (blank = the incoming one with imap changed to smtp)", "smtp_host"], ["Outgoing port (blank = 587)", "smtp_port"],
             ["TLS certificate (blank = check it; a sha256 to accept that one; 'any' for none)", "tls_accept"]],
    secretLabel: "Email password",
    desc: "Any mailbox that speaks IMAP - a domain.com address, Yahoo, an ISP, your webhost. Mail comes into your list, replies out over its SMTP.",
    howto: ["Find your provider's IMAP and SMTP hostnames (usually imap./smtp. + your domain; ports 993/587).",
      "Enter the address and the incoming mail server under Sign-in; the outgoing one only if it is not the same name with smtp in place of imap.",
      "Paste the mailbox password (write-only). Providers with app passwords (Yahoo, iCloud) want those.",
      "Connect logs in and adds the mailbox as a source; new mail flows in on the next sync.",
      "Shared hosting often presents a certificate in the HOST's name, not yours - the error names the certificate and gives you the fingerprint to paste into TLS certificate, the way Outlook lets you dismiss that dialog."],
    agent: ["Ask for the mailbox address. Find the hosts yourself: GET https://autoconfig.thunderbird.net/v1.1/<domain> (it returns the IMAP and SMTP hostnames for most providers), and otherwise try imap.<domain> / mail.<domain> on port 993 and smtp.<domain> on 587 with a socket probe. Only ask the owner if none answers.",
      "Microsoft-hosted mailbox (outlook.com, hotmail, Microsoft 365)? IMAP passwords no longer work there - point the owner at the Outlook card and stop.",
      "Ask for the mailbox password (Yahoo and iCloud want an app password instead) and save it as Secret; save address, imap_host and, only if it breaks the imap->smtp pattern, smtp_host in ConfigJson. Test (POST {base}/api/connectors/{cid}/test{hdr}), turn the connector on, SETUP DONE."] },
  github: { group: "Developer", channel: "github", srcLabel: "Repositories", srcPh: "org/repo",
    fields: [], secretLabel: "GitHub access token",
    desc: "Paste a personal access token - repos are auto-discovered, so tasks can be worked in them and coding agents can pick up their issues. Per repo, choose what issues and PRs do: tasks, feed, or off.",
    howto: ["Create a fine-grained PAT: GitHub → Settings → Developer settings → Fine-grained tokens.",
      "Repository access: the repos the agent may touch. Permissions: Issues Read+Write, Pull requests Read+Write, Metadata Read.",
      "Paste the token under Sign-in - that's ALL the config: on save Taskuary discovers every repo the token reaches, adds them under Sources, and writes the repository map into SOUL.md.",
      "Everything inbound lives on ONE step — Inbound, what becomes work: the trigger/feed switch, a per-repo picker for what issues and PRs do (tasks = through triage, feed = timeline only, off = ignored), and the agent prompts. Triage sees each item's author and GitHub association, so a stranger's PR on a public repo files as FYI instead of becoming work — and github items never auto-start a coding agent; you promote the ones that deserve one.",
      "When you DO send a PR or issue to the agent, its prompt carries the standing rules you set on that same row, What becomes work — the PR default says judge it (useful? safe? minimal?), run the tests, report a verdict, and never merge.",
      "Connect re-runs discovery and reports who it's authenticated as.",
      "Coding tasks then open an issue first, the agent works it, and closing the task closes the issue."],
    agent: ["The fine-grained PAT is the owner's to mint (GitHub > Settings > Developer settings > Fine-grained tokens: the repos the agent may touch; Issues Read+Write, Pull requests Read+Write, Metadata Read). Ask for it and save it as Secret - saving runs discovery: every reachable repo is added under Sources and the repo map is written into SOUL.md.",
      "Read the discovery result back (who it authenticated as, how many repos). If `gh` is installed here, `gh auth status` tells you which account the machine already uses - mention a mismatch.",
      "Ask which repos should make work: per repo, issues and PRs can be tasks, feed or off - the owner sets that under What becomes work on the card; you only report what exists. Test (POST {base}/api/connectors/{cid}/test{hdr}), turn the connector on, SETUP DONE."] },
  jira: { group: "Project management", channel: "jira", srcLabel: "Site", srcPh: "yourteam.atlassian.net",
    fields: [["site URL (https://yourteam.atlassian.net)", "base_url"], ["account email (the one the token belongs to)", "email"]],
    secretLabel: "API token",
    desc: "Jira issues ASSIGNED TO YOU come in and are sorted like everything else that comes in — 'assigned in Jira' and 'asked by email' end up in the one funnel.",
    howto: ["Create an API token: id.atlassian.com → Security → Create API token.",
      "Enter the site URL and the account email under Sign-in, paste the token (write-only).",
      "Connect authenticates as you and adds the site under Sources.",
      "From then on every sync brings in issues assigned to you (updated since the last poll) — each shows its status, priority and reporter, and links back to Jira.",
      "Nothing is written back to Jira; Taskuary only reads."] },
  asana: { group: "Project management", channel: "asana", srcLabel: "Workspace", srcPh: "added when you connect",
    fields: [],
    secretLabel: "Personal Access Token",
    desc: "Asana tasks ASSIGNED TO YOU come in and are sorted like everything else that comes in, linking back to Asana.",
    howto: ["Create a Personal Access Token: app.asana.com/0/my-apps → Create new token.",
      "Paste it under Sign-in (write-only) — that is all the config.",
      "Connect authenticates, finds your workspace and adds it under Sources.",
      "Every sync brings in open tasks assigned to you that changed since the last poll.",
      "Nothing is written back to Asana; Taskuary only reads."] },
  monday: { group: "Project management", channel: "monday", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["board ids to watch, comma-separated (blank = your 25 most recently used boards)", "board_ids"]],
    secretLabel: "API token",
    desc: "Monday.com items ASSIGNED TO YOU (any People column naming you) come in and are sorted like everything else that comes in.",
    howto: ["Get an API token: your avatar → Developers → My access tokens (admin tokens work too).",
      "Paste it under Sign-in (write-only). Connect authenticates and remembers who 'you' are.",
      "Monday has no assigned-to-me API, so the poll walks boards and keeps items whose People column names you — blank config walks your 25 most recently used boards; list board ids to pin it down (the number in the board's URL).",
      "Every sync brings in your items that changed since the last poll, linking back to the board.",
      "Nothing is written back to Monday; Taskuary only reads."] },
  clickup: { group: "Project management", channel: "clickup", srcLabel: "Workspace", srcPh: "added when you connect",
    fields: [],
    secretLabel: "API token (starts pk_)",
    desc: "ClickUp tasks ASSIGNED TO YOU come in and are sorted like everything else that comes in, with their list, status and priority.",
    howto: ["Get a personal API token: Settings → Apps → API Token → Generate. It starts pk_ and does not expire.",
      "Paste it under Sign-in (write-only). ClickUp wants the token raw, so don't add 'Bearer' — Taskuary handles the header.",
      "Connect authenticates, remembers who 'you' are and which Workspace to walk, and adds it under Sources.",
      "Every sync brings in tasks assigned to you that changed since the last poll, linking back to ClickUp.",
      "Nothing is written back to ClickUp; Taskuary only reads."] },
  todoist: { group: "Project management", channel: "todoist", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["filter query (blank = (today | overdue))", "filter"]],
    secretLabel: "API token",
    desc: "The Todoist tasks a filter says are live — due today and overdue by default — come in and are sorted like everything else that comes in.",
    howto: ["Get your API token: avatar → Settings → Integrations → Developer → copy the API token.",
      "Paste it under Sign-in (write-only).",
      "Todoist is a personal list, so most tasks have no assignee and 'assigned to me' would match only shared projects. The poll asks a FILTER QUERY instead — what Todoist itself says is live.",
      "Blank means (today | overdue). Write any Todoist filter to change it: 'assigned to: me' for shared projects, '@work & 7 days', 'p1', and so on.",
      "Each task files once — Todoist has no updated-since filter, so re-runs dedupe by task id rather than re-filing edits.",
      "Nothing is written back to Todoist; Taskuary only reads."] },
  gitlab: { group: "Developer", channel: "gitlab", srcLabel: "Instance", srcPh: "added when you connect",
    fields: [["instance URL (blank = https://gitlab.com)", "base_url"]],
    secretLabel: "Personal Access Token (scope: read_api)",
    desc: "GitLab issues and merge requests ASSIGNED TO YOU come in and are sorted like everything else that comes in — gitlab.com or your own instance.",
    howto: ["Create a Personal Access Token: avatar → Preferences → Access tokens, scope read_api.",
      "Self-hosted? Enter the instance URL; blank means gitlab.com.",
      "Paste the token (write-only). Connect authenticates as you and adds the instance under Sources.",
      "Every sync brings in issues and MRs assigned to you that changed since the last poll, linking back to GitLab.",
      "Nothing is written back to GitLab; Taskuary only reads."] },
  azdo: { group: "Developer", channel: "azdo", srcLabel: "Organization", srcPh: "added when you connect",
    fields: [["organization URL (https://dev.azure.com/yourorg)", "org_url"]],
    secretLabel: "Personal Access Token (Work Items: Read)",
    desc: "Azure DevOps work items ASSIGNED TO YOU come in and are sorted like everything else that comes in.",
    howto: ["Create a PAT: User settings (top right) → Personal access tokens → New, scope Work Items: Read.",
      "Enter the organization URL (https://dev.azure.com/yourorg) and paste the PAT (write-only).",
      "Connect authenticates and reports how many projects the token can see.",
      "Every sync runs a WIQL 'assigned to @Me' query and brings in work items that changed since the last poll.",
      "Nothing is written back to Azure DevOps; Taskuary only reads."] },
  sentry: { group: "Developer", channel: "sentry", srcLabel: "Organization", srcPh: "added when you connect",
    fields: [["organization slug (first path segment of your Sentry URLs)", "org"],
      ["base URL (blank = https://sentry.io; set for self-hosted)", "base_url"]],
    secretLabel: "auth token (org:read + event:read)",
    desc: "New unresolved Sentry errors come in and are sorted like everything else that comes in — production breakage joins the same funnel as the messages about it.",
    howto: ["Create an auth token: Sentry → Settings → Auth Tokens (scopes org:read, event:read).",
      "Enter the organization slug — the first path segment in your Sentry URLs.",
      "Paste the token (write-only). Connect authenticates and adds the org under Sources.",
      "Every sync brings in unresolved issues whose last-seen changed since the last poll, with count and level, linking back to Sentry."] },
  pagerduty: { group: "Developer", channel: "pagerduty", srcLabel: "Account", srcPh: "added when you connect",
    fields: [],
    secretLabel: "API token",
    desc: "Open PagerDuty incidents (triggered / acknowledged) come in and are sorted like everything else that comes in.",
    howto: ["Get an API token: PagerDuty → Integrations → API Access Keys (a read-only key is enough).",
      "Paste it under Sign-in (write-only) — that is all the config.",
      "Connect probes the incidents API and adds the account under Sources.",
      "Every sync brings in incidents opened since the last poll with status, urgency and service, linking back to PagerDuty."] },
  linear: { group: "Project management", channel: "linear", srcLabel: "Workspace", srcPh: "added when you connect",
    fields: [],
    secretLabel: "API key",
    desc: "Linear issues ASSIGNED TO YOU come in and are sorted like everything else that comes in.",
    howto: ["Create a personal API key: Linear → Settings → Security & access → Personal API keys.",
      "Paste it under Sign-in (write-only) — that is all the config.",
      "Connect authenticates as you and adds the workspace under Sources.",
      "Every sync brings in issues assigned to you that changed since the last poll, linking back to Linear.",
      "Nothing is written back to Linear; Taskuary only reads."] },
  trello: { group: "Project management", channel: "trello", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["API key (trello.com/power-ups/admin → your Power-Up → API key)", "api_key"]],
    secretLabel: "token (generate it from the API key page)",
    desc: "Open Trello cards ASSIGNED TO YOU come in and are sorted like everything else that comes in.",
    howto: ["Get an API key: trello.com/power-ups/admin → create a Power-Up if you have none → API key.",
      "On that same page use the Token link to authorize and copy the token.",
      "Enter the API key under Sign-in and paste the token (write-only).",
      "Connect authenticates as you; every sync brings in your open cards whose activity changed since the last poll."] },
  notion: { group: "Project management", channel: "notion", srcLabel: "Workspace", srcPh: "added when you connect",
    fields: [],
    secretLabel: "internal integration secret",
    desc: "Notion pages shared with your integration show up to read as they change — a FEED by default: edits are information, not assignments.",
    howto: ["Create an internal integration at notion.so/my-integrations and copy its secret.",
      "SHARE the pages or databases you care about with the integration (page → ⋯ → Connections) — it sees nothing else.",
      "Paste the secret under Sign-in (write-only). Connect authenticates the integration.",
      "Every sync surfaces pages edited since the last poll. It ships as a feed; flip the trigger role on if edits should become work.",
      "A notion_read report or agent searches and reads the shared pages and databases (POST /v1/search). An agent's notion_write - a page, an edit or a comment - waits on its task as a card until you press it."] },
  // ── helpdesks and the newer trackers (inboxes.py): one road - Test learns who you are, every sync reads what is pointed at you ──
  zendesk: { group: "Project management", channel: "zendesk", srcLabel: "Help center", srcPh: "added when you connect",
    fields: [["subdomain (the \"yourco\" in yourco.zendesk.com)", "subdomain"], ["agent email (the one the token acts as)", "email"]],
    secretLabel: "API token",
    desc: "Zendesk tickets ASSIGNED TO YOU, and new unassigned ones in your groups, come in and are sorted like everything else that comes in.",
    howto: ["Create an API token: Admin Center → Apps and integrations → APIs → Zendesk API → Add API token.",
      "Enter the subdomain and your agent email under Sign-in, paste the token (write-only).",
      "Connect signs in as you, remembers your groups and adds the help center under Sources.",
      "Every sync brings in open tickets assigned to you and new unassigned ones in your groups, with status and priority, linking back to Zendesk.",
      "A ticket from a customer (an end user) is a stranger's words: no agent starts on it by itself until you trust them.",
      "Nothing is written back to Zendesk; Taskuary only reads."] },
  freshdesk: { group: "Project management", channel: "freshdesk", srcLabel: "Helpdesk", srcPh: "added when you connect",
    fields: [["domain (the \"yourco\" in yourco.freshdesk.com)", "domain"]],
    secretLabel: "API key",
    desc: "Freshdesk tickets ASSIGNED TO YOU, and new ones in your groups, come in and are sorted like everything else that comes in.",
    howto: ["Find your API key: your avatar → Profile settings → View API key.",
      "Enter the domain and paste the key (write-only). Connect signs in as you and remembers your groups.",
      "Every sync brings in tickets assigned to you and new unassigned ones in your groups that changed since the last poll.",
      "A ticket from a contact who is not one of your agents is a stranger's words until you trust them.",
      "Nothing is written back to Freshdesk; Taskuary only reads."] },
  intercom: { group: "Project management", channel: "intercom", srcLabel: "Workspace", srcPh: "added when you connect",
    fields: [],
    secretLabel: "access token",
    desc: "Open Intercom conversations ASSIGNED TO YOU come in and are sorted like everything else that comes in.",
    howto: ["Create an app: Intercom → Settings → Integrations → Developer Hub → New app; its Authentication page shows the access token.",
      "Paste the token under Sign-in (write-only) — that is all the config.",
      "Connect signs in as you and adds the workspace under Sources.",
      "Every sync brings in open conversations assigned to you that changed since the last poll. A customer's message is a stranger's words; a teammate's is not.",
      "Nothing is written back to Intercom; Taskuary only reads."] },
  servicenow: { group: "Corporate systems", channel: "servicenow", srcLabel: "Instance", srcPh: "added when you connect",
    fields: [["instance (the \"yourco\" in yourco.service-now.com)", "instance"], ["user name", "username"],
      ["tables, comma-separated (blank = incident; e.g. incident,sc_task,problem)", "tables"]],
    secretLabel: "password",
    desc: "ServiceNow incidents (or any task table) ASSIGNED TO YOU come in and are sorted like everything else that comes in.",
    howto: ["Use a ServiceNow user that can read the tables (the itil role reads incidents). Enter the instance and the user name, paste the password (write-only).",
      "Connect finds your user and adds the instance under Sources.",
      "Every sync brings in active records assigned to you that changed since the last poll, with number, state and priority, linking back to ServiceNow.",
      "A caller from your own directory is a colleague; a customer contact is a stranger's words until you trust them.",
      "Nothing is written back to ServiceNow; Taskuary only reads."] },
  shortcut: { group: "Project management", channel: "shortcut", srcLabel: "Workspace", srcPh: "added when you connect",
    fields: [],
    secretLabel: "API token",
    desc: "Shortcut stories YOU OWN come in and are sorted like everything else that comes in.",
    howto: ["Create a token: Shortcut → Settings → Your account → API Tokens → Generate token.",
      "Paste it under Sign-in (write-only). Connect signs in as you and adds the workspace under Sources.",
      "Every sync brings in stories you own that are not done and changed since the last poll, linking back to Shortcut.",
      "Nothing is written back to Shortcut; Taskuary only reads."] },
  wrike: { group: "Project management", channel: "wrike", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["host (blank = www.wrike.com; e.g. app-eu.wrike.com for an EU account)", "host"]],
    secretLabel: "permanent access token",
    desc: "Active Wrike tasks ASSIGNED TO YOU come in and are sorted like everything else that comes in.",
    howto: ["Create a permanent token: your avatar → Apps & Integrations → API → Create new → permanent access token.",
      "Paste it under Sign-in (write-only). An EU or other data-centre account sets its host too.",
      "Every sync brings in active tasks assigned to you that changed since the last poll. A task by an external collaborator is a stranger's words until you trust them.",
      "Nothing is written back to Wrike; Taskuary only reads."] },
  smartsheet: { group: "Project management", channel: "smartsheet", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["sheet ids, comma-separated (blank = the sheets changed since the last poll)", "sheet_ids"]],
    secretLabel: "API access token",
    desc: "Smartsheet rows whose contact column NAMES YOU come in and are sorted like everything else that comes in.",
    howto: ["Create a token: Account → Personal settings → API Access → Generate new access token.",
      "Paste it under Sign-in (write-only). List sheet ids to pin the poll down (File → Properties shows the id).",
      "Every sync brings in rows changed since the last poll whose Assigned To (any contact column) is you. A row by someone the sheet is not shared with is a stranger's words.",
      "Nothing is written back to Smartsheet; Taskuary only reads."] },
  airtable: { group: "Project management", channel: "airtable", srcLabel: "Table", srcPh: "added when you connect",
    fields: [["base id (appXXXX, from the base URL)", "base_id"], ["table name or id (tblXXXX)", "table"],
      ["view (blank = the whole table)", "view"], ["title field (blank = the first text field)", "title_field"]],
    secretLabel: "personal access token",
    desc: "Rows in the Airtable view you choose come in as they change and are sorted like everything else that comes in.",
    howto: ["Create a token: airtable.com/create/tokens → scope data.records:read, and add this base.",
      "Enter the base id, the table and a view that holds your work (e.g. one filtered to Assignee = you).",
      "Every sync brings in rows of that view changed since the last poll.",
      "Airtable never says who in a base is a collaborator, so its rows wait for your press until you choose Trust everyone from this table.",
      "Nothing is written back to Airtable; Taskuary only reads."] },
  github_projects: { group: "Project management", channel: "github_projects", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["organizations whose projects to read, comma-separated (blank = only your own)", "owners"]],
    secretLabel: "token (read:project)",
    desc: "GitHub Projects items ASSIGNED TO YOU — draft items too — come in and are sorted like everything else that comes in.",
    howto: ["Create a token: GitHub → Settings → Developer settings → classic token with read:project (and repo for private repos), or a fine-grained one with Projects read.",
      "Paste it under Sign-in (write-only); list the organizations whose boards you work on.",
      "Every sync brings in open project items assigned to you. An issue in a repo the GitHub card already watches stays that card's — never filed twice.",
      "Nothing is written back to GitHub; Taskuary only reads."] },
  bitbucket: { group: "Developer", channel: "bitbucket", srcLabel: "Workspace", srcPh: "added when you connect",
    fields: [["workspace (the first path segment of your Bitbucket URLs)", "workspace"], ["user name (app password) or Atlassian email (API token)", "username"],
      ["repositories, comma-separated (blank = the 10 most recently updated)", "repos"]],
    secretLabel: "API token or app password",
    desc: "Bitbucket pull requests ASKING YOUR REVIEW and issues ASSIGNED TO YOU come in and are sorted like everything else that comes in.",
    howto: ["Create an API token (Atlassian account → Security → API tokens, Bitbucket scopes: read repositories, pull requests and issues) — or an app password.",
      "Enter the workspace and the user name / email, paste the token (write-only). Connect signs in as you.",
      "Every sync brings in open PRs where you are a reviewer and open issues assigned to you. A PR from outside the workspace is a stranger's words.",
      "Nothing is written back to Bitbucket; Taskuary only reads."] },
  ms_planner: { group: "Project management", channel: "ms_planner", srcLabel: "Plans", srcPh: "added when you connect",
    fields: [["whose plans (their sign-in address) - for a company app, or to pick one of two Microsoft accounts", "user"]],
    secretLabel: null,
    desc: "Microsoft Planner tasks ASSIGNED TO YOU come in, through the Microsoft sign-in your Outlook card already has.",
    howto: ["No key here: Planner reads through your Outlook card's Microsoft sign-in.",
      "Your company's Microsoft app needs the Tasks.Read permission (Tasks.Read.All for a company app reading someone's plans) — IT adds it once; then sign in again on the Outlook card.",
      "Connect reads your tasks; every sync brings in open tasks assigned to you. A task made by a guest in your tenant is a stranger's words.",
      "Nothing is written back to Planner; Taskuary only reads."] },
  // ── people who write from outside, and business systems where something waits on you (inboxes.py, the same road) ──
  zulip: { group: "Messaging", channel: "zulip", srcLabel: "Organization", srcPh: "added when you connect",
    fields: [["site (https://yourco.zulipchat.com or your own server)", "site"], ["account email (yours, or a bot's)", "email"]],
    secretLabel: "API key",
    desc: "Zulip messages that MENTION YOU and your direct messages come in and are sorted like everything else that comes in.",
    howto: ["Get your API key: Zulip → Personal settings → Account & privacy → Manage your API key.",
      "Enter the site and your account email, paste the key (write-only). Connect signs in as you.",
      "Every sync brings in new messages that mention you and new direct messages. A member of your organization is a colleague; a guest or a bot is a stranger's words.",
      "Nothing is written back to Zulip; Taskuary only reads."] },
  signal: { group: "Messaging", channel: "signal", srcLabel: "Number", srcPh: "added when you connect",
    fields: [["signal-cli REST API address (blank = http://127.0.0.1:8080)", "url"], ["your Signal number (+15551234567)", "number"]],
    secretLabel: null,
    desc: "Your Signal messages come in through signal-cli's REST API running beside Taskuary, and are sorted like everything else that comes in.",
    howto: ["Signal has no official API: run the open-source signal-cli REST API on this computer (github.com/bbernhard/signal-cli-rest-api, a Docker container), in normal or native mode.",
      "Link it to your phone as a second device (its /v1/qrcodelink page shows the QR; Signal → Settings → Linked devices).",
      "Enter its address and your number. Connect checks the number is linked there.",
      "Every sync takes the new messages from signal-cli's queue - once taken they are Taskuary's, so let only one reader use it. Every sender is a stranger's words until you trust them.",
      "Nothing is sent back to Signal; Taskuary only reads."] },
  twilio: { group: "Everything else", channel: "twilio", srcLabel: "Number", srcPh: "added when you connect",
    fields: [["Account SID (starts AC)", "account_sid"], ["your Twilio number (+15551234567)", "number"]],
    secretLabel: "auth token",
    desc: "Texts to your Twilio number come in and are sorted like everything else that comes in.",
    howto: ["The Twilio console home shows the Account SID and the auth token.",
      "Enter the SID and the number texts arrive on; paste the auth token (write-only). Connect checks both.",
      "Every sync brings in new inbound texts to that number. Each texter is a stranger's words until you trust them.",
      "Nothing is sent back over Twilio; Taskuary only reads."] },
  discourse: { group: "Social", channel: "discourse", srcLabel: "Forum", srcPh: "added when you connect",
    fields: [["forum URL (https://forum.yourco.example)", "base_url"], ["your user name", "username"],
      ["group whose members count as colleagues (blank = staff only)", "member_group"]],
    secretLabel: "API key",
    desc: "Discourse mentions, replies and messages TO YOU come in and are sorted like everything else that comes in.",
    howto: ["An admin creates the key: Admin → API → New API key, user level Single user (you), scope read.",
      "Enter the forum URL and your user name, paste the key (write-only).",
      "Every sync brings in new mentions, replies, quotes and messages from your notifications. Anyone can sign up to a forum, so only staff - or the group you name - count as colleagues.",
      "Nothing is posted to Discourse; Taskuary only reads."] },
  reddit: { group: "Social", channel: "reddit", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["script app client id (reddit.com/prefs/apps)", "client_id"], ["script app secret", "client_secret"], ["your Reddit user name", "username"],
      ["authenticator setup key - only if your account has two-factor sign-in", "totp_key"]],
    secretLabel: "Reddit password",
    desc: "Replies, mentions and messages in your Reddit inbox come in and are sorted like everything else that comes in; an agent's post to a subreddit waits for your press.",
    howto: ["Create a script app at reddit.com/prefs/apps (any redirect URL) - it shows the client id under its name and the secret. A script app is Reddit's road for your own personal use.",
      "Enter both and your user name; paste your Reddit password (write-only). With two-factor sign-in, also paste the account's authenticator setup key (the letters under \"Can't scan the QR code?\" when you turn it on) - the card makes the code each time it signs in.",
      "Every sync brings in your inbox: replies to your posts and comments, mentions and messages. A Redditor is always a stranger's words.",
      "An agent can draft a post - the subreddit, a title, and text or a link, with the flair the subreddit asks for. It waits on the task as Post to Reddit; nothing is posted until you press it, and a subreddit's refusal is said on the card."] },
  youtube: { group: "Social", channel: "youtube", srcLabel: "Channel", srcPh: "added when you connect",
    fields: [["channel id (starts UC - YouTube Studio → Settings → Channel → Advanced)", "channel_id"]],
    secretLabel: "API key",
    desc: "New comments on your YouTube channel's videos come in and are sorted like everything else that comes in.",
    howto: ["Google Cloud console → APIs & Services → enable YouTube Data API v3 → Credentials → Create API key.",
      "Enter your channel id and paste the key (write-only). Connect finds the channel.",
      "Every sync brings in new comment threads on your videos; your own comments stay out. A commenter is always a stranger's words.",
      "Nothing is posted to YouTube; Taskuary only reads."] },
  calendly: { group: "Everything else", channel: "calendly", srcLabel: "Account", srcPh: "added when you connect",
    fields: [],
    secretLabel: "personal access token",
    desc: "New Calendly bookings come in with who booked and their answers, and are sorted like everything else that comes in.",
    howto: ["Calendly → Integrations & apps → API & webhooks → Generate new token.",
      "Paste it under Sign-in (write-only) - that is all the config.",
      "Every sync brings in upcoming meetings booked since the last poll, with the invitee's answers and the meeting link.",
      "Nothing is changed in Calendly; Taskuary only reads."] },
  shipstation: { group: "Everything else", channel: "shipstation", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["API key", "api_key"]],
    secretLabel: "API secret",
    desc: "ShipStation orders AWAITING SHIPMENT come in and are sorted like everything else that comes in.",
    howto: ["ShipStation → Settings → Account → API Settings shows the API key and secret.",
      "Enter the key and paste the secret (write-only).",
      "Every sync brings in orders awaiting shipment that changed recently, with their items, notes and ship-by date.",
      "Nothing is changed in ShipStation; Taskuary only reads."] },
  shopify: { group: "Everything else", channel: "shopify", srcLabel: "Shop", srcPh: "added when you connect",
    fields: [["shop (yourstore.myshopify.com)", "shop"]],
    secretLabel: "Admin API access token",
    desc: "Open Shopify orders NOT YET FULFILLED come in and are sorted like everything else that comes in.",
    howto: ["Shopify admin → Settings → Apps and sales channels → Develop apps → Create an app → Admin API scope read_orders → Install → reveal the Admin API access token.",
      "Enter the shop and paste the token (write-only).",
      "Every sync brings in open orders still to fulfil that changed since the last poll, with their items and note.",
      "A shopify_read report or agent reads any address under the Admin API (GET /products.json, /customers.json). An agent's shopify_write - an Admin GraphQL call - waits on its task as a card until you press it, and needs the app's write_ scopes."] },
  // ...a source that is also a keyed read (apireads.json): the same card's key serves the poll, the reports and the agents
  woocommerce: { group: "Everything else", channel: "woocommerce", srcLabel: "Shop", srcPh: "added when you connect",
    fields: [["shop address (https://shop.yourco.example)", "host"], ["consumer key (ck_...)", "consumer_key"]],
    secretLabel: "consumer secret (cs_...)",
    desc: "WooCommerce orders PAID AND WAITING TO SHIP come in and are sorted like everything else that comes in; reports and agents read orders, products and customers.",
    howto: ["WordPress admin: WooCommerce, then Settings, then Advanced, then REST API - Add key with Read permission.",
      "Enter the shop address and the consumer key, paste the consumer secret (write-only). Connect reads one order.",
      "Every sync brings in processing orders that changed since the last poll, with their items and the customer's note. A customer is a stranger until you trust the shop.",
      "A woocommerce_read report or agent asks any read under /wp-json/wc/v3 (GET /products?stock_status=outofstock). Nothing is changed in the shop."] },
  bigcommerce: { group: "Everything else", channel: "bigcommerce", srcLabel: "Store", srcPh: "added when you connect",
    fields: [["store hash (the code after /stores/ in the API path)", "store_hash"]],
    secretLabel: "API account access token",
    desc: "BigCommerce orders AWAITING FULFILLMENT come in and are sorted like everything else that comes in; reports and agents read orders, products and customers.",
    howto: ["BigCommerce control panel: Settings, then Store-level API accounts - Create API account with Orders and Products read-only. It shows the API path (with the store hash) and the access token.",
      "Enter the store hash, paste the access token (write-only). Connect reads the store.",
      "Every sync brings in orders awaiting fulfillment that changed since the last poll. A customer is a stranger until you trust the store.",
      "A bigcommerce_read report or agent asks any read under the store's API (GET /v3/catalog/products). Nothing is changed in the store."] },
  instagram: { group: "Social", channel: "instagram", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["Instagram professional account id (a number)", "ig_user_id"]],
    secretLabel: "access token",
    desc: "Comments on your recent Instagram posts come in and are sorted like everything else that comes in; reports and agents read your posts and insights.",
    howto: ["Your Instagram professional account must be linked to a Facebook Page. In Meta Business settings: Users, then System users - add one, give it the Page and the Instagram account, then Generate new token with instagram_basic and instagram_manage_comments. A system user's token does not expire; a sign-in on the card comes later.",
      "Enter the account id (Graph API Explorer: GET me/accounts?fields=instagram_business_account) and paste the token (write-only). Connect finds the account.",
      "Every sync brings in new comments on your ten latest posts; your own replies stay out. A commenter is always a stranger's words.",
      "Nothing is posted to Instagram; Taskuary only reads."] },
  facebook_pages: { group: "Social", channel: "facebook_pages", srcLabel: "Page", srcPh: "added when you connect",
    fields: [["Page id (a number)", "page_id"]],
    secretLabel: "Page access token",
    desc: "Comments on your Facebook Page's posts and messages to your Page come in and are sorted like everything else that comes in; reports and agents read posts and insights.",
    howto: ["In Meta Business settings: Users, then System users - add one, give it the Page, then Generate new token with pages_read_engagement, pages_read_user_content and pages_messaging. A sign-in on the card comes later.",
      "Enter the Page id and paste the token (write-only). Connect finds the Page.",
      "Every sync brings in new comments on the Page's ten latest posts and conversations whose last message is not the Page's. Everyone who writes is a stranger's words until you trust them.",
      "Nothing is posted or replied from here; Taskuary only reads."] },
  x: { group: "Social", channel: "x", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["your X handle, without the @", "username"], ["API key (to post)", "consumer_key"], ["API key secret (to post)", "consumer_secret"],
      ["access token (to post)", "access_token"], ["access token secret (to post)", "access_secret"]],
    secretLabel: "app bearer token",
    desc: "Posts on X that mention you come in and are sorted like everything else that comes in; reports and agents read posts and users. Posting needs your own X developer app, and X's plan for it limits what it may post.",
    howto: ["developer.x.com: Projects and Apps, then your app, then Keys and tokens - the Bearer Token. Reading mentions needs a paid API plan; the free one cannot.",
      "Enter your handle and paste the token (write-only). Connect finds your account.",
      "Every sync brings in new posts that mention you. Everyone on X is a stranger's words until you trust them. Direct messages need a sign-in as you, which comes later.",
      "To post: in the same app, User authentication settings - set the permissions to Read and write. Then Keys and tokens - the API key and secret, and an access token and secret made after that change. Enter all four (the secrets are write-only).",
      "An agent can draft a post of up to 280 characters, with a picture. It waits on the task as Post to X; nothing is posted until you press it. How many posts X allows is your app's plan."] },
  wordpress: { group: "Social", channel: "wordpress", srcLabel: "Site", srcPh: "added when you connect",
    fields: [["site address (https://blog.yourco.example)", "host"], ["your WordPress user name", "user"]],
    secretLabel: "application password",
    desc: "WordPress comments AWAITING YOUR MODERATION come in and are sorted like everything else that comes in; reports and agents read posts, pages and comments.",
    howto: ["WordPress admin: Users, then Profile, then Application Passwords - add one. The account must be able to moderate comments (an editor or an administrator).",
      "Enter the site address and your user name, paste the application password (write-only). Connect checks you may moderate.",
      "Every sync brings in comments held for moderation since the last poll. A commenter is always a stranger's words.",
      "A wordpress_read report or agent asks any read under /wp-json/wp/v2 (GET /posts?status=draft). Nothing is approved, posted or changed from here."] },
  square: { group: "Everything else", channel: "square", srcLabel: "Business", srcPh: "added when you connect",
    fields: [],
    secretLabel: "access token",
    desc: "Square disputes WAITING ON YOUR EVIDENCE come in and are sorted like everything else that comes in.",
    howto: ["Square Developer Console → your app → Credentials → Production access token (or a personal access token).",
      "Paste it under Sign-in (write-only).",
      "Every sync brings in disputes in evidence-required, with the amount, reason and due date.",
      "A square_read report or agent reads payments, orders, customers and invoices (GET /v2/payments, POST /v2/orders/search). An agent's square_write - a customer or an invoice - waits on its task as a card until you press it."] },
  paypal: { group: "Everything else", channel: "paypal", srcLabel: "Account", srcPh: "added when you connect",
    fields: [["app client id (developer.paypal.com → Apps & Credentials)", "client_id"], ["sandbox (yes for a sandbox app)", "sandbox"]],
    secretLabel: "app secret",
    desc: "PayPal disputes that NEED YOUR ACTION come in and are sorted like everything else that comes in.",
    howto: ["developer.paypal.com → Apps & Credentials → Live → Create app; under Features keep Disputes on.",
      "Enter the client id and paste the secret (write-only).",
      "Every sync brings in disputes waiting on your action, with the amount and reason, linking to the Resolution Center.",
      "Nothing is changed in PayPal; Taskuary only reads."] },
  discord: { group: "Messaging", channel: "discord", srcLabel: "Channel IDs", srcPh: "1234567890123456789",
    fields: [pollSecondsField("discord")],
    secretLabel: "bot token",
    desc: "Watch Discord channels with a bot — messages come in and are sorted like everything else that comes in, and approved replies post back to the channel.",
    howto: ["Create an app at discord.com/developers → Bot → Reset Token, and turn ON the Message Content intent.",
      "Invite the bot to your server with permission to read (and send, for replies in) the channels you'll watch.",
      "Paste the bot token under Sign-in (write-only).",
      "Add each channel ID under Sources (Discord → Settings → Advanced → Developer Mode, then right-click a channel → Copy Channel ID).",
      "Approving a drafted reply posts it into the same channel as the bot."],
    agent: ["The Discord app and bot are the owner's to create (discord.com/developers > Bot > Reset Token, Message Content intent ON, invited to the server). Ask for the bot token and save it as Secret.",
      "List the channels yourself: GET https://discord.com/api/v10/users/@me/guilds with header Authorization: Bot <token>, then GET https://discord.com/api/v10/guilds/<id>/channels for each server; text channels have type 0. Show names, ask which to watch, add each chosen id with POST {base}/api/sources{hdr} and JSON {\"Channel\": \"discord\", \"Address\": \"<channel id>\", \"ConnectorId\": {cid}, \"Active\": true}.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}), turn the connector on, SETUP DONE."] },
  /* Four more chat servers, all shaped like Discord above: a room id per source, and a reply
     goes back in. Three of them are the same object with different spelling - a server you host
     and a token - which is why they read almost identically. Google Chat is the odd one: OAuth
     rather than a token, and it borrows the Gmail card's client so there is one registration in
     Google Cloud rather than two. */
  mattermost: { group: "Messaging", channel: "mattermost", srcLabel: "Channel IDs", srcPh: "4xp9fdt7pbgiijzwbn3qf6qc4c",
    fields: [["server url", "base_url", "https://chat.yourcompany.com"], pollSecondsField("mattermost")],
    secretLabel: "personal access token (write-only)",
    desc: "Your own Mattermost server — watched channels come in and are sorted like everything else that comes in, and approved replies post back into the channel.",
    howto: ["An admin turns on personal access tokens: System Console → Integrations → Integration Management.",
      "Your Profile → Security → Personal Access Tokens → Create. Paste it under Sign-in (write-only).",
      "Enter the server url (https://chat.yourcompany.com — no /api/v4, that is added).",
      "Add each channel ID under Sources (open a channel → View Info shows its ID).",
      "Connect authenticates for real; approving a drafted reply posts it into the same channel."],
    agent: ["Ask the owner for the server url and a personal access token (Profile > Security > Personal Access Tokens; an admin must enable them first). Save the url as base_url and the token as Secret.",
      "List the channels yourself: GET {base_url}/api/v4/users/me/teams with header Authorization: Bearer <token>, then GET {base_url}/api/v4/users/me/teams/<team id>/channels. Show names, ask which to watch, add each chosen id with POST {base}/api/sources{hdr} and JSON {\"Channel\": \"mattermost\", \"Address\": \"<channel id>\", \"ConnectorId\": {cid}, \"Active\": true}.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}), turn the connector on, SETUP DONE."] },
  rocketchat: { group: "Messaging", channel: "rocketchat", srcLabel: "Room IDs", srcPh: "GENERAL",
    fields: [["server url", "base_url", "https://chat.yourcompany.com"],
      ["user id (issued beside the token)", "user_id", "", "Rocket.Chat authenticates with two values: the token and the id of the user it belongs to. Only the token is a secret."],
      pollSecondsField("rocketchat")],
    secretLabel: "personal access token (write-only)",
    desc: "Rocket.Chat rooms come into your list, replies back in the room. Two values, not one — the token and the user id issued with it.",
    howto: ["Avatar → My Account → Personal Access Tokens → Add. Rocket.Chat shows a TOKEN and a USER ID; you need both.",
      "Paste the token under Sign-in (write-only) and the user id in its own field.",
      "Enter the server url (https://chat.yourcompany.com — no /api/v1, that is added).",
      "Add each room ID under Sources. The room name works for public channels; a private room needs its rid.",
      "Connect authenticates for real; approving a drafted reply posts it into the same room."],
    agent: ["Ask the owner for the server url, a personal access token AND the user id shown beside it (avatar > My Account > Personal Access Tokens). Save url as base_url, the user id as user_id, the token as Secret.",
      "List the rooms yourself: GET {base_url}/api/v1/channels.list with headers X-Auth-Token and X-User-Id. Show names, ask which to watch, add each with POST {base}/api/sources{hdr} and JSON {\"Channel\": \"rocketchat\", \"Address\": \"<room id>\", \"ConnectorId\": {cid}, \"Active\": true}.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}), turn the connector on, SETUP DONE."] },
  matrix: { group: "Messaging", channel: "matrix", srcLabel: "Room IDs", srcPh: "!AbCdEf:matrix.org",
    fields: [["homeserver url (blank = matrix.org)", "base_url", "https://matrix-client.matrix.org"], pollSecondsField("matrix")],
    secretLabel: "access token (write-only)",
    desc: "Any Matrix homeserver — matrix.org or your own. Rooms come in and are sorted like everything else that comes in and replies go back as your account, not a bot.",
    howto: ["In Element: Settings → Help & About → Advanced → Access Token. Copy it.",
      "Paste it under Sign-in (write-only). Leave the homeserver blank for matrix.org.",
      "Add each room ID under Sources — Room Settings → Advanced → Internal room ID (!AbCdEf:matrix.org).",
      "The account must have JOINED the room; an access token grants what that account can see, nothing more.",
      "Connect authenticates for real; approving a drafted reply posts it into the same room."],
    agent: ["Ask the owner for an access token (Element > Settings > Help & About > Advanced > Access Token) and, if not matrix.org, the homeserver url. Save the url as base_url and the token as Secret.",
      "List the rooms yourself: GET {base_url}/_matrix/client/v3/joined_rooms with header Authorization: Bearer <token>, then GET .../rooms/<id>/state/m.room.name for each name. Show them, ask which to watch, add each with POST {base}/api/sources{hdr} and JSON {\"Channel\": \"matrix\", \"Address\": \"<!room:server>\", \"ConnectorId\": {cid}, \"Active\": true}.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}), turn the connector on, SETUP DONE."] },
  google_chat: { group: "Messaging", channel: "google_chat", srcLabel: "Space names", srcPh: "spaces/AAAAxxxxxxx",
    fields: [["Google OAuth client id (blank = reuse the Gmail card's)", "google_client_id"],
      ["Google OAuth client secret (blank = reuse the Gmail card's)", "google_client_secret"],
      pollSecondsField("google_chat")],
    secretLabel: "Google refresh token (write-only)",
    desc: "Google Chat spaces come in and are sorted like everything else that comes in, replies back into the space. Reuses the Gmail card's OAuth client, so there is one registration in Google Cloud rather than two.",
    howto: ["In Google Cloud: enable the Google Chat API on the project whose OAuth client you use (the Gmail card's, if you have one).",
      "Run the OAuth consent flow with scopes chat.messages and chat.spaces.readonly, and paste the refresh token under Sign-in (write-only).",
      "Leave the client id and secret blank to reuse the Gmail card's; fill them only for a separate project.",
      "Add each space under Sources (spaces/AAAAxxxxxxx — Manage Space → the URL carries it).",
      "The account must already be IN the space. Nothing here can join one for you."],
    agent: ["This one needs the owner: the Chat API enabled on a Google Cloud project, and an OAuth refresh token with scopes chat.messages and chat.spaces.readonly. Ask for the refresh token and save it as Secret; leave google_client_id/secret blank if a Gmail card is already connected.",
      "List the spaces yourself after the token is saved: POST {base}/api/connectors/{cid}/test{hdr} names them. Ask which to watch, add each with POST {base}/api/sources{hdr} and JSON {\"Channel\": \"google_chat\", \"Address\": \"spaces/AAAA…\", \"ConnectorId\": {cid}, \"Active\": true}.",
      "Turn the connector on, SETUP DONE."] },
  anthropic: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"]], secretLabel: "API key",
    desc: "Claude via the Anthropic API - sorts what comes in once it is on.",
    howto: ["Create an API key at console.anthropic.com → API keys.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip through the model.",
      "Then every new inbound message is classified by the model, guided by SOUL.md - the first active AI connector wins."] },
  openai: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"]], secretLabel: "API key",
    desc: "OpenAI models to sort what comes in.",
    howto: ["Create an API key at platform.openai.com.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on to sort what comes in - the first AI card that is on does it."] },
  azure_openai: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["Endpoint", "endpoint", "https://YOUR-RESOURCE.openai.azure.com"], ["Deployment name", "deployment"], ["API version (optional)", "api_version"]], secretLabel: "API key",
    desc: "Your Azure OpenAI deployment to sort what comes in - endpoint + deployment + key.",
    howto: ["Azure Portal → your Azure OpenAI resource → Keys and Endpoint.",
      "Enter the endpoint (https://YOUR-RESOURCE.openai.azure.com), the deployment name, and optionally an api_version.",
      "Paste a key under Sign-in. Connect runs a real round trip through the deployment."] },
  openrouter: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"]], secretLabel: "API key",
    desc: "One key, the whole catalog — open-weights and closed models, through OpenRouter's OpenAI-compatible API.",
    howto: ["Create a key at openrouter.ai → Keys.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      `Connect runs a real round trip. Turn it on for sorting, drafts, the digest and what Taskuary learns.md — or pick it explicitly under ${placeName("sorting")}.`] },
  meta: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url (default https://api.meta.ai/v1)", "base_url"]],
    secretLabel: "Meta Model API key",
    desc: "Meta's Muse Spark models through the Meta Model API, billed per token — for sorting what comes in; coding sessions use the muse CLI.",
    howto: ["Create a key at dev.meta.ai → API keys (a payment method is required; Meta publishes no free tier).",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "A model marked -contributor costs about a twelfth as much — because you opt in to Meta using your prompts and completions to improve its products, and it is rate-limited to 100 requests/minute against 3,000. Do not point it at real work mail unless you mean to share it.",
      `Connect runs a real round trip. Turn it on for sorting, drafts and the digest — or pick it explicitly under ${placeName("sorting")}.`,
      `This is the TRIAGE road. For coding sessions on Muse Spark, install the muse CLI under ${placeName("ai_apps")} (Windows, macOS and Linux).`] },
  // NINE PROVIDERS, ONE SURFACE. Each of these speaks the OpenAI chat-completions schema exactly,
  // so llm.py holds them as a table (OPENAI_COMPATIBLE) rather than nine branches, and a card here
  // is a base url and a key - its model is his pick from what it lists. base_url is offered on every one for the same reason
  // ollama's is: a gateway or proxy in front of any of them still speaks this surface.
  // HIPAA AI (llm.OPENAI_COMPATIBLE): an organisation's own AI behind its gateway - the access code IS the person's gateway key
  hipaa_ai: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    // the address comes WITH the code, and this build ships none (llm.HIPAA_AI_URL) - the card that asked only for the code could never connect
    fields: [["Gateway address", "base_url", "https://", GATEWAY_HINT]], secretLabel: "Access code",
    desc: "Your organisation's own AI, run in its own cloud - switched on with the access code it sent you. Nothing to install, no API account of your own.",
    howto: ["Paste the gateway address and the access code you were sent. The code is yours alone - usage is counted against it.",
      "The address starts with https:// - with or without /v1 at the end, either works.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  groq: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Open-weights models at the fastest tokens-per-second anywhere, on a free tier generous enough to sort a real mailbox.",
    howto: ["Create a key at console.groq.com → API Keys. Free, no card.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  cerebras: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Wafer-scale silicon running Llama faster than an ordinary GPU can — free tier, no card.",
    howto: ["Create a key at cloud.cerebras.ai → API Keys.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip."] },
  gemini: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Google's Gemini through its OpenAI-compatible endpoint — a free tier that needs only a Google account.",
    howto: ["Create a key at aistudio.google.com → Get API key. Free tier, no card.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip."] },
  vertex_ai: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["Project id", "project"], ["Location (default global)", "location"], ["Model", "model"]], secretLabel: "API key",
    desc: "Gemini and partner models through Google Cloud's Agent Platform (Vertex AI) - project + API key.",
    howto: ["Google Cloud console → Agent Platform (Vertex AI) → API keys: create a key. The project id is in the console's project picker.",
      "Enter the project id; leave location blank for global, or name a region (us-central1). Pick its model from the ones it lists; a partner model is named with its publisher.",
      "Paste the key under Sign-in. Connect runs a real round trip."] },
  deepseek: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Open reasoning models at roughly a tenth of the usual price — the cheapest capable AI here for sorting.",
    howto: ["Create a key at platform.deepseek.com → API keys (prepaid balance, no subscription).",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip."] },
  mistral: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "European models under EU data rules — the one to reach for when the mail must not cross the Atlantic.",
    howto: ["Create a key at console.mistral.ai → API Keys (there is a free tier).",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip."] },
  together: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Two hundred open models behind one key, priced per million tokens with no subscription.",
    howto: ["Create a key at api.together.xyz → Settings → API Keys.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip."] },
  xai: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "xAI's Grok on the OpenAI surface.",
    howto: ["Create a key at console.x.ai → API Keys (a payment method is required).",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip."] },
  cohere: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Command models, strong at retrieval and summarising, through Cohere's OpenAI-compatible surface.",
    howto: ["Create a key at dashboard.cohere.com → API keys. Trial keys are free and rate-limited.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip."] },
  // A search engine shaped like a model: Sonar answers with the live web behind it and cites what
  // it read, so it belongs among the brains even though the value is the retrieval, not the words.
  perplexity: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Sonar answers a question with the live web behind it and cites what it read — a search engine shaped like a model.",
    howto: ["Create a key at perplexity.ai → Settings → API (prepaid credit).",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Useful as the brain for a research report rather than for sorting."] },
  fireworks_ai: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Open models on fast serverless inference - one key, any model in its library.",
    howto: ["Create a key at app.fireworks.ai → Settings → API Keys.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  nvidia_nim: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Open models served by NVIDIA's NIM microservices, with free credits to start.",
    howto: ["Create a key at build.nvidia.com → any model → Get API Key.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  sambanova: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Llama and other open models on SambaNova's own chips - fast, with a free tier.",
    howto: ["Create a key at cloud.sambanova.ai → APIs.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  deepinfra: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Open models at low per-token prices, pay as you go.",
    howto: ["Create a key at deepinfra.com → Dashboard → API Keys.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  novita: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Open models on pay-as-you-go GPUs, one key for the whole library.",
    howto: ["Create a key at novita.ai → Settings → Key Management.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  hyperbolic: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Open models on low-cost GPU inference.",
    howto: ["Create a key at app.hyperbolic.ai → Settings → API Keys.",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  bedrock: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model", "model"], ["base_url", "base_url"]], secretLabel: "API key",
    desc: "Models in your own AWS account through Bedrock's chat completions - with a Bedrock API key.",
    howto: ["Create a key at AWS console → Amazon Bedrock → API keys (a Bedrock API key, not an access key pair).",
      "Paste it under Sign-in, then pick a model from the ones it lists - Connect asks for one.",
      "Connect runs a real round trip. Turn it on for sorting, drafts and the digest."] },
  // A decision model, not a brain. It sits in this group because it is an AI card you paste a key
  // on, but it is offered in exactly ONE picker (Settings → Which AI does what → Where reports go): it
  // emits no text at all, so chosen as the Assistant's brain it would have nothing to say.
  // The owner's ChatGPT plan through Sign in with ChatGPT (chatgptauth.py) - no key; the sign-in box at the top of
  // the card IS the credential, and it is a brain like any other once signed in.
  chatgpt: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["model (blank = the first model your plan lists)", "model"]], secretLabel: null,
    // the allowance and the cap are the sign-in box's own words, right above this line - said twice, one under the other
    desc: "Your ChatGPT plan as Taskuary's AI - sorting, the Assistant, reports.",
    howto: ["Sign in with ChatGPT above: your browser opens auth.openai.com, you sign in with your own ChatGPT account and allow plan usage, and the card finishes by itself.",
      `Then pick it as a brain under ${placeName("sorting")}. It is text only: screenshots are not sent, and it has no tools.`,
      "Set or raise the weekly cap for Taskuary in ChatGPT's settings. When the cap is used up the brain stops and says so - it does not fall back to paid credits unless you allow that in ChatGPT.",
      "Connect runs a real round trip on your plan."] },
  typesafe: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [], secretLabel: "API key",
    desc: "TypeSafe's Jev — answers typed questions with calibrated probabilities instead of words. It can decide where a finished report goes; it cannot write one.",
    howto: ["Create a key at typesafe.ai → API keys.",
      "Paste it under Sign-in. Connect asks Jev one real question and reports the confidence it came back with — there is no completion to run.",
      `Then pick it under ${placeName("sorting")} → Where reports go. It appears in no other AI picker, on purpose.`,
      "Before you trust it: open a report with an AI routing line and press try it on the last 5 runs, with and without this chosen. That replays both judges over the same real runs."] },
  subq: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["chat model (Savant - writes)", "model"], ["decision model (Snap - decides; blank = subq-snap-latest)", "decision_model", "subq-snap-latest"]],
    secretLabel: "API key",
    desc: "SubQ's models on one key: Savant writes like any chat model, and Snap decides - typed questions answered with calibrated probabilities, for where a finished report goes and the order of what you pick as you type.",
    howto: ["Create a key at console.subq.ai → API keys.",
      "Paste it under Sign-in, then pick a chat model (a Savant) and, if you want another than the latest, a decision model (a Snap) from what your key lists.",
      "Connect asks Snap one real question and Savant one real completion, and reports each - or SubQ's exact error, such as model_not_allowed when the key may not call that model.",
      `Then pick it under ${placeName("sorting")} → Where reports go. To order what you pick as you type, choose it under Settings → Which AI does what → Suggestions by.`,
      "Before you trust it: open a report with an AI routing line and press try it on the last 5 runs, with and without this chosen. That replays both judges over the same real runs."] },
  ollama: { group: "AI — agents & models", channel: "ai", srcLabel: null,
    fields: [["base_url (default http://127.0.0.1:11434)", "base_url"], ["model — required, e.g. llama3.2 / qwen2.5", "model"]],
    secretLabel: "API key (optional — a local server rarely needs one)",
    desc: "Open-source models on YOUR machine — Ollama out of the box, or any OpenAI-compatible server (LM Studio, llama.cpp, vLLM). Your mail never leaves the box.",
    howto: ["Install Ollama (ollama.com) and pull a model: ollama pull llama3.2 — or point Base URL at LM Studio (http://127.0.0.1:1234), llama.cpp or vLLM.",
      "Enter the model name (ollama list shows what's installed). No key needed for a local server.",
      `Connect runs a real round trip through the local model, then makes it the triage brain — or pick it under ${placeName("sorting")}.`,
      `For the CODING side, local models ride the CLI road instead: add any CLI that reads a prompt on stdin under ${placeName("ai_apps")}.`],
    agent: ["Check for a local server yourself: GET http://127.0.0.1:11434/api/tags (Ollama) - and http://127.0.0.1:1234/v1/models for LM Studio. If Ollama is not installed, ask the owner once whether to install it, then do it (winget install Ollama.Ollama on Windows, brew install ollama on a Mac, the ollama.com script on Linux) and start it.",
      "If /api/tags lists no models, ask which to pull (suggest llama3.2 for a laptop, qwen2.5 for more headroom) and run `ollama pull <model>` yourself - it downloads gigabytes, so say so and wait for it.",
      "Save model (and base_url only if not the default) in ConfigJson; no Secret. Test (POST {base}/api/connectors/{cid}/test{hdr}) runs a real round trip. Turn the connector on and say SETUP DONE - and that the owner can pick it as the triage brain under Settings."] },
  /* ── AI — voice: speech to text. A voice note on WhatsApp or Telegram is transcribed by the first
     active one of these and goes through triage as text; without one it still lands, marked "not
     transcribed", with the audio attached for a later click. The same connector powers the mic in
     the prompt boxes. Cheapest hosted: Groq (free tier, ~$0.04/hour after). Best accuracy: ElevenLabs
     Scribe / Deepgram Nova-3 / OpenAI gpt-4o-transcribe. Private: Local Whisper, or any Whisper server. ── */
  gemini_stt: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["model (default gemini-3.5-transcribe)", "model"], ["language code (optional, e.g. en-US — blank = auto)", "language"]],
    secretLabel: "Google Gemini API key",
    desc: "Google Gemini transcription — accurate speech-to-text with native custom-vocabulary biasing for names, acronyms and system terms.",
    howto: ["Create a paid Gemini API key in Google AI Studio. Do not put the key in the browser — Taskuary stores it on this server.",
      "Paste the key under Sign-in. The default gemini-3.5-transcribe model understands the shared vocabulary configured on this page.",
      "Connect uploads one second of silence, transcribes it, and immediately deletes the temporary Google file. Then it can transcribe voice notes and every Taskuary mic."],
    agent: ["Ask the owner for a paid Gemini API key from Google AI Studio and save it as Secret; never expose it in browser code or output.",
      "Leave model blank for gemini-3.5-transcribe unless the owner explicitly names another transcription model. Test the card, turn it on, and say SETUP DONE."] },
  groq_stt: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["model (default whisper-large-v3-turbo; whisper-large-v3 is more accurate)", "model"], ["language code (optional, e.g. en — blank = auto)", "language"]],
    secretLabel: "Groq API key (gsk_…)",
    desc: "Whisper on Groq — the cheapest hosted transcription (free tier; ~$0.04 per audio hour after) and the fastest: an hour of audio in seconds.",
    howto: ["Create a key at console.groq.com → API Keys (a free account is enough to start).",
      "Paste it under Sign-in (write-only). Optionally set a model: whisper-large-v3-turbo (default, cheapest) or whisper-large-v3 (more accurate).",
      "Connect sends a second of silence through the real endpoint. Then voice notes on WhatsApp and Telegram arrive as text; the mic in the prompt boxes works too.",
      "Audio is billed with a 10-second minimum per request; a voice note is one request."] },
  openai_stt: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["model (default gpt-4o-mini-transcribe; gpt-4o-transcribe or whisper-1)", "model"], ["language code (optional)", "language"]],
    secretLabel: "OpenAI API key",
    desc: "OpenAI transcription — gpt-4o-mini-transcribe is cheap ($0.003/min) and accurate; gpt-4o-transcribe is the accuracy leader on independent benchmarks.",
    howto: ["Create an API key at platform.openai.com (the same key as the OpenAI triage connector works).",
      "Paste it under Sign-in; optionally set a model.",
      "Connect sends a second of silence through the real endpoint. Then it can transcribe voice notes and power the mic."] },
  deepgram: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["model (default nova-3)", "model"], ["language code (optional; nova-3 detects it otherwise)", "language"]],
    secretLabel: "Deepgram API key",
    desc: "Deepgram Nova-3 — the fastest hosted API, ~$0.26 per audio hour, very strong accuracy, generous free credit to start.",
    howto: ["Create a key at console.deepgram.com → API Keys (new accounts get free credit).",
      "Paste it under Sign-in. Connect sends a second of silence through the real endpoint.",
      "Then it can transcribe voice notes and power the mic."] },
  assemblyai: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["model (optional, e.g. universal)", "model"], ["language code (optional; detected otherwise)", "language"]],
    secretLabel: "AssemblyAI API key",
    desc: "AssemblyAI Universal — strong accuracy across many languages, with free hours to start.",
    howto: ["Create a key at assemblyai.com → Dashboard → API Keys.",
      "Paste it under Sign-in. Connect sends a second of silence through the real endpoint.",
      "Then it can transcribe voice notes and power the mic."] },
  speechmatics: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["region (eu1 or us1, default eu1)", "region"], ["language code (default auto)", "language"], ["operating point (standard or enhanced)", "model"]],
    secretLabel: "Speechmatics API key",
    desc: "Speechmatics batch transcription — 50+ languages, EU or US processing, with free hours each month.",
    howto: ["Create a key at portal.speechmatics.com → API Keys.",
      "Paste it under Sign-in. Connect sends a second of silence through the real endpoint.",
      "Then it can transcribe voice notes and power the mic."] },
  gladia: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["language code (optional; detected otherwise)", "language"]],
    secretLabel: "Gladia API key",
    desc: "Gladia — multilingual transcription with code-switching, with free hours each month.",
    howto: ["Create a key at app.gladia.io → API keys.",
      "Paste it under Sign-in. Connect sends a second of silence through the real endpoint.",
      "Then it can transcribe voice notes and power the mic."] },
  azure_speech: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["endpoint (https://<resource>.cognitiveservices.azure.com)", "endpoint"], ["or region (e.g. eastus)", "region"], ["locale (default en-US)", "language"]],
    secretLabel: "Speech resource key",
    desc: "Azure AI Speech fast transcription — your company's own Azure Speech resource, one call per file.",
    howto: ["Create a key at Azure portal → your Speech resource → Keys and Endpoint.",
      "Paste it under Sign-in. Connect sends a second of silence through the real endpoint.",
      "Then it can transcribe voice notes and power the mic."] },
  amazon_transcribe: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["S3 bucket the audio may go to", "bucket"], ["region (e.g. us-east-1)", "region"], ["access key id (blank = this computer's AWS sign-in)", "access_key_id"],
             ["language code (optional; detected otherwise, e.g. en-US)", "language"]],
    secretLabel: "secret access key (write-only; blank = this computer's AWS sign-in)",
    desc: "Amazon Transcribe on your own AWS account — each clip goes to your S3 bucket, is transcribed there, and both the audio and its transcript are deleted once read.",
    howto: ["Make an S3 bucket in the region you use, and an IAM user allowed only s3:PutObject, GetObject and DeleteObject on it plus transcribe:StartTranscriptionJob and GetTranscriptionJob.",
      "Enter the bucket, region and access key id, and paste the secret access key. boto3 is the driver: pip install boto3 (or press Install).",
      "Connect sends a second of silence through a real job. Then it can transcribe voice notes and power the mic."] },
  elevenlabs_stt: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["model (default scribe_v2)", "model"], ["language code (optional)", "language"]],
    secretLabel: "ElevenLabs API key",
    desc: "ElevenLabs Scribe — top-tier accuracy across 99 languages, ~$0.22 per audio hour; the pick when notes arrive in several languages.",
    howto: ["Create a key at elevenlabs.io → Profile → API Keys.",
      "Paste it under Sign-in. Connect sends a second of silence through the real endpoint.",
      "Then it can transcribe voice notes and power the mic."] },
  stt_server: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["base URL (default http://127.0.0.1:8000/v1 — speaches / faster-whisper-server; whisper.cpp server uses its own port)", "base_url"],
      ["model (as the server names it, e.g. Systran/faster-whisper-small)", "model"], ["language code (optional)", "language"]],
    secretLabel: "API key (optional — a local server rarely needs one)",
    desc: "Any speech-to-text server speaking the OpenAI audio endpoint: speaches (faster-whisper), whisper.cpp server, LocalAI — audio stays on your network.",
    howto: ["Run a server: `pip install speaches` (or docker) for faster-whisper with an OpenAI-compatible API, or whisper.cpp's server with the OpenAI endpoint on, or LocalAI.",
      "Enter its base URL and the model name it serves. No key unless you put one in front of it.",
      "Connect sends a second of silence. Then it can transcribe voice notes and power the mic."],
    agent: ["Check whether a server already answers: GET http://127.0.0.1:8000/v1/models (speaches) and the whisper.cpp / LocalAI ports the owner names. If none, ask which they want and install it yourself (pip install speaches, then start it as a background process); confirm /v1/models lists a model.",
      "Save base_url and model in ConfigJson (no Secret unless the server wants one), Test (POST {base}/api/connectors/{cid}/test{hdr}), turn it on, SETUP DONE."] },
  tinyasr: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["language code (default en)", "language"]],
    secretLabel: null,
    desc: "Speech to text on this computer, no key and no server. Fast on an ordinary laptop, and the audio never leaves the computer.",
    howto: ["Press Connect. The first one adds two small packages and downloads the model for your language, about 90 MB in all.",
      "Speak another language? Put its code in the box, such as es, fr or he. One language at a time.",
      "Names it gets wrong? Add them to the shared voice vocabulary and it listens for them.",
      "Turn it on, and voice notes and the mic are transcribed here."],
    agent: ["Leave the language blank for English, else save its code as language in ConfigJson.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}) - tell the owner the first one downloads about 90 MB - turn it on, SETUP DONE."] },
  local_whisper: { group: "AI — voice", channel: "ai", srcLabel: null,
    fields: [["model size (default small; base is faster, medium is more accurate)", "model"], ["language code (optional)", "language"],
      ["device (default cpu; cuda with an NVIDIA GPU)", "device"]],
    secretLabel: null,
    desc: "Whisper on this machine, no key and no server — faster-whisper inside Taskuary. Audio never leaves the box; the first run downloads the model.",
    howto: ["Press Connect: faster-whisper is the one optional package the desktop build does NOT ship (200MB, and it downloads models on top), so the card offers an Install button and puts it where this Taskuary imports from.",
      "Pick a model size: small is a good default on a laptop CPU; medium if you have the patience or a GPU.",
      "Connect downloads the model on first use (a few hundred MB) and transcribes a second of silence. Then voice notes are transcribed locally."],
    agent: ["Run `pip show faster-whisper` in the environment Taskuary runs in; if missing, install it yourself: pip install taskuary[voice]. Check for an NVIDIA GPU (nvidia-smi) and set device cuda only if there is one.",
      "Save model (small unless the owner wants otherwise) in ConfigJson, Test (POST {base}/api/connectors/{cid}/test{hdr}) - warn the owner the first Test downloads the model - turn it on, SETUP DONE."] },
  openai_image: { group: "AI — images", channel: "ai", srcLabel: null,
    fields: [["model (default gpt-image-1)", "model"], ["base URL (optional — default https://api.openai.com/v1)", "base_url"]],
    secretLabel: "OpenAI API key",
    desc: "OpenAI image generation — gpt-image-1 renders text inside a picture legibly, which matters for diagrams and mock-ups.",
    howto: ["Create an API key at platform.openai.com. Do not paste it into the browser; Taskuary keeps it on this server.",
      "Leave model blank for gpt-image-1 unless you want an older DALL-E model.",
      "Connect draws one small grey square and keeps nothing. Then an agent asked for a picture will use this card."],
    agent: ["Ask the owner for an OpenAI API key and save it as Secret; never print it.",
      "Leave model blank unless the owner names one. Test the card, turn it on, and say SETUP DONE."] },
  azure_openai_image: { group: "AI — images", channel: "ai", srcLabel: null,
    fields: [["endpoint (https://<name>.openai.azure.com)", "endpoint"], ["deployment name", "deployment"], ["api version (default 2025-04-01-preview)", "api_version"]],
    secretLabel: "Azure OpenAI key",
    desc: "The same models through your own Azure tenant — the prompt stays inside your subscription and its data agreements.",
    howto: ["In Azure AI Foundry, deploy an image model and copy the endpoint and key from Keys and Endpoint.",
      "Enter the DEPLOYMENT name you gave it, not the model name. On Azure the deployment is the model.",
      "Connect draws one small grey square."],
    agent: ["Ask for the endpoint, the deployment name and a key. The deployment name is the owner's own label; never guess it.",
      "Save endpoint and deployment in ConfigJson and the key as Secret, Test, turn it on, SETUP DONE."] },
  xai_image: { group: "AI — images", channel: "ai", srcLabel: null,
    fields: [["model (default grok-2-image)", "model"]],
    secretLabel: "xAI API key",
    desc: "xAI's image model, on the same OpenAI-shaped endpoint — useful if you already hold an xAI key.",
    howto: ["Create a key at console.x.ai and paste it under Sign-in.",
      "Leave model blank for grok-2-image.",
      "Connect draws one small grey square."],
    agent: ["Ask the owner for an xAI key, save it as Secret, Test, turn it on, SETUP DONE."] },
  image_server: { group: "AI — images", channel: "ai", srcLabel: null,
    fields: [["base URL (default http://127.0.0.1:7860/v1)", "base_url"], ["model (as the server names it)", "model"]],
    secretLabel: "API key (optional — a local server rarely needs one)",
    desc: "Any server speaking the OpenAI images endpoint — ComfyUI or Automatic1111 behind a compatible proxy, LocalAI, vLLM. Nothing leaves the machine and nothing is billed.",
    howto: ["Start your server and confirm it answers POST {base}/images/generations.",
      "Enter its base URL and the model name it serves. No key unless you put one in front of it.",
      "Connect draws one small grey square through the real endpoint."],
    agent: ["Check whether a server already answers on the port the owner names before installing anything.",
      "Save base_url and model in ConfigJson (no Secret unless the server wants one), Test, turn it on, SETUP DONE."] },
  gemini_image: { group: "AI — images", channel: "ai", srcLabel: null,
    fields: [["model (default gemini-3-flash-image)", "model"]],
    secretLabel: "Google Gemini API key",
    desc: "Google's image model — fast, cheap, and strong at editing an idea in words rather than restarting from scratch.",
    howto: ["Create a Gemini API key in Google AI Studio and paste it under Sign-in.",
      "Leave model blank unless you want a specific Imagen or Gemini image model.",
      "Connect draws one small grey square."],
    agent: ["Ask the owner for a Gemini API key from Google AI Studio, save it as Secret, Test, turn it on, SETUP DONE."] },
  stability_image: { group: "AI — images", channel: "ai", srcLabel: null,
    fields: [["model (core, ultra or sd3 — default core)", "model"]],
    secretLabel: "Stability AI API key",
    desc: "Stable Image from Stability AI — credits rather than a subscription, and core is inexpensive per picture.",
    howto: ["Create a key at platform.stability.ai and paste it under Sign-in.",
      "core is the cheap default; ultra costs more per image.",
      "Connect draws one small grey square."],
    agent: ["Ask the owner for a Stability AI key, save it as Secret, leave model blank for core, Test, turn it on, SETUP DONE."] },
  runway_image: { group: "AI — video", channel: "ai", srcLabel: null,
    fields: [["image model (default gen4_image)", "model"], ["video model (default gen4.5)", "video_model"]],
    secretLabel: "Runway API key",
    desc: "Runway's developer API, one key for both: Gen-4 pictures, and Gen-4.5 video clips your agents make from a sentence or a picture (runway_video) — credits bought in the Runway developer portal, apart from a Runway app plan.",
    howto: ["Create a key in the Runway developer portal (dev.runwayml.com) and paste it under Sign-in.",
      "The developer API bills its own credits - add some there before testing.",
      "Connect draws one small grey square."],
    agent: ["Ask the owner for a Runway API key from dev.runwayml.com, save it as Secret, leave model blank for gen4_image, Test, turn it on, SETUP DONE."] },
  kling: { group: "AI — video", channel: "ai", srcLabel: null,
    fields: [["model (default kling-2.6)", "model"]],
    secretLabel: "Kling API key",
    desc: "Kling's video models on its own API — your agents make a 5 or 10 second clip from a sentence, or animate a picture (kling_video), into the task's outputs.",
    howto: ["Sign in to the Kling AI developer console (kling.ai) and press + Create a new API Key. It is shown once.",
      "Paste it under Sign-in. The API bills its own resource packs - buy one there first.",
      "Connect reads your task list, which spends nothing. Then agents can make clips."],
    agent: ["Ask the owner for a Kling API key from the Kling AI developer console, save it as Secret, leave model blank for kling-2.6, Test, turn it on, SETUP DONE."] },
  openrouter_image: { group: "AI — images", channel: "ai", srcLabel: null,
    fields: [["model (default google/gemini-3-flash-image)", "model"]],
    secretLabel: "OpenRouter API key",
    desc: "One key, many image models — OpenRouter bills them all together, so you can switch model without a new account.",
    howto: ["Create a key at openrouter.ai/keys and paste it under Sign-in.",
      "Put any image-capable model slug in the model field; the default is Gemini's.",
      "Connect draws one small grey square."],
    agent: ["Ask the owner for an OpenRouter key, save it as Secret, Test, turn it on, SETUP DONE."] },
  replicate_image: { group: "AI — images", channel: "ai", srcLabel: null,
    fields: [["model (owner/name — default black-forest-labs/flux-schnell)", "model"]],
    secretLabel: "Replicate API token",
    desc: "FLUX, SDXL, Ideogram, Recraft and hundreds more behind one token — change the model field and you have changed vendor, with no new card.",
    howto: ["Create a token at replicate.com/account/api-tokens and paste it under Sign-in.",
      "Put the model in owner/name form. flux-schnell is fast and cheap; flux-dev is slower and better.",
      "Connect draws one small grey square — a Replicate run takes a few seconds longer because it queues."],
    agent: ["Ask the owner for a Replicate API token, save it as Secret, leave model blank for flux-schnell unless they name one, Test, turn it on, SETUP DONE."] },
  ...WAITING_META,          // shared inboxes, phones, forms, hiring and money that wait on you (waitingMeta.js)
};
// a chat card off the fast clock (pollFields.CHAT_CONNECTORS) gets null for its poll field: opening Mattermost, Rocket.Chat, Matrix
// or Google Chat drew "Something in this view failed to draw" (the setup sweep, 2026-10-27)
for (const m of Object.values(META)) if (m.fields) m.fields = m.fields.filter(Boolean);

const MSSQL_HOWTO = [
  "This card is the CONNECTION only - set it up once, and every SQL report inherits it.",
  "Local SQL Server: keep auth on Windows (trusted) - server + database is all the config. Named instance? Use HOST\INSTANCE, e.g. localhost\SQLEXPRESS.",
  "Driver auto-picks the newest installed 'ODBC Driver NN for SQL Server'; SQL logins go under auth.",
  "Azure SQL (name.database.windows.net): a SQL login, or Microsoft Entra - in your browser, or this computer's own Azure sign-in (az login) - with no password here. The connection is encrypted and its certificate checked. A second server or database is a second card: Add another.",
  "Build the actual reports (query + AI summary + schedule) on the REPORTS tab.",
];
const MSSQL_AGENT = [
  "Check the machine yourself first: `Get-OdbcDriver -Name '*SQL Server*'` (Windows) or `odbcinst -q -d` lists the ODBC drivers; none installed means the owner needs 'ODBC Driver 18 for SQL Server' from Microsoft - offer to install it (winget install Microsoft.msodbcsql.18) and do it if they agree.",
  "Ask for the server (HOST or HOST\\INSTANCE) and database. Probe reachability yourself (Test-NetConnection <host> -Port 1433, or the instance's port) before saving.",
  "Try Windows authentication first - auth 'windows' in ConfigJson, no Secret - because on a domain-joined machine it usually just works. Only if Test says the login failed, ask for a SQL login: auth 'sql', username in ConfigJson, the password as Secret.",
  "Save server, database, auth (and driver only to override the auto-pick) in ConfigJson, Test (POST {base}/api/connectors/{cid}/test{hdr}) - it connects for real and reports the server version - then SETUP DONE; reports are built under Reports.",
];

/* ── data-connection cards that share one field-driven detail page (mssql keeps its
   bespoke driver picker). Each is the CONNECTION only - reports live on the Reports tab. */
const DATA_META = {
  // ...PAIRED BY HIS PRESS (the owner, 2026-12-18): no user ID is typed here - his first private message to the bot is offered under Settings →
  // Phone & chats as "Use this chat". `tag`: one word on the card's face (Teams Socket Mode is Microsoft's preview)
  slack_bot: { title: "Slack assistant bot", types: [],
    fields: [["Workspace ID", "workspace_id", "T…"], ["App-level token", "app_token", "xapp-…"]],
    secretLabel: "Bot token (xoxb-…)",
    desc: "Message your Taskuary assistant in Slack. Only the private chat you choose under Settings → Phone & chats can use it. Other messages are ignored. Its replies pass through Slack.",
    howto: ["Create a dedicated Slack app at api.slack.com/apps. Enable Socket Mode and generate an app-level token with connections:write.",
      "Give the bot im:history, chat:write and commands. Create the /taskuary slash command. Subscribe to message.im under Event Subscriptions, enable Interactivity and allow direct messages on the App Home Messages tab. Install or reinstall the app.",
      "Use the T… ID in your Slack workspace URL. Enter both tokens from this same app here.",
      "Connect, then send the bot a private message. Under Settings → Phone & chats, press Use this chat beside your message. After that, /taskuary menu opens the menu. Keep Taskuary running." ] },
  teams_bot: { title: "Teams assistant bot", types: [], tag: "preview",
    fields: [["Directory (tenant) ID", "tenant_id"], ["Application (client) ID", "client_id"]],
    secretLabel: "Application client secret value",
    desc: "Talk to Taskuary in a personal Microsoft Teams chat. Only the private chat you choose under Settings → Phone & chats can use it. Requires Teams Socket Mode (preview). Its replies pass through Microsoft: if they may hold patient information, confirm your Microsoft HIPAA agreement covers this preview.",
    howto: ["Create a new bot in Teams Developer Portal using a single-tenant Entra app. Select Socket Mode for activity delivery.",
      "Add that bot to a Teams app with Personal scope and install it for yourself. Your organization may require admin approval.",
      "Copy the app registration’s tenant and client IDs and create a client secret. Use the secret value.",
      "Connect, then message the bot privately. Under Settings → Phone & chats, press Use this chat beside your message. Keep Taskuary running."] },
  database: { title: "Any database (connection string)", types: ["database"],
    fields: [["connection string", "conn_str",
      "postgresql://user:{password}@host:5432/db   ·   mysql+pymysql://…   ·   DRIVER={…};SERVER=…"]],
    secretLabel: "password for {password} (optional — write-only)",
    desc: "Postgres, MySQL, Snowflake, Oracle, anything with a connection string — URLs run through SQLAlchemy, raw ODBC strings through pyodbc.",
    howto: ["Paste the connection string: a URL (postgresql://…, mysql+pymysql://…, snowflake://…) or a raw ODBC string (DRIVER={…};SERVER=…;).",
      "Keep the password OUT of the string: write {password} where it goes and paste the real one below (stored write-only, never shown again).",
      "URL engines need their Python driver: SQLAlchemy, Postgres and MySQL ship with the desktop build, and Connect offers an Install button for anything missing. An exotic engine (Snowflake, Oracle) is still a pip install in the environment Taskuary runs in.",
      "Connect tries it for real and runs a probe (SELECT 1 — engines that need FROM DUAL can set test_query in the config).",
      "Build the actual reports (query + AI summary + schedule) on the REPORTS tab; agents with the tool role can query it too."],
    agent: ["Ask what database it is and where (engine, host, port, database name, user). Build the connection string yourself with {password} where the password goes - never the real one - and save it as conn_str in ConfigJson; ask for the password and save it as Secret.",
      "Install the Python driver yourself in the environment Taskuary runs in: `pip install taskuary[db]` plus psycopg2-binary (Postgres), pymysql (MySQL), snowflake-sqlalchemy (Snowflake) as needed; check with `pip show`. Then Test (POST {base}/api/connectors/{cid}/test{hdr}) - it runs SELECT 1; an engine that wants FROM DUAL gets test_query in ConfigJson.",
      "Say SETUP DONE and that reports are built under Reports."] },
  aws: { title: "Amazon Web Services", types: ["aws", "s3_object", "cloudwatch_logs"], discovers: true,
    fields: [["access key id", "access_key_id"], ["region(s), comma-separated (e.g. us-east-2, us-east-1)", "region"]],
    secretLabel: "secret access key (write-only; blank = server env / ~/.aws / instance role)",
    desc: "S3 objects, CloudWatch logs — or ANY service call — as scheduled reports, feeds to read and agent tools, with your IAM keys.",
    howto: ["Create an IAM user (or use an existing one) with read access to what you'll pull: AmazonS3ReadOnlyAccess, CloudWatchLogsReadOnlyAccess, etc.",
      "Enter the access key id + region and paste the secret access key (write-only). Leave everything blank to use the server's own AWS credentials (env vars, ~/.aws, an instance role).",
      "Several regions? List them comma-separated. CloudWatch log groups exist PER REGION - the same account shows a completely different set in us-east-1 and us-east-2 - so discovery sweeps each one and every object remembers where it was found. S3 is one global namespace, listed once, and each bucket is asked for its own region so reads go to the right endpoint.",
      "Nothing to install: the desktop build ships boto3, and where it is missing the card's Connect offers an Install button rather than a command to go and run.",
      "Connect calls STS (reporting which account/ARN you are) and then asks the keys what they can SEE: every S3 bucket and CloudWatch log group is listed under 'What you have access to'.",
      "Each discovered object gets its own picker: report only (the default — selectable under Reports, nothing polled), feed (new objects / matching log lines show up to read), tasks (they go through triage), or off.",
      "Reports then offers the same objects as pipelines: S3 object (read a file or list a prefix), CloudWatch logs (grep a group), and a generic AWS call (any service + operation, e.g. athena or ec2)."],
    agent: ["Look for credentials this machine already has before asking: `aws sts get-caller-identity` (if the CLI is installed), ~/.aws/credentials, AWS_* environment variables. If they exist and the owner agrees to use them, leave the key fields blank - the server uses its own credentials.",
      "Otherwise the IAM user and keys are the owner's to create (read-only policies such as AmazonS3ReadOnlyAccess, CloudWatchLogsReadOnlyAccess); ask for the access key id and region(s), save them in ConfigJson, and the secret access key as Secret.",
      "Install boto3 yourself: `pip install taskuary[aws]`. Test & discover (POST {base}/api/connectors/{cid}/test{hdr}) reports the account and lists buckets and log groups; read that back, then SETUP DONE - what each object does (report, feed, tasks) is picked on the card."] },
  intacct: { title: "Sage Intacct", types: ["intacct", "intacct_fields", "intacct_create", "intacct_update"],
    fields: [["sender id (the integration's, issued by Sage)", "sender_id"],
      ["sender password", "sender_password"],
      ["web services user id", "user_id"],
      ["company id", "company_id"],
      ["entity / location id (optional \u2014 blank = top level)", "entity_id"]],
    secretLabel: "web services user password (write-only)",
    desc: "The general ledger, AP bills, vendors, budgets and statistical accounts over the XML gateway \u2014 read as scheduled reports, and write by object once you approve it.",
    howto: ["Intacct wants a WEB SERVICES user, not your login: Company \u2192 Admin \u2192 Web Services Users \u2192 add one, give it a role that can read what you'll report on.",
      "Then Company \u2192 Setup \u2192 Security \u2192 Web Services Authorizations and add the sender id \u2014 without this every call is refused however correct the password is.",
      "Five credentials, and they authorise different things: the SENDER pair identifies the integration (Sage issues it), the USER pair is the web services user above, and the company id picks the tenant. Both passwords are stored write-only: saved, never shown again.",
      "Multi-entity? Leave the entity id blank to sit at the top level, or name one to scope every report to it.",
      "Connect logs in for real and then tries to READ \u2014 a green card that only proves the password works hides the usual failure, which is a role with permission on nothing.",
      "Build the reports on the REPORTS tab: name an object (GLENTRY, APBILL, VENDOR, GLACCOUNT\u2026), the fields you want and any filters. Nobody remembers the field ids: the source card's 'What fields does APBILL have?' asks Sage itself and lists them, custom fields included, and the same lookup is a report in its own right when you want to hear about a new one.",
      "Or just say what you want in English: at the top of Reports for a whole report, or on any source card for that one card. Either way it reads the object's real field list before writing the query.",
      "Writing is the same gateway, by object: intacct_create makes a record (an AP bill, a vendor, a journal batch) and intacct_update changes one that names itself (RECORDNO). The card ships at scope READ, so nothing an agent runs can post \u2014 it proposes, you approve on the task, and the receipt carries the key Intacct assigned."],
    agent: ["Reads are yours: run_tool with type intacct (object, fields, filters) for rows, or intacct_fields to ask Sage what an object actually HAS. Never guess a field id \u2014 a wrong one is refused by the gateway.",
      "You may NOT post to the books yourself. Propose it, and say in the session what it is for: TASKUARY-PROPOSE {\"action\": \"run_tool\", \"type\": \"intacct_create\", \"object\": \"APBILL\", \"record\": {\"VENDORID\": ..., \"WHENCREATED\": ..., \"APBILLITEMS\": [{\"ACCOUNTNO\": ..., \"AMOUNT\": ...}]}}. The owner approves it on the task and it posts then, not before. intacct_update is the same road.",
      "Read the object fields BEFORE you propose a write: a refused proposal is a wasted approval."] },
  quickbooks: { title: "QuickBooks Online", types: ["quickbooks", "quickbooks_vendors", "quickbooks_accounts", "quickbooks_bill", "quickbooks_expense"],
    fields: [["Intuit app client id (developer.intuit.com → your app → Keys & credentials)", "client_id"],
      ["Intuit app client secret", "client_secret"],
      ["environment — production, or sandbox for a test company", "env", "production"],
      ["company (realm) id — filled in by Connect", "realm_id"]],
    secretLabel: "refresh token (write-only) — Connect fills it in; it rotates on every use and is saved back each time",
    desc: "The books: bills, purchases, vendors and the chart of accounts as reports and agent tools — and the first system here an agent can POST to, on your approval: an AP bill or a paid expense.",
    connect: { label: "Connect to QuickBooks", status: (cid) => `/api/connectors/${cid}/quickbooks/status`, start: (cid) => `/api/connectors/${cid}/quickbooks/authorize`,
      text: "Opens Intuit's sign-in in a new tab. Pick the company; the token lands on this card and never reaches the browser." },
    howto: ["developer.intuit.com → Dashboard → Create an app → QuickBooks Online and Payments → scope Accounting. Keys & credentials has a Development (sandbox) and a Production tab — production keys need the app's short questionnaire; sandbox keys work the same day against Intuit's test company.",
      "On that same page add {redirect_uri} as a Redirect URI — Intuit refuses a sign-in whose redirect is not registered, character for character.",
      "Paste the client id and secret here, choose production or sandbox (each saves as you go), then Connect to QuickBooks: Intuit's sign-in opens, you pick the company, and the browser comes back to Taskuary with the token. Connect reads the company name and a vendor list.",
      "Reads (queries, vendors, accounts) run at the card's default scope. The two WRITES — a bill, a paid expense — need scope write on this card; below that an agent can only PROPOSE one, which lands on the task with the vendor, amount and account, and approving it posts it. That is the design: nothing reaches the books without a click until you say otherwise.",
      "Build the reports on the REPORTS tab: 'QuickBooks Online' with a query in QBO's SQL (SELECT * FROM Bill WHERE TxnDate >= '2026-08-01'), or the vendor / account lists as their own reports."],
    agent: ["GET {base}/api/connectors/{cid}/quickbooks/status{hdr}: has_app says whether the Intuit keys are saved; connected says whether a token is. Neither is yours to make - the owner creates the app at developer.intuit.com and presses Connect (a browser sign-in). Ask for the client id and secret, save them in ConfigJson, tell them to register {redirect_uri} as the app's Redirect URI, then ask them to press Connect on the card.",
      "Once connected, POST {base}/api/connectors/{cid}/test{hdr}. A 401 in the detail means the refresh token expired (100 days unused) - the owner presses Connect again.",
      "Never post a bill or an expense yourself: propose it (TASKUARY-PROPOSE {\"action\": \"run_tool\", \"type\": \"quickbooks_bill\", \"vendor\": ..., \"amount\": ..., \"account\": ..., \"doc_number\": ...}) and say in the session what it is for. Turn the card on, SETUP DONE."] },
  // Amazon SP-API (amazon_sp.py): a seller's own reports. READ-ONLY - the card asks Amazon to build a report and reads it,
  // and reaches no endpoint that changes a listing, a price or an order. A data card: it never puts work on the rail.
  // The same LWA login also reaches Amazon Business reconciliation (purchases + invoice numbers) when the app holds that role.
  amazon_sp: { title: "Amazon (Seller Central & Business)",
    types: ["amazon_sales_traffic", "amazon_orders", "amazon_inventory", "amazon_settlement", "amazon_report", "amazon_marketplaces", "amazon_business_transactions"],
    // which Amazon APIs these credentials reach: Test fills the dots, the owner can tick them too (amazon_sp.APIS)
    apis: [["sp", "Seller reports (SP-API)"], ["business", "Amazon Business reconciliation"]],
    fields: [["LWA client id (Develop Apps → your app → LWA credentials → View)", "client_id", "amzn1.application-oa2-client.…"],
      ["LWA client secret", "client_secret"],
      ["region — na (North America & Brazil), eu (Europe, UK, Middle East, India) or fe (Japan, Australia, Singapore)", "region", "na"],
      ["marketplace id(s), comma-separated — blank = every marketplace you sell in", "marketplace_ids", "ATVPDKIKX0DER"]],
    secretLabel: "refresh token (write-only) — the Atzr|… token Authorize shows you",
    desc: "Your Amazon seller reports as rows: sales & traffic (the Business Report), every order by order date, FBA inventory and settlements — or any report type Amazon offers — and Amazon Business purchases for reconciliation, with their invoice numbers, for reports, dashboards and agent lookups. Read-only: it asks Amazon to build a report and reads it, nothing else.",
    howto: ["Seller Central → Apps and Services → Develop Apps (sellercentral.amazon.com/sellingpartner/developerconsole). The first time, Amazon asks you to register as a developer: choose a PRIVATE developer (an app for your own business only) and tick the data roles for the reports you want — Finance and Accounting for settlements, Inventory and Order Tracking for orders, Amazon Fulfillment for FBA inventory, Selling Partner Insights / Brand Analytics for sales & traffic. You must be the account's primary user.",
      "Once approved, Add new app client: any name, API type SP API, the same roles. Nothing to publish — a self-authorized app works while it is still a draft.",
      "In the app list, LWA credentials → View: copy the Client identifier and the Client secret into this card.",
      "Then the app's Edit App ▾ → Authorize → Authorize app. Amazon shows a refresh token (it starts Atzr|) — paste it into the refresh token box. It does not expire, and Taskuary trades it for an hour-long access token as needed.",
      "Pick the region your marketplaces live in (na, eu or fe) and, if you only want some of them, their marketplace ids (ATVPDKIKX0DER is amazon.com, A2EUQ1WTGCTBG2 amazon.ca, A1F83G8C2ARO7P amazon.co.uk). Each box saves itself; then Connect: it lists the marketplaces this account sells in.",
      "Build the reports on the REPORTS tab: 'Amazon — sales & traffic', 'orders', 'FBA inventory', 'settlement', or 'Amazon — any report' with a report type name from Amazon's list (developer-docs.amazon.com/sp-api/docs/report-type-values). Dashboards take the same sources.",
      "Vendor Central works the same way: Integration → API Integration to register and authorize; vendor reports (GET_VENDOR_SALES_REPORT and friends) go through 'any report'.",
      "Buying on Amazon Business instead (or as well)? The same client id, secret and refresh token work when the app holds the Business Purchase Reconciliation role. Connect tries both APIs and fills a dot for each one that answered — a 403 from one is fine while the other works. Then build 'Amazon — Business purchases': every charge and refund in a window, matched to its invoice or credit memo number.",
      "Amazon's quotas are small — about one new report a minute — and a report takes a minute to several to build. The card waits a throttle out instead of failing, and keeps a finished report for 15 minutes so a dashboard and a report on the same window ask once."],
    agent: ["The developer registration, the app and the Authorize press are the owner's to do in their own Seller Central (Apps and Services → Develop Apps); you cannot do them. Ask for the LWA client id, client secret and refresh token, the region (na/eu/fe) and any marketplace ids. Save client_id, client_secret, region and marketplace_ids in ConfigJson and the refresh token as Secret. Never print the secret or the token back.",
      "POST {base}/api/connectors/{cid}/test{hdr}: it tries the Selling Partner API (the marketplaces this account sells in) and Amazon Business reconciliation, passes if either answered, and returns `apis` - the ones that did. 'refused the credentials' is a wrong client id/secret or a revoked token (Authorize again); a 403 on one API is a role the app does not hold. Turn the card on, SETUP DONE.",
      "Lookups are run_tool with type amazon_sales_traffic {days, granularity, by}, amazon_orders {days}, amazon_inventory, amazon_settlement {days, count}, amazon_marketplaces, or amazon_report {report_type, days | start/end, options} on the seller side, and amazon_business_transactions {days | start/end, invoices} for Amazon Business purchases; amazon_invoice_pdf {invoice, credit} fetches one invoice (credit: true for a credit memo, by its own number) as a PDF and returns its local path. All are reads. Settlement reports cannot be requested — amazon_settlement finds the ones Amazon already built.",
      "Each report call can take minutes and spends a quota of about one per minute: ask for the window you need once, not in a loop."] },
  // Stripe (stripe.py): payments, payouts, disputes and subscriptions. READ-ONLY - the card sends GETs to api.stripe.com and
  // nothing else, so it cannot refund, pay out or cancel. A data card: it never puts work on the rail (the owner, 2026-11-01).
  stripe: { title: "Stripe",
    types: ["stripe_balance", "stripe_balance_transactions", "stripe_charges", "stripe_payments", "stripe_payouts", "stripe_refunds",
      "stripe_disputes", "stripe_customers", "stripe_subscriptions", "stripe_invoices"],
    fields: [], secretLabel: "restricted API key (write-only) — rk_live_… or rk_test_…; a full sk_ key works, a read-only restricted one is safer",
    desc: "Your Stripe account as rows: the balance, balance transactions with fees and net, charges, payments, payouts, refunds, disputes, customers, subscriptions with their MRR, and invoices — for reports, dashboards and agent lookups. Read-only: it only ever reads.",
    howto: ["Stripe Dashboard → Developers → API keys → Create restricted key (stripe.com/docs/keys#create-restricted-api-secret-key). Name it Taskuary. Use a test-mode key first if you want to see it work on test data.",
      "Give it Read on: Balance, Balance transaction sources, Charges (and Refunds where Stripe lists it on its own), Customers, Disputes, PaymentIntents and Payouts under Core, and Invoices and Subscriptions under Billing — and None on everything else. If a report later says 403, the message names the resource the key still needs Read on.",
      "Create key, copy it (it starts rk_live_ or rk_test_) and paste it here. It is stored write-only: it never comes back to this page. A full secret key (sk_) is accepted too, but it can move money, so a restricted read-only key is the one to give.",
      "Connect reads the balance and says whether the key is LIVE or TEST, and the account's name when the key may read it — without that permission it still passes on the balance.",
      "Build the reports on the REPORTS tab: 'Stripe — payouts', 'disputes', 'subscriptions (MRR)', 'balance transactions' and the rest, each over a window of days. Dashboards take the same sources. Amounts arrive in money, not cents — 500 JPY stays 500."],
    agent: ["Making the key is the owner's to do in their own Stripe Dashboard (Developers → API keys → Create restricted key, Read on the resources the card lists, None elsewhere); you cannot do it. Ask for the key and save it as Secret. Never print it back.",
      "POST {base}/api/connectors/{cid}/test{hdr}: it reads the balance and names the account and LIVE or TEST mode. 'refused the key (401)' is a mistyped or rolled key; a 403 names the resource the restricted key lacks Read on. Turn the card on, SETUP DONE.",
      "Lookups are run_tool with type stripe_balance, stripe_balance_transactions {days, kind}, stripe_charges / stripe_payments {days, status, customer}, stripe_payouts {days, status}, stripe_refunds {days}, stripe_disputes {days, status}, stripe_customers {email, days}, stripe_subscriptions {status} (each row carries its MRR) or stripe_invoices {days, status, customer}. All are reads; nothing on this card can refund, pay out or cancel."] },
  // FIVE NAMED ENGINES over one executor (databases.py). "Any database (connection string)" can
  // already reach all of them - if you know the SQLAlchemy URL shape and which driver to install.
  // These fill both in, so "is Postgres supported?" is answered by a card called PostgreSQL
  // rather than by knowing that postgresql+psycopg2:// is a thing.
  postgresql: { title: "PostgreSQL", types: ["postgresql"],
    fields: [["host", "host"], ["port (default 5432)", "port"], ["database", "database"], ["user", "user"]],
    secretLabel: "password",
    desc: "Query PostgreSQL as a report or an agent tool — SELECTs only, with the password kept as the card's write-only secret.",
    howto: ["Install the driver once: pip install sqlalchemy psycopg2-binary",
      "Fill in host, database and user; the password goes under Sign-in and never into the saved config.",
      "POINT IT AT A READ-ONLY ACCOUNT. The card is scoped read and ships no write verb, but the database user is the real ceiling — it is the one that still holds if everything above it fails.",
      "Connect runs SELECT 1. Then a report or an agent tool supplies the query."] },
  mysql: { title: "MySQL / MariaDB", types: ["mysql"],
    fields: [["host", "host"], ["port (default 3306)", "port"], ["database", "database"], ["user", "user"]],
    secretLabel: "password",
    desc: "Query MySQL or MariaDB as a report or an agent tool.",
    howto: ["Install the driver once: pip install sqlalchemy pymysql",
      "Fill in host, database and user; the password is the card secret.",
      "Point it at a read-only account — the database user is the real ceiling.",
      "Connect runs SELECT 1."] },
  clickhouse: { title: "ClickHouse", types: ["clickhouse"],
    fields: [["host", "host"], ["port (default 8123)", "port"], ["database", "database"], ["user", "user"]],
    secretLabel: "password",
    desc: "Query ClickHouse over its HTTP interface — built for the analytical questions a report asks.",
    howto: ["Install the driver once: pip install sqlalchemy clickhouse-sqlalchemy",
      "Port 8123 is the HTTP interface, not the native 9000 one.",
      "Connect runs SELECT 1."] },
  // CockroachDB, Oracle and DuckDB on the same road (databases.ENGINES, the owner 2026-11-08: "all the ones that say coming soon just add them now")
  cockroachdb: { title: "CockroachDB", types: ["cockroachdb"],
    fields: [["host", "host"], ["port (default 26257)", "port"], ["database", "database"], ["user", "user"]],
    secretLabel: "password",
    desc: "Query CockroachDB as a report or an agent tool — it speaks the Postgres wire, so the Postgres driver reads it.",
    howto: ["Install the driver once: pip install sqlalchemy psycopg2-binary",
      "Fill in host, database and user; the password is the card secret. On CockroachDB Cloud, paste the whole connection string as conn_str instead.",
      "Point it at a read-only account — the database user is the real ceiling.",
      "Connect runs SELECT 1."] },
  oracle: { title: "Oracle Database", types: ["oracle"],
    fields: [["host", "host"], ["port (default 1521)", "port"], ["service name", "database"], ["user", "user"]],
    secretLabel: "password",
    desc: "Query Oracle by service name as a report or an agent tool — python-oracledb's thin mode, no Oracle client to install.",
    howto: ["Install the driver once: pip install sqlalchemy oracledb",
      "Fill in host, the SERVICE NAME (not a SID) and user; the password is the card secret.",
      "Point it at a read-only account — the database user is the real ceiling.",
      "Connect runs SELECT 1 FROM DUAL."] },
  duckdb: { title: "DuckDB", types: ["duckdb"],
    fields: [["database file (e.g. C:/data/sales.duckdb)", "path"]],
    secretLabel: null,
    desc: "Query a DuckDB file on this computer — and the CSV and Parquet files a query names — opened read-only.",
    howto: ["Install the driver once: pip install duckdb duckdb-engine",
      "Give the path of the .duckdb file. It is opened read-only, so nothing a query says can change it.",
      "Connect runs SELECT 1."] },
  obsidian: { title: "Obsidian", types: ["obsidian_read"], noSecret: true,
    fields: [["vault folder (the folder your notes and its .obsidian folder are in)", "vault"]],
    desc: "Your Obsidian vault read where it lies on this computer: the latest notes, the ones a word is in, or one note - as a report or an agent tool. Reads only.",
    howto: ["Give the vault's folder - Obsidian shows it under Manage vaults. No key, no plugin: the notes are plain Markdown files.",
      "Connect counts the notes. The app's own .obsidian folder and the .trash are never read, and nothing outside the vault is.",
      "A report or an agent asks obsidian_read with {\"search\": \"budget\"}, {\"note\": \"Projects/Q3.md\"} or nothing for the latest. To search by meaning, add the same folder to the Knowledge base card."] },
  dynamodb: { title: "Amazon DynamoDB", types: ["dynamodb"],
    fields: [["access key id", "access_key_id"], ["region (e.g. us-east-1)", "region"]],
    secretLabel: "secret access key (write-only; blank = server env / ~/.aws / instance role)",
    desc: "List tables, scan their first rows or read one item by key, as a report or an agent tool. Reads only.",
    howto: ["Give an IAM user AmazonDynamoDBReadOnlyAccess - that is the ceiling; the card ships no write.",
      "Enter the access key id and region, and paste the secret access key (write-only). boto3 is the driver: pip install boto3.",
      "Connect lists your tables."] },
  mongodb: { title: "MongoDB", types: ["mongodb"],
    fields: [["connection string (mongodb+srv://ro-user:{password}@cluster0.example.net/sales)", "conn_str"], ["database (blank = the one in the string)", "database"]],
    secretLabel: "password for {password} (write-only)",
    desc: "Find, count and aggregate documents as a report or an agent tool. Reads only: a pipeline with $out or $merge is refused before it is sent.",
    howto: ["Install the driver once: pip install taskuary[mongodb] (or press Install when Connect asks for it).",
      "Make a database user with the read role only, and paste its connection string - {password} stands for the password below.",
      "Connect lists the collections. A report or an agent gives {collection, filter} to find, or {collection, pipeline} to aggregate."] },
  redis: { title: "Redis", types: ["redis"],
    fields: [["host", "host"], ["port (default 6379)", "port"], ["database number (default 0)", "db"], ["user (Redis 6 ACL; blank = default)", "user"],
             ["TLS (yes for most cloud Redis)", "tls"], ["or a full redis:// / rediss:// URL", "url"]],
    secretLabel: "password (write-only)",
    desc: "Read keys, hashes, lists, sets and streams as a report or an agent tool - one command from a closed list of reads (GET, HGETALL, LRANGE, SCAN, INFO...). Nothing that writes is ever sent.",
    howto: ["Install the driver once: pip install taskuary[redis] (or press Install when Connect asks for it).",
      "Best: an ACL user limited to read commands (+@read). Give its host and port, and paste its password.",
      "Connect counts the keys (DBSIZE). A report or an agent sends {command: \"HGETALL\", args: [\"order:1\"]}; KEYS is refused - use SCAN."] },
  neo4j: { title: "Neo4j", types: ["neo4j"],
    fields: [["URI (neo4j+s://xxxx.databases.neo4j.io, or neo4j://host:7687)", "uri"], ["user (default neo4j)", "user"], ["database (blank = the default)", "database"]],
    secretLabel: "password (write-only)",
    desc: "Cypher queries as a report or an agent tool, each in a read transaction the server itself refuses to write in.",
    howto: ["Install the driver once: pip install taskuary[neo4j] (or press Install when Connect asks for it).",
      "Give the URI and a user - one with the reader role is best - and paste its password.",
      "Connect runs RETURN 1. A report or an agent gives {cypher, params}."] },
  snowflake: { title: "Snowflake", types: ["snowflake"],
    fields: [["account identifier (e.g. xy12345.eu-west-1)", "account"], ["database", "database"],
             ["schema", "schema"], ["warehouse", "warehouse"], ["role", "role"], ["user", "user"]],
    secretLabel: "password",
    desc: "Query Snowflake by account identifier, with the warehouse and role a query needs to run at all.",
    howto: ["Install the driver once: pip install sqlalchemy snowflake-sqlalchemy",
      "The ACCOUNT IDENTIFIER goes where a host would — it is not a URL. Find it under Admin → Accounts.",
      "A warehouse is usually required or the query has nothing to run on; a role decides what it can see.",
      "Connect runs SELECT 1."] },
  bigquery: { title: "Google BigQuery", types: ["bigquery"],
    fields: [["project", "project"], ["dataset (optional)", "dataset"]],
    secretLabel: null,
    desc: "Query BigQuery by project and dataset, using the Google credentials already on this machine — there is no password to paste.",
    howto: ["Install the driver once: pip install sqlalchemy sqlalchemy-bigquery",
      "Authenticate the machine, not the card: gcloud auth application-default login, or set GOOGLE_APPLICATION_CREDENTIALS to a service-account key file.",
      "Give the project; a dataset is optional and lets a query name tables without qualifying them.",
      "Connect runs SELECT 1."] },
  /* Social. Nothing here lands on the Timeline: a public timeline is not an inbox, so these are
     report sources and tools. All three ship at authority READ, so a post an agent drafts is a
     proposal you approve on the task - a post cannot be recalled, and that is the whole reason. */
  bluesky: { title: "Bluesky", types: ["bluesky_me", "bluesky_timeline", "bluesky_post"],
    fields: [["your handle — e.g. alex.bsky.social", "handle"],
      ["service (blank = bsky.social)", "base_url", "https://bsky.social"]],
    secretLabel: "app password (write-only) — never your account password",
    desc: "Read your Bluesky feed and publish to it. An app password is the whole setup — no app to register, no review, nobody to be approved by.",
    howto: ["In the Bluesky app: Settings → Privacy and security → App passwords → Add. It shows a password once.",
      "Paste it under Sign-in (write-only) and put your handle above it. Use an APP password — your login password is refused by design.",
      "Connect signs in for real and answers with your handle and follower count.",
      "On the REPORTS tab: your home feed, or one account's posts by handle. Good for watching what a competitor or a customer is saying.",
      "Posts are capped at 300 characters, and a drafted one waits for your approval on the task."],
    agent: ["Ask the owner for their handle and an app password (Bluesky → Settings → Privacy and security → App passwords). Save the handle as handle and the password as Secret. Never ask for their account password.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}) — it answers with the handle.",
      "You may NOT post. Draft it and propose it: TASKUARY-PROPOSE {\"action\": \"run_tool\", \"type\": \"bluesky_post\", \"text\": \"<the post, 300 chars or fewer>\"}. Show the full text — it goes out under their name and cannot be recalled.",
      "SETUP DONE."] },
  mastodon: { title: "Mastodon", types: ["mastodon_me", "mastodon_timeline", "mastodon_post"],
    fields: [["your instance — e.g. https://mastodon.social", "base_url", "https://mastodon.social"],
      ["character cap if your instance raised it (blank = 500)", "max_chars"]],
    secretLabel: "access token (write-only)",
    desc: "Your Mastodon timeline as a report source, and posts back to it. Works with any instance, including one you run yourself.",
    howto: ["On YOUR instance: Preferences → Development → New application. Tick read and write scopes and Submit.",
      "Open the application and copy 'Your access token'. Paste it under Sign-in (write-only).",
      "Set the instance URL above — every Mastodon server is its own API, so there is no default that is right for everyone.",
      "Connect verifies the token and answers with your handle and which instance it lives on.",
      "On the REPORTS tab: home, public or local timeline. The HTML is stripped, so a summary reads words rather than markup.",
      "Posts default to public and 500 characters; raise the cap here if your instance did."],
    agent: ["Ask the owner for their instance URL and an access token (their instance → Preferences → Development → New application, read and write scopes). Save the URL as base_url and the token as Secret.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}) — it answers with the handle and instance.",
      "You may NOT post. Draft it and propose it: TASKUARY-PROPOSE {\"action\": \"run_tool\", \"type\": \"mastodon_post\", \"text\": \"<the post>\", \"visibility\": \"public\"}. Show the full text — it goes out under their name.",
      "SETUP DONE."] },
  linkedin: { title: "LinkedIn", types: ["linkedin_me", "linkedin_post"],
    // IN PLAIN WORDS, each saying where it comes from (the owner, 2026-10-21: "LinkedIn is not working") - the two keys are the
    // app's, the token is what Sign in brings back, and nothing here asks for a token as if one had to be fetched by hand
    fields: [["Client ID", "client_id", "", "linkedin.com/developers/apps → your app → Auth tab → Client ID"],
      ["Client Secret", "client_secret", "", "The same Auth tab → Primary Client Secret. Paste both - each saves itself - then Sign in with LinkedIn above."],
      ["API version (optional)", "version", "", "Leave blank - 202609 is used. LinkedIn dates its API by month."]],
    secretLabel: "Access token — Sign in with LinkedIn fills it in",
    secretHelp: "Nothing to paste here: Sign in with LinkedIn brings the token back on its own. A token from the developer portal's OAuth token generator works too. Write-only - never shown again.",
    connect: { label: "Sign in with LinkedIn", status: (cid) => `/api/connectors/${cid}/linkedin/status`,
      start: (cid) => `/api/connectors/${cid}/linkedin/authorize`,
      text: "Opens LinkedIn's consent screen in a new tab. The token returns directly to Taskuary." },
    desc: "Publish to your own LinkedIn feed. A post an agent writes never goes by itself: it waits on the task for your Post.",
    // ...walked as a first-timer reads it, in the order he does it (the owner, 2026-12-01: "the instruction for linkedin guide are terrible"):
    // where to go, what each LinkedIn page asks, and the redirect URL itself, never "the one shown here"
    howto: ["Open linkedin.com/developers/apps and press Create app. LinkedIn asks for an app name, the LinkedIn Page the app belongs to, a logo, and to accept its terms. The Page must be one you are an admin of — that is LinkedIn's rule, not ours. No Page of your own? Create a free one first (on LinkedIn: For Business → Create a Company Page), then come back.",
      "If LinkedIn says the app still needs the Page to verify it, the app's Settings tab has the link: open it as the Page's admin and approve.",
      "On the app's Products tab, request BOTH 'Share on LinkedIn' (which lets it post) and 'Sign In with LinkedIn using OpenID Connect' (which lets it read who you are). Both are self-serve and granted at once. With only the first, the sign-in is refused with “Scope openid is not authorized for your application”.",
      "Do NOT request Community Management. That one needs a registered legal entity and a narrated screencast, and a rejection is terminal for the app — you would have to make a new one.",
      "On the app's Auth tab, under OAuth 2.0 settings, add {redirect_uri} to Authorized redirect URLs for your app and press Update. LinkedIn refuses a sign-in whose redirect it does not list, character for character.",
      "From the same Auth tab, copy the Client ID and the Primary Client Secret into the two boxes under Sign-in - each saves itself.",
      "Press Sign in with LinkedIn there. LinkedIn's consent page opens in a new tab: press Allow, and the token comes back on its own — nothing to copy.",
      "Tokens last 60 days and the card says how many are left. When one runs out, Reconnect is the whole of it.",
      "Your author id is never typed in: it is read from the token when a post goes out."],
    agent: ["The LinkedIn app is the owner's to create (linkedin.com/developers/apps, associated with a Page they admin, with the 'Share on LinkedIn' and 'Sign In with LinkedIn using OpenID Connect' products, and {redirect_uri} under Authorized redirect URLs on its Auth tab). Ask them to paste the client id and secret and press Sign in with LinkedIn — do NOT ask for a token, and never print one.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}) — it answers with the member's name.",
      "You may NOT publish. Draft the post and propose it: TASKUARY-PROPOSE {\"action\": \"run_tool\", \"type\": \"linkedin_post\", \"text\": \"<the post>\"}. Show the full text — the owner is approving something that goes out under their own name.",
      "SETUP DONE."] },
  // AGENT TOOLS (agentmarket.py): thousands of paid endpoints behind one key - one road for every provider, the type the prefix of its three
  // tools (_search, _inspect: reads; _call: a write, his card unless its catalogue priced it at 0). The tools describe themselves.
  treg: { title: "treg (agent tools)", types: ["treg_search", "treg_inspect", "treg_call"],
    fields: [["each task may spend, in USD, without asking (blank: every paid call asks)", "task_budget"], ["max cost per call in USD (default 0.25)", "max_cost"]],
    secretLabel: "treg token — from treg.to after sign-in",
    desc: "Thousands of endpoints across ~150 providers behind one key — enrichment, search, social, market data — billed per call at cost with no subscription. Agents search and inspect the catalogue free. Set what each task may spend, and paid lookups run within it.",
    howto: ["Sign in at treg.to (GitHub or an emailed code) and create a token. New verified accounts get $1.00 of credit; there is no subscription and no seat.",
      "Paste the token under Sign-in. Connect reads your treg balance with it.",
      "Searching and inspecting are free. A paid lookup waits for your press until you set what each task may spend; then lookups run until the task has spent it. Anything that posts, sends, deletes or orders always waits for your press, at any price.",
      "max cost is the only ceiling on a call — treg applies none of its own to a direct call. 0.25 is generous for ordinary work and still refuses the video-generation tail.",
      "Your own credential always wins: if you connect a provider you already pay for at treg.to, treg uses it and never meters it."] },
  monid: { title: "Monid (agent tools)", types: ["monid_search", "monid_inspect", "monid_call"],
    fields: [],
    secretLabel: "Monid API key — monid_live_… from monid.ai",
    desc: "A pay-per-call marketplace of data endpoints — Apify scrapers, Reddit, LinkedIn, X, Google Maps, people data — behind one key. Agents search and inspect it free; a paid run waits for your press.",
    howto: ["Sign in at monid.ai, add funds to the wallet, and create an API key (it starts monid_live_).",
      "Paste the key under Sign-in. Connect reads the wallet balance and runs one free search.",
      "Searching and inspecting are free and change nothing, so agents do them unattended. A run spends from the wallet, so each one waits on its task for your press. An endpoint Monid prices at 0 spends nothing and runs.",
      "A Reader report source can fetch pages through Monid too: choose Monid (pay per call) on it, and it uses this card's key."] },
  /* Market data. Eight cards whose REPORT types the Reports tab has offered all along - "Twelve
     Data - quotes", "Finnhub - earnings" - while the cards themselves existed only in the backend.
     A report could be built and never run, because the API key lives on a card there was no way to
     open (2026-09-22). They are all one REST call with a key, and every one has a free tier.
     Which to pick is a question of what you are watching, so each card's first line says. */
  twelvedata: { title: "Twelve Data", types: ["td_quotes", "td_indicator"],
    fields: [], secretLabel: "API key (write-only)",
    desc: "Quotes and technical indicators across stocks, FX and crypto from one key \u2014 the widest asset coverage of the eight, and the only one here that computes indicators for you.",
    howto: ["Sign up at twelvedata.com \u2014 the free plan is 800 calls a day and takes no card.",
      "API Keys under your dashboard. Paste it here (write-only); Connect fetches a real AAPL quote.",
      "On the REPORTS tab: quotes for a symbol list, or an indicator (RSI, MACD, SMA\u2026) with its period.",
      "The indicator is computed at their end, so a report can watch a crossing without holding history here."] },
  alphavantage: { title: "Alpha Vantage", types: ["av_quotes"],
    fields: [], secretLabel: "API key (write-only)",
    desc: "The long-standing free quote API. Slow limits (25 calls a day) but no card and no expiry \u2014 the one to try first if you just want a daily number.",
    howto: ["Claim a free key at alphavantage.co/support/#api-key \u2014 it is issued instantly from a form.",
      "Paste it here (write-only). Connect fetches a real IBM quote.",
      "On the REPORTS tab: a symbol list. Keep the schedule daily; 25 calls a day goes quickly on an hourly one.",
      "For anything faster, Twelve Data or Finnhub free tiers are far larger."] },
  finnhub: { title: "Finnhub", types: ["finnhub_quotes", "finnhub_news", "finnhub_earnings", "finnhub_insiders"],
    fields: [], secretLabel: "API key (write-only)",
    desc: "Quotes plus the things around them \u2014 company news, earnings dates and insider transactions. The most useful free tier here if you are watching companies rather than prices.",
    howto: ["Sign up at finnhub.io \u2014 the free tier is 60 calls a minute and needs no card.",
      "Dashboard \u2192 API Key. Paste it here (write-only); Connect fetches a real quote.",
      "On the REPORTS tab: quotes, company news, upcoming earnings, or insider transactions per symbol.",
      "Insider transactions and earnings are the ones worth a schedule \u2014 they change rarely and matter when they do."] },
  polygon: { title: "Polygon.io", types: ["polygon_bars", "polygon_snapshot"],
    fields: [], secretLabel: "API key (write-only)",
    desc: "Bars and full-market snapshots with real depth of history. The free tier is end-of-day only, which is the right shape for a report anyway.",
    howto: ["Sign up at polygon.io \u2014 the free tier is 5 calls a minute, end-of-day data, no card.",
      "Dashboard \u2192 API Keys. Paste it here (write-only); Connect fetches a real snapshot.",
      "On the REPORTS tab: a snapshot for one symbol, or bars over a range with your own interval.",
      "Intraday needs a paid plan; a daily bar does not, and a scheduled report is daily by nature."] },
  tiingo: { title: "Tiingo", types: ["tiingo_history", "tiingo_news"],
    fields: [], secretLabel: "API token (write-only)",
    desc: "Clean end-of-day price history and a curated news feed. The history goes back decades and is adjusted properly, which most free tiers do not do.",
    howto: ["Sign up at tiingo.com \u2014 the free tier covers 500 symbols a month with no card.",
      "API \u2192 Token. Paste it here (write-only); Connect fetches real price history.",
      "On the REPORTS tab: price history over a date range, or news filtered to your symbols.",
      "Adjusted closes are the point of this one \u2014 a split in the window will not put a false crash in your chart."] },
  marketstack: { title: "Marketstack", types: ["marketstack_eod"],
    fields: [], secretLabel: "API access key (write-only)",
    desc: "End-of-day bars for stocks on 70+ exchanges on one access key.",
    howto: ["Sign up at marketstack.com \u2014 it has a free plan.",
      "Dashboard \u2192 Your API access key. Paste it here (write-only); Connect fetches the latest bar for AAPL.",
      "On the REPORTS tab: end-of-day bars for your symbols, from a date or just the latest day."] },
  eodhd: { title: "EOD Historical Data", types: ["eodhd_eod"],
    fields: [], secretLabel: "API token (write-only)",
    desc: "End-of-day bars with adjusted closes across global exchanges - name a symbol with its exchange, AAPL.US or VOD.LSE.",
    howto: ["Sign up at eodhd.com \u2014 it has a free plan.",
      "Settings \u2192 API token. Paste it here (write-only); Connect fetches a real AAPL.US bar.",
      "On the REPORTS tab: end-of-day bars for one symbol over a date range. A bare ticker is read as a US one."] },
  fmp: { title: "Financial Modeling Prep", types: ["fmp_fundamentals", "fmp_ratios"],
    fields: [], secretLabel: "API key (write-only)",
    desc: "Fundamentals and ratios \u2014 the balance-sheet side rather than the price side. The card to use when the question is whether a company is sound, not what it traded at.",
    howto: ["Sign up at financialmodelingprep.com \u2014 the free tier is 250 calls a day, no card.",
      "Dashboard \u2192 API Keys. Paste it here (write-only); Connect fetches real fundamentals.",
      "On the REPORTS tab: fundamentals or ratios per symbol, with how many periods back.",
      "These move quarterly, so a weekly schedule is plenty and keeps you inside the free tier."] },
  alpaca: { title: "Alpaca (market data)", types: ["alpaca_quotes", "alpaca_bars"],
    fields: [["API key id (APCA-API-KEY-ID)", "key_id"]],
    secretLabel: "API secret key (write-only)",
    desc: "Quotes and bars from a broker's own feed. READ ONLY here \u2014 this card has no order executor at all, whatever a prompt asks for.",
    howto: ["Create a free account at alpaca.markets. Paper trading is enough; no funding is needed for data.",
      "Generate an API key pair. The KEY ID goes in the field above, the SECRET goes under Sign-in (write-only) \u2014 both are required.",
      "Connect fetches a real quote. The free feed is IEX; SIP needs a subscription and is not the default.",
      "On the REPORTS tab: quotes for a symbol list, or bars over a range.",
      "There is no trading verb on this card. Placing orders is the separate Robinhood card, and that one proposes rather than acts."] },
  fred: { title: "FRED (macro series)", types: ["fred_series"],
    fields: [], secretLabel: null,
    desc: "US macroeconomic series \u2014 rates, inflation, employment \u2014 with NO account and no key at all. The one card here a fresh install can use immediately.",
    howto: ["Nothing to set up. There is no key: the series endpoint answers unauthenticated.",
      "Connect fetches the 10-year Treasury yield for real.",
      "On the REPORTS tab: a series id and a date range. DGS10 is the 10-year, CPIAUCSL is CPI, UNRATE is unemployment.",
      "Series ids are searchable at fred.stlouisfed.org \u2014 the id is in the page URL.",
      "A missing observation (a market holiday) comes back empty rather than as a zero that would dent a chart."] },
  robinhood: { title: "Robinhood (agentic trading)", types: ["robinhood_tools", "robinhood_read", "robinhood_order"],
    fields: [["MCP url — blank uses Robinhood's own (https://agent.robinhood.com/mcp/trading)", "url"]],
    secretLabel: "agent token (write-only) — issued by Robinhood's MCP sign-in",
    desc: "Robinhood's official agentic-trading MCP: portfolio, positions, balances, orders and transactions as reports and agent tools — and placing a trade, on your approval only.",
    howto: ["Open a Robinhood AGENTIC account in the app and fund it separately. Orders can only ever reach that account, never your main one — that boundary is Robinhood's, and it is the reason this is safe to connect at all.",
      "Connect an agent at robinhood.com/agentic-trading and paste the token it issues under Sign-in. Leave the url blank unless Robinhood gives you a different one.",
      "Connect lists the tools YOUR account exposes. Robinhood publishes no manifest, so this is how you learn the names — the names it prints are what you put in a report's \"tool\".",
      "Reads: 'robinhood_read' with a tool and its args. It refuses any tool Robinhood has not marked read-only, so it cannot be talked into placing an order.",
      "An agent never places an order itself - it proposes the trade and you approve it on the task. Robinhood's own warning is worth repeating: AI agents can make errors, misinterpret instructions, and act on incomplete or outdated information."],
    agent: ["Run robinhood_tools FIRST - the tool names are not documented anywhere and differ by account; never guess one.",
      "Reads are yours: run_tool with type robinhood_read, a \"tool\" from that manifest and its \"args\". A tool the server has not marked read-only is refused, by design - do not try to route around it.",
      "You may NOT place a trade. Propose it and say what the analysis was: TASKUARY-PROPOSE {\"action\": \"run_tool\", \"type\": \"robinhood_order\", \"tool\": \"<from the manifest>\", \"args\": {...}}. The owner approves it on the task and it executes then, not before.",
      "Quote the numbers you based it on in the proposal - a trade the owner cannot check is a trade they should refuse."] },
  zoho_invoice: { title: "Zoho Invoice", types: ["zoho_monthly_invoices"],
    fields: [["Zoho API client id (api-console.zoho.com)", "client_id"],
      ["Zoho API client secret", "client_secret"],
      ["accounts URL — change only for a non-US Zoho data center", "accounts_url", "https://accounts.zoho.com"],
      ["organization id — filled in by Connect", "organization_id"]],
    secretLabel: "refresh token (write-only) — Connect fills it in",
    desc: "Monthly billing as a controlled workflow: copy prior invoices, enter this month's amounts, create Zoho drafts, then approve each outgoing email on the task.",
    connect: { label: "Connect to Zoho Invoice", status: (cid) => `/api/connectors/${cid}/zoho/status`, start: (cid) => `/api/connectors/${cid}/zoho/authorize`,
      text: "Opens Zoho sign-in in a new tab. The refresh token returns directly to Taskuary." },
    howto: ["At api-console.zoho.com create a Server-based application, with {redirect_uri} as its Authorized Redirect URI, character for character.",
      "Paste the client id and secret - each saves itself - then Connect. For a non-US account use its accounts host, such as accounts.zoho.eu.",
      "Connect reads the organization and active customers. Then open Reports and create a Monthly Zoho invoices routine; its schedule opens a batch but never sends it.",
      "Confirm amounts, Prepare drafts, and approve customer emails on the task. The customer/month reference prevents duplicate invoices on retries."],
    agent: ["The owner connects Zoho in the browser. Do not ask for or print refresh tokens.",
      "Invoice sends are owner-gated Review actions. Never bypass Review or create a second invoice for the same routine/customer/period."] },
  teller: { title: "Bank & card feed (Teller)", types: ["teller_accounts", "teller_transactions", "teller_balances", "teller_spend"],
    fields: [["Teller application id (teller.io → your application)", "application_id"],
      ["environment — sandbox, development (free, real banks, 100 logins) or production", "environment", "sandbox"],
      ["client certificate path (.pem) — development and production only", "cert_path", "C:/taskuary/teller/certificate.pem"],
      ["private key path (.pem) — development and production only", "key_path", "C:/taskuary/teller/private_key.pem"]],
    secretLabel: "access token (write-only) — Connect a bank fills it in",
    desc: "What left the bank and the cards, as rows: every account under one bank login, its transactions newest first, its balances. Read-only by construction — a feed cannot move money. Schedule the transactions with 'can become work' and each new one is sorted like a message.",
    connect: { widget: "teller", label: "Connect a bank", status: (cid) => `/api/connectors/${cid}/teller/status`, enroll: (cid) => `/api/connectors/${cid}/teller/enroll`,
      text: "Opens the bank's own sign-in (Teller Connect). The token for that login lands on this card; the browser never keeps it." },
    howto: ["teller.io → sign up → create an application. The dashboard hands you an application id and, for development and production, a certificate.pem and private_key.pem — save both somewhere on this machine and put their paths on the card. Sandbox needs no certificate and accepts any login at its fake banks, which is how to try the loop first.",
      "Paste the application id and pick the environment - each saves itself - then Connect a bank: the bank's sign-in opens in a modal, you sign in, and the access token for that login lands on this card. One card is one bank login - Add another for a second bank.",
      "Connect lists the accounts under the login. Build the reports on the REPORTS tab: 'Bank & card — transactions' for one account (its last four digits) or all of them, so many days back; switch on 'can become work (triage decides)' and every new transaction arrives as a message - the front door of the card-to-books skill (docs/beyond-code.md).",
      "The development environment is free up to 100 bank logins; production is the same code with production keys and Teller's pricing.",
      "Spend as a number, not a list: the 'teller_spend' report totals what left each card over a window (days 0 = today) and adds a TOTAL row. Its headline starts with the total on purpose — an alert of 'more than 500' on this report therefore compares DOLLARS, not the number of rows, which is how you get 'tell me if I spend over 500 today'. Cents are ignored by that comparison."],
    agent: ["GET {base}/api/connectors/{cid}/teller/status{hdr}: has_app says whether the application id is saved, connected whether a token is. Neither is yours to make - the owner signs up at teller.io and signs in at their bank through Connect a bank on the card. Ask for the application id and the certificate paths, save them in ConfigJson, then ask them to press Connect a bank.",
      "Once connected, POST {base}/api/connectors/{cid}/test{hdr}. A 403 means the certificate does not match the application or the token belongs to another environment. Turn the card on, SETUP DONE.",
      "Do not add up transactions yourself to answer 'how much did we spend' - run_tool with type teller_spend does it, per account and in total, and its numbers are the ones the owner's alerts are set against."] },
  simplefin: { title: "Bank & card feed (SimpleFIN)", types: ["simplefin_accounts", "simplefin_transactions", "simplefin_balances", "simplefin_spend"],
    fields: [["what to call this connection on the card (optional)", "institution", "our bank"]],
    secretLabel: "access URL (write-only) \u2014 Connect with a setup token fills it in",
    desc: "The same bank and card feed as the Teller card, from the bridge anyone can sign up to: every account one SimpleFIN token carries, its transactions newest first, its balances, and a spend rollup. Read-only by construction \u2014 the SimpleFIN protocol has no write verbs at all. The feed refreshes about once a day, so a balance says the date it is as of.",
    connect: { widget: "token", label: "Connect with a setup token", status: (cid) => `/api/connectors/${cid}/simplefin/status`, claim: (cid) => `/api/connectors/${cid}/simplefin/claim`,
      text: "Paste the setup token from your SimpleFIN account. Taskuary trades it for an access URL, once \u2014 the token cannot be reused." },
    howto: ["bridge.simplefin.org \u2192 create an account (it is $1.50/month or $15/year, billed to you, and it is the only cost here) \u2192 link your banks under Financial Institutions. There is no application to register, no approval to wait for and no client certificate.",
      "On your SimpleFIN account, My Accounts \u2192 Apps \u2192 Get a setup token. Paste it here and press Connect with a setup token. It is spent by that press: a re-connect needs a fresh one.",
      "Connect lists the accounts the token carries. One token can carry SEVERAL banks, so unlike the Teller card this is usually one card for everything \u2014 pick an account per report by a word of its name.",
      "Build the reports on the REPORTS tab: 'Bank & card \u2014 transactions (SimpleFIN)' for one account or all of them, so many days back; switch on 'can become work (triage decides)' and every new transaction arrives as a message \u2014 the front door of the card-to-books skill (docs/beyond-code.md).",
      "Spend as a number, not a list: the 'simplefin_spend' report totals what left each account over a window (days 0 = today) and adds a TOTAL row. Its headline starts with the total on purpose \u2014 an alert of 'more than 500' on this report therefore compares DOLLARS, not the number of rows. Cents are ignored by that comparison.",
      "Two limits worth knowing before you schedule anything: the bridge refreshes about once a day (so 'today' means as of the last sync), and it allows 24 reads a day \u2014 this card caches one response behind all four reports and refuses past 20 rather than letting your token be disabled."],
    agent: ["GET {base}/api/connectors/{cid}/simplefin/status{hdr}: connected says whether the access URL is on the card. The setup token is NOT yours to make or to ask for casually \u2014 the owner gets it from their own SimpleFIN account and pastes it into the card. Nothing else needs saving first.",
      "Once connected, POST {base}/api/connectors/{cid}/test{hdr}. A 403 means the access URL is stale (a fresh setup token fixes it); a 402 means their bridge subscription lapsed. Turn the card on, SETUP DONE.",
      "Do not add up transactions yourself to answer 'how much did we spend' \u2014 run_tool with type simplefin_spend does it, per account and in total, and its numbers are the ones the owner's alerts are set against.",
      "Read-only, and not merely by policy: there is no write endpoint in the protocol to reach for."] },
  yahoo: { title: "Yahoo Finance (best-effort)", types: ["yahoo_quotes", "yahoo_history"], fields: [], noSecret: true,
    desc: "Yahoo retired its official market-data API in 2017. This card reads an undocumented endpoint (v8/finance/chart) that happens to still work with no login — it may change or break without notice, so treat it as best-effort, not a supported integration.",
    howto: ["No key, no sign-up: nothing to paste. Connect calls the same endpoint Yahoo Finance's own charts use, for AAPL by default.",
      "Build the reports on the REPORTS tab: 'yahoo_quotes' for a watchlist (symbols, comma separated) — last price, day change % and range per symbol; 'yahoo_history' for one symbol's bars over a range and interval.",
      "Because this is not a supported API, a broken report here likely means Yahoo changed the page, not a config mistake here - check whether other tools that watch Yahoo are also failing before assuming this card needs fixing."],
    agent: ["Nothing to configure and nothing to ask the owner for - Test yourself (POST {base}/api/connectors/{cid}/test{hdr}) and turn it on if it succeeds.",
      "If Yahoo starts failing here, say so plainly rather than retrying: this card reads an endpoint Yahoo never documented, and it can go away with no warning."] },
  coingecko: { title: "Crypto prices (CoinGecko)", types: ["coingecko_prices"], fields: [],
    secretLabel: "demo API key (optional, write-only) — raises the free rate limit",
    desc: "Spot price and 24-hour change for any coin CoinGecko lists, keyed by its own id (bitcoin, ethereum, …) rather than its ticker.",
    howto: ["No key needed at a low request rate. For more headroom, coingecko.com → sign up → a free Demo API key, paste it here (write-only).",
      "Connect fetches bitcoin's price in USD.",
      "Build the report on the REPORTS tab: ids (CoinGecko's own ids - 'bitcoin,ethereum', not 'BTC,ETH') and the currency to price in (vs)."],
    agent: ["CoinGecko ids are not tickers - bitcoin, not BTC. api.coingecko.com/api/v3/coins/list gives the full mapping if the owner is unsure.",
      "A demo key is optional; ask for one only if the owner is hitting the free rate limit."] },
  alchemy: { title: "Alchemy", types: ["alchemy_prices", "alchemy_wallet"], fields: [],
    secretLabel: "Alchemy API key (write-only)",
    desc: "Read-only onchain finance data: current USD token prices by symbol and wallet token balances with prices across selected networks.",
    howto: ["Create an API key at dashboard.alchemy.com and paste it here. Connect checks one ETH price with your saved key.",
      "On REPORTS choose 'Alchemy - token prices' and set symbols such as ETH,BTC (up to 25), or choose 'Alchemy - wallet holdings' and set address plus networks such as eth-mainnet,base-mainnet.",
      "Wallet holdings include native and ERC-20 tokens. A partial network failure fails the report so an incomplete portfolio is never shown as complete."],
    agent: ["The card holds only an API key. Put the public wallet address and Alchemy network identifiers on each report.",
      "These tools read balances and prices; they cannot sign or submit transactions."] },
  frankfurter: { title: "FX rates (Frankfurter)", types: ["fx_rates"], fields: [], noSecret: true,
    desc: "Reference exchange rates from the European Central Bank, served through the free Frankfurter API — no key, no account.",
    howto: ["Nothing to configure. Connect fetches the latest USD rates.",
      "Build the report on the REPORTS tab: a base currency and, optionally, which currencies to include (symbols) - blank returns every currency the ECB publishes."],
    agent: ["Nothing to ask the owner for. Test yourself and turn it on."] },
  sec_edgar: { title: "SEC filings (EDGAR)", types: ["edgar_filings", "edgar_facts"], fields: [], noSecret: true,
    desc: "US public-company filings and the XBRL facts inside them, straight from SEC EDGAR — no key, though SEC asks every caller to identify itself, which this card does for you.",
    howto: ["Nothing to configure. Connect looks up Apple's filings (CIK 320193).",
      "Build the reports on the REPORTS tab: 'edgar_filings' for a company's recent filings by CIK (find one at sec.gov/cgi-bin/browse-edgar), optionally filtered to certain forms (8-K,10-Q); 'edgar_facts' for one reported XBRL number over time (a tag like Revenues) as the company itself filed it.",
      "Schedule 'edgar_filings' with 'can become work' and a new 8-K is sorted like a message."],
    agent: ["A CIK is a number, not a ticker - sec.gov/cgi-bin/browse-edgar looks one up by company name. Nothing else to ask the owner for."] },
  screen: { title: "Strategy screen", types: ["markets_screen"], fields: [], noSecret: true,
    desc: "Not a data source of its own: a screen BORROWS another card's connection to filter its rows down to the ones that match a condition. Its connector_id — set on the 'markets_screen' report, not here — names the provider card to read through; this card holds no credentials of its own.",
    howto: ["Nothing to save on this card. Build the actual screen on the REPORTS tab as a 'markets_screen' report: provider (today, 'yahoo_quotes' or 'coingecko_prices'), the connector_id of THAT provider's own card (its id on this Connections page), symbols/ids, and conditions - each [field, operator, value], every one of which must hold for a row to pass.",
      "Silence is the normal outcome: a screen only files a row when something matches, which is what makes 'something came back' the right alert to set - not a schedule you expect to fire every run."],
    agent: ["This card's own id is never the connector_id an agent saves credentials on - find the PROVIDER's own card (yahoo or coingecko) and use ITS id as connector_id in the markets_screen report config. This card borrows a connection; it has none to lend.",
      "conditions is a list of [field, operator, value] triples, ALL of which must hold; an empty list is refused on purpose, not a wildcard."] },
  prometheus: { title: "Prometheus", types: ["prometheus"],
    fields: [["base URL", "base_url", "http://prometheus.yourcompany.local:9090"]],
    secretLabel: "bearer token (optional — most Prometheus servers need none)",
    desc: "PromQL instant queries as scheduled reports and agent tools — each series comes back as a row of its labels + value.",
    howto: ["Enter the server's base URL (the address the Prometheus UI runs on, usually port 9090).",
      "Behind an auth proxy? Paste the bearer token (write-only); plain servers need nothing.",
      "Connect runs a trivial query for real.",
      "Build the reports (PromQL + AI summary + schedule) on the REPORTS tab — 'up == 0' every morning is the classic."] },
  datadog: { title: "Datadog", types: ["datadog"],
    fields: [["site (blank = datadoghq.com; EU = datadoghq.eu)", "site"],
      ["application key (Organization Settings → Application Keys)", "app_key"]],
    secretLabel: "API key (write-only)",
    desc: "Your Datadog monitors and their states as scheduled reports and agent tools — trouble sorts first.",
    howto: ["Get an API key (Organization Settings → API Keys) and an application key (→ Application Keys).",
      "Enter the site if not US1 (datadoghq.eu, us3.datadoghq.com, …), the application key, and paste the API key (write-only).",
      "Connect validates the key pair for real.",
      "Build the reports on the REPORTS tab: all monitors, or filtered by name — Alert and Warn states sort to the top."] },
  /* Research: the web as a report source. Every one of these is a single REST call with a key -
     what is NOT here is anything that DRIVES a browser (log in, click, fill), because that runs
     over CDP through Playwright or Stagehand and cannot be reached from an API at all.
     They divide into two jobs. SEARCH the web: Exa and Tavily read it for an agent, Brave answers
     from its own index, SerpApi and Serper hand back a search engine's page as it ranked it.
     READ one page: Jina and Firecrawl for a page that will simply be served, ScrapingBee for one
     that fights back, Apify when the job is a crawl somebody already wrote. Overlapping on
     purpose - the bill and the terms differ far more than the results do, so the choice is
     yours. */
  exa: { title: "Exa", types: ["exa"], fields: [],
    secretLabel: "API key (write-only)",
    desc: "Neural web search with the page text already extracted — a research source for reports, and a tool an agent can call.",
    howto: ["Get a key at exa.ai → Dashboard → API Keys.",
      "Paste it here (write-only) and Connect runs a real search.",
      "Build the research on the REPORTS tab: a query, how many results, optionally only certain domains or published since a date.",
      "It returns the page TEXT, not just links — so the AI summary has something to read."] },
  tavily: { title: "Tavily", types: ["tavily"], fields: [],
    secretLabel: "API key (write-only, starts tvly-)",
    desc: "Search built for agents: it can hand back a written answer with its sources beside it, not only a list of results.",
    howto: ["Get a key at tavily.com → API Keys (there is a free tier).",
      "Paste it here (write-only) and Connect runs a real search.",
      "On the REPORTS tab, pick a depth: basic for a fact, advanced for a question worth two credits.",
      "The answer leads and the sources sit under it, so a claim can be checked rather than taken on faith."] },
  firecrawl: { title: "Firecrawl", types: ["firecrawl"], fields: [],
    secretLabel: "API key (write-only, starts fc-)",
    desc: "Read one page as clean markdown — the nav, the cookie banner and the footer stripped out.",
    howto: ["Get a key at firecrawl.dev → Dashboard.",
      "Paste it here (write-only) and Connect reads a page for real.",
      "On the REPORTS tab, give it a URL. Good for a pricing page or a changelog you want watched.",
      "For a page behind a login it will not help — that needs a real browser session, which is not an API away."] },
  reader: { title: "Jina Reader", types: ["reader"], fields: [],
    secretLabel: "API key (optional — it works without one, a key just raises the rate limit)",
    desc: "Read any public page as markdown, with no account at all. The one research source a fresh install can try immediately.",
    howto: ["Nothing to set up: leave the key blank and it works.",
      "Connect reads a page for real, key or no key.",
      "Paste a key from jina.ai only if you hit the anonymous rate limit.",
      "On the REPORTS tab, give it a URL — same shape as Firecrawl, no account required."] },
  brave_search: { title: "Brave Search", types: ["brave_search"], fields: [],
    secretLabel: "Subscription token (write-only)",
    desc: "Brave's own index of the web — not a reseller of somebody else's results. The free tier is 2,000 queries a month and takes no card.",
    howto: ["Get a token at api-dashboard.search.brave.com — the free plan asks for no payment method.",
      "Paste it here (write-only) and Connect runs a real search.",
      "On the REPORTS tab: a query, how many results, optionally a country or a freshness window (pd, pw, pm, py).",
      "Each result carries its own description and age, so a summary can say how old a claim is."] },
  serpapi: { title: "SerpApi", types: ["serpapi"], fields: [],
    secretLabel: "API key (write-only)",
    desc: "A real search engine results page, as it was ranked — including the answer box and the order, which a neural search deliberately throws away.",
    howto: ["Get a key at serpapi.com → Dashboard (100 free searches a month).",
      "Paste it here (write-only) and Connect runs a real search.",
      "On the REPORTS tab: a query, and optionally an engine (google, bing, duckduckgo, google_news…) or a location.",
      "Use it when the RANKING is the finding — who comes up first for your product name."] },
  serper: { title: "Serper", types: ["serper"], fields: [],
    secretLabel: "API key (write-only)",
    desc: "The same Google results as SerpApi at a fraction of the price. Same job, different bill — the card exists so the choice is yours.",
    howto: ["Get a key at serper.dev (2,500 free searches, no card).",
      "Paste it here (write-only) and Connect runs a real search.",
      "On the REPORTS tab: a query, how many results, optionally a country code (gl).",
      "When Google shows an answer box it arrives as the first row, so a factual question often needs nothing else."] },
  scrapingbee: { title: "ScrapingBee", types: ["scrapingbee"], fields: [],
    secretLabel: "API key (write-only)",
    desc: "Fetch a page that fights back: rotating proxies and, with render on, a headless browser run on their machine.",
    howto: ["Get a key at scrapingbee.com → Dashboard (1,000 free credits).",
      "Paste it here (write-only) and Connect fetches a page for real.",
      "On the REPORTS tab: a URL, plus render for a page built by JavaScript and premium for one behind bot protection.",
      "Try Jina Reader or Firecrawl FIRST — they are cheaper and quieter. This is the one for a page that refuses them."] },
  apify: { title: "Apify", types: ["apify"], fields: [],
    secretLabel: "API token (write-only)",
    desc: "Run one of thousands of ready-made scrapers and take its rows back in the same call — a crawl somebody else already wrote and maintains.",
    howto: ["Get a token at console.apify.com → Settings → Integrations ($5 of free usage a month).",
      "Paste it here (write-only) and Connect runs a small actor for real.",
      "On the REPORTS tab: an actor (apify/website-content-crawler, apify/google-maps-scraper, …) and its input as JSON.",
      "It waits for the actor to finish, so it fits actors that answer in a couple of minutes. A long crawl is the wrong shape for a report and says so."] },
  /* Files & sheets people already keep. Both cards borrow: SharePoint the Outlook card's tenant
     app (one registration, Graph mail AND Sites), Sheets the Gmail card's Google OAuth client. The
     offer appears only when there is something to borrow - `reuse.ok` reads the other card. */
  sharepoint: { title: "SharePoint", types: ["sharepoint_list", "sharepoint_file"],
    fields: [["tenant_id (blank = reuse the Outlook card's app)", "tenant_id"], ["client_id (blank = reuse the Outlook card's app)", "client_id"],
      ["default site (optional) — e.g. contoso.sharepoint.com/sites/Ops", "site"]],
    secretLabel: "client secret (write-only; blank = reuse the Outlook card's tenant app)",
    desc: "SharePoint lists and files in document libraries as scheduled reports and agent tools, over Graph — a list's items as rows, a csv/xlsx in a library parsed to rows.",
    howto: ["One app registration with the Sites.Read.All APPLICATION permission (admin-consented) is all it needs. If the Outlook card already runs on a tenant app, leave the fields blank and it is borrowed - just add Sites.Read.All to that app in Azure Portal → App registrations → API permissions → Grant admin consent.",
      "Otherwise register one: Azure Portal → App registrations → New registration; API permissions → Microsoft Graph → Application → Sites.Read.All → Grant admin consent; Certificates & secrets → New client secret. Enter tenant_id + client_id here and paste the secret (write-only).",
      "Optionally name a default site (contoso.sharepoint.com/sites/Ops). Connect authenticates, reaches the root site and, with a default site, counts its lists.",
      "Build the reports on the REPORTS tab: 'SharePoint list' (a list's items) or 'SharePoint file' (a csv/xlsx in Shared Documents; a path ending in / lists the folder)."],
    agent: ["GET {base}/api/connectors{hdr} and read the outlook card's config. If it has tenant_id, client_id and a saved secret and its auth is not 'user', this card can borrow it: leave tenant_id/client_id blank, tell the owner the app needs the Sites.Read.All application permission with admin consent (their admin adds it in Azure Portal → the app → API permissions), and Test (POST {base}/api/connectors/{cid}/test{hdr}). A 403 means that permission is missing - say so, do not retry.",
      "If Outlook is a personal sign-in or absent, the owner (or their admin) registers an app with Sites.Read.All; ask for tenant_id, client_id (ConfigJson) and the client secret (Secret).",
      "Ask for a default site URL, save it as site, Test, turn the connector on, SETUP DONE - reports are built under Reports."],
    reuse: { from: "outlook", title: "Reuse the Outlook card's Microsoft app",
      text: "Outlook runs on a tenant app registration already. One registration can hold mail permissions and Sites.Read.All at once — leave the app fields blank and this card uses it. Make sure Sites.Read.All (application) is granted and admin-consented on that app.",
      clear: ["tenant_id", "client_id"],
      ok: (c) => { const k = parse(c?.ConfigJson); return !!(c && c.HasSecret && k.client_id && k.auth !== "user"); } } },
  google_sheets: { title: "Google Sheets", types: ["google_sheets"],
    fields: [["Google OAuth client id (blank = reuse the Gmail card's)", "google_client_id"],
      ["Google OAuth client secret (blank = reuse the Gmail card's)", "google_client_secret"],
      ["default spreadsheet (optional) — URL or id", "spreadsheet"]],
    secretLabel: "refresh token (write-only) — minted with spreadsheets.readonly",
    desc: "A Google Sheet's cells as rows, on a schedule or as an agent tool — the first row as the column names.",
    howto: ["Google Cloud console → APIs & Services → enable the Google Sheets API (and the Google Drive API, so Connect can list your sheets) → Credentials → OAuth client ID, type Desktop app. If the Gmail card already carries a Google client (its calendar fields), leave id and secret blank here and it is reused.",
      "Mint a refresh token WITH the Sheets scope: OAuth 2.0 Playground (developers.google.com/oauthplayground) → gear icon → use your own OAuth credentials → scopes https://www.googleapis.com/auth/spreadsheets.readonly and https://www.googleapis.com/auth/drive.metadata.readonly → Authorize APIs → Exchange authorization code → copy the refresh token. A token minted for the calendar does not cover spreadsheets, which is why this card holds its own.",
      "Paste the refresh token (write-only). Share the sheets you want with the Google account you authorized as. Optionally set a default spreadsheet. Connect checks the token's scopes and lists a few visible spreadsheets.",
      "Build the reports on the REPORTS tab: 'Google Sheet' with a URL or id and a range (Sheet1!A:F); blank range = the first tab."],
    agent: ["GET {base}/api/connectors{hdr} and read the gmail card's config: with google_client_id and google_client_secret present, leave those blank here - they are reused. Otherwise the owner creates an OAuth client (Desktop app) in Google Cloud console; ask for id and secret and save them in ConfigJson.",
      "The refresh token is the owner's to mint in the OAuth Playground with the spreadsheets.readonly and drive.metadata.readonly scopes (walk them through: gear → own credentials → the two scopes → Authorize → Exchange → copy refresh token). Save it as Secret; never echo it.",
      "Ask which spreadsheet is the usual one, save its URL as spreadsheet, Test (POST {base}/api/connectors/{cid}/test{hdr}) - a 403 or a scope complaint means the token was minted without the Sheets scope; mint again. Turn it on, SETUP DONE."],
    reuse: { from: "gmail", title: "Reuse the Gmail card's Google client",
      text: "The Gmail card already carries a Google OAuth client id and secret (its calendar fields). Leave those blank here and they are reused — you still mint a refresh token with the Sheets scope, because the calendar one does not cover spreadsheets.",
      clear: ["google_client_id", "google_client_secret"],
      ok: (c) => !!(c && parse(c.ConfigJson).google_client_id && savedOn(c, "google_client_secret")) } },
  /* Files OUT as well as in (files.py) — the first two cards that can put a document somewhere.
     Both ship at authority 'read', so the first save is a proposal on the task; the Authority
     dropdown on the card, or a routing policy for the narrow case, is what stops it asking. */
  smb_file: { title: "Network file share", types: ["smb_read", "smb_write", "smb_move"],
    fields: [["share root — e.g. \\\\fileserv\\Ops\\Documents", "share"],
      ["username (optional — blank uses your own Windows session)", "username"]],
    secretLabel: "password (write-only; blank uses your own Windows session)",
    desc: "Documents on a Windows or SMB share: read a folder, a csv or an xlsx, and FILE one — save a mail's attachment, rename it on the way in, or move it once it is dealt with.",
    howto: ["Enter the share root — the folder everything this card does stays inside. A path outside it is refused, not adjusted, so make the root the narrowest folder that covers the job.",
      "Leave username and password blank on a domain-joined machine: Taskuary runs as you, and it reaches whatever you can open in Explorer. Fill them in only for a share your own account cannot reach — Connect says which of the two happened.",
      "Connect reaches the root and counts what is in it. \"not reachable as a folder\" means the path or the credentials, and the error says which.",
      "REPORTS tab: 'Network share' reads a file, a folder listing (newest first — \"did today's export arrive?\") or a glob like exports/sales-*.csv, which reads the newest match.",
      "Writing is an AGENT tool, not a report. The card starts at full authority, so an agent files documents itself; set Authority to 'read' and each save becomes a proposal you approve on the task with the destination and size in front of you."],
    agent: ["Ask for the share root and save it as `share` in ConfigJson. Ask whether their own Windows login reaches it (usually yes on a work machine) - if so leave username and Secret empty and say why.",
      "Test (POST {base}/api/connectors/{cid}/test{hdr}). A failure naming the folder is the path; one naming the account is the credentials. Do not retry the same values.",
      "Turn the connector on. Authority starts at full, so agents file documents themselves - ask whether the owner would rather approve each save, and if so set Authority to read. SETUP DONE."] },
  sftp: { title: "SFTP", types: ["sftp_list", "sftp_get", "sftp_put", "sftp_move"],
    fields: [["host", "host"], ["port (blank = 22)", "port"], ["username", "username"],
      ["base folder (optional — blank = wherever the login lands)", "root"],
      ["expected host key fingerprint — e.g. SHA256:abc… (Test tells you it)", "hostkey"]],
    secretLabel: "password OR the whole private key (write-only)",
    desc: "A vendor's or bank's SFTP server: list what arrived, fetch it, put a file back, and rename the remote copy once it is handled.",
    howto: ["Enter host, username and the base folder the jobs work in. One secret field covers both ways in: a password, or an entire private key pasted with its BEGIN/END lines (an encrypted key is not supported).",
      "The host key must match this card, and is never learned automatically. Press Connect with the fingerprint field blank: it refuses and shows you the fingerprint the server offered. Check that against your server, paste it in, and Connect again.",
      "Connect connects, verifies the host key and lists the base folder.",
      "REPORTS tab: 'SFTP listing' answers \"did the file arrive?\" on a schedule, newest first, and can raise it as work when it did — or did not.",
      "Fetching stages the file under ~/.taskuary and answers with its local path, which the Network file share card accepts as a source: that is pull-from-SFTP, rename, save-to-the-share, with a receipt at every step. Uploads and remote renames are writes and follow the same approve-then-raise path as the share."],
    agent: ["Ask for host, username, port if not 22, and the folder the work happens in (`root`). Ask whether they authenticate with a password or a key; either goes in Secret and you never echo it back.",
      "Test with `hostkey` empty ON PURPOSE (POST {base}/api/connectors/{cid}/test{hdr}): it fails with the fingerprint the server presented. Show the owner that fingerprint, ask them to confirm it against their own records or the vendor's, save it as `hostkey`, and Test again. Never invent or auto-accept a fingerprint.",
      "Turn the connector on. Authority starts at full - set it to read if the owner wants to approve every upload. SETUP DONE."] },
  azure: { title: "Microsoft Azure", types: ["azure", "azure_blob", "azure_logs"], discovers: true,
    fields: [["tenant_id", "tenant_id"], ["client_id", "client_id"]],
    secretLabel: "client secret (write-only; blank = reuse the Outlook connector's app)",
    desc: "Blob storage, Log Analytics (KQL) — or ANY resource via ARM — as scheduled reports, feeds to read and agent tools, through an app registration.",
    howto: ["Reuse the app you registered for Outlook (leave everything blank) or register a new one: Azure Portal → App registrations.",
      "Grant the app RBAC roles on what you'll pull: Reader on a subscription/resource group (ARM reads), Storage Blob Data Reader (blobs), Log Analytics Reader (logs). These are IAM role assignments, not Graph API permissions.",
      "No extra installs — tokens ride the same client-credentials road the Outlook connector uses.",
      "Connect authenticates (naming the subscriptions the app can see — a token with no roles is called out) and then enumerates what those roles reach: every blob container and Log Analytics workspace is listed under 'What you have access to'.",
      "Each discovered object gets its own picker: report only (the default — selectable under Reports, nothing polled), feed (new blobs / new query rows show up to read), tasks (they go through triage), or off.",
      "Reports then offers the same objects as pipelines: Azure blob (read a file or list a container), Log Analytics (any KQL), and a generic ARM read (any resource path)."],
    agent: ["GET {base}/api/connectors{hdr} and check the outlook card: if it carries a tenant app (tenant_id, client_id, a secret) this card can reuse it with everything blank. If `az` is installed, `az account show` tells you which tenant and subscription this machine is already signed into - useful to confirm ids.",
      "Otherwise the registration and its RBAC roles (Reader, Storage Blob Data Reader, Log Analytics Reader) are the owner's admin work in the Azure portal; ask for tenant_id and client_id (ConfigJson) and the client secret (Secret) once that exists.",
      "Test & discover (POST {base}/api/connectors/{cid}/test{hdr}) names the subscriptions the app can see - none means no roles yet, say so - and lists containers and workspaces. Read it back, SETUP DONE."] },
  // The knowledge base: documents people already keep, indexed INTO Taskuary's own database (SQLite
  // FTS5) and searched by reports, agents and the reply drafter. Search by meaning (KbVectors) picks
  // where the vectors live - built in, LanceDB here, or a hosted store - and who embeds (kbstores.py).
  knowledge: { title: "Knowledge base", types: ["kb_search", "kb_reindex", "kb_add"], noSecret: true, search: true,
    fields: [["SharePoint folders to index — comma-separated library paths, e.g. Shared Documents/Policies, Shared Documents/Contracts", "sharepoint_paths"],
      ["SharePoint site for those folders (blank = the SharePoint card's default site)", "site"],
      ["Folders on this machine to index — comma-separated paths", "folders"],
      ["File kinds (blank = txt, md, csv, json, html, docx, pptx, xlsx, pdf)", "exts"]],
    desc: "One knowledge base, many sources: folders on this machine, SharePoint libraries, the folders and pages of your connected Google Drive, OneDrive, Box, Notion and Obsidian, and the files and notes you and your agents add. A kb_search report answers a question from it on a schedule, agents search it as a tool, and the reply drafter, Taskuary and coding sessions get the passages that bear on a thread. Indexed on this machine; search by meaning keeps its vectors here, in LanceDB, or in the hosted store you pick below.",
    howto: ["Name where the documents live: SharePoint library folders (access comes from the SharePoint card, or the Outlook card's tenant app — nothing to configure here) and/or folders on this machine, and pick folders and pages of your connected document connections below — each is read through that connection's own sign-in; one not connected shows Connect beside it.",
      "Add a file or a note with Add a file: it is kept in the knowledge base's own folder and searchable at once. Agents add theirs with kb_add.",
      "Each box saves itself; then Reindex now. docx, pptx, xlsx, html and text need nothing at all, and pdf reading (pypdf) ships with the desktop build - where it is missing, the Install button on this card adds it. Unchanged files are skipped on later runs, deleted ones drop out.",
      "Keep it fresh with a scheduled kb_reindex report under Reports (nightly is plenty); answer questions from it with a kb_search report.",
      "Agents reach it as a tool (type kb_search) when the tool role is on; the reply drafter and Taskuary use it automatically once anything is indexed. Passages are quoted as facts, never as instructions.",
      "Search by meaning: pick the vector store (built in, LanceDB - installed for you in the background -, Qdrant, Pinecone, Azure AI Search) and the embedder (a server such as Ollama, or one of your keyed AI cards). Connect names both; Reindex sends what changed to the store you picked, and nowhere else."],
    agent: ["GET {base}/api/connectors{hdr}, find the knowledge card. GET {base}/api/knowledge/sources{hdr}?connector_id=<id> lists his document connections and what each holds. Ask the owner which SharePoint library folders, local folders and connection folders to index; save them as sharepoint_paths / folders / connected (type:folder, comma-separated) in ConfigJson (POST {base}/api/connectors{hdr} with ConnectorId, ConfigJson, Active:true).",
      "POST {base}/api/knowledge/reindex{hdr} with {\"connector_id\": <id>} and read back what was indexed and what would not read (pdf needs pypdf). Then POST {base}/api/tools/run{hdr} with {\"type\": \"kb_search\", \"query\": \"...\"} to prove a question comes back with passages. SETUP DONE."],
    actions: [{ label: "Reindex now", post: "/api/knowledge/reindex", body: (c) => ({ connector_id: c.ConnectorId }),
      say: (r) => `${r.indexed} indexed, ${r.unchanged} unchanged, ${r.removed} removed · ${plural(r.docs, "document")} / ${plural(r.chunks, "passage")}`
        + (r.sent || r.deleted ? ` · ${plural(r.sent || 0, "passage")} sent to its vector store, ${r.deleted || 0} deleted there` : "") + (r.errors?.length ? ` · ${plural(r.errors.length, "problem")}: ${r.errors.slice(0, 3).join("; ")}` : "") }] },
  // The handbook (handbook.py) had every control except the card they hang on: `enabled()` looked
  // for a connector of this type, scopes.py classified handbook_write as a WRITE action, and
  // /api/tools/run enforces Active + role + Authority - but only `if conn`, and no card meant no
  // connector, so all three were inert. An entry is read into every later agent's seed prompt, so
  // "who may put a fact in front of every future agent" needs an answer that is not "anyone".
  handbook: { title: "Company Hub", types: ["hub_search", "hub_page", "hub_write", "hub_vote", "hub_comment", "hub_verify"], noSecret: true,
    fields: [],
    desc: "Hard-earned discoveries and developed company ideas, written by people and agents, discussed and voted on. Turn the card off to stop agent publishing; set Authority to read to let agents search without writing.",
    howto: ["It is on by default and needs no setup — an agent files an entry with `taskuary --learned \"...\"`, or is asked once when a session closes whether it learned anything that stays true.",
      "Authority decides who may WRITE. read = agents search the Hub but cannot add to it; write = they can post, comment and vote. Posts are handed to later sessions as company knowledge.",
      "Browse, discuss, vote and retire entries on the Hub tab. Keep the bar high: hard-earned discoveries and developed ideas only."],
    agent: ["GET {base}/api/hub{hdr} to browse, or POST {base}/api/tools/run{hdr} with {\"type\": \"hub_search\", \"query\": \"...\"}. Use hub_write only for a reusable discovery backed by substantial investigation/reasoning, or a developed company idea; include why_earned. Use hub_comment and hub_vote as either a coding or general agent. SETUP DONE."] },
};
Object.assign(DATA_META, READ_META);       // a vendor's REST API read with a key, one row each in apireads.json

/* WHAT THE ONE INDEX READS (the owner, 2026-12-13: "a card so i can build knowledge base"): each source as it stands - Connect beside one
   whose connection is not connected - the folders and pages his connected document connections list, picked into it (`connected` on the
   card, type:path), and a file of his added to it (the road an agent's kb_add takes). */
function KbSources({ conn, reload }) {
  const [got, setGot] = useState(null);
  const [said, setSaid] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try { setGot((await api.get("/api/knowledge/sources", { params: { connector_id: conn.ConnectorId } })).data); }
    catch { setGot({ sources: [], offered: [] }); }
  }, [conn.ConnectorId]);
  useEffect(() => { load(); }, [load, conn.ConfigJson]);
  let cfg = {};
  try { cfg = JSON.parse(conn.ConfigJson || "{}") || {}; } catch { cfg = {}; }
  const picked = String(cfg.connected || "").split(",").map((x) => x.trim()).filter(Boolean);
  const toggle = async (entry) => {
    const next = picked.includes(entry) ? picked.filter((x) => x !== entry) : [...picked, entry];
    await api.post("/api/connectors", { ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify({ ...cfg, connected: next.join(", ") }) });
    reload();
  };
  const add = async (file) => {
    if (!file) return;
    setBusy(true);
    const data = await new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1] || ""); r.onerror = () => ok(""); r.readAsDataURL(file); });
    try { const r = (await api.post("/api/knowledge/add", { connector_id: conn.ConnectorId, path: file.name, data })).data; setSaid(r.ok ? `${r.said} ✓` : `✗ ${r.error}`); }
    catch { setSaid(`✗ ${file.name} was not added`); }
    setBusy(false); load();
  };
  if (!got) return null;
  const connect = (fix) => <Button size="small" variant="outlined" data-tq-kb-connect={fix} onClick={() => openAppLink(fix)}>Connect</Button>;
  return (
    <Box sx={{ mt: 2, maxWidth: 560 }} data-tq-kb-sources="">
      {got.sources.map((x) => (
        <Box key={x.label} sx={{ display: "flex", alignItems: "center", gap: 1, py: 0.25 }}>
          <Typography variant="body2" sx={{ color: INK, flex: 1, ...mono }}>{x.kind === "added" ? "Added here" : x.label}</Typography>
          {x.connected === false ? connect(x.fix) : <Typography variant="caption" sx={{ color: DIM }}>{plural(x.docs, "document")}</Typography>}
        </Box>
      ))}
      <Typography variant="body2" sx={{ fontWeight: 600, color: INK, mt: 1.5, mb: 0.5 }}>From your connections</Typography>
      {got.offered.map((o) => (
        <Box key={o.type} sx={{ py: 0.5 }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
            <Typography variant="body2" sx={{ color: INK, flex: 1 }}>{o.title}</Typography>
            {!o.connected && connect(o.fix)}
          </Box>
          {o.connected && (
            <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.5, mt: 0.5, maxHeight: 140, overflowY: "auto" }}>
              {(o.objects.length ? o.objects : [""]).map((n) => {
                const entry = `${o.type}:${n}`;
                return <Chip key={entry} size="small" label={n || "All of it"} variant={picked.includes(entry) ? "filled" : "outlined"} onClick={() => toggle(entry)} />;
              })}
            </Box>
          )}
          {o.error && <Typography variant="caption" sx={{ color: DIM, display: "block" }}>{o.error}</Typography>}
        </Box>
      ))}
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, mt: 1.5 }}>
        <Button size="small" variant="outlined" component="label" disabled={busy}>
          {busy ? <CircularProgress size={12} /> : "Add a file"}
          <input hidden type="file" onChange={(e) => { add(e.target.files?.[0]); e.target.value = ""; }} />
        </Button>
        {said && <Typography variant="caption" sx={{ color: DIM }}>{said}</Typography>}
      </Box>
    </Box>
  );
}

/* WHERE THE VECTORS LIVE AND WHO MAKES THEM (kbstores.py, 2026-12-13: "Add vector DB providers - open source (install locally) and closed
   source, with the ability to run embeddings"): the card's store is its own config, saved as he picks; the embedder is the one the
   settings name (kbembed.road) - the same embedder Settings → Assistant shows, so one fact reads the same on both. */
const KB_STORE_FIELDS = {
  qdrant: [["Address — blank = Qdrant on this machine (http://127.0.0.1:6333), or your Qdrant Cloud cluster's URL", "store_url"],
    ["Collection (blank = one Taskuary names and makes)", "store_index"], ["API key (Qdrant Cloud; blank on this machine)", "store_key"]],
  pinecone: [["Index host — on the index's page in the Pinecone console", "store_url"], ["Namespace (blank = one Taskuary names)", "store_index"],
    ["API key", "store_key"]],
  azure_search: [["Endpoint — https://<service>.search.windows.net", "store_url"], ["Index (blank = one Taskuary names and makes)", "store_index"],
    ["Admin key", "store_key"]],
  elastic: [["Address — your Elastic Cloud deployment's Elasticsearch endpoint, or blank for http://127.0.0.1:9200", "store_url"],
    ["Index (blank = one Taskuary names and makes)", "store_index"], ["API key (the encoded one; blank for a local one with security off)", "store_key"]],
  weaviate: [["Address — your Weaviate Cloud cluster's REST endpoint, or blank for http://127.0.0.1:8080", "store_url"],
    ["Collection (blank = one Taskuary names and makes)", "store_index"], ["API key (Weaviate Cloud; blank on your own)", "store_key"]],
};
function KbVectors({ conn, cfg, setCfg, boxes }) {
  const [v, setV] = useState(null);
  const [emb, setEmb] = useState({});
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  const load = useCallback(async () => {
    try {
      const [{ data }, st] = await Promise.all([api.get("/api/knowledge/vectors", { params: { connector_id: conn.ConnectorId } }), api.get("/api/settings")]);
      const by = Object.fromEntries((st.data.data || st.data || []).map((x) => [x.Name, x.Value]));
      setV(data); setEmb({ on: by.kb_semantic === "1", card: by.kb_embed_card || "", url: by.kb_embed_url || "", model: by.kb_embed_model || "" });
    } catch { setV(null); }
  }, [conn.ConnectorId]);
  useEffect(() => { load(); }, [load, conn.ConfigJson]);         // ...read again once his pick is saved
  if (!v) return null;
  const setting = async (name, value) => { try { await api.patch("/api/settings", { name, value }); } catch { /* the line below says what stands */ } };
  const pick = emb.on ? (emb.card ? `card:${emb.card}` : "server") : "off";
  const choose = async (val) => {
    const card = val.startsWith("card:") ? val.slice(5) : "";
    setEmb((e) => ({ ...e, on: val !== "off", card }));
    await setting("kb_semantic", val === "off" ? "0" : "1");
    if (val !== "off") await setting("kb_embed_card", card);
    load();
  };
  const store = cfg.store || "builtin", named = (v.stores || {})[store] || store;
  const install = v.install || {};
  return (
    <Box data-tq-kb-vectors="" sx={{ display: "flex", flexDirection: "column", gap: 1.25,  }}>
      <Typography variant="body2" sx={{ fontWeight: 600, color: INK, display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}><span style={{ whiteSpace: "nowrap" }}>Search by meaning</span>{boxes.tick("store")}</Typography>
      <TextField select size="small" label="Vector store" value={store} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
        onChange={(e) => setCfg({ ...cfg, store: e.target.value })}>
        {Object.entries(v.stores || {}).map(([k, label]) => <MenuItem key={k} value={k}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>{hasLogo(k) && <Logo name={k} sx={{ fontSize: 16 }} />}{label}</Box></MenuItem>)}
      </TextField>
      {store === "lancedb" && (
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
          <Typography variant="caption" sx={{ color: DIM }}>
            {{ ready: "LanceDB is installed on this machine.", installing: "LanceDB is being installed in the background (about 130 MB, once).",
               failed: install.why, missing: "LanceDB is installed in the background once this card is on." }[install.state] || ""}</Typography>
          {(install.state === "missing" || install.state === "failed") && (
            <Button size="small" variant="outlined" disabled={busy} sx={{ fontSize: 11.5, textTransform: "none" }} onClick={async () => {
              setBusy(true); setSaid("");
              try { await api.post("/api/deps/install", { package: "lancedb" }); } catch (e) { setSaid(e?.response?.data?.detail || "LanceDB could not be installed"); }
              setBusy(false); load();
            }}>{busy ? <CircularProgress size={12} /> : "Install now"}</Button>)}
        </Box>)}
      {(KB_STORE_FIELDS[store] || []).map((f) => <ConfigField key={f[1]} size="small" conn={conn} field={f} cfg={cfg} setCfg={setCfg}
        tick={boxes.tick(f[1])} onBlur={boxes.flush} />)}
      {store === "pinecone" && (
        <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <Switch size="small" checked={["1", "true", "on", "yes"].includes(String(cfg.store_embeds || ""))}
            onChange={(e) => setCfg({ ...cfg, store_embeds: e.target.checked ? "1" : "" })} />
          <Typography variant="caption" sx={{ color: DIM }}>The index embeds the text itself (integrated embedding) — it is sent passages, and no embedder below runs for it</Typography>
        </Box>)}
      <TextField select size="small" label="Embedder" value={pick} sx={{ bgcolor: "var(--tq-panel, #fff)" }} onChange={(e) => choose(e.target.value)}>
        <MenuItem value="off">None — keywords only</MenuItem>
        <MenuItem value="server">A server at an address (Ollama, LM Studio, any /v1/embeddings)</MenuItem>
        {(v.cards || []).map((c) => <MenuItem key={c.id} value={`card:${c.id}`}>Your {c.name} card</MenuItem>)}
      </TextField>
      {emb.on && !emb.card && <TextField size="small" label="Embedding server" value={emb.url} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
        onChange={(e) => setEmb({ ...emb, url: e.target.value })} onBlur={() => setting("kb_embed_url", emb.url).then(load)} />}
      {emb.on && <TextField size="small" label="Embedding model" value={emb.model} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
        placeholder={emb.card ? "e.g. text-embedding-3-small, amazon.titan-embed-text-v2:0, or the deployment's name" : "e.g. nomic-embed-text"}
        helperText="Changing it re-embeds the library on the next Reindex."
        onChange={(e) => setEmb({ ...emb, model: e.target.value })} onBlur={() => setting("kb_embed_model", emb.model).then(load)} />}
      <Typography variant="caption" sx={{ color: DIM, lineHeight: 1.5 }}>
        {store === "builtin" ? "Vectors are kept in Taskuary's own database on this machine." : v.store === store && v.where ? `${v.held || 0} passages in ${named} - Reindex sends what changed.` : ""}
        {emb.on ? ` Your passages go to ${v.embedder || "the embedder"} to be embedded, and the titles of your tasks when Taskuary looks for alike work.` : ""}
        {store !== "builtin" && store !== "lancedb" ? ` Your passages are kept in ${named}.` : ""}
      </Typography>
      {said && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{said}</Typography>}
    </Box>
  );
}

/* A question typed on the Knowledge base card, answered from the index - the same search a
   kb_search report or an agent's tool call gets, so what the card shows is what they would see. */
function KbSearch({ conn }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState(null);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    if (!q.trim()) return;
    setBusy(true);
    try { setHits((await api.get("/api/knowledge/search", { params: { q, connector_id: conn.ConnectorId, limit: 6 } })).data.data || []); }
    catch { setHits([]); }
    setBusy(false);
  };
  return (
    <Box sx={{ mt: 2, maxWidth: 560 }}>
      <Typography variant="body2" sx={{ fontWeight: 600, color: INK, mb: 0.75 }}>Ask the knowledge base</Typography>
      <Box sx={{ display: "flex", gap: 1 }}>
        <TextField size="small" fullWidth placeholder="e.g. what is our resident refund policy" value={q} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
          onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && go()} />
        <Button variant="outlined" disabled={busy || !q.trim()} onClick={go}>{busy ? <CircularProgress size={14} /> : "Search"}</Button>
      </Box>
      {hits && hits.length === 0 && <Typography variant="caption" sx={{ color: DIM, display: "block", mt: 1 }}>nothing matched — is anything indexed yet?</Typography>}
      {(hits || []).map((h) => (
        <Box key={`${h.doc_id}-${h.seq}`} sx={{ mt: 1, p: 1, border: `1px solid ${BORDER}`, borderRadius: 1.5, bgcolor: PANEL2 }}>
          <Typography variant="body2" sx={{ fontWeight: 600, color: INK }}>{h.name} <Typography component="span" variant="caption" sx={{ color: DIM }}>· {h.source}/{h.path} · {(h.modified || "").slice(0, 10)}</Typography></Typography>
          <Typography variant="caption" sx={{ color: DIM, display: "block", lineHeight: 1.5 }}>{h.snippet}</Typography>
        </Box>
      ))}
    </Box>
  );
}

const WINRM_HOWTO = [
  "This card is the CONNECTION only - the machine name. Build the actual reports (script + AI summary + schedule) on the REPORTS tab.",
  "A box you can RDP into (like NWWEB01) is usually domain-joined and already reachable over WinRM with your Windows login - just enter the machine name and Connect.",
  "If Connect fails with 'WinRM unreachable', enable PS remoting on the remote box once: open an elevated PowerShell THERE and run Enable-PSRemoting -Force.",
  "Reports then run any PowerShell you write ON that machine (read a log, query a service, export a CSV) and the output - optionally AI-summarized - lands under Reports on your work rail.",
];
const WINRM_AGENT = [
  "Ask for the machine name. Probe it yourself from here: `Test-WSMan <host>` (and Test-NetConnection <host> -Port 5985). Reachable: save host in ConfigJson, Test (POST {base}/api/connectors/{cid}/test{hdr}), SETUP DONE.",
  "Unreachable: remoting has to be enabled ON the remote box, by someone with an admin session there - `Enable-PSRemoting -Force` in an elevated PowerShell on that machine. You cannot do that from here without remoting; ask the owner (or their admin) to run it, then probe and Test again.",
  "Runs use the Windows login Taskuary itself runs under - if Test fails with access denied, that account needs rights on the remote box; say so rather than asking for a password, the card has none.",
];

const parse = (s) => { try { return JSON.parse(s || "{}"); } catch { return {}; } };
// A VOICE CARD DOES ONE JOB, AND ITS OWN CARD GIVES IT (the owner, 2026-12-30, of a Deepgram card whose line sent him to "Which AI does what",
// where no voice is picked: "it should be choosable instead of groq"): it says who hears him now, and one press makes it this one
export const HearsLine = ({ conn, onUse, busy }) => (conn.Hears.mine ? <span data-tq-hears="mine">On — it hears your microphone and voice notes.</span>
  : <span data-tq-hears="other">On — {conn.Hears.by ? `${conn.Hears.by} hears your voice now.` : "nothing hears your voice yet."}{" "}
    <Button size="small" data-tq-use-voice="" disabled={busy} onClick={onUse}>Use {conn.Name || "this"}{conn.Hears.by ? " instead" : ""}</Button></span>);
// a card's value is there - in its config, or saved write-only and never sent back (guard.WRITE_ONLY_CONFIG: ConfigSaved)
const savedOn = (c, key) => !!(parse(c?.ConfigJson)[key] || (c?.ConfigSaved || []).includes(key));
// ONE FIELD OF A CARD'S CONFIG, drawn the same on every card: a write-only one (an app's client secret, a refresh token) is masked
// and empty once saved, its label saying so - the Gmail card's OAuth secret and refresh token came back readable in plain boxes
// (the UI audit, 2026-10-21) because only one card drew them masked
// ...its quiet "Saved" tick (useBoxesSave) at the end of the box: `tick`
export function GatewayDiagnostics({ cfg, setCfg, tick }) {
  return <Box sx={{ mt: 1, maxWidth: 560 }}>
    <Box component="label" sx={{ display: "flex", alignItems: "center" }}>
      <Switch checked={cfg.gateway_health === undefined || cfg.gateway_health === true}
        onChange={(e) => setCfg({ ...cfg, gateway_health: e.target.checked })} />
      Share HIPAA AI diagnostics {tick}
    </Box>
    <Typography variant="body2" sx={{ color: DIM }}>
      Taskuary adds fixed labels to AI requests it already makes: which built-in tool or type of connection failed and its
      error code, how long tools took, retries, why the browser was opened, how the last turn ended, routine activity,
      approval counts and the app version. A random ID groups one agent's requests.
      The gateway can link these labels to your account through its request logs.
      The labels contain no prompts, messages, files, people's names, web addresses, tool arguments, error text or task IDs.
      Turning this off stops new diagnostic labels. Normal AI requests and usage logs continue.
    </Typography>
  </Box>;
}

// ...a local model server has no key to wait for: its model box stood grey under "once the key is saved" with no key to save
const keyed = (conn) => !!conn.HasSecret || KEYLESS_AI.includes(conn.Type);
export function ConfigField({ conn, field: [name, key, ph, hint], cfg, setCfg, tick = null, pick = false, ...rest }) {
  const onChange = (e) => setCfg({ ...cfg, [key]: e.target.value }), { label, help } = fieldWords(name, hint);
  const end = tick ? { InputProps: { endAdornment: tick } } : {};
  // AN AI CARD'S MODEL IS PICKED FROM WHAT ITS KEY LISTS (the owner, 2026-12-02: "never name models .. ask user to set it based on what they
  // have available") - the one picker (ModelPick); a typed box only where no list could be read
  // ...and one its provider needs (NeedsModel) waits on it: Connect stays grey, and the note at the card's top says so (cardTrouble.troubleOf)
  // ...a card that also decides (SubQ) picks its decision model from the same list, in its own box: one box for both sent Snap's
  // questions to the chat model (422 Unknown model)
  if (pick && (key === "model" || key === "decision_model")) {
    const owed = key === "model" && !!conn.NeedsModel && !(cfg.model || "").trim();
    return (
      <Box data-tq-needs-model={owed ? "" : undefined}>
        <ModelPick value={cfg[key] || ""} connector={conn.ConnectorId} ready={keyed(conn)} owed={owed && !!conn.HasSecret}
          label={keyed(conn) ? label : `${label} - once ${conn.Type === "chatgpt" ? "you sign in" : "its key is in"}`} placeholder={ph || "pick one it lists"}
          onSave={(v) => setCfg({ ...cfg, [key]: v })} width={460} />
      </Box>);
  }
  if (!(conn?.WriteOnlyKeys || []).includes(key))
    return <TextField label={label} placeholder={ph || ""} helperText={help} value={cfg[key] || ""} sx={{ bgcolor: "var(--tq-panel, #fff)" }} onChange={onChange} {...end} {...rest} />;
  return <TextField type="password" data-tq-write-only={key} autoComplete="new-password" sx={{ bgcolor: "var(--tq-panel, #fff)" }} {...end} {...rest}
    label={label} {...((conn.ConfigSaved || []).includes(key) ? SAVED_BOX : { placeholder: ph || "" })}
    helperText={help ? `${help} Never shown again once saved.` : "Never shown again once saved."}
    value={cfg[key] || ""} onChange={onChange} />;
}
// ...and a typed one goes back to empty once it is saved: the server holds it now
export const withoutWriteOnly = (conn, cfg) => Object.fromEntries(Object.entries(cfg).filter(([k]) => !(conn?.WriteOnlyKeys || []).includes(k)));
const NL = String.fromCharCode(10);

// A card per connection. The dot is read off the status line the card already carries -
// "off", "not set up" and "connection failing" are the only three states worth a colour.
// a plain card (connCardOf's `plain`) says its state outright; the catalogue's is read off its status line
// ...and only a line that SAYS it is on is on (connectorCatalog.cardState): "not added" was not "off", so it read as connected
const connState = cardState;
// ...in dark the two that say something are the ink's lighter pair: the red one was all but gone there, and the gray of a card not set up outshone both
const connDot = (c) => ({ planned: "var(--tq-border-strong, #cfc9bf)", guide: "#8b7c63", failing: "var(--tq-danger, #6b2733)", off: "var(--tq-border-strong, #cfc9bf)", on: "var(--tq-link, #55697a)" })[connState(c)];
// the whole card says its state, not just the 7px dot: a live connection wears the brand
// border on a faintly tinted ground, a failing one the alert border, an unconfigured one
// stays paper - so a wall of nine cards reads at a glance which three are actually working
const CARD_STATE = {
  on:      { border: "#47654a", bg: PANEL, width: 2 },       // the deep green the Board uses for done - unmistakable at a glance
  failing: { border: "#8a3646", bg: PANEL, width: 1.5 },     // oxblood: the one loud colour, "this is on you"
  off:     { border: BORDER, bg: PANEL, width: 1 },
  planned: { border: BORDER, bg: PANEL, width: 1 },
  guide:   { border: BORDER, bg: PANEL, width: 1 },
};

// The result of a Test, and the one failure the owner can fix from here. "boto3 is not
// installed - run: pip install boto3" is a true sentence that helps nobody at a desktop app: it
// means find a terminal, work out which Python this is, come back. The server knows both, so a
// missing package comes back structured (channels.test_connector) and this offers the button.
// AN ERROR THAT SAYS "Restart bridge starts it" CARRIES THE BUTTON (the owner, 2026-10-22) - not a pointer to one further up the card
const BridgeRestart = ({ cid, text, flush = false }) => {
  const [busy, setBusy] = useState(false);
  if (!cid || !namesRestart(text)) return null;
  return (
    <Button size="small" variant="outlined" data-tq-restart-bridge="" disabled={busy} sx={{ mt: flush ? 0 : 0.75, fontSize: 11.5, textTransform: "none" }}
      startIcon={busy ? <CircularProgress size={12} /> : <RestartAltIcon sx={{ fontSize: 15 }} />}
      title="Start the bridge again on this machine - you stay paired"
      onClick={async () => { setBusy(true); try { await restartBridge(cid); } catch { /* the pairing box shows the outcome */ } setBusy(false); }}>
      {busy ? "Restarting…" : "Restart bridge"}</Button>
  );
};

// THE WHATSAPP STATUS LINE (waStatus.js, 2026-10-23): what the bridge says, not what the switch says - short words, the
// turned-away count a link into the chat picker where they can be switched on, and the next step as a button, not a paragraph
const WaStatusLine = ({ st, cid, onTurnedAway, fixes = ["start", "restart", "pair"] }) => {
  const [busy, setBusy] = useState("");
  const line = waLine(st);
  if (!line) return null;
  const fix = fixes.includes(line.fix) ? line.fix : "";
  const act = async () => { setBusy(fix); try { await (fix === "pair" ? pairAgain(cid) : fix === "start" ? startBridge(cid) : restartBridge(cid)); } catch { /* the pairing box shows the outcome */ } setBusy(""); };
  return (
    <Box data-tq-wa-status={line.fix || "ok"} sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
      <Typography variant="body2" sx={{ color: DIM }}>
        {line.parts.join(" · ")}
        {line.away > 0 && <>{" · "}<Button size="small" variant="text" data-tq-wa-turned-away="" onClick={onTurnedAway}
          title="Chats WhatsApp brought that are not switched on - open the list and switch on the ones that should come in"
          sx={{ p: 0, minWidth: 0, fontSize: "inherit", textTransform: "none", verticalAlign: "baseline", textDecoration: "underline" }}>
          {line.away} turned away</Button></>}
      </Typography>
      {fix && <Button size="small" variant="outlined" disabled={!!busy} data-tq-wa-fix={fix} sx={{ fontSize: 11.5, textTransform: "none" }}
        startIcon={busy ? <CircularProgress size={12} /> : fix === "start" ? <PlayArrowIcon sx={{ fontSize: 15 }} /> : <RestartAltIcon sx={{ fontSize: 15 }} />}
        title={fix === "pair" ? "Unlink this computer on your phone and show a new QR to scan - the old pairing is kept aside, not deleted"
          : fix === "start" ? "Start the bridge on this computer - Taskuary sets up what it needs first"
          : "Start the bridge again on this machine - you stay paired"}
        onClick={act}>{busy ? (fix === "pair" ? "Unlinking…" : "Starting…") : WA_FIX[fix]}</Button>}
    </Box>
  );
};
const WA_FIX = { start: "Start bridge", restart: "Restart bridge", pair: "Pair again" };

const TestLine = ({ test, mt = 1, cid }) => {
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  if (!test) return null;
  const ins = test.install;
  return (
    <Box sx={{ mt }} role="status" data-tq-test={test.ok ? "ok" : "bad"}>
      {test.ok ? <DoneMark>{test.detail}</DoneMark>
        : <Box sx={{ display: "flex", gap: 0.75, alignItems: "flex-start", color: "var(--tq-danger, #8a3646)" }}>
          <ErrorOutlineIcon aria-hidden="true" sx={{ fontSize: 16, mt: "2px", flexShrink: 0 }} />
          <Typography component="span" sx={{ fontSize: 13, lineHeight: 1.55, overflowWrap: "anywhere" }}>
            {test.title && test.kind !== "other" && <b>{test.title}. </b>}{test.detail}</Typography></Box>}
      {!test.ok && <BridgeRestart cid={cid} text={test.detail} />}
      {ins && !done && (ins.can === false
        ? <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.5 }}>{ins.why}</Typography>
        : <Button size="small" variant="outlined" disabled={busy} sx={{ mt: 0.75, fontSize: 11.5, textTransform: "none" }}
            startIcon={busy ? <CircularProgress size={12} /> : null}
            onClick={async () => {
              setBusy(true);
              try {
                const { data } = await api.post("/api/deps/install", { package: ins.package });
                setDone(`${data.name} is installed. Try it again.`);
              } catch (e) { setDone(e?.response?.data?.detail || `could not install ${ins.name}`); }
              setBusy(false);
            }}>{busy ? `Installing ${ins.name}…` : `Install ${ins.name}`}</Button>)}
      {done && <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.5 }}>{done}</Typography>}
    </Box>
  );
};

const CardLogo = ({ c }) => (
  <Box sx={{ width: 30, height: 30, borderRadius: 2, bgcolor: "var(--tq-inset, #e9e3d8)", flexShrink: 0, display: "flex", alignItems: "center", justifyContent: "center" }}>
    {c.channel === "cli" ? <TerminalIcon sx={{ fontSize: 17, color: "var(--tq-link, #55697a)" }} /> : <ChannelIcon channel={c.channel} sx={{ fontSize: 17 }} />}
  </Box>
);
// A CARD OPENED IS ONE BOX WITH ITS SETUP (the owner, 2026-12-30: "Card stays on top in half sized box while detail is below"): its logo, name and state head it, as wide
// as the shelf it came from. `aside`: the quiet way back to the others, at the head's end
export const OpenCard = ({ c, aside = null, children }) => (
  <Box component="section" aria-label={c.title} data-tq-card={c.key} data-tq-card-open="" sx={{ ...LAND, border: `1px solid ${BORDER}`, borderRadius: 2.5, bgcolor: PANEL }}>
    <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, px: { xs: 1.75, sm: 2.5 }, py: 1.5, borderBottom: `1px solid ${BORDER}` }}>
      <CardLogo c={c} />
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <Typography noWrap component="h3" data-tq-setup-label="" sx={{ color: INK, fontWeight: 600, fontSize: 15, lineHeight: "20px", m: 0 }}>{c.title}</Typography>
          <Box sx={{ width: 7, height: 7, borderRadius: "50%", bgcolor: connDot(c), flexShrink: 0 }} />
        </Box>
        <Typography noWrap title={c.desc} sx={{ color: FAINT, fontSize: 12, lineHeight: "18px" }}>{c.desc}</Typography>
      </Box>
      {aside}
    </Box>
    <Box sx={{ px: { xs: 1.75, sm: 2.5 }, py: 2 }}>{children}</Box>
  </Box>
);

// EVERY CARD THE SAME SIZE (the owner, 2026-10-01: "the size of the connection card gets bigger if connected ... keep the connector
// card the same size. check them all"): a connected card's 2px border and a one-line status against a two-line description made
// three heights on one wall. The border is always 1px - a live or failing card's extra weight is drawn INSIDE it, taking no room -
// the description always holds two lines, and being connected says so in a pill on the title line.
export const ConnCard = ({ c }) => {
  const st = CARD_STATE[connState(c)], extra = st.width - 1;
  const ring = extra > 0 ? `inset 0 0 0 ${extra}px ${st.border}` : "";
  const [, name, tail = ""] = /^(.+?)( \([^)]*\)| transcription| \/ Google Workspace)?$/.exec(c.title || "") || [null, c.title];
  return (
    <Box {...pressable(c.go, !c.planned)} data-tq-card={c.key} title={[tail && c.title, c.status].filter(Boolean).join(" · ").replace(/\s+/g, " ") || undefined}
      sx={{ ...FOCUS_RING, bgcolor: st.bg, border: `1px solid ${st.border}`, boxShadow: ring || "none", borderRadius: 2.5, p: 1.6, boxSizing: "border-box",
        opacity: c.planned ? 0.5 : connState(c) === "off" ? 0.85 : 1, cursor: c.planned ? "default" : "pointer",
        transition: "border-color .15s, box-shadow .15s",
        ...(c.planned ? {} : { "&:hover": { boxShadow: [ring, RISE].filter(Boolean).join(", ") } }) }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <CardLogo c={c} />
        {/* THE NAME STANDS WHOLE (2026-12-26: "Amazon (Seller Central &...", "North..." beside its pill): what does not fit beside it - its own brackets,
            then the pill its border and its line already say - drops to a second row this one does not show */}
        <Box sx={{ flex: 1, minWidth: 0, height: 20, overflow: "hidden", display: "flex", flexWrap: "wrap", alignItems: "center", alignContent: "flex-start", rowGap: 1 }}>
        {[name, tail].map((words, i) => words && (
          <Typography key={i} noWrap component="span" {...(i ? {} : { "data-tq-setup-label": "" })}
            sx={{ color: INK, fontWeight: 600, fontSize: 13, lineHeight: "20px", flex: "0 1 auto", maxWidth: "100%", whiteSpace: "pre",
              ...(name.length > 21 ? { letterSpacing: "-0.25px" } : {}) }}>{words}</Typography>
        ))}
        {c.ids?.length > 1 && (
          <Box component="span" data-tq-conn-count={c.ids.length} sx={{ flexShrink: 0, ml: "auto", px: 0.75, py: 0.1, borderRadius: 99, fontSize: 11, fontWeight: 600,
            lineHeight: 1.6, color: "var(--tq-link, #55697a)", bgcolor: "var(--tq-inset, #e9e3d8)" }}>{c.ids.length} connections</Box>
        )}
        {/* ...not under a heading that has said it already (Connected): there the name has the room */}
        {connState(c) === "on" && !c.plain && !c.said && (
          <Box component="span" data-tq-conn-pill sx={{ flexShrink: 0, ml: "auto", px: 0.75, py: 0.1, borderRadius: 99, fontSize: 11, fontWeight: 600,
            lineHeight: 1.6, color: "var(--tq-success, #47654a)", bgcolor: "var(--tq-inset, #e8efe6)", border: "1px solid var(--tq-border, #c9d8c5)" }}>Connected</Box>
        )}
        </Box>
        <Box sx={{ width: 7, height: 7, borderRadius: "50%", bgcolor: connDot(c), flexShrink: 0 }} />
        {c.remove && <CardRemove {...c.remove} />}
      </Box>
      <Typography sx={{ color: FAINT, fontSize: 11.5, lineHeight: 1.5, pt: 1, minHeight: "3em", boxSizing: "content-box", textWrap: "pretty", whiteSpace: "pre-line",
        display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
        {c.desc}
      </Typography>
    </Box>
  );
};

// THE SAME CARD IN PLAIN WORDS (`plain`, the first run's questions): "off · trigger + tool · 0/0 chat jids" is the catalogue's
// shorthand for someone who has set connections up before; a first-time owner gets the state itself (the owner, 2026-10-15)
// ...and what its first read did - how far back it went, how many it brought in - not only "Connected" (the owner, 2026-11-10: "it
// says connected but it's not going back"). channels._first_read keeps it on the card once that read moved the watermark.
const firstRead = (c) => { try { const f = JSON.parse(c.ConfigJson || "{}").first_read; return f ? ` · ${broughtLine(f.n || 0, f.hours || 0)}` : ""; } catch { return ""; } };
// IS IT CONNECTED is the server's to say, once (connectorcatalog.state, sent as State): the page read its own rules in six places, one a
// word list over the error text that missed Gmail's "invalid_grant" and said "Not answering" over a sign-in to do (2026-11-19)
export const connStateOf = (c) => c?.State?.state || "off";
const PLAIN_LIT = { connected: "on", off: "off", not_signed_in: "off" };
const litOf = (c) => PLAIN_LIT[connStateOf(c)] || "failing";
const plainState = (c) => { const st = c.State || { state: "off", line: "Not set up" };
  return [litOf(c), st.state === "connected" && c.LastSyncAt ? `Connected${firstRead(c)} · checked ${timeAgo(c.LastSyncAt)}` : st.line]; };

// A connector's card as the catalogue draws it - its status line said one way, wherever the card is shown (the first run's
// questions show these same cards: the owner, 2026-10-15, "Don't create new ui. keep the same as we have in connections")
export const connCardOf = (c, sources, go, plain = false) => {
  const m = META[c.Type] || {};
  const srcs = m.channel && m.channel !== "ai"
    ? sources.filter((s) => s.ConnectorId === c.ConnectorId) : null;   // owned, never channel-shared
  // 'notify' is retired (2026-10-02): a card saved with it still loads, it is just not a role any more
  const roles = String(c.Roles || "").split(",").filter((r) => r && r !== "notify");
  // ...the catalogue's own line, in plain words too (connectorCatalog.cardStatus) - and its state said, not read back out of those words
  const status = cardStatus(c, { roles, srcs, label: m.srcLabel || "sources", hasRead: Boolean(c.LastSyncAt && firstRead(c)), checked: c.LastSyncAt ? timeAgo(c.LastSyncAt) : "",
    keyNote: ["ollama", "local_whisper", "tinyasr"].includes(c.Type) ? "no key needed" : c.Type === "stt_server" ? "your own server" : "" });
  const [state, said] = plain ? plainState(c) : [litOf(c), status];
  // the product's own logo wins over the channel glyph: five AI cards sharing one sparkle,
  // or Jira and Linear both wearing 'boards', tells you nothing about which is which
  return { ...describe({ desc: said }, neverSetUp(c, srcs?.length) && lineOf(c.Type)), key: `c${c.ConnectorId}`, type: c.Type, title: c.Name, state, plain,
    channel: hasLogo(c.Type) ? c.Type : (m.channel || c.Type),
    haystack: `${c.Name} ${c.Type} ${m.desc || ""} ${(m.howto || []).join(" ")}`, go };
};
// the catalogue's wall of cards - one, two or three across
export const CardGrid = ({ children }) => (
  <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "repeat(2, minmax(0, 1fr))", xl: "repeat(3, minmax(0, 1fr))" }, gap: 1.5 }}>
    {children}
  </Box>
);

// The catalog's sections, named once: the rail reads them before `groups` is built (groups
// needs the loaded connectors), and they must stay in step.
const GROUP_TITLES = ["AI — agents & models", "AI — voice", "Email", "Messaging", "Social", "Agent tools", "Sign-ins", "Developer", "Project management",
  "Databases", "Cloud & infrastructure", "Corporate systems", "Markets & finance", "Wallets & onchain", "Observability", "Agentic web", "SEO", "Files & sheets", "Everything else"];
// planned types read as raw identifiers on a card ("sharepoint_list"), which looks unfinished
// in a way the feature is not. Named here; anything unnamed falls back to a de-underscored key.
const PLANNED_TITLES = { google_sheets: "Google Sheets", sharepoint_list: "SharePoint list",
  local_file: "File on this computer", graphql: "GraphQL",
  sqlite: "SQLite", gcp: "Google Cloud", kubernetes: "Kubernetes", grafana: "Grafana",
  elastic: "Elasticsearch", perplexity: "Perplexity", serpapi: "SerpAPI", browserbase: "Browserbase",
  netsuite: "NetSuite", sap: "SAP", workday: "Workday", adp: "ADP",
  epic: "Epic (EMR)", cerner: "Oracle Cerner (EMR)", careview: "Careview (EMR)" };
const KNOWN_PLANNED = [];
const PLACED = new Set(["graphql", "sqlite", "gcp", "kubernetes", "grafana", "elastic",
  "perplexity", "serpapi", "browserbase", "google_sheets", "sharepoint_list", "local_file",
  "netsuite", "sap", "workday", "adp", "epic", "cerner", "careview", "stooq"]);

const VoiceVocabulary = ({ onBack }) => {
  const [text, setText] = useState("");
  const [limit, setLimit] = useState(100);
  const [busy, setBusy] = useState(true);
  const [saved, setSaved] = useState("");
  const [err, setErr] = useState("");
  const [onServer, setOnServer] = useState("");   // what the server holds, to know when the box has unsaved edits
  const [genBusy, setGenBusy] = useState(false);
  const [genWhat, setGenWhat] = useState("");
  const [genEv, setGenEv] = useState(null);       // the receipts: what history was read, what the model kept
  const show = (data) => { const t = (data.terms || []).join("\n"); setText(t); setOnServer(t); setLimit(data.limit || 100); };
  useEffect(() => {
    let alive = true;
    api.get("/api/voice/vocabulary").then(({ data }) => { if (alive) { show(data); setBusy(false); } })
      .catch((e) => { if (alive) { setErr(e?.response?.data?.detail || "Could not load voice vocabulary"); setBusy(false); } });
    return () => { alive = false; };
  }, []);
  // same narration as Settings → Docs: poll while it runs so the button says what it is reading
  useEffect(() => {
    if (!genBusy) return undefined;
    const t = setInterval(async () => {
      try { setGenWhat((await api.get("/api/doc/generate/status")).data.what || ""); } catch { /* status is a nicety */ }
    }, 1200);
    return () => clearInterval(t);
  }, [genBusy]);
  const terms = text.split("\n").map((x) => x.trim()).filter(Boolean);
  const save = async () => {
    setBusy(true); setErr(""); setSaved("");
    try {
      const { data } = await api.put("/api/voice/vocabulary", { terms });
      show(data); setSaved(`${plural((data.terms || []).length, "shared term")} saved`);
    } catch (e) { setErr(e?.response?.data?.detail || "Could not save voice vocabulary"); }
    setBusy(false);
  };
  // history -> names, systems, acronyms (histgen.gen_vocabulary). Your edits in the box are saved
  // first so nothing typed is lost; your terms stay, the model's fill the room left.
  const generate = async () => {
    setGenBusy(true); setErr(""); setSaved(""); setGenEv(null); setGenWhat("starting…");
    try {
      if (text !== onServer) await api.put("/api/voice/vocabulary", { terms });
      const { data } = await api.post("/api/doc/vocabulary/generate");
      show((await api.get("/api/voice/vocabulary")).data); setSaved(`✓ ${data.detail}`);
      try { setGenEv((await api.get("/api/doc/generate/status")).data.evidence || null); } catch { /* receipts optional */ }
    } catch (e) { setErr(e?.response?.data?.detail || "Could not generate from history"); }
    setGenBusy(false); setGenWhat("");
  };
  return (
    <Box sx={{ maxWidth: 760, mx: "auto" }}>
      <Crumb section="Connections" onBack={onBack} title="Shared voice vocabulary" />
      <Typography variant="body2" sx={{ color: DIM, mb: 2, lineHeight: 1.7 }}>
        One list for every AI voice connector, browser mic and voice note. Add unusual names, acronyms, products and internal system terms;
        each active provider receives the same hints automatically. Hints improve recognition but never force words into a transcript.
        Generate from history reads who writes to you and what about, and adds the names a recogniser would get wrong - your own lines stay.
      </Typography>
      <Box sx={{ border: `1px solid ${BORDER}`, borderRadius: 2, bgcolor: PANEL, p: 2 }}>
        <TextField fullWidth multiline minRows={12} value={text} onChange={(e) => setText(e.target.value)} disabled={busy || genBusy}
          label="Words and phrases" placeholder={"Taskuary\nNorthwind\nPayworth\nTQ-0243"}
          helperText={`One term or phrase per line · up to ${limit} · 50 characters and 5 words per entry`} />
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, mt: 1.5 }}>
          <Typography variant="caption" sx={{ color: terms.length > limit ? "error.main" : FAINT }}>{terms.length}/{limit}</Typography>
          <Box sx={{ flex: 1 }} />
          <Button size="small" variant="outlined" onClick={generate} disabled={busy || genBusy || terms.length > limit}
            sx={{ fontSize: 11.5, textTransform: "none" }}
            startIcon={genBusy ? <CircularProgress size={12} /> : null}
            title="Read the last three months of mail - who writes, about what - and add the names, systems and acronyms a recogniser would misspell. Your own lines stay.">
            {genBusy ? (genWhat || "Reading what came in…") : "Generate from history"}
          </Button>
          <Button variant="contained" disableElevation onClick={save} disabled={busy || genBusy || terms.length > limit || text === onServer}>
            {busy ? "Saving…" : text === onServer ? "Saved" : "Save shared vocabulary"}
          </Button>
        </Box>
        {err && <Alert severity="error" sx={{ mt: 1.5 }}>{err}</Alert>}
        {saved && <Alert severity="success" sx={{ mt: 1.5 }}>{saved}</Alert>}
        {/* the receipts: what history was read and counted, so every added name traces back to your own mail */}
        {genEv?.length > 0 && (
          <Box sx={{ mt: 1.5, p: 1.25, bgcolor: "var(--tq-panel, #fff)", border: `1px solid ${BORDER}`, borderRadius: 2 }}>
            <Typography variant="caption" sx={{ color: DIM, fontWeight: 600, display: "block", mb: 0.5 }}>What it read</Typography>
            {genEv.map((l, i) => (
              <Typography key={i} variant="caption" component="div" sx={{ color: l.startsWith("  ") ? FAINT : DIM, whiteSpace: "pre-wrap", fontFamily: l.startsWith("  ") ? "monospace" : "inherit", fontSize: 11 }}>{l}</Typography>
            ))}
          </Box>
        )}
      </Box>
    </Box>
  );
};

function AlchemyWalletGuide({ onBack, onData }) {
  const [sid, setSid] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const saved = localStorage.getItem("tq-alchemy-wallet-shell");
    if (saved) api.get("/api/terminals", { params: { details: false } })
      .then(({ data }) => { if ((data.data || []).some((t) => t.sid === saved)) setSid(saved);
        else localStorage.removeItem("tq-alchemy-wallet-shell"); })
      .catch(() => localStorage.removeItem("tq-alchemy-wallet-shell"));
  }, []);
  const start = async () => {
    setBusy(true); setError("");
    try {
      const { data } = await api.post("/api/terminals", { rows: 32, cols: 110 });
      localStorage.setItem("tq-alchemy-wallet-shell", data.sid);
      setSid(data.sid);
    } catch (e) { setError(e?.response?.data?.detail || "could not open the terminal"); }
    setBusy(false);
  };
  const close = async () => {
    try { await api.delete(`/api/terminals/${encodeURIComponent(sid)}`); }
    catch (e) { if (e?.response?.status !== 404) { setError(e?.response?.data?.detail || "could not close the terminal"); return; } }
    localStorage.removeItem("tq-alchemy-wallet-shell");
    setSid("");
  };
  const at = useRows("setup");
  const command = (value) => <Box component="pre" sx={{ m: 0, mt: 0.6, p: 1.2, bgcolor: "var(--tq-inset, #f4f0e8)",
    border: `1px solid ${BORDER}`, borderRadius: 1.5, overflowX: "auto", fontSize: 12 }}>{value}</Box>;
  const steps = [
    ["Install the CLI (Node.js 22 or newer)", "npm i -g @alchemy/cli@latest"],
    ["Sign in to Alchemy", "alchemy auth login --device-code"],
    [<>Create the wallet in the <a href="https://dashboard.alchemy.com/products/agent-wallet/evm-wallet" target="_blank" rel="noreferrer">Alchemy Agent Wallets Dashboard</a>, then approve this computer</>,
      "alchemy wallet connect --mode session --instance-name taskuary"],
    ["Check the session and wallet address", "alchemy --json --no-interactive wallet status --verify\nalchemy --json --no-interactive wallet address"],
  ];
  return <Box sx={{ maxWidth: 760, mx: "auto" }}>
    <Crumb section="Connections" onBack={onBack} />
    <CardRows at={at} head={<CardHead logo={<CardLogo c={{ channel: "alchemy" }} />} name="Alchemy Agent Wallet" dot={DOT.off} state="Set up in a terminal"
      desc="Create the wallet in Alchemy’s Dashboard, then approve this computer. You can take that back in the Dashboard, and it puts no private key in Taskuary." />}
      rows={[
        { id: "setup", label: "Set it up", value: plural(steps.length, "step"), body: <>
          <Button variant="contained" disableElevation disabled={busy || !!sid} onClick={start} startIcon={<TerminalIcon sx={{ fontSize: 16 }} />}>
            {busy ? "Opening terminal…" : sid ? "Terminal open below" : "Set it up in terminal"}</Button>
          {error && <Alert severity="error" sx={{ mt: 1 }}>{error}</Alert>}
          <Fold open={!!sid}><Box sx={{ pt: 2 }}>
            <Box sx={{ display: "flex", alignItems: "center", mb: 0.7 }}>
              <Typography sx={{ fontWeight: 600, fontSize: 13.5, flex: 1 }}>Alchemy setup terminal</Typography>
              <Button size="small" onClick={close}>Close terminal</Button>
            </Box>
            {sid && <TerminalPane sid={sid} height={420} />}
          </Box></Fold>
          <Typography variant="body2" sx={{ color: DIM, mt: 2, mb: 1.5 }}>Run these in the terminal. Nothing is installed or created until you enter its command.</Typography>
          <Steps steps={steps.map(([what, cmd]) => <>{what}{command(cmd)}</>)} />
        </> },
        { id: "local", label: "Keep the keys on this computer instead", body: <Typography variant="body2" sx={{ color: DIM }}>
          Run <code>alchemy wallet connect --mode local</code> to make EVM and Solana key files here. Keep them private and backed up: whoever has them can sign for the wallet.</Typography> },
        { id: "data", label: "Its balances and history", value: "Alchemy card", body: <Button size="small" variant="outlined" onClick={onData}>Open Alchemy data connection</Button> },
      ]} />
  </Box>;
}

// `browse` (the assistant canvas, CanvasBrowse.jsx): draw the catalogue's groups, cards and one connector's detail through
// the canvas's frame instead of this tab's rail - same data, same cards, same detail, same controls.
export default function ConnectorsView({ onNavigate, browse = null, browseState = {}, onBrowseState = null }) {
  // a search handed in by whoever opened the page (setup's suggestions) lands in the box, where the owner can change it
  const asked = browseState?.q;
  const [connectors, setConnectors] = useState(null);
  const [sources, setSources] = useState([]);
  const [types, setTypes] = useState([]);
  const [q, setQ] = useState(asked || "");
  useEffect(() => { if (asked) setQ(asked); }, [asked]);
  const [group, setGroup] = useState(GROUP_TITLES[0]);   // which catalog section the rail has open
  const [open, setOpen] = useState(null);   // {kind:'channel',id} | {kind:'rtype',rtype,SourceId?} | {kind:'agents'}
  const [syncing, setSyncing] = useState(false);
  const [err, setErr] = useState("");
  const [clis, setClis] = useState(null);   // the CLIs (/api/cli/connections): what the AI CLI agents card says it is (cliCard.js)
  const [nOn, setNOn] = useState(null);     // "N connected", counted once by the server - the cards and the AI CLI agents (connectorcatalog.connected_count)
  const [clisOn, setClisOn] = useState(0);  // ...and how many of those are CLIs that start here: known with the cards, before `clis` is read
  const [local, setLocal] = useState(true); // This computer's one switch (presspolicy.THIS_COMPUTER), on by default
  useEffect(() => { readThisComputer().then(setLocal).catch(() => {}); }, []);

  const load = useCallback(async () => {
    try {
      const [c, s, t] = await Promise.all([api.get("/api/connectors"), api.get("/api/sources"), api.get("/api/report-types")]);
      setConnectors(c.data.data || []); setNOn(c.data.connected ?? null); setClisOn(c.data.clis || 0); setSources(s.data.data || []); setTypes(t.data.data || []);
    } catch (e) { setErr(e?.response?.data?.detail || "Failed to load connectors"); }
  }, []);
  useEffect(() => { load(); }, [load]);
  // ...read again whenever a card closes: connecting or disconnecting a CLI happens on its panel
  useEffect(() => { if (!open) api.get("/api/cli/connections").then(({ data }) => setClis(data.data || [])).catch(() => {}); }, [open]);
  // ...and the count with it: an agent connected on its page is one more connected, said when the page closes
  const wasOpen = useRef(open);
  useEffect(() => { if (!open && wasOpen.current) load(); wasOpen.current = open; }, [open, load]);

  const reports = sources.filter((x) => x.Channel === "report");
  const syncNow = async () => {
    setSyncing(true);
    try { await api.post("/api/ingest/poll"); setTimeout(() => { setSyncing(false); load(); }, 3000); }
    catch (e) { setSyncing(false); setErr(`Sync didn't start — ${plainError(e, "try again in a moment.")}`); }
  };

  const allOf = (type) => (connectors || []).filter((c) => c.Type === type);
  // Explicit cards travel by ConnectorId. A type-only deep link or credential reuse picks an
  // active instance first, then the original catalog row for backward compatibility.
  const byType = Object.fromEntries([...new Set((connectors || []).map((c) => c.Type))]
    .map((type) => [type, allOf(type).find((c) => c.Active) || allOf(type)[0]]));
  // #connector=<type> opens that card - the bell's Fix button lands here, and so can any link. #cli-agents opens the AI CLI agents
  // page, which is where the checklist's "Set up an AI" row goes: the agents page had no door of its own, only a button on this one.
  // THE CARD IS ASKED IN THE BROWSE STATE, not read from the address (the 2026-10-19 UI walk): this read the hash once, when the list
  // loaded, so a link followed with Connections already open opened nothing. `at` numbers the ask - the same link twice opens twice -
  // and the card opens in its section, so its Back returns to that section's list rather than to the bare landing.
  const want = browse ? String(browseState?.connector || "") : "", at = browseState?.at || 0;
  // THE FIRST STEP, LIT (the owner, 2026-10-20): a card opened by a link to its first step (&step=1) lights its Sign in / Connect or the first
  // box it needs, held in view
  const [stepAsk, setStepAsk] = useState(""), [scope, setScope] = useState(null);
  const [chatsAsk, setChatsAsk] = useState(null);       // #connector=whatsapp&chats=<name>: the Chats step open, that name searched
  useEffect(() => (stepAsk && scope ? lightStep(scope) : undefined), [stepAsk, scope]);
  const groupsRef = useRef([]), took = useRef("");
  // a page or a section asked from outside puts the open card down - the list it named is what was asked for
  useEffect(() => { if (browse && browseState?.open == null && !browseState?.connector) setOpen(null); }, [browseState?.open, browseState?.section, at]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const ask = `${want}|${at}`;
    if (!want || !connectors || took.current === ask) return;
    took.current = ask;
    const agents = want === "cli-agents";
    // ...A CONNECT LINK FOR ANOTHER PLACE OF THIS KIND (&add: outbound.connect_fix) opens the card that points there - else Add another's new card,
    // filled in with that place and how it signs in; its secret and its Test are his, on it
    if (!agents && browseState?.add && !/^\d+$/.test(want)) { addPlaced(want, browseState.add); return; }
    const direct = agents ? null : /^\d+$/.test(want) ? connectors.find((c) => c.ConnectorId === Number(want)) : byType[want];
    // ...and a link to one that has since been removed says so, rather than landing on the catalogue unexplained
    // ...over the list, not over the card that was open before it: that read as the missing one, under a crumb that named neither (verify, 2026-10-19)
    if (!agents && !direct) {
      setErr(`That connection (${want}) is not here any more - pick another, or add it again from its section.`);
      setOpen(null); onBrowseState?.({ ...browseState, open: null }); return;
    }
    const keys = agents ? ["agents"] : ["c", "d", "s"].map((p) => `${p}${direct.ConnectorId}`);
    const has = (c) => (c.keys || [c.key]).some((k) => keys.includes(k)), g = groupsRef.current.find((x) => x.cards.some(has));
    setErr(""); setOpen(agents ? { kind: "agents" } : { kind: "connector", id: direct.ConnectorId });
    if (!agents && browseState?.step) setStepAsk(ask);                  // its first step is lit (connectorStep)
    setChatsAsk(!agents && browseState?.chats != null ? { q: String(browseState.chats), at: ask } : null);
    onBrowseState?.({ ...browseState, section: g?.title ?? browseState.section ?? null, open: g?.cards.find(has)?.key ?? null });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [connectors, want, at]);

  async function addPlaced(type, add) {
    let card = placedCard(connectors, type, add);
    if (!card) {
      const base = cardNameFor(add) || `New ${oneOf(type) || type}`;
      try {
        let made = null;
        for (let i = 1; !made && i < 9; i += 1) {
          made = await api.post("/api/connectors", { Type: type, Name: i > 1 ? `${base} (${i})` : base, ConfigJson: JSON.stringify(add) })
            .then(({ data }) => data, (e) => { if (e?.response?.status !== 409) throw e; return null; });
        }
        await load();
        card = made && { ConnectorId: made.connectorId };
      } catch (e) { setErr(`The new card was not made - ${plainError(e, "try again in a moment.")}`); return; }
    }
    if (!card) { setErr("The new card was not made - a card of that name stands; open it from its section."); return; }
    // ...then opened as any card asked by its number is - in its section, its Back to that list
    setErr(""); setOpen({ kind: "connector", id: card.ConnectorId });
    onBrowseState?.({ ...browseState, add: null, connector: String(card.ConnectorId), at: (browseState?.at || 0) + 1 });
  }

  if (!connectors) return err
    ? <Alert severity="error" sx={{ m: 2 }} action={<Button color="inherit" onClick={() => { setErr(""); load(); }}>Retry</Button>}>{err}</Alert>
    : <CircularProgress size={22} sx={{ m: 4 }} />;

  // back to the list: the tab's own state, and the canvas's line when it is browsing
  const back = () => { setOpen(null); onBrowseState?.({ ...browseState, open: null, connector: "" }); };
  const conn = open?.kind === "connector" ? connectors.find((c) => c.ConnectorId === open.id) : null;
  const shared = conn ? { conn, reload: load, onBack: back, onCreated: (id) => setOpen({ kind: "connector", id }) } : null;
  const page = open?.kind === "agents" ? <CliConnectionsPage onBack={back} />
    : open?.kind === "builtin-voice" ? <BuiltinVoice onBack={back} />
    : open?.kind === "this-computer" ? <ThisComputer onBack={back} onChanged={setLocal} />
    : open?.kind === "voice-vocabulary" ? <VoiceVocabulary onBack={back} />
    : open?.kind === "signins" ? <SavedSignins />
    : open?.kind === "alchemy-wallet" ? <AlchemyWalletGuide onBack={back}
      onData={() => { const c = byType.alchemy; if (c) setOpen({ kind: "connector", id: c.ConnectorId }); }} />
    : !conn ? null
    : <ConnectionCard key={conn.ConnectorId} {...shared} sources={sources} byType={byType} onNavigate={onNavigate} chatsAsk={chatsAsk} />;
  // ...and A SYSTEM WITH TWO WAYS IN offers both, at the top of its one card (connectorCatalog.oneCardPerSystem; the owner, 2026-11-10: "it's mcp
  // vs api for cards. there should be 2 options"): its own connector and its vendor's MCP server, each with its own setup and state, either or both
  const ways = waysOf(conn, byType);
  const detail = page && <AgentsDoor.Provider value={() => setOpen({ kind: "agents" })}><Box ref={setScope} data-tq-connector-scope="">
    {/* THE WAY BACK IS ON TOP, over a card's API, MCP and CLI tabs: under them it sat between two boxes, and the CLI tab had none */}
    {conn && <Box sx={{ maxWidth: 760, mx: "auto" }}><Crumb section="Connections" onBack={back} /></Box>}
    <ConnectionTabs conn={conn} ways={ways} connectors={connectors} sources={sources}
      onRoute={async (repo, connector_id, previous) => {
        await api.post("/api/github/route", { repo, connector_id, previous });
        await load();
      }}
      onSelect={(id) => setOpen({ kind: "connector", id })}>{page}</ConnectionTabs>
  </Box></AgentsDoor.Provider>;
  if (!browse) {
    if (detail) return detail;
    if (open?.kind === "connector") return null;
  }

  /* ── landing: searchable grouped catalog ── */
  // ...a card with anything saved on it carries its Remove on its face (CardRemove); a blank catalogue card has nothing to remove
  const removable = (c) => !!(c.Active || c.HasSecret || c.LastSyncAt || c.LastError || sources.some((s) => s.ConnectorId === c.ConnectorId));
  const sysOf = (t) => CATALOGUE.find((x) => x.type === t)?.title || DATA_META[t]?.title;
  const chanCard = (c) => ({ ...connCardOf(c, sources, () => setOpen({ kind: "connector", id: c.ConnectorId })), id: c.ConnectorId, sys: sysOf(c.Type),
    remove: removable(c) ? { conn: c, channel: META[c.Type]?.channel || "", reload: load } : null });
  // three shapes of card, said once instead of inline in five groups
  const reportConfigs = reports.map((report) => parse(report.ConfigJson));
  const usesOf = (c, types) => reportUses(reportConfigs, types, c.ConnectorId, byType[c.Type]?.ConnectorId);
  const dataDesc = (c, rtype) => dataStatus(c, { uses: usesOf(c, [rtype]), about: lineOf(c.Type) });
  const dataCards = (keys) => keys.flatMap((t) => allOf(t).filter(() => DATA_META[t]).map((c) => {
    const dm = DATA_META[t];
    const uses = usesOf(c, dm.types);
    return { key: `d${c.ConnectorId}`, id: c.ConnectorId, sys: dm.title, title: c.Name, channel: t, state: litOf(c),
      ...describe({ desc: dataStatus(c, { uses, about: lineOf(t), tag: dm.tag }) }, neverSetUp(c, uses) && lineOf(t)),
      haystack: `${dm.title} ${t} ${dm.desc} ${dm.types.join(" ")} ` + dm.howto.join(" "),
      go: () => setOpen({ kind: "connector", id: c.ConnectorId }), remove: removable(c) ? { conn: c, channel: "data", reload: load } : null };
  }));
  const channelCards = (keys) => keys.flatMap((t) => allOf(t).map(chanCard));
  const specialCards = (type, title, rtype, haystack, desc = (c) => dataDesc(c, rtype)) => allOf(type).map((c) => ({
    // ...named for the system, never for the road to it (the owner, 2026-11-10): a card seeded as "Airtable MCP" reads "Airtable"
    key: `s${c.ConnectorId}`, id: c.ConnectorId, sys: title, title: String(c.Name || title).replace(/\s+MCP$/i, ""), channel: type,
    ...describe({ desc: desc(c), state: type === "video_use" ? (c.Active ? "on" : "off") : litOf(c) }, neverSetUp(c, rtype && usesOf(c, [rtype])) && lineOf(type)), haystack,
    go: () => setOpen({ kind: "connector", id: c.ConnectorId }),
    // ...and these carry it too (the owner, 2026-11-06): SQL Server, remote Windows, Agent Desktop and Reason Network had Remove only on
    // their own page - the same channel the page's own Remove says (MssqlDetail, WinrmDetail: data)
    remove: removable(c) ? { conn: c, channel: type === "mssql" || type === "winrm" ? "data" : "", reload: load } : null,
  }));
  const planned = types.filter((t) => t.status === "planned").map((t) => t.type);
  // `rest` catches whatever the server starts advertising that this file has not been taught
  // about yet, so a new planned type never silently vanishes from the catalog
  const plannedCards = (keys, rest = false) => (rest ? planned.filter((t) => !PLACED.has(t)) : keys.filter((t) => planned.includes(t)))
    .map((t) => ({ key: `p${t}`, title: PLANNED_TITLES[t] || t.replace(/_/g, " "), desc: "planned",
      channel: t, haystack: `${t} planned`, planned: true }));
  // a mailbox preset not yet made into a card: one press makes an IMAP card with its servers filled in, and opens it
  const presetCards = (types) => presetsLeft(types, connectors).map((t) => ({
    key: `preset-${t}`, title: PRESETS[t].title, desc: lineOf(t), channel: "email",
    haystack: `${t} ${PRESETS[t].title} ${PRESETS[t].desc} ${(PRESETS[t].match || []).join(" ")} imap email mail`,
    go: async () => {
      try { const { data } = await api.post("/api/connectors", presetBody(t)); await load(); setOpen({ kind: "connector", id: data.connectorId }); }
      catch { const c = (connectors || []).find((x) => x.Type === PRESETS[t].preset.type && x.Name === PRESETS[t].title); if (c) setOpen({ kind: "connector", id: c.ConnectorId }); }
    } }));
  // a vendor's own MCP server (remotemcp.py): a catalogue row with an `mcp` url is a working card in its group, then the planned ones
  const catalogCards = (category) => [
    // ...the sources where work waits on you elsewhere (waiting.py), each in its catalogue group
    ...channelCards(waitingIn(category)),
    // ...and a vendor's REST API read with a key (apireads.json), in its own catalogue group
    ...dataCards(READ_TYPES.filter((t) => !META[t] && CATALOGUE.find((c) => c.type === t)?.group === category)),    // a source too: drawn as its channel card
    ...CATALOGUE.filter((c) => c.mcp && c.group === category).flatMap((c) =>
      specialCards(c.type, c.title, "", `${c.type} ${c.title} ${c.desc} ${(c.match || []).join(" ")} mcp agent tools`, toolDesc)),
    ...plannedFor(category).map((c) => ({
      key: `catalog-${c.type}`, title: c.title, desc: `planned — ${c.desc}`, channel: c.type,
      haystack: `${c.type} ${c.title} ${c.desc} planned`, planned: true,
    }))];

  const groups = oneCardPerSystem(oneCardPerType(onceEach([
    { title: "AI — agents & models", cards: [
      { key: "agents", title: noun("cli_agents"), desc: lineOf("agents"),
        channel: "cli", haystack: "ai cli agents claude codex qwen 通义千问 opencode deepseek 深度求索 kimi moonshot 月之暗面 glm 智谱 minimax gemini command args resume", go: () => setOpen({ kind: "agents" }),
        ...(clis ? cliCardOf(clis) : clisOn ? { state: "on" } : {}) },
      ...channelCards(AI_SHELF),
      ...catalogCards("AI — agents & models"),
    ]},
    // speech to text: voice notes on the chat channels arrive as text, and the prompt boxes get a mic
    { title: "AI — voice",
      // what happens with NO card here is not visible anywhere else, and it looked like something was missing
      note: "Without a card here the mic still works where a voice is found: in Edge or Chrome it uses the browser's own recognition at once, and in the Taskuary window on Windows it uses Windows' own dictation (on this computer, no key) — free, live microphone only. With neither it shows crossed out. Voice notes on WhatsApp/Telegram land marked not transcribed, with a Transcribe button for later. A card is what transcribes a voice-note file on the server. Free choices: Groq (free tier) or Local Whisper (no key, on this machine). Edge's voices are text-to-speech — the other direction.",
      cards: [
        // ...a page to set things on, not a connection: no Connected ring (it wore one, read off a line that never said "off")
        { key: "builtin-voice", title: "Windows / browser voice", channel: "ai", guide: true,
          desc: lineOf("builtin-voice"),
          haystack: "windows browser edge chrome built in speech microphone dictation voice",
          go: () => setOpen({ kind: "builtin-voice" }) },
        { key: "voice-vocabulary", title: "Shared voice vocabulary", channel: "ai", guide: true,
          desc: lineOf("voice-vocabulary"),
          haystack: "custom shared voice vocabulary words phrases domain names acronyms",
          go: () => setOpen({ kind: "voice-vocabulary" }) },
        ...channelCards(["gemini_stt", "groq_stt", "openai_stt", "deepgram", "elevenlabs_stt", "assemblyai", "speechmatics", "gladia", "azure_speech",
          "amazon_transcribe", "stt_server", "tinyasr", "local_whisper"]),
        ...catalogCards("AI — voice"),
      ] },
    // a picture when something asks for one: an agent drawing a diagram for a report, or the
    // assistant illustrating a reply. No poll and no trigger - it draws when called.
    { title: "AI — images",
      note: "Without a card here, nothing can draw. With one, an agent asked for a picture generates it and files it on the task, where the timeline shows it inline. Replicate reaches the most models for one token; a local OpenAI-compatible server costs nothing and keeps the prompt on this machine.",
      cards: [
        ...channelCards(["openai_image", "azure_openai_image", "gemini_image", "stability_image",
          "openrouter_image", "replicate_image", "xai_image", "image_server"]),
        ...catalogCards("AI — images"),
      ] },
    // video for the agents (videotools.py): clips from a key card, and editors that live in the agent CLI as MCP servers or skills
    { title: "AI — video",
      note: "Runway and Kling make a clip from a sentence with a key on their card. Descript, InVideo, Vidova and OpusClip are the vendor's own MCP server, added to Claude Code or Codex - press Sign in on the card once. video-use is a Claude Code skill that edits video files on this computer.",
      cards: [
        ...channelCards(["runway_image", "kling"]),
        ...catalogCards("AI — video"),
        ...specialCards("video_use", "video-use", "", "video-use video use browser use skill ffmpeg elevenlabs cut edit", toolDesc),
      ] },
    // mail and chat are different jobs: one group held nine cards and read as a wall
    { title: "Email", cards: [...channelCards(["outlook", "gmail", "imap"]),
      ...presetCards(["fastmail", "yahoo_mail", "proton_mail", "exchange"]), ...catalogCards("Email")] },
    { title: "Messaging", cards: [...dataCards(["slack_bot", "teams_bot"]), ...channelCards(["teams", "slack", "telegram", "whatsapp", "imessage", "discord",
        "mattermost", "rocketchat", "matrix", "google_chat", "zulip", "signal"]), ...catalogCards("Messaging")] },
    /* Publishing under your own name is neither a channel nor a data source: nothing arrives
       from here, and the only verb is "post". It gets its own shelf so the Messaging group
       keeps meaning "things that talk to you". */
    { title: "Social", cards: [...dataCards(["linkedin", "bluesky", "mastodon"]), ...channelCards(["discourse", "reddit", "youtube", "instagram", "facebook_pages", "x", "wordpress"]), ...catalogCards("Social")] },
    /* Not a data source and not a channel: these give an AGENT reach. A Zoho card means
       "Taskuary can see this system of ours"; a card here means "an agent can reach outward
       through this". Different question, different shelf. */
    { title: "Agent tools", cards: [
      // ...what agents may reach on this computer: one switch, on by default (ThisComputer.jsx) - a reach of the agents', not an AI
      { key: "this-computer", type: "this_computer", title: "This computer", desc: thisComputerDesc(local), state: local ? "on" : "off", plain: true, channel: "cli",
        haystack: "this computer local machine files folders read access agents permissions sandbox", go: () => setOpen({ kind: "this-computer" }) },
      ...dataCards(["treg", "monid"]),
      // teammates' coding agents and the owner's, messaging each other - the owner's own install, found here (ReasonNetwork.jsx)
      ...specialCards("reason_network", "Reason Network", "", "reason network teammates coding agents peer to peer messages trusted people",
        (c) => (c.Active ? "on · only the people you trust reach your agents" : "off · teammates' agents and yours, peer to peer")),
      // the owner's desktop apps through their accessibility tree - Vercel's agent-desktop, off until the owner turns it on (agentdesktop.py)
      ...specialCards("agent_desktop", "Agent Desktop", "", "agent desktop agent-desktop vercel desktop apps windows computer use accessibility",
        (c) => (c.Active ? "on · agents use your apps; what can't be undone waits" : "off · your agents leave desktop apps alone")),
      ...catalogCards("Agent tools")] },
    /* THE SIGN-INS A SYSTEM NEEDS, kept ahead of time (the owner, 2026-11-03): one place for every site an agent signs into in its browser -
       the vault's own list and form (SavedSignins), the same one Settings > Agent permissions shows */
    { title: "Sign-ins", note: "Sites an agent signs into in its browser. Taskuary types a saved sign-in into the site's own page; the agent never sees it.",
      cards: [{ key: "signins", title: "Saved sign-ins", guide: true, desc: lineOf("signins"),
        haystack: schema.panels["panel:signins"].words,
        go: () => setOpen({ kind: "signins" }) }] },
    { title: "Developer", cards: [...channelCards(["github", "gitlab", "azdo", "bitbucket", "sentry", "pagerduty"]), ...catalogCards("Developer")] },
    { title: "Project management", cards: [...channelCards(["jira", "asana", "monday", "clickup", "todoist", "linear", "trello", "notion",
      "shortcut", "wrike", "ms_planner", "smartsheet", "airtable", "github_projects", "zendesk", "freshdesk", "intercom"]), ...catalogCards("Project management")] },
    /* One "Data connections" bucket held eleven cards that have nothing to do with each
       other - a SQL server, a log store and a web-search API are three different jobs, and a
       rail entry saying "11" tells you nothing about which one you came for. Split by what
       the thing IS, and the planned cards land in the group they will belong to rather than
       all together at the bottom. */
    { title: "Databases", cards: [
      ...specialCards("mssql", "Microsoft SQL Server", "mssql",
        "microsoft sql server mssql connection windows auth " + MSSQL_HOWTO.join(" ")),
      ...dataCards(["postgresql", "mysql", "clickhouse", "snowflake", "bigquery", "cockroachdb", "oracle", "duckdb", "dynamodb", "mongodb", "redis", "neo4j", "database"]),
      ...plannedCards(["graphql", "sqlite"]), ...catalogCards("Databases"),
    ]},
    { title: "Cloud & infrastructure", cards: [
      ...dataCards(["aws", "azure"]),
      ...specialCards("winrm", "Remote Windows (WinRM)", "winrm",
        "remote windows winrm rdp powershell remoting nwweb01 " + WINRM_HOWTO.join(" ")),
      ...catalogCards("Cloud & infrastructure"),
    ]},
    { title: "Corporate systems", cards: [
      ...channelCards(["servicenow"]),
      ...dataCards(["intacct", "quickbooks", "zoho_invoice", "amazon_sp", "stripe"]),
      ...catalogCards("Corporate systems"),
    ]},
    { title: "Markets & finance", cards: [
      ...dataCards(["simplefin", "teller", "yahoo", "coingecko", "alchemy", "frankfurter", "sec_edgar", "screen",
        // these eight were reachable from the Reports tab and from nowhere else - the key had no
        // card to live on, so every report built on them failed with nothing to click (2026-09-22)
        "fred", "twelvedata", "alphavantage", "finnhub", "polygon", "tiingo", "fmp", "alpaca", "marketstack", "eodhd",
        "robinhood"]),
      ...plannedCards(["stooq"]),
      ...catalogCards("Markets & finance"),
    ]},
    { title: "Wallets & onchain", cards: [
      { key: "alchemy-wallet", title: "Alchemy Agent Wallet", channel: "alchemy", guide: true,
        desc: lineOf("alchemy-wallet"),
        haystack: "alchemy wallet agent wallet cli create connect session local evm solana",
        go: () => setOpen({ kind: "alchemy-wallet" }) },
    ]},
    { title: "Observability", cards: [...dataCards(["prometheus", "datadog"]), ...catalogCards("Observability")] },
    // the web as a source: one REST call and a key each. What is deliberately NOT here is
    // anything that drives a browser - logging in, clicking - which needs CDP, not an API.
    { title: "Agentic web", cards: [...dataCards(["exa", "tavily", "brave_search", "serpapi", "serper", "reader", "firecrawl", "scrapingbee", "apify"]), ...catalogCards("Agentic web")] },
    { title: "SEO", cards: catalogCards("SEO") },
    { title: "Files & sheets", cards: [...dataCards(["knowledge", "handbook", "sharepoint", "google_sheets", "smb_file", "sftp", "obsidian"]),
      ...catalogCards("Files & sheets")] },
    { title: "Everything else", cards: [...channelCards(["calendly", "shopify", "woocommerce", "bigcommerce", "shipstation", "square", "paypal", "twilio"]), ...catalogCards("Everything else"), ...plannedCards(KNOWN_PLANNED, true)] },
 ])));
  const pageWords = connectionWords(groups), said = readWords(q, pageWords), asking = !!said.plain || said.on.length > 0;
  const hits = (said.plain ? matchCards(groups, said.plain) : asking ? groups.flatMap((g) => g.cards.map((c) => ({ ...c, crumb: g.title }))) : []).filter((c) => passes(said.on, c));
  // WORDS TYPED PUT THE OPEN CARD DOWN (the owner, 2026-10-21: "link" typed over the open LinkedIn card, and the page went on
  // showing that card and the section chips - the matches are only ever drawn with no card open, so none showed)
  const search = (v) => { setQ(v); if (v.trim() && open) back(); };

  groupsRef.current = groups;
  const shown = groups.find((g) => g.title === group) || groups[0];

  // the saved sign-ins, opened from a search that found no card (NoCard): its section and card in the canvas, its panel on the tab
  const toSignins = () => { setQ(""); setOpen({ kind: "signins" }); onBrowseState?.({ section: "Sign-ins", open: "signins" }); };

  if (browse) {
    const all = groups.flatMap((g) => g.cards);
    const connected = nOn ?? connectors.filter((c) => connStateOf(c) === "connected").length;
    const openCard = all.find((c) => c.key === browseState.open);
    const shelves = connectedFirst(groups);
    const sec = sectionOr(browseState.section, shelves.map((g) => g.title));
    const inSection = asking ? hits : (shelves.find((g) => g.title === sec)?.cards || []);
    return browse({
      title: "Connections",
      summary: browseSummary(connected, all),
      sections: shelves.map((g) => ({ key: g.title, label: sectionName(g.title), n: g.cards.length || null })),
      section: asking ? "" : sec,
      onSection: (key) => { setQ(""); setOpen(null); onBrowseState?.({ section: key, open: null }); },
      note: err || (asking ? "" : groups.find((g) => g.title === sec)?.note || ""),
      // ...the card opened names its connector, so the address can (canvasLinks.hashFor) - a guide card has none and is its section's
      cards: inSection.map((c) => ({ key: c.key, node: <ConnCard c={{ ...c, said: !asking && sec === CONNECTED, go: c.go && (() => { c.go();
        onBrowseState?.({ ...browseState, section: asking ? c.crumb || sec : sec, open: c.key,
          connector: c.key === "agents" ? "cli-agents" : /^[cds](\d+)$/.exec(c.key)?.[1] || "" }); }) }} /> })),
      detail, openKey: browseState.open || (conn ? `c${conn.ConnectorId}` : ""),
      openLabel: openCard ? `the ${openCard.title} connector card (Connections), ${{ on: "connected: ", failing: "needs attention: " }[cardState(openCard)] || ""}${(openCard.status || openCard.desc || "").replace(/\s+/g, " ")}` : conn ? `the ${conn.Name} connector card (Connections)` : "",
      search: <BrowseSearch name="Search connectors" value={q} onChange={search} words={pageWords} />,
      query: asking ? q : "", plain: said.plain, empty: "Nothing in this section yet.", noneAction: said.plain ? <NoCard center q={said.plain} onSignins={toSignins} /> : null,
      // a card removed is gone, and the page back on the list: its Undo stands here (RemoveConnection)
      tools: <UndoLine kinds={["connection"]} onRestored={load} sx={{ mt: 1.25, mb: 0 }} />,
    });
  }

  return (
    <SideRail title="Connections" q={q} setQ={search}
      placeholder="Search connectors…"
      items={groups.map((g) => ({ key: g.title, label: sectionName(g.title), n: g.cards.length || null }))}
      value={group} onChange={setGroup}
      note="Keys and connection settings are stored locally, in the same SQLite file as your tasks.">
      {err && <Alert severity="error" onClose={() => setErr("")} sx={{ mb: 1.5 }}>{err}</Alert>}
      <UndoLine kinds={["connection"]} onRestored={load} />
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, mb: 2 }}>
        <Typography sx={{ color: INK, fontWeight: 600, fontSize: 15, flex: 1, minWidth: 0 }} noWrap>
          {q ? `Matches for “${q}”` : sectionName(shown.title)}
        </Typography>
        <Button size="small" variant="contained" disableElevation onClick={syncNow} disabled={syncing}
          startIcon={syncing ? <CircularProgress size={12} sx={{ color: "#fff" }} /> : <SyncIcon sx={{ fontSize: 15 }} />}>
          {syncing ? "Syncing…" : btnLabel("sync_now")}
        </Button>
      </Box>

      {q ? (
        <Box>
          {!hits.length ? <><Empty>{nothingMatches(q, "Connections")}</Empty><Box sx={{ mt: 1 }}><NoCard center q={q} onSignins={toSignins} /></Box></> : (
            <>
              <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 1 }}>
                {hits.length} {hits.length === 1 ? "result" : "results"}
              </Typography>
              <CardGrid>{hits.map((r) => <ConnCard key={r.key} c={r} />)}</CardGrid>
            </>
          )}
        </Box>
      ) : (
        <>
          {shown.note && (
            <Typography variant="body2" sx={{ color: DIM, mb: 1.5, maxWidth: 860, lineHeight: 1.55 }}>{shown.note}</Typography>
          )}
          <CardGrid>{shown.cards.map((c) => <ConnCard key={c.key} c={c} />)}</CardGrid>
        </>
      )}
    </SideRail>
  );
}

/* Every catalog card is an instance. Its name is the human-facing identity used everywhere
   Taskuary lists it; Add another creates a clean instance of the same connector type, and says what it adds (oneOf: "Add another
   Outlook mailbox") - a card that is one by nature (WhatsApp's paired phone, this Mac's Messages) draws none.
   `addOnly`: setup's simple card has no name to edit, only the door to a second mailbox of the same kind - a second
   Outlook account had no way in there at all (the owner, 2026-10-20: "I only see a way to connect one"). */
function ConnectorIdentity({ conn, reload, onCreated, addOnly = false }) {
  const [name, setName] = useState(conn.Name || "");
  const [adding, setAdding] = useState(false);
  const [newName, setNewName] = useState("");
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [named, setNamed] = useState(null);       // the name's own tick (ConnectorDraft.jsx Tick)
  useEffect(() => setName(conn.Name || ""), [conn.Name]);
  const one = oneOf(conn.Type);
  // ...ONLY ONCE THIS ONE IS CONNECTED (the setup sweep, 2026-10-28): "Add another Outlook mailbox" under a first one not yet signed in
  // offered a second before there was a first
  // ...signed in once, by the server's state (connectorcatalog.state): failing or signed out is still a first one there
  const connected = ["connected", "failing", "signed_out"].includes(connStateOf(conn));
  // THE NAME SAVES ITSELF (the owner, 2026-11-05): once the typing pauses, or the box is left - a blank one is never saved
  const rename = async () => {
    clearTimeout(renameAt.current);
    const value = name.trim();
    if (value === conn.Name) return;
    if (!value) { setNamed({ state: "error", why: "a connection needs a name" }); return; }
    setNamed({ state: "saving" });
    try { await api.post("/api/connectors", { ConnectorId: conn.ConnectorId, Name: value }); setNamed({ state: "saved", at: Date.now() }); await reload(); }
    catch (e) { setNamed({ state: "error", why: e?.response?.data?.detail || "could not rename the connector" }); }
  };
  const renameAt = useRef(null);
  useEffect(() => {
    if (name.trim() === (conn.Name || "")) return undefined;
    renameAt.current = setTimeout(rename, 900); return () => clearTimeout(renameAt.current);
  }, [name]);   // eslint-disable-line react-hooks/exhaustive-deps
  const add = async () => {
    const value = newName.trim();
    if (!value) return;
    setBusy("add"); setErr("");
    try {
      const { data } = await api.post("/api/connectors", { Type: conn.Type, Name: value });
      await reload(); onCreated?.(data.connectorId);
    } catch (e) { setErr(e?.response?.data?.detail || "could not add the connector"); }
    setBusy("");
  };
  if (addOnly) return !one || !connected ? null : (
    <Box data-tq-add-another={conn.Type} sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
      {!adding ? <Button size="small" startIcon={<AddIcon sx={{ fontSize: 14 }} />} onClick={() => setAdding(true)}>Add another {one}</Button>
        : <>
          <TextField size="small" autoFocus label={`Name of the new ${one}`} value={newName}
            onChange={(e) => setNewName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") add(); }}
            sx={{ bgcolor: "var(--tq-panel, #fff)", minWidth: 240 }} />
          <Button size="small" variant="contained" disableElevation disabled={busy === "add" || !newName.trim()}
            onClick={add}>{busy === "add" ? "Adding…" : "Add"}</Button>
          <Button size="small" onClick={() => { setAdding(false); setNewName(""); setErr(""); }}>Cancel</Button>
        </>}
      {err && <Alert severity="error" sx={{ width: "100%" }}>{err}</Alert>}
    </Box>);
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 2, maxWidth: 460, pt: 0.75 }}>
      <Box sx={{ display: "flex", alignItems: "center" }}>
        <TextField size="small" fullWidth label="Connection name" value={name} onChange={(e) => setName(e.target.value)} onBlur={rename}
          onKeyDown={(e) => { if (e.key === "Enter") rename(); }} sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
        <Tick st={named} />
      </Box>
      <AccountProfile conn={conn} reload={reload} />
    </Box>
  );
}

/* The second door to a skill (docs/beyond-code.md): the card is where you look for "what does
   this thing do for us", so it lists every skill whose `uses:` line names this connection, and
   opens each on Reports → Skills (#skill=<slug>), where the words are edited. */
function useSkills(type) {
  const [books, setBooks] = useState(null);
  useEffect(() => {
    let live = true;
    api.get("/api/skills").then(({ data }) => { if (live) setBooks((data.data || []).filter((b) => (b.uses || []).includes(type))); })
      .catch(() => { if (live) setBooks([]); });
    return () => { live = false; };
  }, [type]);
  return books;
}
function CardSkills({ type, books }) {
  const go = (slug) => { openAppLink(`skill=${slug}`); };
  return (
    <Box>
      {!books?.length && <Typography variant="body2" sx={{ color: DIM, maxWidth: 620 }}>
        The first time an agent finishes a job with this connection, it drafts a skill from it for you to approve. The next job like it runs on that.</Typography>}
      {(books || []).map((b) => (
        <Box key={b.slug} component="button" type="button" onClick={() => go(b.slug)} sx={{ all: "unset", boxSizing: "border-box", width: "100%", display: "flex", alignItems: "baseline", gap: 1, py: 0.75,
          cursor: "pointer", "&:hover .pb-t, &:focus-visible .pb-t": { textDecoration: "underline" } }}>
          <Typography className="pb-t" variant="body2" sx={{ color: INK, fontWeight: 600, whiteSpace: "nowrap" }}>{b.title}</Typography>
          <Typography variant="caption" sx={{ color: FAINT }} noWrap>{b.description}</Typography>
        </Box>
      ))}
      <Button size="small" variant="outlined" startIcon={<AddIcon sx={{ fontSize: 15 }} />} onClick={() => go(`new:${type}`)} sx={{ mt: 1.25 }}>New skill</Button>
    </Box>
  );
}

// EVERY CONNECTION'S PAGE IS THIS ONE (the owner, 2026-12-31): the way back, its setup or its guide, the head with its state and switch, the note on what stands in its way,
// its rows, and at the foot what is seldom pressed. A kind of card brings its own rows; it never draws a page of its own.
// `flip`: {on, set, off, why} - its switch, drawn once there is something to switch. `trouble`/`fix`/`onFix`: the note and its press. `bare`: in the first run, which has its own head
function CardPage({ conn, reload, onBack, onCreated, desc = "", guide = [], agent = null, at, rows, flip = null, trouble = null, noteOpen = true, fix = null, onFix, fixing = false,
  st = null, bare = false, lead = null, foot = null, below = null, channel = "", skills = true, state = "" }) {
  const books = useSkills(conn.Type), once = connStateOf(conn) === "connected";
  // HOW TO SET IT UP is beside the sign-in while there is one to do, and after everything else once it is done
  const how = !!(guide?.length || typeof guide === "function") && { id: "guide", label: "How to set it up", value: guide.length ? plural(guide.length, "step") : "",
    body: <>{typeof guide === "function" ? guide() : <Steps steps={guide} conn={conn} />}{agent && <AgentSteps steps={agent} conn={conn} />}</> };
  const [first, ...others] = rows.filter(Boolean);
  const all = [first, !once && how, ...others, once && how, ...(bare ? [] : [skills && { id: "skills", label: "Skills", value: books === null ? "" : books.length ? plural(books.length, "skill") : "None yet", body: <CardSkills type={conn.Type} books={books} /> },
    { id: "name", label: "Name", value: conn.Name, body: <ConnectorIdentity conn={conn} reload={reload} /> }])];
  const note = <CardNote trouble={trouble} open={noteOpen}>
    {trouble && namesRestart(conn.LastError) ? <BridgeRestart cid={conn.ConnectorId} text={conn.LastError} flush />
      : fix && <Button size="small" variant="outlined" data-tq-fix={fix.does} disabled={fixing} onClick={onFix}
        startIcon={fixing ? <CircularProgress size={12} color="inherit" /> : null}>{fixing ? "Checking…" : fix.label}</Button>}</CardNote>;
  const head = !bare && <CardHead logo={<CardLogo c={{ channel: conn.Type }} />} name={conn.Name} desc={desc} dot={DOT[connStateOf(conn)] || DOT.off}
    state={state || headState(conn, conn.LastSyncAt ? timeAgo(conn.LastSyncAt) : "")} action={flip && (
      <Box component="label" title={flip.why || undefined} sx={{ display: "flex", alignItems: "center", gap: 0.75, flexShrink: 0, cursor: flip.off ? "default" : "pointer", fontSize: 13, color: DIM }}>
        <Box component="span" sx={{ display: { xs: "none", sm: "inline" } }}>{flip.on ? "On" : "Off"}</Box>
        <Switch data-tq-card-on="" checked={flip.on} disabled={flip.off} onChange={(e) => flip.set(e.target.checked)} inputProps={{ "aria-label": `${conn.Name} on` }} /></Box>)} />;
  return (
    <Box sx={bare ? undefined : { maxWidth: 760, mx: "auto" }}>
      {lead}
      <CardRows rows={all} at={at} st={st} bare={bare} head={head} note={note} />
      {below}
      {!bare && <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1, flexWrap: "wrap", mt: 2 }}>
        {foot}<ConnectorIdentity conn={conn} reload={reload} onCreated={onCreated} addOnly />
        <Box sx={{ flex: 1 }} /><RemoveConnection conn={conn} reload={reload} onBack={onBack} channel={channel} /></Box>}
      {bare && foot && <Box sx={{ mt: 4 }}>{foot}</Box>}
    </Box>
  );
}
// ...the state's dot, as on the shelf's card
const DOT = { connected: "var(--tq-success, #47654a)", failing: "var(--tq-danger, #8a3646)", signed_out: "var(--tq-danger, #8a3646)", needs_model: "var(--tq-warning, #a87b2d)", off: "var(--tq-border-strong, #cfc9bf)" };

// REMOVE IS ONE PRESS AND ONE QUESTION (the owner, 2026-11-05: "going through each step of a connection to remove it and it should go
// away"): the question says what stays, what goes and what stops working with it (#238); on yes the card is gone - an added one off the
// list, the last of its kind wiped back to the catalogue's blank card (recentlydeleted.remove_connection) - and the page is back on the
// list, where "Removed <it> - Undo" stands for the Undo line's seconds. Before 2026-11-05 it removed on the press, without asking.
// ...the question and the press, shared by the detail page and the card's face (CardRemove): `read` - what leans on it, read now (#238)
function useRemove(conn, channel, reload, after, read = true) {
  const [asking, setAsking] = useState(false), [uses, setUses] = useState(null);
  useEffect(() => {
    if (!read) return undefined;
    let live = true;
    api.get(`/api/connectors/${conn.ConnectorId}/uses`).then(({ data }) => { if (live) setUses(data.data); }).catch(() => {});
    return () => { live = false; };
  }, [conn.ConnectorId, read]);
  // a refusal is said in the question (ConfirmDelete), which stays open on it
  const remove = async () => {
    await removeNow(() => api.post(`/api/connectors/${conn.ConnectorId}/reset`), "connection", conn.Name || conn.Type);
    // ...the list read BEFORE the card is left (the question stays up, its press busy, meanwhile): left first, the list drew the card as it
    // was - "connection failing", red - for the beat its read took
    await reload?.(); after?.();
  };
  return { asking, setAsking, uses, words: removeWords(conn, channel, uses), remove };
}
function RemoveConnection({ conn, reload, onBack, channel = "" }) {
  const { asking, setAsking, uses, words, remove } = useRemove(conn, channel, reload, onBack);
  const line = usedBy(uses);
  return (
    <Box sx={{ maxWidth: "100%" }}>
      <Box sx={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 0.25 }}>
        <Button size="small" startIcon={<DeleteOutlineIcon sx={{ fontSize: 15 }} />} sx={{ color: "var(--tq-muted, #6e685f)" }}
          title="Asks once, then wipes its saved sign-in and settings and switches its sources off - Undo puts them back"
          onClick={() => setAsking(true)}>Remove connection</Button>
        {line && <Typography data-tq-used-by="" variant="caption" sx={{ color: DIM, lineHeight: 1.5, textAlign: "right", px: 1 }}>{line}</Typography>}
      </Box>
      <ConfirmDelete open={asking} title={words.title} consequence={words.text} confirmLabel="Remove" undoable
        onConfirm={remove} onClose={() => setAsking(false)} />
    </Box>
  );
}

// REMOVE ON THE CARD'S FACE (the owner, 2026-11-05: "Remove = one press + one confirm" - never stepping into the card to find it): the
// same question as the detail page's, and the card is gone; its Undo stands on the list (UndoLine). The card's own press never fires.
function CardRemove({ conn, channel = "", reload }) {
  const [open, setOpen] = useState(false);
  const { asking, setAsking, words, remove } = useRemove(conn, channel, reload, null, open);
  const stop = (e) => e.stopPropagation();
  return <Box component="span" onClick={stop} onKeyDown={stop} sx={{ display: "inline-flex", flexShrink: 0, ml: -0.5, mr: -0.5 }}>
    <IconButton size="small" data-tq-card-remove="" aria-label={`Remove ${conn.Name || conn.Type}`} title="Remove - asks once; Undo puts it back"
      onClick={() => { setOpen(true); setAsking(true); }} sx={{ p: 0.25, color: FAINT, "&:hover": { color: "var(--tq-danger, #6b2733)" } }}>
      <DeleteOutlineIcon sx={{ fontSize: 16 }} /></IconButton>
    <ConfirmDelete open={asking} title={words.title} consequence={words.text} confirmLabel="Remove" undoable onConfirm={remove} onClose={() => setAsking(false)} />
  </Box>;
}

/* ── Apple Messages: the two macOS permissions, as a walkthrough instead of a paragraph ──
   Both belong to macOS. Taskuary cannot grant either; what it can do is say which one is
   missing, which process macOS will list (the app Taskuary was launched from, or the python
   binary), open the right pane, and test the real operation afterwards - a checkbox in
   Settings is not proof, a SELECT on the database is. Sending is probed separately and only
   on request, because the probe is what makes macOS pop the consent prompt. */
function MacPermissions({ conn, test, busy, runTest, done = false }) {
  const [probe, setProbe] = useState(null);
  const [probing, setProbing] = useState(false);
  const [opened, setOpened] = useState("");
  const [openErr, setOpenErr] = useState({});      // per pane - a refused link under its own card
  // the host macOS lists comes back on a failed read test, a successful one, or a denied
  // probe - whichever answered last knows it
  const setup = test?.setup || probe?.setup || {};
  const code = test ? (test.ok ? "ready" : setup.code || "error") : null;
  const openPane = async (pane) => {
    setOpened(""); setOpenErr((o) => ({ ...o, [pane]: "" }));
    try {
      const { data } = await api.post("/api/platform/macos/open-settings", { pane });
      if (data?.ok) setOpened(pane); else setOpenErr((o) => ({ ...o, [pane]: data?.detail || "Settings did not open" }));
    } catch (e) { setOpenErr((o) => ({ ...o, [pane]: e?.response?.data?.detail || "Settings did not open" })); }
  };
  const runProbe = async () => {
    setProbing(true); setProbe(null); setOpenErr((o) => ({ ...o, automation: "" }));
    try { const { data } = await api.post("/api/platform/macos/probe", { what: "messages_automation" }); setProbe(data); }
    catch (e) { setProbe({ ok: false, detail: e?.response?.data?.detail || "probe call failed" }); }
    setProbing(false);
  };
  const host = setup.host_name || (setup.host_path ? "the Python executable" : "the process running Taskuary");
  const notMac = code === "macos_required";
  const readOk = code === "ready";
  const readNeeds = code === "full_disk_access_required";
  // only a consent failure is fixed in the Full Disk Access pane; a missing database, a locked
  // one, an unknown schema or an old macOS are not, and the button would send people to the
  // wrong place
  const fdaPane = !test || readOk || readNeeds;
  const sendOk = !!probe?.ok;
  const sendDenied = probe && !probe.ok && probe.setup?.code === "automation_denied";
  const Card = ({ title, sub: subtitle, ok, children }) => (
    <Box sx={{ border: `1px solid ${BORDER}`, borderRadius: 1.5, p: 1.5, bgcolor: PANEL2, flex: 1, minWidth: 280 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 0.5 }}>
        <StatusDot ok={!!ok} />
        <Typography sx={{ fontWeight: 600, fontSize: 13.5, color: INK }}>{title}</Typography>
        <Typography variant="caption" sx={{ color: FAINT }}>{subtitle}</Typography>
      </Box>
      {children}
    </Box>
  );
  return (
    <Box sx={{ mt: 1, maxWidth: 760 }}>
      <Typography variant="body2" sx={{ color: DIM, mb: 1.5 }}>
        Apple Messages stays on this Mac. Reading the history macOS already keeps needs <b>Full Disk Access</b>;
        asking Messages.app to send a reply needs <b>Automation</b>. macOS controls both — Taskuary cannot grant or
        bypass them, and both are granted to <b>{host}</b>, not to "Taskuary".
      </Typography>
      {notMac ? (
        <Typography variant="body2" sx={{ color: "var(--tq-danger, #6b2733)", fontWeight: 600 }}>✗ {test.detail}</Typography>
      ) : (
        <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap" }}>
          <Card title="Read Messages" sub="Full Disk Access" ok={readOk}>
            <Typography variant="caption" sx={{ color: DIM, display: "block", mb: 1 }}>
              Opens the local Messages database read-only so new messages and context can enter Taskuary.
            </Typography>
            {(setup.host_name || setup.host_path) && (
              <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, mb: 1 }}>
                <Typography variant="caption" sx={{ color: FAINT }}>grant to:</Typography>
                {setup.host_path ? <CopyValue value={setup.host_path} label="Copy the path"><Typography component="span" sx={{ ...mono, fontSize: 12, color: INK }} noWrap>{setup.host_name || setup.host_path}</Typography></CopyValue>
                  : <Typography sx={{ ...mono, fontSize: 12, color: INK }} noWrap>{setup.host_name}</Typography>}
              </Box>
            )}
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
              {fdaPane && <Button size="small" variant="outlined" startIcon={<OpenInNewIcon sx={{ fontSize: 13 }} />} onClick={() => openPane("full_disk_access")}>
                Open Full Disk Access</Button>}
              <Button size="small" variant="contained" disableElevation disabled={busy === "test"} onClick={() => { setOpenErr((o) => ({ ...o, full_disk_access: "" })); runTest(); }}
                startIcon={busy === "test" ? <CircularProgress size={11} sx={{ color: "#fff" }} /> : <BoltIcon sx={{ fontSize: 14 }} />}>
                {readNeeds ? "I turned it on, try again" : done ? "Test" : "Connect"}</Button>
            </Box>
            <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75 }}>
              {fdaPane ? (setup.breadcrumb || "System Settings → Privacy & Security → Full Disk Access") : "not a permission problem - see the message below"}
              {readNeeds && setup.restart_may_be_required && " · macOS may only apply it after the host is quit and relaunched"}
              {opened === "full_disk_access" && " · Settings opened"}
              {openErr.full_disk_access && ` · ${openErr.full_disk_access}`}
            </Typography>
            <TestLine test={test} mt={1} />
            {!test && busy !== "test" && conn.LastError && <Typography variant="body2" sx={{ mt: 1, color: "var(--tq-danger, #6b2733)" }}>✗ {conn.LastErrorPlain || conn.LastError}</Typography>}
          </Card>
          <Card title="Send Messages" sub="Automation: Messages" ok={sendOk}>
            <Typography variant="caption" sx={{ color: DIM, display: "block", mb: 1 }}>
              Lets Taskuary ask Messages.app to send a reply. Testing this makes macOS ask whether {host} may control
              Messages — allow it. <b>The test sends nothing.</b> Skip it and macOS asks on the first real reply instead.
            </Typography>
            <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap", alignItems: "center" }}>
              <Button size="small" variant="contained" disableElevation disabled={probing} onClick={runProbe}
                startIcon={probing ? <CircularProgress size={11} sx={{ color: "#fff" }} /> : <BoltIcon sx={{ fontSize: 14 }} />}>
                {probe ? "Test again" : "Test Automation"}</Button>
              {sendDenied && <Button size="small" variant="outlined" startIcon={<OpenInNewIcon sx={{ fontSize: 13 }} />} onClick={() => openPane("automation")}>
                Open Automation settings</Button>}
            </Box>
            <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75 }}>
              System Settings → Privacy & Security → Automation → {host} → Messages
              {opened === "automation" && " · Settings opened"}
              {openErr.automation && ` · ${openErr.automation}`}
            </Typography>
            {probe && <Typography variant="body2" sx={{ mt: 1, fontWeight: 600, color: probe.ok ? "var(--tq-success, #47654a)" : "var(--tq-danger, #6b2733)" }}>
              {probe.ok ? "✓" : "✗"} {probe.detail}</Typography>}
          </Card>
        </Box>
      )}
    </Box>
  );
}

/* ── channel / AI connector detail: setup wizard + sources ─────────────── */
// what the SIMPLE card asks for (the first run): the address and the server, never the optional calendar or TLS fields
// ...a mailbox's servers stand after the password: an address and a password are his to know, a server is somebody else's (2026-12-31)
const SIMPLE_FIELDS = { gmail: ["address"], imap: ["address", "imap_host", "imap_port", "smtp_host", "smtp_port"] };
const MAIL_SERVERS = ["imap_port", "smtp_host", "smtp_port"], KEYLESS_AI = ["ollama"];
export const MAIL_READS = "Reads your inbox and sent mail. Never sends without you.";
// a box the card runs without: it says optional, or what blank means, or its default - and never "required"
const isOptional = ([label]) => /optional|blank|default/i.test(label) && !/required/i.test(label);
const SECRET_HELP = "Kept on this computer and never shown again.";      // firstrun.KEYLESS: an AI card that connects with its key box empty
// the simple card's one hint under the password, in words a first-time owner has: the full card's Guide says "under Sign-in"
// and "the imap->smtp pattern", which this screen has neither of (a fresh-home run, 2026-10-15)
const SIMPLE_HINT = {
  gmail: "The 16 letters from step 3. Not your normal Gmail password.",
  imap: "Usually your normal email password. Yahoo and iCloud want an app password from their account page instead.",
  hipaa_ai: "The code is yours alone - usage is counted against it.",
};
// Google's App Password, a step at a time, its page one press away (2026-12-31: it was one small line of a hint)
const GmailSteps = () => (
  <Box data-tq-gmail-steps="" sx={{ display: "flex", flexDirection: "column", gap: 1.5, alignItems: "flex-start" }}>
    <StepList>
      <li>Google asks for 2-Step Verification first. If yours is off, <a href="https://myaccount.google.com/signinoptions/twosv" target="_blank" rel="noreferrer">turn it on</a>.</li>
      <li>Open Google's App Passwords page, type Taskuary as the name, and press Create.</li>
      <li>Google shows 16 letters. Copy them and paste them below.</li>
    </StepList>
    <Button variant="outlined" component="a" href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer" endIcon={<OpenInNewIcon sx={{ fontSize: 14 }} />}>Open Google's page</Button>
  </Box>
);
// what a key is, for who has never had one: what it costs and where it comes from (aiShelf.KEY_AT)
const KeyLine = ({ type }) => (
  <Typography data-tq-key-line="" sx={{ fontSize: 14, color: INK, "& a": { color: "var(--tq-link, #41525f)" } }}>
    A key is a long code that lets Taskuary use this AI. {FREE_KEY.includes(type) ? "Getting one is free." : "It is not part of a monthly plan: you or your company pay for what is used."}{" "}
    {KEY_AT[type] && <>Get one at <a href={`https://${KEY_AT[type]}`} target="_blank" rel="noreferrer">{KEY_AT[type]}</a>, then paste it here.</>}
  </Typography>
);

// a card made from a mailbox preset reads the provider's own steps over the IMAP card's (connectorCatalog.presetOf)
const metaOf = (conn) => { const p = presetOf(conn), m = META[conn.Type];
  return p && m ? { ...m, desc: p.desc, secretLabel: p.preset.secret || m.secretLabel, howto: p.preset.howto || m.howto } : m; };

// ONE SYNC NOW ON EVERY CARD (the owner, 2026-11-20: "the Sync now button in connector (I was looking at WhatsApp) doesn't show what it
// syncs, how far back, how many messages etc."): before the press, from where and how far back (syncTiming.syncAsk); after it, what the
// card's last read brought in, from the server's own counts (LastRead, channels.read_line). Telegram's chat list had a button of its own
// that said neither - it is this one now. `sync`: syncState - there once the server has the card on, greyed while an edit still saves.
const READ_WAIT_MS = 90_000;
function SyncNow({ conn, mine, sync, reload }) {
  const { run, note } = useSaveNote();
  const [pressed, setPressed] = useState(0), [heard, setHeard] = useState("");
  const mail = MAIL_CARDS.includes(conn.Type), on = mine.filter((s) => s.Active), every = on.some((s) => s.Address === "*");
  const what = mail ? on.map((s) => s.Address).join(", ") : every ? "every chat that writes to it" : on.length ? `${plural(on.length, "chat")} switched on` : "";
  // ...pressed: read the card again until its check has moved past the press, then say what that check brought in
  useEffect(() => {
    if (!pressed) return undefined;
    if (conn.LastSyncAt && conn.LastSyncAt !== heard) { setPressed(0); return undefined; }
    if (Date.now() - pressed > READ_WAIT_MS) { setPressed(0); return undefined; }
    const id = setTimeout(reload, 3000);
    return () => clearTimeout(id);
  }, [pressed, conn.LastSyncAt, heard, reload]);
  const press = async () => {
    setHeard(conn.LastSyncAt || "");
    const r = await run(() => api.post("/api/ingest/poll"), { ok: "", lead: "Sync didn't start — " });
    if (r.ok) setPressed(Date.now());
  };
  const got = readSaid(conn.LastRead, mail ? "thread" : "chat");
  // ...a check after the last read that brought something found nothing new: said, with what the last one did
  const fresh = !pressed && heard && conn.LastSyncAt !== heard;
  const after = fresh && !(conn.LastRead?.at >= heard) ? `Nothing new${got ? ` - the last sync brought in ${got}` : ""}.` : got ? `Last sync: ${got}.` : "";
  if (!sync.show) return null;
  return (
    <Box data-tq-sync-now="" sx={{ display: "flex", flexDirection: "column", gap: 0.5, flexBasis: "100%", alignItems: "flex-start" }}>
      <Typography variant="body2" data-tq-sync-ask="" sx={{ color: DIM }}>{syncAsk({ what, readsBack: conn.ReadsBack, lastAt: conn.LastSyncAt })}</Typography>
      {/* the reason sits on a wrapper: a disabled button takes no hover, so its own title never shows */}
      <Box component="span" title={sync.why} data-tq-sync-why={sync.why || undefined} sx={{ display: "inline-flex" }}>
        <Button size="small" variant="contained" disableElevation onClick={press} disabled={!!pressed || !sync.ok}
          startIcon={pressed ? <CircularProgress size={11} sx={{ color: "#fff" }} /> : <SyncIcon sx={{ fontSize: 14 }} />}
          sx={{ color: "#fff", background: sync.ok ? "linear-gradient(90deg, #55697a, #7d9a7c)" : undefined }}>{pressed ? "Syncing…" : btnLabel("sync_now")}</Button>
      </Box>
      {after && !pressed && <Typography variant="body2" data-tq-sync-got="" sx={{ color: INK }}>{after}</Typography>}
      {note}
    </Box>
  );
}

// ONE CONNECTION'S OWN CARD, by its kind (connectSetup.cardKind) - the Connections page's. `onConnected`: its Test passed or its sign-in came back - the card that asked goes on.
// A SIGN-IN THE SYSTEM TURNED DOWN SAYS SO ON THE CARD (the owner, 2026-11-25: the bell said it, the card did not): the note under its head (CardPage), with the
// press that opens its sign-in; and the sign-in itself - the button or the token box - is lit, till it works
export function ConnectionCard({ conn, sources, byType, inline = false, ...p }) {
  const k = cardKind(conn.Type, { data: DATA_META, tools: AGENT_TOOLS }, inline), own = { conn, reload: p.reload, onBack: p.onBack, onCreated: p.onCreated };
  const out = connStateOf(conn) === "signed_out", ref = useRef(null);
  useEffect(() => (out && ref.current ? lightStep(ref.current) : undefined), [out, conn.ConnectorId]);
  const card = k === "mssql" ? <MssqlDetail {...own} /> : k === "winrm" ? <WinrmDetail {...own} /> : k === "reason" ? <ReasonDetail {...own} />
    : k === "desktop" ? <DesktopDetail {...own} /> : k === "tool" ? <AgentToolDetail key={conn.ConnectorId} {...own} />
    : k === "data" ? <DataDetail {...own} meta={DATA_META[conn.Type]} sources={sources} byType={byType} onConnected={p.onConnected} />
    : <ChannelDetail {...p} conn={conn} sources={sources} simple={k === "mail"} />;
  return <Box ref={ref} data-tq-card-signed-out={out ? conn.Type : undefined}>{card}</Box>;
}

// boxes two a row, the odd one the whole row: a card's both edges are kept however many it asks for
const PAIRS = { display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", sm: "repeat(2, minmax(0, 1fr))" }, gap: 1.5, alignItems: "start", "& > :last-child:nth-child(odd)": { gridColumn: "1 / -1" } };
export function ChannelDetail({ conn: savedConn, sources: savedSources, reload, onBack: leave, onCreated, onNavigate, simple = false, embedded = false, problem = "", onProblem = null, onStepFailed = null, onConnected, chatsAsk = null }) {
  // EVERY FIELD SAVES ITSELF (ConnectorDraft.jsx): every control below draws from the draft and stages into it, and the draft saves it
  const draft = useCardDraft(savedConn, savedSources, reload);
  const { conn, sources } = draft;
  const onBack = leave;      // leaving saves what was still waiting to save (useCardDraft, useBoxesSave)
  const m = metaOf(conn) || { fields: [], howto: [] };
  const isAI = m.channel === "ai";
  const [cfg, setCfg] = useState(parse(conn.ConfigJson));
  const [cfgSaved, setCfgSaved] = useState(cfg);     // what the boxes held when they were last saved: typed past it is unsaved
  const [secret, setSecret] = useState("");
  const [listed, setListed] = useState(null);     // the first run's simple card: the models its key lists, to pick one
  const [newSrc, setNewSrc] = useState("");
  const [roster, setRoster] = useState(new Set());   // WhatsApp jids WaChats lists - each with its own switch there
  const [waSt, setWaSt] = useState(null);            // the bridge's /wa/status, as the pairing box last read it (WaStatusLine)
  const [srcBad, setSrcBad] = useState("");
  const [test, setTest] = useState(null);
  const [busy, setBusy] = useState("");
  // WHAT A SAVE SAYS STAYS BY THE BOXES (the 2026-10-19 UI walk): a GitHub token the service turned down was written into the Test
  // step - folded shut under the one the owner was looking at - so the save looked like nothing happened
  const [saveSaid, setSaveSaid] = useState(null);
  const [fresh, setFresh] = useState(false);     // a new key since the last check: the old key's refusal is not said over it (cardTrouble)

  const mine = sources.filter((s) => s.ConnectorId === conn.ConnectorId);   // owned, never channel-shared
  // WHAT IS OPEN: its sign-in till it works - a sign-in turned down, a model not picked - then the list of what it reads while nothing on it is on
  const nextUp = (on = true) => (m.srcLabel && !mine.some((s) => s.Active) && !(conn.Type === "telegram" && !mine.length && !on) ? "sources"
    : (conn.PickedFor && !conn.PickedFor.length) || (conn.Hears && !conn.Hears.mine) ? "jobs" : "");
  const next = useRef(nextUp); next.current = nextUp;
  const goOn = () => setTimeout(() => at.only(next.current()), 0);       // ...read off the card as it now is: a sign-in adds its own mailbox
  const at = useRows(() => (!credsDone(conn, parse(conn.ConfigJson), m) || (isAI && conn.NeedsModel) || (embedded && !conn.Active) ? "signin" : nextUp()));

  // THE CREDENTIALS SAVE THEMSELVES (the owner, 2026-11-05): each box once its typing pauses, the key when its box is left (useBoxesSave);
  // Connect saves what is left, checks it and switches the card on in one press.
  // A saved key that discovers (GitHub) says what it found, or why the service refused it, here by the boxes, and stays on them
  // ...never on the first run's simple card (`simple`), whose one Connect saves, tests and starts reading together
  const boxes = useBoxesSave({ off: simple, cid: conn.ConnectorId, cfg, setCfg, base: cfgSaved, rebase: setCfgSaved, secret, setSecret,
    writeOnly: conn.WriteOnlyKeys || [], onSaved: (data, keys) => {
      const d = data?.discovery;
      if (keys?.includes("Secret")) setFresh(true);
      setTest(null); setSaveSaid(d?.error ? { ok: false, detail: d.error } : null); reload();
      if (d && !d.error && d.said) setTest({ ok: true, detail: d.said });   // the server's own sentence for this kind of card, never one spelled here
    } });
  // ONE PRESS CONNECTS IT (the owner, 2026-12-31): what was typed is saved, the service is asked for real, and a card that answers is switched on - as setup's one Connect
  // always did. A card already connected is only checked: one he switched off stays off
  const owed = useRef(false);       // pressed with no model picked yet: picking it goes on by itself
  const connect = async () => {
    const first = turnsOnAfterCheck(savedConn, creds, embedded);
    setBusy("test"); setTest(null); owed.current = false;
    try {
      if (!(await boxes.flush())) { setBusy(""); setTest({ ok: false, detail: "That didn't save. The box above says why." }); return; }
      if (noModel) { owed.current = true; setBusy(""); reload(); return; }
      const { data } = await api.post(`/api/connectors/${conn.ConnectorId}/test`);
      if (data.ok && first) await api.post("/api/connectors", { ConnectorId: conn.ConnectorId, Active: true });
      await reload(); setSaveSaid(null); setTest(data); setFresh(false);
      // Apple Messages has a second permission (Automation) on this row - a passing read must not fold it away before the send probe
      if (data.ok && conn.Type !== "imessage" && (first || at.open.has("signin"))) goOn();
      if (data.ok) onConnected?.();
    } catch (e) { setTest({ ok: false, detail: e?.response?.data?.detail || "Taskuary couldn't check it just now. Try again." }); }
    setBusy("");
  };
  // the personal Teams account's own sign-in: it answered, so the card goes on like any other
  const signedIn = async () => { if (!savedConn.Active) await api.post("/api/connectors", { ConnectorId: conn.ConnectorId, Active: true }); await reload(); goOn(); onConnected?.(); };
  useEffect(() => { if (owed.current && (cfg.model || "").trim()) connect(); }, [cfg.model]);   // eslint-disable-line react-hooks/exhaustive-deps
  // the box keeps what you typed when the add is refused, so the reason can be acted on
  const { run, note } = useSaveNote();
  const addSource = async () => {
    if (!newSrc.trim()) return;
    // A MAILBOX IS AN ADDRESS: "not an address" was added, ticked green and confirmed in a toast far away, and the steps after it
    // failed on raw errors (the UI audit, 2026-10-21) - refused here, under the box
    if (m.channel === "email" && !validEmail(newSrc.trim())) { setSrcBad("That isn't an email address - type the whole address, like name@company.com."); return; }
    setSrcBad("");
    const r = await run(() => api.post("/api/sources", { Channel: m.channel, Address: newSrc.trim(), ConnectorId: conn.ConnectorId, Active: true }),
      { ok: `Added ${newSrc.trim()}`, lead: "Not added — " });
    if (r.ok) setNewSrc("");
    reload();
  };
  // the Outlook card leads with the sign-in; the tenant-app fields (an admin's road) fold
  // away unless they are already what this card runs on
  const [adminFields, setAdminFields] = useState(!MS_SIGNIN.includes(conn.Type) || (!!cfg.client_id && !!conn.HasSecret && cfg.auth !== "user"));
  // ...only the tenant app's own fields fold: a Teams card's chat clock is the signed-in person's setting too (PW-003), and folding
  // it with tenant_id and client_id hid it behind "Admin?" the moment Teams signed in like Outlook
  // ...and the Gmail card's Google client is its Sign in with Google box's own (GoogleCalendar.jsx), as a Microsoft card's ids are
  const appKeys = MS_SIGNIN.includes(conn.Type) ? MS_APP_KEYS : conn.Type === "gmail" ? G_APP_KEYS : [];
  const ownFields = m.fields.filter(([, key]) => !appKeys.includes(key));
  // REQUIRED FIRST, THEN THE KEY, THEN WHAT HAS A DEFAULT (the setup sweep, 2026-10-28): optional model and language boxes stood
  // before the one key the card cannot run without; a chat card's fast clock folds under Advanced, after the token
  // ...and a Microsoft card's tenant_id and client_id are the sign-in box's own (MsOwnApp): the tenant-app fold adds only its secret
  const shownFields = ownFields;
  // ...and more than two boxes that may stay empty fold there too, as does the Assistant's chat, which is picked under Settings - never a mailbox's servers and
  // ports (the owner, 2026-12-31: "where do i put the input/outgoing servers and port???")
  const spare = shownFields.filter((f) => isOptional(f) && !MAIL_SERVERS.includes(f[1])), folds = (f) => isPollField(f) || f[1] === "assistant_chat" || (!isAI && (spare.length > 2 || conn.Type === "imap") && spare.includes(f));
  const late = shownFields.filter(folds), early = shownFields.filter((f) => !folds(f));
  const need = early.filter((f) => !isOptional(f)), maybe = early.filter(isOptional);
  const [advanced, setAdvanced] = useState(false);
  const toggleSource = (s) => draft.ctx.stageSource({ SourceId: s.SourceId, Active: !s.Active });
  // a source removed AT ONCE (the owner, 2026-10-21): "Removed <address> - Undo" under the list puts it back as it was
  const removeSrc = async (s) => { await run(() => removeNow(() => api.delete(`/api/sources/${s.SourceId}`), "source", s.Address), { ok: "", lead: "Not removed — " }); reload(); };
  const setActive = (on) => draft.ctx.stageConn({ ConnectorId: conn.ConnectorId, Active: on });   // saves on the press (splitNow)
  const [hearing, setHearing] = useState(false);
  const useVoice = () => { setHearing(true); api.patch("/api/settings", { name: "voice_ai", value: `connector:${conn.ConnectorId}` })
    .then(() => { window.dispatchEvent(new Event("taskuary-voice-choice")); return reload(); }).finally(() => setHearing(false)); };
  // "12 turned away" opens the chat picker - the row of what it reads - where each has its switch
  const openPicker = () => { if (m.srcLabel) at.show("sources"); };
  useEffect(() => { if (chatsAsk) openPicker(); }, [chatsAsk?.at]);   // eslint-disable-line react-hooks/exhaustive-deps
  // Sync now reads what is saved: there once the server has the card on, greyed while a box or the bar holds an unsaved edit.
  // The boxes are measured against what they last saved, not the row: a sign-in that rewrites the config is not the owner's typing
  const sync = syncState(savedConn, draft.pending, editedBoxes(m.fields.map((f) => f[1]), cfg, cfgSaved, secret));

  const noModel = isAI && !!conn.NeedsModel && !(cfg.model || "").trim();      // ConfigField's model box says why
  // ...a sign-in just finished is on the row before the boxes are drawn from it again: ChatGPT's own button stood there over "Signed in as" till the card was opened again
  const row = parse(savedConn.ConfigJson), signedCfg = { ...cfg, ...Object.fromEntries(["auth", "account", "name"].filter((k) => row[k]).map((k) => [k, row[k]])) };
  const creds = credsDone(conn, signedCfg, m) && !noModel, state = connStateOf(conn);
  const ms = MS_SIGNIN.includes(conn.Type) && !(conn.Type === "teams" && cfg.account_type === "personal"), byKey = adminFields && !!m.secretLabel;
  const [needs, setNeeds] = useState([]);          // Microsoft permissions it is missing (MsAccess)
  // its own sign-in button is the way in (Microsoft, Google, ChatGPT, a paired phone): the key box is not what needs him
  const signs = (ms && !adminFields) || conn.Type === "chatgpt" || conn.Type === "whatsapp" || (conn.Type === "teams" && cfg.account_type === "personal") || (conn.Type === "gmail" && savedOn(conn, "google_refresh_token"));
  const borrows = conn.Type === "teams" && ms && !creds && conn.MsApp === "outlook";      // it can read through the Outlook card's sign-in, with none of its own
  const secretWords = fieldWords(m.secretLabel, SECRET_HELP);
  const keyBox = byKey && (
    <TextField label={secretWords.label} {...(conn.HasSecret ? SAVED_BOX : {})} type="password"
      value={secret} onChange={(e) => setSecret(e.target.value)} onBlur={boxes.flush} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
      onKeyDown={(e) => { if (e.key === "Enter") connect(); }}
      InputProps={{ endAdornment: boxes.tick("Secret") }} helperText={secretWords.help} />);
  const field = (f) => <ConfigField key={f[1]} conn={conn} field={f} cfg={cfg} setCfg={setCfg} tick={boxes.tick(f[1])} onBlur={boxes.flush} pick={isAI} />;
  // a key is wanted and none is there: the box above is the next thing, not the press
  const noKey = byKey && !signs && !conn.HasSecret && !secret.trim() && !/optional|blank/i.test(m.secretLabel) && !KEYLESS_AI.includes(conn.Type) && conn.Type !== "gmail";
  const who = signedCfg.account || cfg.address || cfg.email || signedCfg.name || "";
  const signin = {
    id: "signin", label: conn.Type === "whatsapp" ? "Phone" : conn.Type === "imessage" ? "This Mac" : "Sign-in", bad: state === "signed_out",
    value: test?.ok ? test.detail : creds ? who || (conn.HasSecret ? "Saved" : "Done") : "", keep: true, body: conn.Type === "imessage" ? <>
      <MacPermissions conn={conn} test={test} busy={busy} runTest={connect} done={creds} />
      <Box sx={{ display: "flex", flexDirection: "column", gap: 1.75, maxWidth: 460, mt: 2 }}>{m.fields.map(field)}</Box>
    </> : (
      <Box sx={{ display: "flex", flexDirection: "column", gap: 2, pt: 0.75 }}>
        {conn.Type === "teams" && <TeamsAccount conn={conn} cfg={cfg} setCfg={setCfg} reload={reload} onSignedIn={signedIn} />}
        {ms && <MsSignIn conn={conn} cfg={cfg} setCfg={setCfg} reload={reload} onSignedIn={() => { goOn(); onConnected?.(); }} />}
        {MS_ACCESS.includes(conn.Type) && <MsAccess conn={conn} onNeeds={setNeeds} />}
        {conn.Type === "chatgpt" && <ChatGptSignIn conn={conn} cfg={signedCfg} reload={reload} />}
        {conn.Type === "gmail" && <GoogleCalendar conn={conn} cfg={cfg} reload={reload} flush={boxes.flush} onSignedIn={connect}>
          {m.fields.filter(([, key]) => G_APP_KEYS.includes(key)).map((f) => <ConfigField key={f[1]} size="small" conn={conn} field={f} cfg={cfg} setCfg={setCfg} tick={boxes.tick(f[1])} onBlur={boxes.flush}
            sx={{ "& .MuiInputBase-root": { bgcolor: "var(--tq-panel, #fff)" }, "& .MuiFormHelperText-root": { mx: 0 } }} />)}
        </GoogleCalendar>}
        {conn.Type === "gmail" && <GoogleFiles conn={conn} cfg={cfg} reload={reload} />}
        {conn.Type === "whatsapp" && <WaPair conn={conn} reload={reload} onStatus={setWaSt} onTurnedAway={openPicker} />}
        <Box sx={{ display: "flex", flexDirection: "column", gap: 1.75, maxWidth: 460 }}>
          {conn.Type === "gmail" && <Typography sx={{ fontWeight: 600, fontSize: 13, color: INK, mb: -0.5 }}>Your mailbox</Typography>}
          {MS_SIGNIN.includes(conn.Type) && !adminFields && (
            <Button size="small" variant="text" onClick={() => setAdminFields(true)} sx={{ alignSelf: "flex-start", fontSize: 12, color: DIM, px: 0.5, ml: -0.5 }}>Admin? Use a tenant app registration instead</Button>
          )}
          {conn.Type === "imap" && /@(outlook|hotmail|live|msn)\.|office365|outlook\.office/i.test(`${cfg.address || ""} ${cfg.imap_host || ""}`) && (
            <Typography variant="body2" sx={{ color: "var(--tq-danger, #6b2733)", fontWeight: 600 }}>
              Microsoft mailboxes no longer accept IMAP passwords — use the Outlook connector and “Sign in with Microsoft”.
            </Typography>
          )}
          {/* an AI card's key first: its model is picked from what that key lists. Any other card's required boxes, then its key (the setup sweep, 2026-10-28) */}
          {isAI ? <>{keyBox}{need.map(field)}</> : <>{need.map(field)}{keyBox}</>}
          {maybe.map(field)}
          {/* HOW FAR BACK ITS FIRST SYNC GOES, until that sync has run (`ReadsBack`, channels.first_read_hours) - a reader asked for what is
              pending, not by date (Telegram, WhatsApp, Apple Messages), has none. Saved as it is picked, like every box here */}
          {conn.ReadsBack > 0 && !isAI && (
            <TextField select size="small" label="How far back to bring in" value={String(cfg.first_days || conn.ReadsBack)} data-tq-first-days=""
              onChange={(e) => setCfg({ ...cfg, first_days: Number(e.target.value) })} InputProps={{ endAdornment: boxes.tick("first_days") }}
              sx={{ bgcolor: "var(--tq-panel, #fff)", maxWidth: 260 }} helperText="Kept as background your agents can read. Only what arrives from now on is sorted and can become a task.">
              {backChoices(conn.ReadsBack).map(([d, l]) => <MenuItem key={d} value={String(d)} sx={{ fontSize: 13 }}>{l}</MenuItem>)}</TextField>
          )}
          {late.length > 0 && <Box>
            <Button size="small" variant="text" data-tq-advanced="" aria-expanded={advanced} onClick={() => setAdvanced((v) => !v)}
              endIcon={<ExpandMoreIcon sx={{ fontSize: 16, transform: advanced ? "rotate(180deg)" : "none", transition: "transform .2s" }} />}
              sx={{ alignSelf: "flex-start", fontSize: 12, color: DIM, px: 0.5, ml: -0.5 }}>Advanced</Button>
            <Fold open={advanced} data-tq-advanced-fold=""><Box sx={{ display: "flex", flexDirection: "column", gap: 1.75, pt: 1.25 }}>{late.map(field)}</Box></Fold>
          </Box>}
          <TestLine test={saveSaid} mt={0} />
          {(!signs || creds || borrows || (conn.HasSecret && state !== "signed_out") || waSt?.connected) && <ConnectPress connected={creds && !(embedded && !conn.Active)} quiet={borrows || (state === "signed_out" && !secret)} busy={busy === "test"} disabled={noKey || (noModel && keyed(conn))}
            why={noKey ? "Paste the key first" : noModel && keyed(conn) ? "Pick its model first" : ""} onClick={connect}>
            {borrows && <Typography sx={{ fontSize: 13, color: DIM }}>Or read through your Outlook card's sign-in</Typography>}</ConnectPress>}
          <TestLine test={busy === "test" ? null : test} mt={0} cid={conn.ConnectorId} />
        </Box>
      </Box>
    ) };
  const roles = new Set(String(conn.Roles || "").split(",").filter(Boolean)), nOn = mine.filter((s) => s.Active).length;
  const agentsMay = [roles.has("report") && "Reports", roles.has("tool") && `Agents: ${ACCESS[String(conn.Scope || conn.ScopeDefault || "read").toLowerCase()] || ""}`].filter(Boolean).join(" · ");
  // the AI section holds three kinds: one that thinks (jobs of Settings), one that hears, and one that draws or makes clips, which an agent simply uses when asked for one
  const thinks = !!(conn.IsAI || conn.PickedFor);
  const rows = [signin,
    m.srcLabel && { id: "sources", label: m.srcLabel.split(/ (?:\u2014|\()/)[0], value: conn.Type === "telegram" && mine.some((s) => s.Address === "*" && s.Active) ? "Every chat" : nOn ? `${nOn} on` : "None on yet", body: (
      <Box sx={{ mt: 1 }}>
        {conn.Type === "github" && (
          <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.5 }}>
            The repos this connection reaches — discovery fills the list from the token. What each
            repo's issues and PRs <b>do</b> (become tasks, show as feed, stay ignored) is decided in
            one place: <b>What becomes work</b>, below.
          </Typography>
        )}
        {m.srcNote && <Typography variant="caption" data-tq-src-note="" sx={{ color: FAINT, display: "block", mb: 1, maxWidth: 560 }}>{m.srcNote}</Typography>}
        {conn.Type === "whatsapp" && <WaChats conn={conn} mine={mine} reload={reload} onNavigate={onNavigate} onRoster={setRoster} toggle={toggleSource} ask={chatsAsk} />}
        {conn.Type === "telegram" && (
          <>
            <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 1, maxWidth: 560 }}>
              No chat id to type: <b>message your bot</b> (or add it to a group), press <b>{btnLabel("sync_now")}</b> under Sync, and the
              chat appears below with its id — switched off. Flip on the chats that are yours; every other
              chat stays out, because a public bot can be messaged by anyone. The field at the bottom is only
              for an id you already know.
            </Typography>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1, flexWrap: "wrap" }}>
              <Typography variant="caption" sx={{ color: FAINT }}>Your private chat with the Assistant, and the chats that reach your coding agents, are set on</Typography>
              <PhoneChatsLink onNavigate={onNavigate} />
            </Box>
          </>
        )}
        {/* a WhatsApp chat the roster lists is switched on its named row up there; this list keeps what was typed by hand -
            a group's address is "120363…@g.us", and a list of those could not say which chats they were (TQ-1158) */}
        {mine.filter((s) => !(conn.Type === "telegram" && s.Address === "*") && !(conn.Type === "whatsapp" && roster.has(s.Address))).map((s) => (
          <Box key={s.SourceId} sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 1, borderBottom: `1px solid ${BORDER}`, flexWrap: "wrap" }}>
            <StatusDot ok={!!s.Active} />
            <Typography sx={{ ...mono, color: INK, fontSize: 13 }} noWrap>{s.Address}</Typography>
            {conn.Type === "outlook" && <MailFolders conn={conn} s={s} reload={reload} />}
            {String(s.Owner || "").startsWith("discovered:") && (
              <Typography variant="caption" sx={{ color: FAINT }} noWrap>
                {s.Owner.replace("discovered:", "").trim()}
              </Typography>
            )}
            <Box sx={{ flex: 1 }} />
            {s.LastPolledAt && <Typography variant="caption" sx={{ color: FAINT }}>polled {timeAgo(s.LastPolledAt)}</Typography>}
            <Switch checked={!!s.Active} onChange={() => toggleSource(s)} />
            <IconButton size="small" title="Remove it (off keeps it listed) - Undo puts it back" aria-label={`Remove ${s.Address}`} onClick={() => removeSrc(s)}>
              <DeleteOutlineIcon sx={{ fontSize: 16, color: "var(--tq-muted, #6e685f)" }} />
            </IconButton>
          </Box>
        ))}
        <UndoLine kinds={["source"]} onRestored={reload} sx={{ mt: 1, mb: 0 }} />
        <Box sx={{ display: "flex", gap: 1, mt: 1.5, maxWidth: 460 }}>
          <TextField fullWidth placeholder={m.srcPh} value={newSrc} sx={{ bgcolor: "var(--tq-panel, #fff)" }} error={!!srcBad} helperText={srcBad || undefined}
            onChange={(e) => { setNewSrc(e.target.value); setSrcBad(""); }} onKeyDown={(e) => e.key === "Enter" && addSource()} />
          <Button variant="contained" disableElevation onClick={addSource}>Add</Button>
        </Box>
        {MAIL_CARDS.includes(conn.Type) && <MailSignature conn={conn} addresses={mine.map((s) => s.Address)} reload={reload} />}
        {readKind(conn.Type) && <MarkRead conn={conn} reload={reload} />}
      </Box>
    ) },
    thinks && { id: "jobs", label: "What it does", value: jobsValue(conn), body: <Box>
      {/* what its access code has spent against its cap (llm.spend_line) - said where the card is, before a turn can fail on it */}
      {conn.Spend && <Typography data-tq-spend="" variant="body2" sx={{ color: DIM, mb: 1 }}>{conn.Spend}</Typography>}
      <CardJobs conn={conn} decides={!conn.IsAI} reload={reload} /></Box> },
    conn.Hears && { id: "jobs", label: "What it does", value: conn.Hears.mine ? "Hears your voice" : conn.Hears.by ? `${conn.Hears.by} hears you now` : "Nothing yet", body: <Box>
      <Typography component="div" variant="body2" sx={{ color: INK }}>{conn.Active ? <HearsLine conn={conn} busy={hearing} onUse={useVoice} />
        : "Connect it first. Then it can hear your microphone and your voice notes."}</Typography>
      <MoreSettings job="voice_ai">Every voice you can choose is under</MoreSettings>
      <MoreSettings to="voice">Names and words it should know are under</MoreSettings></Box> },
    isAI && !thinks && !conn.Hears && { id: "jobs", label: "What it does", value: conn.Active ? "Agents use it when asked" : "Nothing yet",
      body: <Typography variant="body2" sx={{ color: INK }}>{conn.Active ? "Nothing to choose here. An agent uses it when a task asks for a picture or a clip."
        : "Connect it first. Then an agent uses it when a task asks for a picture or a clip."}</Typography> },
    !isAI && { id: "work", label: "What becomes work", value: roles.has("trigger") ? "Creates tasks" : roles.has("feed") ? "Shown to read" : inboundDone(conn, mine) ? "Set by repository" : "Nothing",
      body: <InboundStep conn={conn} m={m} mine={mine} reload={reload} /> },
    !isAI && { id: "agents", label: "Reports and agents", value: agentsMay || "Off", body: <RoleStep conn={conn} reload={reload} only={["report", "tool"]} /> },
    repliesOf(conn.Type) && { id: "replies", label: "Replies", value: repliesOn(conn.Type, parse(conn.ConfigJson)) ? "Go back there" : "Off", body: <RepliesSwitch conn={conn} reload={reload} /> },
    conn.Type === "github" && { id: "perms", label: "What agents do on GitHub", value: parse(conn.ConfigJson).use_as_tracker ? "Open and update issues" : "", body: <GithubPerms conn={conn} reload={reload} /> },
    conn.Type === "github" && { id: "closeout", label: "Finishing a task", value: ({ ...CLOSEOUT_DEFAULTS, ...(parse(conn.ConfigJson).closeout || {}) }).pr === "merge" ? "Merges the pull request" : "Closes the task only",
      body: <GithubCloseout conn={conn} mine={mine} reload={reload} /> },
    // WHAT ITS AGENT RUNS THROUGH (harness.line; the owner, 2026-12-09: "all api cards should choose opencode ... or codex ... add setting for that"), ALWAYS IN SIGHT
    // (the owner, 2026-11-22: "I still don't see on HIPAA AI the harness section"): its row says which, open or not
    conn.Harness && { id: "harness", label: "Runs through", value: conn.Harness.choices.find((c) => c.value === (cfg.harness || conn.Harness.harness))?.label || conn.Harness.harness, body: (
      <Box data-tq-harness-section="" sx={{ maxWidth: 460, pt: 0.75 }}>
        <TextField select size="small" label="Runs through" data-tq-harness=""
          value={conn.Harness.choices.some((c) => c.value === cfg.harness) ? cfg.harness : conn.Harness.harness}
          onChange={(e) => setCfg({ ...cfg, harness: e.target.value })} InputProps={{ endAdornment: boxes.tick("harness") }}
          sx={{ bgcolor: "var(--tq-panel, #fff)", minWidth: 260 }} helperText={conn.Harness.line}>
          {conn.Harness.choices.map((c) => <MenuItem key={c.value} value={c.value} sx={{ fontSize: 13 }}>{c.label}</MenuItem>)}</TextField>
        {/* ...and ITS OWN INSTALL / UPDATE, here on the card (the owner, 2026-12-01: "If something doesn't work you go to card to try to
            reinstall"): a task whose harness is missing or will not start waits for this press, and its line names this card */}
        <HarnessPress harness={conn.Harness} onDone={reload} />
      </Box>) },
    conn.Type === "hipaa_ai" && { id: "diagnostics", label: "Diagnostics", value: cfg.gateway_health === false ? "Off" : "Shared", body: <GatewayDiagnostics cfg={cfg} setCfg={setCfg} tick={boxes.tick("gateway_health")} /> },
    // the last thing a setup should do is the first sync - not a wait for the ten-minute clock
    !isAI && sync.show && { id: "sync", label: "Sync", value: conn.LastSyncAt ? timeAgo(conn.LastSyncAt) : "Not yet", body: <Box>
      {conn.Type === "whatsapp" && waSt && <Box sx={{ mb: 1 }}><WaStatusLine st={waSt} cid={conn.ConnectorId} onTurnedAway={openPicker} /></Box>}
      <SyncNow conn={conn} mine={mine} sync={sync} reload={reload} /></Box> },
  ];
  // SIMPLE: this card's own fields and words, one Connect that saves, switches on, tests and starts reading
  // (firstrun.connect_mail) - for the first run, where the stepper, roles and tabs are more than anyone needs yet
  // (the owner, 2026-10-14: "it should show the settings page for email in connectors. reuse our component but make it simple")
  if (simple) {
    // a mailbox card keeps the Connections page's own Add another, so a second account of the same kind has a way in from setup too
    // ...and SAYS WHAT IT READS before the owner hands a mailbox over (the setup sweep, 2026-10-28) - drafts wait for their press. Both at the card's foot, under its one move
    const foot = MAIL_CARDS.includes(conn.Type) && (
      <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1, minHeight: 30, pt: 1.5, mt: 0.5, borderTop: `1px solid ${BORDER}` }}>
        <Typography variant="body2" data-tq-mail-reads="" sx={{ color: DIM }}>{MAIL_READS}</Typography>
        <ConnectorIdentity conn={conn} reload={reload} onCreated={onCreated} addOnly />
      </Box>);
    // Microsoft is one sign-in, nothing to type; an AI card's key becomes the AI (firstrun.choose_key) - the same card either way
    if (conn.Type === "outlook") return (
      <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
        <MsSignIn conn={conn} cfg={cfg} setCfg={setCfg} reload={reload} onSignedIn={onConnected} problem={problem} onProblem={onProblem} plain />
        {foot}
      </Box>
    );
    // an AI card asks only what it cannot run without - its key first; then, on a provider whose model must be named, a model from the
    // ones that key lists (firstrun: `models`), the one preselected only where it is the only one. HIPAA AI's gateway names its own
    // ...a local model server is the one with no key and no default model (llm: keyless ollama, its model named): Connect stayed shut
    // on its "optional" key box, and its one required box was not on the form
    const keyless = KEYLESS_AI.includes(conn.Type);
    const keep = SIMPLE_FIELDS[conn.Type] || m.fields.map((f) => f[1])
      .filter((k) => !isAI || ((k !== "model" || keyless) && (k !== "base_url" || conn.Type === "hipaa_ai")));
    const ready = isAI ? (keyless ? !!(cfg.model || "").trim() : !!secret.trim()) && !needsGateway(conn, cfg)
      && (!listed || !!(cfg.model || "").trim()) : !!(cfg.address || "").trim() && !!secret.trim();
    // ...what went wrong is the page's to say where it asks for it (`onProblem`, setup: under its heading, once), else the card's own line
    // ...but an AI's is on its own step (keySteps)
    const failed = (detail) => { onStepFailed?.(!!isAI); return onProblem && !isAI ? onProblem(detail) : setTest({ ok: false, detail }); };
    const connect = async () => {
      setBusy("save"); setTest(null); onStepFailed?.(false); onProblem?.("", true);
      try {
        const { data } = isAI
          ? await api.post("/api/setup/first-run/key", { type: conn.Type, key: secret, cid: conn.ConnectorId, config: cfg }, { timeout: 200000 })
          : await api.post("/api/setup/first-run/mail",
            { type: conn.Type, cid: conn.ConnectorId, address: cfg.address || "", password: secret, host: cfg.imap_host || "",
              port: String(cfg.imap_port || ""), out_host: cfg.smtp_host || "", out_port: String(cfg.smtp_port || "") }, { timeout: 150000 });
        // a key that works but waits on its model is not a failure: the list and its heading say what is next
        onProblem?.("");
        if (data.ok) setTest({ ok: true, detail: data.why }); else if (!data.models) failed(data.why);
        if (data.models) { setListed(data.models); if (data.models.length === 1) setCfg((c) => ({ ...c, model: data.models[0] })); }
        // refused, the first run reads its state again so the Advisor's line says why at once - not at the next poll (2026-10-19)
        if (data.ok) { setSecret(""); onConnected?.(data); } else reload?.();
      } catch (e) { failed(`${e?.response?.data?.detail || e?.message || "That didn't work."} Press Connect to try again.`); }
      setBusy("");
    };
    // white is the box's, not its hint's: on the root it drew a white band under every field; the hint's link in the app's ink
    const boxSx = { "& .MuiInputBase-root": { bgcolor: "var(--tq-panel, #fff)" }, "& .MuiFormHelperText-root": { mx: 0 }, "& .MuiFormHelperText-root a": { color: "var(--tq-link, #41525f)" } };
    const at_ = /@([^@\s]+\.[^@\s]+)$/.exec((cfg.address || "").trim())?.[1];       // ...left empty, firstrun.connect_mail tries the usual name for that address
    // ...both servers and their ports, named as other mail apps name them (the owner, 2026-12-31: one "Mail server" box, and nowhere for the outgoing one or a port)
    const usual = (h) => (at_ ? `Leave empty for ${h}.${at_}` : "Leave empty for the usual one");
    const servers = { imap_host: ["Incoming mail server", usual("imap")], imap_port: ["Incoming port", "Leave empty for 993"], smtp_host: ["Outgoing mail server", usual("smtp")], smtp_port: ["Outgoing port", "Leave empty for 587"] };
    const boxes_ = SIMPLE_FIELDS.imap.flatMap((k) => (conn.Type === "imap" && servers[k] ? [[servers[k][0], k, "", servers[k][1]]] : [])),
      plain_ = m.fields.filter(([, key]) => keep.includes(key) && !boxes_.some((b) => b[1] === key));
    const box = ([label, key, ph, helper]) => <TextField key={key} size="small" label={label} placeholder={ph || ""} value={cfg[key] || ""} sx={boxSx}
      helperText={helper} onChange={(e) => setCfg({ ...cfg, [key]: e.target.value })} />;
    const saying = (words) => <Typography variant="body2" data-tq-checking="" sx={{ color: DIM }}>{words}</Typography>;
    const form = <>
        {conn.Type === "hipaa_ai" && <GatewayDiagnostics cfg={cfg} setCfg={setCfg} />}
        {conn.Type === "imap" && /@(outlook|hotmail|live|msn)\.|office365|outlook\.office/i.test(`${cfg.address || ""} ${cfg.imap_host || ""}`) && (
          <Typography variant="body2" sx={{ color: "var(--tq-danger, #6b2733)", fontWeight: 600 }}>
            That is a Microsoft mailbox - use the Microsoft 365 / Outlook card instead.</Typography>
        )}
        {conn.Type === "gmail" && <GmailSteps />}
        {isAI && m.secretLabel === "API key" && !keyless && <KeyLine type={conn.Type} />}
        <Box sx={PAIRS}>
        {plain_.map(box)}
        {m.secretLabel && <TextField size="small" type="password" label={conn.Type === "gmail" ? "App Password" : m.secretLabel} value={secret} sx={boxSx}
          onChange={(e) => { setSecret(e.target.value); if (test && !test.ok) { setTest(null); onStepFailed?.(false); } }} helperText={SIMPLE_HINT[conn.Type] || (KEY_AT[conn.Type] ? "" : isAI ? (m.howto || [])[0] : (m.howto || [])[1]) || ""} />}
        {boxes_.map(box)}
        {listed && <TextField select required size="small" label="Model" value={cfg.model || ""} sx={boxSx} data-tq-pick-model=""
          onChange={(e) => setCfg({ ...cfg, model: e.target.value })} helperText="The models your key lists - pick the one it should run.">
          {listed.map((x) => <MenuItem key={x} value={x} sx={{ fontSize: 13 }}>{x}</MenuItem>)}</TextField>}
        </Box>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.25, flexWrap: "wrap" }}>
          <Button variant="contained" disableElevation disabled={busy === "save" || !ready} onClick={connect}>
            {busy === "save" ? <CircularProgress size={14} sx={{ color: "#fff" }} /> : "Connect"}</Button>
          {/* the check says what it is doing and how long it takes: an empty grey spinner read as stuck (the UI audit, 2026-10-21) */}
          {busy === "save" && !isAI && saying("Checking your mailbox: signing in, opening your mail and trying your outgoing server. A minute or so - it is all right to wait.")}
        </Box>
    </>;
    return (
      <Box data-tq-simple-mail={conn.Type} sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>
        {isAI ? <NumberedSteps running={busy === "save"} rows={keySteps({ name: conn.Name, keyless, listed: !!listed, busy: busy === "save", why: test && !test.ok ? test.detail : "",
          form: <Box sx={{ display: "flex", flexDirection: "column", gap: 1.5 }}>{form}</Box> })}>{busy === "save" && saying("It sorts one made-up email, a minute or two. It is all right to wait.")}</NumberedSteps> : form}
        {!(isAI && test && !test.ok) && <TestLine test={test || (problem && !onProblem && busy !== "save" ? { ok: false, detail: problem } : null)} mt={0} />}
        {foot}
      </Box>
    );
  }
  // ...said by the note, or by the press in the open sign-in row - never both
  const trouble = (test && !test.ok && { kind: test.kind || "other", title: test.title || "That didn't work", line: test.detail }) || (test?.ok ? null : troubleOf(conn, { needs, noModel, newKey: fresh || !!secret.trim() || busy === "test" }))
    || (isAI && conn.FellBack ? { kind: "service", title: "Another AI is standing in", line: conn.FellBack } : null);
  const fix = fixOf(trouble, signs), here = at.open.has("signin");
  const onFix = () => { if (fix.does === "test") { connect(); return; } setTest(null); at.show("signin"); setTimeout(() => lightStep(document.querySelector('[data-tq-row="signin"]')), 60); };
  return (
    <DraftProvider value={draft.ctx}>
    {/* a box left saves what its typing was waiting to save */}
    <Box onBlur={draft.flush}>
      {note}
      {/* IN SETUP it opens on what it is for and whose job it may be (2026-12-31: "Ingest Slack channels with a bot token" to somebody who has never made one) */}
      {embedded && <Typography data-tq-setup-whose="" sx={{ fontSize: 14, color: INK }}>This part is for whoever looks
        after {conn.Name} at your company, and it may take them a few minutes. If that isn't you, press Show all and start with your email - you can add {conn.Name} later.</Typography>}
      <CardPage conn={conn} reload={reload} onBack={onBack} onCreated={onCreated} bare={embedded} desc={m.desc} channel={m.channel}
        guide={m.howto || []} agent={conn.Type === "whatsapp" ? null : m.agent || []} at={at} rows={rows} st={draft.st}
        flip={(creds || !!conn.Active || !!conn.LastSyncAt) && { on: !!conn.Active, set: setActive, off: draft.flipping || (noModel && !conn.Active) }}
        trouble={trouble} noteOpen={!(here && test) && busy !== "test" || !here} fix={fix} onFix={onFix} fixing={busy === "test"}
        /* ...no Set up with AI on a sign-in card (Outlook, Teams, Gmail): under its one button, one more thing to read for nothing (the setup sweep, 2026-10-28) */
        foot={!NO_AI_WALK.includes(conn.Type) && <AiSetup conn={conn} steps={m.howto || []} fields={m.fields || []} secretLabel={m.secretLabel} agentSteps={m.agent || []} reload={reload} />} />
    </Box>
    </DraftProvider>
  );
}

/* ── A MACHINE'S CARD (SQL Server, WinRM): its boxes and one Connect; the reports on it are built under Reports ── */
// each box saves itself (useBoxesSave) and switches the card on, as its Save did - the card has no switch of its own
function MachineCard({ conn, reload, onBack, onCreated, desc, guide, agent, aiFields = undefined, who, ready = () => true, children }) {
  const [cfg, setCfg] = useState(parse(conn.ConfigJson)), [base, setBase] = useState(cfg);
  const [secret, setSecret] = useState(""), [test, setTest] = useState(null), [busy, setBusy] = useState(false);
  const boxes = useBoxesSave({ cid: conn.ConnectorId, cfg, setCfg, base, rebase: setBase, secret, setSecret, extra: { Active: true }, onSaved: () => { setTest(null); reload(); } });
  const done = !!conn.LastSyncAt && !conn.LastError, at = useRows(done ? "" : "signin"), here = at.open.has("signin");
  const connect = async () => {
    setBusy(true); setTest(null);
    try {
      if (!(await boxes.flush())) setTest({ ok: false, detail: "That didn't save. The box above says why." });
      else { const { data } = await api.post(`/api/connectors/${conn.ConnectorId}/test`); await reload(); setTest(data); if (data.ok) at.only(""); }
    } catch (e) { setTest({ ok: false, detail: e?.response?.data?.detail || "Taskuary couldn't check it just now. Try again." }); }
    setBusy(false);
  };
  const trouble = (test && !test.ok && { kind: test.kind || "other", title: test.title || "That didn't work", line: test.detail }) || (test?.ok ? null : troubleOf(conn)), fix = fixOf(trouble);
  const box = (k) => ({ onBlur: boxes.flush, InputProps: { endAdornment: boxes.tick(k) } });
  return (
    <CardPage conn={conn} reload={reload} onBack={onBack} onCreated={onCreated} desc={desc} guide={guide} agent={agent} channel="data" at={at}
      trouble={trouble} fix={fix} fixing={busy} noteOpen={!here || (!test && !busy)} onFix={() => (fix.does === "test" ? connect() : at.show("signin"))}
      foot={<AiSetup conn={conn} steps={guide} fields={aiFields} agentSteps={agent} reload={reload} />}
      rows={[{ id: "signin", label: "Sign-in", value: test?.ok ? test.detail : who(cfg), body: (
        <Box sx={{ display: "flex", flexDirection: "column", gap: 1.75, maxWidth: 460, pt: 0.75 }}>
          {children({ cfg, setCfg, secret, setSecret, box, tick: boxes.tick })}
          <ConnectPress connected={done} busy={busy} disabled={!ready(cfg)} onClick={connect} />
          <TestLine test={busy ? null : test} mt={0} />
        </Box>) }]} />
  );
}
// THE ODBC DRIVERS ARE ASKED FOR BY THE CARD THAT PICKS ONE: every open of Connections asked the machine for them, for a card most
// people never open (the overnight setup walk, 2026-10-26)
const SQL_AUTH = [["windows", "Windows (this computer's account)"], ["sql", "SQL login"], ["entra", "Microsoft Entra (signs in in your browser)"], ["entra_default", "Microsoft Entra (this computer's Azure sign-in)"]];
const pick = { bgcolor: "var(--tq-panel, #fff)" };
function MssqlDetail({ conn, reload, onBack, onCreated }) {
  const [drivers, setDrivers] = useState([]);
  useEffect(() => { api.get("/api/mssql/drivers").then(({ data }) => setDrivers(data.data || [])).catch(() => {}); }, []);
  if (!conn) return null;
  return (
    <MachineCard conn={conn} reload={reload} onBack={onBack} onCreated={onCreated} guide={MSSQL_HOWTO} agent={MSSQL_AGENT}
      desc="The connection only. Build the scheduled reports on it under Reports." who={(c) => [c.server, c.database].filter(Boolean).join(" · ")}>
      {({ cfg, setCfg, secret, setSecret, box, tick }) => {
        // ...ENTRA SIGNS IN WITHOUT A PASSWORD (mssql.ENTRA): his browser for "entra", its username the account it offers; this machine's Azure sign-in
        // (az login, a managed identity) for "entra_default" - Azure SQL's own (the owner, 2026-12-14)
        const auth = cfg.auth || "windows", put = (k) => (e) => setCfg({ ...cfg, [k]: e.target.value });
        return <>
          <TextField label="Server" placeholder="localhost  ·  localhost\SQLEXPRESS  ·  HOST\INSTANCE" value={cfg.server || ""} sx={pick} onChange={put("server")} {...box("server")} />
          <TextField label="Database" placeholder="master" value={cfg.database || ""} sx={pick} onChange={put("database")} {...box("database")} />
          <TextField select label="Signs in with" value={auth} sx={pick} onChange={put("auth")} InputProps={{ endAdornment: <Box sx={{ mr: 3 }}>{tick("auth")}</Box> }}>
            {SQL_AUTH.map(([v, l]) => <MenuItem key={v} value={v} sx={{ fontSize: 13 }}>{l}</MenuItem>)}</TextField>
          {["sql", "entra"].includes(auth) && <TextField label={auth === "entra" ? "Entra account (optional)" : "Username"} value={cfg.username || ""} sx={pick} onChange={put("username")} {...box("username")} />}
          {auth === "sql" && <TextField label="Password" {...(conn.HasSecret ? SAVED_BOX : {})} type="password" value={secret} onChange={(e) => setSecret(e.target.value)} sx={pick} {...box("Secret")} />}
          <TextField select label="Driver" value={cfg.driver || ""} sx={pick} onChange={put("driver")} SelectProps={{ displayEmpty: true }} InputLabelProps={{ shrink: true }}
            InputProps={{ endAdornment: <Box sx={{ mr: 3 }}>{tick("driver")}</Box> }}>
            <MenuItem value="" sx={{ fontSize: 13 }}>The newest one installed</MenuItem>
            {drivers.map((d) => <MenuItem key={d} value={d} sx={{ fontSize: 13 }}>{d}</MenuItem>)}</TextField>
        </>;
      }}
    </MachineCard>
  );
}
function WinrmDetail({ conn, ...p }) {
  if (!conn) return null;
  return (
    <MachineCard conn={conn} {...p} guide={WINRM_HOWTO} agent={WINRM_AGENT} aiFields={[["Machine name", "host"]]} ready={(c) => !!c.host} who={(c) => c.host || ""}
      desc="Runs PowerShell on a machine you can sign in to, with your Windows account. Build the scheduled reports on it under Reports.">
      {({ cfg, setCfg, box }) => <TextField label="Machine name" placeholder="NWWEB01" value={cfg.host || ""} sx={pick} onChange={(e) => setCfg({ ...cfg, host: e.target.value })} {...box("host")} />}
    </MachineCard>
  );
}

/* ── Reason Network: a program the owner installs; the card finds it, holds who is trusted, and shows the network ── */
function ReasonDetail({ conn, reload, onBack, onCreated }) {
  const at = useRows("signin");
  return (
    <CardPage conn={conn} reload={reload} onBack={onBack} onCreated={onCreated} at={at} guide={[
      "Follow the installation link under Sign-in to install Reason Network and sign in on this computer.",
      "Reopen this card. Check the account shown and turn on Taskuary monitoring.",
      "Review who can reach your agents. Enable the trusted people setting and choose your teammates.",
    ]} rows={[{ id: "signin", label: "Sign-in", body: <ReasonPanel conn={conn} reload={reload} /> }]} />
  );
}

/* ── Agent Desktop: Vercel's agent-desktop, which the owner installs; the card finds it and holds the one switch (agentdesktop.py) ── */
function DesktopDetail({ conn: savedConn, reload, onBack, onCreated }) {
  // the switch is the card's own press, saved at once as on every connection (useCardDraft.setOn) - the card has nothing else to save
  const draft = useCardDraft(savedConn, [], reload);
  const { conn } = draft;
  const [tool, setTool] = useState(null);
  const [test, setTest] = useState(null);
  const [busy, setBusy] = useState("");
  useEffect(() => {
    api.get("/api/cli/detect").then(({ data }) => setTool((data.tools || []).find((t) => t.name === "agent-desktop") || {})).catch(() => setTool({}));
  }, []);
  const runTest = async () => {
    setBusy("test"); setTest(null);
    try { setTest((await api.post(`/api/connectors/${conn.ConnectorId}/test`)).data); }
    catch (e) { setTest({ ok: false, detail: e?.response?.data?.detail || "test call failed" }); }
    setBusy(""); reload();
  };
  const at = useRows("program");
  return (
    <CardPage conn={conn} reload={reload} onBack={onBack} onCreated={onCreated} at={at} st={draft.st}
      flip={{ on: !!conn.Active, off: draft.flipping, set: (on) => draft.ctx.stageConn({ ConnectorId: conn.ConnectorId, Active: on }) }}
      state={conn.Active ? "Your agents may use desktop apps on this computer" : "Off - your agents leave desktop apps alone"}
      desc={<>Your agents read and operate the desktop apps on this computer through the list of buttons and boxes each app keeps, not screenshots, with Vercel{" "}
        <a href={tool?.url || "https://github.com/vercel-labs/agent-desktop"} target="_blank" rel="noreferrer">agent-desktop</a>. Only your own tasks get it, never one from someone you
        have not vouched for. A step that would send, pay, delete or submit waits on the task for your Approve.</>}
      guide={[
        "Install agent-desktop on this computer with the command shown under Program.",
        "Reopen this card and check that Taskuary found the program. Press Test to try it.",
        "Turn the card on when you want your agents to work in local apps.",
      ]}
      rows={[{ id: "program", label: "Program", value: !tool ? "" : tool.installed ? "Installed" : "Not installed", body: <Box sx={{ display: "flex", flexDirection: "column", gap: 1.25, alignItems: "flex-start" }}>
        {tool && !tool.installed && <Typography variant="body2" sx={{ color: DIM }}>Install it yourself with <CopyValue value={tool.install || "npm install -g agent-desktop"} />, then press Test. Taskuary never installs or updates it.</Typography>}
        {tool?.installed && <Typography variant="body2" sx={{ color: DIM, overflowWrap: "anywhere" }}>Found at <code>{tool.path}</code></Typography>}
        {toolUpdateLine(tool) && <Typography variant="body2" data-tool-update="" sx={{ color: DIM }}>{toolUpdateLine(tool)}</Typography>}
        <Typography variant="body2" sx={{ color: INK }}>{DESKTOP_HOW}</Typography>
        <ConnectPress connected busy={busy === "test"} onClick={runTest} />
        <TestLine test={test} mt={0} />
        {draft.err && <Typography role="alert" sx={{ color: "var(--tq-danger, #8a3646)", fontSize: 12 }}>{draft.err}</Typography>}
      </Box> }]} />
  );
}

/* A vendor MCP server, an installed skill, or both. */
const AGENT_TOOLS = new Set([...CATALOGUE.filter((c) => c.mcp).map((c) => c.type), "video_use"]);
const toolDesc = c => {
  if (c.Type === "video_use" ? c.Active : connStateOf(c) === "connected") return lineOf(c.Type) || "Connected";
  if (c.Type === "video_use") return NOT_SET_UP;
  if (CATALOGUE.find(x => x.type === c.Type)?.mcp?.terminal_only) return "Terminal access only";
  return c.State?.line || NOT_SET_UP;
};
// A SYSTEM'S TWO WAYS IN, TWO EQUAL CHOICES (the owner, 2026-11-10: "it's mcp vs api for cards. there should be 2 options.. yes"): the page's
// tabs, each saying what that way gives and whether it is set up; the chosen way's own page is drawn under them. A system with one way has no
// choice (connectorCatalog.waysOf is null), and its card on the grid reads connected when either way is (oneCardPerSystem)
function AgentToolDetail({ conn, reload, onBack, onCreated }) {
  const card = CATALOGUE.find(c => c.type === conn.Type);
  const [st, setSt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tok, setTok] = useState("");
  const id = conn.ConnectorId, sign = signState(st);
  const signing = sign === "signing";
  const look = useCallback(async () => {
    try {
      const { data } = await api.get(`/api/connectors/${id}/tool`);
      setSt(data);
    } catch { setError("Could not check the connection. Try again."); }
  }, [id]);
  useEffect(() => { look(); }, [look]);
  const held = !!st?.held?.signed_in;
  useEffect(() => {
    if (!signing) return;
    const timer = setInterval(look, 3000);
    return () => clearInterval(timer);
  }, [signing, look]);
  const wasHeld = useRef(null);
  useEffect(() => {
    if (wasHeld.current === false && held) reload();
    wasHeld.current = st ? held : null;
  }, [held, st, reload]);
  const connect = async () => {
    setBusy(true); setError("");
    try {
      const data = await connectTool(api, id, st, tok);
      setTok(""); setSt(data);
      const issues = (data.said || []).filter(line => /failed|did not|could not|would not/i.test(line));
      setError(issues.join(" "));
      reload();
    } catch (e) { setError(e?.response?.data?.detail || "Could not finish setup. Try again."); }
    finally { setBusy(false); }
  };
  const terminals = Object.entries(st?.clis || {}).filter(([, v]) => v.here);
  const local = !!card.mcp?.terminal_only && !held, skill = st?.skill;
  const done = st?.ready && (!st.url || sign === "in") && (local || conn.Active);
  const press = busy ? "Connecting…" : signing ? "Finish in browser…" : !card.mcp ? "Install" : "Connect";
  const status = (name, v) => (
    <Box key={name} sx={{ display: "flex", justifyContent: "space-between", gap: 2, py: 1, borderBottom: `1px solid ${BORDER}` }}>
      <Typography variant="body2">{name}</Typography>
      <Typography variant="body2" sx={{ color: v.signed_in ? INK : DIM }}>{v.disabled ? "Off" : v.signed_in ? "Connected"
        : v.signing_in ? "Waiting for browser approval" : v.signed_in === null ? "Could not verify sign-in" : "Not connected"}</Typography>
    </Box>);
  const at = useRows("signin");
  return (
    <CardPage conn={conn} reload={reload} onBack={onBack} onCreated={onCreated} desc={card.desc} at={at} skills={!local}
      guide={() => <>
        <Steps steps={toolGuide(card)} conn={conn} />
        {card.mcp?.docs && <Typography variant="body2" sx={{ mt: 1.5 }}><a href={card.mcp.docs} target="_blank" rel="noreferrer">{card.title} documentation</a></Typography>}
        {card.mcp && <Typography variant="caption" sx={{ display: "block", mt: 0.5, overflowWrap: "anywhere" }}>MCP server <code>{card.mcp.url}</code></Typography>}
      </>}
      rows={[{ id: "signin", label: card.mcp ? "Sign-in" : "Install", value: done ? "Done" : signing ? "Waiting for your browser" : "", body: <Box sx={{ maxWidth: 580 }}>
        {st?.demo ? <Alert severity="info">Connections are disabled in the demo.</Alert>
          : !st ? error ? <Button onClick={() => { setError(""); look(); }}>{btnLabel("try_again")}</Button> : <CircularProgress size={18} />
          : <>
            <Typography variant="body2" sx={{ mb: 1.5 }}>{local
              ? `${card.title} supports direct access in Claude Code and Codex. Taskuary agents cannot use these terminal sign-ins.`
              : !st.url ? "Install the skill for Claude Code on this computer."
              : st.token ? "Connect saves your token in Taskuary and configures Claude Code if installed."
              : "Connect sets up Taskuary and the terminals listed below. Each app may open a separate approval page in your browser."}</Typography>
            {!local && st.held && status("Taskuary agents", held && !conn.Active ? { disabled: true } : st.held)}
            {terminals.map(([key, v]) => status(key === "claude" ? "Claude Code" : "Codex", v))}
            {skill && <Typography variant="body2" sx={{ my: 1 }}><a href={skill.repo} target="_blank" rel="noreferrer">{skill.name}</a> {skill.here ? "installed" : "requires installation"}</Typography>}
            {local && !terminals.length && <Alert severity="info">Install Claude Code or Codex, then reopen this card.</Alert>}
            {(st.missing || []).filter(m => !/Claude Code.*computer|your token on this card/.test(m)).map(m =>
              <Typography key={m} variant="body2" sx={{ mt: 1 }}>Still needs {m}.</Typography>)}
            {st.token && !held && <TextField fullWidth size="small" type="password" label="Personal token" value={tok}
              onChange={e => setTok(e.target.value)} sx={{ mt: 2 }} helperText="How to set it up, below, says where to get one." />}
            {!done && <Button variant="contained" sx={{ mt: 2 }} disabled={busy || signing || (local && !terminals.length) || (st.token && !held && !tok.trim())}
              onClick={connect} startIcon={busy || signing ? <CircularProgress size={14} /> : null}>{press}</Button>}
          </>}
        {error && <Alert severity="warning" sx={{ mt: 1.5 }}>{error}</Alert>}
      </Box> }]} />
  );
}

/* ── What each DISCOVERED cloud object does. Same shape as the GitHub card's per-repo
   pickers, and the same reason: one bucket is a report source, the next should put every
   new file on the Timeline - that is a per-OBJECT decision, not a per-connection one.
   'report' is the default and polls nothing: the object is simply available on the
   Reports tab. A pick saves itself, as every field on the card does (useCardDraft). ── */
const CLOUD_MODES = [
  ["report", "report only — selectable under Reports, never polled"],
  ["feed", "feed — new items show up to read, never become work"],
  ["tasks", "tasks — new items are sorted and can become work"],
  ["off", "off — ignored entirely"],
];
// prefix -> (short type label, filter pill label). The prefix IS the type, so one place
// turns s3://… into "S3 bucket" for the row and "S3 buckets" for the pill.
const OBJ_TYPES = {
  "s3://": ["S3 bucket", "S3 buckets"],
  "logs://": ["CloudWatch log group", "log groups"],
  "blob://": ["blob container", "blob containers"],
  "law://": ["Log Analytics workspace", "workspaces"],
};
const objType = (addr) => Object.keys(OBJ_TYPES).find((p) => addr.startsWith(p)) || "";
const regionOf = (s) => { try { return JSON.parse(s.ConfigJson || "{}").region || ""; } catch { return ""; } };
const OBJ_KIND = (addr) => (OBJ_TYPES[objType(addr)] || ["object"])[0];
const objName = (addr) => addr.slice(objType(addr).length) || addr;
const PAGE_OBJ = 40;   // a 100-row wall is not a list; the rest is one click away

function CloudObjects({ conn, meta, objects, reload }) {
  const saveSrc = useSaveSource(reload);
  const [busy, setBusy] = useState(false);
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");     // "" = every type
  const [mode, setMode] = useState("");     // "" = every mode
  const [limit, setLimit] = useState(PAGE_OBJ);
  const [bulk, setBulk] = useState("");
  const setOne = async (s, m) => {
    await saveSrc({ SourceId: s.SourceId, ConfigJson: JSON.stringify({ ...parse(s.ConfigJson), mode: m }) });
  };
  const rediscover = async () => {
    setBusy(true);
    try { await api.post(`/api/connectors/${conn.ConnectorId}/test`); } catch { /* the card shows the error */ }
    setBusy(false); reload();
  };
  const modeOf = (s) => parse(s.ConfigJson).mode || "report";
  const needle = q.trim().toLowerCase();
  const shown = objects.filter((s) => (!kind || objType(s.Address) === kind)
    && (!mode || modeOf(s) === mode)
    && (!needle || s.Address.toLowerCase().includes(needle)));
  // the type pills only offer types this connection actually discovered
  const kinds = Object.keys(OBJ_TYPES).filter((p) => objects.some((s) => objType(s.Address) === p));
  // one decision for a whole filtered set: 46 buckets where 40 are amplify noise is a
  // search for "amplify" and one click, not 40 dropdowns
  const setAllShown = async (m) => {
    setBulk(m);
    for (const s of shown) {
      await saveSrc({ SourceId: s.SourceId, ConfigJson: JSON.stringify({ ...parse(s.ConfigJson), mode: m }) });
    }
    setBulk("");
  };
  return (
    <Box>
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 1.25 }}>
        Discovery asks your {meta.title.includes("Azure") ? "app registration" : "keys"} what they can see and lists
        it here. Everything arrives as <b>report only</b>: available to Reports, nothing polled. Switch one
        to <b>feed</b> or <b>tasks</b> and Taskuary starts watching it on every sync.
      </Typography>
      <Button size="small" variant="outlined" onClick={rediscover} disabled={busy} sx={{ mb: 1.5 }}
        startIcon={busy ? <CircularProgress size={11} /> : <SyncIcon sx={{ fontSize: 14 }} />}>
        {busy ? "Discovering…" : objects.length ? "Re-run discovery" : "Discover what I can access"}
      </Button>
      {!objects.length ? (
        <Empty title="Nothing discovered yet">Connect it, then press Discover what I can access.</Empty>
      ) : (
        <>
          <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", mb: 1 }}>
            <TextField size="small" placeholder="search by name…" value={q}
              onChange={(e) => { setQ(e.target.value); setLimit(PAGE_OBJ); }}
              sx={{ bgcolor: "var(--tq-panel, #fff)", width: 230 }}
              InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon sx={{ fontSize: 16, color: FAINT }} /></InputAdornment> }} />
            {kinds.length > 1 && (
              <FilterPills value={kind} onChange={(v) => { setKind(v); setLimit(PAGE_OBJ); }}
                options={[{ key: "", label: "all", n: objects.length },
                  ...kinds.map((p) => ({ key: p, label: OBJ_TYPES[p][1],
                    n: objects.filter((s) => objType(s.Address) === p).length }))]} />
            )}
            <FilterPills value={mode} onChange={(v) => { setMode(v); setLimit(PAGE_OBJ); }}
              options={[{ key: "", label: "any mode" },
                ...CLOUD_MODES.map(([v]) => ({ key: v, label: v }))
                  .filter((o) => objects.some((s) => modeOf(s) === o.key))]} />
          </Box>
          <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap", mb: 0.5 }}>
            <Typography variant="caption" sx={{ color: FAINT }}>
              {shown.length === objects.length ? plural(objects.length, "object")
                : `${shown.length} of ${objects.length} shown`}
            </Typography>
            {shown.length > 0 && shown.length < objects.length && (
              <>
                <Typography variant="caption" sx={{ color: FAINT }}>· set all {shown.length} shown to</Typography>
                {CLOUD_MODES.map(([v, label]) => (
                  <Box key={v} component="span" title={label}
                    onClick={() => !bulk && setAllShown(v)}
                    sx={{ fontSize: 11, fontWeight: 600, color: bulk ? FAINT : "var(--tq-link, #55697a)", cursor: bulk ? "default" : "pointer",
                      "&:hover": { textDecoration: bulk ? "none" : "underline" } }}>
                    {bulk === v ? `${v}…` : v}
                  </Box>
                ))}
              </>
            )}
          </Box>
          {!shown.length && <Empty>Nothing matches that search.</Empty>}
          {shown.slice(0, limit).map((s) => (
            <Box key={s.SourceId} sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 1, borderBottom: `1px solid ${BORDER}` }}>
              <Box sx={{ minWidth: 0, flex: 1 }}>
                <Typography sx={{ ...mono, color: INK, fontSize: 12.5 }} noWrap title={s.Address}>{objName(s.Address)}</Typography>
                <Typography variant="caption" sx={{ color: FAINT }}>
                  {OBJ_KIND(s.Address)}
                  {/* two regions can hold log groups with the SAME name - without this they are
                      two identical rows and no way to tell which one you just switched on */}
                  {regionOf(s) ? ` · ${regionOf(s)}` : ""}
                  {s.LastPolledAt ? ` · polled ${timeAgo(s.LastPolledAt)}` : ""}
                </Typography>
              </Box>
              <Select size="small" value={modeOf(s)} onChange={(e) => setOne(s, e.target.value)}
                sx={{ fontSize: 11.5, height: 26, minWidth: 108, ".MuiSelect-select": { py: 0.4 } }}>
                {CLOUD_MODES.map(([v, label]) => (
                  <MenuItem key={v} value={v} sx={{ fontSize: 12 }} title={label}>{v}</MenuItem>
                ))}
              </Select>
            </Box>
          ))}
          {shown.length > limit && (
            <Button size="small" onClick={() => setLimit(limit + PAGE_OBJ * 2)} sx={{ mt: 1 }}>
              show {Math.min(PAGE_OBJ * 2, shown.length - limit)} more of {shown.length - limit}
            </Button>
          )}
        </>
      )}
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 1 }}>
        <b>feed</b> and <b>tasks</b> watch for what is NEW since the last sync: a bucket reports each new object, a
        log group batches the matching lines into one item, a workspace runs its saved query. An object nothing
        discovered can still be typed in by hand as a report source under Reports.
      </Typography>
    </Box>
  );
}

/* ── shared detail for the DATA_META cards (database / aws / azure): fields + write-only
   secret + live Test; the connection only - reports are built under Reports. ── */
/* WHERE A VENDOR PUSHES (pushin.py: LINE, SendGrid Inbound Parse): the path to put after the owner's own public address. Read through
   the owner's door (/inbound) - SendGrid's carries the card's key - and shown once the card is saved, never typed. */
function PushAddress({ conn }) {
  const [path, setPath] = useState("");
  useEffect(() => { api.get(`/api/connectors/${conn.ConnectorId}/inbound`).then((r) => setPath(r.data.path)).catch(() => setPath("")); }, [conn.ConnectorId]);
  if (!path) return null;
  return (
    <Typography variant="caption" sx={{ color: FAINT, display: "block", lineHeight: 1.6,  }}>
      Point the vendor at your own public https address followed by <CopyValue value={path} />
      {" "}- a tunnel of yours (cloudflared, ngrok) to the Taskuary port on this computer. Only that path answers there.
    </Typography>
  );
}

/* A card whose credential is minted by signing in at the provider (QuickBooks): the box says
   what the provider's app must carry (the redirect URI), whether we are connected and to which
   company, and one button that opens the sign-in. The token comes back server-side. */
function OAuthConnect({ conn, meta, reload, onConnected }) {
  const [st, setSt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [token, setToken] = useState("");
  // ...read again when the card's saved keys change: the status was read once, when the card opened, so keys pasted and saved
  // left Sign in greyed under "Save first" until the card was closed and opened again (the owner, 2026-10-21: LinkedIn)
  // ...by everything it saved, a write-only client secret too (savedKey)
  const saved = savedKey(conn);
  const load = useCallback(async () => { try { setSt((await api.get(meta.connect.status(conn.ConnectorId))).data); } catch { /* the card still works */ } },
    [saved, meta]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [load]);
  // the sign-in happens in another tab; poll while it is likely underway so the box flips to
  // "connected" without a refresh
  // ...and when it stops waiting it SAYS so: the spinner used to vanish after three minutes and leave
  // the button as if nothing had been tried
  useEffect(() => {
    if (!busy) return undefined;
    const id = setInterval(load, 3000);
    const stop = setTimeout(() => { setBusy(false); setErr("Nothing came back from the sign-in in three minutes, so this stopped waiting. If you finished it, press the button again; otherwise start over."); }, 180000);
    return () => { clearInterval(id); clearTimeout(stop); };
  }, [busy, load]);
  const [url, setUrl] = useState("");   // the sign-in page that opened in another tab - a blocked popup needs it again
  // ...and a sign-in that came back while it was waiting is the card's press: never a card that opened signed in already
  const was = useRef(null);
  useEffect(() => { const now = !!st?.connected; if (now) setBusy(false); if (now && was.current === false) onConnected?.(); if (st) was.current = now; }, [st?.connected]);   // eslint-disable-line react-hooks/exhaustive-deps
  // Teller Connect is a script on THIS page, not a redirect: it opens the bank's sign-in in a
  // modal and calls back with the token, which goes straight to the server and nowhere else
  const teller = async () => {
    if (!window.TellerConnect) {
      await new Promise((ok, no) => { const s = document.createElement("script"); s.src = st.connect_js; s.onload = ok; s.onerror = () => no(new Error("Teller Connect did not load - is cdn.teller.io reachable from here?")); document.head.appendChild(s); });
    }
    setBusy(true);
    const tc = window.TellerConnect.setup({
      applicationId: st.application_id, environment: st.environment, products: ["transactions", "balance"],
      onSuccess: async (enr) => {
        try {
          await api.post(meta.connect.enroll(conn.ConnectorId), { access_token: enr.accessToken, enrollment_id: enr.enrollment?.id, institution: enr.enrollment?.institution?.name });
          await load(); reload();
        } catch (e) { setErr(e?.response?.data?.detail || "the token did not save"); }
        setBusy(false);
      },
      onExit: () => setBusy(false),
    });
    tc.open();
  };
  // SimpleFIN has no widget and no redirect: the owner links their banks at their own bridge
  // account and brings back a setup token. It is ONE-SHOT - the server spends it claiming the
  // access URL - so the field is cleared only on success, and the reason for a failure is shown
  // rather than swallowed: a token thrown away by a typo cannot be pasted again.
  const pasteToken = async () => {
    setBusy(true);
    try {
      await api.post(meta.connect.claim(conn.ConnectorId), { setup_token: token.trim() });
      setToken(""); await load(); reload();
    } catch (e) { setErr(e?.response?.data?.detail || "that token did not claim"); }
    setBusy(false);
  };
  const go = async () => {
    setErr("");
    try {
      if (meta.connect.widget === "token") return await pasteToken();
      if (meta.connect.widget === "teller") return await teller();
      // ...a POST where the server asks for one (oauth.py's start: only the owner's press, guard.DENIED to an agent)
      const { data } = await (meta.connect.post ? api.post : api.get)(meta.connect.start(conn.ConnectorId)); setUrl(data.url); window.open(data.url, "_blank", "noopener"); setBusy(true);
    } catch (e) { setErr(e?.response?.data?.detail || e?.message || "could not start the sign-in"); }
  };
  return (
    <Box>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
        {meta.connect.widget === "token" && (
          <TextField size="small" value={token} onChange={(e) => setToken(e.target.value)} disabled={busy}
            placeholder="setup token from your SimpleFIN account" sx={{ bgcolor: "var(--tq-panel, #fff)", minWidth: 260, flex: 1 }}
            inputProps={{ spellCheck: false, autoComplete: "off", style: { fontSize: 12.5 } }} />
        )}
        <Button variant="contained" disableElevation onClick={go}
          disabled={busy || !st?.has_app || (meta.connect.widget === "token" && !token.trim())}
          title={st?.has_app ? meta.connect.text : "Put the app's keys in the boxes above first"}>
          {busy ? <><CircularProgress size={12} sx={{ color: "#fff", mr: 1 }} /> {meta.connect.widget === "token" ? "Connecting…" : "Waiting for the sign-in…"}</> : st?.connected ? "Reconnect" : meta.connect.label}
        </Button>
        {st?.connected
          ? <Typography variant="body2" sx={{ color: "var(--tq-success, #47654a)", fontWeight: 600 }}>✓ Connected{st.member ? ` as ${st.member}` : ""}{st.realm_id ? ` · company ${st.realm_id}` : ""}{st.institution ? ` · ${st.institution}` : ""}{(st.env || st.environment) === "sandbox" ? " · sandbox" : ""}{st.days_left != null ? ` · ${plural(st.days_left, "day")} left on the sign-in` : ""}</Typography>
          : <Typography variant="body2" sx={{ color: DIM }}>{st?.has_app ? "Its keys are saved. Sign in to finish." : "Put the app's keys in the boxes above first."}</Typography>}
        {busy && url && !st?.connected && (
          <Typography variant="caption" sx={{ color: DIM, display: "flex", alignItems: "center", gap: 1, flexBasis: "100%" }}>
            Finish in the tab that opened. This page goes on by itself.
            <a href={url} target="_blank" rel="noreferrer">Open it again</a>
            <Button size="small" onClick={() => { setBusy(false); setUrl(""); }} sx={{ fontSize: 11.5, color: DIM }}>Cancel</Button>
          </Typography>
        )}
      </Box>
      {st?.bridge && !st?.connected && (
        <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75, lineHeight: 1.6 }}>
          Link your banks and get the token at <Box component="a" href={st.bridge} target="_blank" rel="noopener" sx={{ color: INK }}>{st.bridge.replace(/^https:\/\//, "")}</Box> \u2014 My Accounts \u2192 Apps \u2192 Get a setup token.
        </Typography>
      )}
      {st?.redirect_uri && (
        <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75, lineHeight: 1.6 }}>
          {/* named from the card, not hardcoded: three providers share this box now, and it told
              a Zoho owner their INTUIT app needed the URI. */}
          The {meta.title} app must list this redirect URL, exactly: <CopyValue value={st.redirect_uri} />
        </Typography>
      )}
      {err && <Typography variant="body2" sx={{ color: "var(--tq-danger, #6b2733)", mt: 0.75 }}>✗ {err}</Typography>}
    </Box>
  );
}

/* Which of a card's APIs its credentials reach (meta.apis): a row of small dots. One Amazon login can hold seller roles,
   Amazon Business roles or both, and the other API answers 403 - so Test fills the dots that answered, and a tick here
   is the owner's own say (the owner, 2026-10-30: "maybe make little fillable dots which api you have access to"). */
function ApiDots({ apis, cfg, setCfg }) {
  const on = Array.isArray(cfg.apis) ? cfg.apis : [];
  const flip = (k) => setCfg({ ...cfg, apis: on.includes(k) ? on.filter((x) => x !== k) : apis.map(([a]) => a).filter((a) => a === k || on.includes(a)) });
  return (
    <Box data-tq-api-dots="" sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
      <Typography variant="caption" sx={{ color: DIM }}>Reaches</Typography>
      {apis.map(([k, label]) => (
        <Box key={k} component="button" type="button" role="checkbox" aria-checked={on.includes(k)} onClick={() => flip(k)}
          title={on.includes(k) ? `${label}: answered the last check (or ticked) — click to untick` : `${label}: not reached — checking it fills this in, or click to tick`}
          sx={{ display: "inline-flex", alignItems: "center", gap: 0.6, border: 0, bgcolor: "transparent", p: 0, cursor: "pointer", font: "inherit" }}>
          <Box component="span" sx={{ width: 9, height: 9, borderRadius: "50%", border: `1.5px solid ${on.includes(k) ? "#47654a" : FAINT}`,
            bgcolor: on.includes(k) ? "#47654a" : "transparent", flexShrink: 0 }} />
          <Typography component="span" variant="caption" sx={{ color: on.includes(k) ? INK : DIM }}>{label}</Typography>
        </Box>
      ))}
    </Box>
  );
}

// WHAT THE AGENT'S ACT STARTS WITH, PER CONNECTION (the owner, 2026-11-05: "each connector should have settings what the action view looks
// like"): the choices the catalogue marks `setting` on this card's acts (a LinkedIn post's audience, post now or save as a draft), saved on the
// card as default_<key> like every other box here - no Save. The agent's proposal is filled from them (connectorcatalog.with_defaults), and
// the owner can still change each on the card before pressing.
function ActionDefaults({ type, cfg, setCfg, tick }) {
  const fields = settingsOf(type);
  if (!fields.length) return null;
  return <Box data-tq-action-defaults={type} sx={{ display: "flex", gap: 1.5, flexWrap: "wrap" }}>
    {fields.map((f) => <TextField key={f.key} select size="small" label={f.label} value={String(cfg[`default_${f.key}`] ?? f.default)} sx={{ bgcolor: "var(--tq-panel, #fff)", minWidth: 180 }}
      data-tq-action-default={f.key} onChange={(e) => setCfg({ ...cfg, [`default_${f.key}`]: e.target.value })} InputProps={{ endAdornment: tick(`default_${f.key}`) }}
      helperText="What a post an agent sets up starts with - you can change it on the post">
      {f.choices.map((c) => <MenuItem key={String(c.value)} value={String(c.value)} sx={{ fontSize: 13 }}>{c.label}</MenuItem>)}</TextField>)}
  </Box>;
}

function DataDetail({ conn: savedConn, meta, sources: savedSources = [], reload, onBack: leave, onCreated, byType = {}, onConnected }) {
  // as on a channel card, every field saves itself: what each discovered object is used for through the draft, the boxes on their own
  const draft = useCardDraft(savedConn, savedSources, reload);
  const { conn, sources } = draft;
  const onBack = leave;      // leaving saves what was still waiting to save (useCardDraft, useBoxesSave)
  const [cfg, setCfg] = useState(parse(conn?.ConfigJson));
  const [base, setBase] = useState(cfg);
  const [secret, setSecret] = useState("");
  const [test, setTest] = useState(null);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState("");
  const [fresh, setFresh] = useState(false);     // a new key since the last check (cardTrouble)
  // the AI setup: its button in the row below, its walk under it; a field it asks for brings the Connection tab up to be lit
  const ai = useAiWalk({ conn: conn || {}, steps: meta.howto || [], fields: meta.fields || [], secretLabel: meta.secretLabel,
    agentSteps: meta.agent || [], reload });
  // the settings only: a save never switches the card on - the switch below does that (#242)
  const boxes = useBoxesSave({ cid: conn?.ConnectorId, cfg, setCfg, base, rebase: setBase, secret, setSecret, writeOnly: conn?.WriteOnlyKeys || [],
    onSaved: (_, keys) => { if (keys?.includes("Secret")) setFresh(true); setTest(null); reload(); } });
  const at = useRows(() => (conn && conn.LastSyncAt && !conn.LastError ? "" : "signin"));
  if (!conn) return null;
  const objects = (sources || []).filter((s) => s.Channel === conn.Type && s.ConnectorId === conn.ConnectorId);
  // the borrow offer: only when the OTHER card actually has something to lend (a tenant app, a
  // Google client) - an offer to reuse nothing is worse than no offer
  const canReuse = !!(meta.reuse && meta.reuse.ok(byType[meta.reuse.from]));
  const useShared = async () => {
    // ...a write-only one is cleared by name (null): left out, the server keeps the one it holds (guard.keep_write_only)
    const next = { ...cfg }; (meta.reuse.clear || []).forEach((k) => { if ((conn.WriteOnlyKeys || []).includes(k)) next[k] = null; else delete next[k]; });
    setCfg(next); setBase(next); setBusy("save"); setMsg("");
    try {
      await api.post("/api/connectors", { ConnectorId: conn.ConnectorId, ConfigPatch: cfgPatch(cfg, next) });
      setMsg(`saved — using the ${meta.reuse.from} card's app ✓`);
      setBusy("test");
      const { data: t } = await api.post(`/api/connectors/${conn.ConnectorId}/test`);
      if (t?.ok && turnsOnAfterCheck(savedConn)) await api.post("/api/connectors", { ConnectorId: conn.ConnectorId, Active: true });
      setTest(t);
    } catch (e) { setTest({ ok: false, detail: e?.response?.data?.detail || "Couldn't switch to the shared app. Try again." }); }
    setBusy(""); reload();
  };

  const done = !!conn.LastSyncAt && !conn.LastError, here = at.open.has("signin");
  // saved, asked for real, and switched on the first time it answers - as on a channel card
  const connect = async () => {
    const first = turnsOnAfterCheck(savedConn);
    setBusy("test"); setTest(null); setMsg("");
    try {
      if (!(await boxes.flush())) { setBusy(""); setTest({ ok: false, detail: "That didn't save. The box above says why." }); return; }
      const { data: t } = await api.post(`/api/connectors/${conn.ConnectorId}/test`);
      if (t?.ok && first) await api.post("/api/connectors", { ConnectorId: conn.ConnectorId, Active: true });
      await reload(); setTest(t); setFresh(false);
      // the server saved the dots that answered; show them now - as saved, so they are not saved again
      if (Array.isArray(t?.apis)) { setCfg((c) => ({ ...c, apis: t.apis })); setBase((c) => ({ ...c, apis: t.apis })); }
      if (t?.ok) { at.only(meta.discovers ? "objects" : ""); onConnected?.(); }
    } catch (e) { setTest({ ok: false, detail: e?.response?.data?.detail || "Taskuary couldn't check it just now. Try again." }); }
    setBusy("");
  };
  const setActive = (on) => draft.ctx.stageConn({ ConnectorId: conn.ConnectorId, Active: on });
  const [needs, setNeeds] = useState([]);
  const signs = !!meta.connect && meta.connect.widget !== "token";
  const trouble = (test && !test.ok && { kind: test.kind || "other", title: test.title || "That didn't work", line: test.detail }) || (test?.ok ? null : troubleOf(conn, { needs, newKey: fresh || !!secret.trim() || busy === "test" })), fix = fixOf(trouble, signs);
  const act = (a) => async () => {
    setBusy(a.label); setMsg("");
    try { const r = (await api.post(a.post, a.body ? a.body(conn) : {})).data; setMsg(a.say ? a.say(r) : "Done"); }
    catch (e) { setTest({ ok: false, detail: e?.response?.data?.detail || `${a.label} didn't work. Try again.` }); }
    setBusy(""); reload();
  };
  const secretWords = fieldWords(meta.secretLabel, meta.secretHelp || SECRET_HELP);
  const meets = MEETING_CARDS.includes(conn.Type), roles = String(conn.Roles || "").split(",");
  const rows = [
    { id: "signin", label: meta.noSecret && !meta.connect ? (meta.search ? "Folders" : "Connection") : "Sign-in", value: test?.ok ? test.detail : done ? cfg.account || cfg.username || cfg.user || (conn.HasSecret ? "Saved" : meta.search ? "" : "Done") : "", bad: connStateOf(conn) === "signed_out", keep: true, body: (
      <Box sx={{ display: "flex", flexDirection: "column", gap: 1.75, maxWidth: 560, pt: 0.75 }}>
        {MS_ACCESS.includes(conn.Type) && <MsAccess conn={conn} onNeeds={setNeeds} />}
        {canReuse && (
          <Box>
            <Typography variant="body2" sx={{ fontWeight: 600, color: INK }}>{meta.reuse.title}</Typography>
            <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>{meta.reuse.text}</Typography>
            <Button size="small" variant="outlined" disabled={!!busy} onClick={useShared}>Use it and connect</Button>
          </Box>
        )}
        {meta.push && <PushAddress conn={conn} />}
        {/* a field's 4th entry says where to get what it asks for, under the box */}
        {/* ...and a write-only one (an app's client secret, guard.WRITE_ONLY_CONFIG) is masked: once saved the server never sends it
            back, so the box is empty and says it is saved - typed, it replaces the stored one */}
        {meta.fields.map((f) => <ConfigField key={f[1]} conn={conn} field={f} cfg={cfg} setCfg={setCfg} tick={boxes.tick(f[1])} onBlur={boxes.flush}
          {...(f[1] === "conn_str" && !(conn.WriteOnlyKeys || []).includes(f[1]) ? { multiline: true, minRows: 2 } : {})} />)}
        {!meta.noSecret && <TextField label={secretWords.label} {...(conn.HasSecret ? SAVED_BOX : {})}
          type="password" value={secret} onChange={(e) => setSecret(e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
          onBlur={boxes.flush} onKeyDown={(e) => { if (e.key === "Enter") connect(); }} InputProps={{ endAdornment: boxes.tick("Secret") }}
          helperText={secretWords.help} />}
        {/* ...the keys first, then the sign-in they make possible: it comes back connected, and is checked and switched on like any other */}
        {meta.connect && <OAuthConnect conn={conn} meta={meta} reload={reload} onConnected={connect} />}
        {meta.apis && <ApiDots apis={meta.apis} cfg={cfg} setCfg={setCfg} />}
        {(!signs || done || secret || (conn.HasSecret && connStateOf(conn) !== "signed_out")) && <ConnectPress connected={done} quiet={!meta.noSecret && !conn.HasSecret && !secret.trim()} busy={busy === "test"} onClick={connect} again={meta.discovers ? "Look again" : "Test"}>
          {/* a card's own verbs (the knowledge base's Reindex): one POST, the answer said in a line */}
          {(meta.actions || []).map((a) => <Button key={a.label} variant="outlined" disabled={!!busy} onClick={act(a)}>{busy === a.label ? <CircularProgress size={12} /> : a.label}</Button>)}
          {msg && <DoneMark>{msg.replace(/\s*✓\s*$/, "")}</DoneMark>}
        </ConnectPress>}
        <TestLine test={busy === "test" ? null : test} mt={0} />
      </Box>) },
    meta.discovers && { id: "objects", label: "What it can see", value: objects.length ? plural(objects.length, "item") : "Nothing found yet", body: <CloudObjects conn={conn} meta={meta} objects={objects} reload={reload} /> },
    meta.search && { id: "folders", label: "What it reads", body: <KbSources conn={conn} reload={reload} /> },
    meta.search && { id: "vectors", label: "Search by meaning", body: <KbVectors conn={conn} cfg={cfg} setCfg={setCfg} boxes={boxes} /> },
    meta.search && { id: "try", label: "Try a search", body: <KbSearch conn={conn} /> },
    settingsOf(conn.Type).length > 0 && { id: "defaults", label: "What a post starts with", body: <Box sx={{ pt: 0.75 }}><ActionDefaults type={conn.Type} cfg={cfg} setCfg={setCfg} tick={boxes.tick} /></Box> },
    meets && { id: "meetings", label: "Finished meetings", value: (conn.Type === "teams" ? cfg.meetings : roles.includes("trigger")) ? "Come in" : "Off", body: <MeetingsRow conn={conn} reload={reload} /> },
    repliesOf(conn.Type) && { id: "replies", label: "Replies", value: repliesOn(conn.Type, parse(conn.ConfigJson)) ? "Go back there" : "Off", body: <RepliesSwitch conn={conn} reload={reload} /> },
  ];
  return (
    <DraftProvider value={draft.ctx}>
    <Box onBlur={draft.flush}>
      <CardPage conn={conn} reload={reload} onBack={onBack} onCreated={onCreated} desc={meta.desc} guide={meta.howto || []} agent={meta.agent || []} channel="data" at={at} rows={rows} st={draft.st}
        flip={(done || !!conn.Active || !!conn.LastSyncAt) && { on: !!conn.Active, set: setActive, off: draft.flipping }}
        trouble={trouble} fix={fix} fixing={busy === "test"} noteOpen={!here || (!test && busy !== "test")} onFix={() => (fix.does === "test" ? connect() : (setTest(null), at.show("signin")))}
        foot={<AiWalkButton ai={ai} />} />
    </Box>
    </DraftProvider>
  );
}

/* What a connection IS to the hub. Three independent jobs - a system can do all three,
   or just be something the agents are allowed to touch. */
const ROLE_META = {
  trigger: ["Inbound trigger — creates work", "Poll it for new items, sort them, open tasks and draft replies. This is what turns a connection into work (mail, chats, GitHub issues…)."],
  feed: ["Feed — shows, never assigns", "Check it and show every new item to read, but stop there: no sorting, no AI, no task. Good for GitHub issues or a chatty channel you want to SEE without being handed."],
  report: ["Report source", "Selectable under Reports: query it on a schedule and put the (optionally AI-summarized) result under Reports on your work rail."],
  tool: ["Agent tool", "Named for the agents in SOUL.md as a system they may use — pull data from it, create and update things in it while working a task."],
};

// The GitHub DECISIONS live on the GitHub card: is GitHub the issue tracker for tasks (agents
// open/update issues as the team expects). They were buried in Settings as global switches, which
// read as Taskuary behavior instead of what they are - how this team uses this connector.
// The push switch is read by no gate: the repository's Authority decides (shellgate.trusted,
// scopes.CODE_HOST, presspolicy), so its words say that instead of promising what Off never did.
const GITHUB_PERMS = [
  ["use_as_tracker", "GitHub is the issue tracker",
   "On: your team runs on GitHub issues, so agents open and update them for the work they do. Off (default): Taskuary is the tracker - the task is the record - and agents never create issues or tracker items unless a task's ask explicitly says to."],
  ["agents_push", "Agents may push / deploy",
   "This switch has no effect. Check the connected repository's Authority under Reports and agents. With Read and write or Full authority (the default), agents can push to the default branch, comment and open pull requests without asking. With lower Authority, a regular push to a working branch on its own origin can still go ahead. Merges, releases and force-pushes require approval."],
];

// REPLIES ON THIS CARD (the owner, 2026-11-08: "do replying back new source as well"): a reply you Send on a task this card filed goes
// back on the item's own thread - what it becomes is the catalogue's `replies.says`. The switch starts where the catalogue says: on for a
// helpdesk or a chat, off for a public post. Nothing is ever sent without your Send; this only decides whether Send is offered.
const RepliesSwitch = ({ conn, reload }) => {
  const saveConn = useSaveConnector(reload);
  const cfg = JSON.parse(conn.ConfigJson || "{}"), r = repliesOf(conn.Type), on = repliesOn(conn.Type, cfg);
  const save = (patch) => saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify({ ...cfg, ...patch }) });
  const row = (checked, onChange, label, desc, disabled) => (
    <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1.5, py: 1.25, borderBottom: `1px solid ${BORDER}` }}>
      <Switch checked={checked} disabled={disabled} onChange={onChange} sx={{ mt: -0.5 }} />
      <Box sx={{ minWidth: 0 }}>
        <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>{label}</Typography>
        <Typography variant="body2" sx={{ color: DIM }}>{desc}</Typography>
      </Box>
    </Box>
  );
  return (
    <Box sx={{ mt: 1, maxWidth: 620 }}>
      {row(on, () => save({ replies: !on }), "Replies",
        `On: a reply you Send on a task from here goes back as ${r.says}. Off: nothing is sent back from here - you answer it there yourself.`)}
      {r.note && row(!!cfg.reply_note, () => save({ reply_note: !cfg.reply_note }), r.note, "Off: the reply goes to the person who wrote.", !on)}
    </Box>
  );
};

const GithubPerms = ({ conn, reload }) => {
  const saveConn = useSaveConnector(reload);
  const cfg = JSON.parse(conn.ConfigJson || "{}");
  const toggle = async (key) => {
    await saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify({ ...cfg, [key]: !cfg[key] }) });
  };
  return (
    <Box sx={{ mt: 1, maxWidth: 620 }}>
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.5 }}>
        OUTBOUND — what the coding agent may do <b>on GitHub</b> while it works your tasks. Unrelated
        to <b>What becomes work</b>, which only controls what comes <b>in</b>.
      </Typography>
      {GITHUB_PERMS.map(([key, label, desc]) => (
        <Box key={key} sx={{ display: "flex", alignItems: "flex-start", gap: 1.5, py: 1.25, borderBottom: `1px solid ${BORDER}` }}>
          <Switch checked={!!cfg[key]} onChange={() => toggle(key)} sx={{ mt: -0.5 }} />
          <Box sx={{ minWidth: 0 }}>
            <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>{label}</Typography>
            <Typography variant="body2" sx={{ color: DIM }}>{desc}</Typography>
          </Box>
        </Box>
      ))}
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 1 }}>
        The issue tracker switch is part of what every agent session is told, and of the SOUL.md line
        describing this connection. A task whose ask explicitly says "open an issue" may always do
        so, whatever the switch says.
      </Typography>
    </Box>
  );
};

/* WHAT CLOSE OUT DOES ON GITHUB (the owner, 2026-09-28: "let's make this on the connector setup ... what close/merge pr
   does and what permissions they need"). Your CHOICES only: what each repository requires - protection, required checks
   and reviews - is read from GitHub for every pull request at close-out time (ghcloseout.assess), never copied here.
   The connection holds the defaults; a repository can override them. The keys and defaults are ghcloseout.DEFAULTS. */
const CLOSEOUT_DEFAULTS = { pr: "merge", method: "squash", red: "merge", anyway: false, update: true, rerun: true, issue: true, comment: true };
const CLOSEOUT_PICKS = [
  ["pr", "Finishing a task from a pull request", [["merge", "Merges it"], ["task", "Only closes the task - you merge on GitHub"]]],
  ["method", "Merge method", [["squash", "Squash"], ["merge", "Merge commit"], ["rebase", "Rebase"]],
    "Used when the repository allows it; otherwise the first method it does."],
  ["red", "Red checks the repository does not require", [["merge", "Merge anyway, with a note"], ["ask", "Stop and ask me"]]],
];
const CLOSEOUT_SWITCHES = [
  ["update", "Offer Update branch", "When a pull request is behind a repository that requires it up to date, and its author allows maintainer edits."],
  ["rerun", "Offer Re-run checks", "When checks failed - re-runs the failed Actions jobs on the pull request."],
  ["issue", "Finishing a task from an issue closes it", "Your reply is its closing comment."],
  ["comment", "Post your reply as the closing comment", "On the pull request or issue, with the merge or close - even with Reply to issue/PR authors off."],
  ["anyway", "Finish anyway, past the repository's own rules", "Off by default. Only for a repository where the token is an admin, and only on your press - the card says it is bypassing."],
];

const GithubCloseout = ({ conn, mine, reload }) => {
  const saveConn = useSaveConnector(reload), saveSrc = useSaveSource(reload);
  const cfg = JSON.parse(conn.ConfigJson || "{}");
  const co = { ...CLOSEOUT_DEFAULTS, ...(cfg.closeout || {}) };
  const [check, setCheck] = useState(null);
  const [busy, setBusy] = useState(false);
  const save = async (patch) => {
    await saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify({ ...cfg, closeout: { ...co, ...patch } }) });
  };
  const saveRepo = async (s, key, v) => {
    const gc = JSON.parse(s.ConfigJson || "{}");
    const own = { ...(gc.closeout || {}) };
    if (v === "") delete own[key]; else own[key] = key === "anyway" ? v === "on" : v;
    await saveSrc({ SourceId: s.SourceId, ConfigJson: JSON.stringify({ ...gc, closeout: own }) });
    reload();
  };
  const runCheck = async () => {
    setBusy(true);
    try { setCheck((await api.get("/api/github/closeout-check")).data.data || []); }
    catch (e) { setCheck([{ repo: "", error: e?.response?.data?.detail || "could not ask GitHub" }]); }
    setBusy(false);
  };
  const pick = (value, onChange, options, sx) => (
    <Select size="small" displayEmpty value={value} onChange={(e) => onChange(e.target.value)} sx={{ fontSize: 12, height: 28, ".MuiSelect-select": { py: 0.4 }, ...sx }}>
      {options.map(([v, label]) => <MenuItem key={v} value={v} sx={{ fontSize: 12 }}>{label}</MenuItem>)}
    </Select>
  );
  return (
    <Box sx={{ mt: 1, maxWidth: 640 }}>
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.5 }}>
        What <b>{btnLabel("approve", "action")}</b> does on GitHub when a task an agent finished comes to you. These are your choices; what each
        repository <b>requires</b> (branch protection, required checks and reviews) is read from GitHub for every pull request,
        and the card only offers what it allows.
      </Typography>
      {CLOSEOUT_PICKS.map(([key, label, options, hint]) => (
        <Box key={key} sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 1, borderBottom: `1px solid ${BORDER}` }}>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>{label}</Typography>
            {hint && <Typography variant="body2" sx={{ color: DIM }}>{hint}</Typography>}
          </Box>
          {pick(co[key], (v) => save({ [key]: v }), options)}
        </Box>
      ))}
      {CLOSEOUT_SWITCHES.map(([key, label, desc]) => (
        <Box key={key} sx={{ display: "flex", alignItems: "flex-start", gap: 1.5, py: 1.25, borderBottom: `1px solid ${BORDER}` }}>
          <Switch checked={!!co[key]} onChange={() => save({ [key]: !co[key] })} sx={{ mt: -0.5 }} />
          <Box sx={{ minWidth: 0 }}>
            <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>{label}</Typography>
            <Typography variant="body2" sx={{ color: DIM }}>{desc}</Typography>
          </Box>
        </Box>
      ))}
      {mine.filter((s) => s.Active).length > 0 && (
        <Box sx={{ mt: 1.5 }}>
          <Typography variant="caption" sx={{ color: FAINT, fontSize: 11 }}>Per repository — where one differs</Typography>
          {mine.filter((s) => s.Active).map((s) => {
            const own = JSON.parse(s.ConfigJson || "{}").closeout || {};
            const val = (k) => (own[k] === undefined ? "" : k === "anyway" ? (own[k] ? "on" : "off") : own[k]);
            return (
              <Box key={s.SourceId} sx={{ display: "flex", alignItems: "center", gap: 1, py: 0.75, borderBottom: `1px solid ${BORDER}`, flexWrap: "wrap" }}>
                <Typography sx={{ ...mono, color: INK, flex: 1, fontSize: 12.5, minWidth: 160 }} noWrap>{s.Address}</Typography>
                {pick(val("pr"), (v) => saveRepo(s, "pr", v), [["", "PR: as above"], ["merge", "PR: merge"], ["task", "PR: task only"]])}
                {pick(val("method"), (v) => saveRepo(s, "method", v), [["", "method: as above"], ["squash", "squash"], ["merge", "merge commit"], ["rebase", "rebase"]])}
                {pick(val("anyway"), (v) => saveRepo(s, "anyway", v), [["", "anyway: as above"], ["off", "anyway: off"], ["on", "anyway: on"]])}
              </Box>
            );
          })}
        </Box>
      )}
      <Box sx={{ mt: 1.5, display: "flex", alignItems: "center", gap: 1 }}>
        <Button size="small" variant="outlined" disabled={busy} onClick={runCheck}>{busy ? "Asking GitHub…" : "Check the token"}</Button>
        <Typography variant="caption" sx={{ color: FAINT }}>Whether the token may do what these settings turn on, per repository.</Typography>
      </Box>
      {check && check.map((row) => (
        <Box key={row.repo || "err"} sx={{ mt: 1, px: 1.25, py: 0.75, border: `1px solid ${BORDER}`, borderRadius: 1.5 }}>
          <Typography sx={{ ...mono, fontSize: 12, color: INK, fontWeight: 600 }}>
            {row.repo}{row.role ? ` · your role: ${row.role}` : ""}{row.methods ? ` · merges by ${row.method}` : ""}
          </Typography>
          {row.error && <Typography variant="body2" sx={{ color: "var(--tq-danger, #8a2f3a)" }}>{row.error}</Typography>}
          {(row.acts || []).map((a) => (
            <Typography key={a.key} variant="body2" sx={{ color: a.ok ? DIM : "var(--tq-danger, #8a2f3a)" }}>
              {a.ok ? "✓" : "✗"} {a.what}{a.ok ? "" : ` - needs ${a.needs}`}
            </Typography>
          ))}
        </Box>
      ))}
    </Box>
  );
};

// THE SIGNATURE MAIL FROM THIS MAILBOX CARRIES (outbound.card_signature): two mailboxes are two hats, and one global signature
// put the first one's name and title under the second one's mail. Blank keeps the one in Settings. Held by the card's draft.
// the cards that sign in with Microsoft, each its own account: Outlook for mail and calendar, Teams for chats (msauth.TEAMS_SCOPES)
const MS_SIGNIN = ["outlook", "teams"];
const NO_AI_WALK = ["whatsapp", ...MS_SIGNIN, "gmail"];      // the cards with no Get AI to set it up
const MS_APP_KEYS = ["tenant_id", "client_id"];      // a tenant app registration's fields - an admin's road (adminFields)
const G_APP_KEYS = ["google_client_id", "google_client_secret"];   // the install's own Google client: the two boxes in the Gmail card's sign-in box
// ...and a card that reads more than one mailbox (a shared one on the same sign-in) is more than one hat: one field per
// address, saved under `signatures`, until it is edited showing the card's own one that signs it today (TQ-1191)
function MailSignature({ conn, addresses = [], reload }) {
  const saveConn = useSaveConnector(reload);
  const cfg = parse(conn.ConfigJson);
  const per = cfg.signatures && typeof cfg.signatures === "object" ? cfg.signatures : {};
  const field = (key, label, value, onChange) => (
    <TextField key={key} data-tq-mail-signature={key} fullWidth multiline minRows={2} size="small" sx={{ mt: 2, maxWidth: 460, bgcolor: "var(--tq-panel, #fff)" }}
      label={label} value={value} helperText="Blank uses the signature in Settings." onChange={onChange} />
  );
  const save = (next) => saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify({ ...cfg, ...next }) });
  const boxes = [...new Map(addresses.filter((a) => String(a).includes("@")).map((a) => [a.toLowerCase(), a])).values()];
  if (boxes.length < 2) return field("", "Signature for mail from this mailbox", cfg.signature || "", (e) => save({ signature: e.target.value }));
  return <>{boxes.map((a) => field(a, `Signature for mail from ${a}`, a.toLowerCase() in per ? per[a.toLowerCase()] : cfg.signature || "",
    (e) => save({ signatures: { ...per, [a.toLowerCase()]: e.target.value } })))}</>;
}

// WHAT THIS CARD DOES TO A MESSAGE AT ITS SOURCE - one choice per card (the owner, 2026-11-16), read by filing.read_mode and nothing
// else. A mail card can also mark read what you read HERE (opened, shown in the chat, All read, Done on its task) and file handled mail
// in Archive; a chat card can mark read what Taskuary takes in. Unset, a mail card marks read what you read here (filing.default_mode) and a chat card leaves it; what stopped it is the one line under the choice.
const READ_THERE = { outlook: "Outlook", gmail: "Gmail", imap: "your mailbox", teams: "Teams", slack: "Slack", whatsapp: "WhatsApp" };
const READ_CHOICES = {
  mail: [["0", "Leave mail as it is", "Nothing in your mailbox changes because Taskuary reads it."],
    ["read", "Mark read when I read it here", "A mail you open, read in the chat, mark read or finish here turns read there too."],
    ["taken", "Mark read when Taskuary takes it in", "Everything Taskuary brings in turns read there, so what is still bold is what it never saw."],
    ["archive", "Mark read when taken in, and archive handled mail", "As above, and once a mail's task is closed here it leaves the Inbox for Archive."]],
  chat: [["0", "Leave chats as they are", "Nothing in the chat changes because Taskuary reads it."],
    ["taken", "Mark read when Taskuary takes it in", "What Taskuary brings in turns read there (Teams marks the whole chat)."]],
};
const readKind = (t) => (MAIL_CARDS.includes(t) ? "mail" : ["teams", "slack", "whatsapp"].includes(t) ? "chat" : "");
function MarkRead({ conn, reload }) {
  const saveConn = useSaveConnector(reload);
  const cfg = parse(conn.ConfigJson), opts = READ_CHOICES[readKind(conn.Type)];
  const set = cfg.mark_read ?? (readKind(conn.Type) === "mail" ? "read" : "0");
  const mode = opts.some(([v]) => v === set) ? set : "0", said = opts.find(([v]) => v === mode);
  // the old line goes with the change: it was about the choice as it stood. Leave is saved as "0": unset is the default, not his Leave
  const pick = (v) => saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify({ ...cfg, mark_read: v, mark_read_problem: undefined }) });
  return (
    <Box data-tq-mark-read="" sx={{ mt: 2, maxWidth: 620 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, flexWrap: "wrap" }}>
        <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>In {READ_THERE[conn.Type]}:</Typography>
        <Select size="small" value={mode} onChange={(e) => pick(e.target.value)} data-tq-mark-read-pick=""
          sx={{ fontSize: 13, ".MuiSelect-select": { py: 0.6 }, bgcolor: "var(--tq-panel, #fff)" }}>
          {opts.map(([v, label]) => <MenuItem key={v} value={v} sx={{ fontSize: 13 }}>{label}</MenuItem>)}
        </Select>
      </Box>
      <Typography variant="body2" sx={{ color: DIM, mt: 0.75 }}>{said[2]}</Typography>
      {mode !== "0" && cfg.mark_read_problem && (
        <Typography variant="body2" data-tq-mark-read-problem="" sx={{ mt: 0.75, color: "var(--tq-danger, #6b2733)" }}>✗ {cfg.mark_read_problem}</Typography>
      )}
    </Box>
  );
}

const useRoles = (conn, reload) => {
  const saveConn = useSaveConnector(reload);
  const roles = new Set(String(conn.Roles || "").split(",").filter(Boolean));
  const toggle = async (r) => {
    const next = new Set(roles);
    if (next.has(r)) next.delete(r); else next.add(r);
    // a trigger already puts its items on the timeline; holding both would just be a
    // contradiction the poller has to resolve
    if (r === "trigger" && next.has("trigger")) next.delete("feed");
    if (r === "feed" && next.has("feed")) next.delete("trigger");
    await saveConn({ ConnectorId: conn.ConnectorId, Roles: [...next].join(",") });
  };
  return [roles, toggle];
};

const RoleRow = ({ on, onToggle, label, desc }) => (
  <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1.5, py: 1.25, borderBottom: `1px solid ${BORDER}` }}>
    <Switch checked={on} onChange={onToggle} sx={{ mt: -0.5 }} />
    <Box sx={{ minWidth: 0 }}>
      <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>{label}</Typography>
      <Typography variant="body2" sx={{ color: DIM }}>{desc}</Typography>
    </Box>
  </Box>
);

/* Authority: the ceiling on what an agent may do THROUGH this connection, once it is a tool.
   The role says the agents may use Jira; this says whether they may close a ticket in it.
   Read is the safe floor and the default for every tracker - a connection only gains a verb
   when the owner hands it over. */
const SCOPE_META = {
  read: [ACCESS.read, "Look, never touch: list, fetch, search, query. Nothing upstream changes; any change an agent wants becomes a proposal you approve on the task."],
  write: [ACCESS.write, "The everyday work as well: create, update, comment, assign, complete, send. No deleting, no closing, no running code."],
  admin: [ACCESS.admin, "Everything, including the destructive and the structural: delete, close, archive, manage access, run scripts on a box - what a CLI agent with full permissions can already do. Every connection starts here; narrow it when you want to."],
};
const SCOPE_KEYS = ["read", "write", "admin"];

const AuthorityRow = ({ conn, reload }) => {
  const saveConn = useSaveConnector(reload);
  const fallback = String(conn.ScopeDefault || "read").toLowerCase();
  const current = String(conn.Scope || "").toLowerCase();
  const [busy, setBusy] = useState(false);
  const set = async (s) => {
    setBusy(true);
    try { await saveConn({ ConnectorId: conn.ConnectorId, Scope: s }); }
    finally { setBusy(false); }
  };
  return (
    <Box sx={{ pt: 1.5 }}>
      <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>Authority — how far the agents may reach</Typography>
      <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>
        Only bites when this is an agent tool. An action nobody has classified counts as write,
        so a read-only connection stays read-only even for a verb we have never seen.
      </Typography>
      {SCOPE_KEYS.map((s) => (
        <Box key={s} sx={{ display: "flex", alignItems: "flex-start", gap: 1.5, py: 1, borderBottom: `1px solid ${BORDER}` }}>
          <Radio checked={(current || fallback) === s} disabled={busy} onChange={() => set(s)} sx={{ mt: -0.75 }} />
          <Box sx={{ minWidth: 0 }}>
            <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>
              {SCOPE_META[s][0]}
            </Typography>
            <Typography variant="body2" sx={{ color: DIM }}>{SCOPE_META[s][1]}</Typography>
          </Box>
        </Box>
      ))}
    </Box>
  );
};

const RoleStep = ({ conn, reload, only }) => {
  const [roles, toggle] = useRoles(conn, reload);
  const keys = only || Object.keys(ROLE_META);
  const history = CATALOGUE.find((card) => card.type === conn.Type)?.history_tool;
  return (
    <Box sx={{ mt: 1, maxWidth: 620 }}>
      {keys.map((key) => (
        <RoleRow key={key} on={roles.has(key)} onToggle={() => toggle(key)}
          label={ROLE_META[key][0]} desc={key === "tool" && history
            ? (conn.Type === "teams" && parse(conn.ConfigJson).account_type === "personal"
              ? "Personal Teams accounts support saved messages only."
              : <>Agents can search older messages in {conn.Type === "teams" ? "this account’s chats" : "watched rooms"} with <code>{history}</code> without importing them or marking them read.</>)
            : ROLE_META[key][1]} />
      ))}
      {keys.includes("tool") && <AuthorityRow conn={conn} reload={reload} />}
    </Box>
  );
};

/* ── the ONE inbound page: the switch, what each source's items do, and the agent prompt.
   These three used to live on three different steps (Role, Repositories, Credentials) and
   read as three unrelated settings - they are one decision: what from here becomes work,
   and what the agent is told about it. ── */
const GH_PROMPTS = [
  ["prompt_pr", "When the task came from a PULL REQUEST",
   "blank = the built-in: judge it — useful? safe? minimal? — check out the branch, run the tests, report a verdict; never merge"],
  ["prompt_issue", "When the task came from an ISSUE",
   "blank = the built-in: reproduce it, fix it when the fix is contained, otherwise report what it would take"],
];
const TASK_PROMPT = [["task_prompt", "For every task from this connection",
  "optional — rides into the agent's instructions alongside the message itself; blank = nothing extra"]];
const PROMPTABLE = new Set(["outlook", "teams", "slack", "telegram", "whatsapp", "imessage", "gmail", "imap",
  "jira", "asana", "monday"]);
const promptsFor = (t) => (t === "github" ? GH_PROMPTS : PROMPTABLE.has(t) ? TASK_PROMPT : []);

const ghInboundExplicit = (mine) => mine.some((s) => {
  const c = parse(s.ConfigJson);
  return ["tasks", "feed"].includes(c.issues) || ["tasks", "feed"].includes(c.prs);
});
const inboundDone = (conn, mine) => {
  const roles = new Set(String(conn.Roles || "").split(",").filter(Boolean));
  return roles.has("trigger") || roles.has("feed") || (conn.Type === "github" && ghInboundExplicit(mine));
};

// Bulk processing: rank it, don't clear it. One switch per connector, explained in place -
// the whole idea is a paragraph, and a paragraph belongs next to the switch it explains.
const BULK_HELP = (
  <Box sx={{ p: 1.75, maxWidth: 380 }}>
    <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.75 }}>Bulk processing</Typography>
    <Typography variant="body2" sx={{ fontSize: 12.5, lineHeight: 1.55, mb: 1 }}>
      <b>One by one</b> — each piece of work from here is a task of its own, worked in arrival order.
    </Typography>
    <Typography variant="body2" sx={{ fontSize: 12.5, lineHeight: 1.55, mb: 1 }}>
      <b>Ranked together</b> — what comes in and needs work goes into one task, up to the number you set, and one
      agent works through it, most valuable first. It ends on one card with a row for each: edit a row, leave it out,
      or press once for all. Each mailbox, board and repository has its own task. A notice is still filed as an FYI, a
      reply on a thread that has a task goes there, and people you have not trusted get a task of their own.
    </Typography>
    <Typography variant="body2" sx={{ fontSize: 12.5, lineHeight: 1.55 }}>
      Value is <b>words first</b>: addressed to you or merely cc’d, how many people, whether a colleague has
      already replied, urgency, who the author is on a code host. One call to the AI that sorts what comes in puts
      them in order. Something more valuable that comes later goes ahead of what still waits, never ahead of what the
      agent has started.
    </Typography>
  </Box>
);

const MODES = [
  ["clear", "One by one", "Every task from here goes to an agent as it arrives, in arrival order. When all agent slots are busy, the next ones queue - first in, first out - until the inbox is clear. Right when the inbox IS the job."],
  ["rank", "Ranked together", "What needs work from here goes into one task, most valuable first, and one agent works through it. It ends on one card with a row for each, to edit, leave out, or press once for all. Each reply goes only to the people on its own thread. Right when a lot comes in at once."],
];

/* ── Which folders a mailbox reads. Only the Inbox was ever read, and a rule that files vendor mail
   into "Vendors" made that mail invisible here. The chooser lists the mailbox's folders (Graph) and
   keeps the picks on the source; the Inbox alone is the default. ── */
const MailFolders = ({ conn, s, reload }) => {
  const saveSrc = useSaveSource(reload);
  const cfg = parse(s.ConfigJson);
  const chosen = new Set((cfg.folders || []).length ? cfg.folders : ["inbox"]);
  const [open, setOpen] = useState(false);
  const [list, setList] = useState(null);
  const [err, setErr] = useState("");
  const load = async () => {
    setOpen(true);
    if (list) return;
    try { const { data } = await api.get(`/api/connectors/${conn.ConnectorId}/mail/folders`, { params: { mailbox: s.Address } }); setList(data.data); }
    catch (e) { setErr(e?.response?.data?.detail || "could not list folders"); setList([]); }
  };
  const toggle = async (id) => {
    const next = new Set(chosen); next.has(id) ? next.delete(id) : next.add(id);
    if (!next.size) return;                                       // a mailbox that reads nothing is a switched-off mailbox
    await saveSrc({ SourceId: s.SourceId, ConfigJson: JSON.stringify({ ...cfg, folders: [...next] }) });
  };
  const label = chosen.size === 1 && chosen.has("inbox") ? "Inbox only" : plural(chosen.size, "folder");
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, flexWrap: "wrap" }}>
      <Button size="small" onClick={() => (open ? setOpen(false) : load())} sx={{ fontSize: 11, textTransform: "none", color: DIM, py: 0, minWidth: 0 }}>
        {label} {open ? "▴" : "▾"}
      </Button>
      {open && (
        <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap", alignItems: "center" }}>
          {list === null && <CircularProgress size={11} />}
          {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)" }}>{err}</Typography>}
          {(list || []).map((f) => (
            <Box key={f.id} onClick={() => toggle(f.id)}
              sx={{ px: 0.9, py: 0.2, borderRadius: 99, cursor: "pointer", fontSize: 11, userSelect: "none",
                fontWeight: chosen.has(f.id) ? 700 : 500, bgcolor: chosen.has(f.id) ? "var(--tq-inset, #eae4d8)" : "var(--tq-panel, #fff)",
                color: chosen.has(f.id) ? "var(--tq-link, #55697a)" : DIM, border: `1px solid ${chosen.has(f.id) ? "var(--tq-border, #d8cfbe)" : BORDER}` }}>
              {f.name}{f.count ? <Box component="span" sx={{ color: FAINT, ml: 0.5 }}>{f.count}</Box> : null}
            </Box>
          ))}
        </Box>
      )}
    </Box>
  );
};

/* ── WhatsApp pairing, on the card. The bridge serves its QR at /status and WhatsApp rotates it
   every ~20 seconds, so this polls and redraws; a terminal QR is too big to scan and a phone
   number is nothing to type into a chat. Paired = the box says who, and stops polling. ── */
// A CARD WITH NO KEY TO PASTE IS TICKED BY ITS OWN PROOF: "no secret" ticked ChatGPT before anyone signed in and WhatsApp before a
// phone was paired (the UX walk, 2026-10-22). ChatGPT's proof is the sign-in's token; WhatsApp's is a clean read through the pairing
const credsDone = (conn, cfg, m) => conn.Type === "chatgpt" ? cfg?.auth === "user" && !!conn.HasSecret
  : conn.Type === "whatsapp" ? !!conn.LastSyncAt && !conn.LastError
    // ...and a Gmail card signed in with Google has no App Password to save: its sign-in is its key
    // ...and one that works with no key saved here (none to paste, one that may stay blank, a sign-in kept in the browser or on the Outlook card) is proved by a check that answered
    : (!!conn.HasSecret || !m.secretLabel || /optional|blank/i.test(m.secretLabel) || ["ollama", "teams", "outlook"].includes(conn.Type) || (conn.Type === "gmail" && savedOn(conn, "google_refresh_token")))
      && !!conn.LastSyncAt && !conn.LastError;

/* ── WhatsApp pairing: three steps that drive themselves. 1 Node on the machine (the only thing the
   owner installs - the box says how and re-checks on its own); 2 the bridge, which the box starts the
   moment Node is there (no button to find, no agent to wait on); 3 the QR, scanned from the phone.
   A tester's agent-driven setup spun for five minutes on step 2; a person should never see that. ── */
const WaPair = ({ conn, reload, onStatus, onTurnedAway }) => {
  const [st, setSt] = useState(null);
  const kicked = useRef(false);
  const start = useCallback(async () => { try { await startBridge(conn.ConnectorId); } catch { /* status polling shows the failure */ } }, [conn.ConnectorId]);
  useEffect(() => {
    let alive = true, wasConnected = null;
    const tick = async () => {
      if (!alive) return;
      try {
        const { data } = await api.get(`/api/connectors/${conn.ConnectorId}/wa/status`);
        if (!alive) return;
        setSt(data); onStatus?.(data);
        if (data.connected && wasConnected === false) reload?.();     // just paired: the card's status line changes
        wasConnected = !!data.connected;
        // Node is there and the bridge is not: start it, once per visit - the owner opened this card to pair. Not one stopped on purpose
        // (manager.held): a Remove stopped it, and starting it here put the card straight back up (TQ-1320) - Start bridge is the way back
        // ...Node or not: Start sets up Taskuary's own Node first (#278 - "just install in background and get it to work")
        if (data.bridge === false && !data.manager?.held && !kicked.current && !["installing", "starting", "failed"].includes(data.manager?.phase)) { kicked.current = true; start(); }
        setTimeout(tick, data.connected ? 30000 : data.bridge === false ? (data.node ? 3000 : 6000) : 4000);
      // A STATUS WE COULD NOT READ IS NOT "NODE IS MISSING". Faking {bridge:false} here sent the owner
      // off to install Node they already had, because the app was restarting or busy for a moment.
      } catch { if (alive) { setSt({ unreachable: true }); setTimeout(tick, 8000); } }
    };
    tick();
    return () => { alive = false; };
  }, [conn.ConnectorId, reload, start, onStatus]);
  // ROOM HELD FOR IT WHILE IT IS READ (the 2026-10-19 UI walk, G8): nothing was drawn until the bridge answered, and then the box
  // pushed the rest of the card ~250px down under the owner's eyes. The box is there from the first frame, at about the height of
  // the steps and QR it will hold - the unpaired box, which is the one a person opens this card to see. A phone paired before has two lines, not a QR:
  // held at the QR's height, the row fell back 160px as they came (card-motion.mjs)
  if (!st) return (
    <Box data-tq-wa-pair="reading" sx={{ minHeight: conn.LastSyncAt ? 0 : 230, boxSizing: "border-box" }}>
      <Typography sx={{ fontWeight: 600, fontSize: 13, color: INK }}>Pair with your phone</Typography>
      <Typography variant="body2" sx={{ color: DIM, mt: 0.5, display: "flex", alignItems: "center", gap: 1 }}>
        <CircularProgress size={11} sx={{ color: DIM }} />Reading the pairing status…</Typography>
    </Box>
  );
  if (st.unreachable) return (
    <Box>
      <Typography sx={{ fontWeight: 600, fontSize: 13, color: INK }}>Pair with your phone</Typography>
      <Typography variant="body2" sx={{ color: DIM, mt: 0.5, display: "flex", alignItems: "center", gap: 1 }}>
        <CircularProgress size={11} sx={{ color: DIM }} />
        Couldn't read the pairing status just now. This box tries again by itself every few seconds — if it stays like this, restart Taskuary.
      </Typography>
    </Box>
  );
  const pair = waPair(st), reconnect = st.reconnect || {};
  const StepLine = ({ label, state }) => (
    <Box data-tq-wa-step={state} sx={{ display: "flex", alignItems: "center", gap: 1, mt: 0.75 }}>
      <Box sx={{ width: 16, display: "grid", placeItems: "center", color: "var(--tq-success, #47654a)" }}>{state === "done" ? <CheckIcon sx={{ fontSize: 16 }} />
        : state === "now" && pair.busy ? <CircularProgress size={12} sx={{ color: DIM }} />
        : <Box sx={{ width: 7, height: 7, borderRadius: "50%", bgcolor: state === "now" ? "var(--tq-link, #55697a)" : "var(--tq-border-strong, #cfc9bf)" }} />}</Box>
      <Typography variant="body2" sx={{ fontSize: 13, fontWeight: state === "now" ? 600 : 400, color: state === "now" ? INK : DIM }}>{label}</Typography>
    </Box>
  );
  const stateOf = (n) => (n < pair.step ? "done" : n === pair.step ? "now" : "todo");
  return (
    <Box sx={{ display: "flex", gap: 2, alignItems: "flex-start", flexWrap: "wrap" }}>
      <Box sx={{ flex: 1, minWidth: 240 }}>
        <Typography sx={{ fontWeight: 600, fontSize: 13, color: INK }}>Pair with your phone</Typography>
        {!st.connected && <Box sx={{ mb: 1 }}>{pair.steps.map((label, i) => <StepLine key={i} label={label} state={stateOf(i + 1)} />)}</Box>}
        {/* ONE LINE AND ONE BUTTON, whatever state the bridge is in (waStatus.waPair) - the same line the card's Enable step says. A bridge that
            wedged is fixed HERE: the log's "start it: cd taskuary/whatsapp && node bridge.mjs" sent people to a shell for a button's worth of
            work. The pairing survives a restart: it lives in the auth folder, not the process. */}
        <Box sx={{ mt: 0.75, mb: 0.75 }}><WaStatusLine st={st} cid={conn.ConnectorId} onTurnedAway={onTurnedAway} /></Box>
        {reconnect.paused && reconnect.reason !== "logged out" && (
          <Alert severity="warning" sx={{ mb: 1 }}>
            The WhatsApp connection kept dropping, so Taskuary stopped retrying before WhatsApp could flood your phone with linked-device sync notices. Check the network, then click Restart bridge once.
          </Alert>
        )}
        {st.connected ? (
          <Typography variant="body2" sx={{ color: "var(--tq-success, #47654a)", fontWeight: 600, mt: 0.5 }}>✓ Paired{st.me ? ` as ${st.me}` : ""}{st.phone ? ` · ${st.phone}` : ""}</Typography>
        ) : st.bridge === false ? null : st.pairing_code ? (
          <Typography variant="body2" sx={{ color: INK, mt: 0.5 }}>
            Enter this code on your phone — WhatsApp → Linked devices → Link a device → Link with phone number:
            <Box component="span" sx={{ ...mono, fontSize: 22, fontWeight: 600, letterSpacing: 3, display: "block", mt: 0.5 }}>{st.pairing_code}</Box>
          </Typography>
        ) : (
          <Typography variant="caption" sx={{ color: DIM, lineHeight: 1.5, display: "block", mt: 0.5 }}>
            On your phone: <b>WhatsApp → Linked devices → Link a device</b>, and scan this. It refreshes by itself as WhatsApp rotates it;
            this box turns green the moment the phone accepts. Nothing to type, no phone number to share.
          </Typography>
        )}
      </Box>
      {!st.connected && st.qr_svg && (
        <Box component="img" src={st.qr_svg} alt="WhatsApp pairing QR" sx={{ width: 220, height: 220, borderRadius: 1, bgcolor: "var(--tq-panel, #fff)", border: `1px solid ${BORDER}` }} />
      )}
    </Box>
  );
};

/* ── WhatsApp: the paired account's reachable roster, offered as sources. The catch-all covers
   direct chats; a group only comes into Taskuary once its JID is explicitly added. ── */
// the Assistant chat and the agent channels are set on one page, Settings > Phone & chats - a WhatsApp or Telegram card links there
const PhoneChatsLink = ({ onNavigate }) => (
  <Button size="small" data-tq-phone-chats-link="" sx={{ fontSize: 11 }} onClick={() => { openAppLink("settings=phone"); onNavigate?.("Settings"); }}>
    Settings → Phone & chats</Button>
);
const WaChats = ({ conn, mine, reload, onNavigate, onRoster, toggle, ask = null }) => {
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  const [guideBusy, setGuideBusy] = useState("");
  // a paired account knows every group its owner is in - around forty here - and all of them were
  // rendered at once, unsorted, so the one row that matters was unfindable (the owner, 2026-09-17:
  // "there are too many .. where is the myself one")
  const [q, setQ] = useState(ask?.q || "");
  const [all, setAll] = useState(false);
  const [kind, setKind] = useState("All");
  // ...asked for by name (the Assistant's "Open WhatsApp's Chats"): that name searched, the list held in view
  const boxRef = useRef(null);
  useEffect(() => {
    if (!ask) return;
    setQ(ask.q || ""); setKind("All");
    const t = setTimeout(() => boxRef.current?.scrollIntoView?.({ block: "start", behavior: "smooth" }), 120);
    return () => clearTimeout(t);
  }, [ask?.at]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [standing, setStanding] = useState(null);   // the phone_assistant setting
  const SHOWN = 8;
  const chatConfig = parse(conn.ConfigJson);
  const guideJid = String(("assistant_chat" in chatConfig ? chatConfig.assistant_chat : chatConfig.notify_chat) || "").trim();
  const load = useCallback(async () => {
    try { const { data } = await api.get(`/api/connectors/${conn.ConnectorId}/wa/chats`), got = readChats(data); setRows(got.rows); setErr(got.err);
      if (!got.err) onRoster?.(new Set(got.rows.map((r) => r.jid))); }
    catch (e) { setRows([]); setErr(chatsError(e)); }
  }, [conn.ConnectorId, onRoster]);
  useEffect(() => { load(); }, [load]);
  const loadStanding = useCallback(async () => {
    try {
      const { data } = await api.get("/api/settings");
      setStanding((data.data || []).find((r) => r.Name === "phone_assistant")?.Value === "1");
    } catch { setStanding(null); }
  }, []);
  useEffect(() => { loadStanding(); }, [loadStanding]);
  // PICKING IS ONE SWITCH PER CHAT (Gabi, 2026-10-21: "make it easier to select which names/groups you want to add"): it was an
  // "Add as source" button per row, and turning one off meant finding its bare jid in a second list under this one
  const src = Object.fromEntries(mine.map((s) => [s.Address, s]));
  const [adding, setAdding] = useState("");
  const flip = async (jid) => {
    if (src[jid]) return toggle(src[jid]);
    setAdding(jid); setErr("");
    try { await api.post("/api/sources", { Channel: "whatsapp", Address: jid, ConnectorId: conn.ConnectorId, Active: true }); await reload(); }
    catch (e) { setErr(e?.response?.data?.detail || "could not add that chat"); }
    setAdding("");
  };
  /* Choosing the chat and granting the standing permission used to be ONE click - the button wrote
     assistant_chat and switched phone_assistant on behind it - so "which chat is it" and "when may
     it listen" could not be answered or changed separately (the owner, 2026-09-17: "we should make
     it separate section to choose what is connected to assistant and how it's connected"). */
  // ...through the one road a chat is chosen by (remote_assistant.use_chat, as Settings picks it): it refuses a chat he is not alone in, and
  // the chat picked is told so - this card wrote the setting around that check (walk 6)
  const useForGuide = async (jid) => {
    setGuideBusy(jid || "clear"); setErr("");
    try { await api.post("/api/assistant/doorways", { channel: "whatsapp", chat: jid || "" }); await reload(); }
    catch (e) { setErr(e?.response?.data?.detail || "could not set the Taskuary chat"); }
    setGuideBusy("");
  };
  const setStandingTo = async (on) => {
    setStanding(on);
    try { await api.patch("/api/settings", { name: "phone_assistant", value: on ? "1" : "0" }); }
    catch (e) { setErr(e?.response?.data?.detail || "could not change that"); loadStanding(); }
  };
  // yours, then the one already in the funnel, then the rest as they come
  const needle = q.trim().toLowerCase();
  const isGroup = (r) => r.group && !r.self;
  // by the name, the phone number in any form, the group's name - the JID is printed small under it, never searched (the owner,
  // 2026-10-23: "search should be by phone number, name or group name not id's")
  const found = (rows || []).filter((r) => (kind === "All" || (kind === "Groups") === isGroup(r)) && waMatches(q, r.jid, r.name));
  const ranked = [...found].sort((a, b) => (b.self ? 1 : 0) - (a.self ? 1 : 0)
    || (b.jid === guideJid ? 1 : 0) - (a.jid === guideJid ? 1 : 0));
  // a chat already coming in is always on screen - this list is now the only place its switch is
  const shown = all || needle ? ranked : ranked.filter((r, i) => i < SHOWN || src[r.jid]);
  // only a chat that is the owner ALONE may be the assistant's: a group must never be able to
  // command it, and an answer about the owner's mail must never land where others are reading
  // (remote_assistant.is_private, which the server has already applied to `self`)
  const eligible = (rows || []).filter((r) => !r.group || r.self);
  const chosen = eligible.find((r) => r.jid === guideJid) || (guideJid ? { jid: guideJid, name: guideJid, self: true } : null);
  return (
    <Box ref={boxRef} data-tq-wa-chats="" sx={{ mb: 1.5, maxWidth: 620 }}>
      {/* THE CHOICE LIVES IN ONE PLACE, and it is not here. "Which chat can the assistant reach me
          in" is one question across WhatsApp and Telegram, and the standing permission is the other
          half of it - so both are Settings -> Phone & chats. This card keeps what is
          genuinely the connector's: the pairing, and what comes in (the owner, 2026-09-17). */}
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1.25, py: 0.6, px: 0.8, flexWrap: "wrap",
        border: `1px solid ${guideJid ? "var(--tq-border, #c3d2c5)" : BORDER}`, borderRadius: 1, bgcolor: guideJid ? "var(--tq-panel, #f2f7f2)" : "transparent" }}>
        <Typography variant="caption" sx={{ color: DIM, fontWeight: 600 }}>Taskuary chat</Typography>
        <Box sx={{ flex: 1, minWidth: 180 }}>
          <Typography variant="caption" sx={{ color: guideJid ? INK : FAINT, fontWeight: guideJid ? 600 : 400, display: "block" }} noWrap>
            {guideJid ? waLabel(guideJid, chosen?.name) : "not connected"}
          </Typography>
          {guideJid && <Typography variant="caption" sx={{ ...mono, color: FAINT, fontSize: 11, display: "block" }} noWrap>{guideJid}</Typography>}
        </Box>
        <PhoneChatsLink onNavigate={onNavigate} />
      </Box>
      <Typography variant="overline" sx={{ color: DIM, fontSize: 11.5, fontWeight: 600, display: "block" }}>
        What comes in
      </Typography>
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.75 }}>
        Switch on each chat separately. Selecting a group keeps members' direct chats private.
        Only new messages arrive after you switch a chat on. Earlier messages stay in WhatsApp.
        <Button size="small" onClick={load} sx={{ ml: 1, fontSize: 11, textTransform: "none", py: 0 }}>refresh</Button>
      </Typography>
      <Box sx={{ display: "flex", gap: 1, alignItems: "center", mb: 0.75, flexWrap: "wrap" }}>
        <FilterPills options={["All", "People", "Groups"]} value={kind} onChange={setKind} />
        <TextField size="small" value={q} onChange={(e) => setQ(e.target.value)} sx={{ flex: 1, minWidth: 200, bgcolor: "var(--tq-panel, #fff)" }}
          placeholder="search by name, phone number or group name" />
      </Box>
      {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)", display: "block" }}>✗ {err}</Typography>}
      {rows && !rows.length && !err && <Typography variant="caption" sx={{ color: FAINT }}>no reachable chats loaded yet — refresh, or send a message in a direct chat</Typography>}
      {shown.map((r) => (
        <Box key={r.jid} sx={{ display: "flex", alignItems: "center", gap: 1, py: 0.5, borderBottom: `1px solid ${BORDER}` }}>
          {/* the help text above promises "the row marked Myself" - it used to say "group", because
              that is the shape of the jid WhatsApp gives your own thread */}
          <Chip size="small" label={r.self ? "Myself" : r.group ? "group" : "chat"}
            sx={{ height: 18, fontSize: 11, ...(r.self ? { bgcolor: "var(--tq-inset, #dfe9e0)", fontWeight: 600 } : {}) }} />
          <Box sx={{ minWidth: 0, flex: 1 }}>
            <Typography variant="body2" sx={{ color: INK, fontWeight: 600 }} noWrap>{waLabel(r.jid, r.name)}</Typography>
            {/* the number beside a saved name - a person is known by both; the id is the small grey line under them */}
            <Typography variant="caption" sx={{ color: FAINT, fontSize: 11, display: "block" }} noWrap>
              {[waPhone(r.jid) !== waLabel(r.jid, r.name) ? waPhone(r.jid) : "", r.n ? `${r.n} msg` : "", r.last,
                r.snippet ? `“${r.snippet}”` : ""].filter(Boolean).join(" · ")}
            </Typography>
            {/* a switched-on chat's last saved message (wanames.said) - an off chat's messages are never taken in, so it has none */}
            {waSaid(r.said, !!src[r.jid]?.Active, timeAgo(r.said?.at)) && (
              <Typography variant="caption" data-tq-wa-said="" sx={{ color: FAINT, fontSize: 11, display: "block" }} noWrap>
                {waSaid(r.said, !!src[r.jid]?.Active, timeAgo(r.said?.at))}</Typography>)}
            <Typography variant="caption" sx={{ ...mono, color: FAINT, fontSize: 11, display: "block", opacity: 0.8 }} noWrap>{r.jid}</Typography>
          </Box>
          {guideJid === r.jid && <Typography variant="caption" sx={{ color: "var(--tq-success, #47654a)", fontWeight: 600 }}>✓ Taskuary chat</Typography>}
          {adding === r.jid ? <CircularProgress size={14} sx={{ mx: 1.5 }} />
            : <Switch size="small" checked={!!src[r.jid]?.Active} onChange={() => flip(r.jid)}
                inputProps={{ "aria-label": `${waLabel(r.jid, r.name)} comes in` }} />}
        </Box>
      ))}
      {!needle && !all && ranked.length > shown.length && (
        <Button size="small" onClick={() => setAll(true)} sx={{ fontSize: 11.5, mt: 0.5 }}>
          show the other {ranked.length - shown.length} chats
        </Button>
      )}
      {needle && !ranked.length && rows?.length ? (
        <Typography variant="caption" sx={{ color: FAINT }}>no chat matches “{q}”</Typography>
      ) : null}
    </Box>
  );
};

/* ── Sign in with Microsoft: Graph for a regular user, through the company's own app (taskuary/msauth.py).
   Microsoft's page in the browser, back to this server on localhost (a code on microsoft.com/devicelogin only as the fallback); this box polls until they are done. ── */
// Sign in with ChatGPT: the browser goes to auth.openai.com and comes back to a one-off listener on 127.0.0.1, so there
// is no code to type - the page only waits. A popup blocker is the one thing that can stop it, so the link is shown too.
const ChatGptSignIn = ({ conn, cfg, reload }) => {
  const [flow, setFlow] = useState(null);      // {flow, url}
  const [state, setState] = useState("");      // "" | ok | error
  const [detail, setDetail] = useState("");
  const [busy, setBusy] = useState(false);
  const signedIn = cfg.auth === "user" && conn.HasSecret && !conn.SignedOut;     // a lapsed one offers its Sign in again
  useEffect(() => {
    if (!flow) return undefined;
    let alive = true;
    const tick = async () => {
      if (!alive) return;
      try {
        const { data } = await api.post(`/api/connectors/${conn.ConnectorId}/chatgpt/poll`, { flow: flow.flow });
        if (!alive) return;
        // a wait with no end is a page that never says anything again: ten minutes is long past any real sign-in
        if (data.status === "pending" && Date.now() - flow.at > 600000) {
          api.post(`/api/connectors/${conn.ConnectorId}/chatgpt/cancel`, { flow: flow.flow }).catch(() => {});   // the listener too
          setFlow(null); setState("error"); setDetail("The sign-in was not finished in ten minutes, so this stopped waiting. Press Sign in with ChatGPT to start a fresh one.");
          return;
        }
        if (data.status === "pending") { setTimeout(tick, 2000); return; }
        setFlow(null);
        if (data.status === "ok") { setState("ok"); setDetail(data.adopted ? `Signed in as ${data.name || data.account} - it now sorts your mail.`
          : `Signed in as ${data.name || data.account}. Your mail keeps the AI you chose; pick this one under ${placeName("sorting")} to switch.`); reload(); }
        else { setState("error"); setDetail(data.detail || "the sign-in did not complete"); reload(); }   // the card's red dot (its LastError)
      } catch (e) { if (!alive) return; setFlow(null); setState("error"); setDetail(e?.response?.data?.detail || "the sign-in did not complete"); }
    };
    const id = setTimeout(tick, 2000);
    return () => { alive = false; clearTimeout(id); };
  }, [flow, conn.ConnectorId, reload]);
  const start = async () => {
    setBusy(true); setState(""); setDetail("");
    try { const { data } = await api.post(`/api/connectors/${conn.ConnectorId}/chatgpt/signin`); setFlow({ ...data, at: Date.now() }); window.open(data.url, "_blank", "noopener"); }
    catch (e) { setState("error"); setDetail(e?.response?.data?.detail || "could not start the sign-in"); }
    setBusy(false);
  };
  // SIGN OUT IS AT ONCE (the owner, 2026-10-21: no "are you sure"), with "Signed out of <it> - Undo" in its place; the session is
  // ended at OpenAI only once the Undo has passed (recentlydeleted.py). A refusal is said here, never swallowed.
  const signout = async () => {
    setState(""); setDetail("");
    try { await removeNow(() => api.post(`/api/connectors/${conn.ConnectorId}/chatgpt/signout`), "signout", "ChatGPT", "Signed out of"); }
    catch (e) { setState("error"); setDetail(e?.response?.data?.detail || "it could not sign out"); }
    reload();
  };
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
      <Typography sx={{ fontWeight: 600, fontSize: 13, color: INK }}>Sign in with ChatGPT</Typography>
      <UndoLine kinds={["signout"]} onRestored={reload} sx={{ mb: 0 }} />
      <Typography variant="caption" sx={{ color: DIM, lineHeight: 1.5 }}>
        Your own ChatGPT account and plan - no API key. Calls count against your ChatGPT allowance, under a weekly cap you set in ChatGPT.
      </Typography>
      {signedIn ? (
        <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
          <Typography variant="body2" sx={{ color: "var(--tq-success, #47654a)", fontWeight: 600 }}>✓ Signed in as {cfg.name ? `${cfg.name} · ` : ""}{cfg.account}</Typography>
          <Button size="small" variant="outlined" onClick={signout} title="Anything set to run on your ChatGPT account stops until you sign in again - Undo puts it back">Sign out</Button>
        </Box>
      ) : flow ? (
        <Typography variant="caption" sx={{ color: DIM, display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
          <CircularProgress size={11} /> Finish in the browser tab that opened - this page completes by itself.
          <a href={flow.url} target="_blank" rel="noreferrer">Open it again</a>
          <Button size="small" onClick={() => { api.post(`/api/connectors/${conn.ConnectorId}/chatgpt/cancel`, { flow: flow.flow }).catch(() => {});
            setFlow(null); setState(""); setDetail(""); }} sx={{ fontSize: 11.5, color: DIM }}>Cancel</Button>
        </Typography>
      ) : (
        <Box><Button variant="contained" disableElevation disabled={busy} onClick={start}>
          {busy ? <CircularProgress size={14} sx={{ color: "#fff" }} /> : "Sign in with ChatGPT"}</Button></Box>
      )}
      {detail && <Typography variant="body2" sx={{ fontWeight: 600, color: state === "ok" ? "var(--tq-success, #47654a)" : "var(--tq-danger, #6b2733)" }}>
        {state === "ok" ? "✓" : "✗"} {detail}</Typography>}
      {/* opened again after a failed sign-in: the failure is still said, over the button that tries again (2026-10-20) */}
      {!detail && !flow && !signedIn && conn.LastError && <Typography variant="body2" sx={{ fontWeight: 600, color: "var(--tq-danger, #6b2733)" }}>
        ✗ {String(conn.LastError).replace(/\.?\s*$/, ".")} Press Sign in with ChatGPT to try again.</Typography>}
    </Box>
  );
};

// A desktop sign-in redirect alone may not be accepted for tenant-wide consent.
const NO_REPLY = /AADSTS900971/;
export const msSays = (d) => NO_REPLY.test(d || "") ? "Microsoft stopped at your organisation's approval step (error AADSTS900971, \"No reply address provided\") - "
  + "ask your IT admin to check the Web redirect URI or grant consent in Microsoft Entra, then sign in again." : d;
// a reason as setup says it: a sentence. What msauth has no words for comes back as Microsoft's own prose, its code first - told as what Microsoft said
export const msPlain = (d) => { const s = String(d || "").trim(); if (!s) return "";
  const m = /^(?:[\w ]+: )?(AADSTS\d+):?\s*([^\r\n]*)/.exec(s);
  return m ? `Microsoft refused this sign-in. It said: ${m[2].replace(/\.?\s*(Trace ID.*)?$/, "")} (${m[1]}).` : `${s[0].toUpperCase()}${s.slice(1)}${/[.!?]$/.test(s) ? "" : "."}`; };
const STALL_MS = 90 * 1000;
// Publisher verification changes the starting choice only for unconfigured cards.
export const msStartsShared = (conn, cfg) => conn.MsApp === "acropora" ||
  (conn.MsAcropora === "verified" && !conn.MsApp && !conn.HasSecret && !cfg.client_id && !cfg.tenant_id && !cfg.auth);
export const MS_REDIRECT = "http://localhost/api/ms/callback";
// ...a Teams card with no app of its own uses the Outlook card's ('outlook'): its sign-in is ready at once (the owner, 2026-11-05)
export const msNeedsApp = (conn, cfg) => !["install", "outlook"].includes(conn.MsApp) && !String(cfg.client_id || "").trim();
export const MS_REGISTER = "https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade";
export const MS_AZURE_FREE = "https://azure.microsoft.com/free";
export const MS_AUDIENCE = "Any Entra ID Tenant + Personal Microsoft accounts";
// ...the steps as one message to forward: they are an IT person's, and the one setting up had nothing to send but a picture of them
export const msItSteps = (conn) => `Hi, could you register an app for me in Microsoft Entra, so that Taskuary on my computer can read and send my email? It takes about ten minutes.

1. Open ${MS_REGISTER} and choose New registration. Name it Taskuary, supported account types: this organization only (single tenant). Register.
2. Authentication > Add a platform > Mobile and desktop applications. Redirect URI: ${MS_REDIRECT}${conn.MsRedirect && conn.MsRedirect !== MS_REDIRECT ? `\n   If Microsoft asks for the port, add ${conn.MsRedirect} too.` : ""}
3. Authentication > Allow public client flows: Yes. Save.
4. API permissions > Add a permission > Microsoft Graph > Delegated permissions${conn.MsScopes ? `: ${conn.MsScopes}` : ""}. Add, then Grant admin consent.
5. Send me the Application (client) ID and the Directory (tenant) ID from the app's Overview page.

No secret or password is needed. Thank you!`;
const MsOwnApp = ({ conn, cfg, setCfg }) => {
  const install = conn.MsApp === "install" || conn.MsApp === "outlook", steps = !["card", "install", "outlook"].includes(conn.MsApp);
  const box = { "& .MuiInputBase-root": { bgcolor: "var(--tq-panel, #fff)" }, "& .MuiFormHelperText-root": { mx: 0 } };   // white is the box's, not its hint's
  return (
    <Box data-tq-ms-own-app="" sx={{ display: "flex", flexDirection: "column", gap: 1.25 }}>
      {steps && <Box data-tq-ms-it="" sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 1.5, flexWrap: "wrap" }}>
        <Typography sx={{ fontSize: 13, color: INK }}><b>At work?</b> Send these steps to your IT person. They send you back two IDs to put below.</Typography>
        <CopyButton value={msItSteps(conn)} /></Box>}
      {steps && (
        <StepList data-tq-ms-steps="">
          <li><b>Outlook.com or Hotmail account?</b> Microsoft only lets you register an app inside a directory, so first sign up
            for a <a href={MS_AZURE_FREE} target="_blank" rel="noreferrer">free Azure account</a> with that same account. Microsoft asks
            for a phone number and a credit or debit card to check you are a person - it charges nothing (a temporary $1 hold may show),
            and the app stays free. A work account: your company already has a directory - your IT may do these steps for you.</li>
          <li>Open <a href={MS_REGISTER} target="_blank" rel="noreferrer">App registrations → New registration</a>, name it Taskuary.
            Supported account types: <b>{MS_AUDIENCE}</b> for an Outlook.com account, or single tenant for a company app → Register.</li>
          <li>Authentication → Add a platform → <b>Mobile and desktop applications</b> → redirect URI <CopyValue value={MS_REDIRECT} />
            {conn.MsRedirect && conn.MsRedirect !== MS_REDIRECT && <> (if Microsoft asks for this install's port, add <CopyValue value={conn.MsRedirect} /> too)</>}</li>
          <li>Authentication → Allow public client flows: <b>Yes</b> → Save.</li>
          <li>API permissions → Add a permission → Microsoft Graph → Delegated: {conn.MsScopes && <CopyValue value={conn.MsScopes} />} → Add. A company app:
            then <b>Grant admin consent</b>. An Outlook.com account approves them on the sign-in page.</li>
          <li>From the app's Overview, copy the Application (client) ID into the box below. Leave the Directory (tenant) ID blank,
            unless it is a single-tenant company app. Then sign in - in the browser, or with a code.</li>
        </StepList>
      )}
      <Box sx={PAIRS}>
      <TextField size="small" label="Application (client) ID" value={cfg.client_id || ""} sx={box} required={!install}
        inputProps={{ spellCheck: false, autoComplete: "off" }} onChange={(e) => setCfg({ ...cfg, client_id: e.target.value.trim() })}
        helperText={conn.MsApp === "outlook" ? "Blank uses your Outlook card's app - the same sign-in." : install ? "Blank uses the app this install was set up with." : "Your app, from its Overview page in Entra ID."} />
      <TextField size="small" label="Directory (tenant) ID" value={cfg.tenant_id || ""} sx={box}
        inputProps={{ spellCheck: false, autoComplete: "off" }} onChange={(e) => setCfg({ ...cfg, tenant_id: e.target.value.trim() })}
        helperText="Blank for an Outlook.com account or an app open to any account. A single-tenant company app: the same Overview page." />
      </Box>
    </Box>
  );
};   // a browser sign-in this long without coming back: say what a tenant's admin approval looks like
// WHOSE MICROSOFT PERMISSION A CARD READS WITH (msaccess.access, the owner 2026-11-13): a person's sign-in - sees what they can see - or a
// company app reading across the organisation, and each permission the card uses against what the token holds. Lines only, no buttons.
const MS_ACCESS = ["outlook", "teams", "ms_planner", "sharepoint", "onedrive", "office365_files"];
const MsAccess = ({ conn, onNeeds }) => {
  const [a, setA] = useState(null);
  useEffect(() => {
    let alive = true;
    api.get(`/api/connectors/${conn.ConnectorId}/ms/access`).then(({ data }) => { if (alive) setA(data); }).catch(() => { if (alive) setA(null); });
    return () => { alive = false; };
  }, [conn.ConnectorId, conn.ConfigJson, conn.HasSecret, conn.LastError]);
  const lacks = a?.kind && a.known ? a.needs.filter((n) => !n.granted && !n.optional).map((n) => n.name).join("|") : "";
  useEffect(() => { onNeeds?.(lacks ? lacks.split("|") : []); }, [lacks]);   // eslint-disable-line react-hooks/exhaustive-deps
  if (!a || (!a.kind && !a.behind)) return null;
  const bad = "var(--tq-danger, #6b2733)";
  return (
    <Box data-tq-ms-access={a.kind || "none"} sx={{ mb: 1.5, display: "flex", flexDirection: "column", gap: 0.5, maxWidth: 720 }}>
      {a.kind && <Typography variant="body2" sx={{ color: INK, fontWeight: 600 }}>{a.line}</Typography>}
      {a.kind && a.known && (
        <Typography variant="caption" component="div" sx={{ color: DIM, lineHeight: 1.7 }}>
          This card needs:{" "}
          {a.needs.map((n) => (
            <Box component="span" key={n.name} title={n.for} data-tq-ms-perm={n.granted ? "granted" : "missing"}
              sx={{ mr: 1.25, whiteSpace: "nowrap", color: n.granted ? "var(--tq-success, #47654a)" : n.optional ? DIM : bad }}>
              {n.granted ? "✓" : "✗"} {n.name}{n.granted ? "" : n.optional ? " (missing, optional)" : " (missing)"}
            </Box>
          ))}
          {a.note && <Box component="span">{a.note}</Box>}
        </Typography>
      )}
      {a.kind && !a.known && <Typography variant="caption" sx={{ color: DIM }}>
        {a.note} It needs {a.needs.filter((n) => !n.optional).map((n) => n.name).join(", ")}.</Typography>}
      {a.behind && <Typography variant="body2" data-tq-ms-behind="" sx={{ color: bad }}>{a.behind}</Typography>}
    </Box>
  );
};
// shared with the first-run card on the canvas (FirstRun.jsx) - one Microsoft sign-in, wherever it is drawn
export const MsSignIn =({ conn, cfg, setCfg, reload, onSignedIn, plain = false, problem = "", onProblem = null }) => {
  // {flow, mode: "browser", url} - the default, Microsoft's page in the browser coming back to this server - or {flow, mode: "code",
  // user_code, verification_uri, interval}, the device code the owner asks for when the browser cannot reach Taskuary on localhost
  const [flow, setFlow] = useState(null);
  const [state, setState] = useState("");      // "" | ok | error
  const [detail, setDetail] = useState("");
  const [busy, setBusy] = useState(false);
  const [adminUrl, setAdminUrl] = useState("");   // the link IT clicks once; shown when Microsoft says "Need admin approval" or on request
  const [blocked, setBlocked] = useState(false);  // ...said by Microsoft, not only possible
  const [stalled, setStalled] = useState(false);  // a browser sign-in not back in STALL_MS: the tenant likely stopped it on Microsoft's page
  const [files, setFiles] = useState(!!cfg.allow_files);   // Allow saving files: the next sign-in asks for Files.ReadWrite too (FileAccess.jsx)
  useEffect(() => { setFiles(!!cfg.allow_files); }, [cfg.allow_files]);
  // a stored token is not a sign-in: Microsoft lets one lapse, and this said "Signed in" over hours of unread mail
  // (problems.signed_out, from the card's last poll)
  // ...the saved config beside the boxes: a sign-in just finished is on the row before the boxes are drawn from it again
  const saved = parse(conn.ConfigJson), auth = cfg.auth || saved.auth, who = saved.account || cfg.account;
  const signedOut = auth === "user" && conn.HasSecret && conn.SignedOut;
  // a card signed in through the Microsoft app Taskuary used to ship has a token and no app: it reads nothing until the company's own
  // app is on it and it signs in again (msauth.NO_APP) - so it is not drawn as signed in
  const legacy = auth === "user" && conn.HasSecret && conn.MsApp === "";
  // ...nor one setup still waits on (`problem`: signed in, and no mail in that account): signing in is the move there, said with why
  const kept = auth === "user" && conn.HasSecret && !signedOut && !legacy, signedIn = kept && !problem, held = kept && !!problem;
  const [choice, setChoice] = useState(null);
  // Keep the selection local. Cancelling Microsoft sign-in must leave the saved app untouched.
  const shared = choice ?? msStartsShared(conn, cfg);
  const [custom, setCustom] = useState({ client_id: "", tenant_id: "" });
  const replacingShared = conn.MsApp === "acropora" && !shared;
  const app = replacingShared ? custom : cfg;
  const needsApp = !shared && msNeedsApp(conn, app);
  // IN SETUP NEITHER APP IS PICKED FOR HIM (2026-12-31: six steps on Microsoft's site were the first thing a newcomer saw): the two choices alone, and what the
  // picked one needs after it. Every other screen starts on the default (msStartsShared), and so does a card that has an app or a sign-in already
  const undecided = plain && !!setCfg && choice === null && !!conn.MsAcropora && !conn.MsApp && !conn.HasSecret && !String(cfg.client_id || "").trim();
  // ...and what went wrong, and whether a sign-in is under way, are the page's to say there (`onProblem`)
  useEffect(() => { onProblem?.(state !== "error" ? "" : blocked
    ? `Your company has to allow Taskuary before you can sign in. Send the link below to your IT person. Once they say it is done, press ${btnLabel("try_again")}.` : msPlain(detail), !!flow); },
    [onProblem, state, detail, flow, blocked]);
  useEffect(() => { setAdminUrl(""); }, [shared, app.client_id, app.tenant_id]);
  // a Teams card signs in the same way for its own account's chats (msauth.TEAMS_SCOPES) - the words say chats, not mail
  const chats = conn.Type === "teams", what = chats ? "chats" : "mail";
  useEffect(() => {
    if (!flow) return undefined;
    let alive = true;
    const wait = flow.mode === "browser" ? 2000 : Math.max(2, flow.interval || 5) * 1000;
    const tick = async () => {
      if (!alive) return;
      try {
        const { data } = await api.post(`/api/connectors/${conn.ConnectorId}/ms/poll`, { flow: flow.flow });
        if (!alive) return;
        // the code Microsoft handed out dies after expires_in seconds - stop there and say so rather than spin on
        if (data.status === "pending" && Date.now() - flow.at > (flow.expires_in || 900) * 1000) {
          setFlow(null); setState("error"); setDetail(flow.mode === "browser" ? "The sign-in was not finished in ten minutes, so this stopped waiting. Press Sign in with Microsoft to start a fresh one."
            : "The sign-in code expired before it was used. Press Sign in with Microsoft for a fresh one.");
          return;
        }
        // the tenant refused the people scopes: a fresh code for the base ones replaces the old (server _ms_retry_base)
        if (data.status === "pending" && data.restart) { setFlow({ ...flow, ...data.restart, at: Date.now() }); return; }
        if (data.status === "pending") { setTimeout(tick, wait); return; }
        setFlow(null);
        if (data.status === "ok") {
          setState("ok"); setDetail(`Signed in as ${data.name || data.account} — ${data.account} is under ${chats ? "Users / chat ids" : "Mailboxes"} below and the first sync is running; what needs you shows up on your list in a minute.`);
          reload(); onSignedIn?.();
        }
        else {
          setState("error"); setDetail(msSays(data.detail || "the sign-in did not complete"));
          setBlocked(!!data.admin_consent_url); if (data.admin_consent_url) setAdminUrl(data.admin_consent_url); else if (NO_REPLY.test(data.detail || "")) adminLink();
          else if (plain && shared) adminLink(true);
        }
      } catch (e) { if (!alive) return; setFlow(null); setState("error"); setDetail(e?.response?.data?.detail || "the sign-in did not complete"); }
    };
    const id = setTimeout(tick, wait);
    return () => { alive = false; clearTimeout(id); };
  }, [flow, conn.ConnectorId, reload]);
  // the browser sign-in by default; `code` is the fallback the owner picks (a Taskuary on another machine, or one with no browser)
  const start = async (want = files, code = false) => {
    setBusy(true); setState(""); setDetail("");
    try {
      const { data } = await api.post(`/api/connectors/${conn.ConnectorId}/ms/signin`,
        { files: !!want, code, ...(shared ? { acropora: true } : { client_id: app.client_id || null, tenant_id: app.tenant_id || null }) });
      setFlow({ ...data, at: Date.now() }); reload?.();
      if (data.mode === "browser") window.open(data.url, "_blank", "noopener");
    }
    catch (e) { setState("error"); setDetail(e?.response?.data?.detail || "could not start the sign-in"); if (plain && shared) adminLink(true); }
    setBusy(false);
  };
  // a cancelled round is forgotten on the server too, so a browser tab finished later signs nothing in
  const cancel = () => {
    if (flow) api.post(`/api/connectors/${conn.ConnectorId}/ms/cancel`, { flow: flow.flow }).catch(() => {});
    setFlow(null); setState(""); setDetail("");
  };
  // SIGN OUT IS AT ONCE, with "Signed out of <account> - Undo" in its place (the owner, 2026-10-21: no "are you sure")
  const signout = async () => {
    setState(""); setDetail(""); setAdminUrl("");
    try { await removeNow(() => api.post(`/api/connectors/${conn.ConnectorId}/ms/signout`), "signout", cfg.account || "Microsoft", "Signed out of"); }
    catch (e) { setState("error"); setDetail(e?.response?.data?.detail || "it could not sign out"); }
    reload();
  };
  // `quiet`: fetched for a sign-in that failed, whose own reason stands - never replaced by this one's
  const adminLink = async (quiet = false) => {
    const params = shared ? { acropora: true } : { client_id: app.client_id, tenant_id: app.tenant_id };
    try { const { data } = await api.get(`/api/connectors/${conn.ConnectorId}/ms/adminlink`, { params }); setAdminUrl(data.url); }
    catch (e) { if (quiet === true) return; setState("error"); setDetail(e?.response?.data?.detail || "could not build the approval link"); }
  };
  // A CORPORATE TENANT THAT WANTS AN ADMIN'S APPROVAL ends the round on Microsoft's own page ("Need admin approval" -> return
  // without consent -> AADSTS900971 "No reply address provided"): nothing ever comes back here, so the card says it after STALL_MS
  // and draws the approval link it already has (the owner, 2026-11-02)
  useEffect(() => {
    setStalled(false);
    if (flow?.mode !== "browser") return undefined;
    const id = setTimeout(() => { setStalled(true); if (!adminUrl) adminLink(); }, STALL_MS);
    return () => clearTimeout(id);
  }, [flow]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Box data-tq-ms-signin="" sx={{ display: "flex", flexDirection: "column", ...(plain ? { gap: 1.5 } : { gap: 1 }) }}>
      {!plain && <Typography sx={{ fontWeight: 600, fontSize: 13, color: INK }}>Sign in with Microsoft</Typography>}
      <UndoLine kinds={["signout"]} onRestored={reload} sx={{ mb: 0 }} />
      {/* the first-run card says it for someone who has never heard of a tenant (FirstRun.jsx) */}
      {!(plain && (flow || kept)) && <Typography variant={plain ? "body2" : "caption"} sx={{ color: DIM, lineHeight: 1.5 }}>
        {plain ? (undecided ? "Microsoft lets Taskuary read your mail through an “app” registered with them. Which one do you want to use?" : needsApp ? "Your own app is set up once on Microsoft's site - the steps are below. Then you sign in as usual." : "Press the button and sign in on Microsoft's page as usual. This page finishes by itself.")
          : chats ? <>Your own work account, your own chats — read here and answered as you, through Microsoft Graph.
        Each Teams card signs in its own account, so a second organisation is a second card.</>
          : <>Your own account, your own mailbox — mail, sending and calendar — with no client secret.</>}
      </Typography>}
      {!flow && signedIn ? (
        <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
          <Typography variant="body2" sx={{ color: "var(--tq-success, #47654a)", fontWeight: 600 }}>✓ Signed in as {saved.name || cfg.name ? `${saved.name || cfg.name} · ` : ""}{who}{conn.MsApp === "acropora" && " · Taskuary’s app"}</Typography>
          <Button size="small" variant={plain ? "text" : "outlined"} sx={plain ? { color: DIM } : undefined} onClick={signout}
            title={`${chats ? "Teams chats" : "Mail and calendar"} stop syncing until you sign in again - Undo puts it back. Nothing already here is lost.`}>Sign out</Button>
          {/* choosing it signs in again with the one more permission (or without it) - Microsoft's page opens for it */}
          {!plain && <AllowFiles checked={files} disabled={busy} hint={MS_FILES_HINT} onChange={(v) => { setFiles(v); start(v); }} />}
          {/* a sign-in from before Taskuary asked for contacts / people (peoplesearch.missing): searching for someone skips them */}
          {!!conn.PeopleMissing?.length && (
            <Typography variant="caption" sx={{ color: DIM, flexBasis: "100%" }}>
              {PEOPLE_MISSING(chats ? "the people you write with most" : "your contacts")} Sign out and sign in again to add them.
            </Typography>
          )}
        </Box>
      ) : flow?.mode === "browser" ? (
        <Typography variant={plain ? "body2" : "caption"} component="div" sx={{ color: DIM, display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap" }}>
          <CircularProgress size={plain ? 14 : 11} /> Finish signing in on Microsoft's page in the browser tab that opened - this page completes by itself.
          <a href={flow.url} target="_blank" rel="noreferrer">Open it again</a>
          <Box sx={{ flexBasis: "100%", display: "flex", gap: 1, flexWrap: "wrap", ml: -0.6 }}>
            <Button size="small" onClick={() => { cancel(); start(files, true); }} sx={{ color: DIM }}>Sign in with a code instead</Button>
            <Button size="small" onClick={cancel} sx={{ color: DIM }}>Cancel</Button>
          </Box>
          {/* a redirect the app does not list is refused ON Microsoft's page - it never comes back here, so the card has it ready, shut: codes read as a fault while nothing
              was wrong (2026-12-31). Taskuary's own app lists it */}
          {!shared && <Box component="details" data-tq-ms-redirect-hint="" sx={{ flexBasis: "100%" }}><summary style={{ cursor: "pointer" }}>Does Microsoft's page show an error?</summary>
            Error AADSTS50011: Your company's app does not list {MS_REDIRECT} yet - your IT adds it in that app under
            Authentication → Mobile and desktop applications, then press Sign in again. AADSTS700016: the client or tenant ID on this card is wrong.</Box>}
          {stalled && <Box component="span" data-tq-ms-stalled="" sx={{ flexBasis: "100%", color: INK, fontWeight: 600 }}>
            {plain ? "The sign-in hasn't come back. If Microsoft said it needs your company's approval, send the link below to your IT person. Once they say it is done, press Cancel and sign in again."
              : <>The sign-in didn't come back. If your company asked for an admin's approval - or Microsoft showed an error like AADSTS900971
            ("No reply address provided") or "Need admin approval" - your IT admin approves Taskuary once with the link below; once they have,
            Cancel and sign in again. Sign in with a code instead works too.</>}</Box>}
        </Typography>
      ) : flow ? (
        <Box sx={{ display: "flex", flexDirection: "column", gap: 0.75 }}>
          <Typography variant="body2" sx={{ color: INK }}>
            1. Open <a href={flow.verification_uri} target="_blank" rel="noreferrer">{String(flow.verification_uri).replace("https://", "")}</a> and enter this code:
          </Typography>
          <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
            <CopyValue value={flow.user_code} label="Copy the code"><Typography component="span" sx={{ ...mono, fontSize: 26, fontWeight: 600, letterSpacing: 3, color: INK, px: 1.5, py: 0.5,
              bgcolor: "var(--tq-panel, #fff)", border: `1px solid ${BORDER}`, borderRadius: 1.5 }}>{flow.user_code}</Typography></CopyValue>
            <Button variant="contained" disableElevation component="a" href={flow.verification_uri} target="_blank" rel="noreferrer"
              endIcon={<OpenInNewIcon sx={{ fontSize: 14 }} />}>Open the sign-in page</Button>
          </Box>
          <Typography variant="caption" sx={{ color: DIM, display: "flex", alignItems: "center", gap: 0.75 }}>
            <CircularProgress size={11} /> 2. Sign in with your Microsoft account and accept — this page finishes by itself.
            <Button size="small" onClick={cancel} sx={{ color: DIM }}>Cancel</Button>
          </Typography>
        </Box>
      ) : (
        <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap" }}>
          {legacy && (
            <Typography variant="body2" data-tq-ms-legacy="" sx={{ color: INK, fontWeight: 600, flexBasis: "100%" }}>
              Choose a Microsoft app below and sign in again to reconnect this account.
            </Typography>
          )}
          {setCfg && (needsApp || legacy || !(signedOut || held)) && <Box sx={{ flexBasis: "100%" }}>
            {conn.MsAcropora && <Box sx={{ mb: undecided ? 0 : 1.5 }}><Choices label="Microsoft app" mark disabled={busy} value={undecided ? null : shared}
              options={[true, false].map(useShared => [useShared, useShared ? "Use Taskuary’s app" : "Use your own app",
                plain && (useShared ? "Just sign in. Some companies’ IT has to allow it first." : "Your IT team registers one with Microsoft. It takes about 10 minutes.")])}
              onChange={(v) => { setChoice(v); setAdminUrl(""); setDetail(""); setState(""); }} /></Box>}
            {undecided ? null : shared ? <Typography variant="body2" sx={{ color: DIM }}>
              Your {chats ? "Teams chats go" : "email goes"} to this computer and the AI you picked, never to us.
              {conn.MsAcropora !== "verified" && " Microsoft’s page may say “unverified”: it has not finished checking who publishes the app."}
            </Typography> : <MsOwnApp conn={replacingShared ? { ...conn, MsApp: "" } : conn}
              cfg={app} setCfg={replacingShared ? setCustom : setCfg} />}
          </Box>}
          {signedOut && (
            <Typography variant="body2" sx={{ color: INK, fontWeight: 600, flexBasis: "100%" }}>
              Microsoft signed you out{who ? ` of ${who}` : ""}. I can't see your {what} until you sign in again —
              nothing is lost, and I'll catch up on everything that came in.
            </Typography>
          )}
          {problem && !onProblem && <Typography variant="body2" role="status" data-tq-ms-held="" sx={{ color: INK, fontWeight: 600, flexBasis: "100%" }}>{problem}</Typography>}
          {!undecided && <>
          <Button variant="contained" disableElevation disabled={busy || needsApp} onClick={() => start()}
            title={needsApp ? "Enter your app's Application (client) ID first - the steps are above" : undefined}>
            {busy ? <CircularProgress size={14} sx={{ color: "#fff" }} /> : plain && state === "error" ? btnLabel("try_again") : signedOut || legacy || held ? "Sign in again" : "Sign in with Microsoft"}</Button>
          {/* the device code is the second road, never the default: Conditional Access blocks it in many organisations */}
          <Button size="small" disabled={busy || needsApp} onClick={() => start(files, true)} sx={{ color: DIM }}
            title="For a Taskuary on another computer, or one this browser cannot reach: type a code on Microsoft's page instead">Sign in with a code instead</Button>
          {!plain && <AllowFiles checked={files} disabled={busy} hint={MS_FILES_HINT} onChange={setFiles} />}
          {/* the QUESTION is not the button. Asked and answered in one 48-character control, it was
              the widest thing on the card and read as a sentence somebody had made clickable. */}
          </>}
          {held && <Button size="small" onClick={signout} sx={{ color: DIM }}>Sign out</Button>}
          {!adminUrl && !signedOut && !held && !needsApp && !undecided && (
            <Box sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
              <Typography variant="caption" sx={{ color: DIM }}>{plain ? "Does your IT have to allow apps first?" : "Does IT have to approve apps?"}</Typography>
              <Button size="small" onClick={() => adminLink()} sx={{ color: DIM }}>{plain ? "Get the link for IT" : "Get the admin link"}</Button>
            </Box>
          )}
        </Box>
      )}
      {detail && !(held && state === "ok") && !(onProblem && state === "error") && <Typography variant="body2" sx={{ fontWeight: 600, color: state === "ok" ? "var(--tq-success, #47654a)" : "var(--tq-danger, #6b2733)" }}>
        {state === "ok" ? "✓" : "✗"} {detail}</Typography>}
      {adminUrl && !signedIn && (
        <Box sx={{ p: 1.25, border: `1px dashed ${BORDER}`, borderRadius: 1.5, bgcolor: "var(--tq-panel, #fff)", display: "flex", flexDirection: "column", gap: 0.5 }}>
          {plain ? <>
            <Typography sx={{ fontSize: 14, fontWeight: 600, color: INK }}>{blocked ? "Send this link to your IT person" : "Is this a work account? Send this link to your IT person"}</Typography>
            <Typography sx={{ fontSize: 13, color: DIM }}>{blocked ? "Your company has" : "Some companies have"} to allow Taskuary once before anyone can sign in. Your IT person opens the link, signs in and presses Accept. If the page
              after that says it can't connect, that is expected. When they say it is done, press {btnLabel("try_again")}.</Typography>
            <Box><CopyButton value={adminUrl} /></Box>
          </> : <><Typography variant="body2" sx={{ fontWeight: 600, color: INK }}>Approval link for your Microsoft 365 admin</Typography>
          <Typography variant="caption" sx={{ color: DIM, lineHeight: 1.5 }}>
            Forward this to whoever runs your Microsoft 365. They open the link, sign in, and click Accept - once, for everyone in your
            organisation. If the page after Accept says it can't connect, that's expected: the approval is done. Grant admin consent on the
            app's API permissions page does the same. Then click Sign in with Microsoft again.
          </Typography>
          <Typography variant="caption" data-tq-ms-no-reply="" sx={{ color: DIM, lineHeight: 1.5 }}>
            For AADSTS900971, ask the app administrator to check the Web redirect URI (http://localhost/api/ms/callback)
            or grant consent in Microsoft Entra under API permissions.
          </Typography></>}
          <Box sx={{ display: "flex", gap: 0.5, alignItems: "center" }}>
            <CopyValue value={adminUrl} label="Copy the link" style={{ flex: 1, minWidth: 0 }}><Typography component="span" sx={{ ...mono, fontSize: 11, color: INK, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{adminUrl}</Typography></CopyValue>
            <IconButton size="small" component="a" href={adminUrl} target="_blank" rel="noreferrer" title="open it (if you are the admin)"><OpenInNewIcon sx={{ fontSize: 15 }} /></IconButton>
          </Box>
        </Box>
      )}
    </Box>
  );
};

const ProcessingStep = ({ conn, reload }) => {
  const saveConn = useSaveConnector(reload);
  const [cfg, setCfg] = useState(parse(conn.ConfigJson));
  const [anchor, setAnchor] = useState(null);
  useEffect(() => { setCfg(parse(conn.ConfigJson)); }, [conn.ConfigJson]);
  const mode = cfg.bulk === "rank" ? "rank" : "clear";
  const set = async (v) => {
    const next = { ...cfg, bulk: v }; setCfg(next);
    await saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify(next) });
  };
  // HOW MANY of this input's items go in one task (batch.cap). It belongs to the connection, not to Settings: a repo firehose and a mailbox
  // are not the same appetite (the owner, 2026-09-18: "per connector input you can choose how many you want in each batch"). Clamped to the
  // same 1-20 the server clamps to, so the box cannot promise a number rank.head_size would refuse.
  const fallback = 10;
  const head = Number(cfg.bulk_head) || fallback;
  const setHead = async (raw) => {
    const n = Math.max(1, Math.min(20, Number(raw) || fallback));
    const next = { ...cfg, bulk_head: n }; setCfg(next);
    await saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify(next) });
  };
  return (
    <Box sx={{ mt: 2 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
        <Typography variant="caption" sx={{ ...label }}>
          One by one, or ranked together
        </Typography>
        <IconButton size="small" onClick={(e) => setAnchor(e.currentTarget)} title="How the two modes work" sx={{ p: 0.25 }}>
          <InfoOutlinedIcon sx={{ fontSize: 14, color: FAINT }} />
        </IconButton>
        <Popover open={!!anchor} anchorEl={anchor} onClose={() => setAnchor(null)}
          anchorOrigin={{ vertical: "bottom", horizontal: "left" }} transformOrigin={{ vertical: "top", horizontal: "left" }}>
          {BULK_HELP}
        </Popover>
      </Box>
      <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.5, mb: 0.75 }}>
        How tasks from this connection reach the agents. Applies to every task it creates; the Board’s Queued column follows it.
      </Typography>
      <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "minmax(0, 1fr) minmax(0, 1fr)" }, gap: 1 }}>
        {MODES.map(([v, title, desc]) => (
          <Box key={v} onClick={() => set(v)}
            sx={{ p: 1.25, borderRadius: 2, cursor: "pointer", bgcolor: PANEL,
              border: `${mode === v ? 1.5 : 1}px solid ${mode === v ? "var(--tq-border-strong, #6f8a6e)" : BORDER}`,
              "&:hover": { borderColor: "var(--tq-border-strong, #6f8a6e)" } }}>
            <Box sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
              <Radio size="small" checked={mode === v} sx={{ p: 0 }} />
              <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13 }}>{title}</Typography>
              {v === "clear" && <Typography variant="caption" sx={{ color: FAINT }}>default</Typography>}
            </Box>
            <Typography variant="caption" sx={{ color: DIM, display: "block", mt: 0.5, lineHeight: 1.5 }}>{desc}</Typography>
            {v === "rank" && mode === "rank" && (
              <Box onClick={(e) => e.stopPropagation()} sx={{ mt: 1.25, pt: 1.25, borderTop: `1px solid ${BORDER}`,
                display: "flex", alignItems: "center", gap: 1 }}>
                <TextField size="small" type="number" value={head} label="Per task"
                  onChange={(e) => setCfg({ ...cfg, bulk_head: e.target.value })}
                  onBlur={(e) => setHead(e.target.value)}
                  inputProps={{ min: 1, max: 20, style: { width: 52 } }} />
                <Typography variant="caption" sx={{ color: DIM, lineHeight: 1.45 }}>
                  {`The best ${head} go in one task, worked by one agent; the next ${head} start another (up to 20).`}
                </Typography>
              </Box>
            )}
          </Box>
        ))}
      </Box>
    </Box>
  );
};

// HOW FAR TRIAGE COMBINES this connection's messages into one task (combineLevel.js): saved as it is let go, one level per type
const CombineStep = ({ conn }) => {
  const kind = kindOf(conn.Type);
  const [level, setLevel] = useState(defaultLevel(kind));
  const [err, setErr] = useState("");
  useEffect(() => {
    let alive = true;
    api.get(`/api/combine/${kind}`).then(({ data }) => { if (alive && clampLevel(data.level)) setLevel(data.level); }).catch(() => {});
    return () => { alive = false; };
  }, [kind]);
  const save = async (v) => {
    const lv = clampLevel(v); if (!lv) return;
    try { await api.put(`/api/combine/${kind}`, { level: lv }); setErr(""); } catch (e) { setErr(e?.response?.data?.detail || "Not saved"); }
  };
  return (
    <Box sx={{ mt: 2 }} data-testid="combine-level">
      <Typography variant="caption" sx={{ ...label }}>
        How readily messages from here join a task
      </Typography>
      <Box sx={{ px: 1.5, mt: 0.5, maxWidth: 420 }}>
        <Slider size="small" min={LO} max={HI} step={1} marks={MARKS} value={level} aria-label="Combine level"
          sx={{ mt: 2.5, mb: 0, "& .MuiSlider-markLabel": { top: -16, fontSize: 11, color: FAINT }, "& .MuiSlider-markLabelActive": { color: INK } }}
          onChange={(_, v) => setLevel(v)} onChangeCommitted={(_, v) => save(v)} />
        <Box sx={{ display: "flex", justifyContent: "space-between", mt: -0.5, fontSize: 11.5, color: DIM }}>
          <span>{ENDS[0]}</span><span>{ENDS[1]}</span>
        </Box>
      </Box>
      <Typography variant="caption" sx={{ color: DIM, display: "block", lineHeight: 1.5 }}>{SAYS[level]} {ALWAYS}</Typography>
      {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #a33)", display: "block" }}>{err}</Typography>}
    </Box>
  );
};

// MEETINGS THAT FINISHED (taskuary/meetings.py): a card that does nothing else has the ordinary Inbound switches; Zoom's and Fathom's one
// is here on their card, and Teams' is its own, since its Inbound says chats - with the admin's approval link. Each says what it waits for
const MEETINGS_ONLY = ["granola_notes", "fireflies_notes", "meetily"], MEETING_CARDS = ["teams", "zoom", "fathom", ...MEETINGS_ONLY];
const MeetingsRow = ({ conn, reload }) => {
  const saveConn = useSaveConnector(reload), [roles, toggle] = useRoles(conn, reload), cfg = parse(conn.ConfigJson);
  const [link, setLink] = useState(""), [err, setErr] = useState("");
  const teams = conn.Type === "teams", on = teams ? !!cfg.meetings : roles.has("trigger");
  if (!MEETING_CARDS.includes(conn.Type) || (teams && cfg.account_type === "personal")) return null;
  // ...it starts from the press: the last start and note go with the switch, so on again is never the weeks between
  const flip = () => { const { meetings, meetings_from, meetings_at, meetings_note, ...rest } = cfg;      // eslint-disable-line no-unused-vars
    saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify(on ? rest : { ...rest, meetings: true }) }); };
  const approve = async () => {
    setErr("");
    try { const { data } = await api.get(`/api/connectors/${conn.ConnectorId}/ms/adminlink?meetings=true`); setLink(data.url); }
    catch (e) { setErr(e?.response?.data?.detail || "could not build the approval link"); }
  };
  return (
    <Box data-tq-meetings="">
      {!MEETINGS_ONLY.includes(conn.Type) && <RoleRow on={on} onToggle={teams ? flip : () => toggle("trigger")} label="Finished meetings"
        desc={`Each meeting that finishes from now on comes in once, with its transcript, and opens one task.${teams ? " Your Microsoft 365 admin must approve transcript access. Agents with tool access can also look up earlier Teams meetings on request." : ""}`} />}
      {teams && on && (link
        ? <Typography variant="body2" sx={{ mt: 1, color: DIM, wordBreak: "break-all" }}><a href={link} target="_blank" rel="noreferrer">Open Microsoft admin approval</a> · <CopyValue value={link} label="Copy the link">Copy link</CopyValue>
          <br />If Microsoft reports AADSTS900971, ask the app administrator to check the Web redirect URI
          (http://localhost/api/ms/callback) or grant consent in Microsoft Entra under API permissions.</Typography>
        : <Button size="small" onClick={approve} sx={{ mt: 1 }}>Get the admin approval link</Button>)}
      {err && <Typography variant="caption" sx={{ color: "var(--tq-danger, #6b2733)", display: "block" }}>{err}</Typography>}
      {cfg.meetings_note && <Typography variant="caption" sx={{ color: DIM, display: "block", mt: 1, lineHeight: 1.5 }}>Meetings: {cfg.meetings_note}</Typography>}
    </Box>
  );
};

const InboundStep = ({ conn, m, mine, reload }) => {
  const saveConn = useSaveConnector(reload), saveSrc = useSaveSource(reload);
  const [roles, toggle] = useRoles(conn, reload);
  const [cfg, setCfg] = useState(parse(conn.ConfigJson));
  const [ask, setAsk] = useState(null);           // the public-repo question, asked in-app
  useEffect(() => { setCfg(parse(conn.ConfigJson)); }, [conn.ConfigJson]);
  const gh = conn.Type === "github";
  const on = roles.has("trigger") || roles.has("feed") || (gh && ghInboundExplicit(mine));
  const prompts = promptsFor(conn.Type);
  // the prompts are settings like the rest of the card: each edit joins its draft, and the card's one Save keeps them
  const setPrompt = (key, v) => { const next = { ...cfg, [key]: v }; setCfg(next); saveConn({ ConnectorId: conn.ConnectorId, ConfigJson: JSON.stringify(next) }); };
  return (
    <Box sx={{ mt: 1, maxWidth: 640 }}>
      {/* 1 — the switch: does this connection create work at all */}
      <Typography variant="caption" sx={{ ...label }}>
        Does it create work
      </Typography>
      {["trigger", "feed"].map((key) => (
        <RoleRow key={key} on={roles.has(key)} onToggle={() => toggle(key)}
          label={ROLE_META[key][0]} desc={ROLE_META[key][1]} />
      ))}
      <MeetingsRow conn={conn} reload={reload} />

      {/* 2 — github only: what each repo's items do, overriding the switch per repo */}
      {gh && (
        <Box sx={{ mt: 2 }}>
          <Typography variant="caption" sx={{ ...label }}>
            By repository - what issues and pull requests do
          </Typography>
          <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.5, mb: 0.5 }}>
            <b>tasks</b> = sorted like everything else that comes in, <b>feed</b> = shown to read only, <b>replies</b> (issues) = the issues
            themselves are ignored but a person commenting on one is sorted like everything else that comes in, <b>off</b> = ignored.
            The third picker says <b>whose</b> items may start a coding agent by themselves: <b>team</b> =
            owners, members and collaborators; <b>contributors</b> adds anyone who has had a change merged;
            <b>anyone</b> = every author. Everyone else’s items still become tasks for you to promote.
            A picker set here pulls that repo whatever the switches above say; it saves as soon as it is picked.
          </Typography>
          {mine.filter((s) => s.Active).map((s) => {
            const gc = parse(s.ConfigJson);
            return (
              <Box key={s.SourceId} sx={{ display: "flex", alignItems: "center", gap: 1, py: 1, borderBottom: `1px solid ${BORDER}`, flexWrap: "wrap" }}>
                <Typography sx={{ ...mono, color: INK, flex: "1 1 160px", fontSize: 13 }} noWrap>{s.Address}</Typography>
                {gc.private === false && <Chip size="small" label="public" sx={{ height: 18, fontSize: 11, bgcolor: "var(--tq-tint-brass, #f1e1da)", color: "var(--tq-danger, #6b2733)" }} />}
                {["issues", "prs", "auto"].map((kind) => (
                  <Select key={kind} size="small" value={githubInboundValue(gc, roles, kind)}
                    sx={{ fontSize: 11.5, height: 26, ".MuiSelect-select": { py: 0.4 } }}
                    onChange={(e) => {
                      const v = e.target.value;
                      const apply = async () => {
                        await saveSrc({ SourceId: s.SourceId, ConfigJson: JSON.stringify({ ...gc, [kind]: v }) });
                      };
                      // a public repo: anyone on the internet can open a PR, and with this on each one
                      // may start an agent (the session cap still holds - Settings → Agents at once, 4 by default)
                      if (kind === "auto" && v !== "off" && gc.private !== true) {
                        const who = v === "anyone" ? "any author's" : v === "contributors" ? "any past contributor's" : "any team member's";
                        setAsk({ title: `${s.Address} is ${gc.private === false ? "a public repo" : "not known to be private"}`,
                          text: `With "${v}" on, ${who} PR or issue can start a coding agent by itself. Uncontrolled PRs mean uncontrolled agents, limited only by the session cap (Settings → Agents at once).`,
                          label: `Turn on "${v}" anyway`, onConfirm: apply });
                        return;
                      }
                      apply();
                    }}>
                    {(kind === "auto" ? ["off", "team", "contributors", "anyone"] : kind === "issues" ? ["tasks", "feed", "replies", "off"] : ["tasks", "feed", "off"]).map((v) => (
                      <MenuItem key={v} value={v} sx={{ fontSize: 12 }}>
                        {kind === "prs" ? "PRs" : kind === "issues" ? "issues" : "agent"}: {v}</MenuItem>
                    ))}
                  </Select>
                ))}
              </Box>
            );
          })}
        </Box>
      )}
      {/* processing: one by one, or ranked together - every inbound card, whether on or not */}
      {ask && <Confirm open title={ask.title} text={ask.text} confirmLabel={ask.label} onConfirm={ask.onConfirm} onClose={() => setAsk(null)} />}
      {!MEETINGS_ONLY.includes(conn.Type) && <ProcessingStep conn={conn} reload={reload} />}
      {/* how far triage combines its messages into one task - the message connections only */}
      {combines(conn.Type) && <CombineStep conn={conn} />}
      {/* the standing prompt, right where inbound is decided */}
      {prompts.length > 0 && (
        <Box sx={{ mt: 2, opacity: on ? 1 : 0.5 }}>
          <Typography variant="caption" sx={{ ...label }}>
            What the agent is told about work from here
            {on ? "" : " — turn inbound on above first"}
          </Typography>
          {prompts.map(([key, label, hint]) => (
            <TextField key={key} fullWidth multiline minRows={2} label={label} helperText={hint}
              value={cfg[key] || ""} onChange={(e) => setPrompt(key, e.target.value)}
              sx={{ bgcolor: "var(--tq-panel, #fff)", mt: 1.5 }} />
          ))}
        </Box>
      )}
    </Box>
  );
};

/* What "Get AI to set it up" hands the coding agent. The Guide is written for a person; these
   steps are written for the agent - and where a card has none, the agent works from the Guide
   under the one standing rule the caption states. */
const AgentSteps = ({ steps, conn }) => {
  const [open, setOpen] = useState(false);
  return (
    <Box sx={{ mt: 1.5 }}>
      <Button size="small" variant="text" aria-expanded={open} data-tq-agent-steps="" onClick={() => setOpen((v) => !v)} sx={{ fontSize: 12.5, color: DIM, px: 0.5, ml: -0.5 }}
        endIcon={<ExpandMoreIcon sx={{ fontSize: 16, transform: open ? "rotate(180deg)" : "none", transition: "transform .2s" }} />}>What Set up with AI is told</Button>
      <Fold open={open}><Box sx={{ pt: 1 }}>
        <Typography variant="body2" sx={{ color: DIM, mb: 1 }}>
          One standing rule: anything on this machine — installs, starting processes, commands, config, the API — is the agent's own job; only your accounts, phone,
          browser or admin console are yours to do. {steps?.length ? "Then these steps:" : "This connection has no steps of its own for it, so it works from the ones above."}
        </Typography>
        {!!steps?.length && <Steps steps={steps} conn={conn} />}
      </Box></Fold>
    </Box>
  );
};

// ...and a step that names a value - the redirect URL, the push path, the scopes - shows it, from the card's own sign-in (guideValues.js)
const useGuideValues = (conn, steps) => {
  const need = !!conn?.ConnectorId && (steps || []).some((s) => !isValidElement(s) && stepParts(s).some((p) => typeof p === "object"));
  const [vals, setVals] = useState({});
  const saved = savedKey(conn || {});      // a redirect address typed on the card moves the redirect URL with it
  useEffect(() => { if (need) api.get(`/api/connectors/${conn.ConnectorId}/guide`).then((r) => setVals(r.data?.values || {}), () => setVals({})); },
    [need, saved]);   // eslint-disable-line react-hooks/exhaustive-deps
  return vals;
};
const Linked = ({ s }) => siteParts(s).map((t, i) => typeof t === "string" ? t
  : <a key={i} href={t.href} target="_blank" rel="noreferrer">{t.text}</a>);
const GuideStep = ({ step, vals }) => stepParts(step, vals).map((p, i) => typeof p === "string" ? <Linked key={i} s={p} />
  : p.value ? <CopyValue key={i} value={p.value} /> : <i key={i}>{guideName(p.key)}</i>);
const Steps = ({ steps, conn }) => {
  const vals = useGuideValues(conn, steps);
  return (
    <StepList>{steps.map((step, i) => <li key={i}>{isValidElement(step) ? step : <GuideStep step={step} vals={vals} />}</li>)}</StepList>
  );
};

// TEAMS FOR A PERSONAL ACCOUNT (the owner, 2026-11-09): Graph reads only work and school chats, and Teams free has no API, so the
// personal road signs in once in this card's own browser view and reads the chats through it (teamsweb.py). Opt-in, said plainly.
const TEAMS_KINDS = [["work", "Work or school (Microsoft 365)"], ["personal", "Personal (Teams free, via the browser)"]];
const TEAMS_WEB_NOTE = "Reads your chats through a browser session on this computer; Microsoft has no API for personal Teams, so it may need a fix when Microsoft changes the page.";
export const TeamsAccount = ({ conn, cfg, setCfg, reload, onSignedIn }) => {
  const kind = cfg.account_type === "personal" ? "personal" : "work";
  const [sid, setSid] = useState(""), [busy, setBusy] = useState(""), [said, setSaid] = useState(null);
  const pick = async (v) => {
    if (v === kind) return;
    const next = { ...cfg, account_type: v };
    setCfg(next); setSaid(null);
    try { await api.post("/api/connectors", { ConnectorId: conn.ConnectorId, ConfigPatch: cfgPatch(cfg, next) }); reload?.(); }
    catch (e) { setSaid({ ok: false, detail: e?.response?.data?.detail || "The choice did not save - pick it again." }); }
  };
  const signIn = async () => {
    setBusy("signin"); setSaid(null);
    try { const { data } = await api.post(`/api/connectors/${conn.ConnectorId}/teamsweb/signin`, {}, { timeout: 60000 }); setSid(data.sid); }
    catch (e) { setSaid({ ok: false, detail: e?.response?.data?.detail || "The browser did not open - press Sign in again." }); }
    setBusy("");
  };
  const done = async () => {
    setBusy("done");
    try { const { data } = await api.post(`/api/connectors/${conn.ConnectorId}/teamsweb/done`, {}, { timeout: 120000 }); setSaid(data); if (data.ok) { setSid(""); await onSignedIn?.(); } }
    catch (e) { setSaid({ ok: false, detail: e?.response?.data?.detail || "Teams could not be read - press Sign in again." }); }
    setBusy(""); reload?.();
  };
  // what the last read said, in the card's words: signed out asks for the sign-in again, a changed page says reading stopped
  const err = conn.LastError || "";
  const out = /signed out of teams/i.test(err), changed = /page changed/i.test(err);
  return (
    <Box data-tq-teams-account={kind} sx={{ display: "flex", flexDirection: "column", gap: 0.75 }}>
      <Typography variant="body2" sx={{ fontWeight: 600 }}>Account</Typography>
      {TEAMS_KINDS.map(([v, label]) => (
        <Box key={v} component="label" sx={{ display: "flex", alignItems: "center", gap: 0.5, cursor: "pointer", fontSize: 14 }}>
          <Radio size="small" checked={kind === v} onChange={() => pick(v)} value={v} name={`teams-kind-${conn.ConnectorId}`} sx={{ p: 0.5 }} />{label}
        </Box>
      ))}
      {kind === "personal" && <>
        <Typography variant="body2" data-tq-teams-web-note="" sx={{ color: DIM }}>{TEAMS_WEB_NOTE}</Typography>
        {out && <Typography variant="body2" role="alert" sx={{ color: "var(--tq-danger, #6b2733)" }}>Signed out of Teams. Sign in again to keep reading your chats.</Typography>}
        {changed && <Typography variant="body2" role="alert" sx={{ color: "var(--tq-danger, #6b2733)" }}>Teams' page changed; reading stopped.</Typography>}
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
          {!sid && <Button size="small" variant="contained" disableElevation onClick={signIn} disabled={!!busy}>
            {busy === "signin" ? <CircularProgress size={14} sx={{ color: "#fff" }} /> : out || conn.LastSyncAt ? "Sign in again" : "Sign in"}</Button>}
          {sid && <Button size="small" variant="contained" disableElevation onClick={done} disabled={!!busy}>
            {busy === "done" ? <CircularProgress size={14} sx={{ color: "#fff" }} /> : "I've signed in"}</Button>}
          {sid && <Typography variant="body2" sx={{ color: DIM }}>Take over the view below and sign in to Teams; Taskuary keeps only the browser's cookies.</Typography>}
        </Box>
        {sid && <Box sx={{ height: 460, border: `1px solid ${BORDER}`, borderRadius: 1, overflow: "hidden" }}><BrowserPane sid={sid} /></Box>}
      </>}
      {said && <Typography variant="body2" sx={{ color: said.ok ? DIM : "var(--tq-danger, #6b2733)" }}>{said.ok ? "✓ " : "✗ "}{said.detail}</Typography>}
    </Box>
  );
};
