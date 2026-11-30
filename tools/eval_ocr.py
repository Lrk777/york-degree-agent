"""Screenshots: render synthetic transcripts as web-page tables and text, damage them like real screenshots,
read them with Tesseract (the same engine the web page runs as Tesseract.js) and score the reader.

  python tools/eval_ocr.py --n 40
"""
from __future__ import annotations

import argparse
import collections
import io
import random
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
import pytesseract

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tools")]
from eval_reader import KNOWN, lookup, report, score, tlookup  # noqa: E402
from transcript_gen import render, student, _grade_out, _sessions  # noqa: E402
from ydn.transcript import parse_transcript_text  # noqa: E402

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
         "/usr/share/fonts/truetype/google-fonts/ofl/roboto/Roboto[wdth,wght].ttf",
         "/usr/share/fonts/truetype/google-fonts/ofl/opensans/OpenSans[wdth,wght].ttf",
         "/usr/share/fonts/truetype/google-fonts/ofl/firasans/FiraSans-Regular.ttf",
         "/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf", "/usr/share/fonts/opentype/inter/Inter-Regular.otf"]


def table_image(rows, rng, px, dark):
    """A web-page table (like York's grade view): columns, wrapped titles, zebra rows, session headings."""
    font = ImageFont.truetype(rng.choice(FONTS), px)
    bold = font
    cols = rng.choice([["Course", "Credit", "Title", "Grade"], ["Term", "Course", "Title", "Credits", "Grade"],
                       ["Course", "Title", "Credits", "Grade", "Term"]])
    width = {"Term": 12 * px, "Course": 10 * px, "Credit": 5 * px, "Credits": 5 * px, "Title": 22 * px, "Grade": 6 * px}
    W = sum(width[c] for c in cols) + 2 * px
    fg, bg, zebra, line = ((225, 225, 225), (30, 31, 34), (42, 43, 47), (70, 70, 70)) if dark else \
        ((30, 30, 30), (255, 255, 255), (245, 245, 247), (220, 220, 220))
    out = []
    y = px
    for (yr, s), rs in _sessions(rows):
        out.append(("head", {"SU": f"Summer {yr}", "TR": "Transfer Credit"}.get(s, f"Fall/Winter {yr}-{yr + 1}"), None))
        out.append(("cols", None, None))
        for r in rs:
            out.append(("row", r, None))
    lh = int(px * 1.7)
    # height estimate
    H = lh * (len(out) + sum(1 for o in out if o[0] == "row" and len(o[1].title) > 30)) + 3 * px
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    zi = 0
    for kind, val, _ in out:
        if kind == "head":
            y += lh // 3
            d.text((px, y), val, font=bold, fill=fg)
            y += lh
        elif kind == "cols":
            x = px
            for c in cols:
                d.text((x, y), c, font=bold, fill=fg)
                x += width[c]
            y += lh
            d.line([(px, y - 4), (W - px, y - 4)], fill=line)
        else:
            r = val
            wrap = textwrap.wrap(r.title, 30) if len(r.title) > 30 and rng.random() < 0.7 else [r.title]
            h = lh * len(wrap)
            zi += 1
            if zi % 2 == 0:
                d.rectangle([(px // 2, y - 3), (W - px // 2, y + h - 6)], fill=zebra)
            x = px
            for c in cols:
                v = {"Term": {"SU": f"SU {r.year}", "TR": "Transfer"}.get(r.sess, f"FW {r.year}"),
                     "Course": f"{r.fac}/{r.subj} {r.num}", "Credit": f"{r.credits:.2f}", "Credits": f"{r.credits:.2f}",
                     "Grade": _grade_out(r.grade, rng, 0)}.get(c)
                if c == "Title":
                    for k, t in enumerate(wrap):
                        d.text((x, y + k * lh), t, font=font, fill=fg)
                else:
                    d.text((x, y), v or "", font=font, fill=fg)
                x += width[c]
            y += h
    return img.crop((0, 0, W, min(H, y + px)))


def york_image(rows, rng, px):
    """York's grade report: bordered cells (double lines), Session | Course | Title | Grade,
    'FW23' sessions, a section letter after the credits, 'in progress', 'F NCR'."""
    font = ImageFont.truetype(rng.choice(FONTS[:3]), px)
    bold = font
    cw = [5 * px, 14 * px, 30 * px, 9 * px]
    W = sum(cw) + 3 * px
    lh = int(px * 1.75)
    hist = []
    for (yr, s), rs in reversed(_sessions(rows)):
        for r in rs:
            hist.append(r)
    H = lh * (len(hist) + 2) + 2 * px
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    def cell(x, y, w, h, fill=None):
        d.rectangle([x, y, x + w - 2, y + h - 2], outline=(110, 110, 110), fill=fill)
        d.rectangle([x + 2, y + 2, x + w - 4, y + h - 4], outline=(190, 190, 190))
    y = px
    x = px
    for c, w in zip(["Session", "Course", "Title", "Grade"], cw):
        cell(x, y, w, lh, fill=(235, 235, 235))
        d.text((x + w // 2 - font.getlength(c) // 2, y + 3), c, font=bold, fill=(0, 0, 0))
        x += w
    y += lh
    for r in hist:
        sess = {"SU": f"SU{r.year % 100:02d}", "TR": "TRAN"}.get(r.sess, f"FW{r.year % 100:02d}")
        g = {"IP": rng.choice(["in progress", "", "in progress"]), "NCR": rng.choice(["F  NCR", "E  NCR"]),
             "TR": "TR"}.get(r.grade, r.grade)
        vals = [sess, f"{r.fac} {r.subj} {r.num}  {r.credits:.2f} {rng.choice('AABMNSDZQ')}", r.title[:44], g]
        x = px
        for v, w in zip(vals, cw):
            cell(x, y, w, lh)
            d.text((x + 4, y + int(px * 0.25)), v, font=font, fill=(0, 0, 0))
            x += w
        y += lh
    return img


def text_image(text, rng, px, dark):
    font = ImageFont.truetype(rng.choice(FONTS), px)
    lines = text.splitlines()
    W = int(max(font.getlength(l) for l in lines if l) + 2 * px)
    lh = int(px * 1.5)
    fg, bg = ((220, 220, 220), (28, 28, 30)) if dark else ((20, 20, 20), (255, 255, 255))
    img = Image.new("RGB", (W, lh * len(lines) + 2 * px), bg)
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        d.text((px, px + i * lh), l.expandtabs(6), font=font, fill=fg)
    return img


def damage(img, rng):
    if rng.random() < 0.5:
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.2, 0.7)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=rng.randint(55, 92))
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def _runs(dark, minlen):
    """Mask of dark pixels in horizontal runs of at least minlen."""
    import numpy as np
    m = np.zeros_like(dark)
    for i in range(dark.shape[0]):
        row = dark[i]
        if not row.any():
            continue
        idx = np.flatnonzero(np.diff(np.concatenate(([0], row.view(np.int8), [0]))))
        for a, b in zip(idx[::2], idx[1::2]):
            if b - a >= minlen:
                m[i, a:b] = True
    return m


def preprocess(img):
    """Exactly what the web page does before OCR (web/ocr.js): grey; dark mode inverted; table borders
    erased (long horizontal runs, and vertical runs taller than most of a row); small screenshots enlarged."""
    import numpy as np
    from PIL import ImageFilter
    a = np.asarray(ImageOps.grayscale(img)).astype(np.float32)
    if a.mean() < 128:
        a = 255 - a
    H, W = a.shape
    dark = a < 200
    hm = _runs(dark, max(40, W // 25))
    # row pitch: bands of horizontal lines (double borders a few px apart count as one band)
    rows = np.flatnonzero(hm.sum(1) > W * 0.3)
    pitch = None
    if len(rows) > 3:
        bands, start = [], rows[0]
        for p, q in zip(rows, rows[1:]):
            if q - p > 5:
                bands.append((start + p) / 2)
                start = q
        bands.append((start + rows[-1]) / 2)
        gaps = np.diff(bands)
        gaps = gaps[gaps > 8]
        if len(gaps) >= 3:
            pitch = float(np.median(gaps))
    if pitch:
        # vertical borders: tall strokes (over half a row) that line up at the same x in many rows
        cand = _runs(dark.T, max(8, int(pitch * 0.72))).T
        colhits = (np.diff(np.concatenate([np.zeros((1, W), bool), cand]).astype(np.int8), axis=0) == 1).sum(0)
        nrows = max(1, (rows[-1] - rows[0]) / pitch)
        cols = colhits >= max(3, 0.3 * nrows)
        cols = cols | np.roll(cols, 1) | np.roll(cols, -1)
        vm = cand & cols[None, :]
        vm |= _runs(dark.T, int(pitch * 2)).T
    else:
        vm = _runs(dark.T, max(20, H // 35)).T
    core = hm | vm
    near = np.asarray(Image.fromarray((core * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
    m = core | (near & (a > 150))          # the line and its grey anti-aliased edge, never dark text pixels
    a[m] = 255
    g = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    return _finish(g)


def _finish(g):
    g = ImageOps.autocontrast(g, cutoff=1)
    scale = 1.0
    if g.width < 2000:
        scale = min(3.0, 2400 / g.width)
    if scale > 1.05:
        g = g.resize((int(g.width * scale), int(g.height * scale)), Image.LANCZOS)
    return g


def ocr(img, psm=6):
    return pytesseract.image_to_string(img, config=f"--psm {psm} -c preserve_interword_spaces=1")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--psm", type=int, default=6)
    ap.add_argument("--raw", action="store_true", help="skip the page's pre-processing")
    ap.add_argument("--save", default="")
    a = ap.parse_args()
    totals = collections.Counter()
    by = collections.defaultdict(collections.Counter)
    fails = []
    for i in range(a.n):
        rng = random.Random(a.seed * 10007 + i)
        rows, key = student(rng)
        kind = rng.choice(["york", "york", "table", "table", "report", "lines"])
        px = rng.choice([13, 14, 15, 16, 26, 28, 30])
        dark = rng.random() < 0.25
        if kind == "york":
            px, dark = rng.choice([13, 14, 15, 26, 28]), False
        img = york_image(rows, rng, px) if kind == "york" else table_image(rows, rng, px, dark) if kind == "table" else \
            text_image(render(rows, 1 if kind == "report" else 0, rng), rng, px, dark)
        img = damage(img, rng)
        if a.save and i < 6:
            img.save(f"{a.save}/sample_{i}_{kind}.jpg")
        text = ocr(img if a.raw else preprocess(img), a.psm)
        got = parse_transcript_text(text, KNOWN, lookup, tlookup)
        s = score(got, key)
        label = f"{kind} {'retina' if px > 20 else '1x'}{' dark' if dark else ''}"
        by[label].update(s)
        totals.update(s)
        if s["missed"] or s["status_ok"] < s["found"] or s["credits_ok"] < s["found"]:
            fails.append((i, label, text, got, key))
    for k in sorted(by):
        print(report(k, by[k]))
    print(report("ALL SCREENSHOTS", totals))
    if a.save:
        import pickle
        pickle.dump(fails, open(f"{a.save}/fails.pkl", "wb"))
