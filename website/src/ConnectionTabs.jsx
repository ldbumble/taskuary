import React, { useId, useRef } from "react";
import { NOT_SET_UP, WAY_NAMES, WAYS, wayState } from "./connectorCatalog.js";
import "./connectionTabs.css";

function TabRow({ label, items, selected, panel, choose }) {
  function move(event, index) {
    const last = items.length - 1;
    const next = { ArrowLeft: index ? index - 1 : last, ArrowRight: index === last ? 0 : index + 1,
      Home: 0, End: last }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    event.currentTarget.parentElement.children[next].focus();
    if (items[next].id !== selected) choose(items[next].id);
  }
  return <div role="tablist" aria-label={label}>
    {items.map(({ id, name, state, connected, detail }, i) => (
      <button key={id} type="button" role="tab" id={panel + "-" + id} aria-controls={panel}
        data-tq-tab={name} aria-selected={id === selected} tabIndex={id === selected ? 0 : -1}
        onKeyDown={(e) => move(e, i)} onClick={() => id !== selected && choose(id)}>
        <span className="ct-name">{name}</span>
        <span className="ct-status" data-connected={connected} data-tq-way-state={typeof id === "string" ? id : undefined}
          data-tq-conn-tab-state={typeof id === "number" ? id : undefined}>{state}</span>
        {detail && <span className="ct-detail" title={detail}>{detail}</span>}
      </button>
    ))}
  </div>;
}

const displayName = (c) => c.Name?.trim() || c.Type;

export default function ConnectionTabs({ conn, ways, connectors, sources, onSelect, children }) {
  const uid = useId(), previous = useRef(new Map());
  if (!conn) return children;
  const accounts = connectors.filter(c => c.Type === conn.Type);
  const multiple = accounts.length > 1;
  if (!ways && !multiple) return children;
  const method = ways?.MCP === conn ? "MCP" : "API";
  const target = (way) => {
    const fallback = ways[way];
    const id = previous.current.get(fallback.Type);
    return connectors.find(c => c.Type === fallback.Type && c.ConnectorId === id) || fallback;
  };
  const methods = ways && WAY_NAMES.map(way => {
    const state = wayState(way, target(way));
    return { id: way, name: way, state, connected: state !== NOT_SET_UP };
  });
  const repos = new Map(), owners = new Map();
  if (conn.Type === "github") {
    const active = new Set(accounts.filter(c => c.Active).map(c => c.ConnectorId));
    for (const s of sources) {
      if (!s.Active || s.Channel !== "github" || !s.Address) continue;
      const id = s.ConnectorId, key = s.Address.toLowerCase();
      if (!repos.has(id)) repos.set(id, []);
      repos.get(id).push(s.Address);
      if (!active.has(id)) continue;
      if (!owners.has(key)) owners.set(key, new Set());
      owners.get(key).add(id);
    }
  }
  const shared = conn.Active ? (repos.get(conn.ConnectorId) || []).filter(repo => owners.get(repo.toLowerCase())?.size > 1) : [];
  const items = accounts.map(c => {
    const id = c.ConnectorId, name = displayName(c);
    const duplicate = accounts.some(x => x !== c && displayName(x) === name);
    return { id, name: duplicate ? name + " #" + id : name, state: c.State?.line || NOT_SET_UP,
      connected: c.State?.state === "connected", detail: repos.get(id)?.join(" · ") };
  });
  const methodPanel = uid + "-method", accountPanel = uid + "-account";
  return <>
    {ways && <div className="ct-switch ct-method" data-tq-ways={method}>
      <div className="ct-label">Connection method</div>
      <TabRow label="Connection method" items={methods} selected={method} panel={methodPanel} choose={way => {
        previous.current.set(conn.Type, conn.ConnectorId);
        onSelect(target(way).ConnectorId);
      }} />
      <span className="ct-hint">{WAYS[method]}</span>
    </div>}
    <div {...(ways && { role: "tabpanel", id: methodPanel, "aria-labelledby": methodPanel + "-" + method })}>
      {multiple && <div className="ct-switch ct-accounts" data-tq-conn-tabs={items.length}>
        <div className="ct-label">{ways ? method + " connections" : "Connections"} <span>{items.length}</span></div>
        <TabRow label={ways ? method + " connections" : "Connections"} items={items} selected={conn.ConnectorId}
          panel={accountPanel} choose={onSelect} />
        {shared.length > 0 && <div className="ct-overlap" role="status">
          <strong>{shared.length === 1 ? shared[0] + " is" : shared.length + " repositories are"} active on multiple connections.</strong>{" "}
          Choosing a tab changes which settings you edit. It doesn't select the token for GitHub actions.
          {shared.length > 1 && <details><summary>Show repositories</summary>{shared.join(" · ")}</details>}
        </div>}
      </div>}
      <div {...(multiple && { role: "tabpanel", id: accountPanel, "aria-labelledby": accountPanel + "-" + conn.ConnectorId })}>
        {children}
      </div>
    </div>
  </>;
}
