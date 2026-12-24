"""THE settings vocabulary, once. The Settings page (SettingsView.jsx) and the assistant (appfacts.py,
the setting look-ups) read the same taskuary/settings_schema.json, so a knob cannot be called one thing
on the page and another in the chat - the rule lanes.json already keeps for the lanes. The schema used
to live only in the JSX, which is why the assistant knew the pile and not one of the 52 knobs."""
import json, math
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


def refuse(key: str, value, options: list = None) -> str:
    """'' when `value` may be stored under `key`, else the sentence why not - the page's PATCH and the chat's setting.set both ask
    here. A number knob takes its range (0 or more when the schema names none), a switch 0 or 1, a select one of its options
    (`options` when this install draws its own list, suggest.knob_notes); blank is each one's default. -5 days of Timeline said Saved
    and emptied the Timeline (the 2026-10-07 click-through)."""
    meta = knobs().get(key)
    if not meta: return ''
    kind, v = meta.get('type'), str('' if value is None else value).strip()
    if not v: return ''
    if kind == 'number':
        lo, hi = meta.get('min', 0), meta.get('max')
        try: n = float(v)
        except ValueError: n = math.nan
        if math.isfinite(n) and n >= lo and (hi is None or n <= hi): return ''
        takes = 'a number, 0 or more' if hi is None else f'a number, {lo} to {hi}'
    elif kind == 'switch':
        if v in ('0', '1'): return ''
        takes = 'on or off'
    elif kind == 'select':
        options = [str(o) for o in (options or meta.get('options') or [])]
        if v in options: return ''
        takes = 'one of ' + ', '.join(options)
    else: return ''
    return f"{meta['label']} takes {takes} - not {v!r}"
