# The Knowledge base card: one knowledge base, many sources

The owner, 2026-12-13: "do we have cards for outside knowledge bases? we need a card so i can build knowledge base and it will be
system tool".

## What was there

- The **Knowledge base** card (`knowledge.py`, type `knowledge`) indexed local folders and SharePoint library folders into an FTS5 index
  in Taskuary's own SQLite (optional semantic search: `kbembed.py`). Agents searched it with `search_knowledge`; `knowledge.block()`
  quoted the passages that bear on a thread into drafts and task context as data.
- Google Drive, OneDrive, Box, Notion and Obsidian were connections with a working read (`<type>_read`: `apireads.py`, `obsidian.py`),
  and nothing indexed any of them. Dropbox and Atlassian (Confluence) are MCP servers in his agent CLI: that CLI reads them, Taskuary
  holds no read of its own, so they are not sources here.
- Nothing could be put *into* the knowledge base: it indexed only what lived elsewhere.
- The **Company Hub** (`handbook.py`) holds short discoveries and ideas written by people and agents, voted on and retired by vote. It is
  not a document store: entries are capped at 700 characters and moderated. It was searched by its own tool (`hub_search`) only.

## REPORT

### What was built

1. **One index, many sources.** The card's `connected` setting names folders and pages of his document connections as `type:path`
   (`google_drive:Policies, notion:Team wiki`). Each is walked through that connection's own read - `apireads.call` with its own sign-in,
   base and read-only rule; `obsidian.notes` for the vault - never a client of its own. Google Docs, Sheets and Slides are read as the
   text Drive exports; Notion pages as their blocks' text, every page under the chosen one its own document. `apireads.call` gained
   `raw` for a file's bytes; where a vendor answers a download with a 302 (Graph, Box), that one address is fetched with no key on it.
   `knowledge.reindex` stays the one road (the card's Reindex now, the `kb_reindex` report).
2. **Not connected is said, with the way on.** A source whose connection is not connected reads nothing: reindex names it with its
   Connect (`#connector=<type>`) and indexes the other sources; `knowledge.standing` marks it; the card draws Connect beside it.
3. **He can add to it.** `knowledge.add` keeps a file or a note in the knowledge base's own folder (`<home>/knowledge/<card>`) and indexes
   it at once; the same path again replaces it; a path out of the folder, or a kind it cannot read, is refused and nothing is kept. The
   card's **Add a file** (`POST /api/knowledge/add`) and an agent's `kb_add` take that one road. It writes only Taskuary's own store, so
   it is in `scopes.OWN_STORE` and runs with no card (locked rule 9); every write to an outside service stays a card. `kb_add` is a
   registry executor, so it is a generated system tool (`systemtools`) found through `find_tools` - no hand-written tool, no prompt words.
4. **A system tool over everything known.** `search_knowledge` (and the `kb_search` report) covers every source and the Hub's live
   entries, each hit naming its source (`folder:...`, `google_drive:Policies`, `added:`, `hub:<topic>`). It answers in the one shape:
   done (the hits), not done (nothing matched; a source it could not read, with its Connect), next. A miss still brings back the same
   words from his saved mail, as before. `knowledge.block()` (what drafts and prompts are handed) is unchanged: the Hub keeps its own block.
5. **The card.** "What it reads" lists each source with its document count, or Connect; "From your connections" lists each document
   connection - connected, with the folders or pages it lists through its catalogue `lists` read (Notion's was added; `suggest._at` now
   reads a list index), picked with one press each; not connected, with Connect. Add a file sits beneath.
6. **Memory (separate commit).** A task the owner closed with nothing sent on it - no reply out, no card pressed - is listed in
   `learning.gather`'s owner corrections as `closed_nothing_sent task<N>`, with its first mail's subject and sender, exactly as a Not for me
   is. Two such closes let the reflection learn "mail like this needs no reply from him". No new prompt words, no model call.

### What was folded or deleted

- SharePoint's own tree walk (its children paging, recursion and facet test) is gone: SharePoint and OneDrive share one Graph walk
  (`_graph`), and every drive-shaped source one recursion (`_tree`).
- The Hub is not a second knowledge store to search: `search_knowledge` reads its entries as one shelf of the knowledge base. It stays its
  own store because what it holds is moderated by vote, which a document index has no place for.
- Notes go into the knowledge base as `.md` files through `add`, not into a third store.

### What is left

- `hub_search` / `handbook_search` still exist beside `search_knowledge` (the Hub's pointer in a CLI session names `hub_search`). Folding
  them means changing what an agent is told; asked first.
- An added file has no Remove on the card yet; deleting it from `<home>/knowledge/<card>` and pressing Reindex drops it.
- Notion: only a page's top-level blocks are read (a toggle's children are not); a page is found by its exact title.
- Microsoft 365 files (shared with me) and Dropbox / Confluence are not sources: the first has no folder listing of its own, the others
  are read by his CLI's MCP server, not by Taskuary.
- The demo world seeds no documents into the index.

### How to try it on the demo world

1. `taskuary --demo`, then Connections -> **Knowledge base** (or open `#connector=knowledge`).
2. Under "From your connections" every document connection shows **Connect** - none is connected in the demo.
3. **Add a file**: pick any `.md`, `.txt` or `.docx`. The line beside the button says it is in the knowledge base, and "What it reads" shows
   "Added here - 1 document". (The demo lets this write: it lands in the demo's own home and index. Reindex stays shut there: it walks the
   host's folders.)
4. Type a question from that file in **Ask the knowledge base** - its passage comes back, naming `added:` as its source.

Tests: `tests/test_knowledge.py` (one per source kind through the real index - Google Drive, OneDrive, Box, Notion, Obsidian, added; the
tool across sources and the Hub; a source not connected answered with its Connect; nothing outside written, `kb_add` its own store),
`tests/test_demo.py` (the add allowed, Reindex shut), `tests/test_episodes.py` (a close with nothing sent in gather, one with a reply or a
press not).
