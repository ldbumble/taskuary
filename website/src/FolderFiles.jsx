// A FOLDER THE AGENT HANDED HIM (show's `files`, agenttools._folder_row): one artifact listing its files where they are on his computer -
// each opened there by a click (Explorer, Finder or the file manager, the file selected), and the folder itself by Open folder. Read-only
// acts on his own screen, through the task's one path door (POST /api/tasks/<tid>/local-path, localpaths.py); each says what came of it.
import React, { useState } from "react";
import { Box, Button } from "@mui/material";
import FolderIcon from "@mui/icons-material/FolderOutlined";
import FileIcon from "@mui/icons-material/InsertDriveFileOutlined";
import api from "./api.js";
import { Ticket } from "./Artifact.jsx";
import { DIM, INK } from "./theme.jsx";

const size = (n) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : n >= 1e3 ? `${Math.round(n / 1e3)} KB` : `${n} B`);
const opened = (r, folder) => (r.data?.opened ? (folder ? "opened in your file manager" : "shown in your file manager") : r.data?.note || "");

export default function FolderFiles({ folder }) {
  const [said, setSaid] = useState({});
  const open = (path, isFolder) => { setSaid((s) => ({ ...s, [path]: "" }));
    api.post(folder.url, { open: path }).then((r) => opened(r, isFolder), (x) => x?.response?.data?.detail || "it did not open")
      .then((w) => setSaid((s) => ({ ...s, [path]: w }))); };
  const note = (p) => said[p] ? <span data-tq-folder-said="" style={{ color: DIM, fontWeight: 400 }}> — {said[p]}</span> : null;
  return (
    // ...A TICKET (docs/card-design-d): Folder and where it is on the stub, its files on the right, Open folder in its bar
    <Ticket word="Folder" title={folder.title || folder.name} data-tq-shown-folder={folder.name} facts={[{ label: "Where", value: folder.path, title: folder.path }]}
      bar={<Box className="tq-tk-bar"><Box className="tq-tk-row">{note(folder.path) && <span className="tq-tk-said">{note(folder.path)}</span>}
        <Button size="small" variant="outlined" data-tq-open-folder="" onClick={() => open(folder.path, true)} startIcon={<FolderIcon fontSize="small" />}>Open folder</Button></Box></Box>}>
      {!folder.files.length && <Box sx={{ color: DIM, fontSize: 15 }}>It is empty.</Box>}
      <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0 }}>
        {folder.files.map((f) => (
          <Box component="li" key={f.path} sx={{ display: "flex", alignItems: "center", gap: 0.75, py: 0.5, fontSize: 14, color: INK }}>
            {f.folder ? <FolderIcon sx={{ fontSize: 16, color: DIM }} /> : <FileIcon sx={{ fontSize: 16, color: DIM }} />}
            <span>
              <a href={`file://${f.path}`} title={f.path} data-tq-folder-file={f.name} onClick={(e) => { e.preventDefault(); open(f.path, f.folder); }}
                style={{ color: "var(--tq-link, #55697a)", fontWeight: 600, textDecoration: "none" }}>{f.name}</a>
              {!f.folder && <span style={{ color: DIM }}> · {size(f.size)}</span>}{note(f.path)}
            </span>
          </Box>))}
      </Box>
    </Ticket>
  );
}
