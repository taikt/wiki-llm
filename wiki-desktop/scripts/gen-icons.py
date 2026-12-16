#!/usr/bin/env python3
"""
Generate Wiki app icons — atom/orbital style (similar to Electron logo).

Requires: pip install Pillow
Run from wiki-desktop/: python scripts/gen-icons.py
"""
import math
import os
import sys

try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:
    print("Pillow not found. Installing…")
    os.system(f"{sys.executable} -m pip install Pillow")
    from PIL import Image, ImageDraw, ImageFilter


# ── Colour palette ────────────────────────────────────────────────────────────
BG_CENTER  = (58,  45, 110)   # lighter indigo core
BG_EDGE    = (18,  14,  48)   # deep navy edge
ORBIT_CLR  = (160, 185, 255, 200)   # soft periwinkle, semi-transparent
NUCLEUS    = (230, 240, 255, 255)   # near-white glow


def lerp(a: int, b: int, t: float) -> int:
    return int(a + (b - a) * t)


def draw_wiki_icon(size: int) -> Image.Image:
    """Return an RGBA icon of `size`×`size` pixels."""
    scale = 4                              # super-sample for anti-aliasing
    S = size * scale
    img  = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx = cy = S / 2
    R = S / 2

    # ── Background gradient circle ────────────────────────────────────────────
    # Draw from outside in so the centre colour wins last
    steps = int(R) + 1
    for i in range(steps, 0, -1):
        t = i / R          # 1 at edge, 0 at centre
        r = lerp(BG_CENTER[0], BG_EDGE[0], t)
        g = lerp(BG_CENTER[1], BG_EDGE[1], t)
        b = lerp(BG_CENTER[2], BG_EDGE[2], t)
        draw.ellipse([cx - i, cy - i, cx + i, cy + i], fill=(r, g, b, 255))

    # ── Three orbital ellipses at 0°, 60°, 120° ──────────────────────────────
    lw    = max(2, round(S / 80))
    orb_rx = R * 0.62
    orb_ry = R * 0.23
    n_pts  = max(360, S)

    for angle_deg in (0, 60, 120):
        rot = math.radians(angle_deg)
        pts = []
        for i in range(n_pts + 1):
            theta = 2 * math.pi * i / n_pts
            ex = orb_rx * math.cos(theta)
            ey = orb_ry * math.sin(theta)
            x = ex * math.cos(rot) - ey * math.sin(rot) + cx
            y = ex * math.sin(rot) + ey * math.cos(rot) + cy
            pts.append((x, y))
        draw.line(pts, fill=ORBIT_CLR, width=lw)

    # ── Nucleus glow ──────────────────────────────────────────────────────────
    nr = max(3, round(R * 0.10))
    for halo in range(nr + int(R * 0.06), nr - 1, -1):
        alpha = int(255 * (1 - (halo - nr) / max(1, int(R * 0.06))))
        draw.ellipse([cx - halo, cy - halo, cx + halo, cy + halo],
                     fill=(230, 240, 255, alpha))

    # ── Down-sample with anti-aliasing ────────────────────────────────────────
    return img.resize((size, size), Image.LANCZOS)


def save_png(img: Image.Image, path: str) -> None:
    img.save(path, format="PNG")
    print(f"  ✓  {path}")


def save_ico(path: str, sizes=(16, 24, 32, 48, 64, 128, 256)) -> None:
    """Build a multi-resolution .ico from the largest size down."""
    biggest = draw_wiki_icon(256)
    biggest.save(path, format="ICO", sizes=[(s, s) for s in sizes])
    print(f"  ✓  {path}")


def main() -> None:
    script_dir   = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(script_dir)          # wiki-desktop/
    out_icons    = os.path.join(project_root, "assets", "icons")
    out_assets   = os.path.join(project_root, "assets")

    os.makedirs(out_icons, exist_ok=True)

    print("Generating Wiki icons…\n")

    # PNG set for Linux AppImage / generic use
    for sz in (16, 32, 48, 64, 128, 256, 512):
        save_png(draw_wiki_icon(sz), os.path.join(out_icons, f"icon_{sz}x{sz}.png"))

    # Tray icons (32 px base, 64 @2x for Hi-DPI)
    save_png(draw_wiki_icon(32), os.path.join(out_assets, "tray-icon.png"))
    save_png(draw_wiki_icon(64), os.path.join(out_assets, "tray-icon@2x.png"))

    # Generic icon.png (512 px for macOS / electron-builder fallback)
    save_png(draw_wiki_icon(512), os.path.join(out_assets, "icon.png"))

    # Windows ICO (multi-size)
    save_ico(os.path.join(out_assets, "icon.ico"))

    print("\nDone! Rebuild the desktop app to apply new icons.")


if __name__ == "__main__":
    main()
