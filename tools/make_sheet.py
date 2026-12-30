#!/usr/bin/env python3
"""Builds a side-by-side before/after contact sheet JPEG from two benchmark image folders or tags.

Usage (via lauf4.py werkzeug or standalone):
    python make_sheet.py --before <dir_or_tag> --after <dir_or_tag> [--maps tatooine,hoth] [--views chase,sun] [--out sheet.jpg]

Reads OMEGA_OUT if --out is relative or omitted. Strictly 7-bit ASCII.
"""
import argparse
import os
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError as exc:
    sys.exit("ERROR [make_sheet]: Pillow (PIL) is required: %s" % exc)


def collect_pairs(before_dir: Path, after_dir: Path, before_tag: str, after_tag: str, maps, views):
    pairs = []
    after_files = sorted(after_dir.glob("*_%s.jpg" % after_tag))
    for af in after_files:
        stem = af.stem
        suffix = "_" + after_tag
        if not stem.endswith(suffix):
            continue
        base = stem[: -len(suffix)]
        parts = base.rsplit("_", 1)
        if len(parts) != 2:
            continue
        m_name, v_name = parts
        if maps and m_name not in maps:
            continue
        if views and v_name not in views:
            continue
        bf = before_dir / ("%s_%s.jpg" % (base, before_tag))
        pairs.append((base, bf if bf.exists() else None, af))
    return pairs


def make_sheet(pairs, out_path: Path, cell_w: int = 640, cell_h: int = 360):
    if not pairs:
        sys.exit("ERROR [make_sheet]: no matching image pairs found")
    pad = 8
    header_h = 26
    row_h = cell_h + header_h + pad
    sheet_w = cell_w * 2 + pad * 3
    sheet_h = row_h * len(pairs) + pad
    canvas = Image.new("RGB", (sheet_w, sheet_h), (18, 20, 24))
    draw = ImageDraw.Draw(canvas)
    for idx, (label, bf, af) in enumerate(pairs):
        y0 = pad + idx * row_h
        draw.text((pad + 4, y0 + 5), "%s  [LEFT: BEFORE | RIGHT: AFTER]" % label, fill=(230, 234, 240))
        for col_i, path in enumerate((bf, af)):
            x0 = pad + col_i * (cell_w + pad)
            if path is not None and path.exists():
                with Image.open(path) as im:
                    tile = im.convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
                canvas.paste(tile, (x0, y0 + header_h))
            else:
                draw.rectangle([x0, y0 + header_h, x0 + cell_w, y0 + header_h + cell_h], fill=(42, 32, 32))
                draw.text((x0 + 16, y0 + header_h + 16), "missing", fill=(220, 140, 140))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, "JPEG", quality=90)
    print("make_sheet: wrote %s (%d pairs, %dx%d)" % (out_path, len(pairs), sheet_w, sheet_h))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before-dir", required=True)
    ap.add_argument("--after-dir", required=True)
    ap.add_argument("--before-tag", default="before")
    ap.add_argument("--after-tag", default="after")
    ap.add_argument("--maps", default="")
    ap.add_argument("--views", default="")
    ap.add_argument("--out", default="compare_sheet.jpg")
    ap.add_argument("--width", type=int, default=640)
    args = ap.parse_args()

    maps = [m.strip() for m in args.maps.split(",") if m.strip()]
    views = [v.strip() for v in args.views.split(",") if v.strip()]
    out_p = Path(args.out)
    if not out_p.is_absolute():
        out_p = Path(os.environ.get("OMEGA_OUT", ".")) / out_p
    cell_h = int(round(args.width * 9.0 / 16.0))
    pairs = collect_pairs(Path(args.before_dir), Path(args.after_dir), args.before_tag, args.after_tag, maps, views)
    make_sheet(pairs, out_p, args.width, cell_h)


if __name__ == "__main__":
    main()
