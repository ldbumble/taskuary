// Scheduled reports - the pipeline builder: pick a source (a connection from the
// Connections tab, or an inline one), write the query, optionally an AI summary prompt,
// preview the whole pipeline, schedule it - results land on the Timeline. Connections
// stay pure connections; this tab is where reports are built and managed.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { sectionOr } from "./browseSection.js";
import { RowPressLine, useRowPress } from "./rowPress.jsx";
import {
  Alert, Autocomplete, Box, Button, Checkbox, Chip, CircularProgress, Dialog,
  DialogContent, DialogTitle, IconButton, ListSubheader, Menu, MenuItem, Select, Step, StepButton, StepContent,
  Stepper, Switch, TextField, Tooltip, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import ChevronLeftIcon from "@mui/icons-material/ChevronLeft";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";
import CloseIcon from "@mui/icons-material/Close";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import DragIndicatorIcon from "@mui/icons-material/DragIndicator";
import BoltIcon from "@mui/icons-material/Bolt";
import SyncIcon from "@mui/icons-material/Sync";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import AutoAwesomeIcon from "@mui/icons-material/AutoAwesome";
import api from "./api";
import { nameRank, nothingMatches, terms } from "./searchHits.js";
import { BrowseSearch } from "./BrowseSearch.jsx";
import { reportWords } from "./pageWords.js";
import { passes, readWords } from "./searchWords.js";
import { matches } from "./settingsSearch.js";
import { NL, SOURCE_KEYS, WORKFLOW_TYPES, addField, firstConnected, isWorkflowConfig, showValue, toShape, toSources } from "./sourceShape.js";
import { ASSISTANT, GRADIENT, PANEL2, BORDER, DIM, FAINT, INK, ACCENT2, card, label, mono, PILL_COLORS, ALERT, ALERT_INK } from "./theme.jsx";
import { recipientLabel, recipientOptions } from "./recipientOptions.js";
import { TASKUARY_CARDS, cardLabel, cardsLine, cardsOf, costLine, promptSources, sourceKey, tokenOf } from "./assistantBlocks.js";
import { ChannelIcon, StatusDot, timeAgo, Crumb, Empty, FilterPills, SideRail } from "./ui.jsx";
import { RecentlyDeleted, UndoLine, removeNow } from "./Removed.jsx";
import WorkflowEditor, { SchedulePicker, scheduleOf, withSchedule } from "./WorkflowEditor.jsx";
import RunSteps from "./RunSteps.jsx";
import ApproveWrite, { sameStep, useWrites } from "./ApproveWrite.jsx";
import AdvisorRuns from "./AdvisorRuns.jsx";
import { TYPE_LABELS, useScheduleWords } from "./reportWords.js";
import { lastRanAt } from "./reportRows.js";
import { asSteps, runWords } from "./workflowFlow.js";
import { onDraftHanded, takeDraft } from "./draftHandoff.js";
import { label as btnLabel } from "./buttons.js";
import { ideaCounted, ideaWord } from "./lanes.js";   // an Advisor line's kind, in lanes.json's words
import { DASH, placeName } from "./words.js";
import { useCapabilities } from "./capabilities.js";
import DashboardEditor from "./DashboardEditor.jsx";
import { plural } from "./timeWords.js";
import { openAppLink } from "./appLinks.js";
import { openRun } from "./funnelPile.js";
import { routeOfHash } from "./canvasLinks.js";
import { NewSkill, PB_EMPTY, PB_OPEN, SkillDetail, SkillRow, RecentlyDeleted as SkillsDeleted, pbOpen, useSkills } from "./SkillShelf.jsx";
import { NEW_PB, takeSkillAsk } from "./skillOpen.js";
import ImportSkill from "./ImportSkill.jsx";
import SetupWithAi, { onBuilt } from "./SetupWithAi.jsx";
import { useViewExtras } from "./pageView.js";
import { isDigest } from "./MorningDigest.jsx";

const AI_FIELD = ["AI summary prompt (optional)", "ai_prompt", "multiline",
  "e.g. Summarize headcount by site. Flag anything under 70 and any day-over-day drop."];
export const FIELDS = {
  mssql: [["query", "query", "multiline", "SELECT TOP 20 * FROM ..."], AI_FIELD],
  database: [["query", "query", "multiline", "SELECT ... (any SQL the connected engine speaks)"], AI_FIELD],
  // service and operation are PICKED, not typed - see AwsPicker. botocore ships both lists
  // locally, so getting a name wrong no longer waits until a scheduled run fails to tell you.
  aws: [["service", "service", "aws_service", "s3 · logs · ec2 · athena · dynamodb ..."],
    ["operation", "operation", "aws_operation", "list_buckets · describe_instances ..."],
    ["params (JSON)", "params", "multiline", '{"Bucket": "my-bucket"}'],
    ["path into the response", "path", "text", "Contents"], AI_FIELD],
  s3_object: [["bucket", "bucket", "aws_bucket", "pick a discovered bucket"],
    ["region", "region", "text", "us-east-1"],
    ["key — read this object (blank = list instead)", "key", "text", "reports/latest.csv"],
    ["prefix — list under this", "prefix", "text", "reports/"], AI_FIELD],
  cloudwatch_logs: [["log group", "log_group", "aws_log_group", "pick a discovered log group"],
    // a log group is (name, region). Picking one fills this in; it is here so a hand-typed name
    // can still be pointed at the right region instead of failing with "does not exist".
    ["region", "region", "text", "us-east-1"],
    ["filter pattern (optional)", "pattern", "text", "?ERROR ?Exception"],
    ["hours back", "hours", "text", "24"], AI_FIELD],
  azure: [["ARM path (or full URL)", "path", "multiline", "/subscriptions/<id>/resourceGroups/<rg>/providers/Microsoft.Web/sites"],
    ["api-version", "api_version", "text", "2022-12-01"], AI_FIELD],
  azure_blob: [["storage account", "account", "text", "mystorageacct"],
    ["container", "container", "text", "reports"],
    ["blob — read this one (blank = list instead)", "blob", "text", "latest.csv"],
    ["prefix — list under this", "prefix", "text", ""], AI_FIELD],
  azure_logs: [["workspace id", "workspace_id", "text", "the Log Analytics workspace GUID"],
    ["KQL query", "query", "multiline", "AppExceptions | where TimeGenerated > ago(1d) | take 50"],
    ["hours back", "hours", "text", "24"], AI_FIELD],
  entra_users: [["OData filter (optional)", "filter", "text", "accountEnabled eq false"],
    ["properties to select (optional)", "select", "text", "displayName,userPrincipalName,accountEnabled,department"], AI_FIELD],
  entra_groups: [["group name or id (blank = list every group)", "group", "text", "All Staff"], AI_FIELD],
  entra_signins: [["hours back", "hours", "text", "24"],
    ["failed only (1 = just the failures)", "failed_only", "text", "1"], AI_FIELD],
  entra_licenses: [AI_FIELD],
  automate: [["days back", "days", "text", "30"], AI_FIELD],
  // The Assistant silently pulls selected saved report pipelines; its prompt judges all of
  // those current views together. The selector itself lives in ReportWizard below.
  assistant: [],
  taskuary: [["what it reads", "card", "taskuary_card", ""]],     // a card of Taskuary's own tables (assistantBlocks.TASKUARY_CARDS)
  // ...and the same tables as plain rows, the ones a dashboard draws from (dashboards.DATASETS)
  taskuary_data: [["what it reads", "dataset", "taskuary_dataset", ""], ["days back", "days", "text", "90"]],
  evening_inbox: [["hours back", "hours", "text", "8"], AI_FIELD],
  // the window starts at MIDNIGHT that many days back: 1 = all of yesterday plus today so far
  digest: [["days back (1 = all of yesterday + today so far; counted from midnight)", "days", "text", "1"], AI_FIELD],
  prometheus: [["PromQL query", "query", "multiline", 'up == 0   ·   sum(rate(http_requests_total[5m])) by (service)'], AI_FIELD],
  datadog: [["monitor name filter (blank = all monitors, trouble first)", "name", "text", "prod"], AI_FIELD],
  winrm: [["PowerShell to run on the remote box", "script", "multiline",
    "Get-Content C:/logs/latest.csv -Tail 20"], AI_FIELD],
  mcp: [["command", "cmd", "text", "npx / uvx / path to the MCP server"], ["args (one per line)", "args", "multiline", ""],
    ["tool", "tool", "text", "query"], ["tool args (JSON)", "tool_args", "multiline", '{"sql": "SELECT ..."}'], AI_FIELD],
  sqlite: [["db path", "db", "text", "C:/data/app.db"], ["query", "query", "multiline", "SELECT ..."], AI_FIELD],
  google_sheets: [["spreadsheet (URL or id)", "spreadsheet", "text", "https://docs.google.com/spreadsheets/d/…"],
    ["range (blank = the first sheet)", "range", "text", "Sheet1!A:F"], AI_FIELD],
  sharepoint_list: [["site", "site", "text", "contoso.sharepoint.com/sites/Ops"],
    ["list (its title in SharePoint)", "list", "text", "Requests"],
    ["max items", "top", "text", "200"], AI_FIELD],
  sharepoint_file: [["site", "site", "text", "contoso.sharepoint.com/sites/Ops"],
    ["path in the library (end with / to list a folder)", "path", "text", "Shared Documents/Reports/latest.xlsx"],
    ["sheet name (xlsx only, blank = the first)", "sheet", "text", ""],
    ["last N lines (text files only)", "tail", "text", "50"], AI_FIELD],
  local_file: [["file, folder, or a pattern", "path", "text", "C:/exports/sales-*.csv"],
    ["which one, when the pattern matches several", "pick", "pick_file", ""],
    ["last N lines (text and log files only)", "tail", "text", "50"],
    ["sheet name (xlsx only, blank = the first)", "sheet", "text", ""],
    ["path into the JSON (json only)", "path_expr", "text", "items"], AI_FIELD],
  // RULES AS CODE (reports.run_python_script): the script is shown whole, in its box, and is what runs - read it before you save
  python_script: [["the script - Python, run as written (leave empty to run a file of yours)", "script", "multiline",
      "import sys, json\nrows = [json.loads(l) for l in sys.stdin if l.strip()]\nprint(json.dumps([r for r in rows if r['days'] > 30]))"],
    ["or your own .py file on this computer", "path", "text", "C:/scripts/late_fees.py"],
    ["what it reads on stdin (in a routine: an earlier step, like {{s1}})", "input", "multiline", "{{s1}}"],
    ["stop it after this many seconds", "timeout", "text", "120"], AI_FIELD],
  intacct: [["object", "object", "text", "GLENTRY \u00b7 APBILL \u00b7 VENDOR \u00b7 GLACCOUNT \u00b7 LOCATION \u00b7 GLBUDGETITEM"],
    ["fields (comma separated \u2014 blank = every field on the object)", "fields", "csv_list",
      "RECORDNO, VENDORID, TOTALDUE, WHENDUE"],
    ["filters, one per line: FIELD op value", "filters", "filter_lines",
      "WHENDUE <= 08/31/2026\nSTATE = Posted"], AI_FIELD],
  intacct_fields: [["object", "object", "text", "APBILL \u2014 what does this object actually carry?"], AI_FIELD],
  // QuickBooks Online: QBO's own query language, one entity per query; the two lists people scan
  quickbooks: [["query (QBO SQL — one entity per query)", "query", "multiline", "SELECT * FROM Bill WHERE TxnDate >= '2026-08-01' ORDERBY TxnDate DESC"], AI_FIELD],
  quickbooks_vendors: [["vendor name contains (blank = every active vendor)", "name", "text", "amex"], AI_FIELD],
  quickbooks_accounts: [["account type (blank = every active account)", "type", "text", "Expense · Bank · Credit Card · Accounts Payable"], AI_FIELD],
  // Amazon SP-API: a window and a shape per named report; "any report" takes Amazon's own report type name
  amazon_sales_traffic: [["days back", "days", "text", "30"], ["granularity \u2014 DAY, WEEK or MONTH", "granularity", "text", "DAY"],
    ["one row per \u2014 date, or asin for one per product", "by", "text", "date"], AI_FIELD],
  amazon_orders: [["days back (by order date)", "days", "text", "7"], AI_FIELD],
  amazon_inventory: [AI_FIELD],
  amazon_settlement: [["look back (days, 90 at most)", "days", "text", "60"], ["how many of the newest settlements", "count", "text", "1"], AI_FIELD],
  amazon_report: [["report type (Amazon's name for it)", "report_type", "text", "GET_MERCHANT_LISTINGS_ALL_DATA"],
    ["days back (blank = the report type's own default)", "days", "text", "30"],
    ["report options (JSON, optional)", "options", "text", '{"reportPeriod": "WEEK"}'], AI_FIELD],
  amazon_marketplaces: [AI_FIELD],
  // Amazon Business (the same card): purchases by feed date, each line matched to its invoice or credit memo unless told not to
  amazon_business_transactions: [["days back (by feed date)", "days", "text", "7"],
    ["match each line to its invoice number — yes or no", "invoices", "text", "yes"],
    // the owner, 2026-10-30: the invoice PDFs themselves, attached to the run - off unless asked, 25 new ones a run at most
    ["attach invoice PDFs (up to 25 new a run) — yes or no", "pdfs", "text", "no"], AI_FIELD],
  // Stripe (stripe.py): a window of days on each list, and the filter Stripe's own list takes; amounts come back in money
  stripe_balance: [AI_FIELD],
  stripe_balance_transactions: [["days back", "days", "text", "30"], ["kind (blank = every kind)", "kind", "text", "charge · refund · payout · stripe_fee"], AI_FIELD],
  stripe_charges: [["days back", "days", "text", "30"], ["status (blank = all)", "status", "text", "succeeded · failed · pending"], AI_FIELD],
  stripe_payments: [["days back", "days", "text", "30"], ["status (blank = all)", "status", "text", "succeeded · requires_payment_method · canceled"], AI_FIELD],
  stripe_payouts: [["days back", "days", "text", "30"], ["status (blank = all)", "status", "text", "paid · pending · in_transit · failed"], AI_FIELD],
  stripe_refunds: [["days back", "days", "text", "30"], AI_FIELD],
  stripe_disputes: [["days back", "days", "text", "90"], ["status (blank = all)", "status", "text", "needs_response · under_review · won · lost"], AI_FIELD],
  stripe_customers: [["email (blank = every customer)", "email", "text", "someone@example.com"],
    ["days back — new customers only (blank = all of them)", "days", "text", ""], AI_FIELD],
  stripe_subscriptions: [["status", "status", "text", "active · trialing · past_due · canceled · all"], AI_FIELD],
  stripe_invoices: [["days back", "days", "text", "30"], ["status (blank = all)", "status", "text", "open · paid · uncollectible · void"], AI_FIELD],
  // the bank feed: which account (last four, a word of its name, or blank for all), how far back
  teller_transactions: [["account — last four digits, a word of its name, or blank for every account", "account", "text", "1234"],
    ["days back", "days", "text", "30"], AI_FIELD],
  teller_accounts: [AI_FIELD],
  teller_balances: [["account (blank = every account)", "account", "text", "Operating"], AI_FIELD],
  // the same feed from SimpleFIN: no last four in that protocol, so an account is named
  simplefin_transactions: [["account \u2014 a word of its name or its bank, or blank for every account", "account", "text", "Operating"],
    ["days back (90 at most \u2014 the bridge's own window)", "days", "text", "30"], AI_FIELD],
  simplefin_accounts: [AI_FIELD],
  simplefin_balances: [["account (blank = every account)", "account", "text", "Operating"], AI_FIELD],
  // the semantic layer (Assistant \u2192 Numbers): a number that was PROVED against numbers the owner
  // already knew, and the scheduled check that demotes it the day it stops reconciling
  metric: [["metric name", "name", "text", "the certified metric to read"],
    ["scope \u2014 whatever names one row of the grain", "scope", "text", "a site, a division, an entity"],
    ["period", "period", "text", "2026-07 \u00b7 2026 \u00b7 2026-07-01..2026-07-31"], AI_FIELD],
  metric_check: [["metric name (blank = check every one)", "name", "text", ""], AI_FIELD],
  // the AI itself as the source: a coding CLI agent runs a saved skill (a slash command) and/or a
  // prompt on the schedule, and what it answers IS the report - "run my weekly user-management
  // review every Monday". The summary pass is optional: the agent already wrote prose.
  agent: [["skill — the slash command the agent should run (optional)", "skill", "text", "/weekly-user-review"],
    ["prompt — what to do, or what the skill needs to know", "prompt", "multiline", "Review this week's user-management changes and list anything unusual."],
    ["repository folder — for a skill that lives in a repo (optional)", "cwd", "text", "C:/work/census"],
    ["model (optional — the agent's default otherwise)", "model", "text", ""], AI_FIELD],
  rest: [["url", "url", "text", "https://api.example.com/items"], ["headers (JSON)", "headers", "multiline", '{"Authorization": "Bearer ..."}'], ["json path", "path", "text", "data.items"], AI_FIELD],
  graphql: [["url", "url", "text", "https://api.example.com/graphql"],
    ["query", "query", "multiline", "query { viewer { name } }"],
    ["headers (JSON)", "headers", "multiline", '{"Authorization": "Bearer ..."}'],
    ["json path into data", "path", "text", "viewer.reports"], AI_FIELD],
  rss: [["feed url", "url", "text", "https://example.com/feed.xml"], AI_FIELD],
  // Research: the web as a source. Each is one REST call with a key on its card - what is NOT
  // here is anything that drives a browser (logging in, clicking), which needs CDP and a client
  // library rather than an API.
  exa: [["what to search for", "query", "multiline", "companies shipping local-first AI tools, last 30 days"],
    ["how many results", "num", "text", "8"],
    ["only these domains (optional, comma separated)", "domains", "text", "news.ycombinator.com, lobste.rs"],
    ["published since (optional)", "since", "text", "2026-01-01"], AI_FIELD],
  tavily: [["what to search for", "query", "multiline", "what changed in the EU AI Act this month"],
    ["depth", "depth", "text", "basic — or advanced for a harder question"],
    ["how many results", "num", "text", "8"],
    ["news window (optional)", "time_range", "text", "day · week · month · year"], AI_FIELD],
  firecrawl: [["page to read", "url", "text", "https://example.com/pricing"], AI_FIELD],
  reader: [["page to read", "url", "text", "https://example.com/pricing"], AI_FIELD],
  alchemy_prices: [["token symbols (up to 25)", "symbols", "text", "ETH,BTC"], AI_FIELD],
  alchemy_wallet: [["wallet address", "address", "text", "0x..."],
    ["Alchemy networks", "networks", "text", "eth-mainnet,base-mainnet"], AI_FIELD],
};
export { TYPE_LABELS };


/* The picker was 21 flat entries in the order the registry happens to list them, which is not a
   list anybody reads - it is a list you scroll while hoping. Grouped by where the data LIVES,
   because that is what you know when you arrive: on this machine, in a database, at AWS, in
   Microsoft, somewhere on the web. Anything new falls into "Other" rather than vanishing. */
/* An example ask per type. "AP bills due in the next 30 days" tells you what kind of sentence
   the box wants far better than an empty field does, and the types not listed here fall back to
   a generic line rather than needing one written for them. */
const PLACEHOLDER_FOR = {
  intacct: "AP bills due in the next 30 days — the vendor, the amount and the site",
  intacct_fields: "what a vendor bill carries in our company",
  amazon_sales_traffic: "sales and sessions per day for the last 30 days, best days first",
  metric: "occupancy for each site, last month",
  mssql: "yesterday's census by facility",
  database: "open orders by customer, newest first",
  sqlite: "the last 50 rows of the events table",
  local_file: "the newest census export in C:/exports, totalled by site",
  python_script: "run my late-fee script and tell me which invoices it flags",
  google_sheets: "the headcount tab of our staffing sheet",
  sharepoint_list: "open requests in the Ops site's Requests list",
  rest: "the open incidents from our status API",
  entra_users: "accounts that are disabled but still licensed",
  cloudwatch_logs: "errors in the api log group over the last 24 hours",
  s3_object: "the newest file under reports/ in our exports bucket",
  agent: "run my weekly user-management review",
  tavily: "what changed in nursing-home staffing rules this week",
};

const TYPE_GROUPS = [
  ["Taskuary itself", ["taskuary", "taskuary_data"]],
  ["This computer", ["local_file", "python_script", "sqlite", "mcp"]],
  ["Files & sheets", ["google_sheets", "sharepoint_list", "sharepoint_file"]],
  ["Databases", ["mssql", "database"]],
  ["AWS", ["aws", "s3_object", "cloudwatch_logs"]],
  ["Azure", ["azure", "azure_blob", "azure_logs"]],
  ["Microsoft 365 — Entra ID", ["entra_users", "entra_groups", "entra_signins", "entra_licenses"]],
  ["Monitoring", ["prometheus", "datadog"]],
  ["Corporate systems", ["intacct", "intacct_fields", "quickbooks", "quickbooks_vendors", "quickbooks_accounts",
    "amazon_sales_traffic", "amazon_orders", "amazon_inventory", "amazon_settlement", "amazon_report", "amazon_marketplaces", "amazon_business_transactions", "metric", "metric_check",
    "stripe_balance", "stripe_balance_transactions", "stripe_charges", "stripe_payments", "stripe_payouts", "stripe_refunds", "stripe_disputes",
    "stripe_customers", "stripe_subscriptions", "stripe_invoices"]],
  // the bank/card feed is money, not a corporate system: it belongs beside the market sources
  ["Markets & finance", ["simplefin_transactions", "simplefin_accounts", "simplefin_balances", "simplefin_spend",
    "teller_transactions", "teller_accounts", "teller_balances", "teller_spend",
    "yahoo_quotes", "yahoo_history", "coingecko_prices", "alchemy_prices", "alchemy_wallet", "fx_rates", "edgar_filings", "edgar_facts", "fred_series",
    "td_quotes", "td_indicator", "av_quotes", "finnhub_quotes", "finnhub_news", "finnhub_earnings", "finnhub_insiders",
    "polygon_bars", "polygon_snapshot", "tiingo_history", "tiingo_news", "marketstack_eod", "eodhd_eod", "fmp_fundamentals", "fmp_ratios",
    "alpaca_quotes", "alpaca_bars", "markets_screen"]],
  ["The AI itself", ["agent"]],
  ["Research the web", ["tavily", "exa", "reader", "firecrawl"]],
  ["The web", ["rest", "rss"]],
  ["Windows", ["winrm"]],
  ["Taskuary's own data", ["digest", "evening_inbox", "automate", "assistant"]],
];
// which connector CARD a type's credentials live on (mirrors reports.card_of server-side)
export const CARD_OF = { s3_object: "aws", cloudwatch_logs: "aws", azure_blob: "azure", azure_logs: "azure",
  alchemy_prices: "alchemy", alchemy_wallet: "alchemy",
  zoho_monthly_invoices: "zoho_invoice",
  entra_users: "azure", entra_groups: "azure", entra_signins: "azure", entra_licenses: "azure",
  intacct_fields: "intacct", sharepoint_list: "sharepoint", sharepoint_file: "sharepoint",
  amazon_report: "amazon_sp", amazon_sales_traffic: "amazon_sp", amazon_orders: "amazon_sp", amazon_inventory: "amazon_sp",
  amazon_settlement: "amazon_sp", amazon_marketplaces: "amazon_sp", amazon_business_transactions: "amazon_sp",
  ...Object.fromEntries(["balance", "balance_transactions", "charges", "payments", "payouts", "refunds", "disputes", "customers",
    "subscriptions", "invoices"].map((t) => [`stripe_${t}`, "stripe"])) };
const CARD_LABELS = { mssql: "SQL Server", winrm: "Remote Windows", database: "Any database", aws: "AWS", azure: "Azure",
  sharepoint: "SharePoint", google_sheets: "Google Sheets",
  prometheus: "Prometheus", datadog: "Datadog", exa: "Exa", tavily: "Tavily", firecrawl: "Firecrawl",
  intacct: "Sage Intacct", amazon_sp: "Amazon Seller Central", stripe: "Stripe" };
const BLANK = { type: "mssql", title: "", every_minutes: "", daily_at: "" };
const parse = (s) => { try { return JSON.parse(s || "{}"); } catch { return {}; } };
const isWorkflowSource = (s) => isWorkflowConfig(parse(s?.ConfigJson));
// a dashboard is a report you look at (dashboards.py): its own shelf, its own editor
const isDashboardSource = (s) => parse(s?.ConfigJson).type === "dashboard";
const DASH_BUCKETS = ["dashboards", "new-dashboard", "draft-dashboard"];

// The rules a "when a rule trips" line can carry - arithmetic on what came back, which is the one
// thing a model should not be trusted with ("spend over 500"). Same list as reports.ALERT_WHEN.
const RULES = [
  { v: "something_came_back", label: "anything came back" },
  { v: "nothing_came_back", label: "nothing came back" },
  { v: "fewer_than", label: "fewer than…", count: true },
  { v: "more_than", label: "more than…", count: true },
  { v: "contains", label: "it mentions…", text: true },
  { v: "missing", label: "it never mentions…", text: true },
];

// ── WHERE A RUN GOES: one card, four lines ─────────────────────────────────────────────
// Every report is saved as this card (reports.from_old_rules); the server says what it means in
// words (RouteWords), so the page never re-derives the rules. What is left here is only what an
// UNSAVED report shows before the server has seen it - reports.default_route, word for word.
export const ROUTE_LINES = ["timeline", "alert", "send", "triage"];
const ROUTE_HOW = ["always", "ai", "rule", "never"];
// triage is off until asked for (the owner, 2026-10-16: "if it's always show up then it's just a report fyi") - only a monitor,
// a report that speaks when something fails, is "if this happens, then triage, then fix"
const LINE_DEFAULT = { timeline: "always", send: "always", alert: "never", triage: "never" };
export const ASSISTANT_WHEN = "it has an idea that matters: something I would act on or need to know today, not a status note or a restatement of what is already in front of me";
// ...and an Assistant's ideas are each triaged as they are said (assistant.triage_ideas), so its triage line starts on
const lineOf = (c, line) => c?.route?.[line]
  || (c?.type === "assistant" && line === "timeline" ? { how: "ai", when: ASSISTANT_WHEN }
    : c?.type === "assistant" && line === "triage" ? { how: "always" } : { how: LINE_DEFAULT[line] });
export const fullRoute = (c) => Object.fromEntries(ROUTE_LINES.map((l) => [l, lineOf(c, l)]));
// `alert` is not "the phone" - it goes to whichever live channel you picked, as often email as
// WhatsApp (2026-09-17). What makes it an alert is that it skips Review, not the device.
export const LINE_SAYS = {
  timeline: ["show it under Reports", "a run to read"],
  alert: ["reach me right away", "the moment it lands, with no Review step"],
  send: ["send it out", "to the people it is addressed to"],
  triage: ["Let Taskuary decide if it needs a task", "sorted like everything else that comes in; nothing is made for what an open task already covers"],
};
// ...and what the model is literally asked, word for word as reports.LINE_SAYS and judge_prompt
// build it: a rule you cannot read is a rule you cannot trust.
const PROMPT_SAYS = {
  timeline: "show it under Reports on the owner's work rail as news to read",
  alert: "reach the owner right away, on whichever channel they chose",
  send: "send the report out to the people it is addressed to",
  triage: "let triage judge the run - it decides whether it needs a task, and makes none for what an open task already covers",
};
const aiLines = (c, lines) => lines.filter((l) => lineOf(c, l).how === "ai" && (lineOf(c, l).when || "").trim());
export const judgePrompt = (c, lines = ROUTE_LINES) => aiLines(c, lines)
  .map((l) => `${l.toUpperCase()}: yes|no — ${PROMPT_SAYS[l]}, but only if: ${lineOf(c, l).when.trim()}`)
  .join("\n");
// ...and a decision model is sent typed questions, one per line - mirrors decide.ask and reports.judge_for
export const JEV_FALSE = "Nothing in the state described above matches that.";
export const JEV_EVIDENCE = "Judge only what the run actually came back with. If it does not say a thing, that thing did not happen.";
export const judgeQuestions = (c, lines = ROUTE_LINES) => aiLines(c, lines)
  .map((l) => `${l}:\n  ask:   Decide whether to ${PROMPT_SAYS[l]}. ${JEV_EVIDENCE}\n`
    + `  yes:   ${lineOf(c, l).when.trim()}\n  no:    ${JEV_FALSE}\n  answer: a probability 0–1; ≥ 0.50 is yes`)
  .join("\n\n");
// a Reports line that speaks only on a condition - the one kind a run of which triage may judge
const CONDITIONAL = ["ai", "rule"];
const LINE_KEYS = ["how", "when", "rule", "count", "text"];
const sameLine = (a, b) => LINE_KEYS.every((k) => String(a?.[k] ?? "").trim() === String(b?.[k] ?? "").trim());
const lineWords = (r) => r.how === "always" ? "every run" : r.how === "ai" ? `the AI decides - ${(r.when || "").trim()}`
  : r.how === "rule" ? `when ${(RULES.find((o) => o.v === r.rule)?.label || r.rule).replace("…", r.text ? ` "${r.text}"` : ` ${r.count ?? ""}`)}` : "never";
// the short name a replayed run wears, so reading down the strip the DIFFERENCE is what stands out
const LINE_CHIP = { timeline: "Reports", alert: "reached you", send: "sent out", triage: "triaged" };

// `browse` (the assistant canvas, CanvasBrowse.jsx): Reports and Workflows are the sections, each report its tab row, and
// one report its own editor - drawn through the canvas's frame instead of this tab's rail.
export default function ReportsView({ onOpenTask = null, browse = null, browseState = {}, onBrowseState = null }) {
  const [sources, setSources] = useState(null);
  const pbs = useSkills();          // the third shelf: Reports / Workflows / Skills (SkillShelf.jsx)
  const [types, setTypes] = useState([]);
  const [connectors, setConnectors] = useState([]);
  const [syncing, setSyncing] = useState(false);
  const [note, setNote] = useState(null);
  const [err, setErr] = useState("");
  const [bucket, setBucket] = useState(() => {
    const value = /report=([^&]+)/.exec(window.location.hash || "")?.[1];
    return value === "new" ? "new-report"
      : ["workflows", "new-invoices", "new-agent", ...DASH_BUCKETS].includes(value) ? value
        : /^\d+$/.test(value || "") ? Number(value) : "reports";
  });   // which rail section is open (a newly promoted discussion links straight to its editor)
  const [q, setQ] = useState("");

  const [lastRuns, setLastRuns] = useState({});   // per source: what its last run read and did
  const load = useCallback(async () => {
    try {
      const [s, t, c, r] = await Promise.all([api.get("/api/sources"), api.get("/api/report-types"), api.get("/api/connectors"),
        api.get("/api/reports/last-runs").catch(() => null)]);
      setSources((s.data.data || []).filter((x) => x.Channel === "report"));
      setTypes(t.data.data || []); setConnectors(c.data.data || []);
      if (r?.data?.data != null) setLastRuns(r.data.data);
    } catch (e) { setErr(e?.response?.data?.detail || "The reports could not be loaded."); }
  }, []);
  useEffect(() => { load(); }, [load]);
  // ...and a thing the Assistant just built here is read in BEFORE its page opens (SetupWithAi's BUILT): opened first, it was "not here any more"
  useEffect(() => onBuilt(async (link) => { await load(); openAppLink(link); }), [load]);

  // Manual runs belong to the server, not to this mounted page. A synchronous browser request was
  // abandoned when the owner switched tabs, so the report stopped before it filed its result.
  // Queue the same background road the Assistant uses; leaving Reports cannot cancel it.
  const [draft, setDraft] = useState(null);   // a composed config waiting in the builder
  const [dashDraft, setDashDraft] = useState(null);   // a dashboard New composed, waiting for its editor (DashboardEditor)
  // ...and what the composer said about it, shown above step 1 of the draft - the list's note was hidden the
  // moment the draft opened, so a "not confident" or a failed check never reached the owner
  const [draftNote, setDraftNote] = useState(null);
  // a NEW report's first save remounts its editor on its new id: what it said and where it stood ride across
  const [carry, setCarry] = useState(null);
  // ...a row's press said on that row (rowPress): Run now reads "Running…" there until its own last run moves on, and a failure stays there
  const lastRef = useRef({}); lastRef.current = lastRuns;
  const runSig = (r) => (r ? `${r.run_id || ""}|${r.at || ""}` : "");
  const press = useRowPress({ landed: useCallback((sid, before) => runSig(lastRef.current[sid]) !== before, []), reload: load });
  useEffect(() => { press.check(); }, [lastRuns]);   // eslint-disable-line react-hooks/exhaustive-deps
  const [fixRun, setFixRun] = useState(null);     // {sid, runId}: Fix with AI pressed on a run in the list - the editor takes it
  const [routeAsk, setRouteAsk] = useState(null); // {sid, line, to, how}: the Assistant's "send it to ..." - the builder fills its box once
  useEffect(() => {
    const fromHash = () => {
      const value = /report=([^&]+)/.exec(window.location.hash || "")?.[1];
      if (value === "new") { setQ(""); setDraft(null); setBucket("new-report"); }
      else if (value === "draft" || value === "draft-workflow") { setQ(""); setBucket("draft"); }
      else if (["workflows", "new-invoices", "new-agent", ...DASH_BUCKETS].includes(value)) { setQ(""); setDraft(null); setBucket(value); }
      else if (/^\d+$/.test(value || "")) {
        setQ(""); setBucket(Number(value));
        // a failed run's Fix with AI pressed on its task (RunSteps): the workflow opens with the fix on its way
        const fix = /&fix=(\d+)/.exec(window.location.hash || "")?.[1];
        if (fix) setFixRun({ sid: Number(value), runId: Number(fix) });
        const route = routeOfHash(window.location.hash);
        if (route) setRouteAsk({ sid: Number(value), ...route });
      }
    };
    fromHash(); window.addEventListener("hashchange", fromHash);
    return () => window.removeEventListener("hashchange", fromHash);
  }, []);
  // a draft New built (draftHandoff): taken when this view opens, or the moment it is handed if it is already open
  useEffect(() => {
    // ...a dashboard's draft goes to its own editor, not the report builder
    const take = () => { const p = takeDraft(); if (p) (p.kind === "dashboard" ? setDashDraft({ config: p.config, meta: p.meta || {} }) : onDraftRef.current(p.config, p.meta)); };
    take();
    return onDraftHanded(take);
  }, []);
  const runNow = async (sid) => {
    press.start(sid, runSig(lastRuns[sid]));
    try {
      const { data } = await api.post(`/api/reports/${sid}/rerun`);
      // a workflow run IS a task: open it where the agent and its browser can be watched (the owner, 2026-10-08) - drawn at the press (openRun)
      if (openRun(data, onOpenTask, openAppLink)) press.done(sid);
      // ...a report runs in the background: its row reads Running… until its last run moves on, and that line says what came of it
    } catch (e) { press.fail(sid, e?.response?.data?.detail || "It could not be started - press Run now again."); }
    load();
  };
  // a report's clock, on or off - its row's switch and its builder's are this one road (the owner, 2026-11-02)
  // ...standing where he put it at his press (the owner, 2026-12-14: "all buttons instant"), the re-read after it what is stored
  const switchOn = async (s) => {
    setSources((all) => (all || []).map((x) => (x.SourceId === s.SourceId ? { ...x, Active: !s.Active } : x)));
    try { await api.post("/api/sources", { SourceId: s.SourceId, Active: !s.Active }); }
    catch (e) { press.fail(s.SourceId, `It could not be switched ${s.Active ? "off" : "on"} - ${e?.response?.data?.detail || "the app did not answer"}. Try again.`); }
    load();
  };
  const syncNow = async () => {
    setSyncing(true); setNote(null);
    try {
      const { data } = await api.post("/api/reports/due");
      setNote({ ok: true, detail: data?.report === "busy"
        ? "Reports are already running — whatever is due goes in that pass. If one fails, the bell says why."
        : "Running every report that is due, in the background — if none is due, nothing runs. If one fails, the bell says why." });
      setTimeout(() => { setSyncing(false); load(); }, 3000);
    } catch (e) {
      setSyncing(false);
      setNote({ ok: false, detail: e?.response?.data?.detail || "The due reports could not be started — try again in a moment." });
    }
  };
  const retry = () => { setErr(""); load(); };
  // the composer's word on a draft: a check it failed is a warning to fix before saving, never "Drafted."
  const onDraftRef = useRef(null);
  const onDraft = (config, meta) => {
    setDraft(config);
    const low = meta.confidence === "low";
    // a workflow's page has no steps: what it says is check it, then save (WorkflowEditor)
    const wf = isWorkflowConfig(config) && config.type !== "zoho_monthly_invoices";
    setDraftNote(meta.error ? { severity: "warning", text: `It drafted this, but: ${meta.error}. Fix that below before you save — nothing is saved yet.` }
      : { severity: low ? "warning" : "info", text: `${meta.explain || "Drafted."} ${wf
        ? (low ? "It is not confident about this one — check every field below before you save." : "Check it below, then Save or Save & run now.")
        : low ? "It is not confident about this one — preview it in step 2 before you save." : "Check it below and preview it in step 2 before you save."}` });
  };
  onDraftRef.current = onDraft;
  // ...and the one open, by its id (the everyday-asks audit, 2026-11-02): "run it" over a report's builder named it by its title alone, so
  // the Assistant's report.run guessed among titles; source_id is what its report tools take
  const openNow = browse ? browseState.open : bucket;
  // (no describe field: a report, dashboard or routine set up from words is built on its page by Set up with AI - build.py, 2026-11-13)
  useViewExtras("reports", { item: typeof openNow === "number" ? { kind: "report", id: openNow } : null });

  // a failed load is said, with a way to try again - a spinner here waited for ever
  if (!sources) return err
    ? <Alert severity="error" sx={{ m: 2 }} action={<Button color="inherit" size="small" onClick={retry}>{btnLabel("try_again")}</Button>}>{err}</Alert>
    : <CircularProgress size={22} sx={{ m: 4 }} />;

  /* Reports and workflows use the same durable scheduler rows, but they are not the same
     product concept. The rail says which is which; selecting either still opens it directly. */
  const titleOf = (s) => parse(s.ConfigJson).title || s.Address || `report ${s.SourceId}`;
  // ...never the Morning digest: it opens the main screen, and its time and on/off are in Settings (the owner, 2026-11-22)
  const reportSources = sources.filter((s) => !isWorkflowSource(s) && !isDashboardSource(s) && !isDigest(s));
  const workflowSources = sources.filter(isWorkflowSource);
  const dashboardSources = sources.filter(isDashboardSource);
  const railItems = [
    { section: "Reports", first: true },
    { key: "reports", label: "All reports", n: reportSources.length || null },
    ...reportSources.map((s) => ({ key: s.SourceId, label: titleOf(s) })),
    { key: "new-report", label: "+ New report" },
    { section: "Dashboards" },
    { key: "dashboards", label: "All dashboards", n: dashboardSources.length || null },
    ...dashboardSources.map((s) => ({ key: s.SourceId, label: titleOf(s) })),
    { key: "new-dashboard", label: DASH.new },
    { section: "Routines" },
    { key: "workflows", label: "All workflows", n: workflowSources.length || null },
    ...workflowSources.map((s) => ({ key: s.SourceId, label: titleOf(s) })),
    { key: "new-agent", label: "+ New routine" },
  ];
  // the canvas keeps its own place: a section, then one report (or a new one) open in it
  const bucketNow = browse ? (browseState.open ?? browseState.section ?? "reports") : bucket;
  const workflowOverview = bucketNow === "workflows";
  const dashOverview = bucketNow === "dashboards";
  const baseList = workflowOverview ? workflowSources : dashOverview ? dashboardSources : reportSources;
  const list = (q ? sources.filter((s) => !isDigest(s)) : baseList).filter((s) => !q || titleOf(s).toLowerCase().includes(q.toLowerCase()));
  const openId = typeof bucketNow === "number" ? bucketNow : null;
  const open = !q && (openId != null || ["new-report", "new-invoices", "new-agent", "draft", "new-dashboard", "draft-dashboard"].includes(bucketNow));
  const selectedSource = sources.find((s) => s.SourceId === openId);
  const starter = bucketNow === "new-invoices" ? { type: "zoho_monthly_invoices", title: "Monthly customer invoices", cron: "0 9 1 * *", customers: [] }
    : bucketNow === "new-agent" ? { type: "agent", access: "write", title: "", every_minutes: "" } : {};
  const selectedConfig = selectedSource ? parse(selectedSource.ConfigJson) : (draft || starter);
  const invoiceOpen = selectedConfig.type === "zoho_monthly_invoices";
  const workflowOpen = isWorkflowConfig(selectedConfig);
  const dashOpen = selectedSource ? isDashboardSource(selectedSource)
    : ["new-dashboard", "draft-dashboard"].includes(bucketNow) || (!!browse && browseState.section === "dashboards" && bucketNow === "draft");
  const backTo = dashOpen ? "dashboards" : workflowOpen ? "workflows" : "reports";

  // one report open: the tab's rail moves, or the canvas's line does
  const openOne = (sid) => { setQ(""); if (browse) onBrowseState?.({ ...browseState, open: sid }); else setBucket(sid); };
  const row = (s) => {
        const c = parse(s.ConfigJson);
        // both halves, not the first one: "on startup" alone hid the Monday cron behind it
        const sched = c.on_startup || c.cron || c.every_minutes || c.daily_at ? s.ScheduleWords || "" : "";   // in the server's words
        // NO CLOCK IS A REPORT THAT STOPPED (D2, the owner 2026-09-28): it said "daily" and ran only by hand, so
        // it wears a red border and says so - a workflow is started by hand on purpose and is left alone
        const unscheduled = !sched && !isWorkflowConfig(c);
        // ...and every row takes that frame's inset, so Run now, Edit and the switch stand in one column down the list
        // ...ON A PHONE the name takes the first line and the buttons the next (the phone audit, 2026-11-13): in one line at 390px the
        // name's box got 0px and "Advisor - its notes for you" stood one word to a line, a column of mono down the left edge
        return (
          <Box key={s.SourceId} sx={{ px: 1, border: "1px solid transparent", borderBottom: `1px solid ${BORDER}`,
            ...(unscheduled ? { borderColor: ALERT, borderRadius: 1, my: 0.5 } : {}) }}>
          <Box onClick={() => openOne(s.SourceId)}
            sx={{ display: "flex", flexWrap: { xs: "wrap", sm: "nowrap" }, alignItems: "center", gap: 1.5, py: 1.5, cursor: "pointer",
              "&:hover": { bgcolor: "var(--tq-panel, #faf8f4)" } }}>
            <StatusDot ok={!!s.Active} />
            <ChannelIcon channel={isWorkflowConfig(c) ? "workflow" : "report"} />
            <Box sx={{ flex: { xs: "1 1 calc(100% - 132px)", sm: 1 }, minWidth: 0 }}>
              <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13.5 }} noWrap>{c.title || s.Address}</Typography>
              <Typography variant="caption" sx={{ color: FAINT }}>
                {asSteps(c) && c.flow.length ? plural(c.flow.length, "step")
                  : (c.sources || []).length > 1 ? `${c.sources.length} sources` : (TYPE_LABELS[c.type] || c.type || "rest")} · {sched || "no schedule"}{lastRanAt(s, lastRuns) ? ` · ran ${timeAgo(lastRanAt(s, lastRuns))}` : " · never ran"}
              </Typography>
              {unscheduled && <Typography variant="caption" sx={{ color: ALERT_INK, display: "block" }}>
                No schedule — it only runs when you press Run now. Give it one in step 3.</Typography>}
            </Box>
            {/* on a phone the switch stands beside the name and what a press does stands under it, on the name's own edge: they shared one line,
                and it began in one place for a report with an AI summary and in another for one without (2026-12-28) */}
            <Box data-tq-row-presses="" sx={{ display: { xs: "flex", sm: "contents" }, alignItems: "center", gap: 1.5, order: { xs: 2, sm: 0 }, flex: "1 0 100%", pl: "46px", mt: -0.75 }}>
            {c.ai_prompt && <Box sx={{ order: { xs: 1, sm: 0 }, ml: { xs: "auto", sm: 0 }, display: "flex", alignItems: "center", gap: 0.4, px: 1, py: 0.25, borderRadius: 99,
              bgcolor: "var(--tq-inset, #eae4d8)", border: "1px solid var(--tq-border, #d8cfbe)" }}>
              <AutoAwesomeIcon sx={{ fontSize: 12, color: "var(--tq-link, #55697a)" }} />
              <Typography variant="caption" sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, fontSize: 10 }}>AI summary</Typography>
            </Box>}
            {/* each named for its report (the everyday-asks audit, 2026-11-02): the Assistant reads the shelf by these names, and five
                rows of "Run now" and a switch with no name at all left it nothing to tell the AP ageing's from the headcount's */}
            <Button size="small" disabled={press.running(s.SourceId)} aria-label={`Run now: ${c.title || s.Address}`}
              startIcon={press.running(s.SourceId) ? <CircularProgress size={12} /> : <PlayArrowIcon sx={{ fontSize: 14 }} />}
              onClick={(e) => { e.stopPropagation(); runNow(s.SourceId); }}>{press.running(s.SourceId) ? "Running…" : "Run now"}</Button>
            <Button size="small" aria-label={`Edit: ${c.title || s.Address}`} onClick={() => openOne(s.SourceId)}>Edit</Button>
            </Box>
            <Switch sx={{ order: { xs: 1, sm: 0 } }} checked={!!s.Active} onClick={(e) => e.stopPropagation()} inputProps={{ "aria-label": `${c.title || s.Address} on its clock` }}
              onChange={() => switchOn(s)} />
          </Box>
          <RowPressLine press={press.of(s.SourceId)} />
          {lastRuns[s.SourceId] && <LastRun r={lastRuns[s.SourceId]} sid={s.SourceId} onChanged={load}
            onFix={lastRuns[s.SourceId].run_id ? (runId) => { setFixRun({ sid: s.SourceId, runId }); openOne(s.SourceId); } : null} />}
          </Box>
        );
  };
  const wizardNote = draft && !selectedSource ? draftNote : null;
  const carried = carry && carry.sid === openId ? carry : null;
  const saved = (then) => (sid, c) => { setDraft(null); setCarry(c ? { sid, ...c } : null); then(sid); };
  // a workflow has its own page (WorkflowEditor): what it does, who, where, what it asks, when it is done, when it runs
  const agentWorkflow = workflowOpen && !invoiceOpen;
  // a workflow that only reads is a report (the owner, 2026-10-18): the same reads open in the report builder, nothing saved yet
  const asReportDraft = (config, meta = {}) => {
    onDraft(config, { explain: "Made from the routine's reads - preview it, then save it as a report.", ...meta });
    if (browse) onBrowseState?.({ section: "reports", open: "draft" }); else setBucket("draft");
  };
  const toInvoices = () => { setDraft(null); if (browse) onBrowseState?.({ section: "workflows", open: "new-invoices" }); else setBucket("new-invoices"); };
  const wizard = (onBack, onSaved) => dashOpen
    ? <DashboardEditor key={String(bucketNow) + (dashDraft ? "-draft" : "")} sourceId={openId} draft={openId == null ? dashDraft : null} types={types} connectors={connectors}
        reload={load} onBack={() => { setDashDraft(null); onBack(); }} onSaved={(sid) => { setDashDraft(null); onSaved(sid); }} />
    : agentWorkflow
    ? <WorkflowEditor key={String(bucketNow)} sourceId={openId} sources={sources} connectors={connectors} types={types} draft={draft}
        reload={load} onOpenTask={onOpenTask} onBack={onBack} onSaved={saved(onSaved)} note={wizardNote}
        lastRun={openId != null && lastRuns[openId] ? (more) => <LastRun r={lastRuns[openId]} sid={openId} flush {...more} /> : null}
        lastRunRec={openId != null ? lastRuns[openId] : null}
        fixRun={fixRun?.sid === openId ? fixRun.runId : browse && browseState.fix && browseState.open === openId ? browseState.fix : null}
        onFixTaken={() => { setFixRun(null); if (browse && browseState.fix) onBrowseState?.({ ...browseState, fix: null }); }} onReport={asReportDraft}
        composer={(c) => <>
          <SetupWithAi kind="workflow" words={c.prompt || ""} sx={{ mb: 2 }} />
          <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: -1.25, mb: 2 }}>
            Monthly Zoho invoices have a form of their own — <Box component="span" onClick={toInvoices}
              sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, cursor: "pointer", "&:hover": { textDecoration: "underline" } }}>open it</Box>.
          </Typography>
        </>} />
    : invoiceOpen
    ? <InvoiceWorkflowWizard key={String(bucketNow)} sourceId={openId} sources={sources}
        connectors={connectors} draft={selectedConfig} reload={load} onBack={onBack} onSaved={saved(onSaved)}
        note={wizardNote} carry={carried} onCarried={() => setCarry(null)} />
    // ...a report's builder: its row's Run now and switch in its header, the same handlers and what they said (the owner, 2026-11-02), and
    // who a route sends to, when the Assistant brought it up with one (concierge.report_page: &line=&to=) - filled in for its Save
    : <ReportWizard key={String(bucketNow) + (draft ? "-draft" : "")} sourceId={openId} sources={sources}
        types={types} connectors={connectors} draft={selectedConfig} workflow={workflowOpen}
        reload={load} onBack={onBack} onSaved={saved(onSaved)} note={wizardNote} lastRun={lastRuns[openId]}
        carry={carried} onCarried={() => setCarry(null)}
        onRun={() => runNow(openId)} running={press.running(openId)} onSwitch={switchOn} said={press.of(openId)?.state === "failed" ? { sid: openId, ok: false, detail: press.of(openId).said } : null}
        routeAsk={routeAsk?.sid === openId ? routeAsk : browse && browseState.route && browseState.open === openId ? browseState.route : null}
        onRouteTaken={() => { setRouteAsk(null); if (browse && browseState.route) onBrowseState?.({ ...browseState, route: null }); }} />;

  if (browse) {
    const openSource = sources.find((x) => x.SourceId === browseState.open);
    // a link names a number, not a shelf (#report=<id>, a failed run's Fix it): a workflow opens under Workflows, where it lives.
    // No shelf named (the sidebar, "Run a report or workflow") is the reports themselves: three chips over nothing was a page
    // with no list on it, one press short of what the door says
    const section = openSource && isWorkflowSource(openSource) ? "workflows" : openSource && isDashboardSource(openSource) ? "dashboards"
      : sectionOr(browseState.section, ["reports", "dashboards", "workflows", "skills"]);
    const back = () => { setDraft(null); load(); pbs.load(); onBrowseState?.({ ...browseState, section, open: null }); };
    const pbSlug = pbOpen(browseState.open), pbBook = pbs.books.find((b) => b.slug === pbSlug);
    const sectionRows = section === "workflows" ? workflowSources : section === "reports" ? reportSources : section === "dashboards" ? dashboardSources : [];
    // THE PAGE'S BOX (the owner, 2026-12-25: "there's no search on skills ... reports do not have a search"): all four shelves, narrowed where they stand
    const kindOf = (x) => (isWorkflowSource(x) ? "routine" : isDashboardSource(x) ? "dashboard" : "report");
    const all = [...[...reportSources, ...dashboardSources, ...workflowSources].map((x) => ({ kind: kindOf(x), title: titleOf(x), text: x.ScheduleWords || "", on: !!x.Active, failed: !!lastRuns[x.SourceId]?.failed, x })),
      ...pbs.books.map((b) => ({ kind: "skill", title: b.title, text: `${b.slug} ${b.description || ""} ${(b.uses || []).join(" ")}`, on: b.enabled !== false, failed: false, b }))];
    const pageWords = reportWords(all), said = readWords(q, pageWords), asking = !!said.plain || said.on.length > 0, here = { workflows: "routine", dashboards: "dashboard", skills: "skill" }[section] || "report";
    const found = asking ? all.filter((i) => passes(said.on, i) && (!said.plain || matches(said.plain, i.title, i.kind, i.text)))
      .sort((a, b) => nameRank(a, terms(said.plain)) - nameRank(b, terms(said.plain)) || (b.kind === here) - (a.kind === here)) : [];
    const skillRow = (b) => ({ key: `pb-${b.slug}`, node: <SkillRow b={b}
      onOpen={() => { setQ(""); onBrowseState?.({ section: "skills", open: `${PB_OPEN}${b.slug}` }); }} onToggle={(on) => pbs.setOn(b.slug, on)} reload={pbs.load} /> });
    // what Remove kept for this shelf: Restore puts it back for 30 days (recentlydeleted.py)
    const binKinds = section === "workflows" ? ["workflow"] : section === "reports" ? ["report"] : section === "dashboards" ? ["dashboard"] : null;
    // a link to a report that has since been removed: the list, and why - never an empty editor saving to a missing id
    const missing = typeof browseState.open === "number" && !sources.some((x) => x.SourceId === browseState.open);
    return browse({
      title: "Reports", wide: true,
      // ...in one short line, as every page: how many there are is on the chips under it, and a longer one pushed the box down a line
      summary: "what runs for you, and your skills",
      // DASHBOARDS BESIDE REPORTS (the owner, 2026-10-23): Reports, Dashboards, Workflows, Skills - and the + New chips in that order
      sections: [{ key: "reports", label: "Reports", n: reportSources.length },
        { key: "dashboards", label: placeName("dashboards").split(" → ").pop(), n: dashboardSources.length },
        { key: "workflows", label: "Routines", n: workflowSources.length },
        { key: "skills", label: "Skills", n: pbs.books.length },
        // both ways in, always - not the open shelf's only: a new workflow was one click into Workflows away (the owner, 2026-10-15:
        // "it should say new workflow and new report right away without clicking in"). "new-invoices" is reached from the new workflow
        // ...and the third (the owner, 2026-10-22: "no new skill ui either??"): New skill's own dialog, opened on its shelf
        { key: "new-report", label: "+ New report" }, { key: "new-dashboard", label: DASH.new }, { key: "new-agent", label: "+ New routine" },
        { key: NEW_PB, label: "+ New skill" }],
      section: asking ? "" : section,
      search: <BrowseSearch name={section === "skills" ? "Search skills" : "Search reports"} value={q} onChange={setQ} words={pageWords} />,
      query: asking ? q : "", plain: said.plain,
      onSection: (key) => {
        setQ("");
        setDraft(null); setDashDraft(null);
        if (key === NEW_PB) takeSkillAsk();      // a blank one: words New handed and never landed are not this press's
        onBrowseState?.(key === "new-report" ? { section: "reports", open: "new-report" }
          : key === "new-dashboard" ? { section: "dashboards", open: "new-dashboard" }
          : key === NEW_PB ? { section: "skills", open: null, newPb: Date.now() }
          : key === "new-invoices" || key === "new-agent" ? { section: "workflows", open: key } : { section: key, open: null });
      },
      // the tab's own tools, beside its list: run what is due, and describe one for the AI to draft
      tools: section === "skills" ? (browseState.open == null ? <Box sx={{ display: "flex", flexDirection: "column" }}>
        <NewSkill key={browseState.newFor || browseState.newPb || ""} connectorType={browseState.newFor || ""} asked={!!browseState.newPb} onDone={pbs.load} button={false}
          onManual={() => onBrowseState?.({ section: "skills", open: `${PB_OPEN}new` })} />
        <Box sx={{ mt: 1.5 }}><ImportSkill onDone={pbs.load} /></Box>
        {!!pbs.err && <Typography variant="body2" sx={{ mt: 1, fontWeight: 600, color: "var(--tq-danger, #6b2733)" }}>✗ {pbs.err}</Typography>}</Box> : null)
      : section && browseState.open == null ? (
        <Box sx={{ mt: 1.5, display: "flex", flexDirection: "column", gap: 1 }}>
          <UndoLine kinds={["report", "workflow", "dashboard"]} onRestored={load} sx={{ mb: 0 }} />
          {!sectionRows.length && binKinds && <RecentlyDeleted kinds={binKinds} onRestored={load} sx={{ mt: 0 }} />}
          <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
            <Button size="small" variant="outlined" disableElevation onClick={syncNow} disabled={syncing}
              startIcon={syncing ? <CircularProgress size={12} /> : <SyncIcon sx={{ fontSize: 15 }} />}>
              {syncing ? "Running…" : "Run due now"}
            </Button>
            {/* ...and beside it, the describe box's door to the chat (SetupWithAi) */}
            {section === "reports" && <SetupWithAi kind="report" onOpen={() => { setDraft(null); onBrowseState?.({ section, open: "new-report" }); }} />}
            {section === "dashboards" && <SetupWithAi kind="dashboard" onOpen={() => { setDashDraft(null); onBrowseState?.({ section, open: "new-dashboard" }); }} />}
            {section === "workflows" && <SetupWithAi kind="workflow" onOpen={() => { setDraft(null); onBrowseState?.({ section, open: "new-agent" }); }} />}
          </Box>
          {/* ...and what a press said, on its own line under them: inside the row, Run now's three-line "running in the background"
              was squeezed between Set up with AI and the page's edge, and read as the toolbar breaking (2026-11-04) */}
          {note && <Typography variant="body2" sx={{ fontWeight: 600, color: note.ok ? "var(--tq-success, #47654a)" : "var(--tq-danger, #6b2733)" }}>{note.ok ? "✓" : "✗"} {note.detail}</Typography>}
        </Box>
      ) : null,
      cards: asking ? found.map((i) => (i.b ? skillRow(i.b) : { key: String(i.x.SourceId), node: row(i.x) })) : section === "skills" ? [...pbs.books.map(skillRow),
          // ...and under them, Recently deleted - with nothing on the shelf the shelf's own empty line still leads
          ...(pbs.deleted.length ? [
            ...(pbs.books.length ? [] : [{ key: "pb-none", node: <Typography sx={{ fontSize: 12.5, color: FAINT, p: 1 }}>{pbs.err || PB_EMPTY}</Typography> }]),
            { key: "pb-deleted", node: <SkillsDeleted items={pbs.deleted} onRestore={pbs.restore} /> }] : [])]
        : [...sectionRows.map((x) => ({ key: String(x.SourceId), node: row(x) })),
          ...(sectionRows.length && binKinds ? [{ key: "recently-deleted", node: <RecentlyDeleted kinds={binKinds} onRestored={load} /> }] : [])],
      detail: browseState.open != null && !missing ? (pbSlug != null ? <SkillDetail key={pbSlug} slug={pbSlug} onGone={back} />
        : wizard(back, (sid) => onBrowseState?.({ ...browseState, open: sid }))) : null,
      openLabel: pbSlug != null ? (pbSlug === "new" ? "a new skill being written (Reports - Skills)" : `the skill "${pbBook?.title || pbSlug}" (Reports - Skills), its words open`)
        : browseState.open === "new-report" ? "a new report being set up (Reports)"
        : section === "dashboards" && !openSource && browseState.open != null ? "a new dashboard being set up (Reports - Dashboards)"
        : openSource && section === "dashboards" ? `the dashboard "${titleOf(openSource)}" (Reports - Dashboards), drawn with its buttons`
        : openSource ? (section === "workflows" ? `the routine "${titleOf(openSource)}" (Routines), its steps open`
          : `the report "${titleOf(openSource)}" (Reports), its editor open`) : "",
      empty: section === "skills" ? (pbs.err || (pbs.loaded ? PB_EMPTY : "Reading the skills…")) : section === "dashboards" ? DASH.empty : section === "workflows" ? "No routines yet - + New routine describes one and sets it up." : "No reports yet - + New report walks you through one.",
      note: missing ? `That report (#${browseState.open}) is not here any more - these are the ones there are.` : "",
    });
  }

  return (
    <SideRail title="Reports" q={q} setQ={setQ} placeholder="Search reports and routines…"
      items={railItems} value={bucket} onChange={setBucket}
      note="Reports only read data and summarize it. Routines write data or keep state. Their connections live on the Connections tab.">
      {err && <Alert severity="error" onClose={() => setErr("")} sx={{ mb: 1.5 }}>{err}</Alert>}
      {open ? (
        wizard(() => { setBucket(invoiceOpen ? "workflows" : backTo); setDraft(null); load(); }, (sid) => setBucket(sid))
      ) : (<>
      <Box sx={{ display: "flex", alignItems: "center", mb: 2 }}>
        <Typography sx={{ color: INK, fontWeight: 600, fontSize: 15, flex: 1, minWidth: 0 }} noWrap>
          {q ? `Matches for “${q}”` : workflowOverview ? "Scheduled routines" : dashOverview ? "Dashboards" : "Scheduled reports"}
        </Typography>
        <Button size="small" variant="outlined" disableElevation onClick={syncNow} disabled={syncing} sx={{ mr: 1 }}
          startIcon={syncing ? <CircularProgress size={12} /> : <SyncIcon sx={{ fontSize: 15 }} />}>
          {syncing ? "Running…" : "Run due now"}
        </Button>
        {/* both, whichever list is open - the open one's is the filled button */}
        <Button size="small" variant={workflowOverview ? "outlined" : "contained"} disableElevation startIcon={<AddIcon sx={{ fontSize: 15 }} />}
          onClick={() => { setQ(""); setDraft(null); setBucket("new-report"); }} sx={{ mr: 1, ...(workflowOverview ? {} : { background: GRADIENT }) }}>New report</Button>
        <Button size="small" variant={workflowOverview ? "contained" : "outlined"} disableElevation startIcon={<AddIcon sx={{ fontSize: 15 }} />}
          onClick={() => { setQ(""); setDraft(null); setBucket("new-agent"); }} sx={workflowOverview ? { background: GRADIENT } : {}}>New routine</Button>
      </Box>
      {/* ...Run due now's word, under the row of buttons it was pressed in - a row's own press is said on that row (rowPress) */}
      {note && <Typography variant="body2" sx={{ mt: -1, mb: 1.5, fontSize: 12.5, color: note.ok ? DIM : "var(--tq-danger, #6b2733)" }}>{note.detail}</Typography>}
      <UndoLine kinds={["report", "workflow", "dashboard"]} onRestored={load} />
      {!workflowOverview && !dashOverview && <SetupWithAi kind="report" sx={{ mb: 2 }} onOpen={() => { setDraft(null); setBucket("new-report"); }} />}
      {dashOverview && <SetupWithAi kind="dashboard" sx={{ mb: 2 }} onOpen={() => { setDashDraft(null); setBucket("new-dashboard"); }} />}
      {!list.length && <Empty>{q ? nothingMatches(q, workflowOverview ? "Routines" : "Reports") : dashOverview ? DASH.empty : workflowOverview
        ? "No routines yet — New routine describes one and sets it up."
        : "No reports yet — New report walks you through source, query, AI summary and schedule."}</Empty>}
      {list.map((s) => row(s))}
      {!q && <RecentlyDeleted kinds={[workflowOverview ? "workflow" : dashOverview ? "dashboard" : "report"]} onRestored={load} />}
      </>)}
    </SideRail>
  );
}

/* ── the pipeline wizard: source → configure → test & preview → schedule ── */
/* WHERE a report goes. A chat id is a Graph id, a WhatsApp JID, a Discord channel number -
   nothing anyone types from memory, and a typo is a report that quietly goes nowhere at 6am.
   So both halves are PICKED out of what Taskuary can actually reach today (/api/send-targets:
   the channels with a live connector and replies switched on, and the destinations already seen
   on each). Email is the one exception - an address you have never had mail from is still a real
   address - so there, and only there, you may type one as well. */
// eight at a time, and a WhatsApp chat matched by its name and number - never its JID (recipientOptions)
const chatFilter = (opts, st) => recipientOptions(opts, st.inputValue, 8).slice(0, 8);

function Destination({ dest, onChange, targets, inboxes = {} }) {
  const chans = targets.map((t) => t.channel);
  const ch = dest.channel || chans[0] || "";
  const opts = targets.find((t) => t.channel === ch)?.to || [];
  // the chat Taskuary talks to you in comes first here - inside a picker, "the one you want" beats
  // "the one that spoke last", which is the order the list itself is built in
  const chatOpts = [...opts].sort((a, b) => (b.mine ? 1 : 0) - (a.mine ? 1 : 0));
  const picked = String(dest.to || "").split(",").map((x) => x.trim()).filter(Boolean);
  const named = (to) => recipientLabel(opts.find((o) => o.to === to) || { to });
  const empty = ch ? `no ${ch} chat seen yet` : "connect a channel first";
  // a chat Taskuary READS is refused at send time; a report saved before the picker knew that still holds
  // one, and said nothing about it for a week (the owner, 2026-09-24: "i am not getting those messages?")
  const inbox = picked.filter((to) => (inboxes[ch] || []).includes(to));
  return (
    <>
      {inbox.length > 0 && (
        <Typography variant="caption" sx={{ flexBasis: "100%", order: 99, color: "var(--tq-danger, #9b2c2c)", fontWeight: 600, fontSize: 11.5 }}>
          Not sent: Taskuary reads {named(inbox[0])} as an inbox, so nothing is ever posted there. Pick your own chat.
        </Typography>
      )}
      <Select size="small" value={ch} sx={{ bgcolor: "var(--tq-panel, #fff)", fontSize: 12.5, minWidth: 130 }} displayEmpty
        onChange={(e) => onChange({ channel: e.target.value, to: "" })}>
        {(!ch || chans.includes(ch) ? chans : [...chans, ch]).map((c) => (
          <MenuItem key={c} value={c} sx={{ fontSize: 12 }}>{c}{chans.includes(c) ? "" : " — not set up"}</MenuItem>
        ))}
        {!chans.length && <MenuItem value="" sx={{ fontSize: 12, color: FAINT }}>nothing can send yet</MenuItem>}
      </Select>
      {ch === "email" ? (
        <Autocomplete multiple freeSolo size="small" sx={{ flex: 1, minWidth: 240 }} options={opts.map((o) => o.to)}
          value={picked} onChange={(_e, v) => onChange({ to: v.map((x) => String(x).trim()).filter(Boolean).join(", ") })}
          renderOption={(props, o) => (
            <li {...props} style={{ fontSize: 12.5 }}>{named(o)}{named(o) !== o && <span style={{ color: FAINT }}>&nbsp;&middot; {o}</span>}</li>
          )}
          renderInput={(params) => <TextField {...params} sx={{ bgcolor: "var(--tq-panel, #fff)" }} label="to — who gets it"
            placeholder={picked.length ? "" : "pick, or type an address"} />} />
      ) : (
        /* A paired WhatsApp account knows every group its owner is in - around forty here - and a
           plain Select rendered all of them, unsorted, off the bottom of the screen (the owner,
           2026-09-17: "it should only show a few and searchable"). So: yours first, eight at a
           time, and type to reach the rest. */
        <Autocomplete size="small" sx={{ flex: 1, minWidth: 240 }} autoHighlight
          options={chatOpts} filterOptions={chatFilter}
          value={chatOpts.find((o) => o.to === picked[0]) || (picked[0] ? { to: picked[0], name: named(picked[0]), hint: "saved, not seen lately" } : null)}
          onChange={(_e, v) => onChange({ to: v?.to || "" })}
          getOptionLabel={(o) => (o ? recipientLabel(o) : "")}
          isOptionEqualToValue={(o, v) => o.to === v.to}
          noOptionsText={opts.length ? "no chat matches that" : empty}
          renderOption={(props, o) => (
            <li {...props} key={o.to} style={{ display: "block", paddingTop: 4, paddingBottom: 4 }}>
              <Typography variant="body2" sx={{ fontSize: 12.5, color: INK, fontWeight: 600 }}>
                {recipientLabel(o)}
                {o.mine && <Chip size="small" label="yours" sx={{ ml: 0.75, height: 16, fontSize: 9.5 }} />}
              </Typography>
              <Typography variant="caption" sx={{ ...mono, color: FAINT, fontSize: 10 }}>
                {[recipientLabel(o) === o.to ? "" : o.to, o.hint].filter(Boolean).join(" · ")}
              </Typography>
            </li>
          )}
          renderInput={(params) => <TextField {...params} sx={{ bgcolor: "var(--tq-panel, #fff)" }} label="to — the chat it lands in"
            placeholder={opts.length ? "type to search your chats" : empty} />} />
      )}
    </>
  );
}

// The receipt at the bottom of a saved report. The form above answers one field at a time; this
// answers the operational question in one glance: what is enabled, what it reads, when it runs,
// and what the result is allowed to do.
function SavedReportSummary({ source, workflow = false }) {
  if (!source) return null;
  const c = parse(source.ConfigJson);
  const sourceList = Array.isArray(c.sources) && c.sources.length ? c.sources : [c];
  const labels = sourceList.map((s) => s.label || TYPE_LABELS[s.type] || s.type).filter(Boolean);
  const watched = (Array.isArray(c.watch_sources) ? c.watch_sources.length : 0)
    + (Array.isArray(c.watch_source_ids) ? c.watch_source_ids.length : 0);
  // what it reads is the CARDS it chose, named - not a fixed sentence that was true of one report
  const reads = c.type === "assistant"
    ? [cardsLine(cardsOf(c)), watched ? plural(watched, "configured data source") : ""]
      .filter(Boolean).join(" and ") || "nothing yet — add a Taskuary card or a source"
    : labels.length > 1 ? `${labels.length} sources — ${labels.join(", ")}` : labels[0] || "one report source";
  return (
    <Box sx={{ ...card, ml: { xs: 0, sm: 4 }, mt: 2, p: 1.5, maxWidth: 720,
      bgcolor: source.Active ? "var(--tq-panel, #f2f7f1)" : PANEL2, borderColor: source.Active ? "var(--tq-border, #cfdcc9)" : BORDER }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.8, mb: 0.65 }}>
        <StatusDot ok={!!source.Active} />
        <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13.5 }}>
          {source.Active ? `Enabled ${workflow ? "workflow" : "report"}` : `Disabled ${workflow ? "workflow" : "report"}`}
        </Typography>
      </Box>
      <Typography variant="body2" sx={{ color: INK, lineHeight: 1.55, fontSize: 12.5 }}>
        Reads {reads}. Runs {source.ScheduleWords}.
      </Typography>
      <Typography variant="caption" sx={{ color: DIM, display: "block", mt: 0.45, lineHeight: 1.5 }}>
        {c.ai_prompt ? "AI writes the summary. " : "Uses the source result as-is. "}
        {source.RouteWords ? `Where each run goes — ${source.RouteWords}.` : ""}
      </Typography>
    </Box>
  );
}

/* A workflow is not a source-query-summary form. Its idle page is the month's workbench:
   customers and schedule at the top, durable amounts in the middle, Review handoff at the end. */
function InvoiceWorkflowWizard({ sourceId, sources, connectors, reload, onBack, onSaved, draft, note = null, carry = null, onCarried }) {
  const cur = sources.find((s) => s.SourceId === sourceId);
  const initial = cur ? parse(cur.ConfigJson) : (draft || { type: "zoho_monthly_invoices", title: "Monthly customer invoices", cron: "0 9 1 * *" });
  const zohoCards = connectors.filter((c) => c.Type === "zoho_invoice");
  const [cfg, setCfg] = useState({ ...initial, connector_id: initial.connector_id || zohoCards.find((c) => c.Active)?.ConnectorId || zohoCards[0]?.ConnectorId || "", customers: initial.customers || [] });
  const [customers, setCustomers] = useState([]);
  const [batches, setBatches] = useState([]);
  const [batch, setBatch] = useState(null);
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState(carry?.msg || "");
  const monthly = useScheduleWords({ cron: cfg.cron || "0 9 1 * *" });   // the cron typed, in the server's words
  useEffect(() => { if (carry) onCarried?.(); }, []);   // read once, at mount: the carry is spent
  const period = new Date().toISOString().slice(0, 7);
  const loadCustomers = useCallback(async () => {
    if (!cfg.connector_id) return setCustomers([]);
    try { setCustomers((await api.get(`/api/connectors/${cfg.connector_id}/zoho/customers`)).data.data || []); }
    catch (e) { setMsg(e?.response?.data?.detail || "Connect and test Zoho Invoice first."); setCustomers([]); }
  }, [cfg.connector_id]);
  const loadBatches = useCallback(async () => {
    if (!cur) return;
    const rows = (await api.get(`/api/reports/${cur.SourceId}/invoice-batches`)).data.data || [];
    setBatches(rows);
    if (rows[0]) setBatch((await api.get(`/api/invoice-batches/${rows[0].BatchId}`)).data);
  }, [cur?.SourceId]);
  useEffect(() => { loadCustomers(); }, [loadCustomers]);
  useEffect(() => { loadBatches().catch(() => {}); }, [loadBatches]);
  const picked = new Set((cfg.customers || []).map((x) => String(x.customer_id)));
  const toggle = (customer) => setCfg((c) => ({ ...c, customers: picked.has(String(customer.customer_id))
    ? c.customers.filter((x) => String(x.customer_id) !== String(customer.customer_id))
    : [...c.customers, customer] }));
  const save = async () => {
    setBusy("save"); setMsg("");
    try {
      if (!String(cfg.title || "").trim()) throw new Error("Give this routine a title.");
      if (!cfg.connector_id) throw new Error("Choose a Zoho Invoice connection.");
      if (!cfg.customers.length) throw new Error("Choose at least one customer.");
      const body = { Channel: "report", Address: cfg.title, ConnectorId: Number(cfg.connector_id), Active: true,
        ConfigJson: JSON.stringify({ ...cfg, type: "zoho_monthly_invoices", connector_id: Number(cfg.connector_id) }) };
      if (cur) body.SourceId = cur.SourceId;
      const { data } = await api.post("/api/sources", body); await reload();
      const said = "Saved. The schedule opens a batch; it never sends invoices.";
      setMsg(said); onSaved?.(data.sourceId, cur ? null : { msg: said });
    } catch (e) { setMsg(e?.response?.data?.detail || e.message || "Save failed"); }
    setBusy("");
  };
  const openMonth = async () => {
    setBusy("open"); setMsg("");
    try { setBatch((await api.post(`/api/reports/${cur.SourceId}/invoice-batches`, { period })).data); await loadBatches(); }
    catch (e) { setMsg(e?.response?.data?.detail || "Could not open the batch"); }
    setBusy("");
  };
  const patchItem = async (item, patch) => {
    try {
      await api.patch(`/api/invoice-batches/${batch.BatchId}/items/${item.ItemId}`, patch);
      setBatch((await api.get(`/api/invoice-batches/${batch.BatchId}`)).data);
    } catch (e) { setMsg(e?.response?.data?.detail || "Could not save that amount"); }
  };
  const prepare = async () => {
    setBusy("prepare"); setMsg("");
    try {
      const { data } = await api.post(`/api/invoice-batches/${batch.BatchId}/prepare`); setBatch(data.batch);
      setMsg(data.errors?.length ? `${plural(data.created, "draft")} created; ${data.errors.length} need attention: ${data.errors.join("; ")}`
        : `${plural(data.created, "draft")} created${data.reused ? `, ${plural(data.reused, "existing draft")} reused` : ""}. They are waiting on the task.`);
    } catch (e) { setMsg(e?.response?.data?.detail || "Could not prepare drafts"); }
    setBusy("");
  };
  return (
    <Box sx={{ maxWidth: 1050, mx: "auto" }}>
      <Crumb section="Routines" onBack={onBack} title={cur ? cfg.title : "New monthly invoice routine"} />
      {note && <Alert severity={note.severity} sx={{ mb: 1.5, fontSize: 12.5 }}>{note.text}</Alert>}
      <Box sx={{ ...card, p: 2, mb: 2 }}>
        <Typography variant="overline" sx={{ color: ACCENT2, fontSize: 10 }}>Routine setup</Typography>
        <Typography sx={{ color: INK, fontWeight: 600, fontSize: 15, mb: 0.4 }}>Monthly invoices → Zoho drafts → Review</Typography>
        <Typography variant="body2" sx={{ color: DIM, mb: 1.5 }}>The schedule starts a monthly checklist. You confirm amounts; Prepare creates drafts; approving each Review card sends it.</Typography>
        <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "minmax(240px,1fr) 250px 220px" }, gap: 1 }}>
          <TextField size="small" label="routine title" value={cfg.title || ""} onChange={(e) => setCfg({ ...cfg, title: e.target.value })} />
          <Select size="small" displayEmpty value={cfg.connector_id || ""} onChange={(e) => setCfg({ ...cfg, connector_id: e.target.value, customers: [] })}>
            <MenuItem value="" disabled>Zoho Invoice connection</MenuItem>
            {zohoCards.map((c) => <MenuItem key={c.ConnectorId} value={c.ConnectorId}>{c.Name}{c.Active ? "" : " — off"}</MenuItem>)}
          </Select>
          <TextField size="small" label="monthly cron" value={cfg.cron || ""} helperText={monthly}
            onChange={(e) => setCfg({ ...cfg, cron: e.target.value })} />
        </Box>
        <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 1 }}>Customers included each month</Typography>
        <Box sx={{ maxHeight: 210, overflowY: "auto", border: `1px solid ${BORDER}`, borderRadius: 1.5, mt: 0.5, bgcolor: "var(--tq-panel, #fff)" }}>
          {!customers.length && <Typography variant="body2" sx={{ color: DIM, p: 1.5 }}>No customers loaded. Save and connect the Zoho card, then return here.</Typography>}
          {customers.map((c) => <Box key={c.customer_id} onClick={() => toggle(c)} sx={{ display: "flex", alignItems: "center", px: 1, borderBottom: `1px solid ${BORDER}`, cursor: "pointer" }}>
            <Checkbox size="small" checked={picked.has(String(c.customer_id))} />
            <Typography sx={{ fontSize: 13, color: INK, flex: 1 }}>{c.customer_name}</Typography>
            <Typography variant="caption" sx={{ color: FAINT }}>{c.recipient || "no email in Zoho"}</Typography>
          </Box>)}
        </Box>
        <Box sx={{ display: "flex", gap: 1, alignItems: "center", mt: 1.25 }}>
          <Button variant="contained" disableElevation disabled={!!busy} onClick={save}>{busy === "save" ? "Saving…" : cur ? "Save routine" : "Save routine"}</Button>
          <Typography variant="caption" sx={{ color: DIM }}>{cfg.customers.length} selected · no automatic sending</Typography>
        </Box>
      </Box>
      {cur && <Box sx={{ ...card, p: 2 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", mb: 1.5 }}>
          <Box sx={{ flex: 1 }}><Typography variant="overline" sx={{ color: ACCENT2, fontSize: 10 }}>Monthly batch</Typography>
            <Typography sx={{ fontWeight: 600, color: INK }}>{batch ? `${batch.Period} · ${String(batch.Status).replaceAll("_", " ")}` : "No batch opened yet"}</Typography></Box>
          {batches.length > 1 && <Select size="small" value={batch?.BatchId || ""} onChange={async (e) => setBatch((await api.get(`/api/invoice-batches/${e.target.value}`)).data)}>
            {batches.map((b) => <MenuItem key={b.BatchId} value={b.BatchId}>{b.Period} · {String(b.Status).replaceAll("_", " ")}</MenuItem>)}</Select>}
          <Button variant="outlined" disabled={!!busy} onClick={openMonth}>{busy === "open" ? "Opening…" : `Open ${period}`}</Button>
        </Box>
        {batch?.items?.map((item) => <Box key={item.ItemId} sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "minmax(170px,1fr) 110px 130px minmax(180px,1fr) 140px" }, gap: 1, alignItems: "center", py: 1, borderTop: `1px solid ${BORDER}` }}>
          <Box><Typography sx={{ fontWeight: 600, fontSize: 13, color: INK }}>{item.CustomerName}</Typography>
            <Typography variant="caption" sx={{ color: item.Error ? "var(--tq-danger, #6b2733)" : FAINT }}>{item.Error || "copied from the latest prior invoice"}</Typography></Box>
          <Typography variant="caption" sx={{ color: DIM }}>last: {item.PreviousAmount == null ? "—" : `${item.Currency} ${Number(item.PreviousAmount).toFixed(2)}`}</Typography>
          <TextField size="small" type="number" label="this month" value={item.Amount ?? ""} disabled={["review_ready", "sent"].includes(item.Status)}
            onChange={(e) => setBatch({ ...batch, items: batch.items.map((x) => x.ItemId === item.ItemId ? { ...x, Amount: e.target.value } : x) })}
            onBlur={(e) => e.target.value && patchItem(item, { Amount: e.target.value })} />
          <TextField size="small" label="send to" value={item.Recipient || ""} disabled={["review_ready", "sent"].includes(item.Status)}
            onChange={(e) => setBatch({ ...batch, items: batch.items.map((x) => x.ItemId === item.ItemId ? { ...x, Recipient: e.target.value } : x) })}
            onBlur={(e) => patchItem(item, { Recipient: e.target.value })} />
          <Typography variant="caption" sx={{ color: item.Status === "sent" ? "var(--tq-success, #47654a)" : DIM, fontWeight: 600 }}>{String(item.Status || "").replaceAll("_", " ")}{item.InvoiceNumber ? ` · ${item.InvoiceNumber}` : ""}</Typography>
        </Box>)}
        {batch?.items?.length > 0 && <Box sx={{ display: "flex", alignItems: "center", gap: 1, mt: 1.5 }}>
          <Button variant="contained" disableElevation disabled={!!busy || batch.Status === "done"} onClick={prepare}>{busy === "prepare" ? "Preparing…" : "Prepare Zoho drafts"}</Button>
          <Typography variant="caption" sx={{ color: DIM }}>Each prepared customer becomes a separate approval on the task.</Typography>
        </Box>}
      </Box>}
      {msg && <Alert severity={/failed|could not|need attention|Choose|No /.test(msg) ? "warning" : "success"} sx={{ mt: 1.5 }}>{msg}</Alert>}
    </Box>
  );
}

/* WHERE EACH RUN GOES. One card, in the same grammar as the prompt card above it, because it IS a
   prompt: the model that read the result answers a yes/no per destination against sentences the
   owner wrote. It replaces three separate judgements of one run - "when should this reach you"
   (a three-way switch plus a row-shaped condition), "move it up in the pipe if" (a sentence) and
   delivery's own copy of the same three words - which used a different vocabulary each and could
   disagree about the same result.

   The conditions they replace could not do this job: `contains` matched substrings in an LLM's
   wording, `fewer_than` compared LINES of a summary, and a model that skipped the VERDICT line
   fell through to counting non-blank lines - so "only when something is wrong" quietly became
   "every run" (reports.rule_fires, 06447455).

   `never` is not offered on the Timeline unless the report has somewhere else to go: a report that
   reaches nobody at all is not a setting, it is a report that does nothing. */
// the one judge setting, app-wide: its card on Settings › Configuration › Which AI does what
const JUDGE_HASH = `settings=config&group=${encodeURIComponent("Which AI does what")}&key=judge_ai`;
const WHERE_RUNS_GO = "Settings › Which AI does what › Where reports go";
// Who decides where a run goes, in words the card can say. `judge` is the Where-runs-go slot as
// /api/ai/defaults reports it; blank there means the brain that writes this report (reports.judge_for).
function judgeWords(judge, cfg, brains) {
  const brainLabel = (value) => (brains || []).find((b) => b.value === value)?.label;
  if (judge?.kind === "decision") return [judge.display || "the decision model",
    `It reads what came back and answers yes or no to each line above — nothing else is asked of it, which is why a model that only decides can do this job. Chosen for every report under ${WHERE_RUNS_GO}. A run it does not answer for reaches you anyway.`];
  if (judge?.value) return [brainLabel(judge.value) || judge.display || "The AI chosen under Where reports go",
    `It reads what came back and answers yes or no to each line above. Chosen for every report under ${WHERE_RUNS_GO}. A run it does not answer for reaches you anyway.`];
  return ["The brain that writes this report",
    `That is ${brainLabel(cfg.ai_brain) || "the AI that sorts your mail"} — the same AI the summary above runs on, picked there. To have one judge for every report, or a model that only decides, pick it under ${WHERE_RUNS_GO}. A run it does not answer for reaches you anyway.`];
}

function RoutingCard({ cfg, setCfg, targets, inboxes, brains, firstDest, sourceId }) {
  const [replay, setReplay] = useState(null);
  const [busy, setBusy] = useState(false);
  const [showPrompt, setShowPrompt] = useState(false);
  // WHICH judge answers is an install-wide setting, and a decision model is not sent a prompt at all
  // - it is sent typed questions. Showing the chat prompt while Jev is the judge would make `see the
  // prompt` a picture of something that is not happening (the owner, 2026-09-17).
  const [judge, setJudge] = useState(null);
  useEffect(() => {
    api.get("/api/ai/defaults")
      .then(({ data }) => setJudge((data.slots || []).find((s) => s.key === "judge_ai") || null))
      .catch(() => {});
  }, []);
  const view = fullRoute(cfg);
  // THE BOX SHOWS THE SENTENCE AS TYPED - trimming it here made every space a trailing space, gone
  // before it was drawn (the owner, 2026-09-17: "can't type space here"). It is trimmed where it is read.
  const shownAs = (line) => { const r = view[line] || {}; return [ROUTE_HOW.includes(r.how) ? r.how : LINE_DEFAULT[line], r.when || "", r]; };
  // TRIAGE RIDES ON A CONDITIONAL REPORTS LINE (the owner, 2026-10-16: "the steps that make the work rail conditional should also
  // have option" to go to triage): on, it is the SAME condition, and it follows the Reports line as that changes. A triage line the
  // owner set apart by hand (its own condition, or an Advisor's every idea) is never rewritten from here - only shown and offered back.
  const linked = (r) => r.triage.how !== "never" && sameLine(r.triage, r.timeline);
  const set = (line, patch) => {
    const next = { ...view[line], ...patch };
    const triage = line !== "timeline" || !linked(view) ? view.triage : CONDITIONAL.includes(next.how) ? { ...next } : { how: "never" };
    setCfg({ ...cfg, route: { ...view, [line]: next, triage } });
  };
  const judgeIt = (on) => setCfg({ ...cfg, route: { ...view, triage: on ? { ...view.timeline } : { how: "never" } } });
  const shown = ROUTE_LINES.filter((l) => l !== "send" || cfg.deliver?.to);
  const drawn = shown.filter((l) => l !== "triage");
  const ownTriage = view.triage.how !== "never" && !linked(view);
  const ask = shown.some((l) => shownAs(l)[0] === "ai");
  const blank = (when) => !when.trim();
  const canSilenceTimeline = !!cfg.deliver?.to;
  const runReplay = async () => {
    setBusy(true);
    try {
      setReplay((await api.post(`/api/reports/${sourceId}/replay`, { ...cfg, route: view })).data);
    } catch (e) { setReplay({ error: e?.response?.data?.detail || "the last runs could not be replayed" }); }
    setBusy(false);
  };
  return (
    <Box sx={{ mt: 2, ...card, p: 1.5, maxWidth: 720, bgcolor: "var(--tq-panel, #fffdf7)", borderColor: "var(--tq-border, #d8cfbe)" }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mb: 0.25 }}>
        <AutoAwesomeIcon sx={{ fontSize: 15, color: "var(--tq-link, #55697a)" }} />
        <Typography variant="caption" sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, flex: 1 }}>One prompt that routes each run</Typography>
      </Box>
      {drawn.map((line) => {
        const [how, when, r] = shownAs(line);
        const [label, hint] = LINE_SAYS[line];
        return (
          <Box key={line} sx={{ mt: 1, pt: 1, borderTop: `1px solid ${BORDER}` }}>
            <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
              <Box sx={{ flex: 1, minWidth: 180 }}>
                <Typography variant="body2" sx={{ fontWeight: 600 }}>{label}</Typography>
                <Typography variant="caption" sx={{ color: FAINT }}>{hint}</Typography>
              </Box>
              <Select size="small" value={how} sx={{ bgcolor: "var(--tq-panel, #fff)", fontSize: 12.5, minWidth: 150 }}
                onChange={(e) => set(line, { how: e.target.value, ...(e.target.value === "rule" && !r.rule ? { rule: "something_came_back" } : {}) })}>
                <MenuItem value="always" sx={{ fontSize: 12 }}>every run</MenuItem>
                <MenuItem value="ai" sx={{ fontSize: 12 }}>ask the AI</MenuItem>
                <MenuItem value="rule" sx={{ fontSize: 12 }}>when a rule trips</MenuItem>
                <MenuItem value="never" sx={{ fontSize: 12 }} disabled={line === "timeline" && !canSilenceTimeline}>
                  {line === "timeline" && !canSilenceTimeline ? "never — needs a destination under “Send it somewhere”" : "never"}</MenuItem>
              </Select>
            </Box>
            {how === "ai" && (
              <TextField fullWidth multiline minRows={1} size="small" sx={{ bgcolor: "var(--tq-panel, #fff)", mt: 0.8, "& .MuiInputBase-root": { fontSize: 13 } }}
                placeholder={line === "alert" ? "a job has not run in over two hours"
                    : line === "triage" ? "something failed that someone has to fix"
                    : "anything happened that is worth my knowing about"}
                value={when} onChange={(e) => set(line, { when: e.target.value })} />
            )}
            {how === "rule" && (
              <Box sx={{ display: "flex", gap: 1, mt: 0.8, flexWrap: "wrap", alignItems: "center" }}>
                <Select size="small" value={r.rule || "something_came_back"} sx={{ bgcolor: "var(--tq-panel, #fff)", fontSize: 12.5, minWidth: 200 }}
                  onChange={(e) => set(line, { rule: e.target.value })}>
                  {RULES.map((o) => <MenuItem key={o.v} value={o.v} sx={{ fontSize: 12 }}>{o.label}</MenuItem>)}
                </Select>
                {RULES.find((o) => o.v === r.rule)?.count && (
                  <TextField size="small" type="number" sx={{ bgcolor: "var(--tq-panel, #fff)", width: 120 }} label="how many"
                    value={r.count ?? ""} onChange={(e) => set(line, { count: e.target.value === "" ? "" : Number(e.target.value) })} />
                )}
                {RULES.find((o) => o.v === r.rule)?.text && (
                  <TextField size="small" sx={{ bgcolor: "var(--tq-panel, #fff)", flex: 1, minWidth: 160 }} label="the words"
                    value={r.text || ""} onChange={(e) => set(line, { text: e.target.value })} />
                )}
              </Box>
            )}
            {how === "ai" && blank(when) && (
              <Typography variant="caption" sx={{ color: "var(--tq-warning, #8c6d3b)", display: "block", mt: 0.5 }}>
                Say what to look for — until you do, this line happens on every run.
              </Typography>
            )}
            {line === "timeline" && how === "never" && (
              <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.5 }}>
                This report is for whoever it is sent to, not for you. Turning “Send it somewhere” off puts it back under Reports on your work rail.
              </Typography>
            )}
            {line === "timeline" && CONDITIONAL.includes(how) && !ownTriage && (
              <Box sx={{ mt: 0.8, pl: 1, borderLeft: `2px solid ${BORDER}` }}>
                <Box component="label" sx={{ display: "flex", alignItems: "center", gap: 0.5, cursor: "pointer" }}>
                  <Switch size="small" checked={view.triage.how !== "never"} onChange={(e) => judgeIt(e.target.checked)} />
                  <Typography variant="body2" sx={{ fontSize: 12.5, fontWeight: 600 }}>{LINE_SAYS.triage[0]}</Typography>
                </Box>
                <Typography variant="caption" sx={{ color: FAINT, display: "block" }}>{LINE_SAYS.triage[1]}</Typography>
                {/* the brief triage reads a run it is sent against (reports.work_brief) - only worth asking for once a run can get there */}
                {view.triage.how !== "never" && (
                  <TextField fullWidth multiline minRows={1} size="small" sx={{ bgcolor: "var(--tq-panel, #fff)", mt: 0.8, "& .MuiInputBase-root": { fontSize: 13 } }}
                    label="Make it a task when… (blank = your triage rules alone)"
                    placeholder="any error at all, or a job that did not run when it should have"
                    value={cfg.watch_for || ""} onChange={(e) => setCfg({ ...cfg, watch_for: e.target.value })} />
                )}
              </Box>
            )}
            {line === "timeline" && ownTriage && (
              <Box sx={{ mt: 0.8, pl: 1, borderLeft: `2px solid ${BORDER}`, display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
                <Typography variant="caption" sx={{ color: FAINT, flex: 1, minWidth: 200 }}>
                  Triage judges it on its own condition: {cfg.type === "assistant" && view.triage.how === "always" ? "every idea it says" : lineWords(view.triage)}
                </Typography>
                {CONDITIONAL.includes(how) && <Button size="small" onClick={() => judgeIt(true)} sx={{ fontSize: 12, color: INK }}>use this condition</Button>}
                <Button size="small" onClick={() => judgeIt(false)} sx={{ fontSize: 12, color: INK }}>stop</Button>
              </Box>
            )}
            {line === "alert" && how !== "never" && (
              <Box sx={{ display: "flex", gap: 1, mt: 0.8, flexWrap: "wrap" }}>
                <Destination dest={cfg.alert?.to ? cfg.alert : { ...firstDest() }} targets={targets} inboxes={inboxes}
                  onChange={(d) => setCfg({ ...cfg, alert: { ...(cfg.alert || {}), ...firstDest(), ...d } })} />
                <TextField size="small" sx={{ bgcolor: "var(--tq-panel, #fff)", flex: 1, minWidth: 180 }} label="what to say (optional)"
                  value={cfg.alert?.note || ""} onChange={(e) => setCfg({ ...cfg, alert: { ...(cfg.alert || {}), note: e.target.value } })} />
              </Box>
            )}
          </Box>
        );
      })}
      {/* WHO JUDGES IS SAID HERE, NOT PICKED. There is ONE judge setting, for every report (Settings ›
          Which AI does what › Where reports go), and blank there means the brain that writes this report - the
          picker above the summary prompt. A second brain picker used to sit here: it wrote the very same
          field as that one, and read as a per-report judge that the setting then quietly overrode (the
          owner, 2026-09-17: "here i choose what model judges what goes on rail?? ... but then in setting
          config we have another setting?"). */}
      {ask ? (
        <Box sx={{ mt: 1.2, pt: 1.2, borderTop: `1px solid ${BORDER}` }}>
          <Box sx={{ display: "flex", gap: 1, alignItems: "center", flexWrap: "wrap" }}>
            <Typography variant="body2" sx={{ fontSize: 12.5 }}>
              <b>{judgeWords(judge, cfg, brains)[0]}</b> decides where each run goes
            </Typography>
            <Button size="small" onClick={() => { openAppLink(JUDGE_HASH); }} sx={{ fontSize: 12, color: INK }}>
              {judge?.value ? "change the judge" : "pick one judge for every report"}</Button>
            <Button size="small" onClick={() => setShowPrompt(!showPrompt)} sx={{ fontSize: 12, color: INK }}>
              {showPrompt ? "hide the prompt ⌃" : "see the prompt ⌄"}</Button>
            <Box sx={{ flex: 1 }} />
            {!!sourceId && (
              <Button size="small" disableElevation variant="outlined" disabled={busy} onClick={runReplay}
                sx={{ fontSize: 12, color: INK, borderColor: BORDER }}>
                {busy ? "reading the last runs…" : "try it on the last 5 runs"}</Button>
            )}
          </Box>
          <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.8 }}>
            {judgeWords(judge, cfg, brains)[1]}
          </Typography>
          {showPrompt && (
            <Box component="pre" sx={{ mt: 0.8, p: 1, bgcolor: "var(--tq-panel, #fff)", border: `1px solid ${BORDER}`, borderRadius: 1,
              fontSize: 11.5, whiteSpace: "pre-wrap", color: INK, maxHeight: 260, overflow: "auto" }}>
              {(judge?.kind === "decision" ? judgeQuestions(cfg, shown) : judgePrompt(cfg, shown))
                || "nothing is asked — every line is set to every run or never"}
            </Box>
          )}
        </Box>
      ) : (
        <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 1.2, pt: 1.2, borderTop: `1px solid ${BORDER}` }}>
          No AI is asked — this report routes itself, and a run costs nothing but the query.
        </Typography>
      )}
      {replay && (
        <Box sx={{ mt: 1.2, pt: 1.2, borderTop: `1px solid ${BORDER}` }}>
          <Typography variant="overline" sx={{ color: ACCENT2, fontSize: 11.5, display: "block" }}>
            On the last runs this would have
          </Typography>
          {replay.error ? <Typography variant="caption" sx={{ color: "var(--tq-danger, #8c3b3b)" }}>{replay.error}</Typography>
            : !replay.data?.length ? <Typography variant="caption" sx={{ color: FAINT }}>This report has not run yet — there is nothing to replay.</Typography>
              : replay.data.map((r) => {
                const went = ROUTE_LINES.filter((l) => r[l] && (l !== "send" || cfg.deliver?.to)).map((l) => LINE_CHIP[l]);
                return (
                  <Box key={r.runId} sx={{ display: "flex", gap: 1, mt: 0.4, alignItems: "baseline", flexWrap: "wrap" }}>
                    <Typography variant="caption" sx={{ color: FAINT, minWidth: 108, fontVariantNumeric: "tabular-nums" }}>{String(r.at || "").slice(5, 16)}</Typography>
                    <Typography variant="caption" sx={{ color: went.length ? INK : FAINT, fontWeight: went.length ? 600 : 400, minWidth: 148 }}>
                      {went.length ? `● ${went.join(" · ")}` : "— quiet, nowhere at all"}
                    </Typography>
                    <Typography variant="caption" sx={{ color: FAINT, flex: 1, minWidth: 160 }}>{r.why}</Typography>
                  </Box>
                );
              })}
        </Box>
      )}
    </Box>
  );
}

function ReportWizard({ sourceId, sources, types, connectors, reload, onBack, onSaved, draft, workflow = false,
  note = null, lastRun = null, carry = null, onCarried, onRun = null, running = false, onSwitch = null, said = null, routeAsk = null, onRouteTaken }) {
  const cur = sources.find((s) => s.SourceId === sourceId);
  // a composed draft is a STARTING POINT, not a saved report: it lands in the same boxes the
  // owner would have filled in, and nothing exists until they preview it and press save
  // ...and a new one with no type of its own starts on the first source that is connected, not on SQL Server regardless
  const live = !cur && !draft?.type ? firstConnected(TYPE_GROUPS.flatMap(([, ts]) => ts).filter((t) => types.some((x) => x.type === t
    && x.status === "builtin" && !WORKFLOW_TYPES.has(t))), connectors, CARD_OF) : null;
  const saved = cur ? { ...BLANK, ...parse(cur.ConfigJson) } : { ...BLANK, ...(live ? { type: live } : {}), ...(draft || {}) };
  const [cfg, setCfg] = useState(saved);
  // WHEN IT RUNS, as the workflow editor holds it: the picker's shape, written back into the config as the one key the scheduler reads
  const [sched, setSchedState] = useState(() => scheduleOf(saved));
  const setSched = (f) => {
    const next = typeof f === "function" ? f(sched) : f;
    setSchedState(next);
    setCfg((c) => ({ ...withSchedule(c, next), on_startup: next.mode === "manual" ? c.on_startup : false }));
  };
  const [srcs, setSrcs] = useState(toSources(saved));   // the funnel's inputs, in order
  // ...each one that writes to a system, as saved, with "Approve this write" on its card (flow.report_steps: source<n>, the typed ones by place)
  const [writes, reloadWrites] = useWrites(cur?.SourceId, cur?.ConfigJson);
  const savedSrcs = cur ? toSources(saved).filter((x) => x.type) : [];
  const approveOn = (i) => {
    const n = srcs.slice(0, i + 1).filter((x) => x.type).length, w = srcs[i]?.type && writes[`source${n}`];
    return w ? <ApproveWrite sid={cur.SourceId} w={w} onChanged={reloadWrites} changed={!sameStep(toShape(srcs[i]), toShape(savedSrcs[n - 1] || {}))} /> : null;
  };
  // the Assistant's OWN data sources: a system it checks without a saved report standing behind it
  // ...and Taskuary's own cards sit in that same list (type "taskuary"). A report saved before
  // they did - with the block dict, the first page's own key, or nothing - opens with the cards
  // its choice amounts to (assistantBlocks.cardsOf), and saves them in the list from then on.
  const [watchSrcs, setWatchSrcs] = useState(() => {
    const ws = Array.isArray(saved.watch_sources) ? saved.watch_sources : [];
    const own = saved.type === "assistant" && !ws.some((s) => s?.type === "taskuary") ? cardsOf(saved) : [];
    return [...own, ...ws];
  });
  const [drag, setDrag] = useState(null);
  const [step, setStep] = useState(carry?.step ?? 0);
  // WHO GETS IT, ASKED IN THE CHAT (the owner, 2026-11-02): the address lands in its line's "to — who gets it" box, and the line goes as
  // asked - unsaved, on the Pipeline step that holds both, so Save is the owner's (a send is never set up from the chat)
  useEffect(() => {
    if (!routeAsk || !cur) return;
    const k = routeAsk.line === "alert" ? "alert" : "deliver";
    setCfg((c) => ({ ...c, [k]: { ...(c[k] || {}), channel: "email", to: routeAsk.to },
      ...(routeAsk.how ? { route: { ...(c.route || {}), [routeAsk.line]: { how: routeAsk.how } } } : {}) }));
    onRouteTaken?.();
  }, [routeAsk, cur?.SourceId]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (carry) onCarried?.(); }, []);   // read once, at mount: the carry is spent
  const [test, setTest] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState("");
  const [brains, setBrains] = useState([]);   // which AI writes THIS summary - same roster as triage
  useEffect(() => { api.get("/api/brains").then(({ data }) => setBrains(data.data || [])).catch(() => {}); }, []);
  // WHAT IT READS OF TASKUARY, priced. One GET renders every chosen block, so it is debounced as
  // well as cached server-side: a held arrow key must not run sixteen counts per keystroke.
  const [blockRows, setBlockRows] = useState(null);
  // Taskuary's own cards, the report's sources like any other (assistantBlocks.cardsOf: a report
  // saved with the block dict, or with nothing, is shown as the cards it amounts to)
  const cards = watchSrcs.filter((s) => s?.type === "taskuary" && (s.card || "").trim()).map(toShape);
  const cardsKey = JSON.stringify(cards);
  useEffect(() => {
    if (!(cfg.type === "assistant" || (srcs.length === 1 && srcs[0].type === "assistant"))) return undefined;
    const t = setTimeout(() => {
      api.get("/api/assistant/blocks", { params: { ...(cur ? { source_id: cur.SourceId } : {}), taskuary: cardsKey } })
        .then(({ data }) => setBlockRows(data)).catch(() => setBlockRows(null));
    }, 300);
    return () => clearTimeout(t);
  }, [cardsKey, cur, cfg.type, srcs]);
  // ...and the prompt's "insert a source" menu: a token the server reads (reports.substitute)
  const promptRef = useRef(null);
  const [insertAt, setInsertAt] = useState(null);
  // the source strip scrolls sideways; the arrows appear only when there is somewhere to scroll
  // (a scrollbar alone was invisible on the owner's screen, 2026-09-20)
  const stripRef = useRef(null);
  const [stripOverflows, setStripOverflows] = useState(false);
  useEffect(() => {
    const el = stripRef.current;
    if (!el) return undefined;
    const check = () => setStripOverflows(el.scrollWidth > el.clientWidth + 2);
    check();
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(check) : null;
    ro?.observe(el);
    return () => ro?.disconnect();
  }, [watchSrcs.length, cfg.type]);
  const insertToken = (key) => {
    const el = promptRef.current, cur_ = cfg.ai_prompt || "", tok = tokenOf(key);
    const at = el && typeof el.selectionStart === "number" ? el.selectionStart : cur_.length;
    const sep = at > 0 && !/\s$/.test(cur_.slice(0, at)) ? " " : "";
    setCfg({ ...cfg, ai_prompt: cur_.slice(0, at) + sep + tok + cur_.slice(at) });
    setInsertAt(null);
  };
  // where it may be SENT: only live channels, only destinations Taskuary knows (see Destination)
  const [targets, setTargets] = useState([]);
  const [inboxes, setInboxes] = useState({});
  useEffect(() => { api.get("/api/send-targets").then(({ data }) => { setTargets(data.data || []); setInboxes(data.inboxes || {}); }).catch(() => {}); }, []);
  // switching one of these blocks on should leave a config that works: the first live channel,
  // addressed to your own notify chat - not an empty box beside a channel you never connected
  // YOURS by default, not whatever chat spoke most recently. send_targets marks the chat Taskuary
  // talks to you in (`mine`), and sorts it first; taking targets[0].to[0] blindly is how an alert on
  // report #140 addressed itself to the WhatsApp group the report READS, and posted there every run
  // once the alert started firing (the owner, 2026-09-17: "default should be the assistant channel").
  const firstDest = () => {
    const ch = targets.find((t) => t.to?.some((x) => x.mine)) || targets[0];
    const to = ch?.to?.find((x) => x.mine) || ch?.to?.[0];
    return { channel: ch?.channel || "email", to: to?.to || "" };
  };
  const mssqlConn = connectors.find((c) => c.Type === "mssql");
  const mssqlOk = mssqlConn?.LastSyncAt && !mssqlConn?.LastError;
  const winrmConn = connectors.find((c) => c.Type === "winrm");
  const winrmOk = winrmConn?.LastSyncAt && !winrmConn?.LastError;
  // any AI that answers - a CLI, ChatGPT, an OpenAI-compatible card - not three vendors' keys: the server's one answer (capabilities.js)
  const aiActive = useCapabilities().ai !== false;

  const bodyCfg = () => {
    const c = { ...cfg };
    // An agent is not a workflow by virtue of being an agent. The workflow door is the explicit
    // write grant; the report door removes it and therefore always runs read-only.
    if (c.type === "agent") {
      if (workflow) c.access = "write";
      else delete c.access;
    }
    // an empty recipient means it was switched on and never filled in - saving that would make
    // a report that tries to send to nobody on every run
    if (c.deliver && !String(c.deliver.to || "").trim()) delete c.deliver;
    // same for the alert: switched on with nowhere to send is a rule that can only fail at 3am
    if (c.alert && !String(c.alert.to || "").trim()) delete c.alert;
    if (c.alert?.count != null && c.alert.count !== "") c.alert = { ...c.alert, count: Number(c.alert.count) };
    if (c.deliver?.count != null && c.deliver.count !== "") c.deliver = { ...c.deliver, count: Number(c.deliver.count) };
    for (const k of SOURCE_KEYS) delete c[k];            // sources live in sources[] now
    for (const k of Object.keys(c)) if (c[k] === "" || c[k] == null) delete c[k];
    if (c.every_minutes) c.every_minutes = Number(c.every_minutes);
    const list = srcs.map(toShape).filter((x) => x.type);
    // the Assistant's own sources ride alongside, never in sources[] - that array IS the report's
    // pipeline, and the Assistant's pipeline is itself; these are systems it reads before it thinks
    const watch = watchSrcs.map(toShape).filter((x) => x.type);
    if (watch.length) c.watch_sources = watch; else delete c.watch_sources;
    // Taskuary's cards are saved as the whole truth (even none), and the block dict they replaced
    // goes - two records of one choice is how a page and a run come to disagree
    if (c.type === "assistant" || list.some((x) => x.type === "assistant")) {
      // the cards ride in watch_sources; "none at all" is still a choice, and the empty key says so
      if (watch.some((x) => x.type === "taskuary")) delete c.taskuary_sources; else c.taskuary_sources = [];
      delete c.blocks;
    }
    // a single source still writes the flat shape too, so a config saved here stays
    // readable by anything (and by an older Taskuary) that expects one source
    return list.length === 1 ? { ...c, ...list[0] } : { ...c, sources: list };
  };
  const runTest = async () => {
    setBusy("test"); setTest(null);
    try {
      const c = bodyCfg();
      if (c.type === "mssql") {
        const { data } = await api.post("/api/mssql/test", c);
        setTest(data.ok ? { ok: true, detail: `connected · ${data.version} · db ${data.database}` } : { ok: false, detail: data.error });
      } else if (c.type === "mcp") {
        const { data } = await api.post("/api/mcp/tools", c);
        setTest(data.ok ? { ok: true, detail: `server ok · tools: ${(data.data || []).map((t) => t.name).join(", ") || "(none)"}` } : { ok: false, detail: data.error });
      } else {
        const { data } = await api.post("/api/reports/preview", { ...c, ai_prompt: undefined });
        setTest(data.ok ? { ok: true, detail: data.headline } : { ok: false, detail: data.error });
      }
    } catch (e) { setTest({ ok: false, detail: e?.response?.data?.detail || "test call failed" }); }
    setBusy("");
  };
  const runPreview = async () => {
    setBusy("preview"); setPreview(null);
    try { setPreview((await api.post("/api/reports/preview", bodyCfg())).data); }
    catch (e) { setPreview({ ok: false, error: e?.response?.data?.detail || "preview failed" }); }
    setBusy("");
  };
  /* "Save report is not working" - it was refusing, correctly, and saying so into a state that
     is only rendered on step TWO. The button is on step three. So an empty title produced a
     click that did nothing, explained nothing, and never reached the server. Three things wrong
     at once: the message had nowhere to appear, the button did not know it could not work, and a
     POST that failed for any other reason threw into a void with no catch anywhere. */
  const [saveErr, setSaveErr] = useState("");
  const [savedMsg, setSavedMsg] = useState(carry?.msg || "");
  // REMOVE IS AT ONCE (the owner, 2026-10-21): the list it lands back on says "Removed <it> - Undo", and Recently deleted keeps it
  const [removeErr, setRemoveErr] = useState("");
  const remove = async () => {
    setRemoveErr("");
    try { await removeNow(() => api.delete(`/api/sources/${cur.SourceId}`), workflow ? "workflow" : "report", cfg.title || cur?.Address); await reload(); onBack(); }
    catch (e) { setRemoveErr(e?.response?.data?.detail || e?.message || "It could not be removed."); }
  };
  const save = async () => {
    setSaveErr(""); setSavedMsg("");
    const c = bodyCfg();
    if (!c.title) { setSaveErr(`Give the ${workflow ? "workflow" : "report"} a title first — it is the headline each run shows (step 1).`); return false; }
    // saving an edit is not switching it back on: a report the owner turned off stays off
    const active = cur ? !!cur.Active : true;
    const body = { Channel: "report", Address: c.title, ConfigJson: JSON.stringify(c), Active: active };
    if (cur) body.SourceId = cur.SourceId;
    try {
      const { data } = await api.post("/api/sources", body);
      await reload();
      const msg = !active ? "saved — it is switched off, so it does not run on its schedule until you turn it back on in the list"
        : (c.every_minutes || c.daily_at || c.cron || c.on_startup) ? "saved — enabled and scheduled"
          : "saved — it has no schedule, so it runs only when you press Run now";
      setSavedMsg(msg);
      onSaved?.(data.sourceId, cur ? null : { step, msg });
      return true;
    } catch (e) {
      setSaveErr(e?.response?.data?.detail || e?.message || "the server refused to save it");
      return false;
    }
  };

  const typeOptions = types.filter((t) => t.status === "builtin"
    && (workflow ? t.type === "agent" : !WORKFLOW_TYPES.has(t.type)));
  const isAssistant = cfg.type === "assistant" || (srcs.length === 1 && srcs[0].type === "assistant");
  const watchChoices = sources.filter((s) => s.SourceId !== cur?.SourceId
      && parse(s.ConfigJson).type !== "assistant" && !isWorkflowSource(s))
    .map((s) => { const c = parse(s.ConfigJson); return { id: s.SourceId, title: c.title || s.Address,
      type: (c.sources || []).length > 1 ? `${c.sources.length} sources` : (TYPE_LABELS[c.type] || c.type || "report"), active: !!s.Active }; });
  const watchedIds = (Array.isArray(cfg.watch_source_ids) ? cfg.watch_source_ids : []).map(Number);
  return (
    <Box sx={{ maxWidth: 980, mx: "auto" }}>
      <Box sx={{ display: "flex", alignItems: "flex-start", gap: 1 }}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Crumb section={workflow ? "Routines" : "Reports"} onBack={onBack}
            title={cur ? (parse(cur.ConfigJson).title || `Edit ${workflow ? "workflow" : "report"}`) : `New ${workflow ? "AI agent workflow" : "report"}`} />
        </Box>
        {/* ITS ROW'S RUN NOW AND SWITCH, HERE TOO (the owner, 2026-11-02), as a routine's header has them: the shelf's own handlers, named so
            the Assistant's view finds them - "run it" and "pause it" over an open builder press these */}
        {cur && onSwitch && <Box sx={{ display: "flex", alignItems: "center", mt: 0.25, flexShrink: 0 }}>
          <Switch size="small" checked={!!cur.Active} onChange={() => onSwitch(cur)}
            inputProps={{ "aria-label": `${parse(cur.ConfigJson).title || cur.Address} on its clock` }} />
          <Typography variant="caption" sx={{ color: DIM }}>{cur.Active ? "on" : "off"}</Typography>
        </Box>}
        {cur && onRun && <Button size="small" variant="outlined" disabled={running} onClick={onRun} sx={{ mt: 0.25, flexShrink: 0 }}
          startIcon={running ? <CircularProgress size={12} /> : <PlayArrowIcon sx={{ fontSize: 16 }} />}>{running ? "Running…" : "Run now"}</Button>}
        {cur && <Button size="small" color="error" startIcon={<DeleteOutlineIcon sx={{ fontSize: 15 }} />}
          onClick={remove} sx={{ mt: 0.25, flexShrink: 0 }}>
          Remove {workflow ? "routine" : "report"}
        </Button>}
      </Box>
      {/* SET UP WITH AI, ON THE NEW REPORT'S OWN PAGE (taskuary/build.py): the Assistant drafts, checks and saves it here */}
      {!cur && !draft && <SetupWithAi kind={workflow ? "workflow" : "report"} sx={{ mb: 2 }} />}
      {/* ...and what they answered, here: the shelf's line is off screen while the builder is open */}
      {cur && said?.sid === cur.SourceId && <Typography variant="body2" sx={{ mb: 1.5, fontWeight: 600, color: said.ok ? "var(--tq-success, #47654a)" : "var(--tq-danger, #6b2733)" }}>{said.ok ? "✓" : "✗"} {said.detail}</Typography>}
      {removeErr && <Alert severity="error" sx={{ mb: 1.5, fontSize: 12.5 }}>{removeErr}</Alert>}
      {/* the bell's "Open the report" lands here: the failure it rang for is the first thing on the page */}
      {cur && lastRun?.failed && (
        <Alert severity="error" sx={{ mb: 1.5, fontSize: 12.5 }}>
          Its last run failed{lastRun.error ? `: ${String(lastRun.error).slice(0, 400)}` : "."} Fix it below and Preview it in step 2 —
          that runs it without filing anything. The next run that works clears the bell.
          <LastRun r={lastRun} sid={cur.SourceId} flush />
        </Alert>
      )}
      {note && <Alert severity={note.severity} sx={{ mb: 1.5, fontSize: 12.5 }}>{note.text}</Alert>}
      <Stepper nonLinear activeStep={step} orientation="vertical" sx={{ "& .MuiStepLabel-label": { fontSize: 13.5, fontWeight: 600 } }}>
        <Step completed={!!String(cfg.title || "").trim() && srcs.some((x) => x.type)}>
          <StepButton onClick={() => setStep(0)}>Pipeline</StepButton>
          <StepContent>
            <Typography variant="body2" sx={{ color: DIM, mt: 0.5, mb: 1.5 }}>
              {workflow
                ? "Give the AI agent a saved skill or a plain-English job that writes data. It runs with write access on this routine's schedule and puts its result on your work rail."
                : isAssistant
                ? "Point it at the systems it should read on every check — write the query here, or reuse a data view you already saved. This report reads only those sources; the general Advisor and Morning digest are separate."
                : "Sources at the top feed one prompt at the bottom. Add as many as you want — the same connection twice with different queries is fine, and every source's rows reach the summary together."}
            </Typography>
            <TextField required label="title — the headline each run shows" value={cfg.title || ""} sx={{ bgcolor: "var(--tq-panel, #fff)", maxWidth: 720, mb: 2 }}
              fullWidth onChange={(e) => setCfg({ ...cfg, title: e.target.value })} />

            {isAssistant && (
              <Box sx={{ ...card, p: 1.5, mb: 1.5, maxWidth: 720, bgcolor: PANEL2 }}>
                <Typography sx={{ color: INK, fontWeight: 600, fontSize: 13, mb: 0.4 }}>What it reads</Typography>
                <Typography variant="caption" sx={{ color: DIM, display: "block", mb: 1 }}>
                  Taskuary's own tables (the Taskuary cards) and anything a report can read — Intacct queries, databases, REST or MCP tools, cloud systems, files, agent skills. Every card has a Test that shows its data; the prompt can place a card where it talks about it (Insert source, under the prompt). This check reads only the sources below.
                </Typography>
                {/* "I don't know what fields off hand Intacct has set up" - so this step cannot be a
                    form. Describe what the Advisor should keep an eye on and the composer adds
                    the cards for it: only systems that are actually connected, field names read off
                    the real schema, and a question back rather than a guessed filter. */}
                <SourceComposer hint="Describe what the Advisor should keep an eye on"
                  placeholder={"AP bills from Intacct due in the next 30 days, and the cash balance by entity."
                    + NL + "Anything unpaid over 10k, this week's failed sign-ins, and yesterday's census by site."}
                  onSources={(list, prompt) => {
                    setWatchSrcs((cur) => [...cur, ...list]);
                    // its own prompt is the owner's to write; a composed one only fills a blank
                    if (prompt) setCfg((c) => (c.ai_prompt ? c : { ...c, ai_prompt: prompt }));
                  }} />
                {/* "we don't have to choose a pre-existing report to ask the Assistant about other
                    data" - right, and the picker below made that a lie. A source card here IS a
                    source: the same types, the same Test button, owned by this check alone. */}
                {/* left to right, like the funnel below: the sources sit in one row and all of them
                    draw down into the one prompt. The panel is narrower than the funnel, so the row
                    scrolls sideways rather than folding into a column (the owner, 2026-09-20). */}
                {stripOverflows && (
                  <Box sx={{ display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 0.25, mb: 0.25 }}>
                    <Typography variant="caption" sx={{ color: FAINT, mr: 0.5 }}>{watchSrcs.length} sources, left to right</Typography>
                    <IconButton size="small" aria-label="scroll the sources left" sx={{ p: 0.3 }}
                      onClick={() => stripRef.current?.scrollBy({ left: -372, behavior: "smooth" })}><ChevronLeftIcon sx={{ fontSize: 18 }} /></IconButton>
                    <IconButton size="small" aria-label="scroll the sources right" sx={{ p: 0.3 }}
                      onClick={() => stripRef.current?.scrollBy({ left: 372, behavior: "smooth" })}><ChevronRightIcon sx={{ fontSize: 18 }} /></IconButton>
                  </Box>
                )}
                <Box ref={stripRef} sx={{ display: "flex", gap: 1.5, flexWrap: "nowrap", overflowX: "auto", alignItems: "stretch", mb: 1.25, pb: 0.75,
                  "& > *": { flex: "0 0 auto" } }}>
                  {watchSrcs.map((src, i) => (
                    <SourceCard key={i} src={src} index={i} count={watchSrcs.length} removable
                      typeOptions={typeOptions.filter((t) => t.type !== "assistant")} connectors={connectors}
                      onChange={(patch) => setWatchSrcs((cur) => cur.map((x, k) => (k === i ? { ...x, ...patch } : x)))}
                      onRetype={(t) => setWatchSrcs((cur) => cur.map((x, k) => (k === i ? { type: t, label: x.label } : x)))}
                      onFill={(one) => setWatchSrcs((cur) => cur.map((x, k) => (k === i ? { ...one, label: one.label || x.label } : x)))}
                      onCopy={() => setWatchSrcs((cur) => [...cur.slice(0, i + 1), { ...src, label: `${src.label || src.type} copy` }, ...cur.slice(i + 1)])}
                      onRemove={() => setWatchSrcs((cur) => cur.filter((_, k) => k !== i))} />
                  ))}
                  <Box onClick={() => setWatchSrcs((cur) => [...cur, { type: "mssql" }])}
                    sx={{ ...card, width: { xs: 280, sm: 354 }, minHeight: 108, display: "flex", flexDirection: "column", alignItems: "center",
                      justifyContent: "center", gap: 0.5, cursor: "pointer", borderStyle: "dashed", bgcolor: "var(--tq-panel, #fff)",
                      color: DIM, "&:hover": { borderColor: "var(--tq-border, #d8cfbe)", color: "var(--tq-link, #55697a)" } }}>
                    <AddIcon sx={{ fontSize: 20 }} />
                    <Typography variant="body2" sx={{ fontWeight: 600 }}>add a data source</Typography>
                    <Typography variant="caption" sx={{ color: FAINT }}>no saved report needed</Typography>
                  </Box>
                </Box>
                {/* what the Taskuary cards in the list cost, priced by the server from the same choice the run reads */}
                {!!cards.length && blockRows && (
                  <Box sx={{ mb: 1.25, mt: -0.5 }}>
                    <Typography sx={{ ...mono, fontSize: 11, color: DIM }}>
                      Taskuary cards: {costLine(blockRows.total_tokens, blockRows.runs_per_day, blockRows.cost)}
                    </Typography>
                    {!!blockRows.unpriced?.length && (
                      <Typography sx={{ ...mono, fontSize: 10.5, color: FAINT, mt: 0.3 }}>
                        not in that total: {blockRows.unpriced.map((u) => u.label.toLowerCase()).join(", ")} — read live when the check runs
                      </Typography>
                    )}
                  </Box>
                )}
                <Typography variant="caption" sx={{ color: INK, fontWeight: 600, display: "block", mb: 0.5 }}>
                  …and pull these saved data views too (optional)
                </Typography>
                <Autocomplete multiple options={watchChoices} value={watchChoices.filter((o) => watchedIds.includes(o.id))}
                  getOptionLabel={(o) => o.title || ""} isOptionEqualToValue={(o, v) => o.id === v.id}
                  onChange={(_e, values) => setCfg({ ...cfg, watch_source_ids: values.map((o) => o.id) })}
                  renderOption={(props, o) => (
                    <Box component="li" {...props} key={o.id} sx={{ display: "flex", gap: 1 }}>
                      <Typography sx={{ fontSize: 12.5, flex: 1 }}>{o.title}</Typography>
                      <Typography variant="caption" sx={{ color: FAINT }}>{o.type}{o.active ? "" : " · report schedule off"}</Typography>
                    </Box>
                  )}
                  renderInput={(params) => <TextField {...params} size="small" sx={{ bgcolor: "var(--tq-panel, #fff)" }}
                    placeholder={watchChoices.length ? "Choose views…" : "Create another report/data view first"} />} />
                <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.75 }}>
                  A view may stay disabled as a standalone report and still be pulled here. Its query and credentials remain owned by that view and its connector.
                </Typography>
              </Box>
            )}

            {/* ── the funnel: source cards, draggable, converging on the prompt ── */}
            {/* two cards and a gap make exactly the 720 the prompt and the two cards below it are, so
                the column has one right edge instead of three */}
            <Box sx={{ display: "flex", gap: 1.5, flexWrap: "wrap", alignItems: "stretch", maxWidth: 720 }}>
              {srcs.map((src, i) => (
                <SourceCard key={i} src={src} index={i} count={srcs.length} writeEnabled={workflow} ownSwitch={!workflow}
                  typeOptions={typeOptions} connectors={connectors} extra={approveOn(i)}
                  dragging={drag === i}
                  onDragStart={() => setDrag(i)} onDragEnd={() => setDrag(null)}
                  onDropHere={() => { if (drag === null || drag === i) return;
                    setSrcs((cur) => { const n = [...cur]; const [m] = n.splice(drag, 1); n.splice(i, 0, m); return n; }); setDrag(null); }}
                  onChange={(patch) => setSrcs((cur) => cur.map((x, k) => (k === i ? { ...x, ...patch } : x)))}
                  onRetype={(t) => setSrcs((cur) => cur.map((x, k) => (k === i ? { type: t, label: x.label } : x)))}
                  onFill={(one) => setSrcs((cur) => cur.map((x, k) => (k === i ? { ...one, label: one.label || x.label } : x)))}
                  onCopy={() => setSrcs((cur) => [...cur.slice(0, i + 1), { ...src, label: `${src.label || src.type} copy` }, ...cur.slice(i + 1)])}
                  onRemove={() => setSrcs((cur) => cur.filter((_, k) => k !== i))} />
              ))}
              {!isAssistant && <Box onClick={() => setSrcs((cur) => [...cur, { type: "mssql" }])}
                sx={{ ...card, width: { xs: "100%", sm: 354 }, minHeight: 120, display: "flex", flexDirection: "column", alignItems: "center",
                  justifyContent: "center", gap: 0.5, cursor: "pointer", borderStyle: "dashed",
                  color: DIM, "&:hover": { borderColor: "var(--tq-border, #d8cfbe)", color: "var(--tq-link, #55697a)" } }}>
                <AddIcon sx={{ fontSize: 20 }} />
                <Typography variant="body2" sx={{ fontWeight: 600 }}>add a source</Typography>
              </Box>}
            </Box>

            {/* everything above narrows into one prompt */}
            <Box sx={{ display: "flex", justifyContent: "center", py: 0.5 }}>
              <Box sx={{ width: 0, height: 0, borderLeft: "12px solid transparent", borderRight: "12px solid transparent",
                borderTop: `14px solid ${BORDER}` }} />
            </Box>
            <Box sx={{ ...card, p: 1.5, maxWidth: 720, bgcolor: "var(--tq-panel, #fffdf7)", borderColor: "var(--tq-border, #d8cfbe)" }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mb: 0.75 }}>
                <AutoAwesomeIcon sx={{ fontSize: 15, color: "var(--tq-link, #55697a)" }} />
                <Typography variant="caption" sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600 }}>
                  {isAssistant ? "WHAT SHOULD THE ADVISOR SURFACE?" : `ONE PROMPT OVER ALL ${srcs.length > 1 ? `${srcs.length} SOURCES` : "THE ROWS"}`}
                </Typography>
              </Box>
              <TextField fullWidth multiline minRows={3} value={cfg.ai_prompt || ""} sx={{ bgcolor: "var(--tq-panel, #fff)" }} inputRef={promptRef}
                placeholder={isAssistant
                  ? "Tell me only what needs attention now. Across finance and operations, flag unusual totals or changes, thresholds crossed, missing expected activity, failures, and contradictions. Give the number, comparison, and source."
                  : AI_FIELD[3]} onChange={(e) => setCfg({ ...cfg, ai_prompt: e.target.value })} />
              {/* a source named in the prompt gets its rows placed there (reports.substitute); the
                  rest follow underneath as they always have. The menu writes the token, so nobody
                  has to know its spelling. */}
              {(() => {
                const opts = promptSources({ sources: (isAssistant ? watchSrcs : srcs).map(toShape).filter((x) => x.type) });
                return !!opts.length && (
                  <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mt: 0.6, flexWrap: "wrap" }}>
                    <Button size="small" variant="outlined" onClick={(e) => setInsertAt(e.currentTarget)} sx={{ fontSize: 11.5, py: 0.1 }}>Insert source</Button>
                    <Typography variant="caption" sx={{ color: FAINT }}>puts that source's rows where the cursor is — the rest follow the prompt</Typography>
                    <Menu open={!!insertAt} anchorEl={insertAt} onClose={() => setInsertAt(null)}>
                      {opts.map((o) => (
                        <MenuItem key={o.key} sx={{ fontSize: 12.5 }} onClick={() => insertToken(o.key)}>
                          {o.label}<Typography component="span" sx={{ ...mono, fontSize: 10.5, color: FAINT, ml: 1 }}>{tokenOf(o.key)}</Typography>
                        </MenuItem>
                      ))}
                    </Menu>
                  </Box>
                );
              })()}
              {cfg.ai_prompt && (
                <Box sx={{ display: "flex", gap: 1, mt: 1, alignItems: "center", flexWrap: "wrap" }}>
                  <Select size="small" displayEmpty value={cfg.ai_brain || ""} sx={{ bgcolor: "var(--tq-panel, #fff)", fontSize: 12.5, minWidth: 230 }}
                    onChange={(e) => setCfg({ ...cfg, ai_brain: e.target.value })}>
                    <MenuItem value="" sx={{ fontSize: 12 }}>the AI that sorts your mail (default)</MenuItem>
                    {/* only brains that can actually answer: a connector with no key saved is
                        not a choice, it is a trap. A saved pick that lost its key stays
                        visible - disabled - instead of silently vanishing. Labels are worded
                        for THIS context: picking a CLI here runs it for this report only. */}
                    {brains.filter((b) => b.value && b.ready).map((b) => (
                      <MenuItem key={b.value} value={b.value} sx={{ fontSize: 12 }}>{b.label}</MenuItem>
                    ))}
                    {cfg.ai_brain && !brains.some((b) => b.value === cfg.ai_brain && b.ready) && (
                      <MenuItem value={cfg.ai_brain} disabled sx={{ fontSize: 12 }}>
                        {cfg.ai_brain.startsWith("cli:") ? cfg.ai_brain.slice(4)
                          : (brains.find((b) => b.value === cfg.ai_brain) || {}).label || cfg.ai_brain} — not connected
                      </MenuItem>
                    )}
                  </Select>
                  {/* the chosen brain knows its models - a dropdown, free typing for the rest */}
                  <Autocomplete freeSolo size="small" sx={{ width: 230 }}
                    options={(brains.find((b) => b.value === (cfg.ai_brain || "")) || {}).models || []}
                    value={cfg.ai_model || ""}
                    onChange={(_e, v) => setCfg({ ...cfg, ai_model: v || "" })}
                    onInputChange={(_e, v, why) => { if (why === "input") setCfg({ ...cfg, ai_model: v }); }}
                    renderInput={(params) => (
                      <TextField {...params} label="model (optional — the brain's default)" sx={{ bgcolor: "var(--tq-panel, #fff)" }} />
                    )} />
                  <Typography variant="caption" sx={{ color: FAINT }}>
                    {isAssistant ? "which AI performs the proactive cross-system check" : "which AI writes this summary — a heavier model for the weekly review, the cheap tier for pings"}
                  </Typography>
                </Box>
              )}
              {cfg.ai_prompt && !aiActive && !cfg.ai_brain && (
                <Typography variant="body2" sx={{ mt: 0.75, fontWeight: 600, color: "var(--tq-link, #55697a)" }}>
                  ⚠ AI prompt set, but no active AI connector — the raw data will file until you enable one ({placeName("ai")}).
                </Typography>
              )}
              {!cfg.ai_prompt && (
                <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.5 }}>
                  {isAssistant ? "Add a general instruction so it knows what is worth interrupting you about." : "Leave it empty to file the raw rows with no AI pass."}
                </Typography>
              )}
            </Box>

            {/* WHERE IT GOES. A report has always landed on the Timeline and stopped there; this
                is the same run turning around. Off by default: a report that quietly emailed
                somebody the first time you saved it would be the worst kind of surprise. */}
            <Box sx={{ mt: 2, ...card, p: 1.5, maxWidth: 720 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <Typography variant="overline" sx={{ color: ACCENT2, fontSize: 10, flex: 1 }}>
                  SEND IT SOMEWHERE (OPTIONAL)
                </Typography>
                <Switch size="small" checked={!!cfg.deliver}
                  onChange={(e) => setCfg({ ...cfg, deliver: e.target.checked ? { ...firstDest() } : undefined })} />
              </Box>
              {!cfg.deliver ? (
                <Typography variant="caption" sx={{ color: FAINT }}>
                  Off — the report shows under Reports on your work rail and goes nowhere else.
                </Typography>
              ) : (
                <>
                  <Box sx={{ display: "flex", gap: 1, mt: 1, flexWrap: "wrap" }}>
                    <Destination dest={cfg.deliver} targets={targets} inboxes={inboxes}
                      onChange={(d) => setCfg({ ...cfg, deliver: { ...cfg.deliver, ...d } })} />
                    <TextField size="small" sx={{ bgcolor: "var(--tq-panel, #fff)", flex: 1, minWidth: 180 }}
                      label="subject (blank = the report's headline)" value={cfg.deliver.subject || ""}
                      onChange={(e) => setCfg({ ...cfg, deliver: { ...cfg.deliver, subject: e.target.value } })} />
                  </Box>
                  <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.8 }}>
                    Whether a given run actually goes out is one of the lines under “one prompt that routes each run”, below.
                  </Typography>
                  <Box sx={{ display: "flex", gap: 1, mt: 1, alignItems: "center", flexWrap: "wrap" }}>
                    <Select size="small" value={cfg.deliver.gate || "auto"} sx={{ bgcolor: "var(--tq-panel, #fff)", fontSize: 12.5, minWidth: 260 }}
                      onChange={(e) => setCfg({ ...cfg, deliver: { ...cfg.deliver, gate: e.target.value } })}>
                      <MenuItem value="review" sx={{ fontSize: 12 }}>wait for me to approve it (Review)</MenuItem>
                      <MenuItem value="auto" sx={{ fontSize: 12 }}>send it without asking</MenuItem>
                    </Select>
                    <Typography variant="caption" sx={{ color: FAINT, flex: 1, minWidth: 200 }}>
                      {(cfg.deliver.gate || "auto") === "auto"
                        ? "It is your own report, so it sends on its schedule - choose Review to read each run first."
                        : "Each run lands on the task as a draft. Approving it sends; editing first is fine."}
                    </Typography>
                  </Box>
                </>
              )}
            </Box>
            <RoutingCard cfg={cfg} setCfg={setCfg} targets={targets} inboxes={inboxes} brains={brains}
              firstDest={firstDest} sourceId={sourceId} />

            {/* A report supersedes itself. Seven "Process Error Check - 0 rows" stacked up in the
                reports band say nothing the newest one does not, and yesterday's brief is not this
                morning's (the owner, 2026-09-16). Nothing is deleted - the earlier run is marked
                done, exactly as pressing Done on it would, and stays on the Timeline with its rows
                and its chart. On by default; the run that became WORK is never retired. */}
            <Box sx={{ mt: 2, ...card, p: 1.5, maxWidth: 720 }}>
              <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <Typography variant="overline" sx={{ color: ACCENT2, fontSize: 11.5, flex: 1 }}>
                  Retire the previous run
                </Typography>
                <Switch size="small" checked={cfg.expire !== false}
                  onChange={(e) => setCfg({ ...cfg, expire: e.target.checked })} />
              </Box>
              <Typography variant="caption" sx={{ color: FAINT }}>
                {cfg.expire !== false
                  ? "On — when this runs, the run before it is marked done and leaves your work rail. Nothing is deleted: search finds it, with its rows and its chart. A run that became a task is left alone."
                  : "Off — every run waits for you separately, and they stack up in the reports band until you clear them by hand."}
              </Typography>
            </Box>
            {/* On a report that already exists, Continue SAVES. The routing card above lives in cfg
                until Save on step three, and "show it under Reports" followed by Continue and a run
                left the server on the old rules - nothing in the database ever carried a route block
                (the owner, 2026-09-18: "i updated ... but it did not save? ... the continue button?").
                A new report still has nowhere to save to until it has a title, so it only advances. */}
            <Box sx={{ mt: 1.5, display: "flex", alignItems: "center", gap: 1.5 }}>
              <Button variant="contained" disableElevation onClick={async () => { if (cur && !(await save())) return; setStep(1); }}>
                {cur ? "Save & continue" : "Continue"}</Button>
              {saveErr && <Typography variant="body2" sx={{ color: "var(--tq-danger, #6b2733)" }}>{saveErr}</Typography>}
              {savedMsg && <Typography variant="body2" sx={{ color: "var(--tq-success, #47654a)" }}>{savedMsg}</Typography>}
            </Box>
          </StepContent>
        </Step>
        <Step completed={!!test?.ok || !!preview?.ok}>
          <StepButton onClick={() => setStep(1)}>Test & preview</StepButton>
          <StepContent>
            <Typography variant="body2" sx={{ color: DIM, mt: 0.5, mb: 1 }}>
              Test checks the source; Preview runs the whole pipeline — query + AI — exactly like a scheduled run, without filing anything.
            </Typography>
            <Box sx={{ display: "flex", gap: 1 }}>
              <Button variant="contained" disableElevation disabled={busy === "test"} onClick={runTest}
                startIcon={busy === "test" ? <CircularProgress size={12} sx={{ color: "#fff" }} /> : <BoltIcon sx={{ fontSize: 15 }} />}>Test source</Button>
              <Button variant="outlined" disabled={busy === "preview"} onClick={runPreview}
                startIcon={busy === "preview" ? <CircularProgress size={12} /> : <AutoAwesomeIcon sx={{ fontSize: 15 }} />}>Preview pipeline</Button>
              <Button onClick={() => setStep(2)}>Continue</Button>
            </Box>
            {test && <Typography variant="body2" sx={{ mt: 1, fontWeight: 600, color: test.ok ? "var(--tq-success, #47654a)" : "var(--tq-danger, #6b2733)" }}>{test.ok ? "✓" : "✗"} {test.detail}</Typography>}
            {preview && (preview.ok ? (
              <Box sx={{ mt: 1 }}>
                <Typography variant="body2" sx={{ fontWeight: 600, color: "var(--tq-success, #47654a)" }}>✓ {preview.headline}</Typography>
                <Box component="pre" sx={{ ...mono, whiteSpace: "pre-wrap", bgcolor: PANEL2, border: `1px solid ${BORDER}`,
                  borderRadius: 1.5, p: 1.25, fontSize: 11, maxHeight: 260, overflow: "auto", color: INK }}>{preview.summary}</Box>
                {/* the chart is half of what a scheduled run hands back, so the dry run shows it too -
                    rendered in memory server-side, since a preview files no message to attach it to */}
                {preview.chart && (
                  <Box sx={{ mt: 1 }}>
                    <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.5 }}>
                      The chart this report will hand back, from {plural(preview.rows, "row")}:
                    </Typography>
                    <Box sx={{ border: `1px solid ${BORDER}`, borderRadius: 1.5, overflow: "auto", bgcolor: "var(--tq-panel, #fff)" }}
                      dangerouslySetInnerHTML={{ __html: preview.chart }} />
                  </Box>
                )}
              </Box>
            ) : <Typography variant="body2" sx={{ mt: 1, fontWeight: 600, color: "var(--tq-danger, #6b2733)" }}>✗ {preview.error}</Typography>)}
          </StepContent>
        </Step>
        <Step completed={!!cur}>
          <StepButton onClick={() => setStep(2)}>Schedule & save</StepButton>
          <StepContent>
            <Box sx={{ display: "flex", gap: 1, mt: 1, alignItems: "center", flexWrap: "wrap" }}>
              {/* the workflow editor's own picker (B3): a free "daily at HH:MM" box saved "7am", which the scheduler cannot read */}
              <SchedulePicker sched={sched} setSched={setSched} cron={cfg.cron} />
              <Box sx={{ display: "flex", alignItems: "center" }}
                title="It's local — opening the app IS a schedule. Runs once per launch, after the startup catch-up.">
                <Switch checked={!!cfg.on_startup}
                  onChange={(e) => { if (e.target.checked) setSchedState({ mode: "manual" });
                    setCfg({ ...(e.target.checked ? withSchedule(cfg, { mode: "manual" }) : cfg), on_startup: e.target.checked }); }} />
                <Typography variant="caption" sx={{ color: DIM }}>or on app startup</Typography>
              </Box>
              <Button variant="contained" disableElevation onClick={save} disabled={!cfg.title}
                title={cfg.title ? "" : `the ${workflow ? "workflow" : "report"} needs a title - step 1`}>Save {workflow ? "workflow" : "report"}</Button>
            </Box>
            <Typography variant="caption" sx={{ color: FAINT, display: "block", mt: 0.5 }}>
              A time missed while the app was closed runs once when it opens.
            </Typography>
            {!cfg.title && (
              <Typography variant="caption" sx={{ mt: 0.5, display: "block", color: "var(--tq-link, #55697a)", fontWeight: 600 }}>
                No title yet — <Box component="span" sx={{ textDecoration: "underline", cursor: "pointer" }}
                  onClick={() => setStep(0)}>add one in step 1</Box> and this button wakes up.
              </Typography>
            )}
            {saveErr && <Alert severity="error" sx={{ mt: 1, fontSize: 12.5 }}>{saveErr}</Alert>}
            {savedMsg && <Typography variant="body2" sx={{ mt: 1, fontWeight: 600, color: "var(--tq-success, #47654a)" }}>✓ {savedMsg}</Typography>}
          </StepContent>
        </Step>
      </Stepper>
      <SavedReportSummary source={cur} workflow={workflow} />
    </Box>
  );
}

/* AWS service and operation, picked from botocore's own models - fetched once per card, and
   again per service for its operations. No AWS call is made to build either list.

   `seen` are the services discovery actually found objects for in THIS account, and they are
   pinned to the top of a 430-name alphabetical list, because the list is otherwise a haystack.
   freeSolo stays on: a service too new for the installed botocore must still be typeable. */
/* `objects: true` means the options are {name, region} rather than bare strings, and choosing
   one sets the REGION as well as the name. That is not a nicety: a log group belongs to ONE
   region, so a name picked from a list and run against the card's first region answers "The
   specified log group does not exist" - true, and completely misleading. */
const PICKS = {
  aws_service: { list: (d) => d.services, top: (d) => d.seen, label: "your keys already see these", rest: "everything botocore knows" },
  aws_operation: { list: (d) => d.operations, top: (d) => d.read, label: "reads only — safe for a report", rest: "everything else this service does" },
  aws_log_group: { list: (d) => d.log_groups, objects: true, group: (o) => `in ${o.region || "the default region"}` },
  aws_bucket: { list: (d) => d.buckets, objects: true, group: (o) => `in ${o.region || "the default region"}` },
};

function AwsPicker({ label, which, value, placeholder, service, onChange }) {
  const [cat, setCat] = useState(null);
  const spec = PICKS[which];
  useEffect(() => {
    // operations depend on the service; everything else is one fetch
    if (which === "aws_operation" && !service) { setCat({ options: [], top: [] }); return; }
    const q = which === "aws_operation" ? `?service=${encodeURIComponent(service)}` : "";
    api.get(`/api/aws/catalog${q}`)
      .then(({ data }) => setCat({ options: spec.list(data) || [], top: (spec.top?.(data)) || [], error: data.error }))
      .catch(() => setCat({ options: [], top: [] }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [which, service]);
  const top = new Set(cat?.top || []);
  const opts = cat?.options || [];
  const sorted = spec.objects ? opts : [...opts].sort((a, b) => (top.has(b) ? 1 : 0) - (top.has(a) ? 1 : 0));
  const empty = cat && !sorted.length;
  // the region of whatever is currently typed in, when we can recognise it
  const hit = spec.objects ? opts.find((o) => o.name === value) : null;
  return (
    <Autocomplete freeSolo autoHighlight options={sorted} size="small" fullWidth
      value={value ?? ""}
      getOptionLabel={(o) => (typeof o === "string" ? o : o?.name ?? "")}
      isOptionEqualToValue={(o, v) => (typeof o === "string" ? o : o.name) === (typeof v === "string" ? v : v?.name)}
      onChange={(_e, v) => onChange(typeof v === "string" || !v ? { value: v ?? "" } : { value: v.name, region: v.region })}
      onInputChange={(_e, v, reason) => reason === "input" && onChange({ value: v })}
      groupBy={spec.objects ? spec.group : (spec.rest ? (o) => (top.has(o) ? spec.label : spec.rest) : undefined)}
      renderInput={(params) => (
        <TextField {...params} label={label} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
          // the placeholder used to show s3 examples whatever the service was, which reads as a
          // suggestion rather than as an example and is wrong for every other service
          placeholder={which === "aws_operation" ? (service ? `an operation on ${service}` : "") : placeholder}
          helperText={which === "aws_operation" && !service ? "pick a service first"
            : cat?.error ? cat.error
              : empty ? "nothing discovered yet — run Discover on the AWS card"
                : hit ? `in ${hit.region || "the default region"}`
                  : value && spec.objects ? "typed by hand — set the region below if it is not the card's first"
                    : undefined} />
      )} />
  );
}

/* Say what you want; the model writes the configuration.

   The Reports tab is a builder, and a builder asks you to know things first - which of
   twenty-odd source types your data is behind, what its config keys are called, what query
   language is on the other end. This asks for the sentence instead. What comes back is a
   DRAFT in the ordinary boxes: it is not saved, it has not run, and the next thing the owner
   does is preview it against the real system. Questions come back as questions rather than a
   guess, because a wrong filter on a finance report is silently wrong forever. */

/* "I don't know what fields off hand Intacct has set up." Right - so a source card is not a form
   to fill in from memory. Say what you want out of the system and this writes the card: it may
   only choose a connection that exists, and it goes and READS the schema first (an object's real
   field list, a table's columns) so the names are this company's own rather than plausible.

   One component for both callers, because they differ only in how many cards come back: a single
   card fills itself in, and the Assistant's Pipeline step gets the whole set of systems the ask
   needs plus the instruction to judge them by. */
function SourceComposer({ typeHint, one, hint, placeholder, onSources }) {
  // ...HIS WORDS, IN ITS OWN BOX (the owner, 2026-11-18: the Assistant "should just open the task, not do anything"): "let AI fill this in"
  // opened the side chat and posted "Fill in the mssql card with me" in his name. The box is on the card; what he types is what is asked
  const [open, setOpen] = useState(false), [ask, setAsk] = useState(""), [busy, setBusy] = useState(false), [said, setSaid] = useState(null);
  const fill = async () => {
    if (!ask.trim() || busy) return;
    setBusy(true); setSaid(null);
    try {
      const { data } = await api.post("/api/reports/compose-sources", { ask: ask.trim(), type: typeHint || undefined });
      if (data.sources?.length) { onSources(data.sources, data.ai_prompt || ""); setSaid({ ok: true, text: data.explain || (one ? "Filled it in." : "Added them.") }); setOpen(false); setAsk(""); }
      else setSaid({ ok: false, text: data.questions?.length ? `It needs to know: ${data.questions.join(" ")}` : data.error || "It could not write that card.", fix: data.fix });
    } catch (e) { setSaid({ ok: false, text: e?.response?.data?.detail || "It could not write that card." }); }
    finally { setBusy(false); }
  };
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 0.5 }}>
      {open
        ? <TextField size="small" autoFocus fullWidth multiline maxRows={4} label={one ? `What the ${typeHint || "source"} card should return` : hint} placeholder={placeholder}
            value={ask} disabled={busy} onChange={(e) => setAsk(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); fill(); } if (e.key === "Escape") setOpen(false); }}
            InputProps={{ endAdornment: <Button size="small" disabled={busy || !ask.trim()} onClick={fill}>{busy ? <CircularProgress size={12} /> : "Fill"}</Button> }} />
        : <Button size="small" data-tq-setup-ai="sources" data-tq-view-skip="" onClick={() => setOpen(true)}
            startIcon={<AutoAwesomeIcon sx={{ fontSize: 14 }} />} sx={{ fontSize: 11.5, alignSelf: "flex-start" }}>let AI fill this in</Button>}
      {said && <Typography variant="caption" sx={{ color: said.ok ? DIM : ALERT_INK }}>{said.text}
        {said.fix?.href && <Button size="small" component="a" href={said.fix.href} sx={{ fontSize: 11.5, ml: 1, py: 0 }}>{said.fix.label || btnLabel("fix")}</Button>}</Typography>}
    </Box>
  );
}

/* What does APBILL actually carry? Asked of Intacct itself - lookup, custom fields and all -
   because the alternative is a list in our heads that is wrong the day somebody adds a field.
   Click one and it lands in the card's "fields" box. */
function IntacctFields({ object, connectorId, onPick }) {
  const [open, setOpen] = useState(false);
  const [rows, setRows] = useState(null);
  const [err, setErr] = useState("");
  const [q, setQ] = useState("");
  const obj = String(object || "").trim();
  const load = async () => {
    setOpen(true); setRows(null); setErr(""); setQ("");
    try {
      const { data } = await api.get("/api/intacct/fields", { params: { obj, connector_id: connectorId } });
      if (data.ok) setRows(data.data || []); else setErr(data.error);
    } catch (e) { setErr(e?.response?.data?.detail || "the lookup failed"); }
  };
  const shown = (rows || []).filter((f) => !q || (f.ID + " " + f.LABEL).toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <Button size="small" onClick={load} disabled={!obj} sx={{ fontSize: 11.5, alignSelf: "flex-start" }}>
        {obj ? "What fields does " + obj + " have?" : "Name an object to see its fields"}
      </Button>
      <Dialog open={open} onClose={() => setOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>
          {obj}{rows ? " — " + rows.length + " fields in this company" : ""}
        </DialogTitle>
        <DialogContent>
          {err && <Alert severity="error" sx={{ fontSize: 12.5 }}>{err}</Alert>}
          {!rows && !err && <CircularProgress size={20} sx={{ m: 2 }} />}
          {rows && (
            <>
              <TextField size="small" fullWidth autoFocus placeholder="filter…" value={q}
                onChange={(e) => setQ(e.target.value)} sx={{ bgcolor: "var(--tq-panel, #fff)", mb: 1 }} />
              <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.75 }}>
                straight from Sage, custom fields included{onPick ? " — click one to add it to this card" : ""}
              </Typography>
              <Box sx={{ maxHeight: 420, overflow: "auto" }}>
                {shown.map((f) => (
                  <Box key={f.ID} onClick={() => onPick?.(f.ID)}
                    sx={{ display: "flex", gap: 1, alignItems: "baseline", py: 0.4, borderBottom: "1px solid " + BORDER,
                      cursor: onPick ? "pointer" : "default", "&:hover": onPick ? { bgcolor: "var(--tq-panel, #faf8f4)" } : {} }}>
                    <Typography sx={{ ...mono, fontSize: 11.5, color: INK, fontWeight: 600, minWidth: 170 }}>{f.ID}</Typography>
                    <Typography sx={{ fontSize: 11.5, color: DIM, flex: 1 }} noWrap>{f.LABEL}</Typography>
                    <Typography variant="caption" sx={{ ...mono, color: FAINT }}>{f.DATATYPE}</Typography>
                  </Box>
                ))}
                {!shown.length && <Typography sx={{ fontSize: 12, color: FAINT, py: 1 }}>nothing matches that.</Typography>}
              </Box>
            </>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}

/* "What does this actually return?" - answerable on the card now, before the whole pipeline is
   assembled and without the AI pass in the way. The wizard's own Test showed the HEADLINE only
   ("12 items"), which is the one thing you can already guess; the rows are the question. */
export function SourceTest({ src }) {
  const [out, setOut] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    const c = toShape({ ...src, title: "test" });
    try {
      const { data } = await api.post("/api/reports/preview", { ...c, ai_prompt: undefined });
      setOut(data);
    } catch (e) { setOut({ ok: false, error: e?.response?.data?.detail || "the call failed" }); }
    setBusy(false);
  };
  return (
    <>
      <Button size="small" onClick={run} disabled={busy} startIcon={busy ? <CircularProgress size={12} /> : <PlayArrowIcon sx={{ fontSize: 14 }} />}
        sx={{ fontSize: 11.5, alignSelf: "flex-start" }}>{busy ? "calling…" : "Test — show me the data"}</Button>
      <Dialog open={!!out} onClose={() => setOut(null)} maxWidth="md" fullWidth>
        <DialogTitle>
          {out?.ok ? out.headline || "it returned nothing" : "that call did not work"}
        </DialogTitle>
        <DialogContent>
          {out?.ok ? (
            <>
              <Typography variant="caption" sx={{ color: FAINT, display: "block", mb: 0.75 }}>
                exactly what a scheduled run would hand the prompt{out.rows ? ` — ${out.rows} rows` : ""}
              </Typography>
              <Box component="pre" sx={{ ...mono, fontSize: 11, whiteSpace: "pre-wrap", wordBreak: "break-word",
                bgcolor: PANEL2, border: `1px solid ${BORDER}`, borderRadius: 1, p: 1, m: 0, maxHeight: 460, overflow: "auto" }}>
                {out.summary || "(the call succeeded and returned no rows)"}
              </Box>
            </>
          ) : <Alert severity="error" sx={{ fontSize: 12.5 }}>{out?.error}</Alert>}
        </DialogContent>
      </Dialog>
    </>
  );
}

/* One input to the funnel: what it is, what to ask it, and (optionally) a label so the
   AI can tell two queries against the same database apart. Drag to reorder. */
/* Five fields where four never apply: a csv has no sheet, a log has no JSON path, and a plain
   path matches one file so there is nothing to pick between. The suffix already says which. */
const FILE_FIELD_FOR = { tail: ['', '.log', '.txt', '.md', '.out', '.err'], sheet: ['.xlsx'],
  path_expr: ['.json'] };

/* `renames` is a dashboard's: a source's `key` is its own name there, so an S3 card's object path is kept as `object_key`
   (dashboard/setup.js OWN_KEYS) and its Test hands the executor the config it will really run with. */
/* `removable` is the Assistant's case: every one of its own sources can go, including the last,
   because zero of them is a valid Assistant - a report with zero sources is not a report. */
/* `bare` is a workflow step's card (WorkflowSteps): the step is the frame and carries its own number, label and remove, and
   `test` is its Test this step in place of the card's own preview. */
export function SourceCard({ src, index, count, typeOptions, connectors, dragging, onDragStart, onDragEnd,
                      onDropHere, onChange, onRetype, onCopy, onRemove, onFill, removable = count > 1,
                      writeEnabled = false, bare = false, test = null, extra = null, renames = {}, ownSwitch = false }) {
  const fields = (FIELDS[src.type] || []).filter(([, key]) => {
    if (key === "ai_prompt") return false;
    if (src.type !== "local_file") return true;
    const path = String(src.path || "");
    if (key === "pick") return /[*?[]/.test(path);
    const only = FILE_FIELD_FOR[key];
    if (!only) return true;
    const dot = path.lastIndexOf(".");
    const suffix = dot > path.lastIndexOf("/") && dot > path.lastIndexOf("\\") ? path.slice(dot).toLowerCase() : "";
    return only.includes(suffix);
  }).map(([l, key, ...rest]) => [l, renames[key] || key, ...rest]);   // a field a caller keeps under another name (a dashboard's S3 path)
  const cardType = CARD_OF[src.type] || src.type;
  const matching = connectors.filter((c) => c.Type === cardType);
  const conn = matching.find((c) => c.ConnectorId === Number(src.connector_id))
    || matching.find((c) => c.Active) || matching[0];
  const needsConn = ["mssql", "winrm", "database", "aws", "azure", "prometheus", "datadog",
    "exa", "tavily", "firecrawl", "alchemy"].includes(cardType);   // reader works with no key at all
  const connOk = conn?.LastSyncAt && !conn?.LastError;
  // MY OWN SYSTEM (the owner, 2026-11-03): a report that reads only the owner's own systems is trusted (origin.report_rests_on). The
  // card's default is the server's (report-types `own`: databases and the books on, the rest off); Taskuary's own tables never are
  const opt = (typeOptions || []).find((t) => t.type === src.type);
  const own = typeof src.own_system === "boolean" ? src.own_system : !!opt?.own;
  return (
    <Box draggable={!!onDragStart} onDragStart={onDragStart} onDragEnd={onDragEnd}
      onDragOver={(e) => e.preventDefault()} onDrop={onDropHere}
      sx={{ ...(bare ? { width: "100%" } : { ...card, width: { xs: "100%", sm: 354 }, p: 1.25 }), display: "flex", flexDirection: "column", gap: 1,
        opacity: dragging ? 0.45 : 1, ...(onDragStart ? { cursor: "grab", "&:active": { cursor: "grabbing" } } : {}) }}>
      {!bare && <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
        {onDragStart && <DragIndicatorIcon sx={{ fontSize: 16, color: "var(--tq-muted, #cfc9bf)" }} />}
        {/* ...and the name the prompt calls it by, so "source 3 of 5" and [taskuary.work] read as one card */}
        <Typography variant="caption" sx={{ ...mono, color: FAINT, flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
          title={`name it in the prompt as ${tokenOf(sourceKey(src, index + 1))}`}>
          source {index + 1} of {count}{src.type && src.type !== "assistant" && (src.type !== "taskuary" || src.card) ? ` · ${tokenOf(sourceKey(src, index + 1))}` : ""}
        </Typography>
        <ContentCopyIcon onClick={onCopy} titleAccess="Duplicate — same connection, different query"
          sx={{ fontSize: 14, color: FAINT, cursor: "pointer", "&:hover": { color: "var(--tq-link, #55697a)" } }} />
        {removable && <CloseIcon onClick={onRemove} titleAccess="Remove this source"
          sx={{ fontSize: 15, color: FAINT, cursor: "pointer", "&:hover": { color: "var(--tq-danger, #6b2733)" } }} />}
      </Box>}
      <Select size="small" value={src.type || "mssql"} onChange={(e) => onRetype(e.target.value)}
        sx={{ fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}>
        {(() => {
          const have = new Set(typeOptions.map((t) => t.type));
          const grouped = TYPE_GROUPS.map(([g, ts]) => [g, ts.filter((t) => have.has(t))]).filter(([, ts]) => ts.length);
          const spoken = new Set(grouped.flatMap(([, ts]) => ts));
          const rest = [...have].filter((t) => !spoken.has(t));
          return [...grouped, ...(rest.length ? [["Other", rest]] : [])].flatMap(([g, ts]) => [
            <ListSubheader key={`h-${g}`} sx={{ ...label, lineHeight: 2.2, bgcolor: "var(--tq-panel, #fff)" }}>{g}</ListSubheader>,
            ...ts.map((t) => (
              <MenuItem key={t} value={t} sx={{ fontSize: 12.5, pl: 2.5 }}>{TYPE_LABELS[t] || t}</MenuItem>
            )),
          ]);
        })()}
      </Select>
      {src.type === "agent" && (
        <Typography variant="caption" sx={{ fontWeight: 600, color: writeEnabled ? "var(--tq-danger, #8a3646)" : "var(--tq-success, #47654a)" }}>
          {writeEnabled ? "Routine · write access — this agent may change data"
            : "Report · read-only — this agent can retrieve data but cannot change it"}
        </Typography>
      )}
      {needsConn && (
        <>
          {matching.length > 1 && (
            <Select size="small" value={conn?.ConnectorId || ""}
              onChange={(e) => onChange({ connector_id: Number(e.target.value) })}
              displayEmpty sx={{ fontSize: 12, bgcolor: "var(--tq-panel, #fff)" }}>
              {matching.map((c) => (
                <MenuItem key={c.ConnectorId} value={c.ConnectorId} sx={{ fontSize: 12 }}>{c.Name}</MenuItem>
              ))}
            </Select>
          )}
          {/* not connected: the way there, not a sentence about it - the reason is the hover ("buttons do the talking", 2026-10-22) */}
          {connOk ? <Typography variant="caption" sx={{ fontWeight: 600, color: "var(--tq-success, #47654a)" }}>✓ uses {conn.Name} from Connections</Typography>
            : <Button size="small" variant="outlined" data-tq-open-card={cardType} onClick={() => openAppLink(`#connector=${cardType}`)}
              title={`${conn?.Name || CARD_LABELS[cardType] || cardType} is not set up in Connections yet - this opens its card`}
              sx={{ alignSelf: "flex-start", fontSize: 11.5 }}>{btnLabel("fix", "card")}</Button>}
        </>
      )}
      {onFill && !["assistant", "taskuary", "taskuary_data"].includes(src.type) && <SourceComposer one typeHint={src.type} hint="say what you want out of it"
        placeholder={PLACEHOLDER_FOR[src.type] || "the rows this card should return"}
        onSources={(list) => onFill(list[0])} />}
      {!bare && (count > 1 || removable) && (
        <TextField size="small" label="label" value={src.label || ""} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
          placeholder="cash balances" onChange={(e) => onChange({ label: e.target.value })} />
      )}
      {/* "I just want log history" should not require knowing a boto3 operation name. The generic
          AWS call is the escape hatch for anything unusual; there is a purpose-built type for the
          two things people actually ask AWS for, and it takes a log group and a number of hours. */}
      {src.type === "aws" && ["logs", "s3"].includes(src.service) && (
        <Alert severity="info" sx={{ fontSize: 11.5, py: 0, "& .MuiAlert-message": { py: 0.75 } }}
          action={<Button size="small" sx={{ fontSize: 11 }}
            onClick={() => onRetype(src.service === "logs" ? "cloudwatch_logs" : "s3_object")}>switch</Button>}>
          {src.service === "logs" ? "For log history there is a simpler source: pick a log group and hours back."
            : "For reading or listing a bucket there is a simpler source: pick the bucket."}
        </Alert>
      )}
      {src.type === "reader" && (
        <Select size="small" value={src.reader_backend || "jina"} inputProps={{ "aria-label": "Reader backend" }}
          onChange={(e) => onChange({ reader_backend: e.target.value })}
          sx={{ fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}>
          <MenuItem value="jina">Jina Reader</MenuItem>
          <MenuItem value="monid">Monid (pay per call, the Monid card's key)</MenuItem>
        </Select>
      )}
      {fields.map(([label, key, kind, ph]) => {
        const v = src[key];
        const shown = showValue(v, kind);
        if (kind === "taskuary_card") {
          // which of Taskuary's own tables this card reads, and the card's numbers: the same
          // choice the Assistant's payload is built from (assistantblocks.CARDS), priced elsewhere
          const def = TASKUARY_CARDS.find((c) => c.id === src.card);
          return (
            <Box key={key} sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
              <Select size="small" displayEmpty value={src.card || ""} sx={{ fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}
                inputProps={{ "aria-label": "which of Taskuary's tables" }}
                onChange={(e) => onChange({ card: e.target.value, label: src.label || cardLabel(e.target.value) })}>
                <MenuItem value="" sx={{ fontSize: 12 }} disabled>choose what it reads…</MenuItem>
                {TASKUARY_CARDS.map((c) => (
                  <MenuItem key={c.id} value={c.id} sx={{ fontSize: 12.5, display: "block", maxWidth: 420, whiteSpace: "normal" }}>
                    <Typography sx={{ fontSize: 12.5, fontWeight: 600 }}>{c.label}</Typography>
                    <Typography variant="caption" sx={{ color: DIM }}>{c.says}</Typography>
                  </MenuItem>
                ))}
              </Select>
              {!!def?.knobs.length && (
                <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
                  {def.knobs.map((n) => (
                    <TextField key={n.name} size="small" type="number" label={n.label} value={src[n.name] ?? n.default}
                      sx={{ width: 150, bgcolor: "var(--tq-panel, #fff)" }} inputProps={{ "aria-label": `Taskuary · ${def.label} — ${n.label}` }}
                      onChange={(e) => onChange({ [n.name]: e.target.value })} />
                  ))}
                </Box>
              )}
            </Box>
          );
        }
        if (kind === "taskuary_dataset") {
          // which of the app's own tables, as rows: the same list the dashboard composer is handed (dashboards.DATASETS)
          return (
            <Select key={key} size="small" displayEmpty value={src.dataset || ""} sx={{ fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}
              inputProps={{ "aria-label": "which of Taskuary's tables" }}
              onChange={(e) => onChange({ dataset: e.target.value, label: src.label || DASH.datasets[e.target.value]?.[0] })}>
              <MenuItem value="" sx={{ fontSize: 12 }} disabled>choose what it reads…</MenuItem>
              {Object.entries(DASH.datasets).map(([k, [name, says]]) => (
                <MenuItem key={k} value={k} sx={{ fontSize: 12.5, display: "block", maxWidth: 420, whiteSpace: "normal" }}>
                  <Typography sx={{ fontSize: 12.5, fontWeight: 600 }}>{name}</Typography>
                  <Typography variant="caption" sx={{ color: DIM }}>{says}</Typography>
                </MenuItem>
              ))}
            </Select>
          );
        }
        if (kind === "pick_file") {
          return (
            <Select key={key} size="small" value={src.pick || "newest"} sx={{ fontSize: 12.5, bgcolor: "var(--tq-panel, #fff)" }}
              onChange={(e) => onChange({ pick: e.target.value })}>
              <MenuItem value="newest" sx={{ fontSize: 12 }}>the one that changed most recently</MenuItem>
              <MenuItem value="name" sx={{ fontSize: 12 }}>the highest name (sales-2026-08-25 beats -08-01)</MenuItem>
            </Select>
          );
        }
        if (PICKS[kind]) {
          return <AwsPicker key={key} label={label} which={kind} value={shown} placeholder={ph}
            service={src.service}
            onChange={(x) => onChange({ [key]: x.value, ...(x.region !== undefined ? { region: x.region } : {}) })} />;
        }
        return <TextField key={key} size="small" label={label} placeholder={ph} value={shown} sx={{ bgcolor: "var(--tq-panel, #fff)" }}
          multiline={kind === "multiline" || kind === "filter_lines"}
          minRows={kind === "multiline" ? 3 : kind === "filter_lines" ? 2 : undefined}
          inputProps={["multiline", "filter_lines", "csv_list"].includes(kind)
            ? { style: { fontFamily: "Consolas, monospace", fontSize: 11.5 } } : undefined}
          onChange={(e) => onChange({ [key]: e.target.value })} />;
      })}
      {["intacct", "intacct_fields"].includes(src.type) && (
        <IntacctFields object={src.object} connectorId={src.connector_id}
          onPick={src.type === "intacct" ? (id) => onChange({ fields: addField(src.fields, id) }) : undefined} />
      )}
      {/* blank is not "no cap" - it is the 200-row default, and the field has to say so or
          the timeline's "capped at 200" points at a setting you never made */}
      {/* blank is not "no cap" - it is the 200-row default, and the field has to say so or
          the timeline's "capped at 200" points at a setting you never made. It applies whenever
          the call comes back as a LIST (list_buckets, describe_instances, a SQL result) and does
          nothing at all when it comes back as one object - which the Test below makes obvious. */}
      {/* width:300 on a 300-wide card with padding on both sides: it hung out over the edge.
          Full width of whatever the card gives it, and a one-line hint instead of three. */}
      {ownSwitch && opt && opt.ownable !== false && (
        <Box component="label" sx={{ display: "flex", alignItems: "center", gap: 0.5, cursor: "pointer" }}
          title="A report that reads only your own systems is trusted, and so are the tasks it opens. Turn this off for anything from outside: news, web pages, timelines.">
          <Switch size="small" checked={own} onChange={(e) => onChange({ own_system: e.target.checked })} inputProps={{ "aria-label": "my own system" }} />
          <Typography variant="caption" sx={{ color: DIM }}>my own system</Typography>
        </Box>
      )}
      {extra}
      {src.type !== "taskuary" && <TextField size="small" label="max rows" type="number" placeholder="200" value={src.max_rows ?? ""}
        helperText="blank = 200, and only for list results"
        FormHelperTextProps={{ sx: { fontSize: 10.5, mx: 0 } }}
        sx={{ bgcolor: "var(--tq-panel, #fff)", width: "100%" }} onChange={(e) => onChange({ max_rows: e.target.value })} />}
      {test || <SourceTest src={src} />}
    </Box>
  );
}

/* What the report's last run DID, under its row. A quiet assistant check posts nothing, so this is
   the only place its work shows: what it read (the exact text the model saw), what it reviewed and let
   go, its note to the next check, and what came out - or the error, when it failed. */
function LastRun({ r, sid, embedded, flush, onFix, fixing, onChanged }) {
  // embedded: one run inside the History dialog - starts open, no "last run" header of its own
  // ...and a workflow's failed steps start open: which step failed, and Fix with AI, are the whole point of looking
  const [open, setOpen] = useState(!!embedded || !!(r.steps?.length && r.failed));
  const [showInputs, setShowInputs] = useState(false);
  const [hist, setHist] = useState(false);
  const [looks, setLooks] = useState(false);
  const rv = r.reviewed || null;
  const outcome = r.steps?.length ? (r.failed || r.steps.some((x) => x.status === "waiting") ? runWords(r.steps, true) : r.summary || runWords(r.steps))
    : r.failed ? `failed${r.error ? ` — ${r.error}` : ""}`
    : r.type === "assistant" ? (r.said ? `posted ${plural(r.said, "line")}` : "nothing new to post")
    : r.subject ? `filed: ${r.subject}` : "ran";
  const read = rv?.scope === "sources" ? [`${plural(rv.systems ?? 0, "configured data source")} only`]
    : rv ? [`${plural(rv.recent ?? rv.today ?? 0, "message")} from the last two days`, `${rv.week ?? 0} tasks closed this week`,
      `${rv.open ?? 0} open`, `${rv.said ?? 0} already said`, Object.entries(rv.candidates || {}).map(([k, v]) => `${v} ${ideaCounted(k)}`).join(", ") || "no candidates"] : [];
  return (
    <Box sx={{ pl: embedded || flush ? 0 : "55px", pr: embedded ? 0 : 1, pb: embedded || flush ? 0 : 1.25, mt: embedded ? 0 : flush ? 0.5 : -0.5 }}>
      {!embedded && (
      <Typography variant="caption" sx={{ color: r.failed ? "var(--tq-danger, #8a3646)" : FAINT, display: "block", lineHeight: 1.5 }}>
        <Box component="span" sx={{ fontWeight: 600, color: r.failed ? "var(--tq-danger, #8a3646)" : DIM }}>last run</Box>
        {` · ${timeAgo(r.at)} · ${outcome}`}
        {rv && ` · read ${read.slice(0, 2).join(", ")}`}
        <Box component="span" onClick={(e) => { e.stopPropagation(); setOpen((v) => !v); }}
          sx={{ ml: 1, whiteSpace: "nowrap", color: "var(--tq-link, #55697a)", cursor: "pointer", fontWeight: 600, "&:hover": { textDecoration: "underline" } }}>
          {open ? "hide ↑" : "details ↓"}
        </Box>
        {/* every run, not only the last: what each one read and why it said what it said (the owner, 2026-08-30) */}
        {sid != null && (
          <Box component="span" onClick={(e) => { e.stopPropagation(); setHist(true); }}
            sx={{ ml: 1, whiteSpace: "nowrap", color: "var(--tq-link, #55697a)", cursor: "pointer", fontWeight: 600, "&:hover": { textDecoration: "underline" } }}>history ↗</Box>
        )}
        {/* ...and the Advisor's own looks for ideas about his job, which run apart from its posts (lookout.py, AdvisorRuns.jsx) */}
        {r.type === "assistant" && rv?.scope !== "sources" && (
          <Box component="span" onClick={(e) => { e.stopPropagation(); setLooks(true); }}
            sx={{ ml: 1, whiteSpace: "nowrap", color: "var(--tq-link, #55697a)", cursor: "pointer", fontWeight: 600, "&:hover": { textDecoration: "underline" } }}>ideas runs ↗</Box>
        )}
      </Typography>
      )}
      {looks && <AdvisorRuns onClose={() => setLooks(false)} />}
      {hist && <RunHistory sid={sid} title={r.title} onClose={() => setHist(false)}
        onFix={onFix ? (runId) => { setHist(false); onFix(runId); } : null} />}
      {/* a workflow run as steps: the same top-to-bottom list as its editor, each step's status, time and output */}
      {open && !!r.steps?.length && <Box onClick={(e) => e.stopPropagation()} sx={{ mt: 0.5, mb: flush ? 1.5 : 0, p: 1.25, borderRadius: 1.5, border: `1px solid ${BORDER}`, bgcolor: "var(--tq-panel, #fff)" }}>
        <RunSteps steps={r.steps} fixing={fixing} onFix={onFix && r.failed && (r.run_id || r.runId) ? () => onFix(r.run_id || r.runId) : null}
          repairs={r.repairs} />
      </Box>}
      {open && !!r.lines?.length && (
        <Box onClick={(e) => e.stopPropagation()} sx={{ mt: 0.5 }}>
          <Typography variant="caption" sx={{ fontWeight: 600, color: ASSISTANT.ink }}>what it said, and why</Typography>
          {r.lines.map((l) => (
            <Box key={l.id ?? l.key} sx={{ mt: 0.35, px: 1, py: 0.5, borderRadius: 1, border: `1px solid ${ASSISTANT.bd}`, bgcolor: ASSISTANT.tint }}>
              <Typography variant="caption" sx={{ display: "block", color: INK, lineHeight: 1.45 }}>
                <Box component="span" sx={{ fontWeight: 600, color: ASSISTANT.ink }}>{ideaWord(l.kind)} · </Box>{l.text}
              </Typography>
              {l.why && <Typography variant="caption" sx={{ display: "block", color: DIM, lineHeight: 1.4, whiteSpace: "pre-wrap" }}>
                <Box component="span" sx={{ fontWeight: 600, color: ASSISTANT.ink }}>why · </Box>{l.why}</Typography>}
            </Box>
          ))}
        </Box>
      )}
      {open && !r.steps?.length && (
        <Box onClick={(e) => e.stopPropagation()} sx={{ mt: 0.5, p: 1.25, borderRadius: 1.5, border: `1px dashed ${BORDER}`, bgcolor: "var(--tq-panel, #faf8f4)" }}>
          {rv && (
            <Typography variant="caption" sx={{ color: DIM, display: "block", lineHeight: 1.5 }}>
              <Box component="span" sx={{ fontWeight: 600, color: "var(--tq-secondary, #6b5f45)" }}>what it reviewed · </Box>{read.join(" · ")}
              {rv.model === false ? " · no model — the facts in the hub's own words" : ""}
            </Typography>
          )}
          {rv?.notes && (
            <Typography variant="caption" sx={{ color: DIM, display: "block", lineHeight: 1.5, mt: 0.4 }}>
              <Box component="span" sx={{ fontWeight: 600, color: "var(--tq-secondary, #6b5f45)" }}>note to its next check · </Box>{rv.notes}
            </Typography>
          )}
          {!!rv?.skipped?.length && (
            <Box sx={{ mt: 0.4 }}>
              <Typography variant="caption" sx={{ fontWeight: 600, color: "var(--tq-secondary, #6b5f45)" }}>looked at and let go · {rv.skipped.length}</Typography>
              {rv.skipped.map((c) => (
                <Typography key={c.key} variant="caption" sx={{ display: "block", color: FAINT, pl: 1, borderLeft: `2px solid ${BORDER}`, mt: 0.3, whiteSpace: "pre-wrap" }}>
                  <Box component="span" sx={{ fontWeight: 600 }}>{ideaCounted(c.kind)} · </Box>{c.facts}
                </Typography>
              ))}
            </Box>
          )}
          {r.summary && r.type !== "assistant" && (
            <Typography variant="caption" sx={{ color: DIM, display: "block", whiteSpace: "pre-wrap", mt: 0.4, maxHeight: 220, overflowY: "auto" }}>
              <Box component="span" sx={{ fontWeight: 600, color: "var(--tq-secondary, #6b5f45)" }}>what it filed · </Box>{r.summary}
            </Typography>
          )}
          {r.inputs && (
            <Box sx={{ mt: 0.6 }}>
              <Typography variant="caption" onClick={() => setShowInputs((v) => !v)}
                sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, cursor: "pointer", "&:hover": { textDecoration: "underline" } }}>
                {showInputs ? "hide" : "show"} exactly what it read — {r.inputs.length.toLocaleString()} chars {showInputs ? "↑" : "↓"}
              </Typography>
              {showInputs && (
                <Box component="pre" sx={{ ...mono, fontSize: 11, lineHeight: 1.45, color: INK, whiteSpace: "pre-wrap", m: 0, mt: 0.5, p: 1,
                  bgcolor: "var(--tq-panel, #fff)", border: `1px solid ${BORDER}`, borderRadius: 1, maxHeight: 360, overflowY: "auto" }}>{r.inputs}</Box>
              )}
            </Box>
          )}
        </Box>
      )}
    </Box>
  );
}

/* The History dialog: every run of one report (store.report_run, newest first) down the left - when,
   how long, what came out - and the chosen run whole on the right: what it read, what it reviewed and
   let go, what it said and WHY. The assistant's quiet checks post nothing, so this is where "why did it
   bring that up / why did it stay quiet at 14:30" gets answered (the owner, 2026-08-30). */
function RunHistory({ sid, title, onClose, onFix }) {
  const [runs, setRuns] = useState(null);
  const [pick, setPick] = useState(null);      // the run id chosen
  const [full, setFull] = useState({});        // run id -> the whole record, inputs and all
  // a lookup that failed says so and offers again - "No runs kept yet" and a spinner for ever were both untrue
  const [tries, setTries] = useState(0);
  const [lost, setLost] = useState(false);     // the list did not load
  const [missed, setMissed] = useState(null);  // the run whose detail did not load
  useEffect(() => {
    setLost(false);
    api.get(`/api/reports/${sid}/runs`).then(({ data }) => { const rs = data.data || []; setRuns(rs); if (rs.length) setPick(rs[0].runId); })
      .catch(() => setLost(true));
  }, [sid, tries]);
  useEffect(() => {
    if (pick == null || full[pick] || missed === pick) return;
    api.get(`/api/reports/runs/${pick}`).then(({ data }) => setFull((f) => ({ ...f, [pick]: data }))).catch(() => setMissed(pick));
  }, [pick, full, missed]);
  const outcome = (r) => r.failed ? "failed" : r.type === "flow" ? "ran its steps" : r.type === "assistant" ? (r.said ? `posted ${plural(r.said, "line")}` : "quiet") : (r.subject ? "filed" : "ran");
  const cur = pick != null ? (full[pick] || runs?.find((r) => r.runId === pick)) : null;
  return (
    <Dialog open onClose={onClose} maxWidth="lg" fullWidth onClick={(e) => e.stopPropagation()}>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        {title || "Report"} — run history
        <Typography variant="caption" sx={{ color: FAINT }}>{runs ? `${plural(runs.length, "run")} kept` : lost ? "" : "loading…"}</Typography>
        <Box sx={{ flex: 1 }} />
        <Button size="small" onClick={onClose} startIcon={<CloseIcon sx={{ fontSize: 14 }} />}>Close</Button>
      </DialogTitle>
      <DialogContent sx={{ display: "flex", gap: 1.5, minHeight: 420 }}>
        <Box sx={{ width: 260, flexShrink: 0, borderRight: `1px solid ${BORDER}`, pr: 1, overflowY: "auto", maxHeight: "70vh" }}>
          {lost && <Alert severity="warning" sx={{ fontSize: 12 }} action={<Button color="inherit" size="small" onClick={() => setTries((n) => n + 1)}>{btnLabel("try_again")}</Button>}>
            The run history could not be loaded.</Alert>}
          {!lost && runs && !runs.length && <Empty>No runs kept yet — the history starts with the next run.</Empty>}
          {(runs || []).map((r) => (
            <Box key={r.runId} onClick={() => setPick(r.runId)}
              sx={{ px: 1, py: 0.6, mb: 0.4, borderRadius: 1, cursor: "pointer", bgcolor: pick === r.runId ? "var(--tq-inset, #eef3ea)" : "transparent",
                border: `1px solid ${pick === r.runId ? "var(--tq-border, #cfd8c8)" : "transparent"}`, "&:hover": { bgcolor: "var(--tq-panel, #f4f3ef)" } }}>
              <Typography variant="caption" sx={{ display: "block", color: INK, fontWeight: 600, lineHeight: 1.4 }}>{(r.at || "").slice(0, 16)}</Typography>
              <Typography variant="caption" sx={{ display: "block", color: r.failed ? "var(--tq-danger, #8a3646)" : DIM, lineHeight: 1.4 }}>
                {outcome(r)}{r.ms != null ? ` · ${(r.ms / 1000).toFixed(1)}s` : ""}{r.inputChars ? ` · read ${r.inputChars.toLocaleString()} chars` : ""}
              </Typography>
            </Box>
          ))}
        </Box>
        <Box sx={{ flex: 1, minWidth: 0, overflowY: "auto", maxHeight: "70vh" }}>
          {cur ? (
            <>
              <Typography variant="body2" sx={{ color: INK, fontWeight: 600, mb: 0.5 }}>
                {cur.at} · {outcome(cur)}{cur.error ? ` — ${cur.error}` : ""}{cur.subject && cur.type !== "assistant" ? ` · ${cur.subject}` : ""}
              </Typography>
              {full[pick] ? <LastRun r={{ ...cur, inputs: cur.inputs || "" }} embedded onFix={onFix} />
                : missed === pick ? <Typography variant="caption" sx={{ color: DIM }}>This run's details could not be loaded.{" "}
                  <Box component="button" type="button" onClick={() => setMissed(null)} sx={{ color: "var(--tq-link, #55697a)", fontWeight: 600, cursor: "pointer", textDecoration: "underline", border: 0, bgcolor: "transparent", p: 0, font: "inherit" }}>{btnLabel("try_again")}</Box></Typography>
                  : <CircularProgress size={16} />}
            </>
          ) : <Typography variant="caption" sx={{ color: FAINT }}>Pick a run on the left.</Typography>}
        </Box>
      </DialogContent>
    </Dialog>
  );
}
