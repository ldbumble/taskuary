"""AWS connector - boto3 with keys from the card (the write-only secret IS the secret
access key); leave everything blank and boto3's default chain takes over (env vars,
~/.aws/credentials, an instance role). Three report/tool types: 'aws' calls ANY service
operation, 's3_object' reads or lists a bucket, 'cloudwatch_logs' greps a log group.
"""
import json, re
from datetime import datetime, timedelta
from loguru import logger


def _boto3():
    from . import deps
    return deps.need('boto3', 'AWS')


# One card, many regions. CloudWatch log groups exist PER REGION - the same account shows a
# completely different set in us-east-1 and us-east-2 - so a single region field meant half an
# account was invisible with no sign that anything was missing. The field takes a list now
# ("us-east-2, us-east-1"); one value still behaves exactly as it did.
def regions(cfg: dict) -> list:
    """The regions to sweep, in order. [None] = no region set, so boto3's own default chain
    decides (env, ~/.aws/config, an instance role) - which is what a blank field always meant."""
    out = [r.strip() for r in str(cfg.get('region') or '').replace(';', ',').replace(' ', ',').split(',') if r.strip()]
    return list(dict.fromkeys(out)) or [None]


def _key(addr: str, region):
    """What makes this object itself. A bucket is global - its name IS its identity, and the
    region only says which endpoint to read it from. A log group is regional, so its name means
    nothing without one."""
    return addr if addr.startswith('s3://') else (addr, region)


def client(cfg: dict, service: str, region: str = None):
    """`region` overrides the card - what a per-object call uses, because a discovered object
    knows which region it was found in and the card's FIRST region is only a default."""
    kw = {k: v for k, v in {'region_name': region or regions(cfg)[0],
                            'aws_access_key_id': cfg.get('access_key_id'),
                            'aws_secret_access_key': cfg.get('secret_access_key')}.items() if v}
    return _boto3().client(service, **kw)


def test(cfg: dict) -> dict:
    """STS caller identity - proves the keys (or the default chain) actually authenticate."""
    from .deps import Missing
    try:
        who = client(cfg, 'sts').get_caller_identity()
        return {'ok': True, 'detail': f"authenticated · account {who['Account']} · {who['Arn']}"}
    # a missing package is not a failed credential, and flattening it to a string here is what
    # left the card printing a pip command instead of offering the button (deps.py)
    except Missing: raise
    except Exception as e:
        return {'ok': False, 'error': str(e)[:500]}


def discover(store, cfg: dict, connector_id: int, actor: str = 'owner') -> dict:
    """What can these keys SEE? Every S3 bucket and CloudWatch log group is registered as
    a source with its own mode picker - report (default: selectable on the Reports tab,
    nothing polled), feed (new items shown on the Timeline), tasks (through triage), or
    off. A list that partially fails still registers what it found."""
    # WHAT MAKES AN OBJECT ITSELF differs by service, and getting this wrong loses rows either
    # way. A log group is (name, region): /aws/lambda/ingest in us-east-1 and the one in
    # us-east-2 are unrelated groups that happen to share a name, and keying on the name alone
    # registers whichever came first and drops the other. A BUCKET is its name and nothing
    # else - S3 is one global namespace - so keying a bucket on (name, region) would file the
    # same bucket twice the moment get_bucket_location answered differently than last time
    # (a permission removed, a fallback taken), splitting its mode across two rows.
    known = {}
    for row in store.list_sources(active_only=False):
        if row['Channel'] != 'aws': continue
        known[_key(row['Address'], json.loads(row.get('ConfigJson') or '{}').get('region'))] = row
    regs = regions(cfg)
    found = []                                     # [(address, region)]
    # S3 is one global namespace - listing it once per region would return the same buckets
    # every time. Each bucket's OWN region is asked for separately, because a client pointed at
    # the wrong one gets a 301 the moment it tries to read the objects.
    try:
        for b in client(cfg, 's3').list_buckets().get('Buckets') or []:
            try:
                loc = client(cfg, 's3').get_bucket_location(Bucket=b['Name']).get('LocationConstraint')
                where = loc or 'us-east-1'         # the API answers None for us-east-1, historically
            except Exception:
                where = regs[0]                    # no permission to ask: the card's first region
            found.append((f"s3://{b['Name']}", where))
    except Exception as e:
        logger.warning(f'aws discovery: s3 list failed: {e}')
    for reg in regs:
        try:
            # describe_log_groups caps at 50 PER CALL, so a single call silently truncates an
            # account with hundreds of lambdas - page until the token runs out (bounded).
            logs, tok, pages = client(cfg, 'logs', reg), None, 0
            while pages < 8:
                r = logs.describe_log_groups(limit=50, **({'nextToken': tok} if tok else {}))
                found += [(f"logs://{g['logGroupName']}", reg) for g in r.get('logGroups') or []]
                tok, pages = r.get('nextToken'), pages + 1
                if not tok: break
        except Exception as e:
            # one bad region must not cost the others: a key without permission in eu-west-1 is
            # a reason to skip eu-west-1, not to discover nothing
            logger.warning(f'aws discovery: log groups failed in {reg or "the default region"}: {e}')
    added, stamped = 0, 0
    for addr, reg in found:
        # a row discovered before the card knew about regions carries none. It is the SAME
        # object, so it is adopted and stamped - not replaced by a second copy that would take
        # the polling while the owner's mode pick sat on the row above it.
        row = known.get(_key(addr, reg)) or known.get(_key(addr, None))
        if row:
            scfg = json.loads(row.get('ConfigJson') or '{}')
            if not scfg.get('region') and reg:
                store.save_source({'SourceId': row['SourceId'],
                                   'ConfigJson': json.dumps({**scfg, 'region': reg})}, actor)
                known.pop(_key(addr, None), None)
                known[_key(addr, reg)] = {**row, 'ConfigJson': json.dumps({**scfg, 'region': reg})}
                stamped += 1
            continue
        store.save_source({'Channel': 'aws', 'Address': addr, 'ConnectorId': connector_id, 'Active': 1,
                           'Owner': 'discovered', 'ConfigJson': json.dumps({'mode': 'report', 'region': reg})}, actor)
        known[_key(addr, reg)] = {'SourceId': None, 'Address': addr,
                                  'ConfigJson': json.dumps({'mode': 'report', 'region': reg})}
        added += 1
    out = {'found': len(found), 'added': added, 'stamped': stamped, 'regions': [r for r in regs if r]}
    if not found:
        out['hint'] = ('the keys authenticate but list nothing - they need s3:ListAllMyBuckets and '
                       'logs:DescribeLogGroups (AmazonS3ReadOnlyAccess + CloudWatchLogsReadOnlyAccess '
                       'cover both). The log above says which call failed.')
    return out


def catalog(store, service: str = None) -> dict:
    """What is callable here, WITHOUT calling AWS: botocore ships the service and operation
    models on disk, so both lists are local metadata - no credentials, no region, no request.

    Typing `service` and `operation` by hand meant knowing boto3's naming from memory and
    finding out you had it wrong only when a scheduled report failed. `seen` is what discovery
    actually found in this account, first in the list, because 400-odd alphabetical service
    names is a haystack rather than a choice. `read` marks the operations that only look:
    a report is a thing you read, and describe_/list_/get_ is nearly always what you want.
    """
    import botocore.session
    from botocore import xform_name
    sess = botocore.session.get_session()
    # the objects discovery actually found, each WITH THE REGION it was found in. Handing back a
    # bare name was a real bug: a log group is (name, region) - /aws/lambda/x in us-east-2 and the
    # one in us-east-1 are unrelated groups - so a name picked from a list and run against the
    # card's FIRST region answers "The specified log group does not exist", which is true and
    # completely misleading. The region travels with the pick now.
    objs = [(s['Address'] or '', json.loads(s.get('ConfigJson') or '{}').get('region') or '')
            for s in store.list_sources(active_only=False) if s['Channel'] == 'aws']
    groups = sorted(({'name': a[len('logs://'):], 'region': r} for a, r in objs if a.startswith('logs://')),
                    key=lambda g: (g['region'], g['name']))
    buckets = sorted(({'name': a[len('s3://'):], 'region': r} for a, r in objs if a.startswith('s3://')),
                     key=lambda b: b['name'])
    seen = sorted({'logs' for _ in groups[:1]} | {'s3' for _ in buckets[:1]})
    out = {'seen': seen, 'services': sorted(sess.get_available_services()),
           'log_groups': groups, 'buckets': buckets}
    if service:
        try:
            names = [xform_name(o) for o in sess.get_service_model(service).operation_names]
        except Exception as e:
            return {**out, 'service': service, 'operations': [], 'error': str(e)[:200]}
        read = [n for n in names if n.startswith(READS)]
        out.update({'service': service, 'operations': sorted(read) + sorted(set(names) - set(read)),
                    'read': sorted(read)})
    return out


def poll_source(store, cfg: dict, src: dict, since, llm=None, file_only=False) -> int:
    """One discovered object in tasks/feed mode. s3://bucket -> a Timeline item per NEW
    object; logs://group -> ONE batched item of the new matching events (default pattern:
    errors - one row per log line would flood the funnel it feeds)."""
    from .ingest import ingest_message
    scfg = json.loads(src.get('ConfigJson') or '{}')
    # the object's OWN region, stamped on it at discovery. Sources found before the card took
    # a list have none, and the card's first region is exactly what they were found with.
    reg = scfg.get('region')
    addr, floor, n = src['Address'], since.strftime('%Y-%m-%d %H:%M:%S'), 0
    if addr.startswith('s3://'):
        bucket = addr[5:]
        s3, tok, pages = client(cfg, 's3', reg), None, 0
        # S3 orders by key, not LastModified: a fresh z... object can sit after pages of old a... keys
        # (#13). Every page is read, up to S3_PAGE_CAP: this runs on every sync, and a bucket with a
        # million keys must not turn a poll into a thousand LIST calls (LOG_PAGE_CAP, the same rule for
        # CloudWatch). A walk that stopped at the cap says so in the log; a prefix narrows it.
        while pages < S3_PAGE_CAP:
            args = {'Bucket': bucket, 'MaxKeys': 1000}
            if scfg.get('prefix'): args['Prefix'] = scfg['prefix']
            if tok: args['ContinuationToken'] = tok
            r = s3.list_objects_v2(**args); pages += 1
            for o in r.get('Contents') or []:
                at = o.get('LastModified')
                stamp = at.astimezone().strftime('%Y-%m-%d %H:%M:%S') if hasattr(at, 'astimezone') else str(at)
                if stamp < floor: continue
                out = ingest_message(store, file_only=file_only, msg={
                    'external_id': f"aws:{reg or '-'}:{bucket}:{o['Key']}:{stamp[:16]}", 'channel': 'aws',
                    'subject': f"New in {addr}: {o['Key']}" + (f' ({reg})' if reg else ''),
                    'body': f"[S3 object landed - {o.get('Size')} bytes]\ns3://{bucket}/{o['Key']}",
                    'from_name': addr, 'conversation_id': f'aws:{addr}', 'sent_at': stamp,
                    'source_name': addr}, llm=llm)
                n += out['status'] != 'duplicate'
            nxt = r.get('NextContinuationToken')
            if not r.get('IsTruncated') or not nxt or nxt == tok: tok = None; break
            tok = nxt
        if tok: logger.warning(f'{addr}: listing stopped after {S3_PAGE_CAP} pages ({S3_PAGE_CAP * 1000:,} keys) - newer objects past that point were not seen; set a prefix on the source to narrow it')
    elif addr.startswith('logs://'):
        group = addr[7:]
        pat = scfg.get('pattern') or '?ERROR ?Exception ?FATAL'
        ev = client(cfg, 'logs', reg).filter_log_events(logGroupName=group, filterPattern=pat, limit=100,
                                                        startTime=int(since.timestamp() * 1000)).get('events') or []
        if ev:
            lines = '\n'.join(f"{datetime.fromtimestamp(e['timestamp'] / 1000).strftime('%H:%M:%S')} "
                              f"{(e.get('message') or '').strip()[:300]}" for e in ev[:50])
            stamp = datetime.fromtimestamp(ev[-1]['timestamp'] / 1000).strftime('%Y-%m-%d %H:%M:%S')
            out = ingest_message(store, file_only=file_only, msg={
                'external_id': f"awslogs:{reg or '-'}:{group}:{ev[-1].get('eventId') or stamp}", 'channel': 'aws',
                'subject': f"{len(ev)} matching log events in {group}" + (f' ({reg})' if reg else ''),
                'body': f"[CloudWatch {group} - pattern {pat}]\n{lines}",
                'from_name': addr, 'conversation_id': f'aws:{addr}', 'sent_at': stamp,
                'source_name': addr}, llm=llm)
            n += out['status'] != 'duplicate'
    return n


EMPTY = {'list': list, 'map': dict}
def dot_path(data, path, shape=None):
    """What sits at `path` ("a.0.b") in an answer - the one walk every `path` takes (an AWS call, an ARM object, a JSON file).

    A PATH THAT NAMES NOTHING IS NOT AN ANSWER OF NOTHING (the replay, 2026-12-09: ten reads in a row came back "ok" over `null` - the key was
    not in the answer, and the agent went reading this file to find out why): it raises with what the answer does hold there. AWS leaves an
    empty list or map out of its answer altogether (SQS's Attributes of a queue with none asked), so with the operation's `shape` (botocore's
    model) a list or map the model names is the empty one it is, and the refusal names what that operation answers."""
    for k in (path or '').split('.'):
        if not k: continue
        if isinstance(data, list):
            if not k.lstrip('-').isdigit() or not -len(data) <= int(k) < len(data):
                raise LookupError(f"`path` {path!r} names nothing: there is no item {k!r} - the list there holds {len(data)}")
            data, shape = data[int(k)], getattr(shape, 'member', None)
            continue
        held, m = data if isinstance(data, dict) else {}, getattr(shape, 'members', None) or {}
        nxt = m.get(k) or getattr(shape, 'value', None)
        if k in held: data, shape = held[k], nxt
        elif (kind := getattr(m.get(k), 'type_name', '')) in EMPTY: data, shape = EMPTY[kind](), nxt
        else: raise LookupError(f"`path` {path!r} names nothing: the answer has no {k!r} there - it holds {', '.join(map(str, held)) or 'nothing'}"
                                + (f"; this operation answers {', '.join(m)}" if m else ''))
    return data


# WHAT ONLY LOOKS, by the operation's own name - the one line `catalog` marks and the gate reads (scopes.reaches, rule 9). Anything else
# changes something or sends: SES send_email, EC2 terminate_instances, an S3 put - and ran unpressed while the whole card was classed a read
# ...A QUERY STARTED IS A READ TOO (the permission audit, 2026-12-06: Logs Insights' start_query and an Athena SELECT waited as cards): the query
# languages only read - and where the operation carries SQL (Athena, the RDS and Redshift Data APIs, DynamoDB's PartiQL) it is what its statement
# is, by the one rule every SQL card reads by (db.read_only)
READS = ('list_', 'describe_', 'get_', 'head_', 'batch_get_', 'filter_', 'search_', 'lookup_', 'query', 'scan', 'select_', 'start_query')
PRESIGN = 'generate_presigned_url'
SQL_OPS = {'start_query_execution': 'QueryString', 'execute_statement': ('Sql', 'sql', 'Statement')}


# EVERY OPERATION OF AWS'S OWN MODEL IS A TOOL (systemtools.MODELLED; the owner, 2026-12-09): botocore ships each service's operations and
# their input shapes on disk, so what a call takes is read from AWS's own definition - never guessed from a shell, never written here
from functools import lru_cache
# ...read from its index, kept on disk for the botocore it was built from: built from every model, ~2 s that a find_tools waited on in each process
@lru_cache(maxsize=1)
def operations() -> dict:
    "{'<service>_<operation>': (service, operation)} for every operation botocore's models hold - local metadata, no credentials, no request."
    from botocore import xform_name
    load = _session().get_component('data_loader').load_service_model
    return {k: tuple(v) for k, v in _kept('operations', lambda: {f'{s}_{xform_name(o)}': (s, xform_name(o)) for s in _session().get_available_services()
                                                                 for o in load(s, 'service-2')['operations']}).items()}
def _kept(name: str, build) -> dict:
    "`build()`'s JSON, read from where it is kept for this botocore - built and kept there the once it is not."
    import botocore
    from . import config
    f = config.home() / 'agent-tools' / f'aws-{name}-{botocore.__version__}.json'
    try: return json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError): pass
    got = build()
    try: f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(got), encoding='utf-8')
    except OSError as e: logger.debug(f'aws: {name} of its model was not kept - {e}')
    return got
_SCALAR = {'integer': 'integer', 'long': 'integer', 'float': 'number', 'double': 'number', 'boolean': 'boolean'}
def _schema(shape, deep: int = 3) -> dict:
    "botocore `shape` as a JSON schema, `deep` levels of its structures - below that an object is an object."
    kind = shape.type_name
    if kind == 'structure':
        if not deep: return {'type': 'object'}
        return {'type': 'object', 'properties': {k: _schema(m, deep - 1) for k, m in shape.members.items()}, 'required': list(shape.required_members)}
    if kind == 'list': return {'type': 'array', 'items': _schema(shape.member, deep - 1) if deep else {}}
    if kind == 'map': return {'type': 'object'}
    return {'type': _SCALAR.get(kind, 'string'), **({'enum': list(shape.enum)} if getattr(shape, 'enum', None) else {})}
# ...AND EACH SERVICE'S MODEL READ ONCE, FROM ONE SESSION (his profile, 2026-12-09: find_tools took tens of seconds - every operation it named
# opened a new botocore session and parsed its service's whole model again, EC2's twice in one answer)
@lru_cache(maxsize=None)
def _model(service: str):
    "botocore's model of `service`, read once - {xform name: its API name} beside it."
    from botocore import xform_name
    m = _session().get_service_model(service)
    return m, {xform_name(o): o for o in m.operation_names}
@lru_cache(maxsize=1)
def _session():
    import botocore.session
    return botocore.session.get_session()
# ...AND WHAT A SERVICE'S OPERATIONS DO AND TAKE IS KEPT LIKE THE INDEX OF THEM (the walk, 2026-12-10: find_tools took 6.6 s - every query names
# operations of other services, and each process that asked parsed those services' whole models again): read from the model once for a botocore
@lru_cache(maxsize=None)
def _service(service: str) -> dict:
    "{operation: [what it does - its model's first sentence - and its input as a JSON schema]} of every operation of `service`."
    def build():
        model, api = _model(service)
        def one(m):
            doc = ' '.join(re.sub(r'<[^>]+>', ' ', m.documentation or '').split())
            return [doc.split('. ')[0].rstrip('.') + '.', _schema(m.input_shape) if m.input_shape else {'type': 'object', 'properties': {}, 'required': []}]
        return {op: one(model.operation_model(name)) for op, name in api.items()}
    return _kept(f'service-{service}', build)
def operation(key: str) -> tuple:
    "(what operation `key` of `operations` does, and its input as a JSON schema) - of what is kept (_service)."
    s, op = operations()[key]
    return tuple(_service(s)[op])
def call(key: str, params: dict) -> dict:
    "Operation `key` with `params` as run_aws takes it."
    s, op = operations()[key]
    return {'service': s, 'operation': op, 'params': params}


def is_read(cfg: dict) -> bool:
    """Does this call only read? A presigned URL is what its ClientMethod is: a link to get an object reads, one to put it is an upload
    by whoever holds the link (generate_presigned_post always is). An operation nobody can name is not a read."""
    op, params = str((cfg or {}).get('operation') or ''), (cfg or {}).get('params')
    if op == PRESIGN: op = str(params.get('ClientMethod') or '') if isinstance(params, dict) else ''
    if op in SQL_OPS:
        from .db import read_only
        ks = SQL_OPS[op]
        try: return bool(read_only(next((params[k] for k in ([ks] if isinstance(ks, str) else ks) if params.get(k)), '') if isinstance(params, dict) else ''))
        except ValueError: return False
    return op.startswith(READS)


TO_PEOPLE = frozenset({'ses', 'sesv2', 'sns', 'pinpoint', 'pinpoint-email', 'pinpoint-sms-voice', 'pinpoint-sms-voice-v2', 'socialmessaging',
                       'connect', 'connectcampaigns', 'connectcampaignsv2', 'chime', 'chime-sdk-messaging', 'chime-sdk-voice', 'cognito-idp'})
PAID = frozenset({'route53domains', 'savingsplans'})
def tells(cfg: dict) -> bool:
    """Is this call, not a read, on a service of AWS's that reaches people - mail, texts, calls, chat, a sign-up's invitation - or one that buys: a
    domain, a savings plan, anything it calls a purchase?"""
    return not is_read(cfg) and (str((cfg or {}).get('service') or '').strip().lower() in TO_PEOPLE | PAID or 'purchase' in str((cfg or {}).get('operation') or '').lower())


# WHAT AWS ITSELF MARKS SENSITIVE NEVER LEAVES THE CALL (the owner, 2026-12-06: "wall them off - read AWS's own API model's sensitive mark, never a
# name list"): a stored secret's value, a decrypted parameter, a temporary sign-in's keys, a function's environment. Each value its service's
# model marks `sensitive` is taken out of the answer, whatever operation carried it - so a look at what is there still reads (which secrets
# exist, a function's settings, an object's body), and the secret itself reaches no agent, report or chat.
KEPT = "[kept back: AWS marks this value sensitive, and Taskuary hands no agent a secret]"
def unmarked(v, shape):
    "`v`, an operation's answer of `shape` (botocore's model of it), with every value the model marks sensitive kept back."
    if shape is None or v is None: return v
    if shape.metadata.get('sensitive'): return KEPT
    kind = shape.type_name
    if kind == 'structure' and isinstance(v, dict): return {k: unmarked(x, shape.members.get(k)) for k, x in v.items()}
    if kind == 'list' and isinstance(v, list): return [unmarked(x, shape.member) for x in v]
    if kind == 'map' and isinstance(v, dict): return {k: unmarked(x, shape.value) for k, x in v.items()}
    return v


def _answer_shape(cl, op: str):
    "The model's shape of what `op` answers on client `cl` - None where it has none (a presigned URL is made here, no call)."
    try: return cl.meta.service_model.operation_model(cl.meta.method_to_api_mapping[op]).output_shape
    except (AttributeError, KeyError, TypeError): return None


def run_aws(cfg: dict):
    """{"service", "operation", "params": {...}, "path": "a.b"} - a boto3 call: service=s3
    operation=list_buckets, service=logs operation=describe_log_groups, service=athena...
    A list at `path` (or the first list in the response) comes back row-capped and honest.

    READ IS READ, as on a SQL card (mssql.run_query): an operation that is not one (is_read) runs only with `_write` - his press on its
    card (proposals._run), or his own call on a card at write."""
    from .reports import row_limit, rows_out, BODY_CHARS
    op = str(cfg.get('operation') or '')
    if not is_read(cfg) and not cfg.get('_write'):
        raise PermissionError(f"{cfg.get('service')} {op} is not a read - it runs only on your press, as a card on a task")
    cl = client(cfg, cfg['service'])
    shape = _answer_shape(cl, op)
    out = unmarked(getattr(cl, op)(**(cfg.get('params') or {})), shape)
    if isinstance(out, dict): out.pop('ResponseMetadata', None)
    data = dot_path(out, cfg.get('path'), shape)
    if isinstance(data, dict) and not cfg.get('path'):
        lists = [v for v in data.values() if isinstance(v, list)]
        if len(lists) == 1 and len(data) == 1: data = lists[0]   # the one-key list envelope
        # ...which AWS leaves out when it is empty: an answer of nothing, from an operation whose model answers one list, is none of them
        elif not data and [s.type_name for s in (getattr(shape, 'members', None) or {}).values()].count('list') == 1: data = []
    if isinstance(data, list):
        lim, mine = row_limit(cfg)
        return rows_out(data, lim, unit='items', mine=mine)
    return 'ok', json.dumps(data, indent=1, default=str)[:BODY_CHARS]


def run_s3_object(cfg: dict):
    """{"bucket", "key"} fetches the object itself (text head); {"bucket", "prefix"} lists
    what's under it (key, size, modified)."""
    from .reports import row_limit, rows_out, BODY_CHARS
    s3 = client(cfg, 's3')
    if cfg.get('key'):
        o = s3.get_object(Bucket=cfg['bucket'], Key=cfg['key'])
        raw = o['Body'].read(BODY_CHARS + 1)
        size = int(o.get('ContentLength') or len(raw))
        head = f"s3://{cfg['bucket']}/{cfg['key']} · {size} bytes" + (' (shown truncated)' if len(raw) > BODY_CHARS else '')
        return head, raw.decode('utf-8', errors='replace')[:BODY_CHARS]
    lim, mine = row_limit(cfg)
    r = s3.list_objects_v2(Bucket=cfg['bucket'], Prefix=cfg.get('prefix') or '', MaxKeys=min(lim + 1, 1000))
    rows = [{'key': o['Key'], 'size': o['Size'], 'modified': str(o['LastModified'])} for o in r.get('Contents') or []]
    return rows_out(rows, lim, unit='objects', mine=mine)


def run_dynamodb(cfg: dict):
    """{"table": "orders", "key": {"id": {"S": "o-1"}}} reads one item; {"table"} scans its first rows; {} lists the tables. Reads only:
    the DynamoDB card ships no PutItem, UpdateItem or DeleteItem, and its IAM user is the real ceiling (AmazonDynamoDBReadOnlyAccess).
    (the owner, 2026-11-08: "all the ones that say coming soon just add them now")"""
    from .reports import row_limit, rows_out
    lim, mine = row_limit(cfg)
    db = client(cfg, 'dynamodb')
    if not cfg.get('table'): return rows_out([{'table': t} for t in db.list_tables(Limit=min(lim + 1, 100)).get('TableNames') or []], lim, 'tables', mine)
    if cfg.get('key'):
        item = db.get_item(TableName=cfg['table'], Key=cfg['key']).get('Item')
        return (f"{cfg['table']}: {'1 item' if item else 'no such item'}", json.dumps(item or {}, default=str))
    return rows_out(db.scan(TableName=cfg['table'], Limit=lim + 1).get('Items') or [], lim, 'items', mine)


LOG_PAGE_CAP = 12        # one report is worth this many FilterLogEvents calls, not unbounded
S3_PAGE_CAP = 50         # one feed poll walks at most this many pages of 1,000 keys (poll_source)


def run_cloudwatch_logs(cfg: dict):
    """{"log_group", "pattern", "hours": 24} - recent events from a CloudWatch log group.
    Pattern uses CloudWatch filter syntax: '?ERROR ?Exception' means any of these words."""
    from .reports import row_limit, rows_out
    lim, mine = row_limit(cfg)
    start = int((datetime.now() - timedelta(hours=float(cfg.get('hours') or 24))).timestamp() * 1000)
    hours = float(cfg.get('hours') or 24)
    kw = {'logGroupName': cfg['log_group'], 'startTime': start, 'limit': min(max(lim + 1, 1000), 10000)}
    if cfg.get('pattern'): kw['filterPattern'] = cfg['pattern']
    where = regions(cfg)[0]
    try:
        cl = client(cfg, 'logs', where)
        # FilterLogEvents PAGES, and its pages are not full ones. It scans log streams and hands
        # back whatever that pass found, with a nextToken - so a lambda (one stream per
        # invocation) answered a single call with nine events while the rest of the day sat behind
        # the token. "9 events" then read as "a quiet day", which for a report asked to find
        # ERRORS is the worst way to be wrong. Page until the cap is covered or the token runs
        # out; PAGE_CAP stops a busy group from turning one report into a thousand calls.
        ev, tok, pages = [], None, 0
        while pages < LOG_PAGE_CAP:
            r = cl.filter_log_events(**kw, **({'nextToken': tok} if tok else {}))
            ev += r.get('events') or []
            tok, pages = r.get('nextToken'), pages + 1
            if not tok or len(ev) > lim: break
    except Exception as e:
        # "The specified log group does not exist" is true and useless: it does exist, in another
        # region. AWS cannot say that because it only knows the region it was asked about - but we
        # know which one we asked, so we say it.
        if 'ResourceNotFoundException' not in type(e).__name__ and 'does not exist' not in str(e): raise
        raise RuntimeError(f"no log group {cfg['log_group']} in {where or 'the default region'} - a log "
                           'group belongs to ONE region, so the same name in another region is a '
                           'different group. Pick it from the list again (each entry says its region), '
                           "or set this source's region to the one it lives in.") from None
    # newest first: when the cap bites, the recent end of the window is the half worth keeping,
    # and AWS hands these back oldest-first
    ev.sort(key=lambda e: e.get('timestamp') or 0, reverse=True)
    rows = [{'at': datetime.fromtimestamp(e['timestamp'] / 1000).strftime('%Y-%m-%d %H:%M:%S'),
             'stream': e.get('logStreamName'), 'message': (e.get('message') or '').strip()[:500]} for e in ev]
    hrs = f'{hours:g}h'
    head, body = rows_out(rows, lim, unit=f'events in the last {hrs}', mine=mine)
    # a scan that stopped at the page bound is not "all of it", and only this code knows
    if tok and len(ev) <= lim:
        head += f' — stopped after {LOG_PAGE_CAP} pages, so there may be more; narrow it with a filter pattern'
    return head, body
