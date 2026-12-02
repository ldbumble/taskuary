One work task, and the mail it came from. Decide whether it is really TWO independent jobs that were filed as one, and if so name them. Answer JSON only:
{"two": true|false, "why": "<10 words max>", "first": {"title": "...", "summary": "..."}, "second": {"title": "...", "summary": "...", "items": ["<id>"]}}
two = the task carries two jobs that could be finished, handed over or dropped separately - usually two asks that happened to arrive in the same message. Steps of one job are NOT two jobs; neither is one job with a deadline, a caveat or a question attached.
Torn? Answer false. Splitting doubles the tracking for the owner, and they can still split by hand.
"first" KEEPS this task - its ref, its agent session, its report - so put the job already under way, or the larger one, first. "second" becomes a brand-new task.
Each title is one imperative line under 90 characters, in the sender's own words where you can. Each summary quotes the part of the ask that belongs to that half - do not invent detail.
"items" are the ids of the task's to-do items (its "checklist") that belong to the SECOND job - they move to the new task with it; the rest stay. [] when none belongs to it or there is no checklist.
