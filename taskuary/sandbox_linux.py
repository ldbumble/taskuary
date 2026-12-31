"""The Linux wall: bubblewrap (bwrap) around his secrets and Taskuary's home (sandbox.py, docs/plans/agent-sandbox.md).

The same policy as Seatbelt's (sandbox_mac), built of mounts and with no privilege of ours: the agent sees the whole disk as he has it, then each
policy()['deny'] place is covered - a folder by an empty one nobody may open, a file by one nobody may read - and the parts an agent works in
are bound back. It has processes of its own (nobody else's, in /proc or by ptrace), a /dev of its own with the graphics cards in it, and none
of the sockets that would act as him (SOCKETS); the network stays open. No namespace is made inside it (--disable-userns, bubblewrap 0.8 on).

A mount covers what is THERE, and Linux takes it off when his own program renames a new file over it (Claude Code, at every write of
~/.claude.json). So a folder holding a secret FILE is built again without it (argv), and a place made or replaced while an agent runs is covered
within TICK (mend): Taskuary enters the wall's own namespaces, which are his account's, and mounts the cover there.
"""
import fcntl, functools, glob, json, os, re, shutil, subprocess, threading, time
from pathlib import Path

BIN = '/usr/bin:/bin:/usr/sbin:/sbin:/usr/local/bin:/run/current-system/sw/bin'      # ...never his PATH: an agent writes ~/.local/bin
TICK = 0.5
# what acts as him past any wall: his session's bus (keyring, systemd --user), his ssh and gpg agents, his screen, his tmux, a container
# engine's root. His runtime folder (/run/user/N: bus, keyring, Wayland) is an empty one of the agent's own
SOCKETS = ('/tmp/.X11-unix', '/tmp/.ICE-unix', '/tmp/ssh-*', '/tmp/tmux-{uid}', '/run/screen', '/run/docker.sock', '/run/podman', '/run/containerd',
           '/var/snap/lxd/common/lxd/unix.socket', '/var/lib/incus/unix.socket', '/run/WSL')
GPUS = ('/dev/dri', '/dev/kfd', '/dev/dxg', '/dev/kvm', '/dev/nvidia*')
APPARMOR = ('sudo apt install apparmor-profiles && sudo cp /usr/share/apparmor/extra-profiles/bwrap-userns-restrict /etc/apparmor.d/ '
            '&& sudo apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict')
INSTALL = {'debian': 'apt install', 'ubuntu': 'apt install', 'fedora': 'dnf install', 'rhel': 'dnf install', 'arch': 'pacman -S',
           'suse': 'zypper install', 'opensuse': 'zypper install', 'alpine': 'apk add'}
_OK, _LIVE, _LOCK = [], {}, threading.Lock()                # _LIVE: the bwrap process -> its Wall

def tool(n) -> str: return shutil.which(n, path=BIN) or ''

def _inside(p, d) -> bool: return p == d or p.startswith(d.rstrip('/') + '/')

def shut_file() -> Path:
    "The empty file nobody may read that covers a secret one - in Taskuary's home, where no agent can put another in its place."
    from . import config
    f = Path(config.home()) / 'walled'
    if not f.exists(): f.parent.mkdir(parents=True, exist_ok=True); f.touch()
    f.chmod(0); return f

def runtime() -> set:
    return {os.path.realpath(d) for d in (f'/run/user/{os.getuid()}', os.environ.get('XDG_RUNTIME_DIR') or '') if d and os.path.isdir(d)}

def places(deny) -> list:
    "Every denied place and socket that is there now, by its real path, the outermost of them."
    ps = [*deny, *(p for g in SOCKETS for p in glob.glob(g.format(uid=os.getuid()))), os.environ.get('SSH_AUTH_SOCK') or '']
    out = []
    for p in sorted({os.path.realpath(p) for p in ps if p and os.path.exists(p)}):
        if not any(_inside(p, d) for d in (*out, *runtime())): out.append(p)
    return out

def argv(policy) -> tuple:
    "(bwrap's arguments for `policy` as his disk is now, the places covered, the folders built again without the secret file in them)."
    home, shut, hid = os.path.realpath(Path.home()), str(shut_file()), places(policy['deny'])
    back = [(os.path.realpath(p), w) for p, w in [*policy['back'], (policy['home'], True)] if os.path.isdir(p)]
    a = ['--bind', '/', '/', *_base()]
    for g in (g for p in GPUS for g in glob.glob(p)): a += ['--dev-bind', g, g]
    # ...a folder above a covered one is a mount of its own, which cannot be renamed: moved aside, what it holds would stand uncovered at a new name
    for d in sorted({str(u) for p in hid for u in Path(p).parents if not _inside(home, str(u)) and os.access(u.parent, os.W_OK)}): a += ['--bind', d, d]
    again = {d for p in hid if not os.path.isdir(p) and (d := os.path.dirname(p)) != home and _inside(d, home)}
    for d in sorted(again):
        a += ['--tmpfs', d]
        for e in sorted(os.scandir(d), key=lambda e: e.name):
            if e.path in hid and not e.is_dir(): continue
            a += ['--symlink', os.readlink(e.path), e.path] if e.is_symlink() else ['--bind-try', e.path, e.path]
        a += ['--remount-ro', d]
    for d in runtime(): a += ['--perms', '0700', '--tmpfs', d]
    for p in hid:
        if not os.path.isdir(p): a += [] if os.path.dirname(p) in again else ['--ro-bind', shut, p]; continue
        mine = [(b, w) for b, w in back if _inside(b, p)]
        a += ['--perms', '0555' if mine else '0000', '--tmpfs', p]
        for b, w in mine: a += ['--bind' if w else '--ro-bind', b, b]
        if _inside(shut, p): a += ['--ro-bind', shut, shut]
        a += ['--remount-ro', p]
    return a, hid, again

@functools.lru_cache
def _base() -> list:
    """What every wall has. bubblewrap 0.8 also closes it to a namespace inside it: one would keep a copy of the mounts that mend does not reach
    (and no CLI's own sandbox starts there: sandbox.nests)."""
    return ['--dev', '/dev', '--proc', '/proc', '--unshare-user', '--unshare-pid', '--unshare-ipc', '--cap-drop', 'ALL',
            *(['--disable-userns'] if '--disable-userns' in _run([tool('bwrap'), '--help']).stdout else [])]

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
    return f'run `sudo {how} {pkg}` in a terminal' if how else f"install the package `{pkg}` with your system's package manager"

def why_not() -> str:
    "'' where bwrap is here and builds a wall that mend can reach into (one is built, once), else why not and his way past it, in one line."
    from . import spawn
    if _OK: return ''
    if not tool('bwrap'): return f"bubblewrap, which builds the sandbox agents run in, is not installed: {install('bubblewrap')}"
    if not (tool('nsenter') and tool('mount')): return f"`nsenter` and `mount`, which keep the sandbox agents run in whole, are not installed: {install('util-linux')}"
    try:
        p, pid = _start(spawn.popen, ['--bind', '/', '/', *_base()], ['/bin/sh', '-c', 'echo up; read x'],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        said = _cover(pid, '/tmp', True) if p.stdout.readline() else ''
        err = p.communicate('\n', timeout=20)[1].strip()
    except (OSError, subprocess.SubprocessError) as e: return f'bubblewrap could not start: {e}'
    if not (p.returncode or said): _OK.append(1); return ''
    err = ' '.join((err or said or str(p.returncode)).split())[:200]
    if _says('/proc/sys/kernel/apparmor_restrict_unprivileged_userns') == '1':
        return f'this system lets only programs it has a profile for build a sandbox, and bubblewrap has none yet ({err}): run `{APPARMOR}` in a terminal'
    if _says('/proc/sys/user/max_user_namespaces') == '0' or _says('/proc/sys/kernel/unprivileged_userns_clone') == '0':
        return f'user namespaces, which the sandbox agents run in is made of, are switched off on this system ({err}): ask whoever looks after it'
    return f'bubblewrap could not build the sandbox agents run in: {err}'

def container() -> bool:
    "Is this a container (Docker, Podman, Kubernetes)? One that allows no user namespaces has no wall, and nothing to press in it (sandbox.platform)."
    return any(map(os.path.exists, ('/.dockerenv', '/run/.containerenv'))) or bool(os.environ.get('KUBERNETES_SERVICE_HOST') or os.environ.get('container'))

def _start(popen, args, cmd, **kw) -> tuple:
    "(the bwrap process, the pid of its wall - 0 where none was built)."
    r, w = os.pipe()
    try: p = popen([tool('bwrap'), *args, '--info-fd', str(w), '--', *cmd], pass_fds=(*kw.pop('pass_fds', ()), w), **kw)
    except BaseException: os.close(r); raise
    finally: os.close(w)
    with os.fdopen(r) as f: said = f.read()
    return p, json.loads(said)['child-pid'] if said.strip() else 0

def _cover(pid, p, folder) -> str:
    "Cover `p` in the wall of `pid`, from outside: its mount namespace entered with the user namespace that owns it -> '' or why not."
    try:
        mnt = os.open(f'/proc/{pid}/ns/mnt', os.O_RDONLY)
        try: user = fcntl.ioctl(mnt, 0xb701)                 # NS_GET_USERNS
        except OSError: os.close(mnt); raise
    except OSError as e: return str(e)
    how = ['-t', 'tmpfs', '-o', 'ro,mode=0', 'tmpfs'] if folder else ['--bind', str(shut_file())]
    try: r = _run([tool('nsenter'), f'--user=/proc/self/fd/{user}', f'--mount=/proc/self/fd/{mnt}', '--preserve-credentials', tool('mount'), *how, p], pass_fds=(user, mnt))
    except (OSError, subprocess.SubprocessError) as e: return str(e)
    finally: os.close(user); os.close(mnt)
    return r.stderr.strip() or f'mount: {r.returncode}' if r.returncode else ''

def _mounted(pid) -> set:
    "Where something is mounted in the wall of `pid`, by its real path (the kernel writes a space in one as \\040)."
    try: rows = Path(f'/proc/{pid}/mountinfo').read_bytes().splitlines()
    except OSError: return set()
    return {os.fsdecode(re.sub(rb'\\([0-7]{3})', lambda m: bytes([int(m[1], 8)]), r.split()[4])) for r in rows}

class Wall:
    "One that stands: its pid, the places it was built over, the folders built again in it, and is it whole yet (`up`)?"
    def __init__(self, pid, hid, again): self.pid, self.hid, self.again, self.up = pid, set(hid), again, False

def mend(deny=None):
    "Cover, in every wall that stands, each denied place made or replaced since it was built. What is mounted there is read, never remembered."
    from . import sandbox
    with _LOCK:
        for p in [p for p in _LIVE if p.poll() is not None]: del _LIVE[p]
        if not _LIVE: return
        hid = places(sandbox.denied() if deny is None else deny)
        for p, w in _LIVE.items():
            on = _mounted(w.pid)
            w.up = w.up or bool(on & w.hid)                  # ...bwrap still builds it until its own covers stand: nothing of ours goes between
            for h in hid if on and w.up else ():
                if h in on or os.path.dirname(h) in w.again: continue
                if (why := _cover(w.pid, h, os.path.isdir(h))) and os.path.exists(h) and p.poll() is None:
                    from loguru import logger
                    logger.warning(f'wall: {h} was not covered in a running agent - {why[:200]}')

_WATCH = []
def _watch(p, wall):
    "Keep the wall of `p` whole while it runs (mend, each TICK)."
    def go():
        while _LIVE:
            try: mend()
            except Exception as e:
                from loguru import logger
                logger.warning(f'wall: the running agents were not looked over - {str(e)[:200]}')
            time.sleep(TICK)
    with _LOCK:
        _LIVE[p] = wall
        if not (_WATCH and _WATCH[0].is_alive()): _WATCH[:] = [threading.Thread(target=go, daemon=True, name='wall-mend')]; _WATCH[0].start()

def popen(argv_, policy, task=None, **kw):
    """Start `argv_` inside the wall: tied and listed exactly as spawn starts any child - a pane by spawn.bare, everything else by spawn.popen
    (sandbox_mac.popen). The process is bwrap's, its agent a child of it: a kill of it ends them all (spawn.end)."""
    from . import config, sandbox, spawn
    for n, _ in sandbox.AGENT_PARTS: (Path(config.home()) / n).mkdir(parents=True, exist_ok=True)       # ...a part made later could not be bound back
    args, hid, again = argv(policy)
    p, pid = _start(spawn.bare if kw.get('start_new_session') else spawn.popen, args, list(map(str, argv_)), **kw)
    p.kill = p.terminate = lambda: spawn.end(p)
    if pid: _watch(p, Wall(pid, hid, again))
    return p
