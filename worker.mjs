// Cloudflare Workers entry point for taskuary.com. The site is static, but these two API
// endpoints need to run before the static asset layer. The handlers remain shared with Pages so
// a fork can deploy either way without maintaining two versions of the analytics code.
import { onRequestGet as readEvents, onRequestPost as recordEvents } from "./functions/api/ev.js";
import { parseMascot, renderMascot } from "./site/email/mascots.js";

class Statement {
  constructor(sql, query) { this.sql = sql; this.query = query; this.args = []; }
  bind(...args) { this.args = args; return this; }
  run() { return this.sql.exec(this.query, ...this.args); }
  async all() { return { results: Array.from(this.run()) }; }
}

// A tiny D1-shaped adapter lets the same audited event handlers run against a built-in,
// SQLite-backed Durable Object. Its binding is automatic.
export class StatsStore {
  constructor(ctx, env = {}) {
    this.env = env;
    this.sql = ctx.storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS ev (
      Id INTEGER PRIMARY KEY, At TEXT NOT NULL, Sid TEXT NOT NULL, Kind TEXT NOT NULL,
      What TEXT DEFAULT '', N INTEGER DEFAULT 0, Page TEXT DEFAULT '', Ref TEXT DEFAULT '',
      Country TEXT DEFAULT '', Mobile INTEGER DEFAULT 0
    ); CREATE INDEX IF NOT EXISTS ev_at ON ev(At); CREATE INDEX IF NOT EXISTS ev_sid ON ev(Sid);`);
    this.db = {
      prepare: (query) => new Statement(this.sql, query),
      batch: async (statements) => statements.map((statement) => statement.run()),
    };
  }

  fetch(request) {
    const handler = request.method === "POST" ? recordEvents : request.method === "GET" ? readEvents : null;
    return handler ? handler({ request, env: { ...this.env, DEMO_EVENTS: this.db } })
      : new Response("Method not allowed", { status: 405, headers: { Allow: "GET, POST" } });
  }
}

const analytics = async (request, env) => {
  const handler = request.method === "POST" ? recordEvents : request.method === "GET" ? readEvents : null;
  if (!handler) return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, POST" } });
  // Keep compatibility with the original D1 deployment when a fork already has that binding.
  if (env.DEMO_EVENTS) return handler({ request, env });
  const namespace = env.ANALYTICS_STORE;
  if (!namespace) return handler({ request, env });
  return namespace.get(namespace.idFromName("taskuary.com")).fetch(request);
};

// The original public image paths still work in signatures that were already copied.
// Only the validated path varies the cache key. Never cache recipient query strings.
async function mascot(request, url, path, ctx) {
  if (!["GET", "HEAD"].includes(request.method)) {
    return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
  }
  const key = url.origin + url.pathname;
  const cache = globalThis.caches?.default;
  let response = await cache?.match(key);
  if (!response) {
    response = new Response(await renderMascot(path), {
      headers: { "Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff" },
    });
    if (cache && ctx) ctx.waitUntil(cache.put(key, response.clone()));
  }
  return request.method === "HEAD" ? new Response(null, { headers: response.headers }) : response;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.protocol === "http:" && url.hostname === "taskuary.com") {
      url.protocol = "https:";
      return Response.redirect(url, 308);
    }
    if (url.pathname.startsWith("/email/")) {
      const asset = url.pathname.slice("/email/".length);
      if (parseMascot(asset)) return mascot(request, url, asset, ctx);
    }
    const path = url.pathname.replace(/\/$/, "") || "/";
    if (path === "/api/ev") return analytics(request, env);
    return env.ASSETS.fetch(request);
  },
};
