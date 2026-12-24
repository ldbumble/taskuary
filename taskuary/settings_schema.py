"""THE settings vocabulary, once. The Settings page (SettingsView.jsx) and the assistant (appfacts.py,
the setting look-ups) read the same taskuary/settings_schema.json, so a knob cannot be called one thing
on the page and another in the chat - the rule lanes.json already keeps for the lanes. The schema used
to live only in the JSX, which is why the assistant knew the pile and not one of the 52 knobs."""
import json, math
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

_PATH = Path(__file__).with_name('settings_schema.json')


@lru_cache(maxsize=1)
def _load() -> dict: return json.loads(_PATH.read_text(encoding='utf-8'))


def knobs() -> dict: return _load()['knobs']
def panel_owned() -> list: return _load()['panel_owned']
def panels() -> dict: return _load().get('panels', {})
GROUPS = _load()['groups']


# ONE ADDRESS FOR A SETTING (design round 5, 2026-11-19: "Settings -> Agents" opened the Settings home, and he hunted for the folder list): its
# section and the knob itself, held in view (canvasLinks.js) - every sentence and search hit that sends him to a setting links it here
# ...a panel (saved sign-ins) by its own group, and a row another registry knows (appfacts) by the group it names. Every road builds it here:
# an inline copy without safe='' opened "Mail / routing" at the wrong anchor (2026-11-19). The page's twin is canvasLinks.settingHref
def href(key: str, group: str = None) -> str:
    from urllib.parse import quote
    if group is None: group = (knobs().get(key) or panels().get(key) or {}).get('group') or ''
    return f"#settings=config&group={quote(str(group), safe='')}&key={quote(str(key), safe='')}"
def link(key: str, label: str = '') -> str: return f"[{label or knobs()[key]['label']}]({href(key)})"


def _word(meta: dict, value) -> str:
    v = '' if value is None else str(value)
    if meta.get('type') == 'switch': return 'on' if v.strip().lower() in ('1', 'true', 'on') else 'off'
    return v or '(blank)'


def describe(key: str, value) -> str:
    """'Triage brain (Triage & agents): connector:80' - the label, the group, the value as the schema
    says it. An unknown key is said plainly rather than dressed up."""
    meta = knobs().get(key)
    if not meta: return f'{key}: {value}'
    return f"{meta['label']} ({meta['group']}): {_word(meta, value)}"


_SWITCH_VALUES = {'true': '1', 'on': '1', 'yes': '1', 'false': '0', 'off': '0', 'no': '0'}


def normalize(key: str, value: str, options: list | None = None) -> str:
    """Return the value to store, or raise ValueError with the setting's accepted values."""
    meta = knobs().get(key, {})
    kind = meta.get('type')
    if kind not in ('number', 'switch', 'select'): return value
    v = value.strip()
    if kind == 'number':
        if not v: return ''
        lo, hi = meta.get('min', 0), meta.get('max')
        whole = meta.get('integer', False)
        try:
            n = float(v)
            if whole and math.isfinite(n): n = Decimal(v)
        except (InvalidOperation, ValueError): n = math.nan
        if math.isfinite(n) and n >= lo and (hi is None or n <= hi):
            integer = int(n)
            if n == integer: return str(integer)
            if not whole: return str(n)
        number = 'a whole number' if whole else 'a number'
        takes = f'{number}, {lo} or more' if hi is None else f'{number}, {lo} to {hi}'
    elif kind == 'switch':
        stored = _SWITCH_VALUES.get(v.lower(), v)
        if stored in ('0', '1'): return stored
        takes = 'on or off'
    else:
        choices = [str(o) for o in (meta.get('options', []) if options is None else options)]
        if v in choices: return v
        takes = 'one of ' + ', '.join(choices)
    raise ValueError(f"{meta['label']} takes {takes} - not {v!r}")
