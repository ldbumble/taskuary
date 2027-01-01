"""The network of a walled agent on Linux (sandbox_linux.popen): one of its own. Every abstract socket of his - an X server's, a desktop's, a session
bus's - belongs to HIS network, so none is hidden by name: the agent's has none of them, nor can one come into it.

  python -I -S sandbox_net.py <slirp4netns> <the doors: an address and its port by line> <bwrap's arguments> -- <the agent's>

This process is the wall's first: it starts bwrap with a network of its own, slirp4netns to carry that to the internet, and then carries the local
ports itself (Ports): of his the doors alone - Taskuary's, and where his AI answers here (sandbox_linux._doors) - on the same address and port, and
all the agent serves there, which answers him. A database, a developer server, a browser's debugging port of his is not in the agent's network; and
slirp4netns connects as him, so this computer's own addresses have no way to it (Ports.shut). Nor does it hold his sign-in's keys (keyless).
The agent's program starts only once all of it stands; where it cannot, it never starts and why is said.
Nothing is left behind: bwrap dies with this process, slirp4netns and the door into the network end as their pipe from it closes.
Run as a file, with Python's own library alone: every start waits for it.
"""
import errno, fcntl, json, os, select, signal, socket, struct, sys, threading

OWNER_NS, FLAGS, NEWUSER, NEWNET = 0xb701, 0x8913, 0x10000000, 0x40000000       # ...ioctls NS_GET_USERNS and SIOCGIFFLAGS, setns's CLONE_*
EVERY = 0.25                                                    # ...how often the ports are looked at
CIDR, DNS = '192.0.2.0/24', '192.0.2.3'                         # ...a range no network has (RFC 5737): a place of his by such a number would be out of reach

KEYCTL = {'x86_64': 250, 'i386': 288, 'i686': 288, 'armv7l': 311, 'armv6l': 311, 'ppc64le': 271, 's390x': 280}        # ...the call's number; 219 on every newer machine

def keyless():
    "Leave the kernel keyring his sign-in gave every process of it, for an empty one: what this starts holds none of his keys."
    import ctypes
    if ctypes.CDLL(None, use_errno=True).syscall(KEYCTL.get(os.uname().machine, 219), 1, None) < 0 and (e := ctypes.get_errno()) not in (errno.ENOSYS, errno.EPERM):
        raise OSError(e, 'his keyring could not be left')       # ...a kernel without one, a container that allows none: nobody's to read

def child(argv, keep, err=None) -> int:
    "`argv` as a process of this one, holding of its open files only `keep` and the three every program has."
    if (pid := os.fork()): return pid
    try:
        for fd in keep: os.set_inheritable(fd, True)
        if err is not None: quiet(err)
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)           # ...Python ignores it, and what it starts would too
        os.execv(argv[0], argv)
    except OSError as e: os.write(2, f'{argv[0]}: {e}\n'.encode())
    finally: os._exit(127)

def quiet(err=None):
    "Let go of the agent's own input and output: whoever reads them waits for their end, and it is the agent that ends them."
    null = os.open('/dev/null', os.O_RDWR)
    for fd in (0, 1): os.dup2(null, fd)
    os.dup2(null if err is None else err, 2)

def enter(user, net):
    "Put this process into the agent's network, by way of the user namespace that owns it."
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    for fd, kind in ((user, NEWUSER), (net, NEWNET)):
        if libc.setns(fd, kind): raise OSError(ctypes.get_errno(), 'the sandbox\'s network could not be entered')

def door(user, net, ready_writer) -> tuple:
    """A process inside the agent's network that hands this one what only it can: that network's lists of ports, and sockets of it. A socket stays in
    the network it was made in, so everything else is done out here. -> (its pid, the end to ask it on, the lists)"""
    ours, its = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    if not (pid := os.fork()):
        try:
            # Only slirp may hold the write end. Its exit has to wake the startup check.
            os.close(ready_writer)
            ours.close(); quiet(2); enter(user, net)
            lists = [os.open(f, os.O_RDONLY) for f in LISTS if os.path.exists(f)]
            socket.send_fds(its, [b'.'], lists); quiet()
            while (b := its.recv(1)):
                try: s = socket.socket(*{b'4': (socket.AF_INET,), b'6': (socket.AF_INET6,), b'r': (socket.AF_NETLINK, socket.SOCK_RAW)}[b])
                except OSError: its.send(b'-'); continue
                with s: socket.send_fds(its, [b'.'], [s.fileno()])
        except OSError as e: os.write(2, f'{e}\n'.encode())
        finally: os._exit(0)
    its.close()
    return pid, ours, socket.recv_fds(ours, 1, 2)[1]

LISTS = ('/proc/self/net/tcp', '/proc/self/net/tcp6')

def address(raw) -> tuple:
    "The addresses of this computer's own a listening one answers on, as the kernel lists it: 127.x and ::1, both for one that answers everywhere."
    b = b''.join(bytes.fromhex(raw[i:i + 8])[::-1] for i in range(0, len(raw), 8)) if sys.byteorder == 'little' else bytes.fromhex(raw)
    if b[:12] == bytes(10) + b'\xff\xff': b = b[12:]
    if not any(b): return ('127.0.0.1',) if len(b) == 4 else ('127.0.0.1', '::1')
    if len(b) == 4: return (socket.inet_ntoa(b),) if b[0] == 127 else ()
    return ('::1',) if b == bytes(15) + b'\1' else ()

def listening(lists) -> set:
    "{(address, port)} that take a connection on this computer's own addresses, off the kernel's lists: those that listen stand first in them."
    out = set()
    for fd in lists:
        os.lseek(fd, 0, 0)
        with open(fd, closefd=False) as f:
            next(f, '')
            for row in f:
                at, state = row.split()[1:4:2]
                if state != '0A': break
                raw, _, port = at.partition(':')
                out |= {(a, int(port, 16)) for a in address(raw)}
    return out

def addresses(trie) -> set:
    "This computer's own IPv4 addresses on its networks, off the kernel's routes - but those no network has (CIDR), which slirp4netns answers itself."
    os.lseek(trie, 0, 0); out, at = set(), ''
    with open(trie, closefd=False) as f:
        for l in f:
            if '|-- ' in l: at = l.split()[-1]
            elif '/32 host LOCAL' in l and not at.startswith(('127.', CIDR[:-4])): out.add(at)
    return out

def told(s, kind, body, **attrs):
    "One change to a network, asked of the kernel on its own socket `s`: `body`, then the addresses by attribute - done, or there already, or gone."
    body += b''.join(struct.pack('HH', 8, int(k[1:])) + socket.inet_aton(v) for k, v in attrs.items())
    s.send(struct.pack('IHHII', 16 + len(body), kind, 0x405, 1, 0) + body)          # ...NLM_F_REQUEST | ACK | CREATE
    if (e := -struct.unpack_from('i', s.recv(4096), 16)[0]) not in (0, errno.EEXIST, errno.ESRCH): raise OSError(e, os.strerror(e))

def carry(a, b):
    "Each way until both have ended: one that has said all it has to may still be answered."
    def one(frm, to):
        try:
            while (d := frm.recv(65536)): to.sendall(d)
            to.shutdown(socket.SHUT_WR)
        except OSError:
            for s in (a, b):
                try: s.shutdown(socket.SHUT_RDWR)
                except OSError: pass
    (t := threading.Thread(target=one, args=(a, b), daemon=True)).start(); one(b, a); t.join()
    a.close(); b.close()

class Ports:
    "The local ports of two networks carried into each other - of his the `doors` alone: looked at again and again, as programs on either side start and stop."
    def __init__(self, ask, lists, doors=()):
        self.ask, self.lock, self.doors, self.no = ask, threading.Lock(), set(doors), set()
        self.trie = os.open('/proc/self/net/fib_trie', os.O_RDONLY)
        self.sides = ([os.open(f, os.O_RDONLY) for f in LISTS if os.path.exists(f)], self.here), (lists, self.there)
        self.up = {}, {}                                        # ...{(address, port): the socket that stands for it} here, and there

    def here(self, v6): return socket.socket(socket.AF_INET6 if v6 else socket.AF_INET)
    def there(self, v6, kind=b''):
        with self.lock:
            self.ask.send(kind or (b'6' if v6 else b'4')); fds = socket.recv_fds(self.ask, 1, 1)[1]
        if not fds: raise OSError('no socket')
        return socket.socket(fileno=fds[0])

    def shut(self):
        """No way from the agent's network to this computer's own addresses, 127.x too: a route that refuses. For a socket tied to
        the internet's side (SO_BINDTODEVICE), which the loopback's own routes do not hold, the kernel then asks for the address next door, where
        slirp4netns answers for none of them: nothing leaves. A door at one of them stands on the agent's loopback."""
        now = {('127.0.0.0', 8), *((a, 32) for a in addresses(self.trie))}
        if now == self.no: return
        with self.there(False, b'r') as s:
            for add, which in ((True, now - self.no), (False, self.no - now)):
                for a, n in which:
                    told(s, 24 if add else 25, struct.pack('8BI', socket.AF_INET, n, 0, 0, 254, 4, 0, 7, 0), _1=a)       # ...RTM_NEWROUTE, RTM_DELROUTE; RTN_UNREACHABLE
                    if add and a in {d for d, _ in self.doors}: told(s, 20, struct.pack('4BI', socket.AF_INET, 32, 0, 254, 1), _1=a, _2=a)     # ...RTM_NEWADDR, on lo
        self.no = now

    def look(self):
        self.shut()
        for i in (0, 1):                                        # ...what listens on the one side, and is not ours, stands on the other
            (lists, _), (_, make), mine, up = self.sides[i], self.sides[1 - i], self.up[i], self.up[1 - i]
            now = listening(lists) - set(mine)
            if not i: now = now & self.doors | {d for d in self.doors if d[0] in {a for a, _ in self.no}}       # ...one not on the loopback is in no list of it: always there
            for at in set(up) - now: up.pop(at).close()
            for at in now - set(up):
                s = None
                try:
                    s = make(':' in at[0])
                    if ':' in at[0]: s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.setblocking(False); s.bind(at); s.listen(128); up[at] = s
                except OSError:                                 # ...a port of that side's own program: its, and looked at again
                    if s: s.close()

    def take(self, s, at, side):
        try: c, _ = s.accept()
        except OSError: return
        def go():
            try: to = self.sides[1 - side][1](':' in at[0]); to.connect(at)
            except OSError: return c.close()
            carry(c, to)
        c.setblocking(True)
        try: threading.Thread(target=go, daemon=True).start()
        except RuntimeError: c.close()

    def run(self, until):
        "Until the process behind the pidfd `until` has ended."
        import time
        due = 0
        while True:
            if (now := time.monotonic()) >= due: self.look(); due = now + EVERY
            p = select.poll(); by = {s.fileno(): (s, at, i) for i in (0, 1) for at, s in self.up[i].items()}
            for fd in (until, *by): p.register(fd, select.POLLIN)
            for fd, _ in p.poll(max(0, due - time.monotonic()) * 1000):
                if fd == until: return
                self.take(*by[fd])

def names() -> bytes:
    "His resolv.conf for a network whose names slirp4netns answers, as his own would: the same search list and options."
    try: kept = [l for l in open('/etc/resolv.conf') if l.split()[:1] and l.split()[0] in ('search', 'domain', 'options')]
    except (OSError, UnicodeError): kept = []
    return ''.join((f'nameserver {DNS}\n', *(l if l.endswith('\n') else l + '\n' for l in kept))).encode()

def end(*pids):
    for p in pids: os.kill(p, signal.SIGKILL); os.waitpid(p, 0)

def main(slirp, doors, *argv) -> int:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    try: keyless()
    except OSError as e: os.write(2, f'the sandbox could not be started apart from his sign-in: {e}\n'.encode()); return 125
    doors = [(a, int(p)) for a, p in map(str.split, doors.splitlines())]
    (told, tells), (held, go), (ends, alive), (ready, is_up) = (os.pipe() for _ in range(4))
    at, more, keep = argv.index('--'), ['--unshare-net', '--die-with-parent', '--info-fd', str(tells), '--block-fd', str(held)], [tells, held]
    if os.path.isfile('/etc/resolv.conf'):
        r, w = os.pipe(); os.write(w, names()); os.close(w); keep.append(r)
        more += ['--ro-bind-data', str(r), os.path.realpath('/etc/resolv.conf')]
    wall = child([*argv[:at], *more, *argv[at:]], keep)
    for fd in keep: os.close(fd)
    said = b''.join(iter(lambda: os.read(told, 4096), b''))
    code = lambda: os.waitstatus_to_exitcode(os.waitpid(wall, 0)[1]) % 256
    if not said: return code()                                  # ...bwrap has said why itself
    helpers, err, ended = [], os.memfd_create('slirp'), os.pidfd_open(wall)
    try:
        net = os.open(f"/proc/{json.loads(said)['child-pid']}/ns/net", os.O_RDONLY); user = fcntl.ioctl(net, OWNER_NS)
        pid, ask, lists = door(user, net, is_up); helpers.append(pid)
        if not lists: raise OSError('the sandbox\'s network could not be entered')
        ports = Ports(ask, lists, doors)
        with ports.there(False) as s:                           # ...bwrap gives the loopback its address and then puts it up: whoever did either before it would fail it
            while not struct.unpack_from('H', fcntl.ioctl(s, FLAGS, struct.pack('16sH22x', b'lo', 0)), 16)[0] & 1:
                if select.select([ended], [], [], 0.001)[0]: return code()
        helpers.append(child([slirp, '--configure', f'--cidr={CIDR}', '--mtu=65520', '--disable-host-loopback', '--enable-seccomp', f'--ready-fd={is_up}', f'--exit-fd={ends}',
                              f'--userns-path=/proc/self/fd/{user}', '--netns-type=path', f'/proc/self/fd/{net}', 'tap0'], [is_up, ends, user, net], err))
        for fd in (is_up, ends): os.close(fd)
        if not os.read(ready, 1): raise OSError(' '.join(os.pread(err, 2000, 0).decode('utf-8', 'replace').split()) or 'slirp4netns did not start')
        ports.look(); os.write(go, b'.')
    except OSError as e:
        os.write(2, f'the network of the sandbox could not be made: {e}\n'.encode())
        end(wall, *helpers); return 125
    quiet(); ports.run(ended)
    end(*helpers); return code()

if __name__ == '__main__': os._exit(main(*sys.argv[1:]))
