// A file the agent made for its task is a file the owner can open (taskOutputs.js): Codex's citation marker, the made-up
// /outputs/TQ-n/ link and a bare path into the task's folder each become a chip through /api/task-outputs; a path anywhere
// else stays plain text.
import test from "node:test";
import assert from "node:assert/strict";
import { carried, deliverables, family, forTurn, outputOf, outputRefs, outputRow, outputUrl, placeMade, plainCitations, shownOnce, turnFiles } from "../src/taskOutputs.js";

test("a bare path to a name with spaces is that whole file, not a file called by its first word (stress test 2026-11-02)", () => {
  const listed = [{ path: "Open tasks 2026-11-02.xlsx", name: "Open tasks 2026-11-02.xlsx", kind: "output" }];
  const text = "The Excel file is ready: **C:\\Users\\alex\\.taskuary\\scratch\\outputs\\TQ-0077\\Open tasks 2026-11-02.xlsx**\n\nYou have 4 open tasks.";
  const got = outputRefs(text, 77, listed);
  assert.deepEqual(got.files, ["Open tasks 2026-11-02.xlsx"]);
  assert.equal(got.text, "The Excel file is ready: **`Open tasks 2026-11-02.xlsx`**\n\nYou have 4 open tasks.");
  assert.deepEqual(outputRefs(text, 77).files, ["Open"]);   // without the listing the old cut stands - the page always passes it
});

test("a bold path keeps its bold outside the file's name (stress test 2026-11-02)", () => {
  const got = outputRefs("Saved: **C:/Users/alex/.taskuary/scratch/outputs/TQ-0077/report.xlsx**.", 77);
  assert.deepEqual(got.files, ["report.xlsx"]);
  assert.equal(got.text, "Saved: **`report.xlsx`**.");
});

test("a file the answer names and also showed is one card, open - the shown copy is not drawn again (stress test 2026-11-02)", () => {
  const shown = [{ id: 7, name: "desk.svg", kind: "shown" }, { id: 8, name: "chart.png", kind: "shown" }];
  const { isShown, rest } = shownOnce(["desk.svg"], shown);
  assert.equal(isShown("desk.svg"), true);
  assert.equal(isShown("notes.md"), false);
  assert.deepEqual(rest.map((p) => p.id), [8]);
  assert.deepEqual(shownOnce([], undefined).rest, []);
});

test("a picture shown twice in one turn is drawn once, the last showing (the walk, 2026-11-18)", () => {
  const shown = [{ id: 9, name: "Northwind ledger portal.png", kind: "shown" }, { id: 11, name: "Northwind ledger portal.png", kind: "shown" },
    { id: 12, name: "notes.md", kind: "shown" }];
  assert.deepEqual(shownOnce([], shown).rest.map((p) => p.id), [11, 12]);
});

const HOME = "C:/Users/alex/.taskuary/scratch/outputs";

test("Codex's citation marker becomes a chip and leaves the words", () => {
  const text = `I built the comparison.\n\n:codex-file-citation{path="${HOME}/TQ-0017/vendor comparison.xlsx" artifact_kind="workbook" purpose="output"}\n\nIt has two sheets.`;
  const got = outputRefs(text, 17);
  assert.deepEqual(got.files, ["vendor comparison.xlsx"]);
  assert.doesNotMatch(got.text, /codex-file-citation|artifact_kind/);
  assert.equal(got.text, "I built the comparison.\n\nIt has two sheets.");
});

test("the made-up /outputs/ link becomes a chip, its words kept and its dead address gone", () => {
  const got = outputRefs("Here it is: [Download the spreadsheet](http://127.0.0.1:7787/outputs/TQ-0017/vendor%20comparison.xlsx)", 17);
  assert.deepEqual(got.files, ["vendor comparison.xlsx"]);
  assert.equal(got.text, "Here it is: Download the spreadsheet");
  assert.doesNotMatch(got.text, /7787|\/outputs\//);
  assert.deepEqual(outputRefs("[x](/outputs/TQ-17/sub/a.csv)", 17).files, ["sub/a.csv"]);
});

test("a bare path into the task's folder becomes a chip under its own name", () => {
  const got = outputRefs(`Saved to ${HOME.replace(/\//g, "\\")}\\TQ-0017\\summary.pdf.`, 17);
  assert.deepEqual(got.files, ["summary.pdf"]);
  assert.equal(got.text, "Saved to `summary.pdf`.");
  assert.deepEqual(outputRefs(`file:///${HOME}/TQ-0017/a.png`, 17).files, ["a.png"]);
});

test("a path to another task, out of the folder, or anywhere else is plain text and never a chip", () => {
  const other = outputRefs(`[the file](http://127.0.0.1:7787/outputs/TQ-0018/x.xlsx) and :codex-file-citation{path="${HOME}/TQ-0018/y.xlsx"}`, 17);
  assert.deepEqual(other.files, []);
  assert.doesNotMatch(other.text, /\]\(|codex-file-citation/);         // not a link either: no click into a neighbour's file
  assert.match(other.text, /the file/);
  for (const bad of [`${HOME}/TQ-0017/../TQ-0018/x.xlsx`, `/outputs/TQ-0017/../../config.toml`, "C:/Windows/win.ini",
    `${HOME}/TQ-0017/a.xlsx:stream`, "https://example.com/outputs/TQ-0017/a.xlsx"])
    assert.equal(outputOf(bad, 17), null, bad);
  const plain = outputRefs("See [the site](https://northwind.example/report) and C:/Users/alex/Documents/notes.txt", 17);
  assert.deepEqual(plain.files, []);
  assert.equal(plain.text, "See [the site](https://northwind.example/report) and C:/Users/alex/Documents/notes.txt");
});

test("each file is chipped once, in the order it was named", () => {
  const got = outputRefs(`:codex-file-citation{path="${HOME}/TQ-0017/b.xlsx"}\n[b](/outputs/TQ-0017/b.xlsx) ${HOME}/TQ-0017/a.csv`, 17);
  assert.deepEqual(got.files, ["b.xlsx", "a.csv"]);
});

test("a chip resolves through the real route, and says so when the file is not there", () => {
  assert.equal(outputUrl(17, "sub/vendor comparison.xlsx"), "/api/task-outputs/17/sub/vendor%20comparison.xlsx");
  const listed = [{ id: "output:a.xlsx", path: "a.xlsx", name: "a.xlsx", url: "/api/task-outputs/17/a.xlsx", preview: "sheet", kind: "output" }];
  assert.equal(outputRow(17, "a.xlsx", listed), listed[0]);
  const gone = outputRow(17, "b.pdf", listed);
  assert.equal(gone.missing, true);
  assert.equal(gone.preview, "pdf");
  assert.equal(outputRow(17, "b.pdf", null).missing, false);              // listing not loaded yet: not called missing
});

// NOTHING PINNED AT THE CHAT'S FOOT (the owner, 2026-11-13): a file stood in a list under the whole conversation when no answer named it. A
// file is in the turn that was at work when it was written, as the work card is (landing.landingTurn); one no turn made is in no turn
test("a file the server placed nowhere goes to the turn at work when it was written; one no turn made is in no turn", () => {
  const T = (h, m, s = 0) => new Date(2026, 10, 13, h, m, s) / 1000, at = (h, m) => `2026-11-13 ${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:00`;
  const turns = [{ id: "t:a:0", answer: "comment-4", started: T(9, 0), ended: T(9, 5) },
    { id: "t:b:0", started: T(10, 0), ended: T(10, 4) }, { id: "t:c:0", started: T(11, 0), ended: null }];
  const listed = [{ path: "kept.xlsx", by: "comment-4", at: at(9, 2) },        // the server's own pick stands
    { path: "during.csv", by: null, at: at(10, 2) },                            // ...written while the second turn worked
    { path: "live.md", by: "comment-99", at: at(11, 3) },                       // ...an answer this list has not got: the turn at work now
    { path: "dropped in.pdf", by: null, at: at(10, 30) },                       // ...between turns: nobody's
    { path: "before.txt", by: null, at: at(8, 0) }];
  assert.deepEqual(placeMade(listed, turns).map((r) => [r.path, r.by]),
    [["kept.xlsx", "comment-4"], ["during.csv", "t:b:0"], ["live.md", "t:c:0"], ["dropped in.pdf", null], ["before.txt", null]]);
  // ...and turnFiles draws each where that turn names it, and nowhere else
  const placed = placeMade(listed, turns), words = "The rows are in `during.csv`.";
  assert.deepEqual(turnFiles({ listed: placed, id: "t:b:0", words, tid: 17 }).map((f) => f.path), ["during.csv"]);
  assert.deepEqual(turnFiles({ listed: placed, id: "t:c:0", words, tid: 17 }), []);
  assert.deepEqual(placeMade(undefined, turns), []);
});

test("the chat draws no list of files at its foot - a file is in its turn or in the task's files", async () => {
  const src = await import("node:fs").then((fs) => fs.readFileSync(new URL("../src/GeneralWorkspace.jsx", import.meta.url), "utf8"));
  assert.ok(!/<PublishedPages pages=\{published\}/.test(src), "no PublishedPages under the conversation");
  assert.ok(!/uncited\(/.test(src), "no list of the files no answer names");
  assert.match(src, /listed: placeMade\(data\?\.outputs, turnsNow\)/);
});

test("anywhere else a citation is shown, it reads as the file's name", () => {
  assert.equal(plainCitations(`Done: :codex-file-citation{path="${HOME}/TQ-0017/a.xlsx" artifact_kind="workbook"}`), "Done: `a.xlsx`");
});

// ONE OF EACH (the owner, 2026-10-28: "it looks like it created a million attachments"): nine versions of one workbook, its helper script,
// its log and a temp file: the workbook is listed once - the newest - with eight earlier versions behind it
// ...AND NOTHING IT MADE IS HIDDEN (the owner, 2026-11-15: "anything an agent creates should not be hidden of course"): the script, the log
// and the file in tmp/ are in the list too, each as itself - no list of extensions or folder names folds a file away
test("v1..v9 list once with 8 earlier versions, and every other file it made is listed too", () => {
  const at = (i) => `2026-10-27 10:${String(i).padStart(2, "0")}:00`;
  const rows = [...Array(9)].map((_, i) => ({ kind: "output", name: `pricing comparison v${i + 1}.xlsx`, path: `pricing comparison v${i + 1}.xlsx`, at: at(i + 1) }))
    .concat([{ kind: "output", name: "build_sheet.py", path: "build_sheet.py", at: at(20) }, { kind: "output", name: "run.log", path: "run.log", at: at(21) },
      { kind: "output", name: "rates.csv", path: "tmp/rates.csv", at: at(22) }, { kind: "output", name: "summary.pdf", path: "summary.pdf", at: at(5) },
      { kind: "shown", name: "chart.png", created_at: at(3) }]);
  const got = deliverables(rows), { made } = got;
  assert.deepEqual(made.map((r) => r.name), ["rates.csv", "run.log", "build_sheet.py", "pricing comparison v9.xlsx", "summary.pdf", "chart.png"]);
  assert.deepEqual(Object.keys(got), ["made"], "there is no second list for what it made");
  const v9 = made.find((r) => r.name === "pricing comparison v9.xlsx");
  assert.equal(v9.earlier.length, 8);
  assert.equal(v9.earlier[0].name, "pricing comparison v8.xlsx");
  // the same rule as outputs.family
  assert.deepEqual(new Set(["Vendor pricing v9.xlsx", "vendor_pricing_final.xlsx", "vendor pricing (2).xlsx", "vendor-pricing-20261027-1530.xlsx",
    "drafts/vendor pricing draft.xlsx"].map(family)), new Set(["vendor pricing.xlsx"]));
  assert.equal(new Set(["budget 2025.xlsx", "budget 2026.xlsx", "region 1.csv", "region 2.csv"].map(family)).size, 4);
});

// WHAT IT HANDS OVER IS THE TURN'S, WHAT IT WORKED WITH IS THE TASK'S FILES (the owner's live task, 2026-11-25: "it should work through what it needs
// and action cards, not a bunch of artifacts"): two charts a script drew rode on two post cards, and stood again in the chat with a drafts file
test("a turn draws what it handed over - three workbooks one artifact - never the charts and drafts it only worked with", async () => {
  const out = (name, extra = {}) => ({ kind: "output", name, path: name, at: "2026-11-25 10:14:00", by: "comment-9", ...extra });
  const three = ["east.xlsx", "west.xlsx", "north.xlsx"].map((n) => out(n, { after: "comment-9" }));
  assert.deepEqual(turnFiles({ listed: three, id: "comment-9", words: "The three regions are ready.", tid: 17 }).map((f) => f.name).sort(), ["east.xlsx", "north.xlsx", "west.xlsx"]);
  assert.deepEqual(turnFiles({ listed: three, id: "comment-3", tid: 17 }), []);
  const { filesLabel } = await import("../src/taskOutputs.js");
  assert.equal(filesLabel(turnFiles({ listed: three, id: "comment-9", tid: 17 })), "3 workbooks");          // ...TurnFiles' one group
  // ...the TQ-1487 shape: two charts on two post cards, a drafts file and the script, none handed over - only the cards
  const worked = [out("valuation.png"), out("proceeds.png"), out("drafts.md"), out("charts.py")];
  const cards = carried([{ ReviewId: 1, post: { type: "x_post", image: "valuation.png" } }, { ReviewId: 2, post: { type: "reddit_post", image: "proceeds.png" } }]);
  assert.deepEqual(turnFiles({ listed: worked, id: "comment-9", words: "Queued two post cards.", tid: 17, skip: cards }), []);
  // ...BUT WHAT THE TURN HANDED OVER WITH `show` STAYS DRAWN (round 29a: a workbook show handed over, then attached to the reply card, vanished
  // from the turn while its step still said "Showed you" - and nothing drawn ever disappears, locked rule 10): a card's carrying it skips only
  // the files the turn did not hand over
  assert.deepEqual(turnFiles({ listed: worked.map((r) => ({ ...r, after: "comment-9" })), id: "comment-9", tid: 17, skip: cards }).map((f) => f.name).sort(),
    ["charts.py", "drafts.md", "proceeds.png", "valuation.png"]);
  // ...and no list of extensions, folders or names is left to decide it, on the page or the server
  const fs = await import("node:fs"), read = (p) => fs.readFileSync(new URL(p, import.meta.url), "utf8");
  for (const src of [read("../src/taskOutputs.js"), read("../src/PublishedPages.jsx"), read("../../taskuary/outputs.py")]) assert.doesNotMatch(src, /WORK_EXT|SCRIPT_EXT|WORK_DIR|WORK_NAME|isWorking|is_working|working file/);
});

test("an older version of a file a turn made is that file's history, not one more file in the turn", () => {
  const listed = [{ ...outputRow(17, "plan_v2.md"), by: "comment-3", at: "2026-11-13 10:02:00" }, { ...outputRow(17, "plan_v1.md"), by: "comment-3", at: "2026-11-13 10:01:00" }];
  const made = turnFiles({ listed, id: "comment-3", words: `Done: ${HOME}/TQ-0017/plan_v2.md`, tid: 17 });
  assert.deepEqual(made.map((r) => [r.path, r.earlier.map((e) => e.path)]), [["plan_v2.md", ["plan_v1.md"]]]);
});

// "TQ-0012 % Collected all-in-one v9.xlsx" is a real name an agent gave a workbook. A path on disk is its name as written - decoded, or
// cut at a '#', it named a file that is not there - while a link's target is a URL: decoded, its query and fragment cut first
test("a name with '%', '#' or an accent is the file it names, cited or linked", () => {
  for (const name of ["TQ-0012 % Collected all-in-one v9.xlsx", "Q3 #2 rates.csv", "Résumé – Gail Moreno.md", "100%25 done.txt"]) {
    const address = outputUrl(12, name).replace("/api/task-outputs/12/", "/outputs/TQ-0012/");
    assert.deepEqual(outputRefs(`:codex-file-citation{path="${HOME}/TQ-0012/${name}"}`, 12).files, [name], name);
    assert.deepEqual(outputRefs(`[it](${address})`, 12).files, [name], name);
    assert.deepEqual(outputRefs(`[it](http://127.0.0.1:7787${address}?x=1#top)`, 12).files, [name], name);
    assert.equal(decodeURIComponent(outputUrl(12, name).split("/").pop()), name);
  }
});

test("the task's folder and its files named bare become code spans the chat opens; code spans and other folders stay as written", () => {
  const B = String.fromCharCode(92), Q = String.fromCharCode(96), win = (...p) => p.join(B);
  const dir = win("C:", "Users", "alex", ".taskuary", "scratch", "outputs", "TQ-1348", "");
  const listed = [{ path: "Private balance audit.xlsx", name: "Private balance audit.xlsx" }];
  const { text, files } = outputRefs(`Files are in ${dir} :\n- Private balance audit.xlsx`, 1348, listed);
  assert.ok(text.includes(Q + dir + Q), text);
  assert.ok(text.includes(`- ${Q}Private balance audit.xlsx${Q}`), text);
  assert.deepEqual(files, ["Private balance audit.xlsx"]);
  // already in a code span: left exactly as it is, never wrapped twice
  const coded = `Files are in ${Q}${dir}${Q}.`;
  assert.equal(outputRefs(coded, 1348, []).text, coded);
  // another task's folder is not this task's link
  assert.ok(!outputRefs(`see ${win("C:", "x", "scratch", "outputs", "TQ-1349", "")} now`, 1348, []).text.includes(Q));
});

test("each turn shows the file as it made it; the newest turn the file itself (the owner, 2026-11-07: same file with revisions)", () => {
  const now = { id: "output:tools.md", path: "tools.md", name: "tools.md", kind: "output", url: "/api/task-outputs/8/tools.md", by: "comment-9" };
  const then = { ...now, id: "output:tools.md@3", url: "/api/task-outputs/8/tools.md?turn=3", turn: "comment-3", by: "comment-3" };
  const listed = [now], versions = [then];
  assert.deepEqual(forTurn(listed, versions, "comment-3"), [then]);              // turn 1 reads the copy it left
  assert.deepEqual(forTurn(listed, versions, "comment-9"), [now]);               // ...the newest turn the file as it is now
  assert.equal(forTurn(listed, undefined, "comment-3"), listed);
  const words = "Here is the comparison: `tools.md`";
  assert.deepEqual(turnFiles({ listed: forTurn(listed, versions, "comment-3"), id: "comment-3", words, tid: 8 }).map((f) => f.url), [then.url]);
  assert.deepEqual(turnFiles({ listed: forTurn(listed, versions, "comment-9"), id: "comment-9", words, tid: 8 }).map((f) => f.url), [now.url]);
  // ...and a file since deleted is still there under the turn that made it
  assert.deepEqual(forTurn([], versions, "comment-3"), [then]);
});

// RAW PATHS IN THE ANSWER (the product audit, 2026-11-08): the picture's whole path stood on a line of its own over its card, and a path in
// backticks came out as ```name```. A file's own line is its card; a path in backticks is its name in them
test("a line that is only one of the task's files goes, and a path in backticks keeps one pair", async () => {
  const { outputRefs: refs } = await import("../src/taskOutputs.js");
  const B = String.fromCharCode(92), at = (tid, f) => ["C:", "Users", "alex", "AppData", "home", "scratch", "outputs", `TQ-000${tid}`, f].join(B);
  const one = refs(`Here it is:\n${at(2, "banner.png")}\n\n**Before you post**`, 2, [{ path: "banner.png" }]);
  assert.deepEqual(one, { text: "Here it is:\n\n**Before you post**", files: ["banner.png"] });
  const two = refs("The PDF is at `" + at(4, "comparison.pdf") + "`, open it.", 4, [{ path: "comparison.pdf" }]);
  assert.equal(two.text, "The PDF is at `comparison.pdf`, open it.");
  assert.equal(refs("- `comparison.pdf`", 4, [{ path: "comparison.pdf" }]).text, "- `comparison.pdf`", "a list of files stays a list");
});

// A TABLE OR A PAGE OF WORDS AT ITS OWN HEIGHT (round 36: a 4-row CSV stood in the turn's fixed 360px file body, 221px of it blank): its lines,
// counted by the server, reserve its room while it loads - as tall as it is, never past the body, a long one capped as it always was
test("a short table holds its own rows' room, a long one the turn's file body, one with no count the body", async () => {
  const { linesFit, FILE_H } = await import("../src/taskOutputs.js");
  const short = linesFit({ lines: 5 }, "table"), px = Number(/(\d+)px\)$/.exec(short)?.[1]);
  assert.equal(short, `min(${FILE_H}, ${px}px)`);
  assert.ok(px > 120 && px < 160, `five rows are about 140px, not the 360px body: ${px}`);
  assert.ok(Number(/(\d+)px\)$/.exec(linesFit({ lines: 240 }, "table"))[1]) > 360, "a long one is capped by the body, as before");
  assert.match(linesFit({ lines: 3 }, "md"), /^min\(/);
  assert.equal(linesFit({ name: "old.csv" }, "table"), null, "no count: the fixed body holds it, as before");
  assert.equal(linesFit({ lines: 9 }, ""), null, "only a table or a page of words is sized by its lines");
});

// A PICTURE AT ITS OWN SHAPE (the design round, 2026-11-18; the owner: "images should be able to render however the agent wants it or make sense
// to show"): every picture in a turn was squeezed into one fixed height - "make it bigger" drew a square half the chat's width. Its pixels reserve
// its real room before it loads, as wide as it is and never wider than the chat; one with none known keeps the fixed room, so nothing jumps
// ...AND A VIDEO TOO (the owner, 2026-11-23: an upright video stood full width, letterboxed in a 16:9 frame): an upright one is as narrow as its
// shape at the height cap, its card hugging it in the turn's reading column - never the chat's whole width
test("a turn's picture or video draws at its own shape, an upright one upright, its card hugging it", async () => {
  const { mediaFit, MEDIA_H } = await import("../src/taskOutputs.js");
  const up = mediaFit({ dims: [720, 1280] }), wide = mediaFit({ dims: [1280, 720] });
  assert.equal(up.media.aspectRatio, "720 / 1280");
  assert.equal(up.media.width, `min(100%, min(720px, calc(${MEDIA_H} * 720 / 1280)))`, "as wide as its height cap allows, never 100% of the card");
  assert.equal(up.box.width, `min(100%, var(--tq-turn-item), max(260px, min(720px, calc(${MEDIA_H} * 720 / 1280))))`, "its card hugs it");
  assert.equal(wide.media.aspectRatio, "1280 / 720");
  assert.match(wide.box.width, /var\(--tq-turn-item\)/, "a landscape one fills the turn's column, not the chat");
  assert.equal(mediaFit({ name: "old.png" }), null);
  const fs = await import("node:fs"), src = (f) => fs.readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
  assert.match(src("TurnFiles.jsx"), /style=\{mediaFit\(f\)\?\.box\}/);
  assert.match(src("PublishedPages.jsx"), /mediaFit\(page\)\?\.media/, "the player takes the video's own shape");
  assert.doesNotMatch(src("PublishedPages.jsx"), /aspectRatio: "16 \/ 9"/, "no fixed 16:9 frame");
});

// ONE FRAME, ONE WIDTH FOR WHAT A TURN SETS DOWN (the owner, 2026-11-23: "make the card only use up the left side"; "white border raised like it
// does after you click send"): every card - waiting, sent, an act's result, a bulk run - and every file a turn made or showed stands in the one
// global frame, which reads --tq-turn-item, declared once; a view reads it too. Held by the frame itself, on whatever surface it is drawn
test("every card and file of a turn stands in the one frame, which reads the one turn width", async () => {
  const fs = await import("node:fs"), src = (f) => fs.readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
  const all = fs.readdirSync(new URL("../src/", import.meta.url), { recursive: true }).filter((f) => /\.css$/.test(f)).map((f) => src(f)).join("\n");
  assert.equal((all.match(/--tq-turn-item:/g) || []).length, 1, "declared in one place");
  assert.match(src("appTheme.css"), /\.tq-turn-frame\.tq-turn-frame \{ max-width: min\(100%, max\(var\(--tq-turn-item\), var\(--tq-fit-w, 0px\)\)\); \}/, "the frame holds the width itself");
  // ...ONE COMPONENT draws that frame (the owner, 2026-11-24: "any chart/pdf etc should also be a white artifact"): Artifact.jsx, and every
  // card, file and view stands in it - none spells the frame's class itself
  assert.match(src("Artifact.jsx"), /tq-turn-frame/);
  for (const f of ["BulkCard.jsx", "ReviewDecision.jsx", "TurnFiles.jsx", "PublishedPages.jsx", "ViewSpec.jsx"]) {
    assert.match(src(f), /<Artifact\b|<ReviewCard\b/, `${f} draws its card in the one Artifact`);
    assert.doesNotMatch(src(f), /className="[^"]*tq-turn-frame/, `${f} draws no frame of its own`);
  }
  assert.doesNotMatch(src("publishedPages.css"), /\.tq-published-page \{[^}]*border:/, "no frame of its own beside it");
  assert.match(src("viewSpec.css"), /\.tq-dash\.tq-view\.tq-turn-frame \{ max-width: min\(100%, max\(var\(--tq-turn-item\), var\(--tq-fit-w, 0px\)\)\); \}/);
});

// A FILE ANOTHER TURN MADE IS NOT DRAWN AGAIN (the walk, 2026-11-18): the agent's posts file stood whole under three answers that only spoke of it
test("a file a turn only names, made by another turn, stays under the turn that made it", () => {
  const posts = { id: "output:posts.txt", path: "posts.txt", name: "posts.txt", kind: "output", url: "/api/task-outputs/8/posts.txt", by: "comment-3" };
  const words = `The three drafts are in ${HOME}/TQ-0008/posts.txt.`;
  assert.deepEqual(turnFiles({ listed: [posts], id: "comment-3", words, tid: 8 }).map((f) => f.path), ["posts.txt"]);
  assert.deepEqual(turnFiles({ listed: [posts], id: "comment-9", words, tid: 8 }), []);
  // ...and one the listing does not place is still drawn where an answer names it
  assert.deepEqual(turnFiles({ listed: [{ ...posts, by: null }], id: "comment-9", words, tid: 8 }).map((f) => f.path), ["posts.txt"]);
});

// ONE THING, ONE PLACE (the owner, 2026-11-23, of a post card whose picture also stood above it as a file: "don't need both"; "images that
// are connected to text don't make it 2 artifacts but one"): what a card carries is drawn in the card, never again as a file of a turn
test("a file a card carries is the card's alone: a post's picture, an email's attachment; a file the words only name stays a file", () => {
  const listed = ["hill.png", "rates.xlsx", "notes.md"].map((n) => ({ path: n, name: n, by: "t1" }));
  const post = { ReviewId: 4, post: { type: "linkedin_post", text: "A walk up the hill", image: "hill.png" } };
  const email = { ReviewId: 5, Deliver: JSON.stringify({ to: ["erin@northwind.example"], attachments: [{ name: "rates.xlsx", path: `${HOME}/TQ-0008/rates.xlsx` }] }) };
  const made = (skip) => turnFiles({ listed, id: "t1", words: "Made hill.png, rates.xlsx and notes.md.", tid: 8, skip }).map((f) => f.name);
  assert.deepEqual(made(carried([post])), ["rates.xlsx", "notes.md"]);
  assert.deepEqual(made(carried([post, email])), ["notes.md"]);
  assert.deepEqual(made([]), ["hill.png", "rates.xlsx", "notes.md"]);   // the old road: all three, two of them beside the cards that carry them
  // ...a picture the words merely mention, with no card carrying it, is one file
  assert.deepEqual(turnFiles({ listed: [listed[0]], id: "t1", words: "Here is hill.png.", tid: 8, skip: carried([]) }).map((f) => f.name), ["hill.png"]);
});
