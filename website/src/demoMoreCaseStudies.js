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
    summary: "Turn EIA numbers into one defensible chart for an energy briefing.",
    turns: [
      {
        prompt: "Use EIA's battery inventory to explain how much utility-scale battery capacity the U.S. added in the first half of 2026. Put the growth in context for a general audience.",
        answer: "**Operators added 8.3 GW in six months.** That builds on 43.6 GW at the end of 2025, taking U.S. utility-scale battery power capacity to nearly 52 GW by June 2026. The additions were roughly 19% of the end-of-2025 base.",
        views: [{ type: "stats", props: { title: "U.S. utility-scale batteries", items: [
          { label: "End of 2025", value: "43.6 GW" }, { label: "First-half additions", value: "+8.3 GW" }, { label: "June 2026", value: "≈52 GW" },
        ] } }],
        after: `[EIA utility-scale battery capacity and generator inventory](${storage}). Percent calculated as 8.3 ÷ 43.6.`,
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
