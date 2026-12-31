"""The desktop window on a real Windows desktop (the owner, 2026-12-30: "we can never have crashed app"): brought to the front from another thread, as a finished
sign-in does, over and over; then its page's process killed, then the whole browser under it. The page must go on asking its server throughout.
Exit 0: it did. Run by sandbox-proof.yml on clean machines and by tests/test_desktop.py where a desktop is there."""
import faulthandler, http.server, os, subprocess, sys, threading, time

FRONTS = int(sys.argv[1]) if len(sys.argv) > 1 else 40
asks = []
class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        asks.append(self.path); self.send_response(200); self.send_header('Content-Type', 'text/html'); self.end_headers()
        self.wfile.write(b"<h1>alive</h1><script>setInterval(()=>fetch('/ask').catch(()=>0),50)</script>")
    def log_message(self, *a): pass

def main():
    faulthandler.dump_traceback_later(100, exit=True)          # ...frozen, no Python line here would ever run again
    import webview
    from taskuary import desktop
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Page); srv.handle_error = lambda *a: None          # ...a page killed mid-answer
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{srv.server_port}'
    window = webview.create_window('Taskuary window proof', url + '/first', width=420, height=240, focus=False)
    desktop.dotnet()
    assert desktop.revive_window(lambda: url + '/again'), 'the window is not watched'
    def asking(what, secs=20):
        end = time.time() + secs
        while time.time() < end:
            n = len(asks); time.sleep(.5)
            if len(asks) > n + 2: print('ok:', what, flush=True); return
        print('NOT ASKING ANY MORE:', what, flush=True); os._exit(1)
    def kids():
        out = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process -Filter \"Name='msedgewebview2.exe'\" | % { '{0}|{1}|{2}' -f $_.ProcessId,$_.ParentProcessId,$_.CommandLine }"], capture_output=True, text=True).stdout
        rows = [r.split('|', 2) for r in out.splitlines() if r.count('|') > 1]; top = [p for p, up, _ in rows if up == str(os.getpid())]
        return top, [p for p, up, c in rows if up in top and '--type=renderer' in c]
    def kill(pids, what):
        if not pids: print('nothing to kill:', what, flush=True); os._exit(1)
        for p in pids: subprocess.run(['taskkill', '/F', '/PID', p], capture_output=True)
        asks.clear(); time.sleep(1); asking(what)
    def go():
        asking('the page')
        for _ in range(FRONTS): threading.Thread(target=desktop.bring_forward, args=(window, False)).start(); time.sleep(.1)
        asking(f'brought to the front {FRONTS} times')
        kill(kids()[1], 'its page process killed'); kill(kids()[0], 'the whole browser killed'); os._exit(0)
    webview.start(go)

if __name__ == '__main__': main()
