"""Phase 0 of the Windows wall (docs/plans/agent-sandbox.md): measured on a GitHub runner, printed, never failing the job.

Makes a throwaway local user, starts children as it with CreateProcessWithLogonW and says: how long a start takes, whether the child
is in a job already and which jobs still take it, whether its pipes work, whether it reaches localhost and the internet, which desktop
it runs on and whether it reads the clipboard, how many fit on a desktop of their own, whether ConPTY passes through this road, and how
long an inheritable grant takes on a profile-sized tree. Runs ONLY on a runner (SANDBOX_PROOF=1, GITHUB_ACTIONS=true): it makes a user.
"""
import ctypes, ctypes.wintypes as W, os, secrets, socket, subprocess, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if not (os.name == 'nt' and os.environ.get('SANDBOX_PROOF') == '1' and os.environ.get('GITHUB_ACTIONS') == 'true'):
    sys.exit(print('phase 0 runs only on a GitHub runner (it makes a Windows user)'))

from taskuary import spawn, sandbox_win as sw
NAME = 'tq-phase0'
sw.user_name = lambda: NAME
k = ctypes.WinDLL('kernel32', use_last_error=True)

def step(title):
    def run(f):
        print(f'\n== {title}', flush=True)
        try: f()
        except Exception as e: print(f'   FAILED: {type(e).__name__}: {e}', flush=True)
        return f
    return run

PW = secrets.token_urlsafe(24) + 'aA1-'
sw._make_user(NAME, PW)
S = sw.sid(NAME)
print('user', NAME, sw.sid_str(S), 'logon:', sw._logon_ok(PW) or 'ok')
PY = sys.executable
WALL = {'pw': PW, 'desk': None}

def walled(code, desk=None, **kw):
    return sw.Walled([PY, '-I', '-c', code], {'pw': PW, 'desk': desk}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     text=True, creationflags=0x08000000, **kw)

WHO = ("import ctypes,ctypes.wintypes as W;n=W.DWORD(256);b=ctypes.create_unicode_buffer(256);ctypes.windll.advapi32.GetUserNameW(b,ctypes.byref(n));"
       "u=ctypes.windll.user32;d=u.GetThreadDesktop(ctypes.windll.kernel32.GetCurrentThreadId());s=u.GetProcessWindowStation();"
       "nm=lambda h:(lambda x:(u.GetUserObjectInformationW(h,2,x,512,None),x.value)[1])(ctypes.create_unicode_buffer(256));"
       "print(b.value, nm(s)+'\\\\'+nm(d))")

@step('start as another user: time, job, pipes, python reachable')
def _():
    for i in range(3):
        t = time.monotonic(); p = walled('import sys; print(sys.stdin.readline().strip()[::-1])')
        ms = round((time.monotonic() - t) * 1000)
        out, err = p.communicate('olleh\n', timeout=60)
        print(f'   start {i}: {ms} ms (logon {sw.LAST.get("ms")} ms, flags {hex(sw.LAST.get("flags", 0))}) rc={p.returncode} out={out.strip()!r} err={err.strip()[:200]!r}')
    print('   already in a job (seclogon\'s) before ours:', sw.LAST.get('in_seclogon_job'))

@step('which jobs take a child started as another user')
def _():
    shared = spawn._job()
    q = subprocess.Popen([PY, '-c', 'import time; time.sleep(5)']); spawn.tie(q.pid, int(q._handle))      # the shared job, not empty
    pi = sw.logon_start(subprocess.list2cmdline([PY, '-c', 'import time; time.sleep(5)']), PW, dict(os.environ), None, 0x08000000)
    hp = W.HANDLE(pi.hp)
    print('   assign to the shared (non-empty) job:', bool(k.AssignProcessToJobObject(W.HANDLE(shared), hp)) or f'refused ({ctypes.get_last_error()})')
    j = spawn._new_job()
    print('   assign to a new empty job:', bool(k.AssignProcessToJobObject(W.HANDLE(j), hp)) or f'refused ({ctypes.get_last_error()})')
    k.ResumeThread(W.HANDLE(pi.ht))
    print('   pids in that job:', spawn.job_pids(j), 'child', pi.pid)
    k.OpenProcess.restype = W.HANDLE
    h = k.OpenProcess(0x1000, False, pi.pid)
    print('   this (admin) account opens it by pid:', bool(h), ' (his non-admin account: expected no)')
    k.TerminateJobObject(W.HANDLE(j), 1); q.kill()

@step('Stop: spawn.end ends it and its child; spawn.ours knows both')
def _():
    p = walled('import subprocess,sys,time;c=subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"]);print(c.pid,flush=True);time.sleep(60)')
    kid = int(p.stdout.readline())
    print('   ours(child), ours(grandchild):', spawn.ours(p.pid), spawn.ours(kid), ' pids in its job:', spawn.job_pids(spawn._OWN[p.pid]))
    j = spawn._OWN[p.pid]; spawn.end(p)
    time.sleep(1); print('   after end: exit', p.poll(), ' grandchild in parent list:', kid in spawn._parents())

@step('network: localhost and the internet')
def _():
    srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1); port = srv.getsockname()[1]
    threading.Thread(target=lambda: srv.accept()[0].sendall(b'hi'), daemon=True).start()
    p = walled(f'import socket,urllib.request as u;s=socket.create_connection(("127.0.0.1",{port}));print(s.recv(2));'
               'print(u.urlopen("https://example.com",timeout=20).status)')
    out, err = p.communicate(timeout=60); print('  ', out.strip().replace('\n', ' | '), err.strip()[-200:])

@step('desktop: his (winsta0\\default) vs one of its own; clipboard')
def _():
    p = walled(WHO); print('   no desktop named:', p.communicate(timeout=60)[0].strip())
    t = time.monotonic(); d = sw.desktop(S); print(f'   own station+desktop: {d!r} in {round((time.monotonic()-t)*1000)} ms', sw._DESK.get('why'))
    if d: p = walled(WHO, d); o, e = p.communicate(timeout=60); print('   on it:', o.strip(), e.strip()[-300:])
    u = ctypes.WinDLL('user32', use_last_error=True)
    ok = u.OpenClipboard(None) and u.EmptyClipboard() and k.GlobalAlloc
    if ok:
        k.GlobalAlloc.restype = ctypes.c_void_p; k.GlobalLock.restype = ctypes.c_void_p
        txt = 'phase0-clip\0'.encode('utf-16-le'); h = k.GlobalAlloc(2, len(txt)); ctypes.memmove(k.GlobalLock(ctypes.c_void_p(h)), txt, len(txt))
        k.GlobalUnlock(ctypes.c_void_p(h)); u.SetClipboardData(13, ctypes.c_void_p(h)); u.CloseClipboard()
    print('   parent clipboard set:', bool(ok))
    clip = ('import ctypes;u=ctypes.windll.user32;k=ctypes.windll.kernel32;u.GetClipboardData.restype=ctypes.c_void_p;k.GlobalLock.restype=ctypes.c_void_p;'
            'o=u.OpenClipboard(None);h=u.GetClipboardData(13) if o else 0;print("open",bool(o),"text",ctypes.wstring_at(k.GlobalLock(ctypes.c_void_p(h))) if h else None)')
    for name, dd in (('his desktop', None), ('own desktop', d)):
        if name == 'own desktop' and not d: continue
        p = walled(clip, dd); print(f'   clipboard from {name}:', p.communicate(timeout=60)[0].strip())

@step('desktop heap: 30 at once on its own desktop')
def _():
    d = sw.desktop(S)
    if not d: return print('   no own desktop')
    ps = [walled('import ctypes,time;ctypes.windll.user32.GetDesktopWindow();time.sleep(3);print("ok")', d) for _ in range(30)]
    rs = [(p.communicate(timeout=120)[0].strip(), p.returncode) for p in ps]
    print('   ok:', sum(o == 'ok' for o, _ in rs), 'codes:', sorted({hex(r & 0xFFFFFFFF) for _, r in rs}))

@step('ConPTY through CreateProcessWithLogonW (STARTUPINFOEX)')
def _():
    class COORD(ctypes.Structure): _fields_ = [('X', W.SHORT), ('Y', W.SHORT)]
    class SIEX(ctypes.Structure): _fields_ = [('si', sw._SI), ('attrs', ctypes.c_void_p)]
    ir, iw, orr, ow = W.HANDLE(), W.HANDLE(), W.HANDLE(), W.HANDLE()
    k.CreatePipe(ctypes.byref(ir), ctypes.byref(iw), None, 0); k.CreatePipe(ctypes.byref(orr), ctypes.byref(ow), None, 0)
    hpc = ctypes.c_void_p()
    rc = k.CreatePseudoConsole(COORD(80, 25), ir, ow, 0, ctypes.byref(hpc)); print('   CreatePseudoConsole:', hex(rc & 0xFFFFFFFF))
    n = ctypes.c_size_t(); k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(n))
    buf = ctypes.create_string_buffer(n.value); k.InitializeProcThreadAttributeList(buf, 1, 0, ctypes.byref(n))
    k.UpdateProcThreadAttribute(buf, 0, ctypes.c_size_t(0x20016), hpc, ctypes.sizeof(ctypes.c_void_p), None, None)
    x = SIEX(); x.si.cb = ctypes.sizeof(SIEX); x.attrs = ctypes.cast(buf, ctypes.c_void_p)
    try:
        pi = sw.logon_start(subprocess.list2cmdline([PY, '-c', 'print("through-the-pty")']), PW, dict(os.environ), None, 0x80000,
                            si=ctypes.cast(ctypes.pointer(x), ctypes.POINTER(sw._SI)).contents)
        k.ResumeThread(W.HANDLE(pi.ht)); k.WaitForSingleObject(W.HANDLE(pi.hp), 10000)
        got = []
        def rd():
            b, r = ctypes.create_string_buffer(4096), W.DWORD()
            while k.ReadFile(orr, b, 4096, ctypes.byref(r), None) and r.value: got.append(b.raw[:r.value])
        threading.Thread(target=rd, daemon=True).start(); time.sleep(2)
        print('   started; flags used', hex(sw.LAST.get('flags', 0)), '; text on the pty:', 'through-the-pty' in b''.join(got).decode('utf-8', 'replace'))
    except OSError as e: print('   refused:', e)
    k.ClosePseudoConsole(hpc)

@step('ACL: an inheritable grant on a profile-sized tree')
def _():
    root = Path(tempfile.mkdtemp(prefix='acl-'))
    for i in range(40):
        d = root / f'd{i}' / 'sub'; d.mkdir(parents=True)
        for j in range(500): (d / f'f{j}.txt').write_bytes(b'x')
    for what, f in (('grant Modify (OI)(CI) on 20000 files', lambda: sw.set_ace(str(root), S, sw.GRANT, sw.MODIFY)),
                    ('deny on one 500-file folder', lambda: sw.set_ace(str(root / 'd0'), S, sw.DENY, sw.ALL)),
                    ('has() x 25', lambda: [sw.has(str(root / 'd0'), S, sw.DENY) for _ in range(25)]),
                    ('revoke the grant', lambda: sw.set_ace(str(root), S, sw.REVOKE))):
        t = time.monotonic(); f(); print(f'   {what}: {round((time.monotonic()-t)*1000)} ms')

PTY = r'''
import ctypes, glob, os, sys, threading, time
import importlib.util as iu
d = os.path.dirname(iu.find_spec('winpty').origin)
for f in sorted(glob.glob(os.path.join(d, '*.dll')) + glob.glob(os.path.join(d, '*.pyd'))):
    try: ctypes.WinDLL(f); print('load', os.path.basename(f), 'ok')
    except OSError as e: print('load', os.path.basename(f), 'NO', e)
try:
    from winpty import PtyProcess
    p = PtyProcess.spawn(['cmd', '/c', 'echo', 'through-the-pty']); got = []
    def rd():
        try:
            while True: got.append(p.read(4096))
        except Exception: pass
    threading.Thread(target=rd, daemon=True).start(); time.sleep(4)
    print('pty', 'through-the-pty' in ''.join(got))
except Exception as e: print('pty NO', type(e).__name__, e)
'''
@step("a pty made BY the agents' user (pywinpty in a relay): which desktop, which flags")
def _():
    f = Path(os.environ.get('SystemDrive', 'C:') + '\\') / 'p0-pty.py'; f.write_text(PTY, encoding='utf-8')
    for dn, d in (('his desktop', None), ('own desktop', sw.desktop(S))):
        for fn, fl in (('no window', 0x08000000),):           # ...a new console and no flag at all answered the same (run 47653690834)
            for std in ('pipes',):
                try:
                    o = open(str(f) + '.out', 'w+') if std != 'pipes' else subprocess.PIPE
                    p = sw.Walled([PY, '-I', str(f)], {'pw': PW, 'desk': d}, stdin=subprocess.PIPE, stdout=o, stderr=subprocess.STDOUT, text=True, creationflags=fl)
                    out = p.communicate(timeout=60)[0]
                    if std != 'pipes': o.seek(0); out = o.read(); o.close()
                    print(f'   [{dn}, {fn}, {std}] rc={p.returncode}:', ' | '.join((out or '').strip().splitlines())[-700:])
                except Exception as e: print(f'   [{dn}, {fn}, {std}] {type(e).__name__}: {e}')

@step("Codex's own Windows sandbox (mxc), run by the agents' user")
def _():
    import shutil
    root = Path(os.environ.get('SystemDrive', 'C:') + '\\') / 'p0-codex'; home = root / 'home'; work = root / 'work'
    for d in (home, work): d.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([shutil.which('npm'), 'install', '--silent', '--no-audit', '--no-fund', '--prefix', str(root), '@openai/codex'],
                       capture_output=True, text=True, timeout=400)
    print('   npm install:', r.returncode, (r.stderr or '').strip()[-200:])
    sw.set_ace(str(root), S, sw.GRANT, sw.MODIFY)
    codex = str(root / 'node_modules' / '.bin' / 'codex.cmd')
    env = {**os.environ, 'CODEX_HOME': str(home), 'TMP': str(home), 'TEMP': str(home)}
    for name, extra in (('version', ['--version']), ('sandbox mxc, echo', ['-c', 'windows.sandbox="mxc"', 'sandbox', '--', 'cmd', '/c', 'echo', 'hi']),
                        ('sandbox mxc, write the work folder', ['-c', 'windows.sandbox="mxc"', 'sandbox', '--', 'cmd', '/c', 'echo hi> made.txt & type made.txt']),
                        ('sandbox unnamed, echo', ['sandbox', '--', 'cmd', '/c', 'echo', 'hi'])):
        cmd = ['cmd', '/c', codex, *extra]
        for who, start in (('as this account', lambda: subprocess.Popen(cmd, cwd=str(work), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                                    stderr=subprocess.PIPE, text=True)),
                           ("as the agents' user", lambda: sw.Walled(cmd, WALL, cwd=str(work), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                                  stderr=subprocess.PIPE, text=True, creationflags=0x08000000))):
            try:
                p = start(); out, err = p.communicate(timeout=120)
                print(f'   [{name}] {who}: rc={p.returncode} out={out.strip()[-160:]!r} err={err.strip()[-300:]!r}')
            except Exception as e: print(f'   [{name}] {who}: {type(e).__name__}: {e}')
    shutil.rmtree(root, ignore_errors=True)

@step('clean up')
def _():
    ss = sw.sid_str(S)
    print('   NetUserDel:', ctypes.WinDLL('netapi32').NetUserDel(None, NAME), ' DeleteProfile:', ctypes.WinDLL('userenv').DeleteProfileW(ss, None, None))
