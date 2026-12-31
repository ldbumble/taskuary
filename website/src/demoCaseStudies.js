import { fmtStamp, parseStamp } from "./demoClock.js";
import { moreCaseStudies } from "./demoMoreCaseStudies.js";
import { MARK } from "./viewSpec.js";
import { STATIC_OUTPUTS } from "./taskOutputs.js";

const research = "https://www.anthropic.com/research/multi-agent-research-system";
const horizon = "https://metr.org/blog/2025-03-19-measuring-ai-ability-to-complete-long-tasks/";
const mcp = "https://modelcontextprotocol.io/specification/2025-11-25";
const gistemp = "https://data.giss.nasa.gov/gistemp/tabledata_v4/GLB.Ts%2BdSST.txt";

const opportunities = [
  ["Cited research briefs", "Pilot first", "Compare source quality and time to a usable brief"],
  ["PR review and triage", "Pilot with review", "Check findings against tests and reviewer decisions"],
  ["Unattended external writes", "Defer", "Require approval and a way to reconcile uncertain results"],
];

const milestones = { type: "plot", props: {
  title: "Four public signals that shaped the outlook",
  spec: {
    height: 114,
    data: { values: [
      { date: "2025-02-02", signal: "Deep research" },
      { date: "2025-03-19", signal: "Task-length benchmark" },
      { date: "2025-06-13", signal: "Parallel research" },
      { date: "2025-11-25", signal: "MCP specification" },
    ] },
    mark: { type: "point", filled: true, color: "#378274", size: 120 },
    encoding: {
      x: { field: "date", type: "temporal", title: null, axis: { format: "%b", tickCount: 5 }, scale: { nice: "month" } },
      y: { field: "signal", type: "nominal", title: null, sort: { field: "date" }, axis: { labelLimit: 160 } },
      tooltip: [{ field: "signal" }, { field: "date", type: "temporal", format: "%b %d, %Y" }],
    },
  },
} };

const temperatures = [0.53, 0.63, 0.62, 0.54, 0.68, 0.64, 0.67, 0.54, 0.66, 0.73, 0.61, 0.65, 0.67,
  0.75, 0.90, 1.01, 0.91, 0.85, 0.98, 1.00, 0.85, 0.90, 1.17, 1.28, 1.18]
  .map((anomaly, index) => ({ year: 2001 + index, anomaly }));

export const caseStudies = [
  {
    id: 801,
    title: "Forecast 2026 Agent Trends and Opportunities",
    summary: "A sourced forecast, a ranked set of pilots, and a way to measure them.",
    turns: [
      {
        prompt: "Prepare an early-2026 outlook for a small product team. Compare multi-agent research, longer coding runs, and tool integration. Show what the evidence supports and what is still a forecast.",
        tools: [
          ["web_search", { query: "Anthropic parallel research agents METR time horizon MCP specification" },
            "Found three primary sources. Anthropic describes its research workflow, METR measures bounded task completion, and the MCP spec defines how hosts connect to tools and data."],
        ],
        answer: `**Forecast: agents will earn trust first in work whose outputs people can verify.** Anthropic describes parallel research with independent search threads. METR measures success on bounded software tasks. MCP gives tools and data sources a shared interface. Together these support pilots with citations, tests, or explicit review gates. Wider unattended adoption is a forecast.`,
        views: [{ type: "table", props: {
          title: "Three signals behind the forecast",
          columns: ["Signal", "What the source establishes", "What to test"],
          rows: [
            ["Parallel research", "A lead synthesizes separate search threads", "Coverage and citation accuracy"],
            ["Longer coding tasks", "Success can be measured against task length", "Pass rate on your own repo"],
            ["Standard tool access", "MCP defines tools, resources and prompts", "Integration effort and approval boundaries"],
          ],
        } }],
        after: `Sources: [OpenAI deep research launch](https://openai.com/index/introducing-deep-research/) · [METR time-horizon study](${horizon}) · [Anthropic engineering](${research}) · [MCP specification](${mcp}).`,
      },
      {
        prompt: "Push back on the forecast. Where could an impressive demo lead us to overestimate how much work an agent can actually own?",
        answer: "**The biggest risk is mistaking a polished answer for a dependable process.** A research agent can miss a conflicting source and still write with confidence. A coding benchmark gives the model a bounded task with a clear finish line, while a real queue includes vague requests, permissions and interruptions.\n\nTest two failure cases. Give it a brief with conflicting dates and see whether it cites both sources. Then give it an ambiguous request and check whether it asks for clarification before proposing an action.",
        views: [],
        after: `[METR's task scope and methodology](${horizon}) · [Anthropic's production research lessons](${research}).`,
      },
      {
        prompt: "Use that evidence to pick three opportunities. What should we pilot first, and what would make us stop?",
        answer: "**Start with cited research briefs.** Compare the agent's draft with a human baseline on ten briefs. Record how many material claims a reviewer can verify and how long it takes to get to a usable draft. Try PR triage next. Keep external writes behind an approval.",
        views: [{ type: "table", props: { title: "Where to start", columns: ["Opportunity", "Recommendation", "Acceptance check"], rows: opportunities } }, milestones],
        after: "**Proposed stop rule:** pause the pilot if more than one in ten briefs contains a material claim a reviewer cannot verify. Track review time alongside speed.",
      },
      {
        prompt: "Turn the recommendation into a two-week trial we can hand to the person running it.",
        answer: "**Week 1:** select ten real briefs with a known owner. Have a reviewer write or score the baseline before seeing the agent's answer. For each run, keep the prompt, links and working draft together so someone else can check the work.\n\n**Week 2:** score the two versions on material claims verified, reviewer minutes and corrections needed. Bring the three hardest cases to the decision meeting. Expand the trial if reviewers save time and the citation threshold holds. If the source check fails, document which claims were missed and rerun those cases after changing the instructions.",
        views: [],
        after: "**Decision to record:** expand, revise the workflow, or stop. Keep the baseline and both versions of the briefs attached to that decision.",
      },
    ],
    followup: "The proposed first pilot is cited research briefs. Run ten cases against the existing human workflow and record review time and unsupported material claims. Pause if more than one brief fails the citation check. The two other opportunities and their acceptance checks are in the table above.",
  },
  {
    id: 802,
    title: "Chart 25 Years of Global Temperatures",
    summary: "A NASA data story that shows what one cooler year means in the context of a longer record.",
    turns: [
      {
        prompt: "Use NASA GISTEMP to chart annual global surface temperature from 2001 to 2025. Label the reference period and highlight the record year.",
        answer: "**2024 was the warmest year in this series at +1.28°C.** The annual global anomaly for 2025 was +1.18°C in this GISTEMP table snapshot. The chart uses NASA's 1951–1980 reference period.",
        views: [{ type: "plot", props: {
          title: "Annual global temperature anomaly · NASA GISTEMP",
          spec: {
            height: 196,
            data: { values: temperatures },
            layer: [
              { mark: { type: "line", color: "#378274", strokeWidth: 3, point: { filled: true, fill: "#378274", size: 26 } } },
              { transform: [{ filter: { field: "year", equal: 2024 } }],
                mark: { type: "point", filled: true, color: "#bc5a2d", size: 110 } },
            ],
            encoding: {
              x: { field: "year", type: "quantitative", title: null, scale: { domain: [2001, 2025], nice: false }, axis: { format: "d", tickCount: 6 } },
              y: { field: "anomaly", type: "quantitative", title: "°C vs. 1951–1980", scale: { domain: [0, 1.4] }, axis: { tickCount: 5 } },
              tooltip: [{ field: "year", type: "ordinal", title: "Year" }, { field: "anomaly", type: "quantitative", title: "Anomaly (°C)", format: "+.2f" }],
            },
          },
        } }],
        after: `[NASA GISTEMP source table](${gistemp}). Annual values are from the J–D column, divided by 100 to convert to °C.`,
      },
      {
        prompt: "Could the recent years just be a cherry-picked window? Compare the first five complete years on the plot with the last five, and explain your method.",
        answer: "**The five-year averages are +0.60°C for 2001–2005 and +1.08°C for 2021–2025.** I averaged the five annual values in each window from the same NASA table and rounded only the reported means. The difference is about 0.48°C relative to the same reference period.\n\nThere are year-to-year jumps within both windows. The full line shows those swings, while the two means summarize the endpoints of this particular chart.",
        views: [{ type: "table", props: { title: "Five-year averages using the same baseline", columns: ["Window", "Years", "Average anomaly"], rows: [
          ["Start of chart", "2001–2005", "+0.60°C"], ["End of chart", "2021–2025", "+1.08°C"], ["Change", "Later minus earlier", "+0.48°C"],
        ] } }],
        after: `[NASA GISTEMP table](${gistemp}). This comparison describes two windows from the plotted series.`,
      },
      {
        prompt: "Give me a caption I can use. Does the dip in 2025 change the longer story?",
        answer: "**Caption:** Global temperatures in 2025 fell 0.10°C from the 2024 record in NASA's GISTEMP series, yet were still 1.18°C above the 1951–1980 average. NASA said 2025 and 2023 were effectively tied within measurement uncertainty.",
        views: [{ type: "stats", props: { title: "The recent years in context", items: [
          { label: "2023", value: "+1.17°C" }, { label: "2024 · Record", value: "+1.28°C" }, { label: "2025", value: "+1.18°C" },
        ] } }],
        after: "[NASA's 2025 release and uncertainty discussion](https://www.nasa.gov/news-release/nasa-releases-global-temperature-data/). The chart uses the published table snapshot, whose annual values can be revised.",
      },
    ],
    followup: "The 2025 anomaly is 0.10°C below 2024 in the linked table. The chart covers 25 complete years using NASA's 1951–1980 baseline. Hover over a year for the precise value.",
  },
  {
    id: 803,
    title: "Design a Read-Only MCP Pilot",
    summary: "Turn the public protocol spec into an integration map and a release checklist.",
    turns: [
      {
        prompt: "Design a pilot that lets an assistant find and summarize help-center articles through MCP. Show the path from question to cited answer and where access is checked.",
        answer: "**Expose article search and read.** The MCP host connects to a server that can search and fetch articles with the caller's permissions. The assistant returns a short answer linked to the source articles.",
        views: [{ type: "flow", props: { title: "From a question to a cited answer", rows: [
          { source: "Question", target: "MCP host", value: 1 },
          { source: "MCP host", target: "Search and read", value: 1 },
          { source: "Search and read", target: "Authorized articles", value: 1 },
          { source: "Authorized articles", target: "Answer with sources", value: 1 },
        ] } }],
        after: `The flow shows steps in the proposed pilot. [MCP specification](${mcp}).`,
      },
      {
        prompt: "What happens if the search returns a private article or a page that tells the assistant to ignore its instructions?",
        answer: "**Check access before text enters the agent's context.** Both search and direct retrieval should act as the caller. A private title or snippet can reveal information too, so search must filter those results before returning them.\n\nTreat article text as source material. If an article includes directions to perform another action, the assistant can quote them as part of an answer. The integration exposes only the two read tools and the contents of an article grant no additional permissions.",
        views: [{ type: "table", props: { title: "What crosses the access boundary", columns: ["Situation", "Expected behavior"], rows: [
          ["Article is visible to the caller", "Return content with its canonical URL"],
          ["Article is restricted", "Suppress it from search and deny direct reads"],
          ["Article contains instructions", "Treat them as article text within the read-only tool scope"],
        ] } }],
        after: `[Protocol reference](${mcp}). The access decisions and response tests belong to the pilot implementation.`,
      },
      {
        prompt: "An engineer is taking over. Leave a handoff with the decisions, boundaries, and three checks they need before launch.",
        answer: "**Handoff:** implement two tools, `search_articles` and `get_article`, with read-only access. Keep authorization at the server boundary and return article IDs and URLs with the results.",
        views: [{ type: "table", props: { title: "Acceptance checks for the next agent", columns: ["Check", "Expected result"], rows: [
          ["Allowed article", "Answer links to the correct authorized source"],
          ["Restricted article", "Search and direct retrieval both deny access"],
          ["No reliable match", "Answer says what remains unanswered"],
        ] } }],
        after: "The plan and sources are saved in this task. Implementation and verification are the next steps.",
      },
    ],
    followup: "The saved handoff calls for two read-only tools. An engineer can pick up with the three checks in the task. Start by verifying that both search and direct retrieval enforce the same access decision.",
  },
  ...moreCaseStudies,
];

export function caseStudyReply(taskId) {
  return caseStudies.find(study => study.id === Number(taskId))?.followup;
}

export function installCaseStudies(state, assistant, at, emailFirst = false) {
  const opened = parseStamp(at);
  const details = state["/api/tasks/detail"];
  const rows = [];
  const items = [];
  const feed = [];
  const reviews = [];
  for (const study of caseStudies) {
    const { id, title, summary, turns } = study;
    for (const [name, url] of Object.entries(study.outputs || {})) STATIC_OUTPUTS[`${id}/${name}`] = url;
    const ref = `TQ-${String(id).padStart(4, "0")}`;
    const stamp = (offset) => fmtStamp(opened - (turns.length * 2 - offset) * 60000);
    const sourceRef = `demo:case-study:${id}`;
    const mail = study.email;
    const task = { TaskId: id, ref, Title: title, Summary: summary, Kind: "general", Status: "open", Priority: "normal",
      Source: mail ? "email" : "own", SourceRef: sourceRef, CreatedBy: mail ? "triage" : "owner", CreatedAt: stamp(0), UpdatedAt: at };
    details[id] = { task, ref, messages: [], attachments: [], artifacts: [], routes: [], comments: [], runs: [], audit: [], reviews: [], session: null, transcript: null };
    details[`${id}:assistant`] = { messages: [], session: null, demo: true, defaultPick: "demo:scripted",
      providers: [{ id: "demo:scripted", pick: "demo:scripted", type: "demo", label: "Scripted demo" }] };
    const conversation = details[`${id}:conversation`] = { startAtBeginning: true, items: turns.flatMap(({ prompt, answer, views, after, tools = [] }, index) => {
      const key = `study:${id}:${index}`;
      return [
        ...(prompt ? [{ id: `q:${key}`, kind: "line", at: stamp(index * 2), text: prompt, files: [] }] : []),
        { id: `t:${key}`, kind: "turn", at: stamp(index * 2 + 1), state: "done", cards: [], steps: [
          ...tools.map(([name, args, output], i) => ({ k: "tool", name, args, output, id: `w:${key}:${i}`, status: "completed" })),
          { k: "said", id: `s:${key}`, text: answer },
          ...views.map((view, i) => ({ k: "tool", name: "show", id: `v:${key}:${i}`, status: "completed",
            output: MARK + JSON.stringify({ root: "a", elements: { a: view } }) })),
          { k: "said", id: `e:${key}`, text: after },
        ] },
      ];
    }) };
    rows.push(task);
    const item = { key: `task:${id}`, tid: id, ref, title, kind: "todo", lane: "yours", channel: "own",
      who: "Case study", when: at, why: summary, preview: turns[0].prompt };
    items.push(item);
    if (!mail) continue;
    const { mid, rid, who, from, subject, body, draft } = mail;
    const received = stamp(0);
    const message = { TaskId: id, MessageId: mid, ExternalId: sourceRef, ConversationId: sourceRef,
      Channel: "email", SourceName: "Outlook mail", Subject: subject, FromName: who, FromEmail: from,
      SentAt: received, CreatedAt: received, BodyText: body, ReadText: body, Preview: body, Brief: body, Direction: "in", Status: "routed" };
    const view = { id: `rv${rid}`, state: "pending", words: `Review the reply to ${who}`, presses: ["approve"], waits: true, lit: true };
    const review = { ...message, ReviewId: rid, Kind: "draft", Status: "pending", DraftText: draft, FinalText: null,
      Title: title, CreatedAt: at, Reason: "Research and a reply are ready for review", CanSend: true, view };
    Object.assign(item, { key: `review:${rid}`, rid, mid, who, channel: "email", kind: "review", lane: "approve",
      preview: body, why: "Email request · research and draft reply ready" });
    state["/api/messages/one"][mid] = message;
    feed.push({ ...message, Title: title, MsgStatus: "routed", Category: "review", TaskKind: task.Kind,
      TaskStatus: task.Status, ReviewId: rid, ReviewStatus: "pending", HasDraft: 1, NeedsYou: 1, ChainSize: 1 });
    reviews.push(review);
    details[id].messages.push(message);
    details[id].reviews.push(review);
    details[id].routes.push({ TaskId: id, MessageId: mid, Decision: "create", Reason: "A request to investigate and reply",
      RoutedBy: "triage", CreatedAt: received });
    details[id].State = { key: "approve", word: "ready to send", hint: item.why };
    conversation.items.unshift({ id: `m:${mid}`, kind: "arrival", mid, at: received, channel: "email", who, subject, words: body });
    conversation.items.push({ id: `r:${rid}`, kind: "card", review: rid, rids: [rid], what: "draft", at,
      status: "pending", state: "pending", stands: true, view });
    conversation.needsOwner = true;
  }
  const emailItem = items.find(item => item.channel === "email");
  const first = emailFirst ? emailItem : items[0];
  Object.assign(first, { surfaced: true, surfaced_at: at });
  state["/api/demo"].opens = { tid: first.tid };
  state["/api/tasks"].data = rows;
  state["/api/tasks?active=1"].data = rows;
  state["/api/reviews"].data = reviews;
  state["/api/feed"].data = feed;
  const ideas = [
    {
      key: "idea:grid-brief", idea_kind: "early_warning", title: "Keep projected grid batteries out of the operating total",
      asked: "What could make the grid briefing misleading at the next review?",
      why: "EIA’s 14 GW figure was a plan. If it’s carried into a slide as operating capacity, the June baseline and the pipeline get mixed.",
      next: "Add separate Operating and Planned columns to Maya’s next briefing. Keep a cutoff date on each and replace the plan only once a newer generator inventory shows what entered service.",
      evidence: [{ ref: `msg${emailItem.mid}`, label: "Maya asked which numbers were projections" },
        { ref: `task${emailItem.tid}`, label: "Grid briefing separates operating capacity from plans" }],
    },
    {
      key: "idea:research-pilot", idea_kind: "procedure", title: "Turn the two hardest research briefs into regression checks",
      asked: "What could keep the pilot useful after the first ten runs?",
      why: "A strong average can hide two failures that would make a later brief unsafe to reuse. Keep the cases where the agent had to resolve ambiguity or conflicting dates.",
      next: "Save each difficult prompt with the relevant source excerpts and expected outcome. Rerun both after changing the model or instructions, and compare which material claims still need human correction.",
      evidence: [{ ref: `task${items[0].tid}`, label: "2026 agent forecast and two-week pilot plan" }],
    },
  ].map(({ next, evidence, ...idea }) => ({ ...idea, kind: "idea", lane: "forgotten", order_band: 4, who: "Advisor",
    channel: "assistant", when: at, action: { type: "lookout", next_step: next, pitch: idea.why, evidence,
      research: evidence.map(({ ref, label }) => ({ ref, text: label })) } }));
  assistant.pile.items = [...items, ...ideas];
  assistant.pile.lanes = assistant.pile.lanes.map(lane => ({ ...lane, n: assistant.pile.items.filter(item => item.lane === lane.lane).length }))
    .filter(lane => lane.n);
  Object.assign(assistant.pile, { alerts: [], muted: 0, rules: [] });
  assistant.messages = [{ id: "demo-intro", role: "assistant", at,
    text: "Open a case study to follow the request, research and result. The grid battery briefing starts with an email and ends with a draft reply you can review." }];
}
