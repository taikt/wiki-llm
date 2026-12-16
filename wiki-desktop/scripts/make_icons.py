"""
Generate Wiki tray icons and app icons.
Run: python build/make_icons.py  (from wiki-desktop directory)
"""
from PIL import Image, ImageDraw
import os, struct, zlib

def make_icon(size: int, out_path: str) -> None:
    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = max(1, size // 16)
    # Purple circle background
    d.ellipse([0, 0, size - 1, size - 1], fill=(124, 58, 237, 255))
    # White book/page
    pad = size // 5
    d.rectangle([pad, pad, size - pad - 1, size - pad - 1], fill=(255, 255, 255, 200))
    # Lines representing text
    lx1, lx2 = pad + m * 2, size - pad - m * 2
    for i in range(3):
        ly = pad + m * 3 + i * (m * 3)
        if ly < size - pad - m * 2:
            d.line([lx1, ly, lx2, ly], fill=(124, 58, 237, 255), width=max(1, m))
    os.makedirs(os.path.dirname(out_path) or '.', exist_ok=True)
    img.save(out_path)
    print(f'  ✓ {out_path} ({size}x{size})')


def make_ico(out_path: str) -> None:
    """Create a .ico file — 256x256 must be first (electron-builder requires ≥256x256)."""
    sizes = [256, 128, 64, 48, 32, 16]
    images = []
    for s in sizes:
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
        images.append(img)
    # Save with 256x256 as primary image
    images[0].save(out_path, format='ICO', sizes=[(s, s) for s in sizes], append_images=images[1:])
    print(f'  ✓ {out_path} ({len(sizes)} sizes)')


if __name__ == '__main__':
    import sys
    # Run from wiki-desktop directory
    base = os.path.dirname(os.path.abspath(__file__))

    print('Generating tray icons...')
    make_icon(16, os.path.join(base, 'tray-icon.png'))
    make_icon(32, os.path.join(base, 'tray-icon@2x.png'))

    print('Generating app icons...')
    icons_dir = os.path.join(base, 'icons')
    for s in [16, 32, 48, 64, 128, 256, 512]:
        make_icon(s, os.path.join(icons_dir, f'icon_{s}x{s}.png'))

    print('Generating Windows .ico...')
    make_ico(os.path.join(base, 'icon.ico'))

    print('Done!')
