#!/usr/bin/env python3
"""
pdf2html5.py — Tkinter desktop app that converts PDF files into self-contained HTML5.

Requirements
------------
    pip install pymupdf

Run
---
    python pdf2html5.py

Two conversion engines
----------------------
    * "text"   : reflowable, selectable text rebuilt as semantic HTML5
                 (headings detected from font size, inline bold/italic/colour kept,
                 embedded images inlined as data URIs).
    * "images" : each page rendered to PNG and wrapped in an HTML5 viewer with
                 page navigation, zoom and print support (pixel-perfect fidelity).

Both engines produce a single .html file with no external dependencies.
"""

from __future__ import annotations

import base64
import html
import os
import queue
import threading
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24
except ImportError:  # pragma: no cover - older PyMuPDF
    try:
        import fitz  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "PyMuPDF is required. Install it with:  pip install pymupdf"
        ) from exc


APP_NAME = "PDF → HTML5"


# --------------------------------------------------------------------------- #
# Conversion core
# --------------------------------------------------------------------------- #


class ConversionCancelled(Exception):
    """Raised when the user cancels a running conversion."""


@dataclass
class Options:
    mode: str = "text"        # "text" | "images"
    dpi: int = 150            # used by the "images" engine
    first_page: int = 1       # 1-based, inclusive
    last_page: int = 0        # 1-based inclusive; 0 means "until the end"
    title: str = ""           # HTML <title>; defaults to the file name


_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "bmp": "image/bmp",
    "webp": "image/webp",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "jp2": "image/jp2",
    "jpx": "image/jp2",
}


# --------------------------------------------------------------------------- #
# Text engine
# --------------------------------------------------------------------------- #


def _dominant_font_size(doc, page_numbers) -> float:
    """Character-weighted most common font size across the selected pages."""
    counts: dict[float, int] = {}
    for num in page_numbers:
        data = doc.load_page(num).get_text("dict")
        for block in data.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    n = len(span.get("text", "").strip())
                    if n:
                        key = round(float(span.get("size", 11.0)), 1)
                        counts[key] = counts.get(key, 0) + n
    if not counts:
        return 11.0
    return max(counts.items(), key=lambda kv: kv[1])[0]


def _heading_level(size: float, body_size: float) -> Optional[int]:
    if body_size <= 0:
        return None
    ratio = size / body_size
    if ratio >= 1.60:
        return 1
    if ratio >= 1.30:
        return 2
    if ratio >= 1.12:
        return 3
    return None


def _spans_to_html(spans, body_size: float) -> str:
    parts: list[str] = []
    for span in spans:
        text = span.get("text", "").replace("\n", " ")
        if not text:
            continue
        style: list[str] = []

        size = float(span.get("size", body_size))
        if body_size > 0:
            ratio = size / body_size
            if abs(ratio - 1.0) > 0.06:
                style.append(f"font-size:{ratio * 100:.0f}%")

        flags = int(span.get("flags", 0))
        font = (span.get("font") or "").lower()

        if flags & 16 or any(k in font for k in ("bold", "black", "heavy", "semibold")):
            style.append("font-weight:700")
        if flags & 2 or any(k in font for k in ("italic", "oblique")):
            style.append("font-style:italic")
        if flags & 8 or any(k in font for k in ("mono", "courier", "consol")):
            style.append("font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace")

        color = int(span.get("color", 0))
        rgb = f"#{(color >> 16) & 0xFF:02x}{(color >> 8) & 0xFF:02x}{color & 0xFF:02x}"
        if rgb != "#000000":
            style.append(f"color:{rgb}")

        escaped = html.escape(text, quote=False)
        if style:
            parts.append(f'<span style="{";".join(style)}">{escaped}</span>')
        else:
            parts.append(escaped)
    return "".join(parts)


def _block_to_html(block, body_size: float) -> tuple[str, float, int]:
    """Convert one text block into inline HTML.

    Returns (html, weighted_average_font_size, character_count).
    """
    chunks: list[str] = []
    weighted = 0.0
    nchars = 0

    for line in block.get("lines", []):
        spans = line.get("spans", [])
        line_html = _spans_to_html(spans, body_size)
        if not line_html.strip():
            continue
        chunks.append(line_html)
        for span in spans:
            n = len(span.get("text", "").strip())
            if n:
                weighted += float(span.get("size", body_size)) * n
                nchars += n

    if not chunks:
        return "", body_size, 0

    avg = weighted / nchars if nchars else body_size
    return " ".join(chunks), avg, nchars


def _page_blocks(page, doc):
    """Yield content blocks in extraction order: ('text', block) or ('image', ...)."""
    data = page.get_text("dict")
    for block in data.get("blocks", []):
        if block.get("type") == 0:
            yield ("text", block)
            continue

        raw = block.get("image")
        ext = (block.get("ext") or "").lower()
        if raw is None:
            xref = block.get("xref")
            if xref:
                try:
                    info = doc.extract_image(xref)
                    raw, ext = info.get("image"), (info.get("ext") or "").lower()
                except Exception:
                    raw = None
        if raw and _MIME.get(ext):
            yield ("image", raw, ext)


def _page_text_html(page, doc, body_size: float) -> str:
    parts: list[str] = []
    for item in _page_blocks(page, doc):
        if item[0] == "image":
            _, raw, ext = item
            b64 = base64.b64encode(raw).decode("ascii")
            parts.append(
                f'<img src="data:{_MIME[ext]};base64,{b64}" alt="" loading="lazy">'
            )
            continue

        block_html, avg_size, nchars = _block_to_html(item[1], body_size)
        if not block_html.strip():
            continue

        level = _heading_level(avg_size, body_size) if nchars <= 160 else None
        if level:
            tag = f"h{min(level, 6)}"
            parts.append(f"<{tag}>{block_html}</{tag}>")
        else:
            parts.append(f"<p>{block_html}</p>")
    return "\n".join(parts)


_TEXT_HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="pdf2html5 (PyMuPDF + Tkinter)">
<title>__TITLE__</title>
<style>
  :root {
    --ink: #1c1f26; --muted: #6b7280; --rule: #e5e7eb;
    --page: #ffffff; --bg: #f3f4f6;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--bg); color: var(--ink);
    font-family: Georgia, "Times New Roman", "Noto Serif", serif;
    line-height: 1.55;
    -webkit-text-size-adjust: 100%;
  }
  .page {
    max-width: 46rem; margin: 2rem auto; background: var(--page);
    padding: 2.5rem 2.75rem; border-radius: 10px;
    box-shadow: 0 1px 2px rgba(0,0,0,.08), 0 12px 32px rgba(0,0,0,.06);
  }
  .page + .page { margin-top: 1.75rem; }
  .page-label {
    font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
    font-size: .7rem; letter-spacing: .14em; text-transform: uppercase;
    color: var(--muted); border-bottom: 1px solid var(--rule);
    padding-bottom: .5rem; margin-bottom: 1.6rem;
  }
  h1, h2, h3, h4, h5, h6 {
    font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
    line-height: 1.25; margin: 1.4em 0 .55em;
  }
  h1 { font-size: 1.8rem; } h2 { font-size: 1.4rem; } h3 { font-size: 1.15rem; }
  p { margin: 0 0 1em; }
  img { max-width: 100%; height: auto; display: block; margin: 1.25em auto; }
  @media (max-width: 640px) {
    .page { margin: .75rem; padding: 1.25rem 1.15rem; border-radius: 8px; }
  }
  @media print {
    body { background: #fff; }
    .page {
      box-shadow: none; margin: 0; max-width: none; padding: 0; border-radius: 0;
    }
    .page + .page { page-break-before: always; }
    .page-label { display: none; }
  }
</style>
</head>
<body>
"""


def _build_text_document(doc, numbers, title, log, progress, cancel) -> str:
    body_size = _dominant_font_size(doc, numbers)
    log(f"Detected body font size: {body_size:g} pt")
    out = [_TEXT_HEAD.replace("__TITLE__", html.escape(title))]
    total = len(numbers)

    for i, num in enumerate(numbers, 1):
        if cancel is not None and cancel.is_set():
            raise ConversionCancelled
        page = doc.load_page(num)
        out.append(f'<section class="page" id="page-{i}">')
        out.append(f'<div class="page-label">Page {i}</div>')
        out.append(_page_text_html(page, doc, body_size))
        out.append("</section>")
        progress(i, total)
        if total > 25 and i % 10 == 0:
            log(f"…page {i} of {total}")

    out.append("</body>\n</html>\n")
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Image engine
# --------------------------------------------------------------------------- #


_IMAGE_HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="pdf2html5 (PyMuPDF + Tkinter)">
<title>__TITLE__</title>
<style>
  :root {
    --zoom: 1;
    --bg: #111318; --panel: #1b1f27; --line: #2b313c;
    --ink: #e8eaf0; --muted: #98a1b3; --accent: #6d4aff;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; }
  body {
    background: var(--bg); color: var(--ink);
    font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  }
  header {
    position: sticky; top: 0; z-index: 10;
    display: flex; align-items: center; gap: .55rem; flex-wrap: wrap;
    padding: .55rem .9rem; border-bottom: 1px solid var(--line);
    background: rgba(17,19,24,.88);
    -webkit-backdrop-filter: blur(10px); backdrop-filter: blur(10px);
  }
  header .doc-title {
    font-weight: 600; font-size: .95rem; margin-right: auto;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 45vw;
  }
  header .pill { color: var(--muted); font-size: .8rem; }
  header input[type="number"] {
    width: 4.2rem; padding: .3rem .4rem; text-align: center;
    border: 1px solid var(--line); border-radius: 6px;
    background: var(--panel); color: var(--ink); font: inherit; font-size: .85rem;
  }
  header button {
    padding: .35rem .6rem; cursor: pointer;
    border: 1px solid var(--line); border-radius: 6px;
    background: var(--panel); color: var(--ink); font: inherit; font-size: .85rem;
  }
  header button:hover { border-color: var(--accent); }
  main { padding: 1rem; overflow-x: auto; }
  .sheet { display: flex; justify-content: center; padding: 1rem 0; min-width: max-content; }
  .sheet img {
    width: calc(min(100vw - 3rem, 900px) * var(--zoom));
    height: auto; border-radius: 6px; background: #fff;
    box-shadow: 0 10px 30px rgba(0,0,0,.5);
  }
  footer { padding: 1.5rem; text-align: center; color: var(--muted); font-size: .8rem; }
  @media print {
    header, footer { display: none; }
    body { background: #fff; }
    main { padding: 0; overflow: visible; }
    .sheet { padding: 0; min-width: 0; page-break-after: always; break-after: page; }
    .sheet img { width: 100%; box-shadow: none; border-radius: 0; }
  }
</style>
</head>
<body>
<header>
  <span class="doc-title">__TITLE__</span>
  <span class="pill" id="counter">1 / __COUNT__</span>
  <input id="pageNum" type="number" min="1" max="__COUNT__" value="1" aria-label="Go to page">
  <button id="zoomOut" title="Zoom out">−</button>
  <span class="pill" id="zoomLabel">100%</span>
  <button id="zoomIn" title="Zoom in">+</button>
  <button id="zoomReset" title="Reset zoom (0)">Reset</button>
</header>
<main id="viewer">
"""

_IMAGE_TAIL = """</main>
<footer>Rendered with pdf2html5 · use ← → to change page, + − to zoom, 0 to reset</footer>
<script>
(function () {
  "use strict";
  var root = document.documentElement;
  var sheets = Array.prototype.slice.call(document.querySelectorAll(".sheet"));
  var input = document.getElementById("pageNum");
  var counter = document.getElementById("counter");
  var zoomLabel = document.getElementById("zoomLabel");
  var zoom = 1;

  function setZoom(value) {
    zoom = Math.min(3, Math.max(0.4, Math.round(value * 100) / 100));
    root.style.setProperty("--zoom", zoom);
    zoomLabel.textContent = Math.round(zoom * 100) + "%";
  }

  function currentPage() {
    var mid = window.scrollY + window.innerHeight / 2;
    var current = 1;
    for (var i = 0; i < sheets.length; i++) {
      var top = sheets[i].getBoundingClientRect().top + window.scrollY;
      if (top <= mid) current = Number(sheets[i].dataset.page);
    }
    return current;
  }

  function gotoPage(n) {
    var index = Math.min(Math.max(n, 1), sheets.length) - 1;
    if (sheets[index]) {
      sheets[index].scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function sync() {
    var c = currentPage();
    if (document.activeElement !== input) input.value = c;
    counter.textContent = c + " / " + sheets.length;
  }

  window.addEventListener("scroll", sync, { passive: true });
  window.addEventListener("resize", sync);
  input.addEventListener("change", function () { gotoPage(Number(input.value) || 1); });
  document.getElementById("zoomIn").addEventListener("click", function () { setZoom(zoom + 0.15); });
  document.getElementById("zoomOut").addEventListener("click", function () { setZoom(zoom - 0.15); });
  document.getElementById("zoomReset").addEventListener("click", function () { setZoom(1); });

  document.addEventListener("keydown", function (event) {
    var tag = event.target && event.target.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA") return;
    if (event.key === "ArrowRight" || event.key === "PageDown") {
      gotoPage(currentPage() + 1); event.preventDefault();
    } else if (event.key === "ArrowLeft" || event.key === "PageUp") {
      gotoPage(currentPage() - 1); event.preventDefault();
    } else if (event.key === "+" || event.key === "=") {
      setZoom(zoom + 0.15);
    } else if (event.key === "-") {
      setZoom(zoom - 0.15);
    } else if (event.key === "0") {
      setZoom(1);
    }
  });

  setZoom(1);
  sync();
})();
</script>
</body>
</html>
"""


def _build_image_document(doc, numbers, opts, title, log, progress, cancel) -> str:
    total = len(numbers)
    escaped_title = html.escape(title)
    out = [
        _IMAGE_HEAD.replace("__TITLE__", escaped_title).replace("__COUNT__", str(total))
    ]

    for i, num in enumerate(numbers, 1):
        if cancel is not None and cancel.is_set():
            raise ConversionCancelled
        page = doc.load_page(num)
        pix = page.get_pixmap(dpi=opts.dpi, alpha=False)
        b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
        out.append(
            f'<section class="sheet" id="page-{i}" data-page="{i}">'
            f'<img src="data:image/png;base64,{b64}" alt="Page {i}" '
            f'width="{pix.width}" height="{pix.height}">'
            f"</section>"
        )
        progress(i, total)
        if total > 25 and i % 5 == 0:
            log(f"…page {i} of {total}")

    out.append(_IMAGE_TAIL)
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Entry point for conversion
# --------------------------------------------------------------------------- #


def convert_pdf(
    src: str,
    dest: str,
    opts: Options,
    log: Callable[[str], None] = print,
    progress: Optional[Callable[[int, int], None]] = None,
    cancel: Optional[threading.Event] = None,
    password: Optional[str] = None,
) -> dict:
    """Convert *src* (a PDF) into *dest* (a self-contained HTML5 file).

    Returns a small summary dict: {"pages": int, "bytes": int}.
    """
    if progress is None:
        progress = lambda done, total: None  # noqa: E731

    doc = fitz.open(src)
    try:
        if doc.needs_pass:
            if not password or not doc.authenticate(password):
                raise RuntimeError(
                    "This PDF is encrypted and the password is missing or incorrect."
                )

        page_count = doc.page_count
        if page_count == 0:
            raise RuntimeError("The PDF contains no pages.")

        first = max(1, min(opts.first_page, page_count))
        last = page_count if opts.last_page == 0 else max(first, min(opts.last_page, page_count))
        numbers = list(range(first - 1, last))  # PyMuPDF uses 0-based indexes

        title = opts.title or os.path.splitext(os.path.basename(src))[0]
        log(f"Converting {len(numbers)} of {page_count} page(s) — mode: {opts.mode}")

        if opts.mode == "images":
            document = _build_image_document(doc, numbers, opts, title, log, progress, cancel)
        else:
            document = _build_text_document(doc, numbers, title, log, progress, cancel)

        tmp = dest + ".part"
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(document)
        os.replace(tmp, dest)

        return {"pages": len(numbers), "bytes": os.path.getsize(dest)}
    finally:
        doc.close()


def pdf_needs_password(path: str) -> bool:
    with fitz.open(path) as doc:
        return bool(doc.needs_pass)


# --------------------------------------------------------------------------- #
# Tkinter interface
# --------------------------------------------------------------------------- #


def _human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_NAME)
        self.geometry("860x660")
        self.minsize(740, 580)

        self.queue: "queue.Queue[tuple[str, object]]" = queue.Queue()
        self.worker: Optional[threading.Thread] = None
        self.cancel = threading.Event()
        self.output_path: Optional[str] = None

        self._build_ui()
        self._sync_options()
        self.after(80, self._poll)

    # -- layout -------------------------------------------------------------

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Accent.TButton", font=("TkDefaultFont", 10, "bold"))

        outer = ttk.Frame(self, padding=14)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(1, weight=1)
        outer.rowconfigure(5, weight=1)

        # Row 0 — source file
        ttk.Label(outer, text="PDF file").grid(row=0, column=0, sticky="w")
        self.src_var = tk.StringVar()
        src_entry = ttk.Entry(outer, textvariable=self.src_var)
        src_entry.grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Button(outer, text="Browse…", command=self._browse).grid(row=0, column=2, sticky="ew")

        # Row 1 — options
        opts_frame = ttk.LabelFrame(outer, text="Options", padding=12)
        opts_frame.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(14, 10))
        opts_frame.columnconfigure(1, weight=1)
        opts_frame.columnconfigure(3, weight=1)

        ttk.Label(opts_frame, text="Output").grid(row=0, column=0, sticky="w")
        modes = ttk.Frame(opts_frame)
        modes.grid(row=0, column=1, columnspan=3, sticky="w", padx=(10, 0))
        self.mode_var = tk.StringVar(value="text")
        ttk.Radiobutton(
            modes, text="Reflowable text (small, selectable)", value="text",
            variable=self.mode_var, command=self._sync_options,
        ).pack(side="left")
        ttk.Radiobutton(
            modes, text="Page images (pixel-perfect)", value="images",
            variable=self.mode_var, command=self._sync_options,
        ).pack(side="left", padx=(18, 0))

        ttk.Label(opts_frame, text="Pages").grid(row=1, column=0, sticky="w", pady=(12, 0))
        pages = ttk.Frame(opts_frame)
        pages.grid(row=1, column=1, sticky="w", padx=(10, 0), pady=(12, 0))
        self.first_var = tk.IntVar(value=1)
        self.last_var = tk.IntVar(value=0)
        self.first_spin = ttk.Spinbox(pages, from_=1, to=99999, width=8, textvariable=self.first_var)
        self.first_spin.pack(side="left")
        ttk.Label(pages, text=" to ").pack(side="left")
        self.last_spin = ttk.Spinbox(pages, from_=0, to=99999, width=8, textvariable=self.last_var)
        self.last_spin.pack(side="left")
        ttk.Label(pages, text="  (0 = last page)").pack(side="left")

        ttk.Label(opts_frame, text="Image DPI").grid(row=1, column=2, sticky="w", padx=(18, 0), pady=(12, 0))
        self.dpi_var = tk.IntVar(value=150)
        self.dpi_spin = ttk.Spinbox(
            opts_frame, from_=36, to=600, increment=6, width=8, textvariable=self.dpi_var
        )
        self.dpi_spin.grid(row=1, column=3, sticky="w", padx=(10, 0), pady=(12, 0))

        ttk.Label(opts_frame, text="HTML title").grid(row=2, column=0, sticky="w", pady=(12, 0))
        self.title_var = tk.StringVar()
        ttk.Entry(opts_frame, textvariable=self.title_var).grid(
            row=2, column=1, columnspan=3, sticky="ew", padx=(10, 0), pady=(12, 0)
        )

        # Row 2 — actions
        actions = ttk.Frame(outer)
        actions.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(2, 12))
        self.convert_btn = ttk.Button(
            actions, text="Convert to HTML5", style="Accent.TButton", command=self._start
        )
        self.convert_btn.pack(side="left")
        self.cancel_btn = ttk.Button(actions, text="Cancel", command=self._cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=(8, 0))
        self.open_btn = ttk.Button(
            actions, text="Open HTML", command=self._open_output, state="disabled"
        )
        self.open_btn.pack(side="left", padx=(8, 0))

        # Row 3 — progress
        self.progress = ttk.Progressbar(outer, mode="determinate", maximum=100)
        self.progress.grid(row=3, column=0, columnspan=3, sticky="ew")

        # Row 4 — status
        self.status_var = tk.StringVar(value="Choose a PDF file to begin.")
        ttk.Label(outer, textvariable=self.status_var).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=(6, 10)
        )

        # Row 5 — log
        log_frame = ttk.LabelFrame(outer, text="Log", padding=6)
        log_frame.grid(row=5, column=0, columnspan=3, sticky="nsew")
        self.log_text = tk.Text(
            log_frame, height=10, wrap="word", state="disabled", relief="flat",
            bg="#fbfbfd", padx=8, pady=6,
        )
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")

    # -- helpers ------------------------------------------------------------

    def _sync_options(self) -> None:
        state = "normal" if self.mode_var.get() == "images" else "disabled"
        self.dpi_spin.configure(state=state)

    def _log(self, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _browse(self) -> None:
        path = filedialog.askopenfilename(
            title="Select a PDF",
            filetypes=[("PDF documents", "*.pdf"), ("All files", "*.*")],
        )
        if path:
            self.src_var.set(path)

    def _set_busy(self, busy: bool) -> None:
        self.convert_btn.configure(state="disabled" if busy else "normal")
        self.cancel_btn.configure(state="normal" if busy else "disabled")

    # -- actions ------------------------------------------------------------

    def _start(self) -> None:
        if self.worker and self.worker.is_alive():
            return

        src = self.src_var.get().strip().strip('"')
        if not src:
            messagebox.showwarning(APP_NAME, "Please choose a PDF file first.")
            return
        if not os.path.isfile(src):
            messagebox.showerror(APP_NAME, f"File not found:\n{src}")
            return

        try:
            opts = Options(
                mode=self.mode_var.get(),
                dpi=min(600, max(36, int(self.dpi_var.get()))),
                first_page=max(1, int(self.first_var.get() or 1)),
                last_page=max(0, int(self.last_var.get() or 0)),
                title=self.title_var.get().strip(),
            )
        except (tk.TclError, ValueError):
            messagebox.showerror(APP_NAME, "Page numbers and DPI must be whole numbers.")
            return

        # Ask for a password *before* starting the worker thread.
        password: Optional[str] = None
        try:
            if pdf_needs_password(src):
                password = simpledialog.askstring(
                    APP_NAME,
                    "This PDF is password protected.\nEnter the password:",
                    show="*",
                    parent=self,
                )
                if password is None:
                    return
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Could not read the PDF:\n{exc}")
            return

        default_path = os.path.splitext(src)[0] + ".html"
        dest = filedialog.asksaveasfilename(
            title="Save HTML5 as",
            defaultextension=".html",
            initialfile=os.path.basename(default_path),
            initialdir=os.path.dirname(src) or ".",
            filetypes=[("HTML5 document", "*.html;*.htm"), ("All files", "*.*")],
        )
        if not dest:
            return

        self.output_path = None
        self.open_btn.configure(state="disabled")
        self.progress.configure(value=0, maximum=100)
        self._log(f"Source : {src}")
        self._log(f"Output : {dest}")
        self._log(
            f"Options: mode={opts.mode}, dpi={opts.dpi}, "
            f"pages={opts.first_page}..{opts.last_page or 'end'}"
        )
        self.status_var.set("Converting…")
        self.cancel = threading.Event()
        self._set_busy(True)

        self.worker = threading.Thread(
            target=self._run, args=(src, dest, opts, password), daemon=True
        )
        self.worker.start()

    def _run(self, src: str, dest: str, opts: Options, password: Optional[str]) -> None:
        try:
            info = convert_pdf(
                src,
                dest,
                opts,
                log=lambda msg: self.queue.put(("log", msg)),
                progress=lambda done, total: self.queue.put(("progress", (done, total))),
                cancel=self.cancel,
                password=password,
            )
            self.queue.put(("done", (dest, info)))
        except ConversionCancelled:
            self.queue.put(("cancelled", None))
        except Exception as exc:  # surfaced in the UI thread
            self.queue.put(("error", f"{type(exc).__name__}: {exc}"))

    def _cancel(self) -> None:
        self.cancel.set()
        self.status_var.set("Cancelling…")
        self.cancel_btn.configure(state="disabled")

    def _open_output(self) -> None:
        if self.output_path and os.path.isfile(self.output_path):
            webbrowser.open(Path(self.output_path).as_uri())

    # -- UI thread message pump --------------------------------------------

    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self.queue.get_nowait()

                if kind == "log":
                    self._log(str(payload))

                elif kind == "progress":
                    done, total = payload  # type: ignore[misc]
                    self.progress.configure(maximum=max(total, 1), value=done)
                    self.status_var.set(f"Converting… page {done} of {total}")

                elif kind == "done":
                    dest, info = payload  # type: ignore[misc]
                    self.output_path = dest
                    self._log(
                        f"Done: {info['pages']} page(s), {_human_size(info['bytes'])} → {dest}"
                    )
                    self.status_var.set(
                        f"Finished — {info['pages']} page(s), {_human_size(info['bytes'])}"
                    )
                    self.open_btn.configure(state="normal")
                    self._set_busy(False)

                elif kind == "cancelled":
                    self._log("Cancelled by user.")
                    self.status_var.set("Cancelled.")
                    self.progress.configure(value=0)
                    self._set_busy(False)

                elif kind == "error":
                    self._log(f"ERROR: {payload}")
                    self.status_var.set("Failed — see the log.")
                    self._set_busy(False)
                    messagebox.showerror(APP_NAME, f"Conversion failed:\n{payload}")

        except queue.Empty:
            pass

        self.after(80, self._poll)


def main() -> None:
    App().mainloop()


if __name__ == "__main__":
    main()
