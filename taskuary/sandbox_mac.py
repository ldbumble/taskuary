"""The macOS wall: a Seatbelt profile around his secrets and Taskuary's home (sandbox.py, docs/plans/agent-sandbox.md).

The owner's answer (2026-12-05): an agent reads and writes everything of his it does today, except secrets. So the profile allows by default,
denies reads and writes on each policy()['deny'] place, then allows back the parts an agent works in and the agent home - in SBPL the LAST
matching rule wins, so the allow-backs follow the denies. Apple Events (osascript driving his apps), the pasteboard and the keychain's services
are denied too; the network stays open. One profile for every agent: the spare starts before its task is known.

Seatbelt sees the real path (/private/var/... for /var/..., /private/tmp for /tmp): each place is written in both its given and its real form.
"""
import os, subprocess
from pathlib import Path, PurePosixPath

SANDBOX_EXEC, SECURITY = '/usr/bin/sandbox-exec', '/usr/bin/security'
# the mach services behind the pasteboard and the keychain (securityd answers as SecurityServer; secd/trustd are left: TLS trust needs trustd)
MACH_DENIED = ('com.apple.pasteboard.1', 'com.apple.SecurityServer', 'com.apple.securityd', 'com.apple.securityd.xpc', 'com.apple.security.agent',
               'com.apple.security.agent.login', 'com.apple.security.authhost', 'com.apple.secd')
_OK = []

def q(s) -> str:
    "An SBPL string literal: backslash and quote escaped."
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'

def forms(p) -> list:
    "A place as written and as Seatbelt sees it (symlinks resolved, /var -> /private/var), each once."
    if os.name != 'posix': return [str(p)]          # ...the profile's text, read on another system (its unit test)
    a = os.path.abspath(str(p))
    return list(dict.fromkeys([a, os.path.realpath(a)]))

def _sub(ps) -> str: return ' '.join(f'(subpath {q(f)})' for p in ps for f in forms(p))

def _inside(p, d) -> bool: return p == d or p.startswith(d.rstrip('/') + '/')

LAUNCHD = r'#"^/private/tmp/com\.apple\.launchd\.[^/]+/Listeners$"'     # where launchd puts each session's ssh-agent socket (SSH_AUTH_SOCK)

def _fold(path: str) -> str:
    "A path as SBPL regex text, each letter in either case (APFS folds case; Seatbelt's regex does not)."
    return ''.join(f'[{c.lower()}{c.upper()}]' if c.isalpha() else '\\' + c if c in '.^$+()[]{}|\\?*' else c for c in path)

def _places(ps) -> str:
    "Each place as a subpath and, in either case, as a regex: ~/.SSH is ~/.ssh on APFS (a quote in it: its subpath only)."
    return _sub(ps) + ''.join(f' (regex #"^{b}$") (regex #"^{b}/")' for p in ps for f in forms(p) if '"' not in f and (b := _fold(f)))

def profile(policy) -> str:
    "The SBPL text for `policy` ({'deny': [path], 'back': [(path, writable)], 'home': path})."
    deny, back, home = policy['deny'], policy['back'], policy['home']
    rd, rw = [p for p, _ in back] + [home], [p for p, w in back if w] + [home]
    # ...the folders above a place allowed back, inside a denied one, may be stat'ed (node's realpath walks every step) - never listed or read;
    # and so may every denied place itself (the walled walk, 2026-12-06: a stat of the denied home failed every walled connector start, EPERM
    # lstat): its contents and its listing stay shut, as the Windows wall's (sandbox_win.aces)
    roots = [f for d in deny for f in forms(d)]
    steps = sorted({str(a) for p in rd for f in forms(p) for a in PurePosixPath(f).parents if any(_inside(str(a), r) for r in roots)} | set(roots))
    out = ['(version 1)', '(allow default)']
    if deny: out += [f'(deny file-read* file-write* {_places(deny)})']
    if steps: out += ['(allow file-read-metadata ' + ' '.join(f'(literal {q(s)})' for s in steps) + ')']
    # ...and those above a part allowed back are listed, by name only (sandbox_win.holds: esbuild, vite and tsc read every folder up the tree)
    if (above := sorted({s for s in steps for p, _ in back for f in forms(p) if s != f and _inside(f, s)})):
        out += ['(allow file-read-data ' + ' '.join(f'(literal {q(s)})' for s in above) + ')']
    # ...and the keychain's command: with its services denied, `security add-generic-password` HANGS (phase 0: 90 s and still waiting), and
    # Claude Code writes its sign-in through it; refused at exec, Claude goes on at once to its .credentials.json in CLAUDE_CONFIG_DIR
    out += [f'(allow file-read* {_sub(rd)})', f'(allow file-write* {_sub(rw)})', f'(deny process-exec (literal {q(SECURITY)}))', '(deny appleevent-send)',
            '(deny mach-lookup ' + ' '.join(f'(global-name {q(n)})' for n in MACH_DENIED) + ')']
    # ...a path rule follows the name, so nothing above a place may be renamed (`mv ~/.config ~/c` carried gh's token out from under its
    # deny) - his home folder and each folder up to it, as written, after the parts back; nor a place hard-linked elsewhere (`ln ~/.ssh/id_x $TMPDIR/k`)
    if (up := sorted({str(a) for r in roots for a in PurePosixPath(r).parents if str(a) != '/'})):
        out += ['(deny file-write* ' + ' '.join(f'(literal {q(a)})' + ('' if '"' in a else f' (regex #"^{_fold(a)}$")') for a in up) + ')']
    if deny: out += [f'(deny file-link {_places(deny)})']
    # ...and his ssh-agent: its socket signs as him (`x=push; git $x` to an ssh remote) - the one known now, and launchd's for any session
    sock = forms(s) if (s := policy.get('sock', os.environ.get('SSH_AUTH_SOCK'))) else []
    out += ['(deny file-read* file-write* ' + ' '.join([*(f'(literal {q(f)})' for f in sock), f'(regex {LAUNCHD})']) + ')',
            '(deny network-outbound ' + ' '.join([*(f'(remote unix-socket (path-literal {q(f)}))' for f in sock), f'(remote unix-socket (path-regex {LAUNCHD}))']) + ')']
    return '\n'.join(out) + '\n'

def why_not() -> str:
    "'' where sandbox-exec is here and applies a profile, else why not in one line."
    if _OK: return ''
    if not os.path.exists(SANDBOX_EXEC): return f'{SANDBOX_EXEC} is not on this Mac'
    from . import spawn
    try: r = spawn.run([SANDBOX_EXEC, '-p', '(version 1)(allow default)', '/usr/bin/true'], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as e: return f'sandbox-exec could not start: {e}'
    if r.returncode: return f'sandbox-exec refused a profile: {(r.stderr or "").strip()[:200] or r.returncode}'
    _OK.append(1); return ''

def write(policy) -> Path:
    "The profile at agent_home/wall.sb, written only when its text changed (in one step: a start reading it never sees half)."
    f, t = Path(policy['home']) / 'wall.sb', profile(policy)
    try:
        if f.read_text(encoding='utf-8') == t: return f
    except OSError: pass
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f'wall.{os.getpid()}.sb'); tmp.write_text(t, encoding='utf-8'); os.replace(tmp, f)
    return f

def popen(argv, policy, task=None, **kw):
    """Start `argv` inside the wall: tied and listed exactly as spawn starts any child - a pane (its own session on the pty, terminal._UnixPty)
    by spawn.bare, as it would be unwalled; everything else by spawn.popen."""
    from . import spawn
    return (spawn.bare if kw.get('start_new_session') else spawn.popen)([SANDBOX_EXEC, '-f', str(write(policy)), *map(str, argv)], **kw)
