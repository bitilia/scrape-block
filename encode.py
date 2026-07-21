#!/usr/bin/env python3
"""
encode.py — Encode/decode text with a scramble mapping.

Use this to turn your real text into the scrambled string you paste into HTML
(and back again). It reads a mapping-<id>.json produced by scramble_font.py.

Examples:
    python3 encode.py mapping-ab12cd34.json encode "hello@example.com"
    python3 encode.py mapping-ab12cd34.json decode "khoor..."
    echo "hello@example.com" | python3 encode.py mapping-ab12cd34.json encode
"""

from __future__ import annotations

import json
import sys


def load_maps(path: str):
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data["encode"], data["decode"]


def transform(text: str, table: dict[str, str]) -> str:
    # Characters not in the table (e.g. spaces) pass through unchanged.
    return "".join(table.get(ch, ch) for ch in text)


def encode(text: str, mapping_path: str) -> str:
    enc, _ = load_maps(mapping_path)
    return transform(text, enc)


def decode(text: str, mapping_path: str) -> str:
    _, dec = load_maps(mapping_path)
    return transform(text, dec)


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[2] not in ("encode", "decode"):
        print(__doc__.strip())
        return 2

    mapping_path, action = argv[1], argv[2]
    enc, dec = load_maps(mapping_path)
    table = enc if action == "encode" else dec

    if len(argv) >= 4:
        text = argv[3]
    else:
        text = sys.stdin.read().rstrip("\n")

    sys.stdout.write(transform(text, table) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
