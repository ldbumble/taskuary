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

const cases = [
  {
    id: 801,
    title: "Forecast 2026 Agent Trends and Opportunities",
    summary: "A sourced forecast, a ranked set of pilots, and a way to measure them.",
    turns: [
      {
        prompt: "Prepare an early-2026 outlook for a small product team. Compare multi-agent research, longer coding runs, and tool integration. Show what the evidence supports and what is still a forecast.",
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
        prompt: "Use that evidence to pick three opportunities. What should we pilot first, and what would make us stop?",
        answer: "**Start with cited research briefs.** Compare the agent's draft with a human baseline on ten briefs. Record how many material claims a reviewer can verify and how long it takes to get to a usable draft. Try PR triage next. Keep external writes behind an approval.",
        views: [{ type: "table", props: { title: "Where to start", columns: ["Opportunity", "Recommendation", "Acceptance check"], rows: opportunities } }, milestones],
        after: "**Proposed stop rule:** pause the pilot if more than one in ten briefs contains a material claim a reviewer cannot verify. Track review time alongside speed.",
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
  return cases.find(study => study.id === Number(taskId))?.followup;
}

export function installCaseStudies(state, assistant, at) {
  const opened = parseStamp(at);
  const details = state["/api/tasks/detail"];
  const rows = [];
  const items = [];
  for (const study of cases) {
    const { id, title, summary, turns } = study;
    for (const [name, url] of Object.entries(study.outputs || {})) STATIC_OUTPUTS[`${id}/${name}`] = url;
    const ref = `TQ-${String(id).padStart(4, "0")}`;
    const stamp = (offset) => fmtStamp(opened - (turns.length * 2 - offset) * 60000);
    const task = { TaskId: id, ref, Title: title, Summary: summary, Kind: "general", Status: "open", Priority: "normal",
      Source: "own", SourceRef: `demo:case-study:${id}`, CreatedBy: "owner", CreatedAt: stamp(0), UpdatedAt: at };
    details[id] = { task, ref, messages: [], attachments: [], artifacts: [], routes: [], comments: [], runs: [], audit: [], reviews: [], session: null, transcript: null };
    details[`${id}:assistant`] = { messages: [], session: null, demo: true, defaultPick: "demo:scripted",
      providers: [{ id: "demo:scripted", pick: "demo:scripted", type: "demo", label: "Scripted demo" }] };
    details[`${id}:conversation`] = { items: turns.flatMap(({ prompt, answer, views, after }, index) => {
      const key = `study:${id}:${index}`;
      return [
        { id: `q:${key}`, kind: "line", at: stamp(index * 2), text: prompt, files: [] },
        { id: `t:${key}`, kind: "turn", at: stamp(index * 2 + 1), state: "done", cards: [], steps: [
          { k: "said", id: `s:${key}`, text: answer },
          ...views.map((view, i) => ({ k: "tool", name: "show", id: `v:${key}:${i}`, status: "completed",
            output: MARK + JSON.stringify({ root: "a", elements: { a: view } }) })),
          { k: "said", id: `e:${key}`, text: after },
        ] },
      ];
    }) };
    rows.push(task);
    items.push({ key: `task:${id}`, tid: id, ref, title, kind: "todo", lane: "yours", channel: "own",
      who: "Case study", when: at, why: summary, preview: turns[0].prompt });
  }
  Object.assign(items[0], { surfaced: true, surfaced_at: at });
  state["/api/demo"].opens = { tid: cases[0].id };
  state["/api/tasks"].data = rows;
  state["/api/tasks?active=1"].data = rows;
  state["/api/reviews"].data = [];
  state["/api/feed"].data = [];
  assistant.pile.items = items;
  assistant.pile.lanes = assistant.pile.lanes.filter(lane => lane.lane === "yours").map(lane => ({ ...lane, n: items.length }));
  Object.assign(assistant.pile, { alerts: [], muted: 0, rules: [] });
  assistant.messages = [{ id: "demo-intro", role: "assistant", at,
    text: "Open a case study to see its prompt, answer, and source material. These are scripted examples using public sources." }];
}
