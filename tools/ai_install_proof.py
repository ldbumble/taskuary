"""Every AI card's Install, pressed on a clean runner: each CLI Taskuary installs goes in by the card's own road (cliinstall.install) and must
then START (cliinstall.broken, the install's own probe). The owner, 2026-12-21, after a fresh machine where no AI card would install: "when
installing AI it should just install". Run by .github/workflows/ai-install.yml - daily, since a vendor can change its installer any day -
never on a laptop: it installs for real and writes the user PATH. Prints one line per CLI; exits 1 when any card with a road failed."""
import os, sys, time
assert os.environ.get('AI_INSTALL_PROOF') == '1', 'installs for real: only on a CI runner (AI_INSTALL_PROOF=1)'
from taskuary import cliinstall

names = list(dict.fromkeys(cliinstall.RECIPES))
only = [n for n in sys.argv[1:] if n in names]
bad = []
for name in only or names:
    if not cliinstall.plan(name):
        print(f'{name}: no install road on this machine - its card says so and offers another AI'); continue
    t = time.monotonic(); cliinstall.reset()
    s = cliinstall.install(name)
    path = s.get('path') or cliinstall.find(name)
    why = s['detail'] if s['phase'] != 'done' else cliinstall.broken(name, path) if path else 'installed but nothing to run'
    print(f"{name}: {'OK' if not why else 'FAILED - ' + why} ({round(time.monotonic() - t)} s{', ' + path if path else ''})", flush=True)
    if why: bad.append(name)
print(f"\n{'every AI card installs' if not bad else 'NOT INSTALLED: ' + ', '.join(bad)}")
sys.exit(1 if bad else 0)
