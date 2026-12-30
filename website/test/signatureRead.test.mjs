// A card opened after the page has read his signature is signed at its first draw: one signed a beat later grew under his eyes (cards.keeps_its_size).
import assert from "node:assert/strict";
import { join } from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";
import { ownTemp } from "../browser/tempdirs.mjs";

test("a card drawn after the page's own read opens signed, and one read serves everybody who asks at once", async () => {
  const { build } = await import("esbuild"), out = join(ownTemp("tq-sign-"), "s.mjs"), src = new URL("../src/signatureRead.js", import.meta.url).pathname.replace(/^\/([A-Z]:)/, "$1");
  await build({ entryPoints: [src], bundle: true, format: "esm", outfile: out, plugins: [{ name: "api", setup: (b) => { b.onResolve({ filter: /\/api$/ }, () => ({ path: "api", namespace: "s" })); b.onLoad({ filter: /.*/, namespace: "s" }, () => ({ contents: "export default { get: (...a) => globalThis.__get(...a) };" })); } }] });
  let n = 0, answer = { on: true, default: "Alex Doyle" }; globalThis.__get = async () => { n++; if (!answer) throw new Error("down"); return { data: answer }; };
  const { lastSignature, readSignature } = await import(pathToFileURL(out).href);
  assert.equal(lastSignature(), undefined); await Promise.all([readSignature(), readSignature()]); assert.equal(n, 1); assert.equal(lastSignature().default, "Alex Doyle");
  answer = null; await readSignature(); assert.equal(lastSignature().default, "Alex Doyle", "a read that failed takes no signature off the next card");
  answer = { on: false, default: "" }; await readSignature(); assert.equal(lastSignature().on, false);
});
