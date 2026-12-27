// Every way into a replay opens the one popup: Share on a task, and the agent script under Report a problem. They ask, TaskHubPage listens
// (as openBugReport does), so the popup outlives the menu or the dialog that asked for it.
export const REPLAY_EVENT = "tq-replay";
export const openReplay = (task) => window.dispatchEvent(new CustomEvent(REPLAY_EVENT, { detail: { task: Number(task) } }));
