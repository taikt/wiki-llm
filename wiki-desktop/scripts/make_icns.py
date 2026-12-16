"""
Generate icon.icns for macOS from scratch.
Run: python build/make_icns.py  (from wiki-desktop directory)
"""
from PIL import Image, ImageDraw
import struct, io, os

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)))


def make_img(s: int) -> bytes:
    img = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = max(1, s // 16)
    d.ellipse([0, 0, s - 1, s - 1], fill=(124, 58, 237, 255))
    pad = s // 5
    d.rectangle([pad, pad, s - pad - 1, s - pad - 1], fill=(255, 255, 255, 200))
    lx1, lx2 = pad + m * 2, s - pad - m * 2
    for i in range(3):
        ly = pad + m * 3 + i * (m * 3)
        if ly < s - pad - m * 2:
            d.line([lx1, ly, lx2, ly], fill=(124, 58, 237, 255), width=max(1, m))
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


type_map = {16: 'icp4', 32: 'icp5', 48: 'icp6', 128: 'ic07', 256: 'ic08', 512: 'ic09', 1024: 'ic10'}
sizes = [16, 32, 48, 128, 256, 512]

chunks = []
for s in sizes:
    t = type_map[s].encode('ascii')
    data = make_img(s)
    chunks.append((t, data))

total = 8 + sum(8 + len(d) for _, d in chunks)
out = io.BytesIO()
out.write(b'icns')
out.write(struct.pack('>I', total))
for t, d in chunks:
    out.write(t)
    out.write(struct.pack('>I', 8 + len(d)))
    out.write(d)

icns_path = os.path.join(BASE, '..', 'assets', 'icon.icns')
with open(icns_path, 'wb') as f:
    f.write(out.getvalue())
print(f'Saved {icns_path}')
