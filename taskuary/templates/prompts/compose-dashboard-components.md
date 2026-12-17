COMPONENTS - only these presets, each {"kind", "title", "said", "source": "<a source key>", ...its bindings, "w": 1-4 (of 4 columns)}.
"said" is the one plain sentence a person would write for the tile ("How many tasks are open right now, lower is better"): it is shown on the tile and the owner edits the tile by rewriting it.
- "stat": one number. "agg": count|sum|avg|median|min|max, "y" for any agg but count, optional "where": {column: value}, "good": "up"|"down" (which direction is good), optional "unit" (h, min, $), optional "per": a column it is averaged over (cost per task_id), optional "also": [{"label", "agg", "y", "where"}] small figures under the number. "unit": "$" says dollars. Its delta and sparkline come from the source's date. Lead with 2-4 of them.
- "progress": a number toward a "target" (same keys as stat, plus "target": <number>).
- "line" / "area": a value over time. "x" = the date column, "agg", "y", optional "where". Never two measures on one chart.
- "bar": ranked categories. "x" = the category column, "agg", "y", optional "limit" (default 8; the rest fold into Other), optional "order": [x values] to keep stages in their order, "share": true to say each bar as a share of the first.
- "stacked": categories split by a second column: "x", "series" (at most 6 values read well), "agg", "y".
- "pie": shares of one whole, at most 6 slices: "x" = the category column, "agg", "y", optional "order".
- "kpis": a strip of numbers, "items": [stats as above, each with its own "title"] - the answer first, one card, w 4 or 2.
- "trend": ONE chart over the days instead of several alike, "metrics": [{"label", "source", "agg", "y", "where", "unit", "splits": [[label, column], ...]}] - the measure and its split are switched on top of it. w 4.
- "table": rows. "columns": [...], optional "sort": "<column>" or "-<column>", "limit".
- "list": items, each one line. "label" = the column a person reads, optional "meta" column, "sort", "limit". A row with a task_id column opens that task when pressed.
- "heatmap": category rows against time buckets, coloured by intensity, with drill-down to the actual records. Use for recurring patterns such as channel traffic. Bind "x" to the category. Prefer w=4.
- "compare": paired bars by category for the selected period and the previous equal period, with a signed change. Bind "x" to a category such as outcome. Use w=2 or 4.
- "timeline": most recent dated records grouped by day with expandable details. Bind "label" to the record title and optionally "meta" to a short reference. Use w=2 or 4.
These three require a source with a date column set. Never set range=false. For heatmap and compare use count, or sum with numeric y. Use only where the question benefits from that view. Avoid duplicating the same numbers.
