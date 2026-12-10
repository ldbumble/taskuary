# The chat is a pipe for the agent's words (core-pipe, 2026-12-10)

The owner, 2026-12-10: "never reinterpret or mess with agent output ... You can add links to what the canvas shows". What an agent says, on
every road (ACP stream, trace stream for Claude CLI / Codex JSONL / API loop, an answer filed, an answer comment), is stored once and served
byte for byte. Pinned by `tests/test_chatlog.py::test_what_the_agent_said_is_stored_once_and_served_byte_for_byte` (4 roads; all 4 failed
before) and `website/test/localPaths.test.mjs` "a task's chat draws the agent's words as written ..." (failed before: fence rewritten).

| where | transform | now |
|---|---|---|
| conversation.py `_said` / `said_once` / `_lead` | dropped a message said before, cut a repeated opener, re-split paragraphs (`\n  \n` -> `\n\n`) | deleted |
| chatlog.py `pushed` | re-ran the opener dedupe against earlier steps | deleted |
| general.py `_trace_detail` | cut a trace road's words at 1,600 chars | words whole (tool lines still bounded) |
| conversation.py `acp_of_trace` | cut words at SAID_N (20,000) | words whole |
| general.py `_drafts_hidden` | rewrote `--reply ...` inside the agent's words | tool lines only |
| general.py `_file` / `_split`, selfclose `without_draft`, `DRAFTED` | cut a letter it wrote out (or the whole answer -> a canned line) where a card held it; the final answer then differed from the stream | deleted |
| sessionrecord.py | cut said/his lines at SAID_N / YOU_N | `_whole` (thoughts still cut; never drawn) |
| md.jsx + localPaths `linkPaths`, taskOutputs `codeLocalPaths`, skillLinks `linkSkills`, mdText `linkRefs` | rewrote the source text into markdown links / code spans - inside code fences too | deleted; one remark plugin (`remarkLinked`) adds links on the parsed tree, text nodes only, words unchanged |
| agentSteps.js `QUICK_RAW` | hid words that began like a JSON object | deleted |
| selfclose.for_screen `_REPLY_RE` / `_REPLY_UNCLOSED`, agentMarkers.js REPLY | cut a reply block's letter from the stream (the filed answer kept it) | tags only; the letter stays |
| conversation.clean / selfclose.for_screen, asked_inline, `_unsummarized`, turnend.file | strip Taskuary's own `[[TASKUARY-...]]` markers | kept (allowed) |
| conversation.uncited, taskOutputs.plainCitations | strip a provider's citation markers | kept - see below |
| conversation.unsaid / chatlog.said_rest | the filed answer minus paragraphs the stream already said | kept: identical words only, so nothing is said twice; with the general road's rewrite gone it no longer adds a differing copy |
| agentSteps.js RETRY | folds Taskuary's own "Can't reach Claude's servers" lines | kept (not agent words) |
| chatlog.read: a said step equal to the turn's fail line | dropped as the failure said twice | kept - see below |
| TaskPage.jsx `outputRefs` | a closed section tab's 240-char preview line | kept (a preview, not the chat) |

Lines: source +93 / -157 (taskuary/*.py, website/src); tests +111 / -131; taskuary/web rebuilt. Not run locally: the full suites (CI); tests/test_acp_road.py has 5 failures on the base too (curl cases), unchanged.

## Needs the owner's word

1. A letter the agent writes out in its answer (or inside a reply block) AND files as a card now shows in both places (it was cut). That is what
   "never hide words because a card exists" says, but docs/AGENT-DESIGN.md pillar 6 still reads "never repeated in prose" - one should change.
2. The marker protocol (`[[TASKUARY-REPLY/DRAFT/ASK/SHOW/TICK/WITHDRAW/DONE]]`) is still told to sessions without Taskuary's tools
   (general.marker_lines, terminal ASK_LINE). Deleting it needs those sessions to get tools; not done here.
3. Provider citation markers (Codex `cite...`, `【3†source】`, `:codex-file-citation{}`) are still stripped/turned into a file name.
   They are the provider's syntax, not words - keep, or draw raw?
4. The failure line: a said step identical to the turn's failure text is drawn once, as the failure.
5. agentMarkers.dropEcho still drops a progress-box paragraph that repeats the answer (the Assistant's pane); left for a separate look.
