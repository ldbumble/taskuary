# CARD PAIRS (not a test): two card galleries (card-gallery.mjs) - one shot on the code before a change, one after - made into one picture
# per shot, before on the left and after on the right, each cropped to the chat's card column and to what is drawn in it, and saved small
# (a 128-colour PNG) to look at or commit beside the change. Demo world only: the galleries are shot on the fixture's invented tasks.
#   python website/browser/card-pairs.py <before folder> <after folder> <out folder> [shot name ...]
# With no names, every shot both folders hold. A shot one of them lacks is said and skipped.
#   python website/browser/card-pairs.py --press <gallery folder> <out folder>
# ...and each card BEFORE AND AFTER ITS PRESS, from one gallery (the owner, 2026-12-12: "check the ui/ux after each press is the same and don't
# have extra buttons after"): <shape>-wide beside each <shape>-<press> the gallery shot after pressing it, as <shape>-<press>-press.png
import sys
from pathlib import Path

from PIL import Image, ImageChops

BG_PAD = 12


def cropped(path: Path) -> Image.Image:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    # ...a wide shot's chat column (its rail and its box at the foot are not the card); a narrow one whole
    if w > 900:
        im = im.crop((66, 96, min(w, 760), h - 110))   # ...inside the chat panel's own edge, which would hold the crop open
    # ...and down to what is drawn in it: the chat's own paper is the colour most of the shot is
    paper = max(im.resize((max(1, im.size[0] // 8), max(1, im.size[1] // 8))).getcolors(1 << 16), key=lambda c: c[0])[1]
    bg = Image.new("RGB", im.size, paper)
    box = ImageChops.difference(im, bg).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
    if box:
        im = im.crop((max(0, box[0] - BG_PAD), max(0, box[1] - BG_PAD), min(im.size[0], box[2] + BG_PAD), min(im.size[1], box[3] + BG_PAD)))
    return im


def pair(before: Path, after: Path, out: Path) -> None:
    a, b = cropped(before), cropped(after)
    gap = 24
    sheet = Image.new("RGB", (a.size[0] + gap + b.size[0], max(a.size[1], b.size[1])), "white")
    sheet.paste(a, (0, 0))
    sheet.paste(b, (a.size[0] + gap, 0))
    sheet.quantize(colors=128, method=Image.Quantize.MEDIANCUT).save(out, optimize=True)


NOT_PRESS = {'wide', 'narrow', 'dark', 'all', 'viewer', 'open', 'clip', 'deck', 'notes', 'sheet', 'downloaded', 'page2'}


def presses(folder: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for p in sorted(folder.glob('*-*.png')):
        shape, _, state = p.stem.partition('-')
        if state.endswith('-all'):
            continue
        if state.split('-')[0] in NOT_PRESS or not (folder / f'{shape}-wide.png').exists():
            continue
        # ...each whole where the gallery shot it whole (a card taller than the window): the -all of both, else the window's
        whole = (folder / f'{shape}-wide-all.png').exists() and (folder / f'{shape}-{state}-all.png').exists()
        a, b = (folder / f'{shape}-wide-all.png', folder / f'{shape}-{state}-all.png') if whole else (folder / f'{shape}-wide.png', p)
        pair(a, b, out / f'{shape}-{state}-press.png')
        print(f'{shape}-{state}: {out / (shape + "-" + state + "-press.png")}')


def main() -> None:
    if sys.argv[1] == '--press':
        return presses(Path(sys.argv[2]), Path(sys.argv[3]))
    before, after, out = (Path(p) for p in sys.argv[1:4])
    names = sys.argv[4:] or sorted(p.stem for p in before.glob("*.png") if (after / p.name).exists())
    out.mkdir(parents=True, exist_ok=True)
    for n in names:
        if not (before / f"{n}.png").exists() or not (after / f"{n}.png").exists():
            print(f"{n}: not in both galleries - skipped")
            continue
        pair(before / f"{n}.png", after / f"{n}.png", out / f"{n}.png")
        print(f"{n}: {out / (n + '.png')}")


if __name__ == "__main__":
    main()
