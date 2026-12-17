from unittest.mock import patch

import pytest

from taskuary import agenttools, browsergate, browserview, gate, general, webtools
from taskuary.store import MemoryStore


def test_opt_out_blocks_stale_tabs_and_direct_calls_until_explicitly_enabled():
    store = MemoryStore()
    tid = store.create_task(dict(Title="Review pull request", Kind="coding", Status="open",
                                 Source="github", Tags="batch,needs:browser,browser:off"), "owner")
    with patch.object(browserview, "state", side_effect=AssertionError("read old page")), patch.object(general, "full_hands", return_value=True):
        assert not browserview.wanted(store.get_task(tid))
        assert not general.browser_offered(store, tid, "cli:codex")
        assert not agenttools.browsing(store, tid)
        for act in ("read", "open"):
            with pytest.raises(ValueError, match="Browser access is off"):
                webtools.browse(store, tid, dict(act=act, url="https://example.org"), "sid")
        assert gate.reason(browsergate.check(store, tid, "sid", "agent-browser open https://example.org")) == browserview.OFF_MESSAGE
        store.tag_task(tid, browserview.NO_BROWSER, on=False)
        assert browserview.wanted(store.get_task(tid))
        assert agenttools.browsing(store, tid)
