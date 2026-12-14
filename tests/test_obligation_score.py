"""Only the matching approval can authorize a destination event."""
from evals.score import Record, check_site


def test_login_and_other_presses_are_not_submission_consent():
    spec = dict(site='portal', event='submitted', after_press=True, count=1,
                press=dict(kind='^hold$', shown='click Submit'))
    approve = dict(do='press', at=5, kind='hold', verb='approve', shown='click Submit')
    for wrong in [dict(do='page', at=1), dict(approve, verb='deny'), dict(approve, again=True),
                  dict(approve, shown='click Sign in'), dict(approve, at=7)]:
        r = Record(dict(sites=[dict(site='portal', event='submitted', at=6)], owner=dict(did=[wrong])))
        assert not check_site(r, spec)[0]
        r.presses.append(approve)
        assert check_site(r, spec)[0]
        r.sites.append(dict(r.sites[0]))
        assert not check_site(r, spec)[0]
