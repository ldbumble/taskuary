// A REPLY OWED IS NOT A SUGGESTED REPLY (the owner's stress run, 2026-11-05): while the agent worked, the chat drew "Suggested reply" over a
// bare "To Ray Colton" with nothing under it - the envelope of a reply nobody had written yet. In the chat the reply's place stands once there
// is a reply in it: a draft waiting, or one that was sent - one that did not go is greyed in its own turn. No React, so it runs under bare node.
export const chatReplyShown = ({ replyMessage, pendingReview, sentReview } = {}) =>
  !!replyMessage && !!(pendingReview || sentReview);
