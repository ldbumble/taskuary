// THE VOICE THAT HEARS HIM IS CHOSEN ON ITS CARD (the owner, 2026-12-30, of a Deepgram card whose line sent him to a page with no voice on it: "it should be
// choosable instead of groq"): each voice card says who hears him now, and one press makes it this one. The page's own line, drawn.
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

test("a voice card says who hears him, and offers itself where it is another", async () => {
  const { build } = await import("esbuild");
  const out = await build({ stdin: { resolveDir: new URL("..", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1"), loader: "jsx", contents: `
    import React from "react"; import { renderToStaticMarkup } from "react-dom/server"; import { CardPage, HearsLine } from "./src/ConnectorsView.jsx"; import { MoreSettings } from "./src/CardJobs.jsx"; import { LiveVoiceSlot } from "./src/AiDefaults.jsx";
    export const draw = (conn, x = {}) => renderToStaticMarkup(<HearsLine conn={conn} {...x} />); export const pressOf = (conn, onUse) => HearsLine({ conn, onUse }).props.children.find((c) => c?.props?.onClick).props;
    export const page = (conn) => renderToStaticMarkup(<CardPage conn={conn} guide={["Copy your key"]} at={{ open: new Set(), toggle() {} }} rows={[{ id: "signin", label: "Sign-in" }, null, { id: "reads", label: "What it reads" }]} />);
    export const talk = (live) => renderToStaticMarkup(<LiveVoiceSlot live={live} />);
    export const more = (job) => renderToStaticMarkup(<MoreSettings job={job}>Set under</MoreSettings>);` },
    bundle: true, write: false, format: "esm", jsx: "automatic", platform: "node", logLevel: "silent", define: { "process.env.NODE_ENV": '"production"', "import.meta.env.BASE_URL": '"/"' },
    banner: { js: 'import { createRequire } from "node:module"; const require = createRequire(import.meta.url);' },
    loader: { ".css": "empty", ".png": "empty", ".svg": "empty", ".jpg": "empty", ".woff2": "empty", ".json": "json" } });
  const f = join(mkdtempSync(join(tmpdir(), "tq-voice-")), "page.mjs"); writeFileSync(f, out.outputFiles[0].text); const m = await import(pathToFileURL(f).href);
  const words = (h) => h.replace(/<style.*?<\/style>/g, "").replace(/<[^>]+>/g, "");
  assert.equal(words(m.draw({ Name: "Deepgram", Hears: { mine: true, by: "Deepgram" } })), "On — it hears your microphone and voice notes.");
  const other = { Name: "Deepgram", Hears: { mine: false, by: "Groq" } }; let pressed = 0;
  assert.match(words(m.draw(other)), /^On — Groq hears your voice now\. Use Deepgram instead/);
  // ...every AI card links to its own row on the settings page
  for (const job of ["voice_ai", "judge_ai"]) assert.match(m.more(job), new RegExp(`href="[^"]*Which%20AI%20does%20what&amp;key=${job}"`));
  assert.match(m.more(), /href="[^"]*Which%20AI%20does%20what"/);
  // ...and on every card how to set it up stands over the sign-in it leads to, connected or not ("shouldn't this be on top of the signin for every card", the owner, 2026-12-31)
  for (const conn of [{ ConnectorId: 1, Type: "ahrefs", Name: "Ahrefs" }, { ConnectorId: 1, Type: "ahrefs", Name: "Ahrefs", Active: 1, HasSecret: true, LastTest: "ok", LastSyncAt: "2026-12-31 09:00:00" }])
    assert.deepEqual([...m.page(conn).matchAll(/data-tq-row="([^"]+)"/g)].map((x) => x[1]).slice(0, 3), ["guide", "signin", "reads"]);
  // ...and who talks with him in MetaChat is a row beside it: nobody until he picks, a card by its model, a server of his own by its address alone
  const live = { value: "", address: "", options: [{ value: "server:", label: "Your own voice server, by its address", ready: true }], model: "", default_model: "", runs: "" };
  assert.match(words(m.talk(live)), /Runs\s*nothing yet/); assert.doesNotMatch(m.talk(live), /server&#x27;s address|Its model/);
  const own = m.talk({ ...live, value: "server:", address: "ws://127.0.0.1:8765/v1/realtime", runs: "Your own voice server" }); assert.ok(own.includes('aria-label="The server&#x27;s address"') && own.includes('value="ws://127.0.0.1:8765/v1/realtime"'));
  m.pressOf(other, () => { pressed += 1; }).onClick(); assert.equal(pressed, 1); assert.match(m.draw(other, { busy: true }), /disabled/);
});
