"""TinyASR: speech to text on this computer (the owner, 2026-12-30: "make card for transcription for the local voice model").

github.com/dkaraush/tinyasr, Apache-2.0: one 30-38 MB model a language and its library as WebAssembly, run here by wasmtime. The library is
handed a clock and its own memory and nothing else - no file, no network - so what it hears cannot leave it. The files come once, from
one commit, each checked against that commit's own hash."""
import atexit, gzip, hashlib, io, json, os, threading, time
import requests
from . import deps

COMMIT = 'c2e03f26442ab2e4b9e14c3919a85eede2f86d84'
WASM, VAD = ('web/tinyasr.wasm', '6c9551ff018670cd817e98622a7c37583d1b3834'), ('models/silero_vad.onnx.gz', 'a7c248644718ed29544de783889463a292995045')
# a model's file is named for the languages in it
MODELS = dict(m.split(':') for m in """
    am:16a7dd25be899759c681947841406842d7687f32 ar:e5b5af55e1ffcb6a8810ac80c3f84070c519e02d be:4511fad2161cfce94c09f848f9a7ce9930f0c2af
    bg-sr-hr-bs-sl-mk:b9ac452fb4267758da0232cb4420d6fa2fa7e804 bn:ee34ebaeaf5d2688142e9a1fb9daab21744f19a0 el:5818dac493899ecc51719473660717419e3ff072
    en-es-it-pt:fa7fd4dd5521159511303a93b307cef17dfbd7b7 en-fa:7e05ada18689b74815f301c02157c898bbd855a5 en-km:d27d2c9df9ecf6fdb60a7a4f5a08e22a402c2264
    en-ru-uk:b3c9fc7d8f0270eaeae847dfb85d43e81450308f fa:548616f1c77cf1bc24e23b851b1d4f83310f2871 fr-de:12ade73014b8d33d2b7b12fa23b8e8fd5e9180e0
    gu-bn-pa-si-or-as:55dd275c1bdfaf5ed1d01f5681bac8d145a0c1f2 he:31950e1a4d12af7f8964f91aefaf7d0b8449eb45
    hi-mr-ur:27176a4e7ca0cb5f1b4fe709a5c60c257c372aeb hu-fi-et:06470ed242f8447ce4fbd9ff5474ab6a1bc18161 id-ms:e62b09365ba24bfeb475a8704dd6c37104669bf6
    ja:72c82e4d2acc91d8a00adabec8f50d2e7c1266e4 ka-hy:912d07579523bce90740b97f6c34507873ecd3dd kk-ky:2c7ee4f5d434a94861f4b47bc2fa406a59605ee1
    ko:f9bdfb76ffc02fc10a2ae16b1b759f62f5679b08 ku:de6b8d4792a4e1aaaba0ccf8cc228ff0fa72f65a lt-lv:86b59bf69fd4cba0d93dbf651f8c6f20320f57d8
    mn:a41a44c3da359041fa0ba9e0a9220cd4bd11a799 my:43675ed1906ef782fd3e6638925d9512b7a50d9a nl-sv-no-da-is-af:3899856af968762647f00c6d296a93497e87b93b
    pl-cs-sk:793fdfaa21522e330f0e2d62b8bd8154be4d40df ro-sq:46092b338d97dc2892daa5025f33ea5ce5cccf6c
    ta-te-kn-ml:023013fca051f4992c716fc187a42eb3ffd15deb tg:4890e8659d226ac50c34392eb592f522c1387aa7 th-lo:63c26a1290c918b402e7cb198f3a9e934bc73ff5
    tk:4747052681da3087fc354083ac8924fad98e2e24 tr-az:1aaa2c366bd33dc6d269f126d5704a2b4aecc2c7 tt-ba:a1416247f9cfb009222f5ae4fe6ee2463b132fdb
    uz:c401f86636f691edb358866ac1deafed68cc812f vi:eeb9ddeb0ea627bf6e808eb1381d3c5a2d6fd790 yue:072482a3ba57013df0d1028769ff7af8dfa1e42d
    zh:ba43ae0609a817720c61a403bf7f7dd3039740b4
""".split())
HINT = 3.0                                       # how hard his vocabulary pulls: at the library's own 1.5 less, a name he saved was still heard as another
_LOCK, _READY = threading.Lock(), {}             # one clip at a time: a loaded model is one memory
atexit.register(_READY.clear)                    # ...let go while wasmtime can still close it


def model_for(lang: str) -> str:
    want = lang.lower().split('-')[0]
    if m := next((m for m in MODELS if want in m.split('-')), None): return m
    raise RuntimeError(f"TinyASR has no model for language {lang!r} - it has {', '.join(sorted({x for m in MODELS for x in m.split('-')}))}")


def _file(path: str, sha: str) -> bytes:
    "A file of the pinned commit, kept in Taskuary's folder; one that is not that commit's own is never used."
    from .config import home
    at = home() / 'voice-models' / f'{sha[:12]}-{path.rsplit("/", 1)[-1]}'
    ours = lambda b: hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest() == sha
    if at.exists() and ours(b := at.read_bytes()): return b
    r = requests.get(f'https://raw.githubusercontent.com/dkaraush/tinyasr/{COMMIT}/{path}', timeout=300); r.raise_for_status()
    if not ours(r.content): raise RuntimeError(f'{path} came down damaged - try again')
    at.parent.mkdir(parents=True, exist_ok=True); tmp = at.with_suffix(f'.{os.getpid()}.part'); tmp.write_bytes(r.content); os.replace(tmp, at)
    return r.content


class Ear:
    "One model, loaded."
    def __init__(self, name: str):
        w = deps.need('wasmtime', 'TinyASR'); eng = w.Engine(); self.st, link = w.Store(eng), w.Linker(eng)
        link.define_func('env', 'now', w.FuncType([], [w.ValType.f64()]), time.monotonic)
        self.x = link.instantiate(self.st, w.Module(eng, _file(*WASM))).exports(self.st); self.mem = self.x['memory']
        asr, vad = gzip.decompress(_file(f'models/{name}.tzf.gz', MODELS[name])), gzip.decompress(_file(*VAD))
        self.err, a, v = self.f('alloc', 512), self.put(asr), self.put(vad)
        self.m = self.f('load', a, len(asr), v, len(vad), self.err, 512)
        self.f('dealloc', a, len(asr)); self.f('dealloc', v, len(vad))
        if not self.m: raise RuntimeError(f'TinyASR could not load its model: {self.text(self.err)}')
        self.langs = [self.text(self.f('lang', self.m, i)) for i in range(self.f('lang_count', self.m))]

    def f(self, name, *a): return self.x['tinyasr_' + name](self.st, *a)
    def put(self, b: bytes) -> int: p = self.f('alloc', len(b)); self.mem.write(self.st, b, p); return p
    def text(self, p: int) -> str:
        out = b''
        while p:
            c = bytes(self.mem.read(self.st, p, min(p + 4096, self.mem.data_len(self.st)))); head, end, _ = c.partition(b'\0'); out += head
            if end or not c: break
            p += len(c)
        return out.decode('utf8', 'replace')

    def hear(self, pcm: bytes, lang: str, terms=()) -> str:
        "Mono 16 kHz float32 samples -> what was said."
        code = next((x for x in self.langs if x.lower() == lang.lower()), None) or next((x for x in self.langs if x.lower().split('-')[0] == lang.lower().split('-')[0]), lang)
        held = [(p, len(b)) for b in (code.encode() + b'\0', ', '.join(terms).encode() + b'\0', pcm or bytes(4)) if (p := self.put(b))]
        h = self.f('file_new', self.m, held[0][0], 0, self.err, 512)
        try:
            if not h: raise RuntimeError(f'TinyASR: {self.text(self.err)}')
            if terms: self.f('file_set_context', h, held[1][0], 0, 0, HINT)
            self.f('file_push', h, held[2][0], len(pcm) // 4); self.f('file_finish', h); said = ''
            while p := self.f('file_next', h):
                for o in json.loads(self.text(p)): said += ('' if o.get('join') or not said else ' ') + o['text']
            return said.strip()
        finally:
            if h: self.f('file_free', h)
            for p, n in held: self.f('dealloc', p, n)


def samples(data: bytes) -> bytes:
    "Any clip - the browser's webm, a phone's ogg, a wav - as mono 16 kHz float32."
    av = deps.need('av', 'TinyASR'); to, out = av.AudioResampler(format='flt', layout='mono', rate=16000), b''
    with av.open(io.BytesIO(data), mode='r') as clip:
        for frame in (*clip.decode(audio=0), None): out += b''.join(bytes(p.planes[0])[:p.samples * 4] for p in to.resample(frame))
    return out


def transcribe(cfg: dict, data: bytes, terms=()) -> tuple:
    lang = str(cfg.get('language') or 'en').strip(); name = model_for(lang); pcm = samples(data)
    with _LOCK:
        if name not in _READY: _READY.clear(); _READY[name] = Ear(name)          # ...one kept: each is some 90 MB of memory
        try: return _READY[name].hear(pcm, lang, terms), f'TinyASR {name}'
        except Exception: _READY.clear(); raise                                  # a memory that failed once is not heard with again
