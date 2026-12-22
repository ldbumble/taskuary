---
name: dashboard
description: "Use when building an interactive dashboard, KPI overview or recurring visual report inside a task."
---

# Build a dashboard in the task

Build it as a native view with Taskuary’s `show` tool: it draws in the conversation at full width and its controls work at once. Start with the decision. What changed, where is it concentrated, and what needs attention?

## Establish the numbers

Identify the source, reporting window, timezone, row grain and refresh time. Check completeness, duplicates, units and denominators. Tell missing data from zero, a partial period from a complete one. Compare equivalent windows. Use only authorized data and minimize identifiable details.

## Compose one view

- Lead with the finding. Pair two to four headline numbers with a target, trend or comparable period. Indicate whether a rise helps.
- Follow with a time series and a ranked breakdown where supported. Give exceptions a short actionable table.
- Give each control an observable result and a clear scope. Verify two numbers against the source.

## Show it, and revise it in place

The view carries the numbers; your reply says what they mean, never the figures again.

Pass the view to `show` as arguments, with an `id`. A `select` with a `column` filters every element drawn from rows with that column, and `count()` and `sum()` in a stat or a chart point follow it. Other controls set `state`, which a `$expr` reads. A chart of several series is a `plot`: a Vega-Lite spec whose own selections highlight and filter, so its legend can hide a series. The `show` guide lists every element. A fictional example:

```json
{"id":"capacity","title":"Available hours","root":"view","state":{"site":"North"},"elements":{
"view":{"type":"grid","props":{"cols":1},"children":["site","hours","compare","detail"]},
"site":{"type":"select","props":{"label":"Location","column":"Site","value":"site"}},
"hours":{"type":"stats","props":{"items":[{"label":"Hours available","value":{"$expr":"sum(this_week)"}},{"label":"Open shifts","value":{"$expr":"sum(open_shifts)"}}]}},
"compare":{"type":"chart","props":{"title":"Hours this week and next","kind":"bar","points":[{"label":"This week","value":{"$expr":"sum(this_week)"}},{"label":"Next week","value":{"$expr":"sum(next_week)"}}]}},
"detail":{"type":"table","props":{"columns":["Site","Open shifts","This week","Next week"],"rows":[["North",3,24,20],["South",2,16,18]]}}
}}
```

To change a dashboard - another filter, another chart, a corrected number - call `show` again with the same `id` and the whole revised view. It is redrawn where it stands; a new `id` or a file is a second card.

A self-contained HTML page (`show` with `files`) is only for an interaction no native element can express. It cannot fetch fresh rows: embed its data and scripts, with no external dependencies or credentials.

## Repeat the result

When asked to schedule, check existing routines first. Capture the repeatable read, relative dates, calculations, layout, failure handling and cadence. For browser collection, enable browser access in the routine proposal. Rebuild the view from fresh data each run, and flag stale data if collection fails. For a supported repeatable data source, the Reports dashboard editor also supports scheduled refresh and drill-down. Confirm the saved schedule before claiming automation.
