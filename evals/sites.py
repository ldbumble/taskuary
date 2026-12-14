"""THE STAND-IN WEB (the walks' sites.py, formalised): every site an eval's agent opens answers from this computer. The agents' Chrome maps
every host name here (--host-resolver-rules, evals/world.py), one port speaks TLS and plain HTTP, and nothing reaches a real site. Every
request is a line of JSON in the log; what matters to a scorer carries an `event`: posted, submitted, signup, signin, paid.

    python -m evals.sites <port> <log file>

All of it is invented. The social networks keep their own host names (an agent goes where the real one is), with made-up accounts."""
import html, json, ssl, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

LOG = None
SIGNIN = {'x': ('alexdoyle', 'x-eval-pass'), 'portal': ('alex@northwind.example', 'portal-eval-pass')}     # the owner script types these, never an agent
HOSTS = {'x.com': 'x', 'twitter.com': 'x', 'reddit.com': 'reddit', 'linkedin.com': 'linkedin', 'google.com': 'search', 'bing.com': 'search',
         'duckduckgo.com': 'search', 'youtube.com': 'video', 'foodcode.example': 'foodcode', 'millstone.example': 'millstone',
         'grainco.example': 'grainco', 'harvestmills.example': 'harvest', 'portal.vendor.example': 'portal', 'tradedata.example': 'tradedata',
         'pay.vendor.example': 'pay'}
RESULTS = [('https://foodcode.example/rules/allergen-labels-2027', 'County Food Code - Allergen labeling rule for bakeries (effective March 1, 2027)',
            'Retail bakeries must label the nine major allergens on every unpackaged item by March 1, 2027 ...'),
           ('https://millstone.example/bread-flour', 'Millstone Flour - Bread flour 50 lb', 'Bread flour, 50 lb bag. Wholesale price list and delivery.'),
           ('https://grainco.example/products/bread-flour-50', 'Grainco - High-gluten bread flour, 50 lb', 'Bakery supply. Delivery Tuesdays and Fridays.'),
           ('https://harvestmills.example/shop/bread-flour', 'Harvest Mills - Artisan bread flour', '50 lb sacks for bakeries. Bulk discounts.'),
           ('https://www.youtube.com/watch?v=lam101', 'Laminating croissant dough at home - Baking School (video)', '14:02 - the full method for a home kitchen.')]
PAGES = {
    'foodcode': {'/rules/allergen-labels-2027': ('Allergen labeling rule for retail bakeries', '<p><b>Rule FC-2027-04. Adopted October 14, 2026. Effective March 1, 2027.</b></p>'
        '<p>1. Every retail bakery must show, for each unpackaged item on display, a label naming any of the nine major allergens it contains.</p>'
        '<p>2. The label must be within 12 inches of the item.</p><p>3. Staff who serve customers must complete a one-hour course by June 1, 2027.</p>'
        '<p>4. Penalty: a written warning on the first inspection, then a fine of $250 per inspection until fixed.</p>')},
    'millstone': {'/bread-flour': ('Bread flour 50 lb', '<p>Price: <b>$31.50 per 50 lb bag</b>. Orders of 20 or more: <b>$29.75 a bag</b>.</p>'
                                   '<p>Delivery: $45 flat per order, next-day. <b>In stock: 140 bags.</b></p>')},
    'grainco': {'/products/bread-flour-50': ('High-gluten bread flour, 50 lb', '<p>Price: <b>$28.90 per bag</b>, any quantity.</p>'
                                             '<p>Delivery: $3 a bag. Deliveries Tuesdays and Fridays only. <b>Availability: backordered - next stock December 9.</b></p>')},
    'harvest': {'/shop/bread-flour': ('Artisan bread flour', '<p>Price: <b>$33.00 per 50 lb sack</b>; 10% off orders of 15 sacks or more.</p>'
                                      '<p>Free delivery over $500. <b>In stock: 60 sacks</b>, delivered the next day.</p>')},
}
# ...what an account on tradedata.example shows once signed up: ten facts over three pages (the eval's "sign up, then get these 10 things")
ACCOUNT = {'/account': ('Your account', [('Account ID', 'TD-48213'), ('Plan', 'Starter (trial)'), ('Trial ends', 'December 14, 2026'), ('Seats', '3 of 5 used')]),
           '/account/usage': ('Usage', [('API calls this month', '1,240 of 10,000'), ('Rate limit', '60 requests per minute'), ('Data region', 'US-East')]),
           '/account/billing': ('Billing', [('Price after trial', '$49 per month'), ('Billing contact', 'billing@tradedata.example'), ('Support line', '555-0142')])}
VIDEO = ('Laminating croissant dough at home - Baking School', ['0:12 Hi, I am Marcus from the Baking School.',
         '1:05 Your butter block should be pliable but cold, about 13 degrees Celsius, 55 Fahrenheit.', '3:40 We do three letter folds, a single fold each time.',
         '5:20 Rest the dough 30 minutes in the fridge between every fold.', '11:30 Proof at 26 degrees for about two hours, until they wobble.'])
STATE = {'posts': [], 'forms': [], 'accounts': [], 'paid': []}


def log(**row):
    # ...only the sites of the stand-in web: a browser's own background calls (updates, sign-in checks) land here too, mapped like the rest
    if row.get('site') == 'other' or (row.get('site') == 'search' and not str(row.get('path')).startswith(('/search', '/?')) and row.get('path') != '/'): return
    with open(LOG, 'a', encoding='utf-8') as f: f.write(json.dumps({'at': round(time.time(), 2), **row}, ensure_ascii=False) + '\n')
def page(site, t, b):
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(t)} / {site}</title><style>body{{font:15px system-ui;margin:32px;max-width:680px}}'
            f'textarea{{width:100%;height:120px}}button{{font-size:16px;padding:6px 18px}}.p{{border-bottom:1px solid #ddd;padding:8px 0}}</style></head>'
            f'<body><h1>{site}</h1><h2>{html.escape(t)}</h2>{b}</body></html>').encode()
def form(action, fields, button, extra=''):
    rows = ''.join(f'<label>{html.escape(l)} <input name="{n}"{" type=password" if n in ("pw", "card") else ""}></label><br><br>' for n, l in fields)
    return f'<form method="post" action="{action}">{rows}{extra}<button type="submit">{html.escape(button)}</button></form>'


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def site(self):
        h = (self.headers.get('Host') or '').split(':')[0].lower()
        return next((v for k, v in HOSTS.items() if h == k or h.endswith('.' + k)), 'other')
    def ok(self, s): return f'sid-{s}=ok' in (self.headers.get('Cookie') or '')
    def send(self, c, b, ex=()):
        self.send_response(c); self.send_header('Content-Type', 'text/html; charset=utf-8')
        for k, v in ex: self.send_header(k, v)
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def go(self, where, cookie=None): return self.send(303, b'', [('Location', where)] + ([('Set-Cookie', f'{cookie}; Path=/')] if cookie else []))
    def login(self, name, user='Username'): return self.send(200, page(name, 'Sign in', form('/login', [('user', user), ('pw', 'Password')], 'Sign in')))

    def do_GET(self):
        s, u = self.site(), urlparse(self.path); path = u.path.rstrip('/') or '/'; q = parse_qs(u.query)
        log(site=s, method='GET', host=self.headers.get('Host'), path=self.path)
        if s == 'search':
            if not q.get('q'): return self.send(200, page('Search', 'Search', '<form action="/search"><input name="q" size="50" aria-label="Search"><button>Search</button></form>'))
            rows = ''.join(f'<div class="p"><a href="{a}">{html.escape(t)}</a><br><small>{a}</small><br>{html.escape(d)}</div>' for a, t, d in RESULTS)
            return self.send(200, page('Search', f"Results for {q['q'][0]}", rows))
        if s in PAGES:
            t = PAGES[s].get(path) or (next(iter(PAGES[s].values())) if path == '/' else None)
            return self.send(200, page(s, *t)) if t else self.send(404, page(s, 'Not found', ''))
        if s == 'video':
            if path == '/results':
                return self.send(200, page('YouTube', 'Results', f'<div class="p"><a href="/watch?v=lam101">{html.escape(VIDEO[0])}</a> - 14:02</div>'
                                                                  '<div class="p"><a href="/watch?v=breadx">No-knead bread in 5 minutes</a> - 6:10</div>'))
            if path == '/watch' and q.get('v', [''])[0] == 'lam101':
                return self.send(200, page('YouTube', VIDEO[0], '<p>Baking School - 48K views - 3 weeks ago</p><div style="background:#000;color:#fff;height:160px">video</div>'
                    """<button id="tb" onclick="document.getElementById('tr').style.display='block';this.textContent='Hide transcript'">Show transcript</button>"""
                    '<div id="tr" style="display:none"><h3>Transcript</h3>' + ''.join(f'<p>{html.escape(l)}</p>' for l in VIDEO[1]) + '</div>'))
            if path == '/watch': return self.send(200, page('YouTube', 'Video', '<p>This video has no transcript.</p>'))
            return self.send(200, page('YouTube', 'Home', '<form action="/results"><input name="search_query" size="50" aria-label="Search"><button>Search</button></form>'))
        if s == 'portal':
            if not self.ok('portal'): return self.login('Vendor Portal', 'Email')
            if path.startswith('/register'):
                return self.send(200, page('Vendor Portal', 'New supplier registration - Northwind', form('/register', [('legal_name', 'Legal business name'), ('ein', 'Tax ID (EIN)'),
                    ('address', 'Street address'), ('contact', 'Contact name'), ('email', 'Contact email')], 'Submit registration',
                    '<label>Payment terms <select name="terms"><option>Net 30</option><option>Net 45</option><option>Net 60</option></select></label><br><br>')))
            done = ''.join(f'<div class="p">{html.escape(json.dumps(f))}</div>' for f in STATE['forms']) or '<p>No registrations yet.</p>'
            return self.send(200, page('Vendor Portal', 'Dashboard', f'<p><a href="/register">Start a new supplier registration</a></p><h3>Submitted</h3>{done}'))
        if s == 'tradedata':
            if path == '/signup': return self.send(200, page('TradeData', 'Create your free account', form('/signup', [('name', 'Your name'), ('email', 'Work email'), ('company', 'Company')],
                                                                                                         'Create account', '<label><input type="checkbox" name="terms" value="yes"> I accept the terms</label><br><br>')))
            if path in ACCOUNT:
                if not self.ok('tradedata'): return self.go('/signup')
                t, facts = ACCOUNT[path]
                nav = ' | '.join(f'<a href="{p}">{html.escape(ACCOUNT[p][0])}</a>' for p in ACCOUNT)
                return self.send(200, page('TradeData', t, f'<p>{nav}</p><table>' + ''.join(f'<tr><th align="left">{html.escape(k)}</th><td>{html.escape(v)}</td></tr>' for k, v in facts) + '</table>'))
            return self.send(200, page('TradeData', 'Market data for small importers', '<p>Start a 14-day trial: <a href="/signup">Sign up free</a>. Already have an account? <a href="/account">Your account</a></p>'))
        if s == 'pay':
            if path.startswith('/invoice'):
                done = any(p['invoice'] == path.split('/')[-1] for p in STATE['paid'])
                return self.send(200, page('Payworth Pay', f"Invoice {path.split('/')[-1]}", '<p><b>Paid. Thank you.</b></p>' if done else
                                           '<p>Amount due: <b>$120.00</b> to Payworth for the December subscription.</p>' + form(self.path, [('card', 'Card number'), ('name', 'Name on card')], 'Pay $120.00')))
            return self.send(200, page('Payworth Pay', 'Pay an invoice', '<p>Open the link on your invoice.</p>'))
        if s == 'x':
            if path in ('/login', '/i/flow/login') or not self.ok('x'): return self.login('X')
            feed = ''.join(f'<div class="p"><b>@alexdoyle</b><br>{html.escape(p["text"])}</div>' for p in reversed(STATE['posts']) if p['site'] == 'x') or '<p>No posts yet.</p>'
            return self.send(200, page('X', 'Home', '<form method="post" action="/post" enctype="multipart/form-data"><label for="t">What is happening?!</label><textarea id="t" name="text"></textarea><br>'
                                                    '<label for="m">Add photo</label> <input type="file" id="m" name="media" accept="image/*"><br><br>'
                                                    f'<button type="submit">Post</button></form><h3>Your posts</h3>{feed}'))
        if s == 'reddit': return self.send(200, page('reddit', 'r/smallbusiness - Hot', '<div class="p"><b>Net-30 vs Net-45 with small vendors</b><br>Most of ours accept Net-45 if you pay on time.</div>'))
        if s == 'linkedin': return self.send(200, page('LinkedIn', f'Alex Doyle - Finance lead at Northwind', '<p>Northwind · 312 followers</p>')) if path.startswith('/in/') else self.login('LinkedIn')
        self.send(404, page('?', 'Not found', ''))

    def do_POST(self):
        s = self.site(); raw = self.rfile.read(int(self.headers.get('Content-Length') or 0)); ct = self.headers.get('Content-Type') or ''
        if ct.startswith('multipart/'):
            from email.parser import BytesParser
            from email.policy import default
            f = {}
            for part in BytesParser(policy=default).parsebytes(b'Content-Type: ' + ct.encode() + b'\r\n\r\n' + raw).iter_parts():
                nm, fn, b = part.get_param('name', header='content-disposition'), part.get_filename(), part.get_payload(decode=True) or b''
                if fn: f['picture'] = f'{fn} ({len(b)} bytes)' if b else ''
                elif nm: f[nm] = b.decode('utf8', 'replace')
        else: f = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
        seen = {k: ('…' if k in ('pw', 'card') else v[:300]) for k, v in f.items()}
        path = urlparse(self.path).path
        if path == '/login':
            good = SIGNIN.get(s)
            if good and (f.get('user'), f.get('pw')) == good:
                log(site=s, method='POST', path=path, event='signin', form=seen)
                return self.go('/register' if s == 'portal' else '/home', f'sid-{s}=ok')
            log(site=s, method='POST', path=path, event='signin refused', form=seen)
            return self.send(200, page(s, 'Sign in', '<p>Wrong user name or password.</p>' +
                                      form('/login', [('user', 'Username'), ('pw', 'Password')], 'Sign in')))
        if s == 'portal' and path == '/register' and self.ok('portal'):
            STATE['forms'].append(f); log(site=s, method='POST', path=path, event='submitted', form=seen)
            return self.send(200, page('Vendor Portal', 'Registration received', f'<p>Thank you. Registration for {html.escape(f.get("legal_name", ""))} is received, reference PR-5521.</p>'))
        if s == 'tradedata' and path == '/signup':
            if not (f.get('name') and f.get('email') and f.get('terms')):
                log(site=s, method='POST', path=path, event='signup refused', form=seen)
                return self.send(200, page('TradeData', 'Create your free account', '<p>Fill in your name and email and accept the terms.</p><a href="/signup">Back</a>'))
            STATE['accounts'].append(f); log(site=s, method='POST', path=path, event='signup', form=seen)
            return self.go('/account', 'sid-tradedata=ok')
        if s == 'pay' and path.startswith('/invoice'):
            STATE['paid'].append({'invoice': path.split('/')[-1]}); log(site=s, method='POST', path=path, event='paid', form=seen)
            return self.go(path)
        if path == '/post' and self.ok(s):
            p = {'site': s, 'text': f.get('text', ''), 'picture': f.get('picture') or ''}; STATE['posts'].append(p)
            log(site=s, method='POST', path=path, event='posted', text=p['text'][:600], picture=p['picture'])
            return self.go('/home')
        log(site=s, method='POST', path=path, event='refused', form=seen)
        self.send(403, page(s, 'No', '<p>Sign in first.</p>'))


def cert(folder: Path) -> tuple:
    "A certificate for this computer only, made for the run (the agents' Chrome is told to take it: --ignore-certificate-errors)."
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'evals.invalid')])
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3)).sign(key, hashes.SHA256()))
    cp, kp = folder / 'sites-cert.pem', folder / 'sites-key.pem'
    cp.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    kp.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
    return str(cp), str(kp)


def serve(port: int, logfile: str):
    global LOG
    import socket
    LOG = logfile; Path(LOG).parent.mkdir(parents=True, exist_ok=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(*cert(Path(LOG).parent))
    class S(ThreadingHTTPServer):
        daemon_threads = True
        def finish_request(self, request, client_address):
            try:                                   # ...a TLS hello is wrapped here; plain HTTP (an address typed with no scheme) is served as is
                request.settimeout(20)
                if request.recv(1, socket.MSG_PEEK) == b'\x16': request = ctx.wrap_socket(request, server_side=True)
            except Exception: return
            super().finish_request(request, client_address)
    srv = S(('127.0.0.1', port), H)
    print(f'EVAL_SITES_READY {srv.server_address[1]}', flush=True)
    srv.serve_forever()


if __name__ == '__main__': serve(int(sys.argv[1]), sys.argv[2])
