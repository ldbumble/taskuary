import { execFileSync, spawn } from "node:child_process";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { cp, mkdir } from "node:fs/promises";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import puppeteer from "puppeteer-core";
import { dropTemp, ownTemp } from "./tempdirs.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const website = path.resolve(here, "..");
const repository = path.resolve(website, "..");
// the owner's running Taskuary and its hook listeners: a fixture never takes them, and a real-CLI walk's hooks are refused there
export const liveHookPorts = [7787, 7796, 7797];
const forbiddenPorts = new Set([...liveHookPorts, 7790]);

const delay = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

// `taken`: ports this harness already holds - the OS can hand the same free port back to two asks in a row, and the start
// refused ("fixture ports must be unique") about once in many CI runs (2026-10-05)
async function freePort(taken = new Set()) {
  for (;;) {
    const port = await new Promise((resolve, reject) => {
      const socket = net.createServer();
      socket.unref();
      socket.once("error", reject);
      socket.listen(0, "127.0.0.1", () => {
        const found = socket.address().port;
        socket.close(() => resolve(found));
      });
    });
    if (!forbiddenPorts.has(port) && !taken.has(port)) return port;
  }
}

function executable() {
  const named = [process.env.TASKUARY_BROWSER_EXECUTABLE, process.env.PUPPETEER_EXECUTABLE_PATH]
    .filter(Boolean);
  const candidates = process.platform === "win32"
    ? [
        "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
        "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
        "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
      ]
    : process.platform === "darwin"
      ? [
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
      : ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/microsoft-edge"];
  const found = [...named, ...candidates].find((candidate) => existsSync(candidate));
  if (!found) {
    throw new Error("No installed Chrome or Edge found. Set TASKUARY_BROWSER_EXECUTABLE to its executable path.");
  }
  return found;
}

function loggedProcess(command, args, options) {
  const child = spawn(command, args, { ...options, shell: false, windowsHide: true });
  let output = "";
  let spawnError = null;
  const save = (chunk) => { output = (output + chunk.toString()).slice(-400000); };   // ...enough of a scenario's log to read what the server did (recorder.mjs)
  child.stdout?.on("data", save);
  child.stderr?.on("data", save);
  child.on("error", (error) => { spawnError = error; save(`${error.message}\n`); });
  child.output = () => output;
  child.spawnError = () => spawnError;
  return child;
}

// `quit`: the app's own Quit, asked first (POST /api/quit) - a kill on Windows is TerminateProcess, so the server's shutdown never ran and
// every agent Chrome it started ran on after a walk's stop file (walk 13: four left up). The kill stays for a server that does not go
const QUIT_WAIT = 30000;
async function stopProcess(child, quit = null) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return;
  const closed = new Promise((resolve) => child.once("exit", resolve));
  if (quit) {
    try { await quit(); await Promise.race([closed, delay(QUIT_WAIT)]); } catch { /* not answering: killed below */ }
    if (child.exitCode !== null || child.signalCode !== null) return;
  }
  child.kill();
  await Promise.race([closed, delay(3000)]);
  if (child.exitCode === null && child.signalCode === null) {
    child.kill("SIGKILL");
    await Promise.race([closed, delay(3000)]);
  }
}

async function waitFor(label, probe, child, timeout = 25000) {
  const end = Date.now() + timeout;
  let last;
  while (Date.now() < end) {
    if (child?.spawnError?.()) throw new Error(`${label} could not start: ${child.spawnError().message}`);
    if (child && (child.exitCode !== null || child.signalCode !== null)) {
      throw new Error(`${label} exited before it became ready\n${child.output()}`);
    }
    try {
      const value = await probe();
      if (value) return value;
    } catch (error) {
      last = error;
    }
    await delay(100);
  }
  throw new Error(`${label} did not become ready${last ? `: ${last.message}` : ""}\n${child?.output?.() || ""}`);
}

async function waitHttp(url, child, headers = {}) {
  return waitFor(url, async () => {
    const response = await fetch(url, { headers });
    return response.ok ? response : null;
  }, child);
}

// Every module the page will ask for, transformed once before any test starts its clock. A cold Vite answers the first
// page load by pre-bundling every dependency and transforming ~500 modules, and on a busy box that alone outran
// page.goto's 20 s and P0's first-visible budget - which are about the app, not the dev server. The crawl follows the
// import graph the browser would (static and dynamic imports) and takes another pass while Vite answers 504 - it
// re-optimized mid-crawl, so the URLs the page will use are the next pass's - or a request fails outright. The bound is
// only a safety net.
const importsOf = (source) => [...source.matchAll(/(?:\bimport|\bexport)\s*(?:[\w*{}\s,$]*?\bfrom\s*)?["']([^"']+)["']|\bimport\(\s*["']([^"']+)["']\s*\)|<script[^>]*\bsrc=["']([^"']+)["']/g)]
  .map((m) => m[1] || m[2] || m[3]).filter((spec) => spec.startsWith("/") || spec.startsWith("."));
async function warmVite(ui, timeout = 240000) {
  const end = Date.now() + timeout;
  let last = "";
  while (Date.now() < end) {
    const seen = new Set([`${ui}/`]);
    let level = [`${ui}/`], unsettled = 0;
    const read = async (url) => {
      try {
        const response = await fetch(url, { signal: AbortSignal.timeout(Math.max(1000, end - Date.now())) });
        // a 404 is a string inside a bundled dependency that only looks like an import - nothing the page asks for
        if (response.status === 404) return [];
        if (!response.ok) { unsettled += 1; last = `${url}: ${response.status}`; return []; }
        return importsOf(await response.text()).map((spec) => new URL(spec, url).href)
          .filter((target) => target.startsWith(`${ui}/`) && !seen.has(target) && seen.add(target));
      } catch (error) { unsettled += 1; last = `${url}: ${error.message}`; return []; }
    };
    while (level.length && Date.now() < end) {
      // eight readers at a time, like a browser's connections: hundreds at once reset sockets on a busy box
      const next = [];
      let i = 0;
      await Promise.all(Array.from({ length: 8 }, async () => { while (i < level.length) next.push(...await read(level[i++])); }));
      level = next;
    }
    if (!level.length && !unsettled) return seen.size;
  }
  throw new Error(`the Vite dev server did not finish transforming the app within ${timeout} ms (last: ${last})`);
}

// `fresh`: a first start on a machine with nothing set up instead of the demo world - its PATH holds only the system's own
// folders and `bin` (a folder of fake CLIs, or none), so no AI tool of the machine running the test can be seen
// `tour`: the canvas opens on the demo's tour, as a visitor's first view does (demo.opens) - off for the rest, written against the greeting
// `frozen`: a frozen copy of a real home (tools/frozen_copy.py) instead of the demo world - the real app, shut by taskuary/frozen.py, the home
// kept at close (the real-data audit, real-audit.mjs)
// `capture`: a copy of a real home WITH its sign-ins (tools/real_walk.py) - the real app and real agents at work, every write caught and logged by
// taskuary/capture.py; `agentHome` the walled agents' own copy of theirs. The server gets the person's own environment (their CLIs, git, node),
// and their Claude hooks' live ports are sent to a closed one. The home kept at close; the page reads the web (pictures in mail) but never posts.
export async function startHarness({ fresh = false, bin = "", tour = false, claudeConfigDir = "", frozen = "", capture = "", agentHome = "", captureLog = "" } = {}) {
  const backendPort = await freePort();
  const frontendPort = await freePort(new Set([backendPort]));
  if (backendPort === frontendPort || forbiddenPorts.has(backendPort) || forbiddenPorts.has(frontendPort)) {
    throw new Error("fixture ports must be unique and must never use live Taskuary/bridge ports");
  }

  const home = ownTemp("taskuary-phase0-browser-");      // ...gone at close, or swept by the next run when this one never got there
  const browserProfile = path.join(home, "browser-profile");
  const appData = path.join(home, "appdata");
  const localAppData = path.join(home, "localappdata");
  const codexHome = path.join(home, "codex");
  const claudeHome = claudeConfigDir || path.join(home, "claude");
  const userHome = path.join(home, "user");
  // ...under the scratch profile, by the name the driver itself gives it: a program run with that profile keeps its state where Taskuary reads it
  const agentBrowserHome = path.join(userHome, ".agent-browser");
  const xdgConfig = path.join(home, "xdg-config");
  const xdgCache = path.join(home, "xdg-cache");
  const xdgData = path.join(home, "xdg-data");
  await Promise.all([browserProfile, appData, localAppData, codexHome, claudeHome, agentBrowserHome, userHome, xdgConfig, xdgCache, xdgData]
    .map((folder) => mkdir(folder, { recursive: true })));
  // ...and the agents' connectors fetched once beforehand (REAL_CONNECTORS: folders as acpadapter keeps them): a walk's server reaches only its
  // AI's host, so its own fetch of codex-acp came half-installed and every start failed "Codex couldn't start" (the browser walk, 2026-12-13)
  if (process.env.REAL_CONNECTORS) await cp(process.env.REAL_CONNECTORS, path.join(home, "connectors"), { recursive: true });

  const fixtureApi = `http://127.0.0.1:${backendPort}`;
  const ui = `http://127.0.0.1:${frontendPort}`;
  const python = process.env.TASKUARY_TEST_PYTHON || (process.platform === "win32" ? "python" : "python3");
  const isolated = {
    ...process.env,
    TASKUARY_HOME: home,
    TASKUARY_DEMO: "1",
    // the demo reads no typed words: the asks these tests type are answered from a recording, by their exact words (demo.ANSWERS_ENV)
    TASKUARY_DEMO_ANSWERS: path.join(here, "demo_answers.json"),
    TASKUARY_DEMO_OPENS_TOUR: tour ? "1" : "0",
    TASKUARY_PORT: String(backendPort),
    TASKUARY_API: fixtureApi,
    TASKUARY_TOKEN: "phase0-browser-owner-token",
    // one dep cache per checkout, outside the node_modules junction worktrees share (vite.config.js) - inside the checkout, so it goes with it
    TASKUARY_VITE_CACHE: path.join(website, ".vite-cache"),
    APPDATA: appData,
    LOCALAPPDATA: localAppData,
    HOME: userHome,
    USERPROFILE: userHome,
    XDG_CONFIG_HOME: xdgConfig,
    XDG_CACHE_HOME: xdgCache,
    XDG_DATA_HOME: xdgData,
    CODEX_HOME: codexHome,
    CLAUDE_CONFIG_DIR: claudeHome,
    AGENT_BROWSER_HOME: agentBrowserHome,
    OPENAI_API_KEY: "",
    ANTHROPIC_API_KEY: "",
    NO_PROXY: "127.0.0.1,localhost",
    PYTHONUNBUFFERED: "1",
  };

  let pythonExe = python, backendEnv = isolated;
  if (frozen) {
    backendEnv = { ...isolated, TASKUARY_HOME: frozen, TASKUARY_FROZEN: "1", TASKUARY_AGENT_HOME: path.join(home, "agent") };
    delete backendEnv.TASKUARY_DEMO; delete backendEnv.TASKUARY_DEMO_ANSWERS;
  }
  if (capture) {
    if (!agentHome) throw new Error("a captured run needs an agent home of its own (agentHome)");
    mkdirSync(xdgConfig, { recursive: true });
    const rc = liveHookPorts.map((p) => `connect-to = "127.0.0.1:${p}:127.0.0.1:9"`).join("\n") + "\n";
    for (const n of [".curlrc", "_curlrc"]) writeFileSync(path.join(xdgConfig, n), rc);
    backendEnv = { ...process.env, TASKUARY_HOME: capture, TASKUARY_CAPTURE: "1", TASKUARY_AGENT_HOME: agentHome, TASKUARY_PORT: String(backendPort),
      TASKUARY_API: fixtureApi, TASKUARY_TOKEN: isolated.TASKUARY_TOKEN, TASKUARY_FIXTURE_ALLOW: "*", TASKUARY_FIXTURE_LOOPBACK: "1", CURL_HOME: xdgConfig,
      ENABLE_CLAUDEAI_MCP_SERVERS: "false", NO_PROXY: "127.0.0.1,localhost", PYTHONUNBUFFERED: "1", ...(captureLog ? { TASKUARY_CAPTURE_LOG: captureLog } : {}) };
    for (const k of ["TASKUARY_DEMO", "TASKUARY_DEMO_ANSWERS", "TASKUARY_FROZEN", "TASKUARY_FIXTURE_FRESH"]) delete backendEnv[k];
  }
  if (fresh) {
    // the interpreter by its full path: the backend's own PATH no longer finds it
    pythonExe = execFileSync(python, ["-c", "import sys; print(sys.executable)"], { encoding: "utf8" }).trim();
    const system = process.platform === "win32" ? [path.join(process.env.SystemRoot || "C:\\Windows", "System32"), process.env.SystemRoot || "C:\\Windows"]
      : ["/usr/bin", "/bin"];
    backendEnv = { ...isolated, TASKUARY_FIXTURE_FRESH: "1", PATH: [bin, ...system].filter(Boolean).join(path.delimiter) };
    // THE OWNER'S REAL CLI, for a recorded walk only (the owner, 2026-11-11: "run it against my real claude cli"): TASKUARY_BROWSER_REAL_CLI names
    // the folders its programs are in (claude, node, git). The CLI signs in from the person's own profile, so the profile folders stay theirs;
    // Taskuary's home is still the scratch one, and the fixture still opens no connection out. Never set in CI: the stand-in is the default.
    if (process.env.TASKUARY_BROWSER_REAL_CLI) {
      backendEnv.PATH = [bin, ...process.env.TASKUARY_BROWSER_REAL_CLI.split(path.delimiter), ...system].filter(Boolean).join(path.delimiter);
      // ...CODEX_HOME with them: another CLI of theirs (REAL_EXTRA_PATH) signs in from their own profile as Claude does - a copy of its
      // sign-in in the scratch home would be refreshed there, and their own left stale
      for (const k of ["HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "CLAUDE_CONFIG_DIR", "ANTHROPIC_API_KEY", "CODEX_HOME"]) {
        if (process.env[k] === undefined) delete backendEnv[k]; else backendEnv[k] = process.env[k];
      }
      // ...and the person's own user-level Claude hooks post every CLI event to THEIR running Taskuary, a scratch session's among them. curl
      // reads CURL_HOME/.curlrc: each of their live ports is sent to a closed one, so nothing of a walk reaches it. The ports are a fixed list,
      // never read out of their settings file - a walk reads nothing of the person's own profile but what the CLI itself signs in with.
      const ports = [...liveHookPorts].map(String).filter((p) => p !== String(backendPort));
      mkdirSync(xdgConfig, { recursive: true });
      writeFileSync(path.join(xdgConfig, ".curlrc"), ports.map((p) => `connect-to = "127.0.0.1:${p}:127.0.0.1:9"`).join("\n") + "\n");
      backendEnv.CURL_HOME = xdgConfig;
      // ...REAL_BROWSER=own (the owner, 2026-11-11: "yes run browser thing under my profile"): the driver keeps its sessions under the person's own
      // profile, so Taskuary reads them there - only the files of its own sessions, by their names
      if (process.env.REAL_BROWSER === "own") backendEnv.AGENT_BROWSER_HOME = path.join(os.homedir(), ".agent-browser");
      // ...and Taskuary reads that browser's own ports on this computer (fixture_server.py LOOPBACK): blocked, no sign-in was ever raised
      if (process.env.REAL_BROWSER) backendEnv.TASKUARY_FIXTURE_LOOPBACK = "1";
      if (process.env.TASKUARY_FIXTURE_ALLOW) backendEnv.TASKUARY_FIXTURE_ALLOW = process.env.TASKUARY_FIXTURE_ALLOW;      // ...a gateway walk's one AI (real-run.mjs)
      // ...and the Chrome it runs, where the scratch home has none of its own (AGENT_BROWSER_EXECUTABLE_PATH, as the owner may set it)
      if (process.env.REAL_BROWSER && process.env.AGENT_BROWSER_EXECUTABLE_PATH) backendEnv.AGENT_BROWSER_EXECUTABLE_PATH = process.env.AGENT_BROWSER_EXECUTABLE_PATH;
    }
    delete backendEnv.TASKUARY_DEMO;
    if (process.platform === "win32") delete backendEnv.Path;
  }
  let backend;
  let frontend;
  let browser;
  try {
    backend = loggedProcess(pythonExe, [path.join(here, "fixture_server.py")], {
      cwd: repository,
      env: backendEnv,
      stdio: ["ignore", "pipe", "pipe"],
    });
    const token = isolated.TASKUARY_TOKEN;
    await waitHttp(`${fixtureApi}/api/health`, backend, { "X-Taskuary-Token": token });
    if (!backend.output().includes("PHASE0_FIXTURE_NETWORK_GUARD=blocked")) {
      throw new Error(`fixture backend did not prove its outbound socket guard\n${backend.output()}`);
    }

    const vite = path.join(website, "node_modules", "vite", "bin", "vite.js");
    frontend = loggedProcess(process.execPath, [vite, "--host", "127.0.0.1", "--port", String(frontendPort), "--strictPort"], {
      cwd: website,
      env: isolated,
      stdio: ["ignore", "pipe", "pipe"],
    });
    await waitHttp(ui, frontend);
    await warmVite(ui);

    browser = await puppeteer.launch({
      executablePath: executable(),
      headless: !process.env.TASKUARY_HEADED,
      // ...TASKUARY_SHOW_SCROLLBARS=1: the scrollbars drawn as his window draws them (puppeteer hides them by default), for a shot that judges one
      ...(process.env.TASKUARY_SHOW_SCROLLBARS ? { ignoreDefaultArgs: ["--hide-scrollbars"] } : {}),
      userDataDir: browserProfile,
      // Chrome on Windows will not start with APPDATA/USERPROFILE pointed at a scratch dir (it exits, and puppeteer
      // reports "The browser is already running"). TASKUARY_BROWSER_PLAIN_ENV=1 hands the BROWSER alone the real
      // environment for a local run; the app server stays isolated either way, and CI never sets it.
      env: process.env.TASKUARY_BROWSER_PLAIN_ENV ? process.env : { ...isolated, ...(process.env.DISPLAY ? { DISPLAY: process.env.DISPLAY, XAUTHORITY: process.env.XAUTHORITY } : {}) },
      args: [
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-default-apps",
        "--disable-sync",
        "--metrics-recording-only",
        "--no-first-run", ...(process.env.TASKUARY_HEADED ? ["--window-position=0,0", "--window-size=1280,900"] : []),
        "--no-default-browser-check",
        // ...root (a cloud container) cannot start Chrome sandboxed
        ...(process.getuid?.() === 0 ? ["--no-sandbox"] : []),
      ],
    });

    const pages = new Set();
    const newPage = async () => {
      const page = await browser.newPage();
      pages.add(page);
      await page.setViewport({ width: 1440, height: 1000, deviceScaleFactor: 1 });
      await page.evaluateOnNewDocument((fixtureTokenValue) => {
        // ...in the app, never in a page the agent showed: its sandboxed frame has no storage, and the read threw there
        if (window === window.top) localStorage.setItem("taskuary_token", fixtureTokenValue);
      }, token);
      await page.evaluateOnNewDocument((allowedHttpOrigin) => {
        const NativeWebSocket = window.WebSocket;
        const allowed = allowedHttpOrigin.replace(/^http/, "ws");
        class FixtureWebSocket extends NativeWebSocket {
          constructor(url, protocols) {
            const target = new URL(url, window.location.href);
            if (target.origin !== allowed) throw new Error(`browser fixture blocked websocket ${target.origin}`);
            if (protocols === undefined) super(target.href);
            else super(target.href, protocols);
          }
        }
        window.WebSocket = FixtureWebSocket;
      }, ui);

      const escaped = [];
      const blockedAssets = [];
      await page.setRequestInterception(true);
      const fixtureRequestGuard = (request) => {
        const url = request.url();
        const protocol = new URL(url).protocol;
        if (["data:", "blob:", "about:"].includes(protocol) || new URL(url).origin === ui) {
          request.continue();
        } else if (capture && ["GET", "HEAD"].includes(request.method())) {
          request.continue();
        } else if (["fonts.googleapis.com", "fonts.gstatic.com"].includes(new URL(url).hostname)) {
          blockedAssets.push(url);
          request.abort("blockedbyclient");
        } else {
          escaped.push(url);
          request.abort("blockedbyclient");
        }
      };
      page.on("request", fixtureRequestGuard);
      page.fixtureRequestGuard = fixtureRequestGuard;
      page.fixtureEscapes = escaped;
      page.fixtureBlockedAssets = blockedAssets;
      page.on("close", () => pages.delete(page));
      return page;
    };

    const quit = () => fetch(`${fixtureApi}/api/quit`, { method: "POST", headers: { "X-Taskuary-Token": token } });
    const close = async () => {
      await browser?.close().catch(() => {});
      await stopProcess(frontend);
      await stopProcess(backend, quit);   // ...the one running now, after a restart
      dropTemp(home);
    };

    // the server stopped and started again on the same home and port - an update, a crash - while the page stays open (stress-mixed-reload)
    // ...`before`: what is done while it is down (the press recorder puts the moment's store in place)
    const restart = async ({ down = 0, before = null } = {}) => {
      await stopProcess(backend, quit);
      if (down) await delay(down);
      if (before) await before();
      backend = loggedProcess(pythonExe, [path.join(here, "fixture_server.py")], { cwd: repository, env: backendEnv, stdio: ["ignore", "pipe", "pipe"] });
      await waitHttp(`${fixtureApi}/api/health`, backend, { "X-Taskuary-Token": token });
    };

    // `log()`: what the server running now has said - after a restart, the new one's
    return { backendPort, frontendPort, fixtureApi, ui, home, token, backend, frontend, newPage, close, restart, log: () => backend.output() };
  } catch (error) {
    await browser?.close().catch(() => {});
    await stopProcess(frontend);
    await stopProcess(backend);
    dropTemp(home);
    throw error;
  }
}

export async function bodyText(page) {
  return page.evaluate(() => document.body.innerText);
}

export async function clickNav(page, label) {
  // Canvas pages share one rail entry. Open it before selecting a tab.
  const sidebar = { Reports: "reports", Connections: "connections", Hub: "hub", Settings: "settings" }[label];
  if (sidebar || label === "Board" || label === "Assistant" || label === "Timeline") {
    const done = await page.evaluate((key, want) => {
      const visible = (el) => el && el.getBoundingClientRect().width > 0;
      // ONE SWITCH, three views (2026-10-15): Board is its own button on it, and Chat is the way back
      const sw = document.querySelector("[data-tq-view-switch]");
      const onBoard = sw?.getAttribute("data-tq-view-switch") === "board";
      if (want === "Board") { if (!onBoard) document.querySelector('[data-tq-view="board"]')?.click(); return !!sw; }
      if (sw?.getAttribute("data-tq-view-switch") !== "chat") document.querySelector('[data-tq-view="chat"]')?.click();   // back to the Assistant first
      if (!key) return true;
      if (visible(document.querySelector(`[role=tab][data-tq-nav="${key}"]`))) return true;
      const entry = () => document.querySelector('[data-tq-sidenav] [data-tq-nav=new]');
      if (!visible(entry())) document.querySelector('[aria-label="Your work"]')?.click();
      entry()?.click();
      return true;
    }, sidebar || null, label);
    if (!done) throw new Error(`navigation item not found: ${label}`);
    if (sidebar) {
      const tab = `[role=tab][data-tq-nav="${sidebar}"]`;
      await page.waitForSelector(tab, { visible: true });
      await page.click(tab);
    }
    return;
  }
  const clicked = await page.evaluate((wanted) => {
    // The count badge rides INSIDE the pill (a MUI Badge hung outside it was clipped by the
    // strip's own scroller), so the tab that has one reads "Tasks3" here, not "Tasks". Strip a
    // trailing count before comparing - otherwise a tab becomes unclickable the day it grows one.
    const name = (node) => node.textContent.trim().replace(/\s*\d+\+?$/, "");
    const node = [...document.querySelectorAll("#tqTopNav div")]
      .find((candidate) => name(candidate) === wanted
        && candidate.getBoundingClientRect().width > 0
        && candidate.getBoundingClientRect().height > 0);
    node?.click();
    return Boolean(node);
  }, label);
  if (!clicked) throw new Error(`navigation item not found: ${label}`);
}

// A settings RAIL entry - a page, a section, or one of Docs' documents. These are divs, not
// buttons, so the button-based helpers in the tests cannot reach them.
export async function clickRail(page, label) {
  // THE CANVAS (0.3.7.0) has no Settings rail: the same entries are the cards of a Settings browse card's list - a
  // document open over its list goes Back first, then the card with that title is opened
  if (!(await page.$("#tqSettingsRail"))) {
    // a rail GROUP heading is the list's grouping in the canvas: "clicking" it is being on the list
    if (["Operator documents", "Profiles", "Skills"].includes(label)) {
      await page.evaluate(() => document.querySelector("[data-tq-browse-chip][aria-pressed=true]")?.click());
      await page.waitForSelector("[data-tq-browse-card]");
      return;
    }
    const card = (wanted) => [...document.querySelectorAll("[data-tq-browse-card]")].find((c) =>
      (c.querySelector("p")?.textContent || "").trim() === wanted && c.getBoundingClientRect().width > 0);
    await page.waitForFunction((src, wanted) => {
      if (new Function("return " + src)()(wanted)) return true;
      document.querySelector("[data-tq-browse-chip][aria-pressed=true]")?.click();
      return false;
    }, { polling: 300, timeout: 20000 }, card.toString(), label);
    await page.evaluate((src, wanted) => new Function("return " + src)()(wanted).click(), card.toString(), label);
    return;
  }
  const find = (wanted) => {
    const rail = document.getElementById("tqSettingsRail")?.parentElement;
    return [...(rail?.querySelectorAll("div") || [])].find((d) => d.textContent.trim() === wanted
      && d.childElementCount === 0 && d.getBoundingClientRect().width > 0);
  };
  await page.waitForFunction(`(${find})(${JSON.stringify(label)}) != null`);
  await page.evaluate((wanted, src) => { new Function("return " + src)()(wanted).click(); },
    label, find.toString());
}

export async function waitForBody(page, text, timeout = 10000) {
  try {
    await page.waitForFunction((wanted) => document.body.innerText.includes(wanted), { timeout }, text);
  } catch (error) {
    const rendered = (await bodyText(page)).slice(0, 1200);
    throw new Error(`did not render ${JSON.stringify(text)} at ${page.url()}\n${rendered}`, { cause: error });
  }
}

// light or dark as a person picks it: the app no longer follows the computer's own setting (appTheme.js, 2026-12-31)
export const inTheme = (page, theme) => page.evaluate((v) => {
  localStorage.setItem("taskuary.theme", v);
  window.dispatchEvent(new StorageEvent("storage", { key: "taskuary.theme", newValue: v, storageArea: localStorage }));
}, theme);
