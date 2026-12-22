// THE FILES A TURN MADE, DRAWN IN IT (the owner, 2026-11-05: "the post and images are as artifacts separate not inline???"): a picture as the
// picture, a report, sheet or document as its preview - under the turn that made it (taskOutputs.turnFiles), its name and a press on the
// picture opening it over the chat (FileDialog), Download beside it.
// SEVERAL ARE ONE ARTIFACT (the owner, 2026-11-24: "it put in 9 files as cards? it should combine them" ... "like the bulk action card, same
// idea - one card showing all the items"): the count as its label (filesLabel), the bulk card's rows (Artifact Items) - each its name, kind and
// size, its Download - and ONE preview under them, of the row picked (the first until he picks another)
import React, { useState } from "react";
import { Box } from "@mui/material";
import { attUrl, useSave } from "./fileSave.js";
import { CopyFile, FileDialog, isText, Preview } from "./PublishedPages.jsx";
import { fileKind, filesLabel, mediaFit, sizeWords } from "./taskOutputs.js";
import Artifact, { Items } from "./Artifact.jsx";
import ExportMenu from "./ExportMenu.jsx";

const isPic = (f) => /^image\//.test(f?.content_type || "") && !/svg/.test(f?.content_type || "");
// ...A PAGE HE WORKS IN - a dashboard an agent built as a page - takes the chat's width and most of its height (locked rule 14: a dashboard alone
// is wider than a card; publishedPages.css), and its name's row says its press opens it large
export const isPage = (f) => f?.preview === "page" && /html/.test(f?.content_type || "");

// ...what the file is, drawn: the picture itself or its preview - the one body a single file and a group's picked row both show. A group's
// row with no preview of its own (a deck, a workbook on an install with no openpyxl) shows what its "open" did before files were grouped -
// Preview's own line that there is none (walk 19: pressing the pptx and xlsx rows opened nothing)
const Body = ({ f, onView, picked }) => isPic(f)
  ? <div className="tq-published-picture" {...(mediaFit(f) ? { "data-tq-natural": "" } : {})}>
      <img src={attUrl(f)} alt={f.name} loading="lazy" decoding="async" width={f.dims?.[0]} height={f.dims?.[1]} onClick={() => onView(f)}
        style={{ cursor: "zoom-in", objectFit: "contain", ...(mediaFit(f)?.media || { maxHeight: 320 }) }} /></div>
  : f.preview || picked ? <Preview key={f.path} page={f} /> : null;

// ONE CALL, ONE HAND-OVER (the card gallery, 2026-11-25: a chart and its workbook, each shown by its own call, stood as one "2 files"): what
// one `show` handed is one artifact, drawn at the step that showed it (GeneralWorkspace StepFiles)
export default function TurnFiles({ files }) { return files?.length ? <Group files={files} /> : null; }

function Group({ files }) {
  const [viewing, setViewing] = useState(null), [pick, setPick] = useState(null), [err, save, saved] = useSave();
  const one = files.length === 1, f = files.find((x) => x.path === pick) || files[0];
  const items = one ? [] : files.map((x) => ({ id: x.path, target: x.title || x.name, line: [fileKind(x), sizeWords(x.size)].filter(Boolean).join(" · "),
    picked: x === f, onPick: () => setPick(x.path), tail: <ExportMenu icon file={x} save={save} data-tq-download="" /> }));
  return (
    <div className="tq-published" data-tq-turn-files="">
      {one
        ? <Artifact fill={isPage(f)} className={`tq-published-page${isPage(f) ? " tq-turn-page" : ""}`} data-tq-turn-file={f.path} style={mediaFit(f)?.box}>
            <div className="tq-published-row">
              <button type="button" className="tq-published-name" onClick={() => setViewing(f)} title={isPage(f) ? "Open it large" : "Open it here"}>
                <b title={f.title || f.name}>{f.title || f.name}</b><span>{[fileKind(f), sizeWords(f.size)].filter(Boolean).join(" · ")}
                  {isPage(f) && <> · <span data-tq-open-large=""><svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6"><path d="M7 1h4v4M11 1 7 5M5 11H1V7M1 11l4-4" /></svg>Open large</span></>}</span></button>
              {isText(f) && <CopyFile f={f} />}
              <ExportMenu file={f} save={save} data-tq-download="" />
            </div>
            <Body f={f} onView={setViewing} />
          </Artifact>
        : <Artifact className="tq-published-page" data-tq-file-group={files.length} data-tq-turn-file={f.path}>
            <Box className="tq-published-list tq-card-pad">
              <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 0.5 }}>
                <Box data-tq-artifact-label="" className="tq-card-title" sx={{ flex: 1 }}>{filesLabel(files)}</Box>
                <ExportMenu files={files} save={save} data-tq-download-all="" />
              </Box>
              <Items items={items} />
            </Box>
            <Body f={f} onView={setViewing} picked />
          </Artifact>}
      {err && <div className="tq-published-note" data-tq-file-error="">{err}</div>}
      {saved && <div className="tq-published-note" data-tq-file-saved="">{saved}</div>}
      <FileDialog file={viewing} files={files} onClose={() => setViewing(null)} />
    </div>
  );
}
