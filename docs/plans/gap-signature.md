# gap-signature: his post signature is a fact, not a part of the card

The owner's OK, 2026-12-11. Was: `signatures.post_card` split a post into words + his saved post signature, the card drew the
signature as its own box, `proposals._edited` joined it under the words at the press, and `connectorcatalog.too_long` counted it and
refused "...which Taskuary puts under every post". Asked for "Taskuary at the bottom", it fought the agent, doubled the footer, refused X.

Now (one road, the email one): `signatures.told` - already in every task agent's brief (general.py) - carries
`his saved post signature: "..."` beside the email line. The agent's proposal is the whole post; the card shows exactly it, his edit
is what goes (rule 11), nothing is appended at the press, and the limit is counted on the card's words.

Deleted: `post_card`, `owned`, `post_words`, `post_said`, `SIG`; the card's Signature box, `SIG`/`postWords` in actionCard.js; the
signature lines of `_edited`, the queue, `validate`, `too_long` and `events` (the "On the card ..." line). Settings help now says it is
offered to the agent as his usual sign-off.

Email: untouched. It is a different code path (`for_review`/`agent_signed` sign a draft as it is filed); only `told` is shared, and
its email sentence is unchanged. No locked contract test pinned the appended post signature.

Tests: test_agent_toolbox (card = agent's words, press sends them, X counted on the card), website/test/actionCard.test.mjs.
