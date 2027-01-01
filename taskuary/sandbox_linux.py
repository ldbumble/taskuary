"""The Linux wall: bubblewrap (bwrap) around his secrets and Taskuary's home (sandbox.py, docs/plans/agent-sandbox.md).

The same policy as Seatbelt's (sandbox_mac), with no privilege of ours, and ONE RULE: the agent's view starts empty and a denied place is never put
in it. Every folder on the way to one - the root, his home, ~/.config, /run, or the nearest of them that is there - is built anew of the entries it
has as the agent starts, without the denied names, and read-only (argv). So nothing covers a secret, and there is nothing to come off: one made,
replaced or swapped on his disk later changes a folder this view does not hold. What is bound in is the real thing, live: his folders to read and
write, a file standing directly in a folder built anew to read only - bound, it is the file as it was, and a write would be lost once his own
program renames a new one over it.

Two folders programs must be able to make things in cannot be read-only: /tmp, where a new ssh agent or tmux puts its socket under any name, and
~/.cache. They are folders of the agents' own, on his disk in the agent home (_own, on_disk), his own caches bound into the second.
It has processes of its own (nobody else's, in /proc or by ptrace), a /dev of its own with the graphics cards in it, none of the sockets that
would act as him (SOCKETS), and a network of its own, where a socket with a name but no file - his screen's - is not either; the internet and this
computer's local ports are carried into it (sandbox_net). No namespace is made inside it (--disable-userns, bubblewrap 0.8 on).
"""
import functools, glob, hashlib, os, shutil, subprocess, sys
from pathlib import Path

PACKAGES = {'bubblewrap': 'bwrap', 'slirp4netns': 'slirp4netns'}       # ...a package, and the program it has
BIN = '/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin:/run/current-system/sw/bin'      # ...never his PATH: an agent writes ~/.local/bin
# what acts as him past any wall, outside /tmp: the system bus and systemd's own door, every user's session (bus, keyring, systemd --user, Wayland - the agent gets an empty runtime
# folder of its own), his screen, a container engine's root. Denied as his secrets are, there yet or not
SOCKETS = ('/run/user', '/run/dbus', '/run/systemd/private', '/run/screen', '/run/docker.sock', '/run/podman', '/run/containerd', '/run/WSL',
           '/var/snap/lxd/common/lxd/unix.socket', '/var/lib/incus/unix.socket')
GPUS = ('/dev/dri', '/dev/kfd', '/dev/dxg', '/dev/kvm', '/dev/nvidia*')
# a new entry cannot be made in a folder built anew, so the ones ordinary programs make on first use are made before it is: always, and where the
# program is installed (home-relative)
ROOM = ('.cache', '.config', '.local/bin', '.local/lib', '.local/share', '.local/state', '.agent-browser')
ROOM_OF = {'npm': ('.npm',), 'pnpm': ('.local/share/pnpm',), 'yarn': ('.yarn',), 'bun': ('.bun',), 'uv': ('.local/share/uv',), 'cargo': ('.cargo',), 'rustup': ('.rustup',),
           'go': ('go',), 'java': ('.m2', '.gradle'), 'dotnet': ('.dotnet', '.nuget'), 'gem': ('.local/share/gem',), 'cursor-agent': ('.cursor', '.config/cursor'),
           'opencode': ('.config/opencode', '.local/share/opencode', '.local/state/opencode'), 'kimi': ('.kimi-code',), 'muse': ('.config/muse',), 'devin': ('.local/share/devin',), 'grok': ('.grok',)}
MOST = 8900         # the arguments bubblewrap takes, 9000 in all
APPARMOR = ('sudo apt install apparmor-profiles && sudo cp /usr/share/apparmor/extra-profiles/bwrap-userns-restrict /etc/apparmor.d/ '
            '&& sudo apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict')
INSTALL = {'debian': 'apt install', 'ubuntu': 'apt install', 'fedora': 'dnf install', 'rhel': 'dnf install', 'arch': 'pacman -S',
           'suse': 'zypper install', 'opensuse': 'zypper install', 'alpine': 'apk add'}
_OK = []

def tool(n) -> str: return shutil.which(n, path=BIN) or ''

def _inside(p, d) -> bool: return p == d or p.startswith(d.rstrip('/') + '/')

def runtime() -> set:
    return {os.path.realpath(d) for d in (f'/run/user/{os.getuid()}', os.environ.get('XDG_RUNTIME_DIR') or '') if d and os.path.isdir(d)}

def _own(home) -> dict:
    "The folders that are the agents' own here, by their real path: {where it stands in the view: the folder on his disk}."
    return {os.path.realpath('/tmp'): os.path.join(home, 'tmp'), os.path.realpath(Path.home() / '.cache'): os.path.join(home, 'cache')}

def on_disk(p) -> Path:
    "Where a path in /tmp that an agent names is on his disk: in the agents' own /tmp, but for a folder of his that was bound into it (argv)."
    from . import sandbox
    p = Path(p)
    q = os.path.normpath(p)
    if not q.startswith('/tmp/') or sandbox.platform() != 'linux': return p
    top = os.path.realpath(sandbox.agent_home() / 'tmp'); mine = os.path.realpath(os.path.join(top, q[5:]))
    if not mine.startswith(top + '/'): return p              # ...a link an agent made there leads to none of his files
    if os.path.isfile(mine): return Path(mine)
    above = os.path.dirname(q)
    return p if os.path.exists(q) or above != '/tmp' and os.path.isdir(above) or not os.path.isdir(os.path.dirname(mine)) else Path(mine)

def _way(p, folders, links, hid):
    """Every folder looked into on the way to `p`, every link followed on it (path -> what it says), and what must not be in the view: the place
    itself, by each name it has - or, where the way ends early, the first step of it that is not there yet."""
    at, left, n = '/', [x for x in os.path.normpath(p).split('/') if x], 0
    while left:
        x = left.pop(0)
        if x == '..': at = os.path.dirname(at); continue
        folders.add(at); q = os.path.join(at, x)
        try: to = links[q] if q in links else os.readlink(q)     # ...read once: the view has one answer, whatever it is made to say meanwhile
        except OSError: to = None
        if to is not None and (n := n + 1) <= 40:
            links[q] = to; left = [y for y in to.split('/') if y not in ('', '.')] + left
            if to.startswith('/'): at = '/'
        elif left and os.path.isdir(q) and to is None: at = q
        else: hid.add(q); return

def _view(policy) -> tuple:
    "(the folders built anew, the links among them, what is left out of them) for `policy` as his disk is now."
    folders, links, hid = {'/'}, {}, set()
    sock = os.environ.get('SSH_AUTH_SOCK') or ''
    for p in (*policy['deny'], *SOCKETS, *runtime(), *([sock] if os.path.isabs(sock) and not _inside(sock, '/tmp') else [])): _way(p, folders, links, hid)
    folders |= {f for o in _own(policy['home']) for f in (o, *map(str, Path(o).parents))}
    return {f for f in folders if not any(_inside(f, h) for h in hid)}, links, hid

def argv(policy, cwd='') -> list:
    "bwrap's arguments for the view of `policy` as his disk is now, for an agent that works in `cwd` (after _base)."
    folders, links, hid = _view(policy)
    own, a = _own(policy['home']), []
    for g in (g for p in GPUS for g in glob.glob(p)): a += ['--dev-bind', g, g]
    work = os.path.realpath(cwd) if cwd else ''
    for f in sorted(folders):                                # ...a folder before what is in it
        if f in own: a += ['--bind', own[f], f]
        elif f != '/': a += ['--tmpfs', f]
        # ...a name that only adds to a denied one is that secret too: the copy a program writes before it renames it over, or keeps (~/.claude.json.backup)
        names = {os.path.basename(h) for h in hid if os.path.dirname(h) == f}
        more = tuple(n + c for n in names for c in '.~')
        try: found = sorted(os.scandir(f), key=lambda e: e.name)
        except OSError: found = []                           # ...one he cannot list himself: only what leads on to a denied place is made in it
        for e in found:
            if e.name in names or e.name.startswith(more) or e.path in folders or e.path in links or f == '/' and e.name in ('dev', 'proc'): continue
            if f in own:
                # ...his caches, and of /tmp the one folder this agent works in. What the agents made there by that name stands, but a folder
                mine = os.path.join(own[f], e.name)
                if e.is_dir(follow_symlinks=False) and (_inside(work, e.path) or f != os.path.realpath('/tmp')) and (os.path.isdir(mine) or not os.path.lexists(mine)) \
                        and not os.path.islink(mine): a += ['--bind-try', e.path, e.path]
            elif e.is_symlink(): a += ['--symlink', os.readlink(e.path), e.path]
            # ...a mount that no longer answers stops bubblewrap itself: it is left out - and so is a socket, which answers as him whoever's it is (snapd's, Kerberos's)
            elif os.path.exists(e.path) and not Path(e.path).is_socket(): a += ['--bind-try' if e.is_dir() else '--ro-bind-try', e.path, e.path]
    for q, to in sorted(links.items()):
        if (d := os.path.dirname(q)) in folders and d not in own: a += ['--symlink', to, q]
    for d in sorted(runtime()): a += ['--perms', '0700', '--tmpfs', d]
    for b, w in [*policy['back'], (policy['home'], True)]:   # ...what an agent works in, of a place that is left out
        if os.path.isdir(b) and any(_inside(b := os.path.realpath(b), h) for h in hid): a += ['--bind' if w else '--ro-bind', b, b]
    # ...the agent home is theirs to write, and the next start binds these two out of it: a mount cannot be moved aside for a link to his secrets
    for d in own.values(): a += ['--bind', d, d]
    for f in sorted(folders - set(own)): a += ['--remount-ro', f]
    return a

def seen(policy, cwd='') -> str:
    "What an agent started now would be shown, as one word: a process started ahead is handed a task only while it is the same (sandbox.stamp)."
    a = argv(policy, cwd)
    at = [str(os.stat(p).st_ino) for p in a if p.startswith('/') and os.path.isdir(p)]           # ...a folder deleted and made again is another
    return hashlib.sha256(os.fsencode('\0'.join(a + at))).hexdigest()[:16]

@functools.lru_cache
def _asks() -> tuple:
    "...and bubblewrap 0.8 also closes it to a namespace inside it: the kernel's own doors to one stay shut (and no CLI's sandbox starts there: sandbox.nests)."
    return ('--disable-userns',) if '--disable-userns' in _run([tool('bwrap'), '--help']).stdout else ()

def _base() -> list:
    "What every wall has."
    return ['--dev', '/dev', '--proc', '/proc', '--unshare-user', '--unshare-pid', '--unshare-ipc', '--cap-drop', 'ALL', *_asks()]

def _bwrap() -> list:
    "What starts a wall: bubblewrap, by the process that gives it a network of its own."
    return [sys.executable, '-I', '-S', str(Path(__file__).with_name('sandbox_net.py')), tool('slirp4netns'), tool('bwrap')]

def _run(a, **kw):
    from . import spawn
    return spawn.run(a, capture_output=True, text=True, timeout=20, **kw)

def _says(f) -> str:
    try: return Path(f).read_text(encoding='utf-8').strip()
    except OSError: return ''

def install(pkg) -> str:
    "The line that installs `pkg` on his system, off /etc/os-release."
    ids = [w.strip('"\'') for l in _says('/etc/os-release').splitlines() if l.startswith(('ID=', 'ID_LIKE=')) for w in l.split('=', 1)[1].strip('"').split()]
    how = next((INSTALL[i.split('-')[0]] for i in ids if i.split('-')[0] in INSTALL), '')
    return f'run `sudo {how} {pkg}` in a terminal' if how else f"install the package{'s' * (' ' in pkg)} `{pkg}` with your system's package manager"

def why_not() -> str:
    "'' where its programs are here and build a wall (one is built, once), else why not and his way past it, in one line."
    if _OK: return ''
    if (lacks := [p for p, t in PACKAGES.items() if not tool(t)]):
        return f"{' and '.join(lacks)}, which the sandbox agents run in is built with, {'are' if lacks[1:] else 'is'} not installed: {install(' '.join(lacks))}"
    try: r = _run([*_bwrap(), '--ro-bind', '/', '/', *_base(), '--tmpfs', '/tmp', '--remount-ro', '/tmp', '--', '/bin/sh', '-c', ':'])
    except (OSError, subprocess.SubprocessError) as e: return f'bubblewrap could not start: {e}'
    if not r.returncode: _OK.append(1); return ''
    err = ' '.join((r.stderr or str(r.returncode)).split())[:200]
    if err.startswith('the network of the sandbox could not be made:'): return err
    if _says('/proc/sys/kernel/apparmor_restrict_unprivileged_userns') == '1':
        return f'this system lets only programs it has a profile for build a sandbox, and bubblewrap has none yet ({err}): run `{APPARMOR}` in a terminal'
    if _says('/proc/sys/user/max_user_namespaces') == '0' or _says('/proc/sys/kernel/unprivileged_userns_clone') == '0':
        return f'user namespaces, which the sandbox agents run in is made of, are switched off on this system ({err}): ask whoever looks after it'
    return f'bubblewrap could not build the sandbox agents run in: {err}'

def container() -> bool:
    "Is this a container (Docker, Podman, Kubernetes)? One that allows no user namespaces has no wall, and nothing to press in it (sandbox.platform)."
    return any(map(os.path.exists, ('/.dockerenv', '/run/.containerenv'))) or bool(os.environ.get('KUBERNETES_SERVICE_HOST') or os.environ.get('container'))

def popen(argv_, policy, task=None, **kw):
    """Start `argv_` inside the wall: tied and listed exactly as spawn starts any child - a pane by spawn.bare, everything else by spawn.popen
    (sandbox_mac.popen). The process is the one that carries its network, bwrap and the agent under it: a kill of it ends them all (spawn.end)."""
    from . import config, sandbox, spawn
    room = [Path.home() / r for r in (*ROOM, *(r for t, rs in ROOM_OF.items() if shutil.which(t) for r in rs))]
    # ...a part made later could not be bound back, nor one of his folders bound in
    for d in (*(Path(config.home()) / n for n, _ in sandbox.AGENT_PARTS), *_own(policy['home']).values(), *room):
        try: Path(d).mkdir(parents=True, exist_ok=True)
        except OSError:
            if d not in room: raise                          # ...a link of his that leads nowhere, a file by that name: his to keep
    if (odd := next((d for d in _own(os.path.realpath(policy['home'])).values() if os.path.realpath(d) != d), '')): raise sandbox.WallError(f'{odd} is a link, and agents work in the folder itself: remove the link')
    cwd = str(kw.get('cwd') or '')
    args = [*_base(), *argv(policy, cwd), *(['--chdir', os.path.abspath(cwd)] if cwd else [])]      # ...never another folder in its place, where that one is not in the view
    if len(args) > MOST: raise sandbox.WallError(f'the sandbox agents run in cannot be built around folders with this many entries directly in them: move some of those in {Path.home()} into a folder')
    p = (spawn.bare if kw.get('start_new_session') else spawn.popen)([*_bwrap(), *args, '--', *map(str, argv_)], **kw)
    p.kill = p.terminate = lambda: spawn.end(p)
    return p
