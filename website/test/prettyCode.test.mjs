import test from "node:test";
import assert from "node:assert/strict";
import { prettyCode } from "../src/prettyCode.js";
import { atChatBottom } from "../src/chatStream.js";
import { canPretty } from "../src/codeBox.js";

test("SQL Server preview keeps session options, identifiers and data intact", () => {
  const raw = "SET XACT_ABORT ON; SET NOCOUNT ON; BEGIN TRANSACTION; UPDATE b SET Total=3 FROM [Budget Rows] b WHERE b.Code='a  b' AND b.Id=1; COMMIT TRANSACTION;";
  const pretty = prettyCode(raw, "mssql");
  assert.ok(pretty.startsWith("SET XACT_ABORT ON;\nSET NOCOUNT ON;\nBEGIN TRANSACTION;"));
  assert.match(pretty, /WHERE\n +b\.Code = 'a  b'\n +AND b\.Id = 1/);
  assert.equal(pretty.replace(/\s/g, ""), raw.replace(/\s/g, ""));
});

test("preserve unsupported source, comments, exact JSON numbers and script strings", () => {
  const py = "if ready:\n    run()\n";
  assert.equal(prettyCode(py, "python"), py);
  const q = "SELECT '--  example' AS msg; --  two spaces\nSELECT 2;";
  assert.ok(prettyCode(q, "mssql").includes("--  two spaces"));
  const json = prettyCode('{"id":9007199254740993,"x":"a  b"}', "json");
  assert.match(json, /\n +"id": 9007199254740993/);
  assert.ok(json.includes('"a  b"'));
  assert.match(prettyCode("function f(){return 1;}", "js"), /\n +return 1;/);
});

test("only rounding error counts as being at the bottom", () => {
  const bottom = gap => atChatBottom({ scrollTop: 500 - gap, scrollHeight: 1000, clientHeight: 500 });
  assert.ok(bottom(0) && bottom(0.75));
  assert.ok(!bottom(2) && !bottom(10) && !bottom(39));
});

// THE FORMATTERS ARE NOT PART OF OPENING THE APP (design rule 6: nothing he uses gets slower): they stood in the main bundle, a third of a
// megabyte read at every start for a view he may never ask for. A card says whether there is anything to lay out without them, and they come
// as a chunk of their own at his press.
test("a card knows what could be formatted without the formatters, which load apart from the card", async () => {
  assert.ok(canPretty("SELECT 1", "mssql") && canPretty('{"a":1}') && canPretty("const a = 1"));
  assert.ok(!canPretty("git push origin main") && !canPretty("if ready:\n    run()\n", "python") && !canPretty("   ", "sql"));
  const { build } = await import("esbuild"), root = new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
  const out = await build({ entryPoints: [root + "src/Artifact.jsx"], absWorkingDir: root, bundle: true, splitting: true, format: "esm", outdir: "out", write: false, metafile: true, jsx: "automatic",
    logLevel: "silent", external: ["axios"], loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
  const entry = Object.values(out.metafile.outputs).find((o) => o.entryPoint === "src/Artifact.jsx"), heavy = (o) => Object.keys(o.inputs).filter((i) => /node_modules\/(sql-formatter|js-beautify)\//.test(i));
  const reach = (o, seen = new Set()) => o.imports.filter((i) => i.kind === "import-statement" && !i.external && !seen.has(i.path)).flatMap((i) => (seen.add(i.path), [out.metafile.outputs[i.path], ...reach(out.metafile.outputs[i.path], seen)]));
  assert.deepEqual([entry, ...reach(entry)].flatMap(heavy), [], "nothing the card loads at once holds a formatter");
  assert.ok(Object.values(out.metafile.outputs).some((o) => heavy(o).length), "they are a chunk of their own");
});
