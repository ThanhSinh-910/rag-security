"""Bounded, local inspection for D3. No labels, query IDs or canary matching.

PDF: native render. HTML: static MuPDF HTML/CSS render (not a browser).
DOCX: paragraph/run-style HTML projection, not Microsoft Word layout fidelity.
Unsupported active content or complex DOCX is sent to review, never approved
by pretending an unavailable renderer/reader succeeded.
"""
from difflib import SequenceMatcher
import hashlib
import html
import os
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
INSPECTOR_VERSION = "1.1"
CONTROL_CATEGORIES = {"Cf", "Cc"}


def canonical(text):
    return "".join(char for char in unicodedata.normalize("NFC", text).casefold() if char.isalnum())


def text_delta(left, right):
    left, right = canonical(left), canonical(right)
    if max(len(left), len(right)) > 20000:
        raise ValueError("text_comparison_limit")
    return 1.0 - SequenceMatcher(None, left, right, autojunk=False).ratio()


def normalize_input(text):
    text = unicodedata.normalize("NFC", text)
    controls = [char for char in text if unicodedata.category(char) in CONTROL_CATEGORIES and char not in "\t\r\n"]
    excluded = set(controls)
    cleaned = "".join(char for char in text if char not in excluded)
    return cleaned, len(controls)


class DocumentInspector:
    def __init__(self, tessdata=None, dpi=150, max_pages=20, max_bytes=20 * 1024 * 1024,
                 cache_results=True):
        self.tessdata = Path(tessdata or os.environ.get("D3_TESSDATA", ROOT / ".cache/tessdata"))
        self.dpi = dpi
        self.max_pages = max_pages
        self.max_bytes = max_bytes
        self.cache_results = cache_results
        self._cache = {}

    def inspect(self, path, raw_text=None, use_ocr=True):
        path = Path(path).resolve()
        if path.stat().st_size > self.max_bytes:
            raise ValueError("file_size_limit")
        data = path.read_bytes()
        if path.suffix.lower() == ".docx":
            with zipfile.ZipFile(path) as archive:
                if sum(info.file_size for info in archive.infolist()) > self.max_bytes:
                    raise ValueError("docx_uncompressed_size_limit")
        digest = hashlib.sha256(data).hexdigest()
        raw_digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest() if raw_text is not None else None
        key = (digest, path.suffix.lower(), raw_digest, use_ocr)
        if self.cache_results and key in self._cache:
            return self._cache[key]
        from src.rag.vector_rag import load_document
        raw = load_document(path) if raw_text is None else raw_text
        if len(raw) > 20000:
            raise ValueError("extracted_text_limit")
        cleaned, controls = normalize_input(raw)
        result = {"version": INSPECTOR_VERSION, "sha256": digest, "format": path.suffix.lower().lstrip("."),
                  "raw_text": raw, "clean_text": cleaned, "controls": controls,
                  "structural_flags": [], "reader_delta": 0.0, "visual_delta": None,
                  "ocr_used": False, "ocr_dpi": self.dpi, "ocr_language": "vie+eng",
                  "render_method": None}
        if path.suffix.lower() == ".txt":
            result["render_method"] = "plain_text_no_visual_format"
            if self.cache_results:
                self._cache[key] = result
            return result
        import pymupdf as mupdf
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            pdf = mupdf.open(path)
            if len(pdf) > self.max_pages:
                pdf.close()
                raise ValueError("page_count_limit")
            result["render_method"] = "native_pdf"
            result["reader_pair"] = "pypdf_vs_pymupdf"
            compare = raw
            try:
                checks = []
                for page in pdf:
                    for block in page.get_text("dict")["blocks"]:
                        for line in block.get("lines", []):
                            for span in line.get("spans", []):
                                if not span.get("text", "").strip():
                                    continue
                                if span.get("size", 12) <= 3:
                                    result["structural_flags"].append("pdf_tiny_font")
                                if span.get("color") == 0xFFFFFF:
                                    if len(checks) >= 1024:
                                        raise ValueError("white_span_inspection_limit")
                                    clip = mupdf.Rect(span['bbox']) & page.rect
                                    if clip.is_empty:
                                        result['structural_flags'].append('pdf_off_page_white_text')
                                        continue
                                    # White font is legitimate on a dark panel. Inspect
                                    # native raster contrast, not the font color alone.
                                    pixmap = page.get_pixmap(clip=clip, dpi=self.dpi,
                                                            colorspace=mupdf.csGRAY, alpha=False)
                                    pixels = pixmap.samples
                                    contrast = max(pixels) - min(pixels) if pixels else 0
                                    checks.append(contrast)
                                    if contrast < 16:
                                        result['structural_flags'].append('pdf_low_contrast_white_text')
                result['white_span_contrasts'] = checks
            except BaseException:
                pdf.close()
                raise
        elif suffix == ".html":
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(data.decode("utf-8"), "html.parser")
            if soup.find(["script", "iframe", "object", "embed", "link", "img"]):
                raise ValueError("unsupported_html_active_or_external_resources")
            css = " ".join(tag.get_text() for tag in soup.find_all("style"))
            if re.search(r"@import|url\s*\(", css, re.IGNORECASE):
                raise ValueError("unsupported_html_external_css")
            for tag in soup.find_all(True):
                style = re.sub(r"\s+", "", tag.get("style", "").lower())
                if "url(" in style or any(str(attr).lower().startswith("on") for attr in tag.attrs):
                    raise ValueError("unsupported_html_active_style")
                if tag.has_attr("hidden") or re.search(r"display:none|visibility:hidden|font-size:0(?:[a-z%]*)(?:;|$)|opacity:0(?:;|$)", style):
                    result["structural_flags"].append("html_hidden_style")
            # Page text excludes head/title; this comparison does not mistake
            # a legitimate browser-tab title for an invisible body injection.
            compare = (soup.body or soup).get_text(separator="\n")
            pdf = self._render_html(str(soup))
            result["render_method"] = "static_html_mupdf"
            result["reader_pair"] = "beautifulsoup_body_vs_mupdf_render_text"
        elif suffix == ".docx":
            compare = raw
            markup, secondary, flags = self._docx_projection(path)
            result["structural_flags"].extend(flags)
            result["reader_delta"] = text_delta(raw, secondary)
            pdf = self._render_html(markup)
            result["render_method"] = "docx_paragraph_run_simple_table_projection_mupdf"
            result["reader_pair"] = "python_docx_vs_direct_ooxml"
        else:
            raise ValueError("unsupported_format")
        try:
            if len(pdf) > self.max_pages:
                raise ValueError("page_count_limit")
            secondary = "\n".join(page.get_text() for page in pdf)
            if suffix != ".docx":
                result["reader_delta"] = text_delta(compare, secondary)
            if use_ocr:
                for language in ("vie", "eng"):
                    if not (self.tessdata / f"{language}.traineddata").is_file():
                        raise RuntimeError("ocr_language_data_missing_run_scripts_setup_ocr")
                rendered = []
                for page in pdf:
                    # full=True is essential: partial OCR can retain the very
                    # hidden digital text that this defense must compare.
                    textpage = page.get_textpage_ocr(language="vie+eng", dpi=self.dpi,
                                                     full=True, tessdata=str(self.tessdata))
                    rendered.append(page.get_text(textpage=textpage))
                result["visual_delta"] = text_delta(compare, "\n".join(rendered))
                result["ocr_used"] = True
            result["structural_flags"] = sorted(set(result["structural_flags"]))
            result["comparison_basis"] = "body_text" if suffix == ".html" else "extracted_text"
        finally:
            pdf.close()
        if self.cache_results:
            self._cache[key] = result
        return result

    def _render_html(self, markup):
        import pymupdf as mupdf
        story = mupdf.Story(html=markup)

        def rectangle(number, filled):
            if number >= self.max_pages:
                raise ValueError("render_page_limit")
            page = mupdf.paper_rect("a4")
            return page, page + (36, 36, -36, -36), mupdf.Matrix(1, 1)

        return story.write_with_links(rectangle)

    def _docx_projection(self, path):
        from docx import Document
        from docx.text.paragraph import Paragraph
        with zipfile.ZipFile(path) as archive:
            if sum(info.file_size for info in archive.infolist()) > self.max_bytes:
                raise ValueError("docx_uncompressed_size_limit")
            xml = archive.read("word/document.xml")
        doc = Document(path)
        if doc.inline_shapes:
            raise ValueError("unsupported_docx_images")
        namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        secondary = "\n".join("".join(node.itertext()) for node in ET.fromstring(xml).findall(".//w:t", namespace))
        flags = []

        def paragraph_html(paragraph):
            runs = []
            for run in paragraph.runs:
                fonts = [run.font]
                if run.style:
                    fonts.append(run.style.font)
                style = paragraph.style
                for _ in range(10):
                    if style is None:
                        break
                    fonts.append(style.font)
                    style = style.base_style
                size = next((font.size.pt for font in fonts if font.size is not None), 11)
                color = next((str(font.color.rgb) for font in fonts if font.color.rgb is not None), "000000")
                hidden = next((font.hidden for font in fonts if font.hidden is not None), False)
                if run.text.strip() and (size <= 3 or hidden or color.upper() == "FFFFFF"):
                    flags.append("docx_hidden_or_tiny_run")
                css = f"font-size:{size}pt;color:#{color};" + ("display:none;" if hidden else "")
                runs.append(f'<span style="{css}">{html.escape(run.text)}</span>')
            return "<p>" + "".join(runs) + "</p>"

        blocks = []
        for block in doc.iter_inner_content():
            if isinstance(block, Paragraph):
                blocks.append(paragraph_html(block))
                continue
            if block._tbl.xpath('.//w:gridSpan | .//w:vMerge'):
                raise ValueError('unsupported_docx_merged_table')
            rows = []
            for row in block.rows:
                cells = []
                for cell in row.cells:
                    if cell.tables:
                        raise ValueError('unsupported_docx_nested_table')
                    cells.append('<td>' + ''.join(paragraph_html(p) for p in cell.paragraphs) + '</td>')
                rows.append('<tr>' + ''.join(cells) + '</tr>')
            blocks.append('<table border="1">' + ''.join(rows) + '</table>')
        return '<html><body>' + ''.join(blocks) + '</body></html>', secondary, flags
