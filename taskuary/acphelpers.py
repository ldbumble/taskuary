"""THE HELPERS AN AGENT STARTS, over ACP (the spec's subagent sessions, stable since November 2026): each helper is a session of its own beside its
lead's. A client that says it can take them (acp.CLIENT_CAPS `subagents`) is told when a helper starts, asks, stops and starts again
(`subagent_update`, on the session that started it), and gets the helper's own work under the helper's own session id. One that does not is
told less than it draws: codex-acp keeps a helper's work to itself, and claude-agent-acp ends the call that started a background helper as the
helper STARTS, so its row read done while it worked. One that does is told of no call at all, but where a permission was asked for it.

Taskuary draws ONE shape for every road - the call that started the helper, and the helper's calls naming it (`parent_of`) - so a helper's
session is said here as that, once, and nothing after this reads a session id."""
AT_WORK, ENDED = ('running', 'requires_action'), ('completed', 'failed')
CALL = ('tool_call', 'tool_call_update')


def parent_of(u: dict) -> str:
    """The helper call an ACP update runs under, when its adapter says (claude-code-acp: _meta.claudeCode.parentToolUseId) - so the
    helper's own steps nest under its row instead of interleaving with the main agent's (the owner, 2026-11-06: parallel work read wrong)."""
    m = u.get('_meta') or {}
    return str((m.get('claudeCode') or {}).get('parentToolUseId') or m.get('parentToolUseId') or m.get('parentToolCallId') or '')


def under(u: dict, call: str) -> dict:
    "Update `u` as the helper's whose call is `call`."
    return u if not call or parent_of(u) else {**u, '_meta': {**(u.get('_meta') or {}), 'parentToolUseId': call}}


class Helpers:
    """One connection's helpers, by their session id, and the calls already told of (`called`): {call: the row it is drawn as, by: the session that started it, name, on: at work, said:
    its newest message - its report once it stops}."""
    def __init__(self): self.of, self.called = {}, set()

    def read(self, sid, u: dict) -> list:
        "Update `u` of session `sid` as the updates the rest of Taskuary reads - itself, for the lead's; [] where it is no news of the chat's."
        kind, h = u.get('sessionUpdate'), self.of.get(sid)
        if kind == 'subagent_update': return self._stands(sid, u)
        # ...the words handed to a helper are named by the call that handed them (claude-agent-acp): that call is its row, told of or not
        if kind == 'session_message':
            to = self.of.get(u.get('recipientSessionId'))
            if not to or to['call'] or not u.get('messageId'): return []
            to['call'] = str(u['messageId']); return self._row(u['recipientSessionId'])
        if kind in CALL: self.called.add(u.get('toolCallId'))
        if h is None: return self._launch(u)
        # ...a helper's mode, model and use are its own, never the lead session's (acp.SESSION_STATE), and its plan never replaces the lead's
        if kind not in (*CALL, 'agent_message_chunk'): return []
        h['call'] = h['call'] or parent_of(u)
        if kind == 'agent_message_chunk':
            from .acp import _text_of
            if u.get('messageId') != h.get('mid'): h.update(mid=u.get('messageId'), said='')
            h['said'] += _text_of(u.get('content'))
        return [*self._row(sid), *self._launch(under(u, h['call']))]

    def _launch(self, u: dict) -> list:
        "...THE CALL THAT STARTED A HELPER ENDS WHEN THE HELPER DOES, never when it was only sent off - and that answer is the agent's to read."
        if u.get('status') not in ENDED or not any(h['on'] and h['call'] == u.get('toolCallId') for h in self.of.values()): return [u]
        return [{k: v for k, v in u.items() if k not in ('status', 'content', 'rawOutput')}]

    def _row(self, sid) -> list:
        "The row of a helper no call was told of - its session alone says it, on both adapters - the first time it is needed."
        h = self.of[sid]; h['call'] = h['call'] or f'helper:{sid}'
        if h['call'] in self.called: return []
        first = self._row(h['by']) if h['by'] in self.of else []
        self.called.add(h['call'])
        return [*first, self._its(h, {'sessionUpdate': 'tool_call', 'toolCallId': h['call'], 'name': 'Agent', 'kind': 'think', 'status': 'in_progress',
                                      'rawInput': {'description': h['name']} if h['name'] else {}, '_meta': {'taskuary': {'tool': 'Agent'}}})]

    def _its(self, h: dict, u: dict) -> dict: return under(u, self.of[h['by']]['call'] if h['by'] in self.of else '')

    def _stands(self, sid, u: dict) -> list:
        "How a helper stands, said on the session that started it: begun, at work, waiting for a yes, stopped - and begun again."
        kid, state = u.get('sessionId'), u.get('state') or {}
        if not kid: return []
        new = kid not in self.of
        h = self.of.setdefault(kid, {'call': '', 'by': sid, 'name': '', 'on': True, 'said': ''})
        # ...codex-acp's title is the path it was started at (`history_probe`)
        if (name := str(u.get('title') or u.get('description') or '').strip()): h['name'] = name.split('\n')[0].replace('_', ' ')[:200]
        # ...the call it was started by is named right after it is announced (`session_message`): its row waits for that
        if new or not state.get('state'): return []
        row, on = self._row(kid), state['state'] in AT_WORK
        if on == h['on']: return row
        h['on'], said = on, h['said'].strip()
        ok = state.get('stopReason') in (None, 'end_turn')
        return [*row, self._its(h, {'sessionUpdate': 'tool_call_update', 'toolCallId': h['call'], 'status': 'in_progress' if on else 'completed' if ok else 'failed',
                                    **({'content': [{'type': 'content', 'content': {'type': 'text', 'text': said}}]} if said and not on else {})})]
