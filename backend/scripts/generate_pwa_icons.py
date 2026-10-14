"""Generate the PWA icon set from code (CHANGES.md C1).

CHANGES.md C1 asks for *real* PNG icons — 192x192, 512x512 and a 512x512
maskable variant with safe-zone padding — instead of the placeholder tiles the
scaffold shipped. Drawing them here keeps the set reproducible: run

    .venv/Scripts/python.exe backend/scripts/generate_pwa_icons.py

from the repository root and the files under `frontend/static/icons` are
rewritten. Pillow is already a hard dependency (SPEC.md section 2, image
pipeline), so this adds nothing to the stack.

Design: an amber-600 tile (SPEC.md section 9.0's primary colour) carrying a
white chef's hat, the same motif the recipe placeholders use. Everything is
drawn at four times the target size and downscaled with LANCZOS, which is what
keeps the curves smooth without pulling in an SVG renderer.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

# SPEC.md section 9.0 fixes amber-600 as the primary colour.
AMBER = (217, 119, 6, 255)
WHITE = (255, 255, 255, 255)

MASTER_SIZE = 512
# Drawing big and shrinking is the poor man's anti-aliasing.
SUPERSAMPLE = 4

REPO_ROOT = Path(__file__).resolve().parents[2]
ICON_DIR = REPO_ROOT / "frontend" / "static" / "icons"
FAVICON = REPO_ROOT / "frontend" / "static" / "favicon.png"

# A maskable icon is cropped to whatever shape the launcher likes, so the
# artwork must sit inside the inner 80 % "safe zone" and the background has to
# reach the very edge. 0.62 keeps the hat comfortably inside that circle.
MASKABLE_GLYPH_SCALE = 0.62

# Rounded-corner radius of the non-maskable tile, as a fraction of the size.
TILE_RADIUS_RATIO = 0.19


def _draw_hat(draw: ImageDraw.ImageDraw, size: int, scale: float) -> None:
    """Draw a white chef's hat centred in a `size` x `size` canvas."""
    cx = cy = size / 2
    # The hat is authored in a 512-space box, then scaled and centred.
    unit = size / 512
    glyph = unit * scale

    def point(x: float, y: float) -> tuple[float, float]:
        """Map 512-space coordinates, centred on the canvas."""
        return (cx + (x - 256) * glyph, cy + (y - 256) * glyph)

    def box(x0: float, y0: float, x1: float, y1: float) -> tuple[float, ...]:
        return (*point(x0, y0), *point(x1, y1))

    # Puffy top: three overlapping crowns make the classic cloud shape. They sit
    # high and wide so the silhouette is unmistakably a hat, not a light bulb.
    for x, y, r in ((160, 236, 92), (256, 208, 112), (352, 236, 92)):
        draw.ellipse(box(x - r, y - r, x + r, y + r), fill=WHITE)
    # Body, so the three circles read as one silhouette instead of three balls.
    draw.rectangle(box(160, 236, 352, 322), fill=WHITE)
    # Band: clearly wider than the body and nearly flat on the bottom, which is
    # what separates a chef's hat from a mushroom.
    draw.rounded_rectangle(
        box(132, 318, 380, 386),
        radius=14 * glyph,
        fill=WHITE,
        corners=(False, False, True, True),
    )


def _tile(size: int, *, maskable: bool, background: tuple[int, int, int, int]) -> Image.Image:
    """Render one icon: a tile plus the hat, at `size` x `size`."""
    canvas = size * SUPERSAMPLE
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    if maskable:
        # Full bleed: the launcher applies its own mask, so no transparent
        # corners — otherwise the icon looks cut off inside the mask.
        draw.rectangle((0, 0, canvas, canvas), fill=background)
    else:
        draw.rounded_rectangle(
            (0, 0, canvas - 1, canvas - 1),
            radius=canvas * TILE_RADIUS_RATIO,
            fill=background,
        )

    _draw_hat(draw, canvas, MASKABLE_GLYPH_SCALE if maskable else 0.78)
    return image.resize((size, size), Image.LANCZOS)


def main() -> None:
    ICON_DIR.mkdir(parents=True, exist_ok=True)

    icons = {
        # Chrome requires 192 and 512 for installability; the maskable variant
        # gets its own file so Android can crop it safely.
        "icon-192.png": _tile(192, maskable=False, background=AMBER),
        "icon-512.png": _tile(512, maskable=False, background=AMBER),
        "icon-512-maskable.png": _tile(512, maskable=True, background=AMBER),
        # iOS ignores the manifest icons and uses this one; it must be opaque.
        "apple-touch-icon.png": _tile(180, maskable=True, background=AMBER),
    }
    for name, image in icons.items():
        image.save(ICON_DIR / name, "PNG", optimize=True)
        print(f"wrote {ICON_DIR / name} ({image.width}x{image.height})")

    # The favicon shows in the browser tab on a light *and* a dark background,
    # so it keeps the rounded tile instead of a full-bleed square.
    favicon = _tile(48, maskable=False, background=AMBER)
    favicon.resize((32, 32), Image.LANCZOS).save(FAVICON, "PNG", optimize=True)
    print(f"wrote {FAVICON} (32x32)")


if __name__ == "__main__":
    main()
