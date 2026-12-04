"""ONE READ OF A FACT FOR A WHOLE PAGE READ. The rail's build cards every row, and some facts each card asks are the same for every row:
the owner's own addresses, the profiles, the accounts' tags, the mailboxes (0.4.6.11: "all read, next is slower" - each was read again
per row, the addresses copying every connection card each time). `with readonce.once():` keeps each `kept` fact for everything inside;
outside one, `kept` reads afresh as before. Read-only work only, as config.once: a write inside would be shadowed by what was kept.
config.toml is read once inside one too (config.once): one scope for every fact a page read keeps."""
import contextvars

_ONCE = contextvars.ContextVar('taskuary_read_once', default=None)


class once:
    def __enter__(self):
        from . import config
        self.cfg = config.once() if _ONCE.get() is None else None
        if self.cfg: self.cfg.__enter__()
        self.tok = _ONCE.set({} if _ONCE.get() is None else _ONCE.get()); return self
    def __exit__(self, *a):
        _ONCE.reset(self.tok)
        if self.cfg: self.cfg.__exit__(*a)


def kept(key, make):
    "make(), once per `once` block - every time outside one."
    if (m := _ONCE.get()) is None: return make()
    if key not in m: m[key] = make()
    return m[key]


def connectors(store) -> list:
    "Every connection card, secrets left out (store.list_connectors) - once per `once` block (a task's read asked it ~40 times). Read only."
    return kept(('connectors', id(store)), store.list_connectors)


def connector(store, cid: int):
    "One connection card, secrets left out (store.get_connector) - once per `once` block: a task's brain lookups asked each card ~50 times. Read only."
    r = kept(('connector', id(store), int(cid)), lambda: store.get_connector(int(cid)))
    return dict(r) if r else r
