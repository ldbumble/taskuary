import React, { useEffect, useId, useRef, useState } from "react";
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

function RepoChoice({ repo, route, options, onRoute }) {
  const [draft, setDraft] = useState(route?.preferred || 0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const current = options.find(c => c.ConnectorId === route?.selected);
  const save = async () => {
    setBusy(true);
    setError("");
    try { await onRoute(repo, draft, route.preferred); }
    catch (e) { setError(e.response?.data?.detail || "Could not save. Reload Connections and check the selection."); }
    finally { setBusy(false); }
  };
  return <div className="ct-route">
    <div><strong>{repo}</strong>
      <div role="status">{current ? "Using " + displayName(current) : "Choose a connection before writing"}</div>
    </div>
    {route && onRoute && <>
      <select aria-label={"Connection for " + repo} disabled={busy} value={draft} onChange={e => setDraft(Number(e.target.value))}>
        <option value={0}>No preference</option>
        {route.preferred !== 0 && !options.some(c => c.ConnectorId === route.preferred) &&
          <option disabled value={route.preferred}>Unavailable</option>}
        {options.map(c => <option key={c.ConnectorId} value={c.ConnectorId} disabled={!c.Active || !c.HasSecret}>
          {displayName(c)} #{c.ConnectorId}
        </option>)}
      </select>
      <button type="button" disabled={busy || draft === route.preferred} onClick={save}>{busy ? "Saving…" : "Save choice"}</button>
    </>}
    {error && <span role="alert">{error}</span>}
  </div>;
}

export default function ConnectionTabs({ conn, ways, connectors, sources, onSelect, onRoute, children }) {
  const uid = useId(), previous = useRef(new Map());
  const [cli, setCli] = useState(false);
  useEffect(() => setCli(false), [conn?.ConnectorId]);
  if (!conn) return children;
  const accounts = connectors.filter(c => c.Type === conn.Type);
  const multiple = accounts.length > 1 && !cli;
  const method = cli && ways?.CLI ? "CLI" : ways?.MCP === conn ? "MCP" : "API";
  const target = (way) => {
    const fallback = ways[way];
    const id = previous.current.get(fallback.Type);
    return connectors.find(c => c.Type === fallback.Type && c.ConnectorId === id) || fallback;
  };
  const methods = ways && WAY_NAMES.filter(way => ways[way]).map(way => {
    const state = wayState(way, target(way));
    return { id: way, name: way, state, connected: state !== NOT_SET_UP };
  });
  const repos = new Map(), owners = new Map(), routes = new Map();
  if (conn.Type === "github") {
    for (const s of sources) {
      if (s.Channel !== "github" || !s.Address || !s.ConnectorId) continue;
      const id = s.ConnectorId, key = s.Address.toLowerCase();
      if (!repos.has(id)) repos.set(id, []);
      repos.get(id).push(s.Address);
      if (s.GitHubRoute) routes.set(key, s.GitHubRoute);
      if (!owners.has(key)) owners.set(key, new Set());
      owners.get(key).add(id);
    }
  }
  const shared = (repos.get(conn.ConnectorId) || []).filter(repo => owners.get(repo.toLowerCase())?.size > 1 ||
    routes.get(repo.toLowerCase())?.preferred);
  if (!ways && !multiple && !shared.length) return children;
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
        if (way === "CLI") return setCli(true);
        setCli(false);
        previous.current.set(conn.Type, conn.ConnectorId);
        if (target(way).ConnectorId !== conn.ConnectorId) onSelect(target(way).ConnectorId);
      }} />
      <span className="ct-hint">{WAYS[method]} Every way in follows this card's one Authority.</span>
    </div>}
    {method === "CLI" ? <div role="tabpanel" id={methodPanel} aria-labelledby={methodPanel + "-CLI"} className="ct-cli" data-tq-cli={ways.CLI.cli}>
      {ways.CLI.cli === "vercel" && <p>Install <a href="https://vercel.com/docs/cli?package-manager=npm" target="_blank" rel="noreferrer">Vercel CLI</a> with <code>npm i -g vercel</code> if needed.
        {" "}Use the API tab for your Vercel access token. MCP sign-in is separate.</p>}
      <p>An agent that runs <code>{ways.CLI.cli}</code> in its shell runs it here, signed in with this card{ways.CLI.row?.Name ? " (" + displayName(ways.CLI.row) + ")" : ""}.
        It never holds the key, and it cannot sign in with one of its own.</p>
      <p>Each command is judged as it runs, on its real words: what only reads runs; a write runs where this card's Authority and your trust
        cover it, and otherwise waits as a card for your press - the same as the same act through the API or MCP.</p>
      {wayState("CLI", ways.CLI) === NOT_SET_UP && <p role="status">Set up the API tab first: <code>{ways.CLI.cli}</code> uses its sign-in.</p>}
    </div> :
    <div {...(ways && { role: "tabpanel", id: methodPanel, "aria-labelledby": methodPanel + "-" + method })}>
      {multiple && <div className="ct-switch ct-accounts" data-tq-conn-tabs={items.length}>
        <div className="ct-label">{ways ? method + " connections" : "Connections"} <span>{items.length}</span></div>
        <TabRow label={ways ? method + " connections" : "Connections"} items={items} selected={conn.ConnectorId}
          panel={accountPanel} choose={onSelect} />
      </div>}
      {shared.length > 0 && <div className="ct-switch ct-overlap">
        <strong>Connection for GitHub actions</strong>
        <div>Choose the account for pushes, pull requests and comments. Seeing a public repo here does not prove write access.</div>
        {shared.map(repo => {
          const key = repo.toLowerCase(), route = routes.get(key);
          return <RepoChoice key={key + ":" + route?.preferred} repo={repo} route={route} onRoute={onRoute}
            options={accounts.filter(c => owners.get(key).has(c.ConnectorId))} />;
        })}
      </div>}
      <div {...(multiple && { role: "tabpanel", id: accountPanel, "aria-labelledby": accountPanel + "-" + conn.ConnectorId })}>
        {children}
      </div>
    </div>}
  </>;
}
