// An inline test bundle has no relative asset base. Vite resolves the photo for the web demo.
const earthset = import.meta.url && !import.meta.url.startsWith("data:")
  ? new URL("./demoAssets/artemis-earthset.webp", import.meta.url).href : "";
const artemis = "https://www.nasa.gov/centers-and-facilities/johnson/artemis-ii-mission-milestones-an-image-and-video-recap/";
const storage = "https://www.eia.gov/todayinenergy/detail.php?id=67925";
const nodeSchedule = "https://github.com/nodejs/Release/blob/main/schedule.json";

export const moreCaseStudies = [
  {
    id: 804,
    title: "Explain the Artemis II Moon Flyby",
    summary: "Tell the story of four astronauts, ten days, and one trip around the Moon.",
    outputs: { "artemis-earthset.webp": earthset },
    turns: [
      {
        prompt: "Use NASA's mission record to explain Artemis II for a reader who missed it. What was the flight designed to learn, and what did the crew actually do?",
        answer: "**Artemis II took four astronauts around the Moon and brought them home.** During the nearly ten-day test flight, the crew exercised Orion's life-support and emergency systems and photographed the lunar surface. At its farthest point, the crew was 252,756 miles from Earth.",
        views: [{ type: "stats", props: { title: "Artemis II at a glance", items: [
          { label: "Crew", value: 4 }, { label: "Mission length", value: "≈10 days" }, { label: "Farthest from Earth", value: "252,756 mi" },
        ] } }],
        after: `\`/outputs/TQ-0804/artemis-earthset.webp\`\n\nEarth setting behind the Moon on April 6. Photo by the Artemis II crew, NASA. [Mission overview](https://www.nasa.gov/mission/artemis-ii/) · [Mission recap](${artemis}).`,
      },
      {
        prompt: "Could a visitor mistake this for a landing? Add one explanation of why a trip around the Moon was worth doing first.",
        answer: "**Artemis II was a crewed test of the trip around the Moon.** The astronauts lived inside Orion, exercised, and checked emergency equipment and procedures in flight. They could also observe the far side of the Moon from their uniquely close vantage point.\n\nFor the display, give the engineering test and the science their own captions. One explains what the crew checked aboard the spacecraft. The other explains how the flyby made images like Earthset possible.",
        views: [],
        after: `[NASA's overview](https://www.nasa.gov/mission/artemis-ii/) · [NASA's mission recap and photos](${artemis}).`,
      },
      {
        prompt: "Turn that into a timeline for a museum display. A visitor should be able to see when they left Earth orbit, flew past the Moon, and came home.",
        answer: "**The trip to the Moon began on April 2.** Orion fired its engine to leave Earth orbit, flew past the Moon on April 6, and splashed down in the Pacific on April 10. Use the four milestones below as the display's sequence.",
        views: [{ type: "plot", props: {
          title: "Ten days around the Moon · April 2026",
          spec: {
            height: 158,
            data: { values: [
              { day: 1, event: "Lifted off", phase: "Earth" },
              { day: 2, event: "Burn toward Moon", phase: "Outbound" },
              { day: 6, event: "Lunar flyby", phase: "Moon" },
              { day: 10, event: "Pacific splashdown", phase: "Earth" },
            ] },
            mark: { type: "point", filled: true, size: 190, opacity: 1 },
            encoding: {
              x: { field: "day", type: "quantitative", title: "April day", scale: { domain: [0.5, 10.5], nice: false }, axis: { values: [1, 2, 4, 6, 8, 10], format: "d" } },
              y: { field: "event", type: "nominal", title: null, sort: { field: "day" }, axis: { labelLimit: 150 } },
              color: { field: "phase", type: "nominal", scale: { domain: ["Earth", "Outbound", "Moon"], range: ["#337c83", "#795ba7", "#b9642d"] }, legend: null },
              tooltip: [{ field: "event", title: "Milestone" }, { field: "day", title: "April day" }],
            },
          },
        } }],
        after: `[Explore NASA's photos and video from each phase](${artemis}).`,
      },
    ],
    followup: "The April 2 engine burn put Orion on course for the Moon. The crew flew around it on April 6 and returned to the Pacific on April 10. NASA's linked recap includes the Earthset photograph from the flyby.",
  },
  {
    id: 805,
    title: "Brief the Rise of U.S. Grid Batteries",
    summary: "An incoming email becomes a sourced briefing, a chart and a reply ready for review.",
    email: {
      mid: 88005, rid: 89005, who: "Maya Chen", from: "maya.chen@example.com",
      subject: "Can you check the battery figures for the grid briefing?",
      body: "Hi Dana, I’m updating the grid storage slide before our planning review. Can you use EIA to check what the U.S. had at the end of 2025 and how much came online in the first half of 2026? I’d like one chart and a plain-English caption. Please flag anything that’s still a projection. Thanks, Maya",
      draft: `Hi Maya,\n\nEIA reports 43.6 GW of operating utility-scale battery power capacity at the end of 2025 and 8.3 GW of additions through June 2026. That brings the total to roughly 52 GW, with additions equal to about 19% of the starting fleet.\n\nFor the slide, label the units GW of nameplate power capacity. GWh would measure the energy the fleet can store. I’d leave planned additions out of the operating-capacity bar and mention them separately if needed.\n\nSource: ${storage}\n\nDana`,
    },
    turns: [
      {
        tools: [
          ["web_search", { query: "EIA U.S. utility-scale battery storage capacity December 2025 June 2026" },
            "EIA’s August 7 article cites its Preliminary Monthly Electric Generator Inventory. It reports 43.6 GW operating at year-end and 8.3 GW of first-half additions."],
          ["Bash", { command: 'python -c "print(round(43.6 + 8.3, 1), round(100 * 8.3 / 43.6, 1))"' }, "51.9 19.0"],
        ],
        answer: "I found the source for Maya’s slide. **Operators added 8.3 GW in six months.** That builds on 43.6 GW at the end of 2025, taking U.S. utility-scale battery power capacity to nearly 52 GW by June 2026. The additions were roughly 19% of the end-of-2025 base.\n\nThe same EIA article reports projects that operators plan to bring online later. I kept those separate so the slide reflects the fleet that was operating at the June cutoff.",
        views: [{ type: "stats", props: { title: "U.S. utility-scale batteries", items: [
          { label: "End of 2025", value: "43.6 GW" }, { label: "First-half additions", value: "+8.3 GW" }, { label: "June 2026", value: "≈52 GW" },
        ] } }],
        after: `[EIA utility-scale battery capacity and generator inventory](${storage}). Percent calculated as 8.3 ÷ 43.6.`,
      },
      {
        prompt: "Pull out the line we could accidentally misread as operating capacity. If we mention it, give me a short caveat.",
        answer: "**EIA reported another 14 GW planned for the second half of 2026.** That number reflects operators’ plans as reported in August. I’d keep it out of the June bar and use this footnote if the review asks for it.\n\n*Operators reported plans for 14 GW of additional utility-scale batteries in the second half of 2026. Plans may change before projects enter service.*",
        views: [{ type: "table", props: { title: "What belongs on the slide", columns: ["Figure", "Status", "Placement"], rows: [
          ["43.6 GW", "Operating at year-end 2025", "Baseline bar"], ["8.3 GW", "Came online through June 2026", "Additions segment"], ["14 GW", "Reported plans for the second half", "Optional footnote"],
        ] } }],
        after: `[EIA inventory and reported plans](${storage}).`,
      },
      {
        prompt: "Make the briefing chart. Show which part is the existing fleet and which part was added, and give me a caption that explains what we're measuring.",
        answer: "**Caption:** The U.S. entered 2026 with 43.6 GW of utility-scale battery capacity. Operators added another 8.3 GW in the first half of the year. GW measures how much power the batteries can deliver at once. To compare how long they can deliver it, look for energy capacity in GWh.",
        views: [{ type: "plot", props: {
          title: "From 43.6 GW to nearly 52 GW",
          spec: {
            height: 118,
            data: { values: [
              { period: "Dec 2025", capacity: 43.6, fleet: "Existing fleet", order: 0 },
              { period: "Jun 2026", capacity: 43.6, fleet: "Existing fleet", order: 0 },
              { period: "Jun 2026", capacity: 8.3, fleet: "2026 additions", order: 1 },
            ] },
            mark: { type: "bar", cornerRadiusEnd: 5, size: 28 },
            encoding: {
              y: { field: "period", type: "nominal", sort: ["Dec 2025", "Jun 2026"], title: null },
              x: { field: "capacity", type: "quantitative", title: "Nameplate power capacity · GW", scale: { domain: [0, 55] }, axis: { tickCount: 6 } },
              color: { field: "fleet", type: "nominal", title: null, scale: { domain: ["Existing fleet", "2026 additions"], range: ["#397b7c", "#d88c44"] }, legend: { orient: "bottom" } },
              order: { field: "order", type: "quantitative" },
              tooltip: [{ field: "fleet", title: "Fleet" }, { field: "capacity", type: "quantitative", title: "GW", format: ".1f" }],
            },
          },
        } }],
        after: `[EIA's published figures](${storage}). The stacked bar sums rounded published figures, giving 51.9 GW.`,
      },
      {
        prompt: "Draft a reply on Maya’s email thread. Give her the two numbers, a slide-ready label, and the source.",
        answer: "I drafted a reply using the same numbers and June cutoff as the chart. It gives Maya the capacity label to paste into the slide and a sentence explaining what to do with planned additions. The draft is ready for your review.",
        views: [],
        after: "Send records a simulated approval here. No email leaves the demo.",
      },
    ],
    followup: "Use 43.6 GW as the starting fleet and 8.3 GW for the first-half additions. That is about 19% relative to the starting fleet. These are power ratings, so use GWh for a question about energy stored.",
  },
  {
    id: 806,
    title: "Plan a Node.js 20 to 24 Upgrade",
    summary: "Pick an upgrade target from the release calendar and leave a rollout the team can use.",
    turns: [
      {
        prompt: "Our service is still on Node.js 20. Based on the published support calendar, pick an upgrade target for a team that values a conservative rollout.",
        answer: "**Target Node.js 24.** Node 20 reached end of life on April 30, 2026. Node 24's scheduled support runs through April 30, 2028, a year beyond Node 22. Node 26 is also an LTS release. For this rollout, Node 24 gives the team a supported line with a longer period for its dependency ecosystem to mature.",
        views: [{ type: "table", props: { title: "Release lines at a glance", columns: ["Node.js", "Scheduled EOL", "Decision"], rows: [
          ["20", "Apr 30, 2026", "Replace"], ["22", "Apr 30, 2027", "Shorter runway"], ["24", "Apr 30, 2028", "Target"], ["26", "Apr 30, 2029", "Evaluate separately"],
        ] } }],
        after: `[Node.js Release Working Group schedule](${nodeSchedule}). The upgrade target is a recommendation for the stated rollout preference.`,
      },
      {
        prompt: "What could fail in the first hour of the migration? Give the engineer a check order that will actually narrow it down.",
        answer: "**Separate an install failure from a runtime failure.** First confirm the same lockfile installs under Node 24 in a clean environment. If it fails, start with packages that build native code or run install scripts. If it installs but the process fails to boot, compare startup flags and environment configuration. If boot succeeds, exercise the service’s highest-traffic request path and a database round trip.\n\nRecord the exact version, command and first failing check before changing dependencies. That gives the next engineer a reproducible place to start.",
        views: [],
        after: "Treat the runtime move and any dependency upgrades as separate changes wherever the lockfile allows. That makes a failed canary easier to diagnose.",
      },
      {
        prompt: "Turn that into a handoff for the engineer. What do they check before changing the production runtime, and when should they roll back?",
        answer: "**Start in CI.** Pin an exact Node 24 release, reinstall dependencies, and run the existing test suite and production build. Then run a staging smoke test for startup, database access, and the critical request path. Keep the previous deployment artifact ready for rollback while validating the canary.",
        views: [{ type: "plot", props: {
          title: "Upgrade gates before broad rollout",
          spec: {
            height: 132,
            encoding: {
              x: { field: "stage", type: "quantitative", scale: { domain: [-0.46, 4.66] }, axis: null },
              y: { field: "route", type: "quantitative", scale: { domain: [-1.45, 1.45] }, axis: null },
            },
            layer: [
              {
                data: { values: [
                  { stage: 0, route: 0, nextStage: 3, nextRoute: 0 },
                  { stage: 3, route: 0, nextStage: 4, nextRoute: 0.8 },
                  { stage: 3, route: 0, nextStage: 4, nextRoute: -0.8 },
                ] },
                mark: { type: "rule", color: "#84979b", strokeWidth: 2 },
                encoding: { x2: { field: "nextStage" }, y2: { field: "nextRoute" } },
              },
              {
                data: { values: [
                  { stage: 0, route: 0, label: "Pin version", result: "Check" },
                  { stage: 1, route: 0, label: "CI", result: "Check" },
                  { stage: 2, route: 0, label: "Staging", result: "Check" },
                  { stage: 3, route: 0, label: "Canary", result: "Check" },
                  { stage: 4, route: 0.8, label: "Expand", result: "Pass" },
                  { stage: 4, route: -0.8, label: "Roll back", result: "Fail" },
                ] },
                layer: [
                  { mark: { type: "point", filled: true, size: 128, opacity: 1 }, encoding: {
                    color: { field: "result", type: "nominal", scale: { domain: ["Check", "Pass", "Fail"], range: ["#426b8a", "#397b64", "#b45e30"] }, legend: null },
                    tooltip: [{ field: "label", title: "Step" }],
                  } },
                  { mark: { type: "text", dy: -14, fontSize: 11 }, encoding: { text: { field: "label" } } },
                ],
              },
            ],
          },
        } }],
        after: "Expand only once startup, errors, and latency meet the service's existing thresholds. If any threshold fails, restore the prior build and record the failing check before another attempt. The rollout is a plan for the next engineer.",
      },
    ],
    followup: "Start with the Node 24 CI build and an exact runtime pin. Then compare staging and canary results with the service's existing thresholds. Keep the previous deployment artifact ready until the canary clears.",
  },
];
