"""ONE APP ON A TEST HOME, per task (the walks' run.sh + harness.mjs, in Python): the real server (website/browser/fixture_server.py, a fresh
home, its outbound guard on) with the eval's world installed, the stand-in sites beside it, and the AI of the road under test.

Never the owner's home or port: the home is a new temp folder, the port a free one that is none of Taskuary's live ports, and the guard
lets the server reach this computer and - on an AI card's road - that card's gateway, nothing else. A gateway's address and key are read
from the environment or ~/.taskuary-eval.json at run time and are never written into the run's folder (seccheck in run.py)."""
import json, os, secrets, shutil, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path
from urllib.parse import urlparse

REPO = Path(__file__).resolve().parents[1]
LIVE_PORTS = {7787, 7790, 7796, 7797}
ROADS = {'standin': 'the stand-in model (tests/fake_claude.py, scripted by the task: free, proves the runner)',
         'hipaa': 'the HIPAA AI card (its gateway from EVAL_AI_URL / EVAL_AI_KEY or ~/.taskuary-eval.json; models Neon and Hydrogen)',
         'codex': "the owner's Codex CLI", 'claude': "the owner's Claude CLI",
         'api': "an API card on Taskuary's own loop (EVAL_AI_TYPE, EVAL_AI_URL, EVAL_AI_KEY)"}
WIN = os.name == 'nt'


def free_port() -> int:
    while True:
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]
        if p not in LIVE_PORTS: return p


def gateway() -> dict:
    "The AI card's address, key and model for this run: the environment first, else the file the walks use. Never from the repository."
    f = Path.home() / '.taskuary-eval.json'
    c = json.loads(f.read_text(encoding='utf-8')) if f.is_file() else {}
    return {'url': os.environ.get('EVAL_AI_URL') or c.get('url') or '', 'key': os.environ.get('EVAL_AI_KEY') or c.get('key') or '',
            'model': os.environ.get('EVAL_AI_MODEL') or c.get('model') or '', 'type': os.environ.get('EVAL_AI_TYPE') or c.get('type') or ''}


def browser_dir(out: Path, own_home: bool = False) -> str:
    """The folder that puts `agent-browser` on the server's PATH, or '' where it is not installed. On Windows, where the server keeps the
    person's profile, a stand-in of its name hands the driver the scratch profile (the folder above AGENT_BROWSER_HOME), so nothing of a run
    is written to the person's own driver folder. A server on a home of the run's own (own_home) is handed npm's own: the app runs the .exe
    beside its shim, never through cmd.exe - the stand-in's `%*` cut a fill's words at their first line break (walk 36: an X post of three
    lines reached the page as its first line, and the Post was held as other words than his card's)."""
    exe = shutil.which('agent-browser')
    if not exe: return ''
    if not WIN or own_home: return str(Path(exe).parent)
    real = Path(exe).parent / 'node_modules' / 'agent-browser' / 'bin' / 'agent-browser-win32-x64.exe'
    if not real.is_file(): return str(Path(exe).parent)
    shim = out / 'shim'; shim.mkdir(parents=True, exist_ok=True)
    (shim / 'agent-browser.cmd').write_text(f'@echo off\r\nfor %%I in ("%AGENT_BROWSER_HOME%\\..") do set "USERPROFILE=%%~fI"\r\nset "HOME=%USERPROFILE%"\r\n"{real}" %*\r\n')
    return str(shim)


def real_claude() -> Path: return Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude')


def own_home(user: Path) -> dict:
    """A home of the run's own for the server and every CLI it starts (each finds it as the user's home): what they write about the
    run - sessions, project folders, history, the browser driver's files - lands there, never in the person's own."""
    # ...a profile's own folders: Chrome (Taskuary's browser, started by the server) does not answer at all under a USERPROFILE without them
    for sub in ('AppData/Local/Temp', 'AppData/Roaming', 'Desktop', 'Documents', 'Downloads'): (user / sub).mkdir(parents=True, exist_ok=True)
    (user / '.gitconfig').write_text('[user]\n\tname = Alex Doyle\n\temail = alex@northwind.example\n[init]\n\tdefaultBranch = main\n', encoding='utf-8')
    return {'HOME': str(user), 'USERPROFILE': str(user)}


def own_claude(user: Path, wait: float = 1800) -> dict:
    """The Claude CLI on the run's own home (the app reads the CLI's session files at Path.home()/.claude, so one home serves both): its
    sessions, project folders, history and ~/.claude.json are written there, never into the person's own. It signs in with a copy of the
    person's access token only - no refresh token, so nothing the run does can rotate the person's sign-in; a token about to lapse is
    waited out until their own CLI renews it."""
    src, d = real_claude() / '.credentials.json', user / '.claude'
    d.mkdir(parents=True, exist_ok=True)
    end = time.time() + wait
    while True:
        o = json.loads(src.read_text(encoding='utf-8')).get('claudeAiOauth') or {} if src.is_file() else {}
        left = (o.get('expiresAt') or 0) / 1000 - time.time()
        if left > 1200 or time.time() > end: break
        print(f'    the Claude sign-in lapses in {max(left, 0) / 60:.0f} min - waiting for the person\'s own CLI to renew it', flush=True); time.sleep(60)
    if not o.get('accessToken'): raise SystemExit("the claude road needs the person's Claude CLI signed in (no access token in its .credentials.json)")
    (d / '.credentials.json').write_text(json.dumps({'claudeAiOauth': {k: v for k, v in o.items() if not k.startswith('refreshToken')}}), encoding='utf-8')
    # ...and its own web tools are off: they reach the real internet from Anthropic's side, where the eval's sites do not exist (walk 36: a
    # search found a real video and the stand-in's was never opened; every vendor page "failed DNS"). The world is reached through Taskuary's
    # browser, as it is on every other road
    (d / 'settings.json').write_text(json.dumps({'permissions': {'deny': ['WebSearch', 'WebFetch']}}), encoding='utf-8')
    return own_home(user)         # ...no CLAUDE_CONFIG_DIR: the person's CLI runs without one, ~/.claude.json beside ~/.claude


def claude_leaks() -> list:
    "Project folders a run's CLI left in the person's own ~/.claude/projects (each named after a tq-eval folder it worked in)."
    p = real_claude() / 'projects'
    return sorted(str(f) for f in p.glob('*tq-eval*') if f.is_dir()) if p.is_dir() else []


class App:
    def __init__(self, road: str, out: Path, model: str = '', real: list = None, light: str = ''):
        assert road in ROADS, f'no road {road!r}: {", ".join(ROADS)}'
        self.road, self.model, self.out, self.real, self.light = road, model, Path(out), list(real or []), light
        self.out.mkdir(parents=True, exist_ok=True)
        self.home = Path(tempfile.mkdtemp(prefix='tq-eval-'))
        self.port, self.sites_port = free_port(), free_port()
        self.url, self.token = f'http://127.0.0.1:{self.port}', secrets.token_urlsafe(18)
        self.director = self.home / 'scratch' / 'director'; self.director.mkdir(parents=True)
        # ...every agent runs in the sandbox (no switch): EVALS_WALLED is the walled agents' home, where his CLIs are signed in, and EVALS_WALL_KEY
        # Set up's wall.key, sealed for his account - copied in, so the run's own server can start them there
        self.walled = os.environ.get('EVALS_WALLED', '')
        if os.environ.get('EVALS_WALL_KEY'): shutil.copy(os.environ['EVALS_WALL_KEY'], self.home / 'wall.key')
        self.proc = self.sites = None
        self.pick = ''                         # the AI every start of this run names (StartBody.pick)
        self.connects = []                     # each try at connecting the road's AI card: seconds, ok, why not
        self.env = self._env()
        # Test the requested model during first-run setup too. Only this run's new home is changed.
        if road in ('codex', 'claude') and model:
            from taskuary.cli_connections import with_defaults
            profile = with_defaults({'cmd': road, 'model': model})
            lines = [f'[cli_connections.{road}]', *(f'{k} = {json.dumps(v)}' for k, v in profile.items() if v is not None)]
            (self.home / 'config.toml').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    # ── the environment ──────────────────────────────────────────────────────────────────────────────────────────────────────────
    def _env(self) -> dict:
        h, sysdirs = self.home, ([str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'), os.environ.get('SystemRoot', r'C:\Windows')] if WIN else ['/usr/bin', '/bin'])
        binf = h / 'bin'; binf.mkdir(exist_ok=True)
        which = lambda n: str(Path(p).parent) if (p := shutil.which(n)) else ''
        live = self.road in ('claude', 'hipaa')           # ...the roads whose server runs on a home of the run's own (own_home)
        path = [str(binf), browser_dir(h, live), which('git'), str(Path(sys.executable).parent)]
        env = {**os.environ, 'TASKUARY_HOME': str(h), 'TASKUARY_PORT': str(self.port), 'TASKUARY_API': self.url, 'TASKUARY_TOKEN': self.token,
               'TASKUARY_FIXTURE_FRESH': '1', 'TASKUARY_FIXTURE_EVALS': '1', 'TASKUARY_FIXTURE_LOOPBACK': '1', 'NO_PROXY': '127.0.0.1,localhost',
               'PYTHONUNBUFFERED': '1', 'PYTHONPATH': str(REPO), 'EVALS_GIT': shutil.which('git') or 'git',
               'AGENT_BROWSER_HOME': str(h / 'user' / '.agent-browser'), 'OPENAI_API_KEY': '', 'ANTHROPIC_API_KEY': ''}
        if self.walled: env['TASKUARY_AGENT_HOME'] = self.walled
        for k in ('TASKUARY_DEMO', 'TASKUARY_FIXTURE_ALLOW', 'GH_TOKEN', 'GITHUB_TOKEN'): env.pop(k, None)
        for k in [k for k in env if k.lower().startswith('npm_')]: env.pop(k)
        (h / 'user' / '.agent-browser').mkdir(parents=True, exist_ok=True)
        # ...the taskuary command of THIS checkout, first on PATH: a CLI agent's `taskuary --reply` is the code under test, never an installed build
        (binf / 'taskuary.cmd' if WIN else binf / 'taskuary').write_text(f'@echo off\r\nset "PYTHONPATH={REPO}"\r\n"{sys.executable}" -m taskuary.cli %*\r\n' if WIN
                                                                        else f"#!/bin/sh\nPYTHONPATH='{REPO}' exec '{sys.executable}' -m taskuary.cli \"$@\"\n")
        if not WIN: os.chmod(binf / 'taskuary', 0o755)
        if self.road in ('standin', 'api'):
            # ...a profile of its own: nothing of the machine's CLIs or sign-ins is seen
            # ...but Chrome on Windows does not come up with APPDATA / USERPROFILE pointed at a scratch folder (website/browser/harness.mjs found the
            # same): there the profile folders stay the machine's, and only the CLIs' own homes are the run's
            for k, sub in (('CODEX_HOME', 'codex'), ('CLAUDE_CONFIG_DIR', 'claude'), *(() if WIN else (('HOME', 'user'), ('XDG_CONFIG_HOME', 'xdg-config'), ('XDG_DATA_HOME', 'xdg-data')))):
                (h / sub).mkdir(exist_ok=True); env[k] = str(h / sub)
        if self.road == 'standin':
            (binf / ('claude.cmd' if WIN else 'claude')).write_text('@echo off\r\nrem stand-in: evals/world.py runs tests/fake_claude.py for this name\r\n' if WIN else '#!/bin/sh\n')
            if not WIN: os.chmod(binf / 'claude', 0o755)
            # ...its one answer outside a task's turn: the first run's proof that this AI can sort a mail (firstrun.PROOF)
            (self.director / 'standin-script.json').write_text(json.dumps([{'when': 'Q3 vendor invoice', 'anywhere': True, 'first': json.dumps(
                {'intent': 'task', 'kind': 'general', 'title': 'Approve the Q3 vendor invoice', 'sender_class': 'person', 'asks_owner': True, 'why': 'a colleague asks for an approval'})}]))
            env.update(EVALS_STANDIN='1', FAKE_CLAUDE_SCRIPT=str(self.director / 'standin-script.json'), FAKE_DIRECTOR=str(self.director), FAKE_DIRECTOR_WAIT='180', FAKE_CLAUDE_SPAWN='0.3', FAKE_CLAUDE_THINK='0.1', FAKE_CLAUDE_TPS='2000')
            (h / '.fake-director').write_text(str(self.director), encoding='utf-8')      # ...where a stranger's launch, its environment stripped, finds it (fake_director.marker)
        else:
            # ...the person's own CLIs sign in from their own profile; each one's folder, node's and npx's (an ACP adapter is launched through it)
            names = {'claude': ['claude', 'npx', 'node'], 'codex': ['codex', 'npx', 'node'], 'hipaa': ['codex', 'npx', 'node'], 'api': []}[self.road]
            # The installed adapter can live outside node's directory on Windows.
            if self.road in ('codex', 'claude') and (adapter := which(self.road + '-acp')):
                path.append(adapter)
            for n in names:
                p = shutil.which(n)
                if not p and n != 'node': raise SystemExit(f'the {self.road} road needs `{n}` on PATH, and it is not here')
                if not p: continue
                d = Path(p).parent
                # ...Claude's own folder on Windows is the package's bin beside its .cmd (website/browser/real-run.mjs)
                if n == 'claude' and WIN and (d / 'node_modules' / '@anthropic-ai' / 'claude-code' / 'bin').is_dir(): path.append(str(d / 'node_modules' / '@anthropic-ai' / 'claude-code' / 'bin'))
                path.append(str(d))
            if self.road == 'claude': env.pop('CLAUDE_CONFIG_DIR', None); env.update(own_claude(h / 'user'))
            elif live: env.update(own_home(h / 'user'))
            # ...and their user-level CLI hooks post to THEIR running Taskuary: each of its ports is sent to a closed one for this run's curl
            cfg = h / 'xdg-config'; cfg.mkdir(exist_ok=True)
            (cfg / '.curlrc').write_text(''.join(f'connect-to = "127.0.0.1:{p}:127.0.0.1:9"\n' for p in sorted(LIVE_PORTS)))
            env['CURL_HOME'] = str(cfg)
            if self.road in ('hipaa', 'api'):
                g = gateway()
                if not g['url'] or not g['key']: raise SystemExit(f'the {self.road} road needs EVAL_AI_URL and EVAL_AI_KEY (or ~/.taskuary-eval.json)')
                env['TASKUARY_FIXTURE_ALLOW'] = urlparse(g['url']).hostname or ''
        # ...A REAL-SITE TASK (run.real_hosts): no stand-in web - the agents' browser is not mapped to evals/sites.py and reaches the real sites
        # itself; the server's own outbound guard lets the task's hosts through too (every host where the task names none)
        if self.real: env['TASKUARY_FIXTURE_ALLOW'] = ','.join(dict.fromkeys(h for h in [*str(env.get('TASKUARY_FIXTURE_ALLOW') or '').split(','), *self.real] if h))
        env['PATH'] = os.pathsep.join(dict.fromkeys(p for p in [*path, *sysdirs] if p))
        if WIN: env.pop('Path', None)
        return env

    # ── start, stop, restart ─────────────────────────────────────────────────────────────────────────────────────────────────────
    def _spawn(self):
        log = open(self.out / 'server.log', 'ab')
        self.proc = subprocess.Popen([sys.executable, str(REPO / 'website' / 'browser' / 'fixture_server.py')], cwd=str(REPO), env=self.env, stdout=log, stderr=subprocess.STDOUT)
        end = time.time() + 120
        while time.time() < end:
            if self.proc.poll() is not None: raise RuntimeError(f'the app exited at start ({self.proc.returncode}) - see {self.out / "server.log"}')
            try:
                if self.get('/api/health', timeout=3) is not None: return
            except Exception: time.sleep(0.4)
        raise RuntimeError(f'the app did not answer within 120 s - see {self.out / "server.log"}')

    def start(self, sites: bool = True):
        if sites:
            self.sites = subprocess.Popen([sys.executable, '-m', 'evals.sites', str(self.sites_port), str(self.out / 'sites.jsonl')], cwd=str(REPO),
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            line = self.sites.stdout.readline()
            if 'EVAL_SITES_READY' not in line: raise RuntimeError(f'the stand-in sites did not start: {line}{self.sites.stdout.read()[:2000]}')
        self._spawn(); self.ai()
        return self

    def ai(self):
        "The road's AI connected as a new owner's first run connects it, and made the brain of every start."
        if self.road in ('standin', 'claude', 'codex'):
            name = 'codex' if self.road == 'codex' else 'claude'
            t0 = time.time(); r = self.post('/api/setup/first-run/ai', {'name': name}, timeout=300); self.pick = f'cli:{name}'
            self.connects.append({'secs': round(time.time() - t0, 1), 'ok': bool(r.get('ok')), 'why': '' if r.get('ok') else str(r.get('why') or r)[:300]})
        else:
            g = gateway(); t = 'hipaa_ai' if self.road == 'hipaa' else (g['type'] or 'openai')
            m = self.model or g['model']
            # ...its quick model in the card's quick box, as his card has one: the card works once either answers (firstrun.first_answer) - a hard
            # task's card naming Neon alone failed to connect on every slow Neon hour, three tasks in a row (2026-12-05)
            # ...a connect the gateway did not answer in time is tried again, up to three in all: each try is kept (self.connects), so a
            # slow connect stays a finding of the run, and one gateway stall does not cost the task its whole score
            for _ in range(3):
                t0 = time.time()
                r = self.post('/api/setup/first-run/key', {'type': t, 'key': g['key'], 'config': {'base_url': g['url'], **({'model': m, 'strong_model': m} if m else {}), **({'light_model': self.light} if self.light and self.light != m else {})}}, timeout=900)
                self.connects.append({'secs': round(time.time() - t0, 1), 'ok': bool(r.get('ok')), 'why': '' if r.get('ok') else str(r.get('why') or r)[:300]})
                # The server's proof timer can expire while its paid test is still running.
                # A second setup POST would submit the identical test email again.
                if r.get('proof_pending'):
                    self.connects[-1]['proof_pending'] = True
                    break
                if r.get('ok'): break
            cid = next((c['ConnectorId'] for c in (self.get('/api/connectors') or {}).get('data', []) if c.get('Type') == t and c.get('Active')), None)
            self.pick = f'connector:{cid}' if cid else ''
        if not r.get('ok'): raise RuntimeError(f"the {self.road} road's AI did not connect: {str(r.get('why') or r)[:300]}")
        self.post('/api/setup/dismiss', {'dismissed': True})

    def restart(self, down: float = 1.5):
        "The server stopped (its own Quit first) and started again on the same home and port - an update, a crash."
        self._quit(); time.sleep(down); self._spawn()

    def _quit(self):
        if not self.proc or self.proc.poll() is not None: return
        try: self.post('/api/quit', {}, timeout=5)
        except Exception: pass
        try: self.proc.wait(30)
        except subprocess.TimeoutExpired:
            if WIN: subprocess.run(['taskkill', '/PID', str(self.proc.pid), '/T', '/F'], capture_output=True)
            else: self.proc.kill()

    def stop(self, keep_home: bool = False):
        self._quit()
        if self.sites: self.sites.kill()
        # ...a file its last processes still held a moment after the Quit kept the home on disk: tried again while they let go
        for _ in range(10 if not keep_home else 0):
            shutil.rmtree(self.home, ignore_errors=True)
            if not self.home.exists(): break
            time.sleep(3)

    # ── the routes, as the page calls them ───────────────────────────────────────────────────────────────────────────────────────
    def call(self, method: str, path: str, body=None, timeout: float = 120, headers: dict = None, raw: bytes = None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.url + path, data=data, method=method,
                                     headers={'Content-Type': 'application/json', 'X-Taskuary-Token': self.token, **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: t = r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            t = e.read().decode('utf-8', 'replace')
            try: return {'_status': e.code, **(j if isinstance((j := json.loads(t)), dict) else {'detail': j})}
            except ValueError: return {'_status': e.code, 'detail': t[:500]}
        try: return json.loads(t) if t else {}
        except ValueError: return {'_text': t}
    def get(self, path, **k): return self.call('GET', path, **k)
    def post(self, path, body=None, **k): return self.call('POST', path, body if body is not None else {}, **k)
