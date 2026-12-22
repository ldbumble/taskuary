"""The Windows wall (sandbox.py, docs/plans/agent-sandbox.md "Windows: a low-privilege local user").

An agent runs as a local user of its own, `tq-agent-<his user name>`, made once by Set up (the one admin prompt: `python -m
taskuary.sandbox_win install`). Its password is random, made here, and kept DPAPI-sealed under HIS account in Taskuary's home
(wall.key) - inside the home the agent is denied, so it never reads its own key. What it may touch is said in ACEs for its SID alone:
  - his profile: an inheritable Modify grant - it reads and writes everything of his as today (the owner, 2026-12-05);
  - each place of sandbox.policy()['deny'] that exists: an explicit DENY of everything in it, inherited down its tree - an explicit ACE
    outranks the inherited grant, and what is made under it later inherits the deny - and on a denied folder itself a deny of all but
    its attributes and passing through (aces): a path through it to a part allowed back resolves, its listing and files stay shut;
  - each place of policy()['back']: an explicit grant (Modify or read+execute) - explicit outranks the deny it inherits from the home,
    and bypass-traverse lets it open a folder under one it cannot list;
  - the agent home: full control.
A deny place made AFTER Set up (a first ~/.ssh, a rewritten ~/.claude.json) has no ACE of its own yet: mend() checks each place's own
ACEs at every start (one read each) and adds what is missing - as him, who may change the ACL of his own files, no admin.
A start is CreateProcessWithLogonW as that user, suspended, into a job of its own (spawn._OWN), then let go: on a window station and
desktop of its own, so it cannot read his clipboard or send a key or a message to his windows.
"""
import ctypes, ctypes.wintypes as W, os, secrets, subprocess, sys, threading, time
from pathlib import Path

ALL, MODIFY, READ = 0x1F01FF, 0x1301BF, 0x1200A9            # FILE_ALL_ACCESS, Modify, Read & execute
GRANT, DENY, REVOKE = 1, 3, 4                                 # ACCESS_MODE
ENTROPY = b'taskuary-wall'
_LOCK, _KEY, _DESK, LAST = threading.RLock(), {}, {}, {}       # LAST: the last start's facts (ms, desktop, job) - phase 0 and the card read it

def _dll(n): return ctypes.WinDLL(n, use_last_error=True)
def _fail(what): e = ctypes.get_last_error(); return OSError(e, f'{what}: {ctypes.FormatError(e).strip()}', None, e)

def user_name() -> str:
    "The agents' Windows user: tq-agent-<his user name>, cut to Windows' 20 characters, never a character a user name refuses."
    me = os.environ.get('USERNAME') or os.getlogin()
    return ('tq-agent-' + ''.join('-' if c in '"/\\[]:;|=,+*?<>@ ' else c for c in me))[:20]

def _key_file() -> Path:
    from . import config
    return config.home() / 'wall.key'

# --- accounts --------------------------------------------------------------------------------------------------------------------
def _lookup(name: str):
    "The SID of local account `name` as a buffer, asked of Windows; None where no such account is."
    a, name = _dll('advapi32'), f"{os.environ.get('COMPUTERNAME') or '.'}\\{name}"
    n, dn, use = W.DWORD(0), W.DWORD(0), W.DWORD()
    a.LookupAccountNameW(None, name, None, ctypes.byref(n), None, ctypes.byref(dn), ctypes.byref(use))
    if not n.value: return None
    s, dom = ctypes.create_string_buffer(n.value), ctypes.create_unicode_buffer(dn.value + 1)
    return s if a.LookupAccountNameW(None, name, s, ctypes.byref(n), dom, ctypes.byref(dn), ctypes.byref(use)) else None

def sid(name: str = None):
    """The SID of `name` (the agents' user) as a buffer, None where no such account is. The agents' own is asked of Windows once per
    wall.key, as its password is (_key): every start asked twice, though an account is only made again by a Set up, which writes a new key
    (prepare) - and one made again any other way cannot sign in with this key, which drops what is kept (_forget) and starts nothing."""
    if name: return _lookup(name)
    try: k = (user_name(), _key_file().read_bytes())
    except OSError: return _lookup(user_name())                 # ...no key: nothing starts, nothing is kept
    if (got := _KEY.get('sid')) and got[0] == k: return got[1]
    if (s := _lookup(k[0])): _KEY['sid'] = (k, s)
    return s

def _forget():
    "A sign-in Windows refused: the sign-in that went and the account's SID are asked again."
    _KEY.pop('ok', None); _KEY.pop('sid', None)

def sid_str(s) -> str:
    p = W.LPWSTR()
    if not _dll('advapi32').ConvertSidToStringSidW(s, ctypes.byref(p)): raise _fail('ConvertSidToStringSid')
    try: return p.value
    finally: _dll('kernel32').LocalFree(p)

class _UI1(ctypes.Structure):
    _fields_ = [('name', W.LPWSTR), ('pw', W.LPWSTR), ('age', W.DWORD), ('priv', W.DWORD), ('home', W.LPWSTR), ('comment', W.LPWSTR),
                ('flags', W.DWORD), ('script', W.LPWSTR)]

def _make_user(name: str, pw: str):
    "Make local user `name` with password `pw` (admin) - or, where it is already there, give it `pw`."
    n, err = _dll('netapi32'), W.DWORD()
    u = _UI1(name, pw, 0, 1, None, 'Taskuary agents run as this user', 0x1 | 0x40 | 0x10000, None)  # SCRIPT|PASSWD_CANT_CHANGE|DONT_EXPIRE
    rc = n.NetUserAdd(None, 1, ctypes.byref(u), ctypes.byref(err))
    if rc == 2224: rc = n.NetUserSetInfo(None, name, 1003, ctypes.byref(W.LPWSTR(pw)), None)       # NERR_UserExists: a new password
    if rc: raise OSError(rc, f'making the user {name} failed ({rc})')

def _hide(name: str, on: bool = True):
    "Keep it off the sign-in screen (admin)."
    import winreg
    k = r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, k, 0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY) as h:
        if on: winreg.SetValueEx(h, name, 0, winreg.REG_DWORD, 0)
        else:
            try: winreg.DeleteValue(h, name)
            except OSError: pass

# --- the key: DPAPI under his account ---------------------------------------------------------------------------------------------
class _BLOB(ctypes.Structure): _fields_ = [('n', W.DWORD), ('p', ctypes.POINTER(ctypes.c_char))]
def _blob(b: bytes): buf = ctypes.create_string_buffer(b, len(b)); return _BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

def dpapi(data: bytes, seal: bool) -> bytes:
    c = _dll('crypt32')
    (i, ib), (e, eb), o = _blob(data), _blob(ENTROPY), _BLOB()
    f = c.CryptProtectData if seal else c.CryptUnprotectData
    if not f(ctypes.byref(i), 'taskuary wall' if seal else None, ctypes.byref(e), None, None, 0x1, ctypes.byref(o)): raise _fail('DPAPI')
    try: return ctypes.string_at(o.p, o.n)
    finally: _dll('kernel32').LocalFree(o.p)

def _key() -> str:
    "The agents' password, unsealed (kept in memory once read; a new wall.key is read again)."
    f = _key_file(); b = f.read_bytes()
    if _KEY.get('b') != b: _KEY.update(b=b, pw=dpapi(b, False).decode())
    return _KEY['pw']

def _logon_ok(pw: str) -> int:
    "0 where the agents' user signs in with `pw`, else the Windows error (one LogonUser, remembered for this key)."
    if _KEY.get('ok') == pw: return 0
    h = W.HANDLE()
    if not _dll('advapi32').LogonUserW(user_name(), '.', pw, 2, 0, ctypes.byref(h)): return ctypes.get_last_error()   # INTERACTIVE
    _dll('kernel32').CloseHandle(h); _KEY['ok'] = pw
    return 0

def why_not() -> str:
    "'' where an agent can start walled now, else why not in one line."
    # ...nor is it where the agents' user is there but no key is: a user another home's Set up made (a walk's, a second profile's) walls nobody
    # here - that is a wall not set up for this account, with its Set up, never a key that "cannot be read" (the owner's live app, 2026-12-07)
    if not sid() or not _key_file().exists(): return "the wall agents run in is not set up on this computer yet"
    try: pw = _key()
    except (OSError, UnicodeDecodeError): return "the wall's key cannot be read by this account"
    if (e := _logon_ok(pw)): _forget(); return f"the agents' Windows user cannot sign in ({ctypes.FormatError(e).strip()})"
    return ''

# --- ACLs --------------------------------------------------------------------------------------------------------------------------
class _TRUSTEE(ctypes.Structure):
    _fields_ = [('multi', ctypes.c_void_p), ('mop', ctypes.c_int), ('form', ctypes.c_int), ('type', ctypes.c_int), ('name', ctypes.c_void_p)]
class _EA(ctypes.Structure): _fields_ = [('perms', W.DWORD), ('mode', ctypes.c_int), ('inherit', W.DWORD), ('who', _TRUSTEE)]
class _ACE(ctypes.Structure): _fields_ = [('type', ctypes.c_ubyte), ('flags', ctypes.c_ubyte), ('size', W.WORD), ('mask', W.DWORD)]

def _dacl(path):
    "(security descriptor to LocalFree, its DACL) of `path`."
    pd, acl = ctypes.c_void_p(), ctypes.c_void_p()
    rc = _dll('advapi32').GetNamedSecurityInfoW(str(path), 1, 4, None, None, ctypes.byref(acl), None, ctypes.byref(pd))
    if rc: raise OSError(rc, f'reading the ACL of {path}: {ctypes.FormatError(rc).strip()}')
    return pd, acl

# A DENIED FOLDER'S CONTENTS ARE DENIED, NOT THE FOLDER ITSELF (the walled walk, 2026-12-06: DENY ALL on Taskuary's home let the agents' user not
# even stat it, and node stats every folder on the way to one it may reach - home/connectors/... - so Claude's connector died in every walled
# start, "EPERM lstat", and the rest connected 2-5x slower): an inherit-only DENY ALL for everything under it, and on the folder itself a deny of
# all but reading its attributes and passing through it. Its listing, its data and every file in it stay shut; a path through it to a part
# allowed back resolves.
INHERIT, INHERIT_ONLY, ROOT_OK = 3, 0x8, 0x80 | 0x20 | 0x100000    # SUB_CONTAINERS_AND_OBJECTS_INHERIT; FILE_READ_ATTRIBUTES|TRAVERSE|SYNCHRONIZE
def aces(path, mode: int, mask: int) -> list:
    "[(mode, mask, inheritance)] the one place carries for the agents' user - a denied folder two (above), anything else one."
    d = os.path.isdir(path)
    if mode == DENY and d: return [(DENY, ALL, INHERIT | INHERIT_ONLY), (DENY, mask & ~ROOT_OK, 0)]
    return [(mode, mask, INHERIT if d else 0)]

def has(path, s, want: list) -> bool:
    """Does `path` carry, as ACEs of its OWN (not inherited) for SID `s`, each of `want` (aces()): an allow or a deny, inherit-only or not, and
    a deny's exact mask - so a wall set up before (a DENY ALL on the folder itself) is mended to today's shape."""
    got = _own(path, s)
    return all(any(t == (1 if m == DENY else 0) and f == (i & INHERIT_ONLY) and (m != DENY or k == mask) for t, k, f in got) for m, mask, i in want)

def serves(path, s, want: list) -> bool:
    """Does the wall `path` carries already do what `want` (aces()) asks, if not in today's shape - each deny there, shutting at least as much,
    each grant there? Then a start need not wait while it is mended (the owner's live app, 2026-12-08: a narrower deny on Taskuary's home
    held every agent for the minutes Windows took to walk the folder again, under a wall that shut more than the new one)."""
    got = _own(path, s)
    return all(any(t == (1 if m == DENY else 0) and f == (i & INHERIT_ONLY) and k & mask == mask for t, k, f in got) for m, mask, i in want)

def _own(path, s) -> list:
    "[(0 allow | 1 deny, mask, inherit-only bit)] of SID `s`'s ACEs on `path` that are its own, not inherited."
    pd, acl = _dacl(path)
    try: return [(h.type, h.mask, h.flags & INHERIT_ONLY) for _, h, o in _ours(acl, s) if o]
    finally: _dll('kernel32').LocalFree(pd)

def _ours(acl, s):
    "Each ACE of `acl` -> (its pointer, its header, is it SID `s`'s own allow or deny, not inherited)."
    a = _dll('advapi32')
    for i in range(ctypes.cast(acl, ctypes.POINTER(W.WORD))[2] if acl.value else 0):     # ACL header: rev, sbz, size, COUNT
        ace = ctypes.c_void_p()
        if not a.GetAce(acl, i, ctypes.byref(ace)): continue
        h = ctypes.cast(ace, ctypes.POINTER(_ACE)).contents
        yield ace, h, h.type in (0, 1) and not h.flags & 0x10 and bool(a.EqualSid(ctypes.c_void_p(ace.value + 8), s))

def _without(acl, s):
    """A copy of `acl` without SID `s`'s own ACEs - REVOKE takes off only its allows, and SetEntriesInAcl ORs a deny into the one it finds, so a
    deny never narrowed: a wall mended to a new shape kept the old one, and every launch walked the folder again (the owner's live app, 2026-12-08)."""
    a = _dll('advapi32')
    rev, size = ctypes.cast(acl, ctypes.POINTER(ctypes.c_ubyte))[0], ctypes.cast(acl, ctypes.POINTER(W.WORD))[1]
    out = ctypes.create_string_buffer(size)
    if not a.InitializeAcl(out, size, rev): raise _fail('InitializeAcl')
    for ace, h, o in _ours(acl, s):
        if not o and not a.AddAce(out, rev, W.DWORD(0xFFFFFFFF), ace, h.size): raise _fail('AddAce')
    return out

def set_ace(path, s, mode: int, mask: int = 0, walk: bool = True):
    """Put SID `s`'s explicit ACEs on `path` (its earlier ones of ours go first): GRANT or DENY `mask` as aces() shapes it, or REVOKE to only
    take ours off (_without). Windows carries an inheritable change down the tree (that walk is what a big folder costs) - so where what is inherited
    stays as it is (only the folder's own ACE changes), the ACL is written on the folder alone, and nothing under it is walked. `walk` False:
    the folder alone - the uninstall, whose user is deleted next, so what is left under it names nobody; grant_home's own last step. A DENY
    where no grant of ours reached under the folder is its alone too: nothing under it lets the agents in, and a new file takes the deny."""
    a, k = _dll('advapi32'), _dll('kernel32')
    want = aces(path, mode, mask) if mode != REVOKE else []
    (pd, acl), made = _dacl(path), []
    alone = os.path.isdir(path) and (not walk or bool(want) and has(path, s, [x for x in want if x[2] & INHERIT])
                                     or mode == DENY and not _carries(acl, s))
    try:
        if not acl.value and not want: return                                   # ...no DACL: nothing of ours to take off
        acl = _without(acl, s) if acl.value else None
        for m, mk, inh in want:
            ea, new = _EA(mk, m, inh, _TRUSTEE(None, 0, 0, 1, ctypes.cast(s, ctypes.c_void_p))), ctypes.c_void_p()
            if (rc := a.SetEntriesInAclW(1, ctypes.byref(ea), acl, ctypes.byref(new))): raise OSError(rc, f'SetEntriesInAcl {path} ({rc})')
            made.append(new); acl = new
        if alone: return _set_alone(path, pd, acl)
        if (rc := a.SetNamedSecurityInfoW(str(path), 1, 4, None, None, acl, None)):
            raise OSError(rc, f'setting the ACL of {path}: {ctypes.FormatError(rc).strip()}')
    finally:
        for x in (*made, pd): k.LocalFree(x)

def _set_alone(path, pd, acl):
    "`acl` written on `path` itself, keeping its DACL's protected and auto-inherited marks: SetFileSecurity carries nothing down the tree."
    a, sd = _dll('advapi32'), ctypes.create_string_buffer(64)
    ctrl, rev, bits = W.WORD(), W.DWORD(), 0x1000 | 0x0400                     # SE_DACL_PROTECTED | SE_DACL_AUTO_INHERITED
    if not (a.GetSecurityDescriptorControl(pd, ctypes.byref(ctrl), ctypes.byref(rev)) and a.InitializeSecurityDescriptor(sd, 1)
            and a.SetSecurityDescriptorDacl(sd, True, acl, False) and a.SetSecurityDescriptorControl(sd, bits, ctrl.value & bits)
            and a.SetFileSecurityW(str(path), 4, sd)): raise _fail(f'setting the ACL of {path}')

# ...AND A DENIED FOLDER THAT HOLDS ITS WORK FOLDERS IS LISTED, BY NAME ONLY (the real-data audit, 2026-12-08: vitest in a task's own work folder
# died "Cannot read directory ../../../..: Access is denied" - esbuild, vite and tsc read every folder up the tree for their config): the folder
# above a part allowed back may be listed; every file in it, and every other denied place, stays shut
LIST = 0x1                                                     # FILE_LIST_DIRECTORY
def holds(d, policy: dict) -> bool:
    "Does denied place `d` hold a part allowed back?"
    d = os.path.join(os.path.normcase(os.path.abspath(d)), '')
    return any(os.path.normcase(os.path.abspath(b)).startswith(d) for b, _ in policy['back'])

def places(policy: dict) -> list:
    "[(path, mode, mask)] the wall is made of, in the order they go on: his profile, the denies, what comes back, the agent home."
    return [(str(Path.home()), GRANT, MODIFY), *((d, DENY, ALL & ~LIST if holds(d, policy) else ALL) for d in policy['deny']),
            *((b, GRANT, MODIFY if w else READ) for b, w in policy['back']), (policy['home'], GRANT, ALL)]

# NO PLACE MENDED TWICE (a real-data replay, 2026-12-09: two agents started together on a fresh home each read every place as unwalled and
# each walked it - 35 s, "9 place(s) mended" on both): a place is mended under its own lock, looked at again inside it, so a start that came
# while another mended it finds it done and writes nothing - and never waits on a walk of another place. What a start pays when nothing
# changed is the look alone - one small security descriptor per place, no walk; a mend happens only where a place lacks its wall (made
# since, or replaced by a rewrite: his CLI writes ~/.claude.json anew)
_MENDING: dict = {}

def mend_one(p, s, mode: int, mask: int) -> bool:
    "The wall put on place `p` where it is missing, looked at again under that place's lock -> did anything go on."
    with _LOCK: lk = _MENDING.setdefault(os.path.normcase(str(p)), threading.Lock())
    with lk:
        if not os.path.lexists(p) or has(p, s, aces(p, mode, mask)): return False
        if mode == GRANT and os.path.normcase(str(p)) == os.path.normcase(str(Path.home())): grant_home(p, s, mask)
        else: set_ace(p, s, mode, mask)
        return True

# --- his profile's grant, fast (the owner, 2026-12-21: "this is so dumb. no app should take that long ... got to be better way" - "yes do it") --
# One SetNamedSecurityInfo on his profile made Windows stamp the inherited ACE on every file under it, one by one: half an hour on a full one.
# The same ACEs, put on in parallel: the folders near the top written alone with the inherited copy Windows would have made, and each folder
# under them carried down on its own, eight at once. What no agent works in is never walked - its files keep his ACEs only, so it stays shut.
SKIP_HOME = tuple(os.path.normcase(x) for x in (r'AppData\Local\Temp', r'AppData\Local\Packages', r'AppData\Local\CrashDumps',
                                                r'AppData\Local\D3DSCache', r'AppData\Local\Microsoft\Windows\INetCache'))
FAN_DEPTH, FAN_WORKERS, PROTECTED, INHERITED = 3, 8, 0x1000, 0x10

def _protected(pd) -> bool:
    ctrl, rev = W.WORD(), W.DWORD()
    return bool(_dll('advapi32').GetSecurityDescriptorControl(pd, ctypes.byref(ctrl), ctypes.byref(rev)) and ctrl.value & PROTECTED)

def _carries(acl, s) -> bool:
    "Does `acl` hold an ACE of SID `s` it inherited?"
    a = _dll('advapi32')
    for i in range(ctypes.cast(acl, ctypes.POINTER(W.WORD))[2] if acl.value else 0):
        ace = ctypes.c_void_p()
        if a.GetAce(acl, i, ctypes.byref(ace)):
            h = ctypes.cast(ace, ctypes.POINTER(_ACE)).contents
            if h.type in (0, 1) and h.flags & INHERITED and a.EqualSid(ctypes.c_void_p(ace.value + 8), s): return True
    return False

def inherits(path, s) -> bool:
    "Does `path` carry an ACE of `s` handed down to it - a grant that reached under it?"
    pd, acl = _dacl(path)
    try: return _carries(acl, s)
    finally: _dll('kernel32').LocalFree(pd)

def _hand_down(path, s, mask, folder: bool):
    "`path` given the ACE its folder hands down - inherited, as Windows writes it - on itself alone; a protected ACL inherits nothing."
    a, k = _dll('advapi32'), _dll('kernel32')
    pd, acl = _dacl(path)
    try:
        if _protected(pd) or _carries(acl, s): return
        rev, size = ctypes.cast(acl, ctypes.POINTER(ctypes.c_ubyte))[0] if acl.value else 2, ctypes.cast(acl, ctypes.POINTER(W.WORD))[1] if acl.value else 8
        out = ctypes.create_string_buffer(size + 16 + a.GetLengthSid(s))
        if not a.InitializeAcl(out, len(out), max(rev, 2)): raise _fail('InitializeAcl')
        for i in range(ctypes.cast(acl, ctypes.POINTER(W.WORD))[2] if acl.value else 0):
            ace = ctypes.c_void_p()
            if a.GetAce(acl, i, ctypes.byref(ace)) and not a.AddAce(out, max(rev, 2), W.DWORD(0xFFFFFFFF), ace, ctypes.cast(ace, ctypes.POINTER(_ACE)).contents.size):
                raise _fail('AddAce')
        if not a.AddAccessAllowedAceEx(out, max(rev, 2), INHERITED | (INHERIT if folder else 0), mask, s): raise _fail('AddAccessAllowedAceEx')
        _set_alone(path, pd, out)
    finally: k.LocalFree(pd)

def _carry_down(path):
    "`path` and everything under it take again what its folder hands down (Windows' own walk, of this one folder)."
    a, k = _dll('advapi32'), _dll('kernel32')
    pd, acl = _dacl(path)
    try:
        if _protected(pd): return
        if (rc := a.SetNamedSecurityInfoW(str(path), 1, 4 | 0x20000000, None, None, acl, None)): _log(f'the wall did not reach under {path} ({rc})')
    finally: k.LocalFree(pd)

def _branches(d) -> bool:
    "Is folder `d` worth opening by hand - several folders in it to carry down side by side, and few files of its own (each one a call here)?"
    n = f = 0
    try:
        with os.scandir(d) as it:
            for e in it:
                if e.is_dir(follow_symlinks=False): n += 1
                else: f += 1
                if f > 32: return False
    except OSError: return False
    return n >= 2

def grant_home(home, s, mask):
    """His profile's grant (places' first): every folder within FAN_DEPTH of it handed the inherited ACE alone, the folders under those carried
    down side by side - and the profile's own ACE last, so a walk cut short is done again at the next launch (has() reads the profile alone)."""
    from concurrent.futures import ThreadPoolExecutor
    from . import sandbox
    home, leaves, level = str(home), [], [str(home)]
    for depth in range(FAN_DEPTH, -1, -1):
        nxt = []
        for d in level:
            try: it = list(os.scandir(d))
            except OSError: continue
            for e in it:
                rel = os.path.normcase(os.path.relpath(e.path, home))
                if any(rel == x or rel.startswith(x + os.sep) for x in SKIP_HOME): continue
                try: st = e.stat(follow_symlinks=False)
                except OSError: continue
                if getattr(st, 'st_file_attributes', 0) & 0x400: continue      # a junction or link: what it leads to is walked where it is
                folder = e.is_dir(follow_symlinks=False)
                # ...a folder with an ACE of ours of its own (a denied place, one he let agents into) is Windows' to carry down: what it hands
                # down besides - a deny - must reach every file under it with the grant, never the grant alone
                # ...A FOLDER WINDOWS WILL NOT SHOW US IS LEFT AS IT IS, never the whole grant (his live app, 2026-12-21: an admin-only folder under
                # AppData - its ACL "Access is denied" - stopped his profile's grant, and every start after it): it keeps his ACEs, so stays shut
                try:
                    if folder and (not depth or _own(e.path, s) or not _branches(e.path)): leaves.append(e.path); continue
                    _hand_down(e.path, s, mask, folder)
                except OSError as x: _log(f'the wall did not reach {e.path} - {x}'); continue
                if folder: nxt.append(e.path)
        level = nxt
    def carry(p):
        sandbox.BUILD['at'] = p
        try: _carry_down(p)
        except OSError as x: _log(f'the wall did not reach under {p} - {x}')
    # ...a folder right under the profile takes what the profile hands down, so it is carried once the profile carries its ACE
    top = [p for p in leaves if os.path.normcase(os.path.dirname(p)) == os.path.normcase(home)]
    with ThreadPoolExecutor(FAN_WORKERS) as ex: list(ex.map(carry, [p for p in leaves if p not in top]))
    set_ace(home, s, GRANT, mask, walk=False)
    with ThreadPoolExecutor(FAN_WORKERS) as ex: list(ex.map(carry, top))

def mend(policy: dict, s=None) -> list:
    """Put on each ACE the wall is missing on a place that exists now - at Set up, and at every start for what was made since (never one build()
    is still mending in an older shape that already serves: it is on it). Returns what went on. HIS PROFILE'S GRANT IS NEVER A START'S: it is
    reach, not the wall, and a walk of his files - where it is missing, build() is set going behind (his live app, 2026-12-21: each start ran
    it itself, and failed on it)."""
    s, skip, home = s or sid(), set(GOING), os.path.normcase(str(Path.home()))
    out = []
    for p, mode, mask in places(policy):
        if p in skip or not os.path.lexists(p) or has(p, s, aces(p, mode, mask)): continue
        if os.path.normcase(p) == home: build(policy); continue
        # ...A FOLDER THAT CANNOT BE OPENED TO THE AGENTS STOPS ONLY WHAT RUNS FROM IT (a review of 2026-12-21: one AI CLI's folder Windows
        # would not let us change refused every start, of every AI): a grant is reach, and what needs it says so when it starts. A deny that
        # cannot go on is the wall itself - every start stops on it
        try:
            if mend_one(p, s, mode, mask): out.append(p)
        except OSError as e:
            if mode == DENY: raise
            _log(f'{p} could not be opened to the agents - {e}; what runs from it will not start')
    return out

_BUILD, GOING = threading.Lock(), set()       # GOING: the places build() is still mending in an older shape that already serves - a start leaves them to it

def build(policy: dict = None, then=None, background: bool = True, rest: bool = True) -> bool:
    """Every ACE the wall is missing put on, in a thread of its own, as HIM - he may change the ACL of his own files, no admin. Windows walks
    every file under a place to carry an inherited ACE, many minutes on a large profile: what starts wait on goes at full speed, the mends of
    an older shape behind it at background CPU and disk priority, never stopping the machine. Starts meanwhile wait (popen); `then()` once it is done. False where one is already going. `background` False: at
    full speed - the installer, where he waits on it. `rest` False: only what starts wait on (the installer: seconds, never his profile's walk).
    BUILD['at']: the place it is on."""
    if not _BUILD.acquire(blocking=False): return False
    from . import sandbox
    BUILD = sandbox.BUILD
    def go():
        k, low = _dll('kernel32'), False; me = k.GetCurrentThread()
        try:
            pol, s = policy or sandbox.policy(), sid()
            todo = [x for x in places(pol) if os.path.lexists(x[0]) and not has(x[0], s, aces(*x))]
            # ...starts wait only for a place the wall does not yet do its work on, and those go first; a place already walled in an older
            # shape is mended behind them while agents run. HIS PROFILE'S GRANT NEVER HOLDS A START (the owner, 2026-12-21: "no app should take
            # that long to install. It has to be 30 seconds max"): it is reach, not the wall - Windows stamps it on every file under his profile,
            # half an hour on a full one - so it goes behind, and until it is on an agent is refused his files, never let into a secret
            home = os.path.normcase(str(Path.home()))
            wait = [x for x in todo if os.path.normcase(x[0]) != home and not serves(x[0], s, aces(*x))]
            BUILD.update(of=len(wait), left=len(wait)); GOING.update(x[0] for x in todo if x not in wait)
            behind = [x for x in todo if x not in wait] if rest else []
            BUILD.update(behind=len(behind), behind_of=len(behind))
            for x in wait + behind:
                # ...WHAT A START WAITS ON GOES AT FULL SPEED (the owner, 2026-12-21: "it's taking forever ... any way to speed up"): Windows'
                # background disk priority made the walk he sat waiting on many times slower; only the mends behind it go low
                if background and not low and x not in wait: k.SetThreadPriority(me, 0x00010000); low = True     # THREAD_MODE_BACKGROUND_BEGIN
                BUILD['at'] = x[0]
                try: mend_one(x[0], s, *x[1:])
                except Exception as e: _log(f'the wall could not go on {x[0]} - {e}; the next start tries it again')
                if x in wait: BUILD['left'] -= 1
                else: BUILD['behind'] -= 1
                GOING.discard(x[0])
            if then: then()
        except Exception as e: _log(f'the wall was not put on: {e}')
        finally:
            BUILD.update(left=0, at='', behind=0, behind_of=0); GOING.clear(); _BUILD.release()
            if low: k.SetThreadPriority(me, 0x00020000)                              # THREAD_MODE_BACKGROUND_END
    threading.Thread(target=go, daemon=True, name='wall-build').start()
    return True

def _log(m):
    from loguru import logger
    logger.warning(m)

def grant(path, write: bool = False):
    "Open `path` to the agents (a folder he let them into, sandboxsetup.let_in): read+execute, or Modify - inherited down its tree."
    set_ace(path, sid(), GRANT, MODIFY if write else READ)

def revoke(path):
    "Take the agents' own ACEs off `path` again (his take-back, sandboxsetup.take_back)."
    set_ace(path, sid(), REVOKE)

# --- Set up: prepare (as him), install / uninstall (admin) ----------------------------------------------------------------------------
def prepare() -> list:
    """Before Set up's elevated install, as HIM: a new password, sealed by DPAPI for HIS account in wall.key (an elevated helper may run as
    another admin, whose seal he could not open) and handed to the install in wall.new, which it reads and deletes - beside config.toml's
    tokens, in the home no agent reads. Returns the install's arguments, after `-m taskuary.sandbox_win`: whatever account the elevated
    process runs as, it walls HIS user name, profile, home and agent home."""
    from . import config, sandbox
    pw = secrets.token_urlsafe(24) + 'aA1-'                          # ...every class a password policy may ask for
    _key_file().write_bytes(dpapi(pw.encode(), True)); (config.home() / 'wall.new').write_text(pw, encoding='utf-8'); _KEY.clear()
    return ['install', '--user', os.environ.get('USERNAME') or os.getlogin(), '--profile', str(Path.home()), '--home', str(config.home()),
            '--agent-home', str(sandbox.agent_home())]

def install(policy: dict = None, pw: str = None) -> dict:
    """Set up (elevated): the user with the password prepare() left in wall.new (read and deleted), off the sign-in screen, and the ACLs.
    Again on a machine where it is set up: a new password, and only the ACEs missing."""
    from . import config, sandbox
    policy, name, t = policy or sandbox.policy(), user_name(), time.monotonic()
    if pw is None:
        f = config.home() / 'wall.new'
        try: pw = f.read_text(encoding='utf-8').strip()
        finally: f.unlink(missing_ok=True)
    _make_user(name, pw); _hide(name)
    for p in (policy['home'], *(b for b, w in policy['back'] if w)): Path(p).mkdir(parents=True, exist_ok=True)
    s = sid(name)
    # ...only its own home here: his places he may change himself, and the app puts them on in the background (build) - done here, at the
    # admin prompt, Windows walked his whole profile at full priority for 26 minutes and the machine stood still (2026-12-07)
    acl_t, h, done = time.monotonic(), policy['home'], []
    if not has(h, s, aces(h, GRANT, ALL)): set_ace(h, s, GRANT, ALL); done.append(h)
    # ...and its first sign-in now, which makes its Windows profile (~10 s on a runner): his first walled start would wait for it
    k, w = _dll('kernel32'), time.monotonic()
    pi = logon_start(f'"{os.environ.get("COMSPEC", "cmd.exe")}" /c exit', pw, cwd=policy['home'], flags=0x08000000)
    k.ResumeThread(W.HANDLE(pi.ht)); k.WaitForSingleObject(W.HANDLE(pi.hp), 60000); k.CloseHandle(W.HANDLE(pi.ht)); k.CloseHandle(W.HANDLE(pi.hp))
    return {'user': name, 'sid': sid_str(s), 'acl': done, 'acl_secs': round(w - acl_t, 2), 'profile_secs': round(time.monotonic() - w, 2),
            'secs': round(time.monotonic() - t, 2)}

def uninstall(policy: dict = None) -> dict:
    "Take it all back (elevated): our ACEs off every place, the user and its profile gone, the key deleted."
    from . import sandbox
    policy, name = policy or sandbox.policy(), user_name()
    if (s := sid(name)):
        # ...EACH PLACE'S OWN ACE ONLY, NEVER A WALK (a fresh-machine uninstall, 2026-12-21: past his admin yes it stood at "Uninstalling
        # Taskuary..." - taking the profile's inherited ACE back rewrote every file of his profile): the user goes next, and an ACE left on a
        # file under it names a SID nobody has any more
        for p, *_ in places(policy):
            if os.path.lexists(p):
                try: set_ace(p, s, REVOKE, walk=False)
                except OSError: pass
        ss = sid_str(s)
        _dll('netapi32').NetUserDel(None, name)
        _dll('userenv').DeleteProfileW(ss, None, None)
    _hide(name, False)
    _key_file().unlink(missing_ok=True); _KEY.clear()
    return {'user': name, 'removed': bool(s)}

# --- the desktop -------------------------------------------------------------------------------------------------------------------
class _SA(ctypes.Structure): _fields_ = [('n', W.DWORD), ('sd', ctypes.c_void_p), ('inherit', W.BOOL)]

def desktop(s) -> str:
    """'<station>\\default': a window station and desktop of the agents' own, made once per process and held open here - its own
    clipboard, no key or message reaches his windows. '' where Windows refused it: the start is then on his desktop (LAST['desktop_why']).
    Made for THIS user: one made again (uninstalled, then set up) is a new SID the old desktop does not let in, and every program of its
    that loads user32 then fails to start ("DLL initialization routine failed" - the proof's second install) - so it gets its own."""
    with _LOCK:
        me = sid_str(s)
        if _DESK.get('sid') == me: return _DESK['name']
        u, a = _dll('user32'), _dll('advapi32')
        for f in (u.CreateWindowStationW, u.GetProcessWindowStation, u.CreateDesktopW): f.restype = W.HANDLE
        sd = ctypes.c_void_p()
        try:
            if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(f'D:(A;;GA;;;SY)(A;;GA;;;OW)(A;;GA;;;{me})', 1,
                                                                          ctypes.byref(sd), None): raise _fail('security descriptor')
            sa, name = _SA(ctypes.sizeof(_SA), sd, False), f"tq-agent-{os.getpid()}-{me.rsplit('-', 1)[-1]}"
            if not (ws := u.CreateWindowStationW(name, 0, 0x37F, ctypes.byref(sa))): raise _fail('CreateWindowStation')
            old = u.GetProcessWindowStation()
            # ...a desktop is made in the CALLING process's station: ours for the one call, then back
            if not u.SetProcessWindowStation(W.HANDLE(ws)): raise _fail('SetProcessWindowStation')
            try: dk = u.CreateDesktopW('default', None, None, 0, 0x10000000, ctypes.byref(sa))
            finally: u.SetProcessWindowStation(W.HANDLE(old))
            if not dk: raise _fail('CreateDesktop')
            _DESK.update(sid=me, name=f'{name}\\default', h=(ws, dk), why='')
        except OSError as e: _DESK.update(sid=me, name='', why=str(e))
        return _DESK['name']

# --- the start ---------------------------------------------------------------------------------------------------------------------
class _SI(ctypes.Structure):
    _fields_ = [('cb', W.DWORD), ('res', W.LPWSTR), ('desktop', W.LPWSTR), ('title', W.LPWSTR), *((n, W.DWORD) for n in 'x y w h cx cy fill flags'.split()),
                ('show', W.WORD), ('cb2', W.WORD), ('res2', ctypes.c_void_p), ('stdin', W.HANDLE), ('stdout', W.HANDLE), ('stderr', W.HANDLE)]
class _PI(ctypes.Structure): _fields_ = [('hp', W.HANDLE), ('ht', W.HANDLE), ('pid', W.DWORD), ('tid', W.DWORD)]

def env_block(env: dict):
    "A CREATE_UNICODE_ENVIRONMENT block, sorted as Windows keeps one."
    return ctypes.create_unicode_buffer(''.join(f'{k}={v}\0' for k, v in sorted(env.items(), key=lambda kv: kv[0].upper())) + '\0')

def logon_start(cmd: str, pw: str, env: dict = None, cwd=None, flags: int = 0, desk: str = None, std=None, app=None, si=None) -> _PI:
    """CreateProcessWithLogonW as the agents' user, with its profile: `std` (in, out, err) handles become its stdio. Suspended: the
    caller puts it in a job, then lets it go. A flag Windows refuses for this road (CREATE_NO_WINDOW on some builds) is dropped once."""
    a = _dll('advapi32')
    if si is None:
        si = _SI(); si.cb = ctypes.sizeof(_SI); si.desktop = desk or None
        if std: si.flags |= 0x100; si.stdin, si.stdout, si.stderr = std
    pi, blk = _PI(), env_block(env) if env is not None else None
    t = time.monotonic()
    for f in dict.fromkeys((flags | 0x400 | 0x4, (flags | 0x400 | 0x4) & ~0x08000000)):
        if a.CreateProcessWithLogonW(user_name(), '.', pw, 1, app, ctypes.create_unicode_buffer(cmd), f, blk, str(cwd) if cwd else None,
                                     ctypes.byref(si), ctypes.byref(pi)): break
        if ctypes.get_last_error() != 87: raise _fail('starting as the agents\' user')
    else: raise _fail('starting as the agents\' user')
    LAST.update(ms=round((time.monotonic() - t) * 1000), flags=f)
    return pi

# A COMMAND LINE PAST 1024 CHARACTERS NEVER STARTS AS THE AGENTS' USER: CreateProcessWithLogonW refuses it, error 87 "The parameter is
# incorrect" (the owner's live task, 2026-12-08: a Codex pane opened with its task as its prompt could not start, and the fresh conversation
# meant to carry his line never opened). Such a start runs a short one of ours instead, as that user, which starts the real line from the
# environment (run_carried) - CreateProcess's own limit, 32767, is the one that holds then.
LOGON_MAX = 1024
def carried(cmd: str, env: dict) -> tuple:
    "(command line, environment) a start as the agents' user takes for `cmd`: itself where it fits, else ours carrying it."
    if len(cmd) < LOGON_MAX: return cmd, env
    return subprocess.list2cmdline([sys.executable, '-m', 'taskuary.sandbox_win', 'carry']), {**env, 'TASKUARY_CARRIED': cmd}

def run_carried() -> int:
    "The carried command line (carried), with this process's stdio, as this user: its exit code."
    def ok(fd):
        try: os.fstat(fd); return True
        except OSError: return False
    return subprocess.call(os.environ.pop('TASKUARY_CARRIED'), **{k: fd for k, fd in (('stdin', 0), ('stdout', 1), ('stderr', 2)) if ok(fd)})

class Walled(subprocess.Popen):
    "A Popen whose child runs as the agents' user, in a job of its own (spawn._OWN): pipes, wait, poll, kill and pid as any Popen."
    def __init__(self, args, wall: dict, **kw): self._wall = wall; super().__init__(args, **kw)

    def _execute_child(self, args, executable, preexec_fn, close_fds, pass_fds, cwd, env, startupinfo, creationflags, shell,
                       p2cread, p2cwrite, c2pread, c2pwrite, errread, errwrite, *_):
        from . import spawn
        k = _dll('kernel32')
        cmd = args if isinstance(args, str) else subprocess.list2cmdline(args)
        if shell: cmd = f'{os.environ.get("COMSPEC", "cmd.exe")} /c "{cmd}"'
        cmd, env = carried(cmd, env if env is not None else dict(os.environ)) if executable is None else (cmd, env)
        std = None if -1 in (p2cread, c2pwrite, errwrite) else (int(p2cread), int(c2pwrite), int(errwrite))
        try: pi = logon_start(cmd, self._wall['pw'], env if env is not None else dict(os.environ), cwd, creationflags, self._wall['desk'], std, executable)
        finally: self._close_pipe_fds(p2cread, p2cwrite, c2pread, c2pwrite, errread, errwrite)
        hp, ht, inside = W.HANDLE(pi.hp), W.HANDLE(pi.ht), W.BOOL()
        k.IsProcessInJob(hp, None, ctypes.byref(inside))
        job = spawn._new_job()
        if not (job and k.AssignProcessToJobObject(W.HANDLE(job), hp)):
            e = _fail('its job'); k.TerminateProcess(hp, 1); k.CloseHandle(ht); k.CloseHandle(hp)
            if job: k.CloseHandle(W.HANDLE(job))
            from .sandbox import WallError
            raise WallError(f'a walled agent could not be put in a job of ours: {e}')
        LAST.update(in_seclogon_job=bool(inside.value), job='own')
        k.ResumeThread(ht); k.CloseHandle(ht)
        self._child_created, self._handle, self.pid = True, subprocess.Handle(pi.hp), pi.pid
        spawn._OWN[pi.pid] = job

def _prune():
    "Close the jobs of walled agents whose every process has ended."
    from . import spawn
    for pid, j in list(spawn._OWN.items()):
        if not spawn.job_pids(j): spawn._OWN.pop(pid, None); _dll('kernel32').CloseHandle(W.HANDLE(j))

def stands(policy: dict, s=None) -> None:
    """The wall on every place it is made of now, one made since mended - asked before each start (popen), and before a process started ahead
    is handed its task (sandbox.stands). WallError while it is still going on his folders, or where it could not be checked."""
    from . import sandbox
    t = time.monotonic()
    if (b := sandbox.building()): raise sandbox.WallError(b)
    try: LAST['mended'] = mend(policy, s or sid())
    except OSError as e: raise sandbox.WallError(f'the wall could not be checked: {e}')
    LAST['mend_ms'] = round((time.monotonic() - t) * 1000)

def popen(argv, policy: dict, task=None, **kw):
    "Start `argv` as the agents' user, behind the wall (sandbox.popen calls this once why_not() said ''). kw as subprocess.Popen takes."
    from . import spawn
    from .sandbox import WallError
    s = sid(); stands(policy, s)
    kw.pop('outlive', None); _prune()
    # ...the environment as sandbox.walled_env made it
    kw.update(env=spawn.env_for(dict(os.environ if kw.get('env') is None else kw['env'])), cwd=spawn.cwd_for(kw.get('cwd') or policy['home']),
              creationflags=kw.get('creationflags', 0) | 0x08000000)
    desk = desktop(s); LAST.update(desktop=desk or 'winsta0\\default', desktop_why=_DESK.get('why', ''))
    try:
        with spawn.clean_dll_dir(): return Walled(argv, {'pw': _key(), 'desk': desk}, **kw)
    except WallError: raise
    except OSError as e:
        if e.winerror in (1326, 1385, 1909, 1330, 1331): _forget(); raise WallError(f"the agents' Windows user cannot sign in: {e.strerror}")
        raise

def main(argv) -> int:
    """`install|uninstall --user <his name> --profile <his profile> --home <Taskuary's home> --agent-home <path>` (prepare() writes it):
    his places, never the elevated process's own (it may be another admin's). Prints one JSON line; 0 when done. `carry`: run_carried."""
    import argparse, json
    if argv[:1] == ['carry']: return run_carried()
    ap = argparse.ArgumentParser(prog='python -m taskuary.sandbox_win')
    ap.add_argument('act', choices=('install', 'uninstall'))
    for o in ('--user', '--profile', '--home', '--agent-home'): ap.add_argument(o, required=True)
    a = ap.parse_args(argv)
    os.environ.update(USERNAME=a.user, USERPROFILE=a.profile, HOME=a.profile, TASKUARY_HOME=a.home, TASKUARY_AGENT_HOME=a.agent_home)
    try: print(json.dumps((install if a.act == 'install' else uninstall)())); return 0
    except OSError as e: print(json.dumps({'error': str(e)})); return 1

if __name__ == '__main__': sys.exit(main(sys.argv[1:]) if os.name == 'nt' else 'the Windows wall is Windows only')
