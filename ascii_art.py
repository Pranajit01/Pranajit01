#!/usr/bin/env python3
"""
ascii_art.py — turn any image into an animated, self-typing ASCII SVG.

USAGE
-----
Run with no arguments:

    python3 ascii_art.py

It looks in  ~/Downloads/ascii  (creating the folder the first time you run
it if it doesn't exist yet), finds the image you dropped in there, and
writes an animated .svg with the same name next to it.

  ~/Downloads/ascii/photo.jpg   -->   ~/Downloads/ascii/photo.svg

If more than one image is in the folder, the most recently modified one
is used, and the others are listed so you know which one was picked.

The SVG types itself out line by line, terminal-style — each row is
revealed left to right with a small block cursor sweeping across it —
then freezes once the whole image has been "typed". It uses pure SMIL
animation (<animate> tags), which GitHub's SVG renderer supports, so it
will play if you drop the SVG into a GitHub README as an <img>.

Only dependency: Pillow.   pip install pillow
"""

import os
import sys
import glob
from PIL import Image, ImageOps

# ----------------------------------------------------------------------
# Config — tweak these if you want a different look
# ----------------------------------------------------------------------

TARGET_DIR = os.path.join(os.path.expanduser("~"), "Downloads", "ascii")

COLS = 100                 # characters per row
FONT_SIZE = 14              # px
CHAR_W = FONT_SIZE * 0.6    # monospace cell width
LINE_H = FONT_SIZE * 1.25   # monospace cell height
CHAR_ASPECT = CHAR_W / LINE_H   # used to correct row count for image aspect

# dark -> light ramp. Bright pixels land on the space at the end, so
# bright / blown-out areas of the source photo wash out to blank space.
RAMP = "@%#*+=-:. "

BG_COLOR = "#0d1117"        # GitHub-dark-ish background
FG_COLOR = "#c9d1d9"        # light gray text
CURSOR_COLOR = "#58a6ff"    # sweeping block cursor

TOTAL_TYPE_SECONDS = 5.0    # how long the whole reveal takes, tune to taste
MIN_ROW_DURATION = 0.02     # floor so huge images don't animate instantly

PADDING = 24                # px, around the ascii grid

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tiff", ".tif"}


# ----------------------------------------------------------------------
# Image -> ASCII grid
# ----------------------------------------------------------------------

def find_source_image(folder):
    candidates = [
        f for f in glob.glob(os.path.join(folder, "*"))
        if os.path.isfile(f) and os.path.splitext(f)[1].lower() in IMAGE_EXTS
    ]
    if not candidates:
        return None, []
    candidates.sort(key=os.path.getmtime, reverse=True)
    return candidates[0], candidates[1:]


def image_to_ascii_grid(path, cols=COLS):
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)          # respect phone camera rotation
    im = im.convert("L")                       # grayscale
    im = ImageOps.autocontrast(im, cutoff=1)    # spread the tonal range out

    w, h = im.size
    rows = max(1, round((h / w) * cols * CHAR_ASPECT))
    im = im.resize((cols, rows), Image.LANCZOS)

    pixels = im.load()
    ramp_len = len(RAMP) - 1
    grid = []
    for y in range(rows):
        row_chars = []
        for x in range(cols):
            brightness = pixels[x, y]           # 0 (dark) .. 255 (bright)
            idx = int(brightness / 255 * ramp_len)
            row_chars.append(RAMP[idx])
        grid.append("".join(row_chars))
    return grid


# ----------------------------------------------------------------------
# ASCII grid -> animated SVG
# ----------------------------------------------------------------------

def escape_xml(s):
    return (
        s.replace("&", "&amp;")
         .replace("<", "&lt;")
         .replace(">", "&gt;")
    )


def build_svg(grid, cols=COLS):
    rows = len(grid)
    row_px_w = cols * CHAR_W
    svg_w = row_px_w + PADDING * 2
    svg_h = rows * LINE_H + PADDING * 2

    row_duration = max(TOTAL_TYPE_SECONDS / rows, MIN_ROW_DURATION)

    defs = []
    body = []

    for i, row in enumerate(grid):
        y = PADDING + (i + 1) * LINE_H - LINE_H * 0.28   # baseline offset
        start_t = i * row_duration
        clip_id = f"clip{i}"
        text = escape_xml(row)

        # clip-path rect that grows from 0 -> full row width, revealing
        # the row's text left to right like it's being typed.
        defs.append(
            f'<clipPath id="{clip_id}">'
            f'<rect x="{PADDING}" y="{PADDING + i * LINE_H}" '
            f'width="0" height="{LINE_H}">'
            f'<animate attributeName="width" from="0" to="{row_px_w}" '
            f'begin="{start_t:.3f}s" dur="{row_duration:.3f}s" '
            f'fill="freeze" calcMode="linear"/>'
            f'</rect>'
            f'</clipPath>'
        )

        body.append(
            f'<text x="{PADDING}" y="{y:.2f}" clip-path="url(#{clip_id})" '
            f'textLength="{row_px_w}" lengthAdjust="spacingAndGlyphs">'
            f'{text}</text>'
        )

        # sweeping block cursor for this row: moves across during the
        # row's reveal window, then disappears (fill="freeze" on opacity
        # leaves it hidden once the row is done -- the image "freezes").
        body.append(
            f'<rect class="cursor" y="{PADDING + i * LINE_H}" '
            f'width="{CHAR_W:.2f}" height="{LINE_H:.2f}" opacity="0">'
            f'<animate attributeName="x" from="{PADDING}" '
            f'to="{PADDING + row_px_w - CHAR_W:.2f}" '
            f'begin="{start_t:.3f}s" dur="{row_duration:.3f}s" '
            f'fill="freeze" calcMode="linear"/>'
            f'<animate attributeName="opacity" values="0;1;1;0" '
            f'keyTimes="0;0.01;0.9;1" '
            f'begin="{start_t:.3f}s" dur="{row_duration:.3f}s" fill="freeze"/>'
            f'</rect>'
        )

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w:.0f}" height="{svg_h:.0f}"
     viewBox="0 0 {svg_w:.0f} {svg_h:.0f}">
  <defs>
    {''.join(defs)}
  </defs>
  <rect x="0" y="0" width="{svg_w:.0f}" height="{svg_h:.0f}" fill="{BG_COLOR}"/>
  <style>
    text {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "Courier New", monospace;
      font-size: {FONT_SIZE}px;
      fill: {FG_COLOR};
      white-space: pre;
    }}
    .cursor {{ fill: {CURSOR_COLOR}; }}
  </style>
  <g>
    {''.join(body)}
  </g>
</svg>
'''
    return svg


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------

def main():
    os.makedirs(TARGET_DIR, exist_ok=True)

    src, others = find_source_image(TARGET_DIR)
    if src is None:
        print(f"No image found in {TARGET_DIR}")
        print("Drop a .jpg/.png/.webp/etc in there and run this again.")
        return

    if others:
        print(f"Multiple images found — using the most recent: {os.path.basename(src)}")
        print("Others in the folder (ignored this run):")
        for o in others:
            print(f"  - {os.path.basename(o)}")

    print(f"Reading {src} ...")
    grid = image_to_ascii_grid(src)
    svg = build_svg(grid)

    out_path = os.path.splitext(src)[0] + ".svg"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)

    print(f"Wrote {out_path}  ({len(grid)} rows x {COLS} cols)")


if __name__ == "__main__":
    main()
