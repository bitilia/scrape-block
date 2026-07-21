#!/usr/bin/env python3
"""
scramble_font.py — Generate a per-user anti-scrape font.

Pick a .ttf or .woff2 font when the program starts. It builds a new font whose
cmap is scrambled with a random reversible (derangement) permutation, so that
text you write scrambled in HTML renders as the real text on screen, while
scrapers reading the raw HTML/DOM only see gibberish.

Outputs (into an `out/` folder next to this script):
    <name>-scrambled-<id>.woff2   the web font
    <name>-scrambled-<id>.ttf     the same font as ttf
    mapping-<id>.json             real<->scrambled character maps
    encode.py                     helper CLI (copied) to encode/decode text
    demo-<id>.html                ready-to-open demo page

Run:  python3 scramble_font.py [optional/path/to/font.ttf]
"""

from __future__ import annotations

import json
import os
import random
import shutil
import string
import sys
import uuid

from fontTools.ttLib import TTFont, newTable
from fontTools.subset import Subsetter, Options


# Characters we scramble. Printable ASCII minus space and control chars.
# Space is deliberately excluded so word spacing / layout is preserved.
SCRAMBLE_CHARS = [c for c in (string.ascii_letters + string.digits +
                              string.punctuation)]

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "out")


def pick_file_via_dialog() -> str | None:
    """Open a simple 'select file' dialog. Returns None if unavailable."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return None
    try:
        root = tk.Tk()
        root.withdraw()  # hide the empty main window
        path = filedialog.askopenfilename(
            title="Select a font to scramble",
            filetypes=[("Fonts", "*.ttf *.otf *.woff2 *.woff"),
                       ("All files", "*.*")],
        )
        root.destroy()
        return path or None
    except Exception:
        return None


def choose_font_path() -> str:
    """CLI arg wins; otherwise show the file dialog; otherwise prompt."""
    if len(sys.argv) > 1:
        return sys.argv[1]
    path = pick_file_via_dialog()
    if path:
        return path
    # Headless fallback so the tool is still usable over SSH / CI.
    return input("No file dialog available. Enter path to a font file: ").strip()


def build_derangement(chars: list[str], rng: random.Random) -> dict[str, str]:
    """Return a bijection chars->chars with no fixed points (a derangement).

    A derangement guarantees every character is changed, so no character can
    ever leak its real value to a scraper.
    """
    n = len(chars)
    while True:
        shuffled = chars[:]
        rng.shuffle(shuffled)
        if all(a != b for a, b in zip(chars, shuffled)):
            return dict(zip(chars, shuffled))


def scramble_font(src_path: str, encode_map: dict[str, str], family: str):
    """Load src font and return (TTFont, list-of-kept-codepoints).

    encode_map: real_char -> scrambled_char.
    The new font is built so rendering `scrambled` draws the glyph of `real`.
    """
    font = TTFont(src_path)
    best = font.getBestCmap()  # {codepoint: glyphName}

    # Start from identity for every codepoint the font already knows, then
    # override the scrambled codepoints to point at the real char's glyph.
    new_cmap: dict[int, str] = dict(best)
    kept_codepoints = set(best.keys())

    for real, scrambled in encode_map.items():
        r_cp, s_cp = ord(real), ord(scrambled)
        if r_cp in best:  # only remap chars the font can actually draw
            new_cmap[s_cp] = best[r_cp]
            kept_codepoints.add(s_cp)

    _rewrite_cmap(font, new_cmap)
    _rename_family(font, family)
    return font, sorted(kept_codepoints)


def _rewrite_cmap(font: TTFont, mapping: dict[int, str]):
    """Replace the cmap table with a fresh set of unicode subtables."""
    cmap = newTable("cmap")
    cmap.tableVersion = 0
    # format 4, Windows BMP (3,1) and Unicode (0,3) — the widely supported pair.
    sub_win = _make_subtable(4, 3, 1, mapping)
    sub_uni = _make_subtable(4, 0, 3, mapping)
    cmap.tables = [sub_uni, sub_win]
    font["cmap"] = cmap


def _make_subtable(fmt, platformID, platEncID, mapping):
    from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
    sub = CmapSubtable.getSubtableClass(fmt)(fmt)
    sub.format = fmt
    sub.platformID = platformID
    sub.platEncID = platEncID
    sub.language = 0
    # cmap format 4 covers the BMP; keep only codepoints that fit.
    sub.cmap = {cp: gn for cp, gn in mapping.items() if cp <= 0xFFFF}
    return sub


def _rename_family(font: TTFont, family: str):
    """Give the font a unique family/full/postscript name."""
    name = font["name"]
    ps = family.replace(" ", "")
    for nid, value in ((1, family), (4, family), (6, ps),
                       (16, family), (17, "Regular")):
        name.setName(value, nid, 3, 1, 0x409)  # Windows
        name.setName(value, nid, 1, 0, 0)      # Mac


def subset_to(font: TTFont, codepoints: list[int]):
    """Shrink the font to just the glyphs we need and drop layout features."""
    opts = Options()
    opts.name_IDs = ["*"]
    opts.name_legacy = True
    opts.recalc_bounds = True
    opts.layout_features = []          # drop GSUB/GPOS (no surprise ligatures)
    opts.notdef_outline = True
    opts.drop_tables = []
    ss = Subsetter(options=opts)
    ss.populate(unicodes=codepoints)
    ss.subset(font)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    src = choose_font_path()
    if not src or not os.path.isfile(src):
        print(f"No valid font file selected: {src!r}")
        sys.exit(1)

    rng = random.Random()  # non-deterministic: each run is a unique key
    uid = uuid.uuid4().hex[:8]
    family = f"Scramble-{uid}"
    base = os.path.splitext(os.path.basename(src))[0]

    # real -> scrambled
    encode_map = build_derangement(SCRAMBLE_CHARS, rng)

    font, kept = scramble_font(src, encode_map, family)
    subset_to(font, kept)

    ttf_path = os.path.join(OUT_DIR, f"{base}-scrambled-{uid}.ttf")
    woff2_path = os.path.join(OUT_DIR, f"{base}-scrambled-{uid}.woff2")

    font.flavor = None
    font.save(ttf_path)
    font.flavor = "woff2"
    font.save(woff2_path)

    # Persist the maps. decode_map is scrambled -> real.
    decode_map = {v: k for k, v in encode_map.items()}
    mapping_path = os.path.join(OUT_DIR, f"mapping-{uid}.json")
    with open(mapping_path, "w", encoding="utf-8") as fh:
        json.dump(
            {"id": uid, "family": family,
             "encode": encode_map, "decode": decode_map},
            fh, ensure_ascii=False, indent=2,
        )

    # Copy the encoder helper next to the outputs for convenience.
    enc_src = os.path.join(HERE, "encode.py")
    if os.path.isfile(enc_src):
        shutil.copy(enc_src, os.path.join(OUT_DIR, "encode.py"))

    _write_demo(uid, family, os.path.basename(woff2_path), encode_map)

    print("Done. Generated files in:", OUT_DIR)
    print("  font (woff2):", os.path.basename(woff2_path))
    print("  font (ttf)  :", os.path.basename(ttf_path))
    print("  mapping     :", os.path.basename(mapping_path))
    print("  demo        :", f"demo-{uid}.html")
    sample = "g@h.gg"
    scrambled = "".join(encode_map.get(c, c) for c in sample)
    print(f"\nExample: put {scrambled!r} in your HTML; it renders as {sample!r}.")


def _write_demo(uid, family, woff2_name, encode_map):
    sample = "hello@example.com"
    scrambled = "".join(encode_map.get(c, c) for c in sample)
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Anti-scrape font demo</title>
<style>
  @font-face {{
    font-family: "{family}";
    src: url("{woff2_name}") format("woff2");
    font-display: swap;
  }}
  body {{ font-family: system-ui, sans-serif; margin: 3rem; line-height: 1.6; }}
  .protected {{
    font-family: "{family}", monospace;
    font-size: 1.5rem;
    /* copy-selection yields the scrambled text, another small speed bump */
    user-select: none;
  }}
  code {{ background: #f2f2f2; padding: .1em .3em; border-radius: 3px; }}
</style>
</head>
<body>
  <h1>Anti-scrape font demo</h1>
  <p>The raw HTML below contains the scrambled string
     <code>{scrambled}</code>, but with the custom font applied it renders as
     the real address:</p>

  <p class="protected">{scrambled}</p>

  <p>A scraper reading the page source or DOM text sees
     <code>{scrambled}</code> — no <code>@</code>, no real address.
     A human with the font loaded reads <em>{sample}</em>.</p>

  <p style="color:#777;font-size:.9rem">
    Note: copy/paste and screen readers get the scrambled text. Use this only
    for spam-sensitive values (like emails), and add an <code>aria-label</code>
    if you need accessibility.</p>
</body>
</html>
"""
    with open(os.path.join(OUT_DIR, f"demo-{uid}.html"), "w",
              encoding="utf-8") as fh:
        fh.write(html)


if __name__ == "__main__":
    main()
