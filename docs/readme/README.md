# README and tour screenshots

The English and Chinese READMEs open with an 18-second film. GitHub displays the silent loop in `taskuary-in-motion.webp`. The linked `Taskuary.mp4` has the original soundtrack and 1080p video. The renderer captures the bakery task (TQ-0037) from the bundled demo in `site/demo`, including the supplier email, cost chart, draft and simulated send. It adds camera moves, captions, a cursor and music.

Set `FFMPEG_PATH` to an FFmpeg executable with `libwebp_anim` and `libx264`, or install `imageio_ffmpeg` for Python. Run `node website/render-readme-film.mjs --proof` from the repository root to check the crops in `.codex-tmp/readme/film`. Use `--reuse` to render both formats from those captures or `--encode` to regenerate both from the local master. Running without flags captures and renders in one pass. The separate routing diagram comes from `website/render-readme-triage.mjs`.

The README and [tour](../site/tour.md) use three screenshot crops and a coding summary based on the fictional session in `taskuary/demo.py`. The summary condenses the terminal transcript for readability. Run `node website/render-showcase.mjs --code` to rebuild it independently.

From the repository root, install the frontend dependencies in `website` and activate the project Python environment. Use Node 22 and a local Chrome or Edge installation.

```powershell
$env:TASKUARY_BROWSER_PLAIN_ENV='1'   # local Windows browser only
node website/capture-readme-app.mjs --showcase
node website/render-showcase.mjs
node website/render-readme-film.mjs
```

The capture saves 2× screenshots to `.codex-tmp/readme/retina-*.png`. The renderer lays out the post, dashboard and invoice using browser crops. Inspect the four `preview-*.png` files in the scratch folder for cropping and private data before using `work-*.png` from this folder. If the layout changes, adjust the crop coordinates in the renderer.

## Earlier walkthrough images

The hero is kept separately at
`docs/hero.webp`: the Game being played on the demo's own list - a reply sent, tasks marked done, a round of five finished.
Regenerate it with `npm exec --yes --package=node@22 -- node website/capture-hero.mjs` (FFmpeg as below). It is an
animated WebP because the same motion costs 20 MB as a GIF; the capture steps the page's clock one frame per
screenshot, so every frame is exactly 50 ms apart. `--encode` re-encodes the last frames without a browser, and `--video out.mp4` writes them as a film too. These images follow the general agent's invented working day
(taskuary/demo.py `seed_agent_day`) through the current React interface, then show a few key
features. The calendar GIF replays the app's meeting entrance and clock pulse.
`06-morning.png` is its static alternative. The privacy SVG is an illustrated flow.

### Regenerate earlier captures

From the repository root, with frontend dependencies installed, Node 22+, a local
Chromium browser, and FFmpeg (or Python's `imageio_ffmpeg`):

```powershell
npm exec --yes --package=node@22 -- node website/capture-readme.mjs --extras
$env:TASKUARY_BROWSER_PLAIN_ENV='1'   # a local Windows run; CI never sets it
npm exec --yes --package=node@22 -- node website/capture-readme-app.mjs
npm exec --yes --package=node@22 -- node website/render-readme.mjs
```

The task-view pictures - 02 a task as one chat, 03 the LinkedIn post the agent set up, 04 Next steps holding the
reply after a second mail joined the thread, 05 the chat window over the row, 12 an FYI batch, 13 a report, 14 the dashboard
the agent built, 15 the agent recommending closing after the owner answered, 16 a browser hand-over - come from
`capture-readme-app.mjs`. It starts the browser harness (`website/browser/harness.mjs`): the real backend on a scratch home
seeded with the demo world, outbound sockets blocked. Every one of those tasks is part of the demo world itself, so
`taskuary --demo` and taskuary.com/demo show the same chats. Each is the Taskuary pane at 1440 wide, the rail left out, at the
height its chat needs. To frame only those, add `--app-only` to the render.

The capture starts and closes its own local Vite server and browser. It uses demo
mode, with a capture-only fixture for the calendar, morning digest, current
Timeline response format, CLI cards, and Hub comments. No live account is read,
connected, or changed. The fixture clock is September 3, 2026, at 10:24 local time.

Raw screenshots and animation frames stay in ignored `.codex-tmp/readme/`. The README links carry a `?v=` cache-buster; change it when the pictures change.
Framing lives in `website/render-readme.mjs`: a plain white page with neutral grey type, so the only colour is the
app's own. Most pictures are cropped to a whole card by `card()` in the capture (the smallest box holding given words,
the window grown until none of it is scrolled away, the rest of the chat hidden), so no frame cuts a card's edge;
the rest keep a clip in the shot list. Screenshots are captured at double resolution and framed at 1200 pixels wide.
Product source files and the deployed demo are unchanged.

The first image is the opening card beside the work rail, in the full demo on a fresh chat. It keeps the
filename `01-timeline-sources-and-times.png` from when it showed the Timeline (removed 2026-10-15), so the
README's links stay put; `--timeline-only` captures nothing current.
The LEARNED.md image uses authored example lessons in the real document editor.
To recapture and frame just those two images, add `--memory-update` to both commands.
For just the CLI connections image (including Qwen Code), use `--cli-only`.
For the four key-feature images (CLI, Hub, handoffs, LEARNED.md), capture and render with `--extras-only` (all of them: `--extras`).
For just the first image (the opening card in the full demo, on a fresh chat), use `--home-only` with both commands.

The Hub capture (08) shows "Nothing posted yet" against the current demo fixture (not yet looked into),
so `08-hub.png` is the earlier frame; check it before replacing it.

Review every final image at README width after regenerating: titles, amounts,
source context, action buttons, and the ends of cards must remain visible.
