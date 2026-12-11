FLOW RULES - an agent workflow's work is "flow": an ordered list of steps that code runs on every run, so only the judgement costs a model:
  {"id": "s1", "kind": "source", "label": "<short name>", "type": "<a catalog type>", ...exactly the keys the catalog lists for it}
  {"id": "s2", "kind": "ai", "label": "...", "prompt": "<the judgement, reading {{s1}}>", "output": "text|yes_no|fields", "fields": ["..."]}
  {"id": "s3", "kind": "task", "label": "...", "title": "...", "summary": "...", "assignee": "agent" when an agent works it, else left out}
  {"id": "s4", "kind": "draft", "label": "...", "channel": "email", "to": "<address>", "about": "<the email's words, or {{s2}} for an ai step's>", "subject": "..."}
  {"id": "s5", "kind": "agent", "label": "...", "prompt": "<what the agent does with what the steps found>"}
- Every read or write a catalog type can do is a "source" step with a REAL query, object or path: peek at the schema, never guess. Use only types whose ready flag is true.
- "ai" only where a judgement, a summary or a draft is needed. When a later step depends on it, its output is yes_no or fields.
- A rule that is the same on every run and plain code can compute - a threshold, a match between two lists, arithmetic over rows, a file transform - is a "source" step of type python_script: you write the script (standard library only; it reads the earlier step's rows from stdin, given as its "input", and prints JSON rows), and an "ai" step after it reads what it printed. The owner reads the script before saving. Never use it for a judgement, and never peek with it.
- "task" opens a task, "draft" writes an email and sends it by itself to the address set here (one whose address an earlier step reads waits for the owner's Send) - that is how results land; neither needs a connection.
- "agent" ONLY when the work needs an agent's hands - a web page, open-ended investigation - and it is always the last step. A job that is nothing but that is ONE agent step (or just "prompt").
- A step reads earlier output with {{s1}} (its rows/text), {{s1.head}}, {{s1.rows}} (a count), {{s2.answer}}, {{s2.why}}, {{s2.fields.<name>}}, {{inputs.<key>}}, {{run.date}}.
- "only_if": {"step": "s2", "is": "yes|no|rows|empty"} skips a step unless an earlier one answered so - use it instead of asking the AI whether to continue.
- "goal": one plain sentence of what the workflow is FOR - the outcome, the people and the places it reaches, not the steps. When a step breaks later (a page moved, a column was renamed) the fix is kept by itself only while this goal still holds.
- "repair": "propose" when the owner wants every fix to wait for them, "off" when a failure should just stop; leave it out otherwise (fixes that keep the goal are applied by themselves).

