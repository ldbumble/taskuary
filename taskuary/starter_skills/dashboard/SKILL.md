---
name: dashboard
description: "Use when building an interactive dashboard, KPI overview or recurring visual report inside a task."
---

# Build a dashboard in the task

Build it as a native view with Taskuary’s `show` tool: it draws in the conversation at full width and its controls work at once. Start with the decision. What changed, where is it concentrated, and what needs attention?

## Establish the numbers

Identify the source, reporting window, timezone, row grain and refresh time. Check completeness, duplicates, units and denominators. Distinguish missing data from zero and a partial period from a completed one. Compare equivalent windows. Surface exclusions where they affect a decision. Use only authorized data and minimize identifiable details.

## Compose one view

- Lead with the finding. Pair two to four headline numbers with a target, trend or comparable period. Indicate whether a rise helps.
- Follow with a time series and a ranked breakdown where supported. Give exceptions a short actionable table.
- Give each control an observable result and a clear scope. Verify two numbers against the source.

## Show it, and revise it in place

The view carries the numbers; your reply under it says only what they mean, in a sentence or two, never the figures again.

Pass the view to `show` as arguments, with an `id`. Controls set `state`; a `$expr` in a stat, a table cell or a chart point reads it, so filters and toggles are native. A chart of several series is a `plot`: a Vega-Lite spec whose own selections highlight and filter, so its legend can hide a series. The `show` guide lists every element. A fictional example:

```json
{"id":"capacity","title":"Available hours","root":"view","state":{"site":"North"},"elements":{
"view":{"type":"grid","props":{"cols":1},"children":["site","hours","compare","detail"]},
"site":{"type":"select","props":{"label":"Location","options":["North","South"],"value":"site"}},
"hours":{"type":"stats","props":{"items":[{"label":"Hours available","value":{"$expr":"site == 'North' ? 24 : 16"}},{"label":"Open shifts","value":{"$expr":"site == 'North' ? 3 : 2"}}]}},
"compare":{"type":"chart","props":{"title":"Hours this week and next","kind":"bar","points":[{"label":"This week","value":{"$expr":"site == 'North' ? 24 : 16"}},{"label":"Next week","value":{"$expr":"site == 'North' ? 20 : 18"}}]}},
"detail":{"type":"table","props":{"columns":["Site","Open shifts","Hours"],"rows":[["North",3,24],["South",2,16]]}}
}}
```

To change a dashboard - another filter, another chart, a corrected number - call `show` again with the same `id` and the whole revised view. It is redrawn where it stands; a new `id` or a file is a second card.

A self-contained HTML page (`show` with `files`) is only for an interaction no native element can express. It cannot fetch fresh rows: embed its data and scripts, with no external dependencies or credentials.

## Repeat the result

When asked to schedule, check existing routines first. Capture the repeatable read, relative dates, calculations, layout, failure handling and cadence. For browser collection, enable browser access in the routine proposal. Rebuild the view from fresh data each run, and flag stale data if collection fails. For a supported repeatable data source, the Reports dashboard editor also supports scheduled refresh and drill-down. Confirm the saved schedule before claiming automation.
