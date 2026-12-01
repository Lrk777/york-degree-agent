// Reading course lists from files in the browser: text, CSV, PDF (text or scanned) and screenshots/photos.
// Screenshots are cleaned first (grey, dark mode inverted, table borders erased, small images enlarged),
// then read with Tesseract.js. The same clean-up is tested in tools/eval_ocr.py. Nothing leaves the browser
// except the Tesseract.js program and its English data, downloaded from jsDelivr.
"use strict";

const OCR = (() => {
  let worker = null;
  let onProgress = () => {};

  // Outside libraries are pinned to an exact version and checked against a hash (Subresource Integrity):
  // if the CDN ever served different code, the browser would refuse to run it.
  const SRI = {
    "https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js": "sha384-GJqSu7vueQ9qN0E9yLPb3Wtpd7OrgK8KmYzC8T1IysG1bcvxvIO4qtYR/D3A991F",
    "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js": "sha384-/1qUCSGwTur9vjf/z9lmu/eCUYbpOTgSjmpbMQZ1/CtX2v/WcAIKqRv+U1DUCG6e",
  };

  function loadScript(src) {
    return new Promise((ok, bad) => {
      const s = document.createElement("script");
      if (SRI[src]) { s.integrity = SRI[src]; s.crossOrigin = "anonymous"; }
      s.src = src;
      s.onload = ok;
      s.onerror = () => bad(new Error("could not load " + src));
      document.head.appendChild(s);
    });
  }

  async function getWorker() {
    if (worker) return worker;
    if (!window.Tesseract) await loadScript("https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js");
    worker = await Tesseract.createWorker("eng", 1, {
      logger: (m) => { if (m.status === "recognizing text") onProgress(m.progress); },
    });
    await worker.setParameters({ tessedit_pageseg_mode: "6", preserve_interword_spaces: "1" });
    return worker;
  }

  // ---------------------------------------------------------------- image clean-up
  function runs(dark, W, H, minlen, vertical) {
    // mask of dark pixels in straight runs of at least minlen (horizontal, or vertical)
    const m = new Uint8Array(W * H);
    const outer = vertical ? W : H, inner = vertical ? H : W;
    for (let o = 0; o < outer; o++) {
      let start = -1;
      for (let i = 0; i <= inner; i++) {
        const idx = vertical ? i * W + o : o * W + i;
        const d = i < inner && dark[idx];
        if (d && start < 0) start = i;
        if (!d && start >= 0) {
          if (i - start >= minlen) for (let k = start; k < i; k++) m[vertical ? k * W + o : o * W + k] = 1;
          start = -1;
        }
      }
    }
    return m;
  }

  function clean(src) {
    // src: canvas. Returns a new canvas ready for OCR.
    const W = src.width, H = src.height;
    const ctx = src.getContext("2d", { willReadFrequently: true });
    const px = ctx.getImageData(0, 0, W, H).data;
    const a = new Float32Array(W * H);
    let sum = 0;
    for (let i = 0; i < W * H; i++) {
      a[i] = 0.299 * px[4 * i] + 0.587 * px[4 * i + 1] + 0.114 * px[4 * i + 2];
      sum += a[i];
    }
    if (sum / (W * H) < 128) for (let i = 0; i < W * H; i++) a[i] = 255 - a[i];   // dark mode
    const dark = new Uint8Array(W * H);
    for (let i = 0; i < W * H; i++) dark[i] = a[i] < 200 ? 1 : 0;
    const hm = runs(dark, W, H, Math.max(40, Math.floor(W / 25)), false);
    // row pitch from bands of horizontal lines
    const lineRows = [];
    for (let y = 0; y < H; y++) {
      let c = 0;
      for (let x = 0; x < W; x++) c += hm[y * W + x];
      if (c > W * 0.3) lineRows.push(y);
    }
    let pitch = null;
    if (lineRows.length > 3) {
      const bands = [];
      let start = lineRows[0];
      for (let i = 1; i < lineRows.length; i++) {
        if (lineRows[i] - lineRows[i - 1] > 5) { bands.push((start + lineRows[i - 1]) / 2); start = lineRows[i]; }
      }
      bands.push((start + lineRows[lineRows.length - 1]) / 2);
      const gaps = [];
      for (let i = 1; i < bands.length; i++) if (bands[i] - bands[i - 1] > 8) gaps.push(bands[i] - bands[i - 1]);
      if (gaps.length >= 3) { gaps.sort((x, y) => x - y); pitch = gaps[Math.floor(gaps.length / 2)]; }
    }
    let vm;
    if (pitch) {
      // vertical borders: strokes taller than most of a row that line up at the same x in many rows
      const cand = runs(dark, W, H, Math.max(8, Math.floor(pitch * 0.72)), true);
      const hits = new Float32Array(W);
      for (let x = 0; x < W; x++) for (let y = 1; y < H; y++) if (cand[y * W + x] && !cand[(y - 1) * W + x]) hits[x]++;
      const nrows = Math.max(1, (lineRows[lineRows.length - 1] - lineRows[0]) / pitch);
      const col = new Uint8Array(W);
      for (let x = 0; x < W; x++) if (hits[x] >= Math.max(3, 0.3 * nrows)) { col[x] = 1; if (x) col[x - 1] = 1; if (x + 1 < W) col[x + 1] = 1; }
      const long = runs(dark, W, H, Math.floor(pitch * 2), true);
      vm = new Uint8Array(W * H);
      for (let i = 0; i < W * H; i++) vm[i] = (cand[i] && col[i % W]) || long[i] ? 1 : 0;
    } else {
      vm = runs(dark, W, H, Math.max(20, Math.floor(H / 35)), true);
    }
    // erase the lines and their grey anti-aliased edges (never dark text pixels)
    const core = new Uint8Array(W * H);
    for (let i = 0; i < W * H; i++) core[i] = hm[i] | vm[i];
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = y * W + x;
      if (core[i]) { a[i] = 255; continue; }
      if (a[i] <= 150) continue;
      let near = 0;
      for (let dy = -1; dy <= 1 && !near; dy++) for (let dx = -1; dx <= 1; dx++) {
        const yy = y + dy, xx = x + dx;
        if (yy >= 0 && yy < H && xx >= 0 && xx < W && core[yy * W + xx]) { near = 1; break; }
      }
      if (near) a[i] = 255;
    }
    // contrast stretch (1% / 99%)
    const hist = new Uint32Array(256);
    for (let i = 0; i < W * H; i++) hist[Math.max(0, Math.min(255, a[i] | 0))]++;
    let lo = 0, hi = 255, acc = 0;
    const cut = W * H * 0.01;
    for (lo = 0, acc = 0; lo < 255 && acc + hist[lo] < cut; lo++) acc += hist[lo];
    for (hi = 255, acc = 0; hi > 0 && acc + hist[hi] < cut; hi--) acc += hist[hi];
    const span = Math.max(1, hi - lo);
    const out = document.createElement("canvas");
    out.width = W; out.height = H;
    const octx = out.getContext("2d");
    const img = octx.createImageData(W, H);
    for (let i = 0; i < W * H; i++) {
      const v = Math.max(0, Math.min(255, ((a[i] - lo) * 255) / span));
      img.data[4 * i] = img.data[4 * i + 1] = img.data[4 * i + 2] = v;
      img.data[4 * i + 3] = 255;
    }
    octx.putImageData(img, 0, 0);
    // enlarge small screenshots (OCR wants letters ~25-35 px tall)
    const s = W < 2000 ? Math.min(3, 2400 / W) : 1;
    if (s <= 1.05) return out;
    const big = document.createElement("canvas");
    big.width = Math.round(W * s); big.height = Math.round(H * s);
    const bctx = big.getContext("2d");
    bctx.imageSmoothingEnabled = true;
    bctx.imageSmoothingQuality = "high";
    bctx.drawImage(out, 0, 0, big.width, big.height);
    return big;
  }

  async function imageToCanvas(file) {
    const url = URL.createObjectURL(file);
    try {
      const img = await new Promise((ok, bad) => {
        const im = new Image();
        im.onload = () => ok(im);
        im.onerror = () => bad(new Error("this image format can't be opened in this browser (try PNG or JPG)"));
        im.src = url;
      });
      const c = document.createElement("canvas");
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      c.getContext("2d").drawImage(img, 0, 0);
      return c;
    } finally { URL.revokeObjectURL(url); }
  }

  async function readCanvas(canvas, label) {
    const w = await getWorker();
    const { data } = await w.recognize(clean(canvas));
    return data.text;
  }

  // ---------------------------------------------------------------- PDF
  async function pdfjs() {
    if (!window.pdfjsLib) {
      await loadScript("https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js");
      pdfjsLib.GlobalWorkerOptions.workerSrc = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
    }
    return pdfjsLib;
  }

  function pageLines(items) {
    // group text items into rows by y (with tolerance), sort by x, and keep wide gaps as column breaks
    const its = items.filter((it) => it.str && it.str.trim()).map((it) => ({
      s: it.str, x: it.transform[4], y: it.transform[5], w: it.width || 0, h: Math.abs(it.transform[3]) || 10,
    }));
    its.sort((a, b) => b.y - a.y || a.x - b.x);
    const rows = [];
    for (const it of its) {
      const r = rows.find((r) => Math.abs(r.y - it.y) <= Math.max(2, it.h * 0.4));
      if (r) r.items.push(it); else rows.push({ y: it.y, items: [it] });
    }
    rows.sort((a, b) => b.y - a.y);
    return rows.map((r) => {
      r.items.sort((a, b) => a.x - b.x);
      let line = "", end = null;
      for (const it of r.items) {
        if (end !== null) {
          const gap = it.x - end;
          line += gap > it.h * 1.2 ? "    " : gap > it.h * 0.15 ? " " : "";
        }
        line += it.s;
        end = it.x + it.w;
      }
      return line;
    });
  }

  async function readPdf(file, status) {
    const lib = await pdfjs();
    const doc = await lib.getDocument({ data: await file.arrayBuffer() }).promise;
    const out = [];
    for (let i = 1; i <= doc.numPages; i++) {
      const page = await doc.getPage(i);
      const lines = pageLines((await page.getTextContent()).items);
      const words = lines.join(" ").split(/\s+/).filter(Boolean).length;
      if (words >= 8) { out.push(lines.join("\n")); continue; }
      // a scanned PDF or a screenshot saved as PDF: draw the page and read it with OCR
      status(`Page ${i} of ${doc.numPages} is an image; reading it…`);
      const vp = page.getViewport({ scale: 1 });
      const scale = Math.min(3, Math.max(1.5, 2000 / vp.width));
      const v = page.getViewport({ scale });
      const c = document.createElement("canvas");
      c.width = Math.round(v.width); c.height = Math.round(v.height);
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
      await page.render({ canvasContext: ctx, viewport: v }).promise;
      out.push(await readCanvas(c));
    }
    return out.join("\n");
  }

  // ---------------------------------------------------------------- any file
  async function readFile(file, status, progress) {
    onProgress = progress || (() => {});
    const name = (file.name || "").toLowerCase();
    const type = file.type || "";
    if (type === "application/pdf" || name.endsWith(".pdf")) return readPdf(file, status);
    if (type.startsWith("image/") || /\.(png|jpe?g|gif|bmp|webp|heic|heif|tiff?)$/.test(name)) {
      status(`Reading the screenshot ${file.name || ""} (first time takes ~10 s)…`);
      return readCanvas(await imageToCanvas(file));
    }
    return file.text();
  }

  return { readFile, clean };
})();
