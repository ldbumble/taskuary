# Card design: plumbing suggestions

The card design pass (docs/CARD-DESIGN.md) changed presentation only. The items below would make the cards clearer. Each one needs a change to data, an API shape or the agent's tools, so none of them is built. Each item says what it would change and why.

1. **A bulk card's note is said again on every row opened to review.**
   - The call's `why` rides on every item (`agenttools._many`), so each row's own card draws it again under its row ("One note to each approver" three times).
   - The face already says it once when every row shares it (`BulkCard.jsx`).
   - The fix is data: the bulk card could pass its rows a flag that the face spoke the note, so `ReviewCard` inside `InBulk` drops its `why`. Alternatively, the server could leave `why` off items whose call already carries it.
   - It is not done here because whether the face showed the note is decided in `BulkCard`, and threading that through to `ReviewCard` changes the shape the row's card is given.

2. **"Send, copying 1" as a press label.**
   - The email card's press counts its Cc into its own label (`ReviewDecision.jsx`, `sendWord + ", copying N"`).
   - The Cc row already shows who is copied, so the label could simply be "Send".
   - It is not done because the label is what the bar, the phone and the tests call the press (`buttons.json`, the bar verbs). Changing it touches the press's name everywhere it is registered, not just its look.

3. **A question's context (`found`) is never on the card.**
   - `ask_owner` takes `found`: what the agent already knows. The tool drops it for a card (`agenttools.py`, "a field the card does not draw is ignored"), so it is only ever said above the card in the agent's words.
   - A quiet "What I found" line under the card's title (`CardWhy`'s slot) would let the question stand alone.
   - That needs `found` kept on the card's data. It is a change to what the tool stores, which locked rule 1 covers.

4. **A view's bars grow on first draw (0.7s).**
   - `viewSpec.css` animates a chart's bars and a checklist's progress from 0 the first time a view is drawn.
   - Each time the task is opened again, the view is drawn again and the bars grow again. That is motion he did not cause.
   - The suggestion is to run it once per view id (a seen-set like `WIDE`) or not at all. It is not done here because it was a deliberate choice ("ONE MOMENT ON FIRST DRAW"), and the owner should rule on it.

5. **A file card's head could say what made it.**
   - The head says the name, kind and size.
   - A short "made by the agent at 10:13" (the step's time is known to `StepFiles`) would set a file the agent made apart from one it was handed.
   - That needs the step's time passed down to `TurnFiles`, which only gets the files.

6. **Kept press rows across a reload.**
   - A settled card's greyed buttons are kept from how it waited (`PRESSES` in `Artifact.jsx`), in memory.
   - After a reload they are rebuilt from the caller's `keptMoves`, which can differ from what stood (for example, an Advisor's lit pick).
   - Storing the shown press row on the review row when it is pressed would make the settled card exactly what he saw. That is a data change to the review's receipt.

7. **A held form's boxes carry no names.**
   - A press that sends a form shows the boxes the agent filled (`browsergate` `fields`: `{t, v}`).
   - With no box's name kept, the card can show the values but not what each one is: the first stands as a title, the rest as bare lines (for example "Northwind" over "Gail Moreno").
   - Keeping each box's label, aria-label or placeholder as `n` would let the card set them as a To and Subject header is set: a column of names, then their values.
   - It is not done here because it changes what the gate records.

8. **A card's picture does not know its size.**
   - A post card's picture is held at the view's body height (`CARD_MEDIA`, `--v-body`) from its first frame, so the card never grows as it loads.
   - The card's file row is built from the name alone (`taskOutputs.outputRow` with no listing), so it has no `dims`.
   - At phone width a wide picture is narrower than its held box and stands with bands above and below it.
   - With `dims` on the row (the task's listing has them: `outputs.row`), the picture could be drawn at its own ratio, held from the first frame by its `width` and `height` attributes, with no band.
   - It is not done here because that needs the listing passed down to `ReviewDecision`'s picture field.

9. **An act's note and a lead line are two looks for one thing.**
   - Most cards draw the agent's note as `CardWhy`: italic, with a rule beside it.
   - Proposals pass `why=""` (`ReviewDecision.jsx`, `why={proposal ? "" : cardWhy(r)}`), so a settings card's note ("He asked") stands as a plain lead line instead.
   - Drawing every proposal's own `why` through `CardWhy` would give every card one voice.
   - It is not done here because a proposal's lead is also its title's line on some kinds (`proposal.lead`), and splitting the two is a change to what `reviewProposal.present` returns.

10. **The result line beside a mark is one line, cut with an ellipsis.**
    - Where a sent email names its recipients ("to ray.colton@…, copying gail.moreno@nort…") or a link, the line is cut mid-address at the card's edge (whole in its title).
    - It is one line by design, so the card keeps its size at the press.
    - A shorter sentence from the server ("Sent to 2 people") with the addresses a click away would never need the cut. That is a change to `card.py`'s result words.

11. **Checks inherited from the merged `card-width-pane-v2`.**
    - Two of the CI `rule-checks` rows fail on `card-width-pane-v2` alone, and so here once it is merged:
      - `cards.keeps_its_size`: a card first drawn beside the browser pane is 368px wide and goes to 606px when the pane closes.
      - `scene.browser`: `[data-tq-browser-edge]` is not found.
    - Both pass on `next-0501`. They are that branch's to fix (its agent is rebuilding it), not this pass's.

12. **A post sent through the browser becomes a second card in the same frame.**
    - Pressed, a browser post's card ("Post via the browser · Connect · Copy · Dismiss") is redrawn as its held step's card ("Approve · Dismiss"), with a lead line of its own.
    - Its settled row then shows the step's buttons, not the ones it waited with.
    - The step is its own act (locked rule 8: an act whose press needs the agent after it is its own card), but it is drawn into the post's frame.
    - Drawing the step as its own card under the post, and leaving the post's row greyed as it stood, would keep both truthful. That changes which card a step is raised on (`card.py`, `cardqueue.py`).
