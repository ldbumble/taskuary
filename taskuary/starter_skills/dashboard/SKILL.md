---
name: dashboard
description: "Use when building an interactive dashboard, KPI overview or recurring visual report inside a task."
---

# Build a dashboard in the task

Start with the decision. What changed, where is it concentrated, and what needs attention? Deliver the working view in this conversation. A standalone file is optional unless requested.

## Establish the numbers

Identify the source, reporting window, timezone, row grain and refresh time. Check completeness, duplicates, units and denominators. Distinguish missing data from zero and a partial period from a completed one. Compare equivalent windows. Surface exclusions where they affect a decision. Use only authorized data and minimize identifiable details, including hidden rows and exports.

## Compose one responsive view

- Lead with the finding. Pair two to four headline numbers with useful context such as a target, trend or comparable period. Indicate whether a rise helps.
- Follow with a time series and ranked breakdown where supported. Give exceptions a short actionable table. Label series directly. Use one accent and reserve warning colors for meaningful exceptions. Keep labels readable on a narrow canvas.
- Give each interaction an observable result. Keep filter scope clear, provide a reset, and show an empty state. Verify two numbers against the source and exercise the controls when possible.

## Render in chat

Use Taskuary’s `show` tool. Pass the view as arguments. Reuse its id when revising. Combine grid, stats, chart, table and controls. The following fictional example binds a site selector to two metrics. The comparison and detail cover both sites.

```json
{"id":"capacity","title":"Available hours","root":"view","state":{"site":"North"},"elements":{
"view":{"type":"grid","props":{"cols":1},"children":["site","hours","compare","detail"]},
"site":{"type":"select","props":{"label":"Location","options":["North","South"],"value":"site"}},
"hours":{"type":"stats","props":{"items":[{"label":"Hours available","value":{"$expr":"site == 'North' ? 24 : 16"}},{"label":"Open shifts","value":{"$expr":"site == 'North' ? 3 : 2"}}]}},
"compare":{"type":"chart","props":{"title":"Available hours by site","kind":"bar","points":[{"label":"North","value":24},{"label":"South","value":16}]}},
"detail":{"type":"table","props":{"columns":["Site","Open shifts","Hours"],"rows":[["North",3,24],["South",2,16]]}}
}}
```

For custom interactions beyond native controls, present self-contained HTML through `show` with `files`. Embed the permitted data and scripts. The preview cannot fetch fresh rows. Avoid external dependencies, credentials and decorative buttons.

## Repeat the result

When asked to schedule, check existing routines first. Capture the repeatable read, relative dates, calculations, layout, failure handling and requested cadence. For browser collection, link the appropriate navigation skill and enable browser access in the routine proposal. Rebuild the view from fresh data each run. Preserve the previous good result and flag stale data if collection fails. For a supported repeatable data source, the Reports dashboard editor also supports scheduled refresh and drill-down. Confirm the saved schedule before claiming automation.
