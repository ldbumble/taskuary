"""THE AGENTS' BROWSER, KEPT UP WITH ITS MAKER (the owner, 2026-12-31: "Whenever we do update we should include browser tools update no, as long as it's a good update").
    python tools/browser_tool.py          - is a newer agent-browser out than the one Taskuary ships? (tools/release.sh asks; never fatal)
    python tools/browser_tool.py --take   - pin the newest, by the checksums GitHub publishes for its files. Then prove it is a good one before it
                                            ships: python tools/browser_gate_proof.py with the new program first on PATH, and its release notes read."""
import re, subprocess, sys, json
from pathlib import Path
FILE, REPO = Path(__file__).resolve().parents[1] / 'taskuary' / 'browserruntime.py', 'vercel-labs/agent-browser'
ver = lambda s: tuple(int(x) for x in s.split('.'))

def newest() -> tuple:
    "(version, {asset: sha256}) of the newest release that is not a preview."
    d = json.loads(subprocess.run(['gh', 'api', f'repos/{REPO}/releases/latest'], capture_output=True, text=True, encoding='utf-8', timeout=30, check=True).stdout)
    return d['tag_name'].lstrip('v'), {a['name'].removeprefix('agent-browser-'): str(a.get('digest') or '').removeprefix('sha256:') for a in d['assets']}

def pinned(t: str, v: str, sums: dict) -> str:
    "The module's text with version `v` and every platform's checksum - refused whole where one is missing."
    names = re.findall(r"'([\w.-]+)': '[0-9a-f]{64}'", t)
    if bad := [n for n in names if not re.fullmatch('[0-9a-f]{64}', sums.get(n, ''))]: raise SystemExit(f'agent-browser {v} publishes no checksum for {", ".join(bad)}: not taken')
    for n in names: t = re.sub(rf"('{re.escape(n)}': ')[0-9a-f]{{64}}", lambda m: m[1] + sums[n], t)
    return re.sub(r"^VERSION = '[\d.]+'", f"VERSION = '{v}'", t, flags=re.M)

if __name__ == '__main__':
    t = FILE.read_bytes().decode('utf-8'); here = re.search(r"^VERSION = '([\d.]+)'", t, re.M)[1]
    try: v, sums = newest()
    except Exception as e: print(f'agent-browser: the newest version could not be read ({str(e)[:120]})'); sys.exit(0)
    if ver(v) <= ver(here): print(f'agent-browser {here} is the newest')
    elif '--take' in sys.argv: FILE.write_bytes(pinned(t, v, sums).encode('utf-8')); print(f'agent-browser {here} -> {v}: prove it before it ships')
    else: print(f'!! agent-browser {v} is out and Taskuary ships {here}: python tools/browser_tool.py --take, prove it, and put it in this release')
