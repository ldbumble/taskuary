"""THE CONTRACT TESTS ARE THE OWNER'S (2026-11-25: "build a few code tests that it can never change"). tests/contract/LOCK holds the sha256
of every contract test file, of CLAUDE.md's section "The basic interactions (locked)" and of the shipped AGENTS.md; this fails the moment any of them differs. An agent
that needs one changed asks him - it never rewrites the test and its hash together.

With his written OK, the new hashes are printed by `python tests/test_contract_lock.py`."""
import hashlib, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT, LOCK, SECTION = ROOT / 'tests' / 'contract', ROOT / 'tests' / 'contract' / 'LOCK', 'The basic interactions (locked)'
SAYS = "contract tests are the owner's: change only with his written OK"


def _sha(text: str) -> str: return hashlib.sha256(text.replace('\r\n', '\n').encode('utf-8')).hexdigest()      # the same on every checkout
def section() -> str:
    "CLAUDE.md's locked section: its heading through to the next heading of its level or above."
    m = re.search(rf'^### {re.escape(SECTION)}\n.*?(?=^#{{1,3}} |\Z)', (ROOT / 'CLAUDE.md').read_text(encoding='utf-8').replace('\r\n', '\n'), re.S | re.M)
    return m[0].rstrip() + '\n' if m else ''
AGENTS = 'taskuary/templates/agents.md'     # ...and what every agent is told about cards (the owner, 2026-11-25: "never change it")
# ...and how much work each press, open and poll may cost (the owner, 2026-12-04: "yes lock the performance things as well")
PERF = ('tests/processing/test_presses_count_statements.py',)
# ...and the chat's sides and widths, and nothing selected at startup (the owner, 2026-12-05: "lock these no regression please")
# ...and every card the same box in every state, a failure said in its row (the owner, 2026-12-06: "all flaws fix like this and then lock")
# ...and every view and file frame drawn at its final size from its first frame (the owner, 2026-12-06: "all flaws fix like this and then lock")
# ...and one step line per tool, read from its outcome (the owner, 2026-12-06: "all flaws fix like this and then lock")
# ...and nothing that comes and goes inside the transcript: the working dots over its foot (the owner, 2026-12-06: "all flaws fix like this and then lock")
# ...and one namer of steps, the page's, from what each tool is and what it answered (the owner, 2026-12-06: "all flaws fix like this and then lock")
# ...and nothing that comes and goes in any chat's flow - the Assistant's, New's - through the one overlay (the owner, 2026-12-06: "all flaws fix like this and then lock")
# ...and a turn's rows only ever added at its foot, the rail row saying its task's one status, and a list row's one leading slot (the owner,
# 2026-12-06: "all flaws fix like this and then lock")
LAYOUT = ('website/test/chatLayout.test.mjs', 'website/test/cardBox.test.mjs', 'website/test/viewBox.test.mjs', 'website/test/stepLine.test.mjs',
          'website/test/transientOverlay.test.mjs', 'website/test/stepNamer.test.mjs',
          'website/test/chatOverlay.test.mjs', 'website/test/railBesideTask.test.mjs', 'website/test/mdBreaks.test.mjs', 'website/test/sectionMoves.test.mjs', 'website/test/chatReflow.test.mjs', 'website/test/typingRedrawsOnlyTheBox.test.mjs', 'website/test/searchHitLandsOnce.test.mjs',
          'website/test/rowsAppendOnly.test.mjs', 'website/test/railSaysItsState.test.mjs',
          # ...and every file's preview one height from its first paint, a sheet in its rows' room; every press working on its card at once (the owner, 2026-12-06: "all flaws fix like this and then lock")
          'website/test/previewBox.test.mjs', 'website/test/pressWorking.test.mjs', 'website/test/rowLead.test.mjs')
def now() -> dict:
    return {**{f'tests/contract/{p.name}': _sha(p.read_text(encoding='utf-8')) for p in sorted(CONTRACT.glob('*.py'))}, f'CLAUDE.md#{SECTION}': _sha(section()),
            AGENTS: _sha((ROOT / AGENTS).read_text(encoding='utf-8')), **{f: _sha((ROOT / f).read_text(encoding='utf-8')) for f in PERF + LAYOUT}}
def locked() -> dict:
    return dict(reversed(l.split('  ', 1)) for l in LOCK.read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#'))


def test_the_contract_is_as_the_owner_locked_it():
    assert section(), f"CLAUDE.md lost its section '{SECTION}' - {SAYS}"
    have, want = now(), locked()
    assert [k for k in have if k.startswith('tests/contract/test_')], f'tests/contract holds no tests - {SAYS}'
    changed = sorted(k for k in {*have, *want} if have.get(k) != want.get(k))
    assert not changed, f"{SAYS} - differs from tests/contract/LOCK: {', '.join(changed)}"


if __name__ == '__main__':
    print("# The owner's lock on the basic interactions: sha256 of each contract file and of CLAUDE.md's locked section.\n"
          f"# {SAYS} (tests/test_contract_lock.py).")
    for k, v in now().items(): print(f'{v}  {k}')
