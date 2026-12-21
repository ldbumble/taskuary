// RUN WITHOUT ASKING, ONE TASK (the owner, 2026-12-20: "on the new tab where you start a task it should have yolo mode but yes sending things,
// paying money need approval. so this is only for that task"): one pill, in New and on a task's head. On, every card the task raises is pressed
// for him as it stands (yolo.py); what sends to people or pays still waits for his press.
import React from "react";
import { Toggle } from "./DebatePicker.jsx";

export const YOLO_TIP = "Run without asking: this task's approvals are pressed for you as they come up. Sending to people and paying still wait for your press.";

export default function YoloSwitch({ on, onChange, busy = false }) {
  return <span data-tq-yolo={on ? "on" : "off"} style={{ display: "inline-flex" }}><Toggle label="Approvals" busy={busy} testid="yolo" items={[
    { text: "Asks first", on: !on, press: () => on && onChange(false), title: "Every approval waits for your press." },
    { text: "Runs without asking", on: !!on, press: () => !on && onChange(true), title: YOLO_TIP }]} /></span>;
}
