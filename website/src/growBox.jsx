import React from "react";
import "./growBox.css";

// One fixed writing area across the task, assistant and coding composers.
// Ignore assistant-ui's autosize callback. Let the browser follow the caret
// inside the textarea without ever resizing the conversation on input.
export const GrowBox = React.forwardRef(function GrowBox({ className = "", onHeightChange: _, ...props }, ref) {
  return <textarea {...props} rows={2} ref={ref} className={`${className} tq-grow`.trim()} />;
});
