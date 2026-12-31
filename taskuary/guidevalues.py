"""THE VALUES A CONNECTION'S GUIDE NAMES, from the very functions its sign-in uses (the owner, 2026-12-01: "the instruction for linkedin
guide are terrible. It says use this host exactly but does not say what host"). A guide step writes a value as {key}; the card draws it as
the value with a copy icon (website/src/guideValues.js, CopyValue), and Set up with AI's agent reads the step filled in (suggest.facts). One source:
the redirect a step shows is the one the sign-in sends, so the two can never differ."""
import json, re

KEYS = ('redirect_uri', 'ms_redirect', 'ms_scopes', 'scopes', 'push_path')
SECRET = {'push_path'}          # SendGrid's path carries the card's key: the owner's screen only, never a model's prompt
_SLOT = re.compile(r'\{(\w+)\}')


def values(store, c: dict, server: dict) -> dict:
    "The card's guide values, as its sign-in and its vendor see them. A value the card cannot have yet is left out."
    from . import linkedin, msauth, oauth, pushin, quickbooks, zoho
    t, out = (c or {}).get('Type'), {}
    try: conf = json.loads(c.get('ConfigJson') or '{}') or {}
    except ValueError: conf = {}
    own = {'linkedin': linkedin.redirect_uri, 'quickbooks': quickbooks.redirect_uri, 'zoho_invoice': zoho.redirect_uri}
    if t in own: out['redirect_uri'] = own[t](server)
    elif sp := oauth.spec(t):
        try: out['redirect_uri'] = oauth.redirect_uri(server, conf)
        except oauth.OAuthError: pass            # a bad redirect address: the card's own field says why
        if sp.get('scopes'): out['scopes'] = sp['scopes']
    if t == 'linkedin': out['scopes'] = linkedin.SCOPES
    if t in ('outlook', 'teams'):
        out['ms_redirect'], out['ms_scopes'] = msauth.ADMIN_REDIRECT, msauth.scopes_for(t, bool(conf.get('allow_files')))
    if t in pushin.KINDS and c.get('ConnectorId'): out['push_path'] = pushin.path(store, c)
    return out


def fill(text: str, vals: dict) -> str:
    "A step with its values in place; one the card has not got yet (or a secret one) is said by what it is, never as braces."
    from_name = {'redirect_uri': 'the redirect URL on the card', 'ms_redirect': 'the redirect URI on the card', 'ms_scopes': 'the permissions on the card',
                 'scopes': 'the scopes on the card', 'push_path': 'the path on the card'}
    return _SLOT.sub(lambda m: (vals.get(m[1]) if m[1] not in SECRET else '') or from_name[m[1]] if m[1] in KEYS else m[0], str(text or ''))
