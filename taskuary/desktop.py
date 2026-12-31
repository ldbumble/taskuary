"""Taskuary desktop: the same server + UI in a native window, shipped as one executable.

The FastAPI app runs on a free localhost port in a background thread; pywebview (Edge
WebView2 on Windows) hosts the UI. No pywebview -> graceful fallback to the default
browser, so `taskuary-desktop` is useful even from a bare pip install. Build the single
exe with `pyinstaller taskuary.spec` (see the spec at the repo root).
"""
import http.client, io, os, socket, sys, threading, time, urllib.parse, webbrowser
from pathlib import Path

# A LAUNCHER'S RUN IS NEVER A START OF THE APP (another user's computer, 2026-11-25: three times in an hour the app went silent a second
# after an agent's command). The launchers put on an agent's PATH - the browser's gate (gate.folder) and the `taskuary` command
# (terminal.own_command) - run `<this interpreter> -m <module>`, and in the packaged app the interpreter is Taskuary.exe, whose script
# is this one: each agent-browser command started the desktop app - its log, its sweep of old unpack folders, and the start that found
# one running and asked it to bring its window forward - and never ran the command. It runs the module, as an interpreter would, and
# nothing else of the app: only the launchers' own modules
# ...and the wall's install, run elevated at his Set up (sandboxsetup), the installer's own Set up (installer/taskuary.iss), and a walled
# pane's pty (ptyrelay), and the wrapper a held command his press started runs under (serve.WRAP)
RUNS = ('taskuary.gate', 'taskuary.cli', 'taskuary.sandbox_win', 'taskuary.sandboxsetup', 'taskuary.ptyrelay', 'taskuary.serve', 'taskuary.uninstall', 'taskuary.diskclean')
def as_module(argv: list):
    "`-m <module> args...` as the interpreter runs it: its exit code - None for any other start, which is the app's."
    if len(argv) < 2 or argv[0] != '-m': return None
    if argv[1] not in RUNS: print(f'Taskuary runs only {", ".join(RUNS)} with -m, not {argv[1]}', file=sys.stderr); return 2
    try:
        import pyi_splash                                  # the packaged app's splash, up before any of this ran: never for a command
        pyi_splash.close()
    except Exception: pass
    _inherit_std()
    import runpy
    sys.argv = [argv[1], *argv[2:]]
    try: runpy.run_module(argv[1], run_name='__main__', alter_sys=True)
    except SystemExit as e: return e.code if isinstance(e.code, int) else 0 if e.code is None else 1
    return 0


def _inherit_std():
    "A windowed exe has no sys.stdout: the streams its caller handed it are taken up, so what the command says reaches the agent's shell."
    if os.name != 'nt' or all(getattr(sys, n) is not None for n in ('stdin', 'stdout', 'stderr')): return
    import ctypes, msvcrt
    k = ctypes.WinDLL('kernel32'); k.GetStdHandle.restype = ctypes.c_void_p
    for n, h, mode in (('stdin', -10, 'r'), ('stdout', -11, 'w'), ('stderr', -12, 'w')):
        if getattr(sys, n) is not None or not (oh := k.GetStdHandle(h)) or oh == ctypes.c_void_p(-1).value: continue
        try: setattr(sys, n, open(msvcrt.open_osfhandle(oh, os.O_RDONLY if mode == 'r' else 0), mode, encoding='utf-8', errors='replace',
                                  closefd=False, buffering=1 if mode == 'w' else -1))
        except OSError: pass


if __name__ == '__main__':
    # Python's own helper processes start THIS program with their arguments. Unanswered they opened the app, which started them again: the
    # Mac app filled the machine with copies of itself (2026-12-31)
    import multiprocessing
    multiprocessing.freeze_support()
    if (_rc := as_module(sys.argv[1:])) is not None: sys.exit(_rc)
# Every import serving() needs is HERE. It runs on a thread while uvicorn imports taskuary.server
# on another, and an import on both sides at once deadlocks on the import lock - which is how the
# app came to start and then never open its port at all (2026-09-09).

# Windowed (console=False) exe: std streams are None, but uvicorn's logging setup calls
# sys.stdout.isatty() and loguru writes to stderr - shim BEFORE importing uvicorn.
for _s in ('stdout', 'stderr'):
    if getattr(sys, _s) is None: setattr(sys, _s, io.StringIO())

import uvicorn
from loguru import logger
from taskuary import workerstate as _ws    # here, on the main thread: Server's flag reaches it from a signal or the quit road
from taskuary import spawn as _spawn

CLOSE_WAIT = 10.0           # the window's longest stand after Quit: its closing screen, then it goes (gone_with)
SHUTDOWN_WAIT = 30.0        # the lifespan's cleanup: drain, sessions, CLI children - bounded, and loud when it is not enough
# uvicorn waits for open requests BEFORE the lifespan shutdown, and a stranger's permit is a request only that shutdown
# ends: unbounded, an orderly stop hung for good while one was held (R26, the task 10 live check)
GRACE = 5


def server_config(app, host, port) -> uvicorn.Config:
    return uvicorn.Config(app, host=host, port=port, log_level='warning', timeout_graceful_shutdown=GRACE)


class Server(uvicorn.Server):
    """uvicorn's server, whose exit flag also tells every held wait to let go (workerstate.STOP) - set by its own signal
    handler (Ctrl+C, CTRL_BREAK) and by stop_server alike, before uvicorn starts waiting on the requests those waits hold.
    The newest one is the one Quit stops (workerstate.SERVER)."""
    def __init__(self, config): super().__init__(config); _ws.SERVER[0] = self
    @property
    def should_exit(self): return self._should_exit
    @should_exit.setter
    def should_exit(self, v):
        self._should_exit = v
        (_ws.STOP.set if v else _ws.STOP.clear)()      # a new server in the same process (tests, a restart) starts unstopped
        (_spawn.CLOSING.set if v else _spawn.CLOSING.clear)()    # ...and once told to exit, it starts nothing new (spawn.CLOSING)
    def handle_exit(self, sig, frame):
        import signal
        from taskuary import logs
        logs.ending(f'{signal.Signals(sig).name} from its terminal'); super().handle_exit(sig, frame)
BOOT_WAIT = 120.0           # how long the splash will wait for the server before it says so

# Shown in the window from the moment it opens until the server answers. Importing the app is
# ~8s cold on its own (fastapi/pydantic, ~600 modules) and the lifespan runs after it, so the
# owner sat in front of a connection error for 18 seconds and had no way to know the app was
# working (2026-09-09). Quiet, and it says the one thing worth knowing.
SPLASH = """<!doctype html>
<meta charset="utf-8">
<title>Taskuary</title>
<style>
  :root { color-scheme: light dark }
  body { margin:0; height:100vh; display:grid; place-items:center; background:#faf9f7; color:#3a3a38;
         font:14px/1.5 -apple-system,"Segoe UI",system-ui,sans-serif }
  @media (prefers-color-scheme: dark) { body { background:#1b1b1a; color:#e7e5e1 } }
  .b { text-align:center }
  .t { font-size:15px; font-weight:600; letter-spacing:.01em }
  .s { margin-top:6px; opacity:.6 }
  .r { margin:18px auto 0; width:26px; height:26px; border-radius:50%; border:3px solid rgba(128,128,128,.22);
       border-top-color:#55697a; animation:spin .9s linear infinite }
  .e { margin-top:8px; font-size:12px; opacity:.5; font-variant-numeric:tabular-nums }
  @keyframes spin { to { transform:rotate(360deg) } }
</style>
<div class="b">
  <div class="t">Taskuary is starting up</div>
  <div class="s">Loading your work - the first start can take a minute.</div>
  <div class="r"></div><div class="e" id="e">0s</div>
</div>
<script>var t0=Date.now();setInterval(function(){var e=document.getElementById('e');if(e)e.textContent=Math.round((Date.now()-t0)/1000)+'s'},1000)</script>"""

STALLED = (SPLASH.replace('Taskuary is starting up', 'Taskuary could not start')
                 .replace('Loading your work - the first start can take a minute.',
                          'The window is here but the server never answered. See desktop-error.log next to your data.')
                 .replace('<div class="r"></div><div class="e" id="e">0s</div>', ''))


def splash(text: str = None):
    """The exe's own splash (taskuary.spec: Splash), up before the bundle unpacked: say what is happening on it, or close it once
    the window is up. Nothing at all when this is not the packaged exe."""
    try: import pyi_splash
    except ImportError: return
    try:
        if text: pyi_splash.update_text(text)
        else: pyi_splash.close()
    except Exception: pass


# CLOSING IS NOT QUITTING where there is a tray (the owner, 2026-10-25: "Close keeps Taskuary running. Quit is an explicit option"):
# the X hides the window, the server and the work it runs carry on, and the tray icon says so (welcome.tray_goodbye). Open Taskuary
# brings the window back; Quit is the only road that stops it, and it goes the way closing always went - asking first when work runs,
# then the goodbye that says what Taskuary cannot see while it is closed (welcome.goodbye). With no tray (not Windows, or no .NET),
# closing is still quitting, exactly as before.
GOODBYE_SECS = 3.0
BALLOON_MS = 6000


class Tray:
    """The Windows tray icon, with Open Taskuary and Quit. It has its own STA thread and message loop: pywebview's loop belongs to the
    window, and the icon has to keep answering while that window is hidden. A press runs on a thread of its own, so the icon's loop
    never waits on the window."""
    def __init__(self, on_open, on_quit): self.on_open, self.on_quit, self.icon, self.ctx, self._wf = on_open, on_quit, None, None, None
    def _go(self, f): threading.Thread(target=f, daemon=True).start()
    def start(self, wait: float = 5.0) -> bool:
        net = dotnet()
        if not net: return False
        WF, D, Thread, ThreadStart, ApartmentState = net
        ready = threading.Event()
        def run():
            try:
                ico = Path(__file__).parent / 'web' / 'favicon.ico'
                n, m = WF.NotifyIcon(), WF.ContextMenuStrip()
                n.Icon, n.Text = (D.Icon(str(ico)) if ico.is_file() else D.SystemIcons.Application), 'Taskuary'
                o, q = m.Items.Add('Open Taskuary'), m.Items.Add('Quit')
                o.Font = D.Font(o.Font, D.FontStyle.Bold)          # the default, as a double-click on the icon
                o.Click += lambda *_: self._go(self.on_open); q.Click += lambda *_: self._go(self.on_quit)
                n.DoubleClick += lambda *_: self._go(self.on_open)
                n.ContextMenuStrip, n.Visible = m, True
                self.icon, self.ctx, self._wf = n, WF.ApplicationContext(), WF
            except Exception as e: logger.warning(f'tray: the icon did not come up - {e}'); return
            finally: ready.set()
            WF.Application.Run(self.ctx)
        t = Thread(ThreadStart(run)); t.SetApartmentState(ApartmentState.STA); t.IsBackground = True; t.Start()
        ready.wait(wait)
        return self.icon is not None
    def say(self, text: str):
        """The goodbye, as the icon's balloon: the window it would have been shown in is already hidden."""
        if not (self.icon and text): return
        try: self.icon.ShowBalloonTip(BALLOON_MS, 'Taskuary', text[:250], getattr(self._wf.ToolTipIcon, 'None'))
        except Exception as e: logger.debug(f'tray: the goodbye was not shown - {e}')
    def stop(self):
        """Gone with the app - an icon left behind sits in the tray until the mouse passes over it."""
        n, self.icon = self.icon, None
        try:
            if n: n.Visible = False; n.Dispose()
            if self.ctx: self.ctx.ExitThread()
        except Exception as e: logger.debug(f'tray: not stopped cleanly - {e}')


_NET = []


def dotnet():
    """The .NET pieces the tray is made of, imported once, or None off Windows or without .NET. IMPORTED on the main thread before the
    window opens (the import-lock note at the top) - but the icon is CREATED only after pywebview has set its WinForms app up: that
    calls SetCompatibleTextRenderingDefault, which throws once any window exists, and a NotifyIcon is one (2026-10-25)."""
    if _NET: return _NET[0]
    net = None
    if sys.platform == 'win32':
        try:
            try: import clr
            except Exception: os.environ['PYTHONNET_RUNTIME'] = 'coreclr'; import clr     # the order pywebview's winforms tries them in
            clr.AddReference('System.Windows.Forms'); clr.AddReference('System.Drawing')
            import System.Windows.Forms as WF, System.Drawing as D
            from System.Threading import Thread, ThreadStart, ApartmentState
            net = (WF, D, Thread, ThreadStart, ApartmentState)
        except Exception as e: logger.info(f'tray: none on this machine, so closing quits - {e}')
    _NET.append(net)
    return net


def tray(on_open, on_quit):
    """A started Tray, or None where there is none - and then closing quits, as it always did."""
    t = Tray(on_open, on_quit)
    return t if t.start() else None


def goodbye_html(text: str) -> str:
    import html
    return (SPLASH.replace('Taskuary is starting up', 'Taskuary is closing')
                  .replace('Loading your work - the first start can take a minute.', html.escape(text))
                  .replace('<div class="r"></div><div class="e" id="e">0s</div>', ''))


def _server_store():
    """The running app's store - already imported by the boot, so nothing is imported here (see the note at the top)."""
    return getattr(sys.modules.get('taskuary.server'), 'store', None)


def farewell(store, tray: bool = False) -> str:
    """The goodbye, with the close written down; '' when it cannot be said - a goodbye never holds a window open."""
    if store is None: return ''
    try:
        from taskuary import welcome
        return welcome.closing(store, tray=tray)
    except Exception as e:
        logger.warning(f'closing: no goodbye - {e}'); return ''


# CLOSING STOPS WORK THAT IS RUNNING, so it asks first. The X used to kill every live agent three seconds after a goodbye that
# never mentioned them (B3, 2026-10-11). The question is a page in the window rather than a native box: pywebview's own
# confirmation dialog only says OK / Cancel, and the owner should not have to work out which of those keeps the work going.
ASK = """<!doctype html>
<meta charset="utf-8">
<title>Taskuary</title>
<style>
  :root { color-scheme: light dark }
  body { margin:0; height:100vh; display:grid; place-items:center; background:#faf9f7; color:#3a3a38;
         font:14px/1.5 -apple-system,"Segoe UI",system-ui,sans-serif }
  @media (prefers-color-scheme: dark) { body { background:#1b1b1a; color:#e7e5e1 } button { background:#262624; color:inherit } }
  .b { text-align:center; max-width:440px; padding:0 16px }
  .t { font-size:15px; font-weight:600; letter-spacing:.01em }
  .s { margin-top:6px; opacity:.7 }
  .r { margin-top:20px; display:flex; gap:10px; justify-content:center }
  button { font:inherit; padding:7px 16px; border-radius:6px; border:1px solid #b9b5ad; background:#fff; color:#3a3a38; cursor:pointer }
  button.p { font-weight:600 }
</style>
<div class="b">
  <div class="t">Work is still running</div>
  <div class="s">{text}</div>
  <div class="r">
    <button class="p" autofocus onclick="window.pywebview && pywebview.api.keep_working()">Keep working</button>
    <button onclick="window.pywebview && pywebview.api.close_anyway()">Close anyway</button>
  </div>
</div>"""
ASK_NATIVE = '{text}\n\nOK closes Taskuary anyway. Cancel keeps it working.'


def ask_html(text: str) -> str:
    import html
    return ASK.replace('{text}', html.escape(text))


def busy(store) -> list:
    """The tasks the close would stop; [] when that cannot be said - a question never holds a window shut for good."""
    if store is None: return []
    try:
        from taskuary import welcome
        return welcome.working(store)
    except Exception as e:
        logger.warning(f'closing: could not count running work - {e}'); return []


# THE WINDOW'S TEXT CAN BE SELECTED AND COPIED, as in a browser tab (the owner, 2026-12-02: "we can't copy text in the agent from prompts
# input"). pywebview's text_select defaults to False, and then its customize.js puts `body {user-select: none}` on every page - his own
# lines in a chat, an agent's words, a report: nothing could be selected but a box's text. MAXIMIZED, on whatever screen it is: a fixed
# 1280x840 was taller than a laptop's work area, so every launch opened hanging off the screen's edge (TQ-1251); Restore still gives it.
WINDOW = dict(width=1280, height=840, min_size=(900, 600), maximized=True, text_select=True)


def allow_text_menus() -> str:
    """A misspelt word in a box can be fixed with a right-click, as in any browser (TQ-1251: "taskuary is catching the typos, but not
    allowing me to edit them by clicking on it"). pywebview turns the web view's own menu off outside debug - WebView2's
    AreDefaultContextMenusEnabled on Windows, every item removed in WKWebView on a Mac - and the suggestions live in that menu. This
    lets it open again; the page (textMenu.js) keeps it to a box or selected text, so a right-click anywhere else still does nothing.
    Returns which window it reached ('' when none: no pywebview, or a backend this does not know)."""
    if sys.platform == 'win32':
        try:
            from webview.platforms import edgechromium as ec      # after dotnet(): .NET is loaded on this, the main, thread
            ready = ec.EdgeChrome.on_webview_ready
            if getattr(ready, '_tq_menus', False): return 'windows'
            def on_ready(self, sender, args):
                ready(self, sender, args)
                try: sender.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True
                except Exception as e: logger.debug(f'menus: the web view kept its menu off - {e}')
            on_ready._tq_menus = True; ec.EdgeChrome.on_webview_ready = on_ready
            return 'windows'
        except Exception as e: logger.debug(f'menus: not reached on this pywebview - {e}'); return ''
    if sys.platform == 'darwin':
        try:
            from webview.platforms import cocoa
            host = cocoa.BrowserView.WebKitHost
            def willOpenMenu_withEvent_(self, menu, event): pass      # keep WebKit's menu; pywebview's empties it
            host.willOpenMenu_withEvent_ = willOpenMenu_withEvent_
            return 'mac'
        except Exception as e: logger.debug(f'menus: not reached on this pywebview - {e}'); return ''
    return ''


def allow_downloads(webview) -> bool:
    """Every Download in the window SAVES. pywebview (5+) ships ALLOW_DOWNLOADS off, and its WebView2 handler then cancels each
    download as it starts - so Download on a file an agent made, a mail attachment or a published page was a click that did
    nothing at all, with no error anywhere (the owner, 2026-10-28: "this did not work - both preview and download?"). On, the
    window asks where to save it, as a browser does. An older pywebview has no switch and downloads already."""
    s = getattr(webview, 'settings', None)
    if not isinstance(s, dict): return False
    s['ALLOW_DOWNLOADS'] = True
    return True


# Download in the window puts the file in the computer's Downloads folder and the page says so (the owner, 2026-11-02: "the download
# should go to the local computer download"). WebView2's own download asked where to save it from a dialog that opened wherever
# pywebview pointed it - so the page hands the file's address here instead (Attachments.saveFile), and a plain link that still
# downloads lands in the same folder (downloads_to_folder).
_BAD = set('<>:"/\\|?*')
LOOPBACK = {'127.0.0.1', 'localhost', '::1'}
SERVING: dict = {}          # the address this window's own server answers on (start_server): the one save_download asks
# ...A NAME THAT RUNS WHEN IT IS OPENED, OR WHEN ITS FOLDER IS (red team #3): a link an agent wrote can name what the server sends back, and
# `run.url` or a `.scf` in Downloads reaches out the moment Explorer draws its icon. What the system runs by name (PATHEXT, and its default
# where there is none) and the shell's own shortcut files are saved as text: the bytes are kept, nothing is started by a double-click.
_RUNS = frozenset({'.com', '.exe', '.bat', '.cmd', '.vbs', '.vbe', '.js', '.jse', '.wsf', '.wsh', '.msc', '.ps1', '.psm1', '.scr', '.pif', '.cpl',
                   '.hta', '.msi', '.msp', '.reg', '.jar', '.lnk', '.url', '.scf', '.library-ms', '.searchconnector-ms', '.settingcontent-ms',
                   '.appref-ms', '.application', '.website', '.desktop', '.command', '.inf'}
                  | {e.strip().lower() for e in os.environ.get('PATHEXT', '').split(';') if e.strip()})


def _known_downloads():
    "The Downloads folder as Explorer itself resolves it (SHGetKnownFolderPath): a redirected or moved folder included, None if it says none."
    import ctypes, uuid
    g, p = (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID('374DE290-123F-4565-9164-39C4925E467B').bytes_le), ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) != 0: return None
    try: return Path(p.value) if p.value else None
    finally: ctypes.windll.ole32.CoTaskMemFree(p)


def downloads_dir() -> Path:
    """The Downloads folder Windows knows (it can be moved off the profile), else ~/Downloads. The shell is asked first: the registry's
    raw value can be a path that is not the one Explorer opens (a redirected folder), and a file saved there was 'saved' where nobody looks."""
    if sys.platform == 'win32':
        try:
            if (p := _known_downloads()) and p.is_dir(): return p
        except Exception as e: logger.debug(f'downloads: the shell did not say - {e}')
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as k:
                p = Path(os.path.expandvars(winreg.QueryValueEx(k, '{374DE290-123F-4565-9164-39C4925E467B}')[0]))
            if p.is_dir(): return p
        except Exception as e: logger.debug(f'downloads: no known folder - {e}')
    return Path.home() / 'Downloads'


def safe_name(name: str, fallback: str = 'download') -> str:
    """A file name only: no folder in it, nothing Windows refuses - a name off the wire never picks where it lands. No control or bidi mark
    (`invoice\u202efdp.html` drew as invoicelmth.pdf), and one that would run when opened is saved as text (_RUNS)."""
    import unicodedata
    n = ''.join('_' if c in _BAD or ord(c) < 32 else c for c in str(name or '').replace('\\', '/').split('/')[-1]
                if unicodedata.category(c) not in ('Cf', 'Cc') or ord(c) < 32).strip().rstrip('. ')
    if not n or n in ('.', '..'): return fallback
    return f'{n}.txt' if os.path.splitext(n)[1].lower() in _RUNS else n


def free_name(folder: Path, name: str) -> Path:
    "folder/name, or 'name (1).ext', 'name (2).ext'... when one is there already - a download never overwrites."
    p = Path(folder) / safe_name(name)
    stem, ext, i = p.stem, p.suffix, 1
    while p.exists(): p, i = p.with_name(f'{stem} ({i}){ext}'), i + 1
    return p


def _disposition_name(cd: str) -> str:
    from email.message import Message
    m = Message(); m['content-disposition'] = cd or ''
    return m.get_filename() or ''


class _Changed(Exception): "The file changed on the server while it was being saved: what arrived is neither the old file nor the new one."


def _etag(opener, url: str):
    "The file's ETag as the server has it NOW (HEAD), None when it will not say."
    import urllib.request as ureq
    try:
        with opener.open(ureq.Request(url, method='HEAD'), timeout=15) as h: return h.headers.get('ETag')
    except Exception: return None


def _claim(folder: Path, name: str):
    "A free name, opened for writing - two presses at once take '(1)' and '(2)', never the same name with one of them refused."
    for _ in range(100):
        p = free_name(folder, name)
        try: return p, open(p, 'xb')
        except FileExistsError: continue
    raise FileExistsError(f'no free name for {name} in {folder}')


class _NoRedirect(__import__('urllib.request').request.HTTPRedirectHandler):
    "A file route answers with the file; a redirect is followed nowhere, the owner's header on it."
    def redirect_request(self, *a, **k): return None


def save_download(url: str, folder: Path = None) -> dict:
    """Fetch one of this app's own files and save it in Downloads: {'name', 'folder', 'path'}, or {'error'} in the server's words.
    Only this machine's server is asked - the page's address for the file, with the owner token in the request's header."""
    import json, posixpath, urllib.request as ureq, urllib.error as uerr
    from taskuary import config, guard              # absolute: the exe runs this file as __main__, where a relative import has no package
    u, own = urllib.parse.urlsplit(str(url or '')), urllib.parse.urlsplit(SERVING.get('url') or f"http://127.0.0.1:{config.load()['server'].get('port') or 7787}")
    # ...and only a FILE of it (red team #3): the owner's header rides on this, so an agent's link to /api/settings?download=true saved his
    # settings into Downloads. The file routes the page saves from (guard.FILE_READS), on this window's own port, nothing climbing out of them
    path = urllib.parse.unquote(u.path)
    try: port = u.port
    except ValueError: port = None
    if u.scheme not in ('http', 'https') or (u.hostname or '') not in LOOPBACK or port != own.port \
            or not guard.is_file(path) or posixpath.normpath(path) != path or '\\' in path:
        return {'error': 'Only a file from Taskuary itself can be saved here.'}
    folder = Path(folder) if folder else downloads_dir()
    try: folder.mkdir(parents=True, exist_ok=True)
    except OSError as e: return {'error': f'The Downloads folder could not be opened - {e.strerror or e}.'}
    # loopback: a system proxy must not see the token - and no redirect takes it anywhere else (_NoRedirect)
    opener = ureq.build_opener(ureq.ProxyHandler({}), _NoRedirect())
    # ...which rides in its header, as the page's own calls carry it - a file's address carries none (server.FILE_COOKIE)
    if tok := str(config.load()['server'].get('token') or ''): opener.addheaders = [('X-Taskuary-Token', tok)]
    name = urllib.parse.unquote(u.path.rsplit('/', 1)[-1])
    try:
        with opener.open(url, timeout=60) as r:
            name = _disposition_name(r.headers.get('Content-Disposition')) or name
            want, tag = r.headers.get('Content-Length'), r.headers.get('ETag')
            (p, f), n = _claim(folder, name), 0
            try:
                with f as out:
                    while chunk := r.read(1 << 16): n += out.write(chunk)
                # A FILE ITS AGENT WAS STILL WRITING is not saved (the owner, 2026-11-03: "download button not working when generating
                # artifacts"): the server declares the size it had and streams what is there as it reads - rewritten shorter, the answer
                # is cut short and http.client reads that as a clean end; rewritten as it went, the bytes are half of each. Either way
                # the file on disk was neither version, under "Saved". Its length must be the one declared and its ETag unchanged.
                if want and want.isdigit() and int(want) != n: raise _Changed(f'{n} of {want} bytes')
                if tag and (now := _etag(opener, url)) and now != tag: raise _Changed('its ETag moved')
            except BaseException:
                p.unlink(missing_ok=True); raise
    except _Changed as e:
        logger.warning(f'downloads: {u.path} changed while it was saved ({e}) - nothing kept')
        return {'error': f'{safe_name(name)} changed while it was being saved - it is still being written. Try again once it is finished.'}
    except uerr.HTTPError as e:
        try: why = json.loads(e.read() or b'{}').get('detail')
        except Exception: why = None
        return {'error': why if isinstance(why, str) and why else 'This file was moved or deleted.' if e.code == 404 else 'This file could not be saved - try again.'}
    except (OSError, http.client.HTTPException) as e:
        logger.warning(f'downloads: {u.path} was not saved - {e}')
        # WHY, plainly: the server's answer broke off, or this computer would not take the file (a full disk, a folder it may not write)
        if isinstance(e, (uerr.URLError, http.client.HTTPException, ConnectionError, TimeoutError)): return {'error': 'The file did not come through whole from Taskuary - try again.'}
        return {'error': f'{safe_name(name)} could not be written to {folder} - {e.strerror or e}.'}
    # "Saved" only once it is there, whole - a write the system took back (antivirus, a sync client) must not read as saved
    try: there = p.stat().st_size == n
    except OSError: there = False
    if not there:
        logger.warning(f'downloads: {p} was written but is not there whole')
        return {'error': f'This file did not stay in {folder} - try again.'}
    logger.info(f'downloads: saved {p.name} in {folder}')
    # the whole folder, not its last name: "Downloads" alone could not say WHICH one when it was not where the owner looked (TQ-1292)
    return {'name': p.name, 'folder': str(folder), 'path': str(p)}


def mic_allowed(kind, uri) -> bool:
    """Is this WebView2 permission ask the microphone - or the clipboard a right-click in a terminal pane pastes (terminalInput.wirePaste) -
    for the app's own page on this computer?"""
    from urllib.parse import urlsplit
    host = (urlsplit(str(uri or '')).hostname or '').lower()
    return str(kind).split('.')[-1] in ('Microphone', 'ClipboardRead') and (host == 'localhost' or host == '::1' or host.startswith('127.'))

def allow_microphone() -> bool:
    """THE WINDOW'S OWN PAGE MAY HEAR THE MICROPHONE (the owner, 2026-11-09: "press the mic ... no words show up"). pywebview leaves
    WebView2's permission asks to WebView2's own pop-up, and its window is private, so the pop-up came back at every launch - a pop-up a
    web page asks for, inside an app the owner already runs. A miss (Block, or a click away) left the mic saying "allow it in the address
    bar", in a window that has none. The app's own page on this computer is given the microphone; any other page and any other permission
    still goes to WebView2's pop-up. Windows only."""
    if sys.platform != 'win32': return False
    try:
        from webview.platforms import edgechromium as ec
        ready = ec.EdgeChrome.on_webview_ready
        if getattr(ready, '_tq_mic', False): return True
        def on_ready(self, sender, args):
            ready(self, sender, args)
            try:
                from Microsoft.Web.WebView2.Core import CoreWebView2PermissionState as St
                def asked(s, a):
                    if mic_allowed(a.PermissionKind, a.Uri): a.State = St.Allow
                sender.CoreWebView2.PermissionRequested += asked
            except Exception as e: logger.debug(f'microphone: the web view keeps its own ask - {e}')
        on_ready._tq_mic = True; ec.EdgeChrome.on_webview_ready = on_ready
        return True
    except Exception as e: logger.debug(f'microphone: not reached on this pywebview - {e}'); return False


REVIVE, REVIVE_IN = 3, 60.0               # a page that keeps dying is opened in the browser instead: this many times within this many seconds
def revive_window(link, clock=time.monotonic) -> bool:
    """A WINDOW WHOSE PAGE DIED DRAWS AGAIN (the owner, 2026-12-30, a new machine's setup: "the entire app crashed went white"). WebView2 runs the page in
    processes of its own; one that dies leaves the window blank for good, the app alive behind it, and nothing listened. The page's process gone: the page
    is loaded again. The whole browser gone: a new one is put in the same window at `link()`, the app's own one-time address (its sign-in went with the
    old one). Why it died is in the log. Windows only."""
    if sys.platform != 'win32': return False
    try:
        from webview.platforms import edgechromium as ec
        ready = ec.EdgeChrome.on_webview_ready
        if getattr(ready, '_tq_revive', False): return True
        died = []
        def again(self, kind):
            died[:] = [t for t in died if clock() - t < REVIVE_IN] + [clock()]
            if len(died) > REVIVE:
                logger.error('window: its page keeps stopping - Taskuary is open in the browser instead'); webbrowser.open(link()); return
            if kind != 'BrowserProcessExited': self.webview.CoreWebView2.Reload(); return
            form, window, old = self.form, self.pywebview_window, self.webview
            form.Controls.Remove(old); old.Dispose()
            form.browser = ec.EdgeChrome(form, window, self.user_data_folder); form.browser.load_url(link())
        def on_ready(self, sender, args):
            ready(self, sender, args)
            try:
                from System import Action
                def failed(s, a):
                    kind = str(a.ProcessFailedKind).split('.')[-1]
                    logger.error(f"window: {kind} - {getattr(a, 'Reason', '')} (exit {getattr(a, 'ExitCode', '')})")
                    if kind not in ('BrowserProcessExited', 'RenderProcessExited', 'RenderProcessUnresponsive'): return     # ...WebView2 brings the rest back itself
                    def go():
                        try: again(self, kind)
                        except Exception as e: logger.error(f'window: it could not be drawn again, so it is open in the browser - {e}'); webbrowser.open(link())
                    self.form.BeginInvoke(Action(go))          # ...never inside the event of the control being replaced
                sender.CoreWebView2.ProcessFailed += failed
            except Exception as e: logger.warning(f'window: a page that stops will not be drawn again - {e}')
        on_ready._tq_revive = True; ec.EdgeChrome.on_webview_ready = on_ready
        return True
    except Exception as e: logger.debug(f'window: not reached on this pywebview - {e}'); return False


def downloads_to_folder() -> bool:
    """A download the window starts by itself (a plain link) goes straight into Downloads too, under a free name - not the Save As
    box pywebview opens for every one. Windows only; elsewhere the toolkit's own handling stays."""
    if sys.platform != 'win32': return False
    try:
        from webview.platforms import edgechromium as ec
        if getattr(ec.EdgeChrome.on_download_starting, '_tq_downloads', False): return True
        def on_download_starting(self, sender, args):
            try: args.ResultFilePath = str(free_name(downloads_dir(), os.path.basename(args.ResultFilePath)))
            except Exception as e: logger.warning(f'downloads: where it goes was not set - {e}')
        on_download_starting._tq_downloads = True; ec.EdgeChrome.on_download_starting = on_download_starting
        return True
    except Exception as e: logger.debug(f'downloads: not reached on this pywebview - {e}'); return False


def closing_handler(window, store_of=_server_store, secs: float = GOODBYE_SECS, shell: dict = None):
    """pywebview's `closing` event. With a tray (`shell['tray']`) a close that is not a Quit HIDES the window and the tray says the
    goodbye; nothing stops. A Quit (`shell['quit']`), or any close with no tray: with work running, the first close ASKS (Keep working /
    Close anyway) and holds the window; a second close while it asks is the answer. Then - or straight away when nothing runs - the
    goodbye goes in the window and it closes `secs` later; returning False holds it for that moment, and a close after that goes
    straight through. `shell['gone']`: the server has already stopped (a Quit from the browser), so the window simply goes. The work
    runs on its own thread: the event may arrive on the GUI thread, which load_html and hide also need."""
    st, shell = {'said': False, 'asking': None}, shell if shell is not None else {}
    def bye():
        """Say goodbye and close - False when there is nothing to say and the window may simply go."""
        st['said'], st['asking'] = True, None
        text = farewell(store_of())
        if not text: return False
        def show():
            try:
                window.load_html(goodbye_html(text)); time.sleep(secs)
            except Exception as e: logger.debug(f'closing: the goodbye was not shown - {e}')
            finally:
                try: window.destroy()
                except Exception as e: logger.debug(f'closing: the window was already gone - {e}')
        threading.Thread(target=show, daemon=True).start()
        return True
    def keep_working():
        back, st['asking'], shell['quit'] = st['asking'], None, False      # ...and the next X hides again
        if back:
            try: window.load_url(back)
            except Exception as e: logger.debug(f'closing: could not go back to the app - {e}')
    def close_anyway():
        if st['asking'] is None or st['said']: return
        if not bye():
            try: window.destroy()
            except Exception as e: logger.debug(f'closing: the window was already gone - {e}')
    try: window.expose(keep_working, close_anyway)
    except Exception as e: logger.debug(f'closing: this pywebview cannot take the answer from the page - {e}')
    def ask(text):
        try: back = window.get_current_url()
        except Exception: back = None
        if back:                                  # the page asks, and Keep working goes back to where they were
            st['asking'] = back
            try: window.load_html(ask_html(text)); return
            except Exception as e: logger.debug(f'closing: the question was not shown - {e}')
        st['asking'] = ''                         # ...else the toolkit's own box: OK / Cancel, said in words beside it
        try: ok = window.create_confirmation_dialog('Work is still running', ASK_NATIVE.format(text=text))
        except Exception as e:
            logger.debug(f'closing: no question could be asked - {e}'); ok = True
        if ok: close_anyway()
        else: st['asking'] = None
    def hide():
        try: window.hide()
        except Exception as e: logger.debug(f'closing: the window did not hide - {e}')
        shell['tray'].say(farewell(store_of(), tray=True))
    def on_closing():
        if st['said'] or shell.get('gone'): return True
        if shell.get('tray') and not shell.get('quit'):
            threading.Thread(target=hide, daemon=True).start(); return False
        if st['asking'] is not None: return not bye()      # closed again while asked: that is the answer
        work = busy(store_of())
        if work:
            from taskuary import welcome          # busy() has imported it already - nothing is imported on this thread
            st['asking'] = ''
            threading.Thread(target=ask, args=(welcome.still_working(work),), daemon=True).start()
            return False
        return not bye()
    return on_closing


def serving(url: str, secs: float = BOOT_WAIT) -> bool:
    """Is the server ANSWERING yet - not merely started.

    Any HTTP reply counts, a 401 included: the question is whether the port is alive, and the
    owner token makes some paths refuse. Only a dead socket means "not yet".

    http.client rather than urlopen, because urlopen reads the proxy configuration on every call
    and on Windows that is a lazy `import winreg` - an import on this thread, which is the one
    thing this function may not do."""
    host, _, port = urllib.parse.urlsplit(url).netloc.partition(':')
    end = time.time() + secs
    while time.time() < end:
        c = http.client.HTTPConnection(host, int(port or 80), timeout=2)
        try:
            c.request('GET', '/api/health'); c.getresponse(); return True   # a 401 answered too
        except Exception:
            time.sleep(0.25)
        finally: c.close()
    return False


def free_port(host='127.0.0.1') -> int:
    with socket.socket() as s:
        s.bind((host, 0)); return s.getsockname()[1]


def already_serving(host='127.0.0.1', port=None):
    """The Taskuary ALREADY RUNNING on this machine, or ''. 

    The desktop bound a fresh random port on every launch and never asked, so a second launch was a
    second SERVER - two pollers, two schedulers and two writers on one SQLite file, each with its own
    window (the owner, 2026-09-22: "taskuary desktop is opening twice always"). It is also why a
    running app could never be found by its configured port."""
    from taskuary import config
    cfg = config.load()
    host = host or cfg['server'].get('host') or '127.0.0.1'
    port = port or cfg['server'].get('port') or 7787
    probe = '127.0.0.1' if host in ('0.0.0.0', '::') else host
    with socket.socket() as s:
        if s.connect_ex((probe, int(port))) != 0: return ''
    url = f'http://{probe}:{int(port)}'
    return url if serving(url, secs=3) else ''      # something else on that port is not ours to open


def show_running(url: str) -> int:
    """NEVER TWO TASKUARYS OPEN (the owner, TQ-1397). Started again, Taskuary used to open a window of its own onto the one running - a
    second Taskuary.exe, which outlived that server's exit by seconds and held the install folder, so the next installer aborted and
    the old version came back (TQ-1251, TQ-1397). Now the running one is asked to bring its window to the front, and this start ends;
    one with no window to show (server-only, an older build) is opened in the browser instead. Never a second window."""
    u = urllib.parse.urlsplit(url)
    try:
        conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=5)
        try:
            conn.request('POST', '/api/window', headers={'Content-Length': '0'})       # ...no token: it is in that server's memory alone
            shown = conn.getresponse().status == 200
        finally: conn.close()
    except (OSError, http.client.HTTPException): shown = False
    from taskuary import launchkey
    if not shown:
        from taskuary import config
        webbrowser.open(launchkey.remote_link(url, config.home()))
    print(f'Taskuary is already running at {url} - ' + ('brought its window to the front.' if shown else 'opened it in the browser.'))
    return 0


def held_elsewhere() -> str:
    """The Taskuary serving THIS data folder from another port, or '': one per folder (instance.py), and the configured
    port is only where it usually is - a start that found its port taken moved to a free one."""
    from taskuary import instance
    at = instance.holder().get('url') or ''
    return at if at and serving(at, secs=3) else ''


def start_server(host='127.0.0.1', port=None):
    """Run the app in a daemon thread; returns (server, url) once it accepts connections.

    The configured port first, so the app a person starts is the app they can find; a random one
    only when that port is taken by something that is not us."""
    from taskuary import config, __version__ as _v   # noqa: F401 - config is the port's source
    from taskuary.server import app  # absolute: PyInstaller runs this file as a script
    if port is None:
        want = config.load()['server'].get('port') or 7787
        probe = '127.0.0.1' if host in ('0.0.0.0', '::') else host
        with socket.socket() as s: port = want if s.connect_ex((probe, int(want))) != 0 else free_port(host)
    server = Server(server_config(app, host, port))
    SERVING['url'] = f'http://{host}:{port}'
    server.thread = threading.Thread(target=server.run, daemon=True); server.thread.start()   # kept: quitting joins it
    for _ in range(200):
        if server.started: break
        time.sleep(0.05)
    return server, f'http://{host}:{port}'


def stop_server(server, timeout: float = SHUTDOWN_WAIT) -> str:
    """Quit means: tell the server to exit, then WAIT for its lifespan to finish - workers stopped, CLI children
    killed, task/run state written. A daemon thread abandoned at process exit did none of that (PW-261). Bounded:
    past `timeout` the process still exits, but the log says the cleanup is unverified rather than done (PW-263)."""
    from taskuary import logs
    logs.ending('its window was closed')
    thread = getattr(server, 'thread', None)
    if thread is None or not thread.is_alive(): server.should_exit = True; return 'not_running'
    server.should_exit = True
    logger.info('quitting: waiting for the server to finish its cleanup')
    t0 = time.monotonic()
    while thread.is_alive() and time.monotonic() - t0 < timeout:
        thread.join(0.25)
        if thread.is_alive() and int(time.monotonic() - t0) % 5 == 0 and (time.monotonic() - t0) % 5 < 0.25:
            logger.info(f'quitting: still stopping workers ({int(time.monotonic() - t0)}s)')
    if thread.is_alive():
        logger.error(f'quitting: cleanup did not finish within {timeout:.0f}s - a worker or CLI child may still be running; exiting anyway')
        return 'timeout'
    logger.info('quitting: cleanup finished')
    return 'clean'


def wait_for_exit(server, poll: float = 1.0):
    """The no-window fallback used to sleep for ever; now it ends the moment the server is told to exit."""
    try:
        while not server.should_exit: time.sleep(poll)
    except KeyboardInterrupt: pass


def on_window(window, fn) -> None:
    """`fn` on the thread that owns the window, and never waited for. A PROPERTY OF THE WINDOW SET FROM ANY OTHER THREAD FROZE THE WHOLE APP (the owner,
    2026-12-30, the moment Codex was signed in on a new machine: "the entire app crashed went white"): the thread held Python while Windows waited for the
    window, and the window waited for Python - its page and the server with it, for good."""
    form = getattr(window, 'native', None) if sys.platform == 'win32' else None
    if form is None or not hasattr(form, 'BeginInvoke'): return fn()
    from System import Action
    def safe():
        try: fn()
        except Exception as e: logger.debug(f'window: {e}')
    form.BeginInvoke(Action(safe))


def bring_forward(window, minimized):
    """Show a tray-hidden window, restoring only if it was minimized before show()."""
    try: window.show()
    except Exception as e: logger.debug(f'front: could not show the window - {e}')
    if minimized:
        try: window.restore()
        except Exception as e: logger.debug(f'front: could not restore the window - {e}')
    def raised():
        try: window.on_top = True
        finally: window.on_top = False          # ...never left over every other window
    try: on_window(window, raised)
    except Exception as e: logger.debug(f'front: could not raise the window - {e}')


def main():
    splash('Starting Taskuary...')
    from taskuary import __version__, config
    argv = sys.argv[1:]
    from taskuary.logs import setup as setup_logs
    setup_logs('--debug' in argv)
    # AN UPDATE BEING INSTALLED: this start would run from the folder the installer is replacing - leave at once; the update's helper
    # opens the new build itself when the install is done (update.installing)
    from taskuary import update
    if (busy := update.installing()):
        logger.info(f'start: {busy} - this start leaves'); splash(); return 0
    from taskuary import unpack           # imported here, on the main thread (the import-lock note above)
    threading.Thread(target=unpack.sweep_stale, daemon=True, name='unpack-sweep').start()   # old _MEI folders a sweeper missed
    port =int(argv[argv.index('--port') + 1]) if '--port' in argv else None

    def filed():
        """Whatever just failed, next to the data - never an error dialog."""
        import traceback
        try: (config.home() / 'desktop-error.log').write_text(traceback.format_exc(), encoding='utf-8')
        except OSError: pass

    def boot():
        """Import the app and start serving. The ~8s import lives in here, behind the splash."""
        server, url = start_server(port=port)
        print(f'Taskuary {__version__} desktop - {url}  (data: {config.db_path()})')
        return server, url

    def headless():
        try: server, url = boot()
        except Exception: filed(); raise
        return server, url

    if '--server-only' in argv:      # CI smoke tests, or run as a service
        splash()
        server, _ = headless()
        wait_for_exit(server)
        return 0 if stop_server(server) != 'timeout' else 1
    # every window and browser this opens carries a one-time key: the page seeds the owner token only for one (R29)
    from taskuary import launchkey
    try:
        import webview
    except Exception:                # no pywebview at all -> the browser, as before
        filed(); splash()
        server, url = headless()
        webbrowser.open(launchkey.link(url)); wait_for_exit(server)
        return 0 if stop_server(server) != 'timeout' else 1

    # The window opens FIRST and says what is happening, then the app boots behind it. Importing
    # the app is ~8s cold before uvicorn exists at all, so the alternative is what the owner
    # actually saw: their own window telling them it could not connect, for 18 seconds.
    # ...and if one is already up, that one comes to the front and this start ends: never two (show_running).
    # ...on ITS port: a start given --port asked the configured one (7787) instead, so a scratch copy started beside the owner's brought
    # the owner's window to the front, or opened it in his browser (2026-11-16)
    running = already_serving(port=port) or held_elsewhere()
    if running: splash(); return show_running(running)
    allow_downloads(webview)
    held, booted = {}, threading.Event()
    window = webview.create_window('Taskuary', html=SPLASH, **WINDOW)
    # the window is up: the exe's splash hands over to it (and its own spinner and seconds take the wait from here)
    try: window.events.shown += lambda: splash()
    except Exception: pass
    try: window.expose(save_download)      # Download on the page saves into Downloads and says so (Attachments.saveFile)
    except Exception as e: logger.debug(f'downloads: this pywebview cannot take them from the page - {e}')

    # this window owns the server: closing it hides it in the tray, and the tray's Quit quits - saying goodbye first. No tray, and
    # closing is quitting.
    shell = {'tray': None, 'quit': False, 'gone': False}
    def show():
        try: window.show(); window.restore()
        except Exception as e: logger.debug(f'tray: the window did not come back - {e}')
    shell['min'] = False
    try:
        window.events.minimized += lambda: shell.update(min=True)
        window.events.restored += lambda: shell.update(min=False); window.events.maximized += lambda: shell.update(min=False)
    except Exception: pass
    def front():
        """Taskuary started again (POST /api/window): this window to the front as it was - maximized stays maximized, a minimized
        or tray-hidden one comes back."""
        if not shell['quit'] and not shell['gone']: bring_forward(window, shell['min'])
    _ws.SHOW[0] = front
    def quit_():
        shell['quit'] = True; show()      # in view: a Quit with work running asks in the window first
        try: window.destroy()
        except Exception as e: logger.debug(f'tray: the window was already gone - {e}')
    dotnet()                              # imported here, on the main thread; the icon comes up in opened(), once the window has
    allow_text_menus()                    # a right-click on a misspelt word offers the fix again
    downloads_to_folder()                 # ...and a download the window starts itself lands in Downloads, no Save As box
    revive_window(lambda: launchkey.link(held['url']))      # ...and one whose page dies is drawn again, never left white
    allow_microphone()                    # ...and the mic on its own page is heard without WebView2's pop-up
    try: window.events.closing += closing_handler(window, lambda: _server_store() if 'server' in held else None, shell=shell)
    except Exception as e: logger.debug(f'closing: no goodbye on this pywebview - {e}')

    def gone_with(server):
        """Quit pressed in the browser stops the server (POST /api/quit): the window it served goes too, with nothing left to ask - once
        the server has stopped what it started (bounded), its page saying "Shutting down…" till then. Closed at the press, the window was
        gone while agents and CLI children were still being stopped behind it, and a start in those seconds found it still running."""
        wait_for_exit(server, poll=0.5)
        # ...AND THE WINDOW NEVER STANDS FOR LONG (the owner, 2026-12-21: "it just hung with not responding"): it closes once the server has
        # stopped or at CLOSE_WAIT, whichever is first - what is left of the cleanup goes on out of sight (main: stop_server, bounded)
        if getattr(server, 'thread', None) is not None: server.thread.join(CLOSE_WAIT)
        shell['gone'] = True
        try: window.destroy()
        except Exception as e: logger.debug(f'quitting: the window was already gone - {e}')

    def opened():
        splash()                     # in case `shown` never fired on this pywebview
        shell['tray'] = tray(show, quit_)
        try: held['server'], url = boot(); held['url'] = url
        except Exception:
            filed(); window.load_html(STALLED); return
        finally: booted.set()
        threading.Thread(target=gone_with, args=(held['server'],), daemon=True, name='window-gone-with').start()
        if serving(url): window.load_url(launchkey.link(url))
        else: window.load_html(STALLED)

    try:
        webview.start(opened)
    except Exception:                # the window died mid-flight -> finish in the browser
        filed()
        if 'server' not in held:
            try: held['server'], url = boot()
            except Exception: filed(); raise
            webbrowser.open(launchkey.link(url)); wait_for_exit(held['server'])
    # A window CLOSED during the boot is new - there was no window to close before this. Give the
    # boot its moment to hand the server over, or its lifespan never gets told to stop and the
    # tasks it owns stay in_progress until the next launch repairs them.
    booted.wait(BOOT_WAIT)
    if shell['tray']: shell['tray'].stop()
    # the window is gone; the process is not - not until the server has stopped what it started
    server = held.get('server')
    return 0 if server is None or stop_server(server) != 'timeout' else 1


def leave(code) -> int:
    """The exe's last word: the lifespan has stopped what the server started, so the unpack folder is handed to a
    quiet sweeper rather than to the bootloader, whose answer to a straggler is a dialog (unpack.py)."""
    try:
        from taskuary import unpack
        unpack.handoff()
    except Exception as e: logger.debug(f'leaving: no handoff - {e}')
    return code or 0


if __name__ == '__main__':
    sys.exit(leave(main()))

