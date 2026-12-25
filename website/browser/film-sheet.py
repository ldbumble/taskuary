"""Throwaway: each scene's frames as one sheet, only the ones that differ from the one before, each with its moment."""
import pathlib, sys
from PIL import Image, ImageChops, ImageDraw
src, out = map(pathlib.Path, sys.argv[1:3]); out.mkdir(parents=True, exist_ok=True)
for d in sorted(p for p in src.iterdir() if p.is_dir()):
    keep, last = [], None
    for f in sorted(d.glob('*.jpg')):
        im = Image.open(f).convert('RGB')
        if last is not None and im.size == last.size and max(x[1] for x in ImageChops.difference(im, last).resize((200, 130)).getextrema()) < 14: continue
        keep.append((int(f.stem), im)); last = im
    if not keep: continue
    keep = keep if len(keep) <= 12 else keep[:9] + keep[-3:]
    w = 300 if keep[-1][1].width < keep[-1][1].height else 640; cols = 6 if w == 300 else 3
    th = [(t, im.resize((w, im.height * w // im.width), Image.LANCZOS)) for t, im in keep]; h = max(im.height for _, im in th)
    sheet = Image.new('RGB', (cols * (w + 8), -(-len(th) // cols) * (h + 26)), 'white'); dr = ImageDraw.Draw(sheet)
    for i, (t, im) in enumerate(th):
        x, y = i % cols * (w + 8), i // cols * (h + 26); dr.text((x + 4, y + 6), f'{d.name}  {t} ms', fill='black'); sheet.paste(im, (x, y + 22))
    sheet.save(out / f'{d.name}.png')
