import React, { useEffect, useState } from "react";
import { Alert, Box, Button, MenuItem, TextField, Typography } from "@mui/material";
import MicNoneIcon from "@mui/icons-material/MicNone";
import { CardHead, CardRows, useRows } from "./CardRows.jsx";
import { DIM } from "./theme.jsx";
import { Crumb, MicButton, useVoiceReady } from "./ui.jsx";
import { browserRecogniser } from "./dictation.js";
import { chooseVoice, voiceChoice } from "./voiceChoice.js";
import api from "./api";

function TestMic({ onActive, onInterim, ...props }) {
  useEffect(() => () => { onActive(false); onInterim(""); }, [onActive, onInterim]);
  return <MicButton {...props} onActive={onActive} onInterim={onInterim} />;
}

export default function BuiltinVoice({ onBack }) {
  const voice = useVoiceReady();
  const [choice, setChoice] = useState(voiceChoice);
  // ...and follows a choice made elsewhere: the mic's own "Use Groq" when this browser's speech service is down (micFix)
  useEffect(() => { const f = () => setChoice(voiceChoice()); window.addEventListener("taskuary-voice-choice", f); return () => window.removeEventListener("taskuary-voice-choice", f); }, []);
  const [text, setText] = useState("");
  const [interim, setInterim] = useState("");
  const [active, setActive] = useState(false);
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);
  const check = async () => {
    setChecking(true); setError("");
    try { await api.get("/api/voice/status", { params: { builtin: true, refresh: true } }); voice?.recheck(); }
    catch { setError("Could not check voice availability. Try again."); }
    finally { setChecking(false); }
  };
  const browser = !!browserRecogniser();
  const select = (value) => {
    try { chooseVoice(value); setChoice(value); setError(""); }
    catch { setError("This window could not save the microphone choice. Allow site storage and try again."); }
  };
  const at = useRows("pick"), name = { auto: "Automatic", windows: "Windows", browser: "This browser" }[choice];
  const found = !voice ? null : [voice.builtin && "Windows voice typing", browser && "this browser's speech"].filter(Boolean);
  return <Box sx={{ maxWidth: 760, mx: "auto" }} data-tq-builtin-voice>
    <Crumb section="Connections" onBack={onBack} />
    <CardRows at={at} head={<CardHead logo={<Box sx={{ width: 30, height: 30, borderRadius: 2, flexShrink: 0, display: "flex", alignItems: "center", justifyContent: "center", bgcolor: "var(--tq-inset, #e9e3d8)", color: DIM }}><MicNoneIcon sx={{ fontSize: 17 }} /></Box>}
      name="Windows / browser voice" dot={found?.length ? "var(--tq-success, #47654a)" : "var(--tq-muted, #cfc7b8)"}
      state={!found ? "Checking what is here…" : found.length ? `Here: ${found.join(" and ")}` : "Neither is here. Try an Edge or Chrome tab"}
      desc="Dictation with no key and no other provider: Windows voice typing (the bar Win+H opens, typing into the box) or this browser's own speech service. Both may send audio to their own online services." />}
      rows={[
        { id: "pick", label: "What listens", value: name, body: <>
          <TextField select size="small" label="Microphone provider" value={choice} disabled={active || !voice} onChange={(e) => select(e.target.value)} sx={{ width: 320, maxWidth: "100%", mt: 0.75 }}>
            <MenuItem value="auto">Automatic</MenuItem>
            <MenuItem value="windows" disabled={!voice?.builtin}>Windows speech recognition</MenuItem>
            <MenuItem value="browser" disabled={!browser}>Browser speech recognition</MenuItem>
          </TextField>
          <Typography sx={{ color: DIM, fontSize: 13, lineHeight: 1.5, mt: 1, maxWidth: 560 }}>{choice === "auto"
            ? "Your connected voice card first, then Windows voice typing on this computer, then this browser's speech."
            : "Only this one listens, even with a voice card connected."}</Typography>
          <Typography sx={{ color: DIM, fontSize: 13, lineHeight: 1.5, mt: 0.75, maxWidth: 560 }}>For the microphone buttons in this window. Voice notes keep their own settings.</Typography>
          {error && <Alert severity="error" sx={{ mt: 1.5 }}>{error}</Alert>}
        </> },
        { id: "try", label: "Try it", body: choice === "auto"
          ? <Typography sx={{ color: DIM, fontSize: 13, lineHeight: 1.5 }}>Pick Windows or Browser above to try it here.</Typography>
          : <>
            <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1.25 }}>
              <TestMic key={choice} onText={(line) => setText((old) => old ? `${old} ${line}` : line)} onInterim={setInterim} onActive={setActive} />
              <Typography sx={{ color: DIM, fontSize: 13 }}>Press the mic, say a sentence, then press stop. The words stay here.</Typography>
            </Box>
            <TextField fullWidth multiline minRows={3} label="Microphone test" value={text} onChange={(e) => setText(e.target.value)} />
            {interim && <Typography sx={{ mt: 1, color: DIM, fontSize: 13 }}>{interim}</Typography>}
          </> },
        { id: "help", label: "If it can't hear you", body: <>
          <Typography sx={{ color: DIM, fontSize: 13, lineHeight: 1.5, maxWidth: 600, mb: 1.25 }}>In Windows Settings, under Privacy &amp; security, turn on Speech (Online speech recognition) and Microphone (desktop app access). In a browser, allow the microphone for this page.</Typography>
          <Button size="small" variant="outlined" onClick={check} disabled={active || checking || !voice}>{checking ? "Checking…" : "Check again"}</Button>
        </> },
      ]} />
  </Box>;
}
