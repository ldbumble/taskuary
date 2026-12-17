import test from "node:test";
import assert from "node:assert/strict";
import { prettyCode } from "../src/prettyCode.js";
import { foldsCode } from "../src/codeBox.js";
import { atChatBottom } from "../src/chatStream.js";

test("SQL Server preview keeps session options, identifiers and data intact", () => {
  const raw = "SET XACT_ABORT ON; SET NOCOUNT ON; BEGIN TRANSACTION; UPDATE b SET Total=3 FROM [Budget Rows] b WHERE b.Code='a  b' AND b.Id=1; COMMIT TRANSACTION;";
  const pretty = prettyCode(raw, "mssql");
  assert.ok(pretty.startsWith("SET XACT_ABORT ON;\nSET NOCOUNT ON;\nBEGIN TRANSACTION;"));
  assert.match(pretty, /WHERE\n +b\.Code = 'a  b'\n +AND b\.Id = 1/);
  assert.equal(pretty.replace(/\s/g, ""), raw.replace(/\s/g, ""));
  assert.ok(foldsCode(pretty));
  assert.ok(foldsCode("x".repeat(271)));
  assert.ok(!foldsCode("one\ntwo\nthree"));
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
