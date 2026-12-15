"""Synthetic permission requests. No calls leave the test."""
import json
from unittest.mock import patch

import pytest
from taskuary import gate, permissions as rules, presspolicy as pp, readgate, sandboxsetup, shellgate, verdicts
from taskuary.store import MemoryStore
from taskuary.testing import Factory


@pytest.mark.parametrize("line", [
    'Add-Content notes/tasks.md "`n## Follow up`nSend tomorrow"; git diff --check',
    'Add-Content -LiteralPath notes/work.md -Encoding utf8 -Value "`n### Review`nLine two"',
    'Set-Content -Value "`nA note" -Path notes/work.md',
])
def test_powershell_content_is_not_a_filename(tmp_path, line):
    writes = []
    readgate.command_paths(line, str(tmp_path), writes=writes)
    assert len(writes) == 1 and writes[0] and readgate._in(readgate._n(writes[0]), readgate._n(tmp_path / "notes"))
    assert readgate.of_command(None, None, line, str(tmp_path)) == ([], "")


def test_unknown_targets_and_extra_writes_are_still_examined(tmp_path):
    writes = []
    readgate.command_paths('Add-Content "$env:UNRESOLVED_TEST/out.md" "`nnotes"; Set-Content ../other.md "extra"', str(tmp_path), writes=writes)
    assert None in writes
    assert readgate._n(tmp_path.parent / "other.md") in [readgate._n(p) for p in writes if p]


def test_folder_grant_modes_and_revoke(tmp_path, monkeypatch):
    s = MemoryStore()
    monkeypatch.setattr(sandboxsetup, "_acl", lambda: False)
    root = tmp_path / "samples"
    root.mkdir()
    sandboxsetup.allow_folder(s, str(root), "read", "owner")
    assert readgate._n(root) in readgate.granted(s, None)
    assert readgate._n(root) not in readgate.granted(s, None, write=True)
    sandboxsetup.allow_folder(s, str(root), "write", "owner")
    assert readgate._n(root) in readgate.granted(s, None, write=True)
    assert sandboxsetup.take_back(s, sandboxsetup.folder_list(s)[0]["key"])
    assert readgate._n(root) not in readgate.granted(s, None)
    with pytest.raises(ValueError): sandboxsetup.allow_folder(s, "", "write", "owner")


def test_git_approval_via_the_command_card_applies_across_tasks_and_can_be_revoked(tmp_path, monkeypatch):
    s = MemoryStore()
    a, b = Factory(s).task("Prepare export"), Factory(s).task("Update index")
    dest = [("github.com", "example/ledger")]
    monkeypatch.setattr(shellgate, "_remote", lambda *args, **kwargs: dest)
    monkeypatch.setattr(shellgate, "default_branch", lambda cwd: "main")
    cwd = str(tmp_path)
    result = shellgate.check(s, a, "s", "git push origin main", cwd=cwd)
    assert "held this for the owner" in str(result), result
    [rv] = s._rows("SELECT * FROM review WHERE TaskId=?", (a,))
    proposal = json.loads(rv["DraftText"])
    assert rules.verified(s, a, proposal)
    assert not rules.verified(s, b, proposal)
    assert not rules.listing(s)
    with patch.object(shellgate, "perform", return_value={"performed": "pushed"}):
        out = shellgate.approve_steps(s, [rv["ReviewId"]], verdicts.decide, always=True)
    assert out["ok"], out
    [row] = rules.listing(s)
    assert shellgate.check(s, b, "s", "git push origin deploy", cwd=cwd) == {}
    assert not rules.allows(s, b, shellgate.acts("git push --force origin index", cwd), cwd)
    dest[0] = ("github.com", "example/other")
    assert not rules.allows(s, b, shellgate.acts("git push origin deploy", cwd), cwd)
    assert rules.revoke(s, row["key"], "owner")
    dest[0] = ("github.com", "example/ledger")
    assert shellgate.check(s, b, "s", "git push origin deploy", cwd=cwd)


def test_control_is_bound_to_origin_kind_and_control_and_never_bypasses_payment_or_review():
    s = MemoryStore()
    tid = Factory(s).task("Publish a report")
    def control(url, kind="speaks"):
        return rules.control("browser", url, "click", {"role": "button", "name": "Publish"}, {"kind": kind})
    scope = control("https://portal.example/draft/23")
    assert scope == control("https://portal.example/draft/24")
    assert not control("https://portal.example", "money")
    rules.save(s, scope, "owner")
    step = {"permission": scope, "what": "Publish"}
    assert pp.answer(s, tid, [step])[0] == "approved"
    assert not pp.answer(s, tid, [step], big=True)[0]
    assert not pp.answer(s, tid, [dict(step, kind="pay")])[0]
    assert not pp.answer(s, tid, [step, {"kind": "unknown", "what": "Unknown"}])[0]
    assert not rules.allows(s, tid, [{"permission": control("https://other.example")}], "")
    assert not rules.allows(s, tid, [{"permission": control("https://portal.example", "deletes")}], "")
    with patch.object(gate, "theirs", return_value=True):
        assert not rules.allows(s, tid, [step], "")


def test_connection_and_operation_are_both_bound_and_saved_grants_are_signed():
    s = MemoryStore()
    tid = Factory(s).task("Organise project")
    def action(i, t): return {"permission": rules.connector(t, {"ConnectorId": i, "Name": "Project"}, {})}
    first = action(1, "jira_comment")
    rules.save(s, first["permission"], "owner")
    assert rules.allows(s, tid, [first], "")
    assert not rules.allows(s, tid, [action(2, "jira_comment")], "")
    assert not rules.allows(s, tid, [action(1, "jira_close")], "")
    assert not action(1, "robinhood_order")["permission"]
    rows = json.loads(s.get_setting(rules.SETTING))
    next(iter(rows.values()))["signature"] = "invalid"
    s.set_setting(rules.SETTING, json.dumps(rows), "owner")
    assert not rules.listing(s)



def test_connector_through_owner_api_and_removal(monkeypatch):
    from fastapi.testclient import TestClient
    from taskuary import config, guard, server
    from taskuary.reports import REGISTRY
    from taskuary import outbound
    monkeypatch.setattr(outbound, "review_connect", lambda *args, **kw: None)
    client, srv, s = TestClient(server.app), config.load()['server'], server.store
    owner = {'X-Taskuary-Token': srv.get('token') or ''}
    conn = s.get_connector_by_type("linkedin")
    cid = conn["ConnectorId"]
    sent = []
    monkeypatch.setitem(REGISTRY, "linkedin_post", lambda cfg: sent.append(cfg["text"]) or ("posted", "example"))
    s.save_connector({"ConnectorId": cid, "Active": 1, "Roles": "tool"}, "test")

    def request(text):
        tid = s.create_task({"Title": text, "Kind": "general", "Status": "open"}, "owner")
        headers = {"X-Taskuary-Token": srv["agent_token"], guard.TASK_HDR: guard.task_proof(srv, tid)}
        return client.post("/api/tools/run", headers=headers, json={"type": "linkedin_post", "connector_id": cid, "text": text, "task_id": tid})

    try:
        first = request("An update on the sample project")
        assert first.status_code == 202 and not sent
        rid = first.json()["review"]
        p = json.loads(s.get_review(rid)["DraftText"])
        assert p["permission_offer"]["scope"][1] == "linkedin_post"
        result = client.post(f"/api/reviews/{rid}/decide", headers=owner, json={"verb":"approve", "always":True, "shown":p})
        assert result.status_code == 200 and result.json()["ok"], result.text
        assert len(sent) == 1
        second = request("Another update")
        assert second.status_code == 200 and sent[-1] == "Another update", second.text
        row = next(r for r in client.get("/api/trusted", headers=owner).json()["data"] if r["kind"] == "agent_permission")
        assert client.post("/api/trusted/remove", headers=owner, json=row).status_code == 200
        assert request("A new project").status_code == 202 and len(sent) == 2
    finally:
        s.save_connector({"ConnectorId":cid, "Active":conn["Active"], "Roles":conn["Roles"]}, "test")
        for row in rules.listing(s): rules.revoke(s, row["key"], "owner")
