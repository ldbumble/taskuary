# CARD DESIGN D, THE PROOF (not a test): the card gallery shot on master (before) and on card design D (after), made into one picture per shot -
# before on the left, after on the right (card-pairs.py) - and each action card's press as three frames side by side: before the press, after
# it, and a press that failed (the gallery's SIZE=1 runs: <kind>-press-0, <kind>-press-1, <kind>-fails-1), wide, on a phone and in the dark.
# A README.md table links every picture. Demo world only: the galleries are shot on the fixture's invented tasks.
#   python website/browser/card-d-proof.py <before> <after> <size wide> <size narrow> <size dark> <out folder>
import importlib.util
import sys
from pathlib import Path

from PIL import Image, ImageDraw

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("card_pairs", here / "card-pairs.py")
pairs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pairs)

KEEP = ("-wide", "-narrow", "-dark")       # ...every shape's three looks, and every shot of a press on it (no -all, no viewer zooms)


def wanted(stem: str) -> bool:
    return not stem.endswith("-all") and "-viewer-" not in stem and "-narrow-" not in stem


def press_crop(path: Path) -> Image.Image:
    """A SIZE=1 shot is the whole app at 1440 (its task's chat in the middle pane) or a phone at 430: its chat's column, trimmed to what is drawn."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if w > 900:
        im = im.crop((445, 200, 1120, h - 120))
    else:
        im = im.crop((0, 60, w, h - 90))
    paper = max(im.resize((max(1, im.size[0] // 8), max(1, im.size[1] // 8))).getcolors(1 << 16), key=lambda c: c[0])[1]
    box = pairs.ImageChops.difference(im, Image.new("RGB", im.size, paper)).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
    return im.crop((max(0, box[0] - 8), max(0, box[1] - 8), min(im.size[0], box[2] + 8), min(im.size[1], box[3] + 8))) if box else im


def strip(ims, labels, out: Path) -> None:
    gap, head = 24, 28
    ims = [press_crop(i) for i in ims]
    sheet = Image.new("RGB", (sum(i.size[0] for i in ims) + gap * (len(ims) - 1), max(i.size[1] for i in ims) + head), "white")
    d, x = ImageDraw.Draw(sheet), 0
    for im, label in zip(ims, labels):
        d.text((x + 4, 6), label, fill=(70, 70, 70))
        sheet.paste(im, (x, head))
        x += im.size[0] + gap
    sheet.quantize(colors=128, method=Image.Quantize.MEDIANCUT).save(out, optimize=True)


def main() -> None:
    before, after, sw, sn, sd, out = (Path(p) for p in sys.argv[1:7])
    (out / "pairs").mkdir(parents=True, exist_ok=True)
    (out / "press").mkdir(parents=True, exist_ok=True)
    shots = sorted(p.stem for p in after.glob("*.png") if wanted(p.stem) and (before / p.name).exists())
    for n in shots:
        pairs.pair(before / f"{n}.png", after / f"{n}.png", out / "pairs" / f"{n}.png")
    kinds = sorted({p.stem.rsplit("-", 2)[0] for p in sw.glob("*-press-0.png")})
    press = {}
    for k in kinds:
        for view, d in (("wide", sw), ("narrow", sn), ("dark", sd)):
            frames = [(d / f"{k}-press-0.png", "before the press"), (d / f"{k}-press-1.png", "after the press"), (d / f"{k}-fails-1.png", "a press that failed"),
                      (d / f"{k}-no-1.png", "his no")]
            got = [(f, l) for f, l in frames if f.exists()]
            if len(got) < 2:
                continue
            strip([f for f, _ in got], [l for _, l in got], out / "press" / f"{k}-{view}.png")
            press.setdefault(k, []).append(view)
    by = {}
    for n in shots:
        k, _, rest = n.partition("-")
        by.setdefault(k, []).append(rest)
    rows = ["# Card design D: before and after", "",
            "Every card the gallery draws (`website/browser/card-gallery.mjs`), shot on master before card design D and on this branch after it,",
            "side by side - before on the left, after on the right (`website/browser/card-pairs.py`). Then each action card's press: before it, after it,",
            "a press that failed and his no, wide (1440 px), on a phone (430 px) and in the dark. Demo world, invented people.", "",
            "## Every kind, before | after", "", "| kind | shots |", "|---|---|"]
    for k in sorted(by):
        rows.append(f"| {k} | " + " · ".join(f"[{r}](pairs/{k}-{r}.png)" for r in sorted(by[k], key=lambda r: (KEEP.index('-' + r) if '-' + r in KEEP else 9, r))) + " |")
    rows += ["", "## Each action card's press: before · after · failed · his no", "", "| kind | wide | narrow | dark |", "|---|---|---|---|"]
    for k in sorted(press):
        rows.append(f"| {k} | " + " | ".join(f"[{v}](press/{k}-{v}.png)" if v in press[k] else "-" for v in ("wide", "narrow", "dark")) + " |")
    (out / "PICTURES.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"{len(shots)} pairs, {sum(len(v) for v in press.values())} press strips -> {out}")


if __name__ == "__main__":
    main()
