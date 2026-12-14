import React from "react";
import "./reviewExchange.css";

export default function ReviewExchange({ exchange: x }) {
  return <details className="tq-exchange">
    <summary><strong>Independent review</strong><span>Round {x.round}</span>
      <span>{x.primary} &rarr; {x.reviewer}{x.primary === x.reviewer && " (fresh session)"}</span></summary>
    <section><strong>{x.primary} &middot; {x.round === 1 ? "Request" : "Follow-up"}</strong>
      <p>{x.question}</p>
      {!!x.files.length && <small>{x.files.join(", ")}</small>}
      {x.context && <details><summary>Submitted context</summary><p>{x.context}</p></details>}
    </section>
    <section><strong>{x.reviewer} &middot; Reviewer</strong><p>{x.answer}</p></section>
  </details>;
}
