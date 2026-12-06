"""Phase 0 of the macOS wall (docs/plans/agent-sandbox.md): measure, print, never fail. Run on a real Mac (the sandbox-proof workflow).

(a) does sandbox-exec nest; (b) Codex's own Seatbelt inside our profile; (c) where Claude Code and Codex keep their sign-in when the keychain's
services are denied; plus what the profile does to the everyday things an agent runs (cwd under the walled home, TLS, pbpaste, osascript).
"""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taskuary import sandbox_mac as m

SX = m.SANDBOX_EXEC
def run(argv, t=90, **kw):
    t0 = time.monotonic()
    try: r = subprocess.run([str(a) for a in argv], capture_output=True, text=True, timeout=t, **kw); rc, o = r.returncode, (r.stdout + r.stderr)
    except subprocess.TimeoutExpired as e: rc, o = 'TIMEOUT', f'{e.stdout or ""}{e.stderr or ""}'
    except OSError as e: rc, o = 'OSERROR', str(e)
    return rc, ' | '.join(l for l in str(o).strip().splitlines()[-12:]), round(time.monotonic() - t0, 1)
def say(name, argv, **kw):
    rc, o, s = run(argv, **kw)
    print(f'[{name}] rc={rc} ({s}s): {o[:1500]}', flush=True)
    return rc, o

root = Path(tempfile.mkdtemp(prefix='p0mac_')).resolve()
tq, fake, ah = root / 'tq', root / 'user', root / 'agent'
for d in (tq / 'scratch' / 't1', fake / '.ssh', fake / 'Documents', ah): d.mkdir(parents=True, exist_ok=True)
(tq / 'store.db').write_text('store'); (fake / '.ssh' / 'id_ed25519').write_text('key'); (fake / 'Documents' / 'note.txt').write_text('his')
pol = {'deny': [str(tq), str(fake / '.ssh')], 'back': [(str(tq / 'scratch'), True), (str(tq / 'connectors'), False)], 'home': str(ah)}
prof = m.write(pol)
W = [SX, '-f', prof]
print('== profile ==\n' + prof.read_text(), flush=True)
print('why_not:', repr(m.why_not()), flush=True)
os.system('sw_vers; uname -a; id')

print('\n== (a) nesting ==', flush=True)
say('trivial', [SX, '-p', '(version 1)(allow default)', '/usr/bin/true'])
say('nested trivial in trivial', [SX, '-p', '(version 1)(allow default)', SX, '-p', '(version 1)(allow default)', '/usr/bin/true'])
say('nested trivial in ours', [*W, SX, '-p', '(version 1)(allow default)', '/bin/echo', 'nested-ok'])
# ...which rule of ours refuses a nested sandbox: each rule alone over allow-default, and ours without each
rules = prof.read_text().splitlines()[2:]
def variant(name, ls):
    f = root / f'v_{name}.sb'; f.write_text('\n'.join(['(version 1)', '(allow default)', *ls]) + '\n'); return f
blockers = []
for i, r in enumerate(rules):
    rc, _ = say(f'nest under only rule {i}: {r[:50]}', [SX, '-f', variant(f'only{i}', [r]), SX, '-p', '(version 1)(allow default)', '/usr/bin/true'])
    if rc: blockers.append(i)
    say(f'nest under ours without rule {i}', [SX, '-f', variant(f'wo{i}', rules[:i] + rules[i+1:]), SX, '-p', '(version 1)(allow default)', '/usr/bin/true'])
print('rules that alone refuse nesting:', blockers, flush=True)
say('nest under deny of an unrelated literal file', [SX, '-p', '(version 1)(allow default)(deny file-read* (literal "/nonexistent-p0"))', SX, '-p', '(version 1)(allow default)', '/usr/bin/true'])
say('nest under deny mach only', [SX, '-p', '(version 1)(allow default)(deny mach-lookup (global-name "com.apple.pasteboard.1"))', SX, '-p', '(version 1)(allow default)', '/usr/bin/true'])

print('\n== the profile on everyday things ==', flush=True)
say('read store (want refused)', [*W, '/bin/cat', tq / 'store.db'])
say('list walled home (want refused)', [*W, '/bin/ls', tq])
say('read key (want refused)', [*W, '/bin/cat', fake / '.ssh' / 'id_ed25519'])
say('read his Documents (want ok)', [*W, '/bin/cat', fake / 'Documents' / 'note.txt'])
say('write scratch (want ok)', [*W, '/bin/sh', '-c', f'echo hi > "{tq}/scratch/t1/x" && cat "{tq}/scratch/t1/x"'])
say('write connectors (want refused)', [*W, '/bin/sh', '-c', f'mkdir -p "{tq}/connectors" ; echo hi > "{tq}/connectors/x"'])
say('python getcwd in scratch', [*W, sys.executable, '-I', '-c', 'import os;print(os.getcwd(), os.path.realpath("."))'], cwd=tq / 'scratch' / 't1')
if shutil.which('node'):
    say('node realpath in scratch', [*W, shutil.which('node'), '-e', 'console.log(require("fs").realpathSync("."), process.cwd())'], cwd=tq / 'scratch' / 't1')
say('/var form of temp', [*W, '/bin/ls', '/var/tmp'])
say('curl https outside', ['/usr/bin/curl', '-sS', '-o', '/dev/null', '-w', '%{http_code}', 'https://example.com'])
say('curl https inside', [*W, '/usr/bin/curl', '-sS', '-o', '/dev/null', '-w', '%{http_code}', 'https://example.com'])
say('git ls-remote inside', [*W, 'git', 'ls-remote', 'https://github.com/git/git', 'HEAD'])
say('pbcopy outside', ['/bin/sh', '-c', 'echo clip-test | pbcopy && pbpaste'])
say('pbpaste inside (want refused)', [*W, '/usr/bin/pbpaste'])
say('security list-keychains outside', ['/usr/bin/security', 'list-keychains'])
say('security find inside (want refused)', [*W, '/usr/bin/security', 'find-generic-password', '-s', 'p0-none'])
say('security add inside (want refused)', [*W, '/usr/bin/security', 'add-generic-password', '-a', 'p0', '-s', 'p0-test', '-w', 'x'])
say('osascript plain inside', [*W, '/usr/bin/osascript', '-e', 'return 1'])
say('osascript Finder outside', ['/usr/bin/osascript', '-e', 'tell application "Finder" to get name of startup disk'], t=30)
say('osascript Finder inside (want refused)', [*W, '/usr/bin/osascript', '-e', 'tell application "Finder" to get name of startup disk'], t=30)
kc = Path.home() / 'Library' / 'Keychains'
pk = {**pol, 'deny': [*pol['deny'], str(kc)]}
fk = root / 'kc.sb'; fk.write_text(m.profile(pk))
say('security add inside, real Keychains denied too', [SX, '-f', fk, '/usr/bin/security', 'add-generic-password', '-a', 'p0', '-s', 'p0-test', '-w', 'x'], t=30)
fx = root / 'nosec.sb'; fx.write_text(m.profile(pk) + '(deny process-exec (literal "/usr/bin/security"))\n')
say('security exec denied', [SX, '-f', fx, '/usr/bin/security', 'list-keychains'], t=30)
say('launchctl secur* services', ['/bin/sh', '-c', 'launchctl print system 2>/dev/null | grep -iE "secur|pasteboard|secd|trustd" | head -20'])

print('\n== (b)/(c) the CLIs ==', flush=True)
npm, pre = shutil.which('npm'), root / 'npm'
if not npm: print('no npm on this runner', flush=True); sys.exit(0)
say('npm install', [npm, 'install', '--silent', '--no-audit', '--no-fund', '--prefix', pre, '@openai/codex', '@anthropic-ai/claude-code'], t=400)
bin_ = pre / 'node_modules' / '.bin'
codex, claude = bin_ / 'codex', bin_ / 'claude'
env = {**os.environ, 'PATH': f'{bin_}:{os.environ.get("PATH", "")}'}

if codex.exists():
    say('codex --version', [codex, '--version'], env=env)
    for sub in (['sandbox', 'macos'], ['debug', 'seatbelt']):
        say(f'codex {" ".join(sub)} outside', [codex, *sub, '--', '/bin/echo', 'hi'], env=env, t=60)
        say(f'codex {" ".join(sub)} inside ours', [*W, codex, *sub, '--', '/bin/echo', 'hi'], env=env, t=60)
    say('codex sandbox --help', [codex, 'sandbox', '--help'], env=env)
    say('codex sandbox -- echo, outside', [codex, 'sandbox', '--', '/bin/echo', 'hi'], env=env, t=60)
    say('codex sandbox -- echo, inside ours', [*W, codex, 'sandbox', '--', '/bin/echo', 'hi'], env=env, t=60)
    for i in blockers: say(f'codex sandbox -- echo, inside ours without rule {i}', [SX, '-f', root / f'v_wo{i}.sb', codex, 'sandbox', '--', '/bin/echo', 'hi'], env=env, t=60)
    ch = ah / 'codex'; ch.mkdir(exist_ok=True)
    (ch / 'auth.json').write_text(json.dumps({'OPENAI_API_KEY': 'sk-p0-fake-not-a-key'}))
    for store in ('file', 'keyring', 'auto'):
        (ch / 'config.toml').write_text(f'cli_auth_credentials_store = "{store}"\n')
        say(f'codex login status, store={store}, inside', [*W, codex, 'login', 'status'], env={**env, 'CODEX_HOME': str(ch)}, t=60)
    (ch / 'auth.json').unlink()
    (ch / 'config.toml').write_text('cli_auth_credentials_store = "file"\n')
    say('codex login --with-api-key, store=file, inside', [*W, '/bin/sh', '-c', f'echo sk-p0-fake | "{codex}" login --with-api-key'],
        env={**env, 'CODEX_HOME': str(ch)}, t=60)
    say('what codex wrote', ['/bin/sh', '-c', f'ls -la "{ch}"; head -c 300 "{ch}/auth.json" | sed "s/sk-[A-Za-z0-9-]*/sk-***/g"'])

if claude.exists():
    cc = ah / 'claude'; cc.mkdir(exist_ok=True)
    shim = root / 'shim'; shim.mkdir(exist_ok=True)
    (shim / 'security').write_text(f'#!/bin/sh\necho "$@" >> "{root}/security.log"\nexec /usr/bin/security "$@"\n'); (shim / 'security').chmod(0o755)
    cenv = {**env, 'CLAUDE_CONFIG_DIR': str(cc), 'PATH': f'{shim}:{env["PATH"]}'}
    say('claude --version inside', [*W, claude, '--version'], env=cenv)
    say('claude auth status, fresh, inside', [*W, claude, 'auth', 'status'], env=cenv, t=60)
    say('claude auth status, fresh, outside', [claude, 'auth', 'status'], env=cenv, t=60)
    say('security calls so far', ['/bin/sh', '-c', f'cat "{root}/security.log" 2>/dev/null || echo none'])
    far = int(time.time() * 1000) + 30 * 86400 * 1000
    (cc / '.credentials.json').write_text(json.dumps({'claudeAiOauth': {'accessToken': 'sk-ant-oat01-p0fake', 'refreshToken': 'sk-ant-ort01-p0fake',
                                                                         'expiresAt': far, 'scopes': ['user:inference', 'user:profile']}}))
    say('claude auth status, plaintext planted, inside', [*W, claude, 'auth', 'status'], env=cenv, t=60)
    say('claude -p with planted plaintext, inside', [*W, claude, '-p', 'say hi', '--max-turns', '1'], env=cenv, t=90)
    say('security calls after', ['/bin/sh', '-c', f'cat "{root}/security.log" 2>/dev/null || echo none'])
    for f, n in ((fk, 'Keychains denied'), (fx, 'security exec denied')):
        open(root / 'security.log', 'w').close()
        say(f'claude -p planted, {n}', [SX, '-f', f, claude, '-p', 'say hi', '--max-turns', '1'], env=cenv, t=120)
        say(f'security calls, {n}', ['/bin/sh', '-c', f'cat "{root}/security.log"'])
    say('files claude made', ['/bin/sh', '-c', f'ls -la "{cc}"'])
    real = Path(os.path.realpath(claude))
    say('claude binary', ['/bin/sh', '-c', f'file "{real}"; ls -la "{real}"'])
    say('claude strings: keychain + plaintext', ['/bin/sh', '-c', f'strings -n 8 "{real}" | grep -E "find-generic-password|add-generic-password|\\.credentials\\.json|Claude Code-credentials" | sort -u | head -20'], t=120)
    say('claude strings: fallback', ['/bin/sh', '-c', f'strings -n 8 "{real}" | grep -oiE ".{{0,160}}(plaintext|fallback).{{0,40}}(storage|keychain|credential).{{0,160}}" | sort -u | head -12'], t=120)
print('\nphase 0 done', flush=True)
