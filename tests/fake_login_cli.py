"""A stand-in for an AI CLI's sign-in, so the set-up card's sign-in can be tested against a real pty (test_cli_setup.SigninFlowTests).

Its shapes are the ones every CLI's login has: a long sign-in link it breaks over rows itself (an ink TUI wraps at its width), a docs link
that is not the sign-in, then either a prompt for the code he brings back from the page, or (--device) a code it shows him to enter there.
Run: python fake_login_cli.py [--device] [--width N]
"""
import sys, time

URL = 'https://login.vendor.example/oauth/authorize?client_id=stand-in&redirect_uri=https%3A%2F%2Fvendor.example%2Fcallback&state=' + 'x7' * 40


def main():
    w = int(sys.argv[sys.argv.index('--width') + 1]) if '--width' in sys.argv else 30
    print('Welcome to the stand-in CLI - docs at https://docs.vendor.example/start')
    if '--callback' in sys.argv:
        from http.server import BaseHTTPRequestHandler
        from socketserver import TCPServer          # ...never HTTPServer: its bind asks DNS for this machine's name, half a minute on a macOS runner
        class Callback(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(204 if self.path == '/callback' else 400)
                self.end_headers()
            def log_message(self, *args): pass
        with TCPServer(('127.0.0.1', 0), Callback) as server:
            server.timeout = 20
            print('https://vendor.example/oauth/authorize?port=' + str(server.server_address[1]), flush=True)
            server.handle_request()
        return
    if '--device' in sys.argv:
        print('Open https://vendor.example/login/device and enter this one-time code:')
        print('    WDJB-MJHT')
        sys.stdout.flush(); time.sleep(30); return
    print("Browser didn't open? Use the url below to sign in:\n")
    for i in range(0, len(URL), w): print(URL[i:i + w])
    print()
    sys.stdout.flush(); time.sleep(0.3)
    code = input('Paste code here if prompted > ')
    if '--refuse' in sys.argv:
        print(f"{code[-6:]}\nFinishing sign-in...\nCouldn't log in: That code wasn't accepted. It may be incomplete or already used. Sign in again to get a new code.")
        sys.exit(1)
    print(f'Login successful ({len(code)} characters)'); sys.stdout.flush(); time.sleep(30 if '--stay' in sys.argv else 0.5)


if __name__ == '__main__': main()
