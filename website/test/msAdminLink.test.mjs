import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const cv = readFileSync(new URL("../src/ConnectorsView.jsx", import.meta.url), "utf8");
const flat = cv.replace(/\s+/g, " ");
// the Microsoft card's approval-link box, from its heading to the link itself
const box = () => { const i = flat.indexOf("Approval link for your Microsoft 365 admin"); return flat.slice(i, flat.indexOf("{adminUrl}</Typography>", i)); };


test("the card says plainly what AADSTS900971 means, wherever it comes back", () => {
  assert.match(cv, /const NO_REPLY = \/AADSTS900971\/;/);
  const msSays = new Function(`const NO_REPLY = /AADSTS900971/; return ${cv.match(/export const msSays = ([\s\S]*?: d;)/)[1].replace(/;$/, "")};`)();
  const said = msSays("invalid_request: AADSTS900971: No reply address provided.");
  assert.match(said, /approval step/); assert.match(said, /check the Web redirect URI/);
  assert.equal(msSays("you declined the sign-in"), "you declined the sign-in", "anything else as it was");
  // a sign-in error carrying it draws the link even when the server sent none
  assert.match(cv, /setDetail\(msSays\(data\.detail \|\| "the sign-in did not complete"\)\);/);
  assert.match(cv, /if \(data\.admin_consent_url\) setAdminUrl\(data\.admin_consent_url\); else if \(NO_REPLY\.test\(data\.detail \|\| ""\)\) adminLink\(\);/);
  assert.ok(box().includes("grant consent in Microsoft Entra"));
  assert.ok(cv.includes("Open Microsoft admin approval"));
});


test("the sign-in buttons wait for the client id alone", () => {
  const src = cv.match(/export const msNeedsApp = (\(conn, cfg\) => [^\n]*);/)[1];
  const needs = new Function(`return ${src}`)();
  assert.equal(needs({ MsApp: "" }, {}), true, "nothing yet: the steps and greyed buttons");
  assert.equal(needs({ MsApp: "" }, { client_id: "1b2c3d4e-0000-0000-0000-00000000000c" }), false, "an Outlook.com app: no tenant needed");
  assert.equal(needs({ MsApp: "" }, { client_id: "  " }), true);
  assert.equal(needs({ MsApp: "outlook" }, {}), false, "a Teams card borrowing the Outlook card's app");
  assert.match(flat, /title=\{needsApp \? "Enter your app's Application \(client\) ID first - the steps are above" : undefined\}/);
});

test("publisher verification only changes the default for fresh Microsoft cards", () => {
  const src = cv.match(/export const msStartsShared = ([^;]+);/)[1];
  const shared = new Function(`return ${src}`)();
  const pending = { MsAcropora: "pending", MsApp: "" };
  const verified = { ...pending, MsAcropora: "verified" };
  assert.equal(shared(pending, {}), false);
  assert.equal(shared({ ...pending, MsApp: "acropora" }, {}), true);
  assert.equal(shared(verified, {}), true);
  for (const MsApp of ["install", "outlook", "card"]) assert.equal(shared({ ...verified, MsApp }, {}), false);
  assert.equal(shared({ ...verified, HasSecret: true }, {}), false);
  assert.equal(shared(verified, { client_id: "custom" }), false);
});


test("Microsoft setup explains the shared app and the privacy of sign-in", () => {
  const setup = readFileSync(new URL("../src/FirstRun.jsx", import.meta.url), "utf8");
  for (const source of [cv, setup]) {
    assert.ok(source.includes("Taskuary’s app"));
    assert.ok(source.includes("to this computer and the AI you picked, never to us."));
    assert.doesNotMatch(source, /ac[ar]opora email|acropora=true/i);
  }
  assert.ok(cv.includes("useShared ? \"Use Taskuary’s app\" : \"Use your own app\""));
  assert.ok(cv.includes("it has not finished checking who publishes the app."));
});
