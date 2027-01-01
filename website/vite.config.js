// Builds straight into the Python package: taskuary/web/{index.html, assets/*} is what
// FastAPI serves and what pip/PyInstaller ship - node is a build-time dependency only.
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { copyFileSync, mkdirSync, readdirSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";

// The desktop server reads this directory while we build. Publish the entry page
// last and retain one generation of lazy chunks for tabs still on the old page.
function publishDesktop() {
  const web = fileURLToPath(new URL("../taskuary/web", import.meta.url));
  const previous = fileURLToPath(new URL(".previous-assets", import.meta.url));
  let entry;
  return {
    name: "publish-desktop", apply: "build", enforce: "post",
    generateBundle: { order: "post", handler(options, bundle) {
      if (resolve(options.dir) !== resolve(web)) return;
      entry = bundle["index.html"];
      if (!entry) this.error("Desktop build has no index.html");
      delete bundle["index.html"];
    } },
    writeBundle(options, bundle) {
      if (!entry || resolve(options.dir) !== resolve(web)) return;
      const assets = join(web, "assets");
      const stale = readdirSync(assets).filter(name => /-[\w-]{8}\.(js|css)$/.test(name) && !bundle["assets/" + name]);
      const temp = join(web, ".index-" + process.pid);
      writeFileSync(temp, entry.source);
      renameSync(temp, join(web, "index.html"));
      if (!stale.length) return;
      mkdirSync(previous, { recursive: true });
      for (const name of stale) copyFileSync(join(assets, name), join(previous, name));
      for (const dir of [assets, previous]) {
        for (const name of dir === assets ? stale : readdirSync(previous).filter(n => !stale.includes(n) && /-[\w-]{8}\.(js|css)$/.test(n))) {
          try { unlinkSync(join(dir, name)); }
          catch (err) { if (!["EBUSY", "EPERM", "ENOENT"].includes(err.code)) throw err; }
        }
      }
    },
  };
}

// Outside the static demo every reader of demoApi.js checks DEMO first and never touches the recording, yet the
// recording (400 KB of fixtures plus the scripted world) was parsed and run on every page load. There the module
// is demoOff.js, which answers the same names with "not the demo".
const demoOff = (mode) => loadEnv(mode, fileURLToPath(new URL(".", import.meta.url)), "VITE_").VITE_DEMO === "1" ? []
  : [{ find: /^\.\/demoApi\.js$/, replacement: fileURLToPath(new URL("./src/demoOff.js", import.meta.url)) }];

const publicDemoPage = {
  name: "public-demo-page",
  transformIndexHtml(html) {
    const title = "Taskuary interactive demo · Explore real agent workflows";
    const description = "Explore a sample Taskuary workspace. Follow an email-triggered task, read agent research and reports, and see how drafts and proposed changes are reviewed.";
    const url = "https://taskuary.com/demo/";
    const image = "https://taskuary.com/og.png";
    const metadata = [
      ["name", "description", description],
      ["property", "og:type", "website"],
      ["property", "og:title", title],
      ["property", "og:description", description],
      ["property", "og:url", url],
      ["property", "og:image", image],
      ["name", "twitter:card", "summary_large_image"],
      ["name", "twitter:title", title],
      ["name", "twitter:description", description],
      ["name", "twitter:image", image],
    ];
    return {
      html: html.replace("<title>Taskuary</title>", `<title>${title}</title>`),
      tags: [
        { tag: "link", attrs: { rel: "canonical", href: url } },
        ...metadata.map(([attribute, key, content]) => ({ tag: "meta", attrs: { [attribute]: key, content } })),
        { tag: "noscript", injectTo: "body-prepend", children: `<main>
          <h1>Explore the Taskuary demo</h1>
          <p>Step into a sample workspace where email and other incoming work can start a task. Open a case study to see the original request, the agent’s work, and the finished answer or draft waiting for review.</p>
          <p>Enable JavaScript to open the workspace, or read the <a href="/docs/tour">Taskuary walkthrough</a>.</p>
        </main>` },
      ],
    };
  },
};

export default defineConfig(({ mode }) => ({
  plugins: [react(), publishDesktop(), mode === "demo" && publicDemoPage],
  // the browser harness gives each checkout its own dep cache: worktrees share node_modules through a junction, and a config
  // whose root differs re-optimized the one shared cache under another checkout's open page (browser/harness.mjs)
  ...(process.env.TASKUARY_VITE_CACHE ? { cacheDir: process.env.TASKUARY_VITE_CACHE } : {}),
  resolve: { alias: demoOff(mode) },
  build: { outDir: "../taskuary/web", emptyOutDir: mode === "demo" },
  // TASKUARY_API points the dev server at another backend (a --demo instance, a blank home) without touching the one you run
  server: { proxy: { "/api": { target: process.env.TASKUARY_API || "http://127.0.0.1:7787", ws: true } } },
}));
