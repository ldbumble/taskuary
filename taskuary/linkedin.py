"""LinkedIn as a Taskuary connection: read who you are, and publish to your own feed.

WHY THIS IS A TOOL AND NOT A CHANNEL. Nothing comes IN from LinkedIn here - there is no inbound
triage, no thread, nobody to reply to. The only verb is "publish", which makes this the same
shape as the QuickBooks bill: an agent drafts it, the card's scope refuses to let the agent send
it, and the owner approves the proposal on the task. `linkedin_post` is a `write` on a card that
ships at `read` (scopes.DEFAULT_SCOPE), so a post reaching the feed is always a click of yours.

THE TWO DOORS TO w_member_social, because picking the wrong one is weeks of your life:

  Share on LinkedIn   consumer, SELF-SERVE. Add the product under My Apps -> Products and the
                      scope is granted. No review. Posts to the authenticated member's own feed,
                      which is the whole of what this card does.
  Community Management  registered legal entity, verified business email, a narrated screencast
                      per use case, and rejection is terminal for that app - you must make a new
                      one. This is the door for posting as an ORGANISATION. We do not use it.

CREDENTIALS ARE A SIGN-IN, not a pasted token. LinkedIn has no device-code flow, so the choice is
a redirect listener or making the owner fetch a token by hand from the app's own portal. Taskuary
already serves a local port, so it takes the redirect: the card holds the app's client id and
secret, Connect opens LinkedIn's consent screen, and the code comes back to
/api/linkedin/callback - the same road QuickBooks and Zoho Invoice take, down to the one-time
state that proves the callback answers a Connect we actually started.

The access token that arrives IS the card's secret. It lasts 60 days, so the card keeps its expiry
and says how long is left rather than waiting for a 401 to explain itself. LinkedIn grants a
refresh token only to approved apps; when one arrives it is kept and spent automatically, and when
one does not, reconnecting is a button rather than a trip back to the portal.

THE AUTHOR URN is not something a person can paste from memory: it is `urn:li:person:{sub}` where
`sub` comes from the OIDC userinfo endpoint. `linkedin_me` fetches it, and `linkedin_post` calls
that itself rather than making the owner find it - a card that needs a hand-copied opaque id is a
card nobody sets up twice.
"""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import requests

API = 'https://api.linkedin.com'
# LinkedIn versions its REST surface by month and rejects a call with no version header. This is
# a floor, not a pin: they accept recent versions, and the card can override it.
VERSION = '202609'
TIMEOUT = 30


def _headers(cfg):
    token = (cfg.get('token') or cfg.get('secret') or '').strip()
    if not token:
        from .connectorcatalog import not_signed_in
        raise RuntimeError(not_signed_in('linkedin'))
    return {'Authorization': f'Bearer {token}',
            'LinkedIn-Version': str(cfg.get('version') or VERSION),
            'X-Restli-Protocol-Version': '2.0.0',
            'Content-Type': 'application/json'}


def _fail(r):
    """LinkedIn's errors are readable; pass them through rather than a status code alone."""
    try:
        body = r.json()
        said = body.get('message') or body.get('error_description') or json.dumps(body)[:300]
    except ValueError:
        said = (r.text or '')[:300]
    # ...with the status it answered, as a fact on the failure (proposals.passing reads it: a 5xx or a 429 is worth his second try, a 400 is not)
    e = RuntimeError(f'LinkedIn refused the token ({r.status_code}): {said}. '
                     'Check the token has not expired (they last 60 days) and that the app '
                     'has the Share on LinkedIn product added, which grants w_member_social.'
                     if r.status_code in (401, 403) else f'LinkedIn returned {r.status_code}: {said}')
    e.status = r.status_code
    raise e


# TWO self-serve products, not one, and this is what stops a first sign-in dead:
#
#   Share on LinkedIn                          -> w_member_social        (the post)
#   Sign In with LinkedIn using OpenID Connect  -> openid, profile, email (who is posting)
#
# An app holding only the first is refused at the CONSENT screen with "Scope openid is not
# authorized for your application" - before any code is issued, so nothing here can catch it
# (2026-09-22). Both are added from the app's Products tab and granted immediately; neither is
# the reviewed Community Management door, where a rejection is terminal for that app.
#
# All four are needed. A post's author is `urn:li:person:{sub}` and `sub` comes from the OIDC
# userinfo endpoint, so without openid there is nobody to author the post as.
SCOPES = 'openid profile email w_member_social'


def missing_product_hint(said: str) -> str:
    """The fix, when LinkedIn's refusal is really a product the app has not added.

    Their wording - "Scope X is not authorized for your application" - reads as "ask whoever
    administers this", which sends the owner looking for permission they already have. It is a
    checkbox on their own app.
    """
    low = str(said or '').lower()
    if 'not authorized for your application' not in low: return ''
    which = ('Sign In with LinkedIn using OpenID Connect' if any(w in low for w in ('openid', 'profile', 'email'))
             else 'Share on LinkedIn' if 'w_member_social' in low else '')
    return ('Add the ' + (f'"{which}" product' if which else 'missing product')
            + ' on the app\'s Products tab at developer.linkedin.com/apps - it is self-serve and '
              'granted immediately - then press Sign in again. This card needs BOTH "Share on '
              'LinkedIn" and "Sign In with LinkedIn using OpenID Connect".')
AUTH = 'https://www.linkedin.com/oauth/v2'


class LinkedInError(RuntimeError): pass


def connection(store, connector_id=None) -> dict:
    """The card as a cfg the OAuth helpers can write back through - `_store`/`_cid` are the handle
    _save needs, the same shape zoho.connection carries."""
    from .reports import _card, _connector
    cfg = _card(store, 'linkedin', 'token', connector_id)
    c = _connector(store, 'linkedin', connector_id)
    return {**cfg, '_store': store, '_cid': (c or {}).get('ConnectorId')}


def redirect_uri(server_cfg: dict) -> str:
    """Where LinkedIn sends the code back. It must be registered on the app's Auth tab EXACTLY,
    so the card shows this string rather than describing it."""
    return f"http://localhost:{server_cfg.get('port') or 7787}/api/linkedin/callback"


def authorize_url(cfg: dict, redirect: str, state: str) -> str:
    if not cfg.get('client_id'):
        raise LinkedInError('add the Client ID and Client Secret from developer.linkedin.com first')
    return AUTH + '/authorization?' + urlencode({
        'response_type': 'code', 'client_id': cfg['client_id'],
        'redirect_uri': redirect, 'state': state, 'scope': SCOPES})


def _save(cfg, token=None, **values):
    store, cid = cfg.get('_store'), cfg.get('_cid')
    if not (store and cid): return
    row = store.get_connector(cid) or {}
    conf = json.loads(row.get('ConfigJson') or '{}'); conf.update({k: v for k, v in values.items() if v})
    body = {'ConnectorId': cid, 'ConfigJson': json.dumps(conf)}
    if token: body['Secret'] = token; cfg['token'] = token
    store.save_connector(body, 'linkedin')
    cfg.update(conf)


def exchange_code(cfg: dict, code: str, redirect: str) -> dict:
    """The code for a token, once. LinkedIn answers 200 with an `error` field for some failures
    rather than a 4xx, so the body is read either way - trusting the status alone stores an empty
    token and the card then says it is connected."""
    r = requests.post(AUTH + '/accessToken', timeout=TIMEOUT,
                      headers={'Content-Type': 'application/x-www-form-urlencoded'},
                      data={'grant_type': 'authorization_code', 'code': code, 'redirect_uri': redirect,
                            'client_id': cfg.get('client_id'), 'client_secret': cfg.get('client_secret')})
    try: j = r.json()
    except ValueError: j = {}
    if r.status_code != 200 or j.get('error') or not j.get('access_token'):
        said = j.get('error_description') or j.get('error') or (r.text or '')[:240]
        raise LinkedInError(f'LinkedIn refused the code ({r.status_code}): {said}')
    expires = int(j.get('expires_in') or 0)
    _save(cfg, j['access_token'],
          expires_at=(datetime.now(timezone.utc) + timedelta(seconds=expires)).isoformat() if expires else '',
          refresh_token=j.get('refresh_token') or '')
    return j


def days_left(cfg: dict):
    """How long this token has, or None when nothing said. A card that goes quiet after 60 days is
    a card the owner reconnects at the worst possible moment."""
    at = str(cfg.get('expires_at') or '').strip()
    if not at: return None
    try: return max(0, (datetime.fromisoformat(at) - datetime.now(timezone.utc)).days)
    except ValueError: return None


def whoami(cfg) -> dict:
    """The signed-in member, and the urn a post has to be authored by."""
    r = requests.get(f'{API}/v2/userinfo', headers=_headers(cfg), timeout=TIMEOUT)
    if not r.ok: _fail(r)
    me = r.json()
    return {'sub': me.get('sub'), 'name': me.get('name'), 'email': me.get('email'),
            'author': f"urn:li:person:{me.get('sub')}" if me.get('sub') else None}


def run_linkedin_me(cfg):
    me = whoami(cfg)
    return {'rows': [me], 'columns': ['sub', 'name', 'email', 'author']}


POLL_DURATIONS = ('ONE_DAY', 'THREE_DAYS', 'SEVEN_DAYS', 'FOURTEEN_DAYS')


def poll_fields(poll):
    """Expand the agent's poll into the editable, individually reviewed card fields."""
    if not isinstance(poll, dict) or set(poll) - {'question', 'options', 'duration'}:
        raise ValueError('A LinkedIn poll needs question, options and optionally duration.')
    options = poll.get('options')
    if not isinstance(options, list) or not 2 <= len(options) <= 4 or not all(isinstance(x, str) and x.strip() for x in options):
        raise ValueError('Give two to four nonempty poll options.')
    fields = {'poll_question': poll.get('question'), 'poll_duration': poll.get('duration', 'SEVEN_DAYS'),
              **{f'poll_option_{i}': x.strip() for i, x in enumerate(options, 1)}}
    poll_content(fields)
    return fields


def poll_content(cfg):
    """Validate again after owner edits, before any upload or network request."""
    keys = {k for k in cfg if k == 'poll' or k.startswith('poll_')}
    if not keys: return None
    options = [f'poll_option_{i}' for i in range(1, 5)]
    if keys - {'poll_question', 'poll_duration', *options} or any(not isinstance(cfg[k], str) for k in keys):
        raise ValueError('Invalid LinkedIn poll fields.')
    if any(cfg.get(k) for k in ('image', 'image_path', 'media', 'alt')):
        raise ValueError('A LinkedIn poll cannot include a picture or video.')
    question = cfg.get('poll_question', '').strip()
    if not 1 <= len(question) <= 140: raise ValueError('A poll question needs 1 to 140 characters.')
    choices = [cfg.get(k, '').strip() for k in options]
    while choices and not choices[-1]: choices.pop()
    if len(choices) < 2 or any(not x or len(x) > 30 for x in choices):
        raise ValueError('Give two to four consecutive poll options of 1 to 30 characters each.')
    if len({x.casefold() for x in choices}) != len(choices):
        raise ValueError('Poll options must be distinct.')
    duration = cfg.get('poll_duration', 'SEVEN_DAYS')
    if duration not in POLL_DURATIONS: raise ValueError('Choose a poll duration of 1, 3, 7 or 14 days.')
    return {'question': question, 'options': [{'text': x} for x in choices], 'settings': {'duration': duration}}


def run_linkedin_post(cfg):
    """{"text", "image", "visibility": PUBLIC|CONNECTIONS, "publish": now|draft} - publish to the member's own feed, or save it there as
    a draft. A WRITE - reached by proposal, never by an agent alone."""
    poll = poll_content(cfg)
    text = str(cfg.get('text') or '').strip()
    if not text:
        raise RuntimeError('a LinkedIn post needs `text`')
    if len(text) > 3000:
        raise RuntimeError(f'LinkedIn posts are capped at 3,000 characters; this one is {len(text)}')
    author = str(cfg.get('author') or '').strip() or whoami(cfg)['author']
    if not author:
        raise RuntimeError('could not resolve the author urn - the token may lack the profile scope')
    # PUBLIC unless the owner says otherwise. CONNECTIONS is the only other value LinkedIn takes
    # for a member post, and naming it here means the card can offer the choice later.
    visibility = str(cfg.get('visibility') or 'PUBLIC').upper()
    if visibility not in ('PUBLIC', 'CONNECTIONS'):
        raise RuntimeError("visibility must be PUBLIC or CONNECTIONS")
    # POST NOW OR SAVE AS A DRAFT (the action card's `publish`, its default the card's own under Connections): a draft is the same post in
    # LinkedIn's DRAFT state - nobody sees it until it is published there
    publish = str(cfg.get('publish') or 'now').lower()
    if publish not in ('now', 'draft'): raise RuntimeError('publish must be now or draft')
    body = {'author': author, 'commentary': text, 'visibility': visibility,
            'distribution': {'feedDistribution': 'MAIN_FEED',
                             'targetEntities': [], 'thirdPartyDistributionChannels': []},
            'lifecycleState': 'DRAFT' if publish == 'draft' else 'PUBLISHED', 'isReshareDisabledByAuthor': False}
    # the picture goes up FIRST, and only after every check above: an upload LinkedIn keeps is a stray if the post is then refused here
    # ...and its words for someone who cannot see it ride with a PICTURE only: LinkedIn takes no altText on a video, and refuses the whole post
    # for one ("field override not supported for category") - a video's media is its urn alone
    if poll:
        body['content'] = {'poll': poll}
    elif cfg.get('image_path'):
        video = is_video(cfg['image_path'])
        body['content'] = {'media': {'id': (upload_video if video else upload_image)(cfg, author, cfg['image_path']),
                                     **({'altText': str(cfg['alt'])[:4000]} if cfg.get('alt') and not video else {})}}
    r = requests.post(f'{API}/rest/posts', headers=_headers(cfg), json=body, timeout=TIMEOUT)
    if not r.ok: _fail(r)
    # the id comes back in a header, not the body - the body is empty on a 201
    post_id = r.headers.get('x-restli-id') or r.headers.get('X-RestLi-Id') or ''
    # ...a draft has no place on the feed to link to yet
    return {'rows': [{'id': post_id, 'author': author, 'visibility': visibility, 'publish': publish,
                      'characters': len(text), 'image': (body.get('content') or {}).get('media', {}).get('id', ''),
                      'url': f'https://www.linkedin.com/feed/update/{post_id}' if post_id and publish == 'now' else '',
                      'title': _title(text)}],
            'columns': ['id', 'author', 'visibility', 'publish', 'characters', 'image', 'url', 'title']}


def _title(text: str, n: int = 60) -> str:
    "A post by its own opening words - what its link is called where an agent tells him it went (proposals._ran)."
    first = ' '.join(next((l for l in str(text or '').splitlines() if l.strip()), '').split())
    return first if len(first) <= n else first[:n - 1].rsplit(' ', 1)[0] + '…'


# A PICTURE ON A POST (the owner, 2026-11-05: a post made with its image is shown as the post and posted on one press). LinkedIn takes it
# in three steps, none of which is the post: initializeUpload names an upload address and the image's urn, the bytes go there with a PUT,
# and the post carries the urn as its media. `path` is Taskuary's own resolution of a file in the task's folder (proposals.execute),
# never a path an agent wrote.
IMAGE_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif'}
IMAGE_MAX = 36 * 1024 * 1024                         # LinkedIn's own ceiling for a feed image


def upload_image(cfg, author: str, path) -> str:
    from pathlib import Path
    p = Path(path)
    if p.suffix.lower() not in IMAGE_TYPES: raise RuntimeError(f'LinkedIn takes a PNG, JPG or GIF picture - {p.name} is not one')
    data = p.read_bytes()
    if len(data) > IMAGE_MAX: raise RuntimeError(f'{p.name} is {len(data) // 1048576} MB - LinkedIn takes a picture up to 36 MB')
    r = requests.post(f'{API}/rest/images?action=initializeUpload', headers=_headers(cfg),
                      json={'initializeUploadRequest': {'owner': author}}, timeout=TIMEOUT)
    if not r.ok: _fail(r)
    v = (r.json() or {}).get('value') or {}
    if not (v.get('uploadUrl') and v.get('image')): raise RuntimeError('LinkedIn did not hand back an address for the picture - nothing was posted')
    up = requests.put(v['uploadUrl'], data=data, timeout=TIMEOUT * 4,
                      headers={'Authorization': _headers(cfg)['Authorization'], 'Content-Type': IMAGE_TYPES[p.suffix.lower()]})
    if not up.ok: _fail(up)
    return v['image']


# A VIDEO ON A POST (the owner, 2026-11-26: asked for a post with a screen recording, the card took a picture only, and its agent went round
# it through the site). LinkedIn's Videos API takes an MP4 in parts: initializeUpload answers the video's urn and an address per part, each
# part's bytes go up with a PUT that answers an ETag, finalizeUpload names them in order, and the post carries the urn as its media - the
# road a picture takes. Their stated limits for a video sent this way: MP4, 75 KB to 500 MB, 3 seconds to 30 minutes
# (https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api)
VIDEO_TYPES = {'.mp4': 'video/mp4'}
VIDEO_MIN, VIDEO_MAX, VIDEO_SECS = 75 * 1024, 500 * 1024 * 1024, (3, 30 * 60)
VIDEO_READY = 60                                     # seconds a press waits on LinkedIn reading the video before the post names it


def is_video(name) -> bool:
    "Is this file a video by its type, whatever its format (an MP4, a WebM, a MOV)?"
    import mimetypes
    from pathlib import Path
    return Path(str(name)).suffix.lower() in VIDEO_TYPES or str(mimetypes.guess_type(str(name))[0] or '').startswith('video/')


def mp4_seconds(path):
    "How long an MP4 runs, read off its own header (moov/mvhd: duration over timescale) - None for a file that is not one or does not say."
    import struct
    def boxes(f, end):
        while f.tell() + 8 <= end:
            at = f.tell(); n, kind = struct.unpack('>I4s', f.read(8))
            if n == 1: n = struct.unpack('>Q', f.read(8))[0]
            elif n == 0: n = end - at
            if n < 8: return
            yield kind, f.tell(), at + n
            f.seek(at + n)
    try:
        with open(path, 'rb') as f:
            size = f.seek(0, 2); f.seek(0)
            for kind, start, end in list(boxes(f, size)):
                if kind != b'moov': continue
                f.seek(start)
                for k, s, _e in list(boxes(f, end)):
                    if k != b'mvhd': continue
                    f.seek(s); v1 = f.read(4)[0] == 1
                    scale, dur = struct.unpack('>IQ', f.read(28)[16:]) if v1 else struct.unpack('>II', f.read(16)[8:])
                    return dur / scale if scale else None
    except (OSError, struct.error, IndexError): pass
    return None


def is_mp4(path) -> bool:
    "An MP4 by its name and by its bytes: a WebM renamed is no MP4."
    from pathlib import Path
    p = Path(path)
    with open(p, 'rb') as f: return p.suffix.lower() in VIDEO_TYPES and f.read(8)[4:] == b'ftyp'


# A VIDEO IN ANOTHER FORMAT IS MADE THE MP4 LINKEDIN TAKES (the design audit, 2026-11-27: a WebM screen recording was refused, and every road went
# hunting for ffmpeg - 3 to 6 calls, and on one a press for a shell command). Plain code, the same every time, with the ffmpeg imageio-ffmpeg
# ships (no install of his): H.264 and AAC, beside the file it was made from, which stays as it was
CONVERT_WAIT = 600
_MADE = {}      # (source, its size, its mtime) -> the MP4 made of it: ONE VIDEO, ONE MP4 (the real loop, 2026-12-13: three post cards of one WebM made
                # three identical MP4s beside it, -2 and -3, and the task's reopen fetched all three)
def as_mp4(path):
    "The MP4 of video `path`: itself when it is one, else made beside it as <name>.mp4 (never over a file there), once. RuntimeError saying why it could not be made."
    import itertools, subprocess
    from pathlib import Path
    p = Path(path)
    if is_mp4(p): return p
    st = p.stat(); key = (str(p.resolve()), st.st_size, st.st_mtime_ns)
    if (got := _MADE.get(key)) and got.is_file() and is_mp4(got): return got
    out = next(o for i in itertools.count(1) if not (o := p.with_name(f"{p.stem}{f'-{i}' if i > 1 else ''}.mp4")).exists())
    try:
        import imageio_ffmpeg
        from . import spawn
        r = spawn.run([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error', '-i', str(p), '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                            '-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2', '-c:a', 'aac', '-movflags', '+faststart', str(out)],
                           capture_output=True, text=True, timeout=CONVERT_WAIT)
    except (ImportError, RuntimeError, OSError, subprocess.SubprocessError) as e: raise RuntimeError(str(e)[:200] or 'no converter') from e
    if r.returncode or not out.is_file() or not is_mp4(out):
        out.unlink(missing_ok=True)
        raise RuntimeError(' '.join((r.stderr or '').split())[-200:] or 'the converter made nothing')
    _MADE[key] = out
    return out


def video_why(path) -> str:
    "'' when LinkedIn takes this video as it is; else the fact that keeps it off the card - what LinkedIn takes and what this file is."
    from pathlib import Path
    p = Path(path)
    if not is_mp4(p): return f"LinkedIn takes MP4 (H.264) video; {p.name} is {'no MP4 inside' if p.suffix.lower() in VIDEO_TYPES else p.suffix.lstrip('.').upper() or 'not one'}"
    n, secs = p.stat().st_size, mp4_seconds(p)
    if not VIDEO_MIN <= n <= VIDEO_MAX:
        return f'{p.name} is {max(1, n // 1024):,} KB - LinkedIn takes a video from 75 KB to 500 MB'
    if secs is not None and not VIDEO_SECS[0] <= secs <= VIDEO_SECS[1]:
        return f'{p.name} runs {secs:.0f} seconds - LinkedIn takes a video from 3 seconds to 30 minutes'
    return ''


def upload_video(cfg, author: str, path) -> str:
    import time
    from pathlib import Path
    from urllib.parse import quote
    p = Path(path)
    if (why := video_why(p)): raise RuntimeError(f'{why} - nothing was posted')
    r = requests.post(f'{API}/rest/videos?action=initializeUpload', headers=_headers(cfg), timeout=TIMEOUT,
                      json={'initializeUploadRequest': {'owner': author, 'fileSizeBytes': p.stat().st_size, 'uploadCaptions': False, 'uploadThumbnail': False}})
    if not r.ok: _fail(r)
    v = (r.json() or {}).get('value') or {}
    parts = v.get('uploadInstructions') or []
    if not (v.get('video') and parts): raise RuntimeError('LinkedIn did not hand back an address for the video - nothing was posted')
    etags = []
    with open(p, 'rb') as f:
        for part in parts:
            first = int(part.get('firstByte') or 0); f.seek(first)
            up = requests.put(part['uploadUrl'], data=f.read(int(part['lastByte']) - first + 1), timeout=TIMEOUT * 10,
                              headers={'Authorization': _headers(cfg)['Authorization'], 'Content-Type': 'application/octet-stream'})
            if not up.ok: _fail(up)
            etags.append(str(up.headers.get('etag') or '').strip('"'))
    r = requests.post(f'{API}/rest/videos?action=finalizeUpload', headers=_headers(cfg), timeout=TIMEOUT,
                      json={'finalizeUploadRequest': {'video': v['video'], 'uploadToken': v.get('uploadToken') or '', 'uploadedPartIds': etags}})
    if not r.ok: _fail(r)
    # ...and LinkedIn reads it before a post can show it: the press waits on that for a while, and stops only where LinkedIn says it failed
    until = time.time() + VIDEO_READY
    while time.time() < until:
        st = requests.get(f"{API}/rest/videos/{quote(v['video'], safe='')}", headers=_headers(cfg), timeout=TIMEOUT)
        status = str((st.json() or {}).get('status') or '') if st.ok else ''
        if status == 'PROCESSING_FAILED': raise RuntimeError(f'LinkedIn could not read {p.name} as a video - nothing was posted')
        if status not in ('PROCESSING', 'WAITING_UPLOAD'): break
        time.sleep(2)
    return v['video']
