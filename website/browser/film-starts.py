"""Throwaway: of each filmed start, when anything was first on screen, when its words stood where they stay, and when nothing more moved."""
import pathlib, statistics, sys
from PIL import Image, ImageChops
src = pathlib.Path(sys.argv[1]); out = {}
def far(a, b, over): return sum(ImageChops.difference(a, b).histogram()[over:]) / (a.width * a.height)     # the share of the picture that differs
for d in sorted(p for p in src.iterdir() if p.is_dir()):
    fs = [(int(f.stem), Image.open(f).convert('L').resize((720, 450))) for f in sorted(d.glob('*.jpg'))]
    last, seen, whole = fs[-1][1], None, None
    for t, im in fs:
        lo, hi = im.getextrema()
        if seen is None and hi - lo > 90: seen = t
    for t, im in reversed(fs):
        if far(im, last, 40) > .004: break
        whole = t
    out.setdefault(d.name.split('-')[0], []).append((seen, whole, len(fs)))
for k, v in out.items():
    s, w = sorted(x[0] or 9999 for x in v), sorted(x[1] or 9999 for x in v)
    print(f'TIMES filmed {k}: first seen {statistics.median(s):.0f} ({s[0]}-{s[-1]}), as it stays {statistics.median(w):.0f} ({w[0]}-{w[-1]}), {len(v)} starts', v)
