# gap-sign-pay: email signs like posts; paying is a card he presses

The owner's answers, 2026-12-11. Audit rows 1-3 (origin/audit-in-the-way).

**1. Email.** Was: `signatures.agent_signed` → `responder.signed` cut the agent's sign-off/closing/name lines and put his saved block on,
`as_sent`/`chat_said` rewrote its words to plain text at filing and at the send, the reply box (signature.js) did the same to any draft,
`keep()` re-signed waiting cards, the agent was told "in place of yours", and `brief._SIGN_AS` rewrote SOUL's "Sign as".
Now: `signatures.told` gives `his saved email signature: "..."` and his post one inside `memory.of_task`, the one block every road hands
its agent (general's second road deleted); the propose tool's `text` says an email goes as plain text. What the agent proposes is
the whole letter; the card shows it; his press sends it. An empty box he writes in still opens on his block. A routine's writer (outbox) gets
the mailbox's signature as a fact. Deleted: agent_signed, replaced/_say_ending/ENDING, as_sent, signed/with_signature/own_names/chat_said,
keep's re-sign, _SIGN_AS, wrapup's `ends_with`, signature.js's strip/append, versionPick's `put`.
Tests: test_signature_layer (sign-off goes as shown; none goes without; Markdown goes as shown; the facts name it), website signature tests.
Pre-existing reds, same on origin/gap-signature: test_signin code-after-saved-sign-in (2), test_card_invariants[3,17], test_agent_sends_are_proposals final-post.

**2. Paying.** Was: `pay` NEVER - refused with "hand_over, he pays there himself", no card. Now: `pay` is PRESS, and in `presspolicy.FLOOR`
so no standing answer moves it (an earlier yes on the task, a trusted repo; no routine executor pays). The browser guard returns
amount/currency/payee for money; the card (`browser_act`, and the desktop's) carries `pays` and says "- 412.50 USD to Payworth" (a part the
page did not show is said as not shown). His press runs exactly that click once; a second press does nothing; the next Pay is a new card.
`gate.brief` lists paying with posting and deleting (one sentence deleted).
Touched in presspolicy: TABLE (~52-62), FLOOR (~83), rows() (~232: it hid FLOOR rows; now hides only cli_safety_ask). Not 270-290.
Tests: test_presspolicy, test_gate, test_browser_gate (card with amount and payee, pays once, no standing yes).

No locked contract test pinned either old behaviour.
