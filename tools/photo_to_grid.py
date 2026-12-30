#!/usr/bin/env python3
"""Convert a photo into profile/avatar-grid.json (7 shade levels, 0-6).

The header card draws your portrait out of contribution-style squares.
This tool turns any photo into the grid of shade levels it needs:

  * square center-crop (use a photo where your face fills the frame)
  * contrast / colour / sharpness enhancement so features survive
    at small size
  * saturation-aware luminance mapping: dark or strongly coloured
    pixels (hair, beard, a bright turban or cap) read as "ink",
    bright low-saturation background drops to level 0
  * percentile mapping to levels 1-6, so every photo uses the
    full shade range

Requires Pillow (the only non-stdlib dependency in this repo, and
only for this one-time conversion — rendering itself is pure stdlib):

    pip install Pillow
    python tools/photo_to_grid.py --input me.jpg
    python tools/photo_to_grid.py --input me.jpg --size 56
"""
import argparse
import json
import os
import sys

try:
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
except ImportError:
    sys.exit("Pillow is required for this tool: pip install Pillow")


def enhance(img):
    img = ImageOps.autocontrast(img, cutoff=1)
    img = ImageEnhance.Color(img).enhance(1.25)
    img = ImageEnhance.Contrast(img).enhance(1.08)
    img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=140, threshold=2))
    return img


def to_grid(img, size):
    # Square center-crop, then downscale to the grid resolution.
    w, h = img.size
    side = min(w, h)
    img = img.crop(((w - side) // 2, (h - side) // 2,
                    (w + side) // 2, (h + side) // 2))
    img = enhance(img).resize((size, size), Image.LANCZOS).convert("RGB")

    values = []  # (is_background, ink) per pixel, row-major
    for r, g, b in img.getdata():
        lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
        mx, mn = max(r, g, b), min(r, g, b)
        sat = 0.0 if mx == 0 else (mx - mn) / mx
        ink = (1.0 - lum) + 0.30 * max(0.0, sat - 0.30)
        background = lum > 0.92 and sat < 0.12
        values.append((background, ink))

    # Percentile-map the non-background ink values onto levels 1-6
    # (gamma < 1 lifts mid-tones so facial detail stays readable).
    ink_sorted = sorted(ink for bg, ink in values if not bg)
    n = len(ink_sorted)

    def level(bg, ink):
        if bg or n == 0:
            return 0
        lo, hi = 0, n
        while lo < hi:  # bisect_left
            mid = (lo + hi) // 2
            if ink_sorted[mid] < ink:
                lo = mid + 1
            else:
                hi = mid
        rank = lo / max(1, n - 1)
        return min(6, 1 + int((rank ** 0.92) * 6))

    flat = [level(bg, ink) for bg, ink in values]
    return [flat[i * size:(i + 1) * size] for i in range(size)]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", required=True, help="photo file (jpg/png/…)")
    parser.add_argument(
        "--output",
        default=os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), "profile", "avatar-grid.json"),
        help="where to write the grid JSON (default: profile/avatar-grid.json)")
    parser.add_argument("--size", type=int, default=72,
                        help="grid width/height in squares (default: 72; "
                             "56 is chunkier, 72 keeps more facial detail)")
    args = parser.parse_args()

    grid = to_grid(Image.open(args.input), args.size)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        json.dump(grid, fh)
    counts = {lvl: sum(row.count(lvl) for row in grid) for lvl in range(7)}
    print(f"wrote {args.size}x{args.size} grid to {args.output}")
    print(f"level counts: {counts}")
    print("next: python profile/render.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
