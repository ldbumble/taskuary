// WHAT THE PAGE DRAWS BESIDE WHAT IS ON THE STAGE: the rail, the stage, or both - the one place it is decided (FeedView).
//
// Setup's own screen takes the whole width (the owner, 2026-11-03: "the welcome screen should take up the entire screen not just the left
// side"), and nothing else does: a task or a page drawn over setup - by Back, Next, a row, a link or search - is drawn with its rail like any
// task (the owner, 2026-12-07: "i hit back in setup mode and it went back to task without the rail??? that's dumb.."). Below md there is
// room for one: whatever is opened slides over the rail unless the rail was asked for.
// `setupMode`: setup is open; `setupOver`: a task or a page is drawn over it; `stage`: something is on the stage.
export const pageLayout = ({ setupMode = false, setupOver = false, narrow = false, stage = false, railOnNarrow = false }) => {
  const folded = setupMode && !setupOver;
  return { folded, railShown: !folded && (!narrow || !stage || railOnNarrow), stageShown: folded || !narrow || (stage && !railOnNarrow) };
};
