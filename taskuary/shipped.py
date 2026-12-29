"""THE SHIPPED TEXT FILES (templates/) - one road for reading them. The owner documents (SOUL.md, TRIAGE.md, ...) start from
templates/<name>.md, and what a judging model is told lives in templates/prompts/<name>.md (the owner, 2026-12-02: a model's
instructions belong in the editable instruction files, not in string literals inside Python). Both are packaged by pyproject's
package-data; prompts/ sits apart so a prompt is never taken for an owner document (server._template_text, /api/doc/<name>).

A prompt file is the text word for word, plus the one newline an editor ends a file with (dropped on reading). Runtime values go in
as {{name}} - the owner documents' token style (store.render_doc) - filled by prompt(); only the fields it is given, so a prompt may
still teach a model the owner documents' own {{owner_first}}."""
import re
from pathlib import Path

DIR = Path(__file__).parent / 'templates'
_FIELD = re.compile(r'\{\{\s*(\w+)\s*\}\}')

def path(name: str) -> Path: return DIR / f'{name}.md'
# READ ONCE, AS THE APP STARTS: an update replaces these files under a running app, and one it had removed stopped every agent until the
# restart (the owner, 2026-12-29) - the code that runs keeps the words it came with
_TEXT = {p.relative_to(DIR).with_suffix('').as_posix(): p.read_text(encoding='utf-8') for p in DIR.rglob('*.md')}
def text(name: str) -> str: return _TEXT[name] if name in _TEXT else path(name).read_text(encoding='utf-8')

def prompt(name: str, /, **fields) -> str:
    "A model's instructions from templates/prompts/<name>.md, its {{fields}} filled in."
    t = text(f'prompts/{name}')
    t = t[:-1] if t.endswith('\n') else t
    return _FIELD.sub(lambda m: str(fields[m.group(1)]) if m.group(1) in fields else m.group(0), t) if fields else t
