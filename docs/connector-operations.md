# Connector operation discovery

Search with `find_tools` using the job or service name. For example, `list deals` can return `pipedrive_get_deals` if the task has access to Pipedrive. A match describes a capability. The executor checks the selected account and permissions at call time.

Clients that keep their original MCP tool list can use `find_tools` twice. The first call discovers the operation.

```json
{"query":"list deals"}
```

The second calls it. Use the connector ID from the search result in place of the example ID.

```json
{"query":"pipedrive_get_deals","run":{"connector_id":12,"params":{"status":"open"}}}
```

## Where the catalog gets its information

- Registered executors supply their names, descriptions and input fields through `systemtools` and `docsync`. Account visibility comes from `docsync.tool_cards`.
- For REST integrations, `connectorops` derives individual tools from `get`, `example`, `probe`, `post` and `writes` in `apireads.json`. Add GET paths without query strings to `get`. Use `params` for query fields. A POST declared in `post` is a read. Only `writes` authorizes a write route.
- A connector can provide additional search terms in `capabilities` and labeled input examples in `operations` in `connectorcatalog.json`. Keep examples free of customer data. A generic JSON body schema describes the transport. A vendor may require additional fields inside that body.
- AWS operations use the local service model. Remote MCP tools use the server's live listing. Call `mcp` with the connection ID and no tool name to retrieve tool names and argument schemas. Local search never starts a remote server.

## Browser and approval behavior

The browser checks the task's available connections on a login page. If a task genuinely requires the web UI, provide the missing capability in `browser_reason` when opening the login page or requesting a handoff. An `api_only` connector does not accept that exception. Report the API error or missing capability.

Write operations use the same review path as the underlying executor. For a batch use `items`, with shared fields beside the array. Each item must match the same route. Approval of a fixed routine step does not authorize a different target. Automatic routine email requires every To, CC and BCC address to be on that routine's automatic email list.

Run `python -m pytest tests/test_connectorops.py tests/test_systemtools.py tests/test_connected_handover.py` after changing route declarations or tool discovery.
