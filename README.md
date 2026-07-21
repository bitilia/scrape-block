# anti-scrape

Generate a per-user **anti-scrape font**. It hides text such as email
addresses from scrapers by scrambling the font's character map with a
random, reversible permutation.

You write scrambled gibberish in your HTML (e.g. `a.TT>e.L]qfT.z1>q`), and
with the generated font applied the browser draws the real text
(`hello@example.com`). A scraper reading the page source or the DOM only sees
the gibberish — no `@`, no real address.

## How it works

A font's `cmap` table maps a Unicode codepoint to a glyph outline. Normally
`g` (U+0067) points to the glyph shaped like a *g*. This tool breaks that link
on purpose:

1. It builds a random **derangement** `σ` (a bijection with no fixed points)
   over printable ASCII. No character ever maps to itself, so nothing leaks.
2. **Encode:** run your real text through `σ` to get the scrambled string you
   put in HTML — `g@h.gg` → `<eaz<<`.
3. **Font:** the tool rebuilds the `cmap` so the codepoint of each *scrambled*
   character points at the *real* character's glyph
   (`new_cmap[ord(σ(r))] = glyph_of(r)`).

Result: the browser renders the scrambled string but draws the real shapes.
It's a bijection, so it's fully reversible (`decode`).

Each run produces a fresh random map, a uniquely named font family
(`Scramble-xxxxxxxx`), and its own mapping file — so every user gets their own
key.

## Usage

```bash
pip install -r requirements.txt
python3 scramble_font.py            # opens a file picker to choose a font
# or
python3 scramble_font.py path/to/font.ttf
```

Outputs land in `out/`:

| File | What it is |
|------|------------|
| `<name>-scrambled-<id>.woff2` | the web font (load this in CSS) |
| `<name>-scrambled-<id>.ttf`   | same font as TTF |
| `mapping-<id>.json`           | `encode` (real→scrambled) and `decode` maps |
| `encode.py`                   | CLI to encode/decode text with the mapping |
| `demo-<id>.html`              | ready-to-open demo page |

### Encoding your text

```bash
python3 encode.py out/mapping-<id>.json encode "hello@example.com"
# -> a.TT>e.L]qfT.z1>q
python3 encode.py out/mapping-<id>.json decode "a.TT>e.L]qfT.z1>q"
# -> hello@example.com
```

### Putting it on a page

```html
<style>
  @font-face {
    font-family: "Scramble-xxxxxxxx";
    src: url("out/<name>-scrambled-<id>.woff2") format("woff2");
  }
  .protected { font-family: "Scramble-xxxxxxxx", monospace; }
</style>

<span class="protected">a.TT>e.L]qfT.z1>q</span>  <!-- shows hello@example.com -->
```

## Trade-offs / threat model

- **Copy-paste and screen readers get the scrambled text**, not the real text.
  Use this only for spam-sensitive values, and add an `aria-label` where
  accessibility matters.
- **The font is the key.** A *targeted* scraper that knows the trick can
  download the font, read its `cmap`, and invert it. Per-user maps make bulk
  automation costly, but this stops naive/regex/most scrapers — not a
  determined adversary attacking your specific site.
- Layout features (`GSUB`/`GPOS`) are dropped from the generated font so
  ligatures and kerning can't reorder or merge glyphs and break the 1:1
  character→glyph mapping.
