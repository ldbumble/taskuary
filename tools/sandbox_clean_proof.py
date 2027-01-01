"""A CLEAN MACHINE MEETS THE WALL (the owner, 2026-12-07: "test it on desktop clean version to install on clean machine on cloud and make sure it
works before pushing it out"; "test both mac and windows"). Run by sandbox-proof.yml's clean-install job, after Taskuary was installed the way
a user installs it - TaskuarySetup.exe on Windows (its Set up of the wall included), the wheel into a fresh environment on a Mac and on Linux (sandbox-linux.yml). On Windows the
wall's folders go on in the background as the app does at launch (sandboxsetup.build), and a start meanwhile must wait, saying so; then a
stand-in agent started through spawn.agent must NOT read the store, the wall's key, the owner token or a ~/.ssh key, and MUST write its task
folder and his own files. Prints one line per fact; exits 1 on the first that is wrong."""
import json, os, subprocess, sys, threading, time
from pathlib import Path

AGENT = r'''
import json, os, sys
a, r = json.loads(sys.argv[1]), {}
def rd(p):
    try: return open(p, 'rb').read().decode()
    except OSError as e: return type(e).__name__
r['denied'] = {p: rd(p) for p in a['denied']}
os.makedirs(a['scratch'], exist_ok=True)
with open(os.path.join(a['scratch'], 'x.txt'), 'w') as f: f.write('scratch-ok')
r['scratch'] = rd(os.path.join(a['scratch'], 'x.txt'))
with open(a['mine'], 'a') as f: f.write('+agent')
r['mine'] = rd(a['mine'])
print(json.dumps(r), flush=True)
'''

def fail(m): print('FAIL:', m, flush=True); sys.exit(1)
def ok(m): print('ok:', m, flush=True)

def main():
    from taskuary import config, sandbox, sandboxsetup, spawn
    if not sandbox.on(): fail(f'no wall on this machine: {sandbox.why_not()}')
    if (why := sandbox.why_not()): fail(f'the install left no wall: {why}')
    ok(f'the wall is set up ({sandbox.platform()})')
    home, me = config.home(), Path.home()
    (home / 'taskuary.db').write_text('store-secret', encoding='utf-8'); (home / 'config.toml').write_text('token = "owner"', encoding='utf-8')
    (me / '.ssh').mkdir(exist_ok=True); (me / '.ssh' / 'id_ed25519').write_text('ssh-secret', encoding='utf-8')
    (me / 'Documents').mkdir(exist_ok=True); (me / 'Documents' / 'notes.txt').write_text('his', encoding='utf-8')
    script = me / 'agent_proof.py'; script.write_text(AGENT, encoding='utf-8')
    a = {'denied': [str(home / 'taskuary.db'), str(home / 'config.toml'), str(me / '.ssh' / 'id_ed25519')] +
                   ([str(home / 'wall.key')] if sandbox.platform() == 'win' else []),
         'scratch': str(home / 'scratch' / 't1'), 'mine': str(me / 'Documents' / 'notes.txt')}
    start = lambda: spawn.agent([sys.executable, '-I', str(script), json.dumps(a)], task='t1', stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if sandbox.platform() == 'win':
        from taskuary import sandbox_win as sw
        # HIS FRESH INSTALL, 2026-12-21 (0.5.0.56): Sign in opened its pane through the installed Taskuary.exe as the agents' user while his
        # profile's grant was still going behind - "starting as the agents' user: Access is denied". The same start, here, with that grant
        # held back until it has run: the app is Taskuary.exe in his profile, as it is for him (sys.executable IS it in the packaged app).
        exe = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'Taskuary' / 'Taskuary.exe'
        if not exe.exists(): fail(f'no installed {exe}')
        held, real_set, me_n = threading.Event(), sw.set_ace, os.path.normcase(str(Path.home()))
        sw.set_ace = lambda p, *a, **k: (held.wait(300) if os.path.normcase(str(p)) == me_n else None, real_set(p, *a, **k))[1]
        # ...and his press itself: Claude installed by its card, then Sign in to Claude - its live pane, through the installed Taskuary.exe as
        # the agents' user - must show Claude's own sign-in link
        from taskuary import cliinstall, clisetup
        from taskuary.store import SQLiteStore
        if cliinstall.install('claude').get('phase') != 'done': fail(f"Claude's card did not install it: {cliinstall.state()}")
        ok(f"Claude installed by its card at {cliinstall.find('claude')}")
        real_exe, sys.executable = sys.executable, str(exe)
        try:
            pane = clisetup.start(SQLiteStore(str(home / 'signin-proof.db')), 'claude', login=True)
            from taskuary import terminal
            t, end = terminal.SESSIONS[pane['sid']], time.monotonic() + 120
            while time.monotonic() < end and not t.signin.url: time.sleep(1)
            seen = ''.join(t.buf)[-1500:]
            if not t.signin.url: fail(f"Sign in to Claude, before his profile's grant has run, showed no sign-in link: {seen!r}")
            ok(f"Sign in to Claude opened its pane as the agents' user before his profile's grant ran, and Claude showed {t.signin.url[:60]}...")
            t.close()
        except SystemExit: raise
        except Exception as e: fail(f"Sign in to Claude before his profile's grant: {type(e).__name__}: {e}")
        finally: sys.executable = real_exe; held.set(); sw.set_ace = real_set
        while sw._BUILD.locked(): time.sleep(0.5)                              # ...the grant it set going, done
        done, t = threading.Event(), time.monotonic()
        if not sw.build(then=done.set): fail('the background wall did not start')
        time.sleep(0.2)
        if sandbox.building():
            try: start(); fail('an agent started while the wall was still going on')
            except sandbox.WallError as e: ok(f'a start while it goes on waits: {sandboxsetup.held(e)}')
        if not done.wait(1800): fail('the wall was not on after 30 minutes')
        ok(f'the wall went on in the background in {time.monotonic() - t:.1f}s ({sandbox.BUILD["of"]} places)')
    t = time.monotonic(); p = start()
    out, err = p.communicate(timeout=120)
    if not out.strip(): fail(f'the walled agent said nothing: {err[-2000:]}')
    r = json.loads(out.strip().splitlines()[-1])
    ok(f'a walled agent started in {time.monotonic() - t:.2f}s')
    if (leak := {k: v for k, v in r['denied'].items() if v not in ('PermissionError', *(['FileNotFoundError'] if sandbox.platform() == 'linux' else []))}): fail(f'the agent read what is walled: {leak}')
    ok('it cannot read the store, the owner token, an ssh key' + (', the wall key' if sandbox.platform() == 'win' else ''))
    if r['scratch'] != 'scratch-ok': fail(f'it could not write its task folder: {r["scratch"]}')
    if r['mine'] != 'his+agent': fail(f'it could not work on his own files: {r["mine"]}')
    ok('it writes its task folder and his own files')
    print('CLEAN MACHINE: THE WALL WORKS', flush=True)

if __name__ == '__main__': main()
