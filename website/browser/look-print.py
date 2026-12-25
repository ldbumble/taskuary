"""Throwaway: every picture of a folder printed into the job's log as webp text, and every note beside them."""
import base64, io, pathlib, sys
from PIL import Image
for p in sorted(pathlib.Path(sys.argv[1]).rglob('*')):
    if p.suffix in ('.png', '.jpg'):
        out = io.BytesIO()
        Image.open(p).convert('RGB').save(out, 'WEBP', quality=int(sys.argv[2]) if len(sys.argv) > 2 else 78, method=4)
        s = base64.b64encode(out.getvalue()).decode()
        name = '_'.join(p.relative_to(sys.argv[1]).with_suffix('').parts)
        for i in range(0, len(s), 4000): print(f'PIC {name} {s[i:i + 4000]}')
    elif p.suffix in ('.mp4', '.bin'):
        s = base64.b64encode(p.read_bytes()).decode()
        for i in range(0, len(s), 4000): print(f'PIC {p.name} {s[i:i + 4000]}')
    elif p.suffix == '.txt' and p.stat().st_size < 400000:
        for line in p.read_text(encoding='utf-8', errors='replace').splitlines(): print(f'NOTE {p.stem} {line}')
