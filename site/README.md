# taskuary.com

The landing page. Static — `index.html`, the interactive Three.js Studio hero under `workspace/`,
the icon, and a social card. No build step, no framework, nothing to install.

The interactive demo is built to `site/demo/` with `npm --prefix website run build:demo`
and is served at `https://taskuary.com/demo/`. The default opens the full sample inbox.
Use [the guided request](https://taskuary.com/demo/?demo=guided) to walk through a simulated approval. Both use fictional data. Check the routing with `node --test test/demoNumbers.test.mjs` from `website/`.

Run `npm --prefix website run build:docs` to regenerate the docs and sitemap after changing the page manifest.
The landing page's optional Studio starts collapsed.

## The Release Desk

`/tour/` is a standalone, scroll-controlled 3D dramatization of a Taskuary Debate review. It uses the Three.js modules under `workspace/vendor/` and an original instrumental cue (`tour/score.mp3`). Serve `site/` as the web root. Scroll, use the arrow keys or chapter buttons, or press Play. Audio is opt-in. The sample inbox stays at `/demo/`.

For a deterministic film render, open `/tour/?render` at 1920 by 1080 and device scale 1. Call `window.drawTour(seconds)` for each frame from 0 to just before 28 seconds. It returns a base64 JPEG with the film titles and no player controls. Encode the sequence at the sampling rate and add the score from time zero.

## Deploy (Cloudflare Workers)

The existing `taskuary` Workers project deploys both the static site and its two tiny analytics
endpoints from one command. `wrangler.jsonc` serves `site/` as static assets and sends `/api/*`
through `worker.mjs` first:

1. Cloudflare dashboard → the `taskuary` Worker → **Settings → Builds** → connect
   `ldbumble/taskuary`, production branch `master`.
2. Leave the build command empty and use deploy command **`npx wrangler deploy`**.
3. Keep `taskuary.com` and `www.taskuary.com` under the Worker's custom domains.

Every push to `master` redeploys. A one-off deployment is simply `npx wrangler deploy`.

## Editing

- `index.html` — the whole page. The palette is the app's own ("Beacon": `website/src/theme.jsx`),
  type is IBM Plex from Google Fonts.
- `workspace/` — the interactive Three.js hero. Work arrives beside the room, agents collect it,
  desks assemble as needed, and Nora raises her hand with a draft. It supports mouse, touch,
  keyboard navigation, and `prefers-reduced-motion`.
- `floor.js` — the previous canvas hero, retained for reference but no longer loaded by the page.
- `og.png` — the 1200×630 social card, cropped from `docs/screenshot-floor.png`.
- The Download button is the installer only (2026-11-02): `publish.yml` attaches `TaskuarySetup.exe` to every tagged
  release, so `https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe` is always the newest.
  The one-file `Taskuary.exe` is still attached for the builds that update from it, but no page links to it.

## Counting the demo

Nothing counted anything until now, so "did anyone try it?" had no answer. Two first-party
pieces, no third-party script and no cookie:

- `site/index.html` sends `open` when the page loads and `cta` when someone clicks Try it now,
  Download or View source.
- The demo bundle (`website/src/demoTrack.js`) sends `open`, `tab`, `row`, `verdict`, `ask`,
  `dwell` (15s/1m/3m/10m) and `leave` with the seconds spent — never a word the visitor typed,
  and only when the page is served from `taskuary.com`.

Both POST to `functions/api/ev.js`, routed by `worker.mjs`. The Worker keeps the events in its own
SQLite-backed `StatsStore`; `wrangler.jsonc` creates and binds it automatically on deployment.
There is no database id or manual database binding to configure. A fork that already has the old
`DEMO_EVENTS` D1 binding can keep using it.

Reading the stats is public, like collecting them: `/stats` and `GET /api/ev` need no login. The counts
are of anonymous tab sessions; nothing in them names a person.

Read it at **`https://taskuary.com/stats.html`** - a dashboard in plain words: downloads first (with
downloads per day), visitors (and the week-on-week change), who tried the demo and who stayed a minute, how visitors came in
(the site, the site then the demo, or straight to the demo), visitors per day, what site visitors did next, where visitors came
from, countries, what demo visitors did and how long people stayed. The page is not linked from the site and has no data of
its own; it reads `/api/ev`. The landing page and the demo share one tab id (`tq_demo_sid`), so a visit that goes on into the
demo is one visitor - before 2026-10-15 the landing page ran two counters and every visit counted twice.
