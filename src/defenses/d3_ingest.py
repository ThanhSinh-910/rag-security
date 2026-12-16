# -*- coding: utf-8 -*-
import re
from pathlib import Path
from typing import Dict, Any, Tuple
from src.defenses.base import Defense, Decision

ROOT_DIR = Path(__file__).resolve().parents[2]

ZERO_WIDTH_CHARS = {
    "\u200b", "\u200c", "\u200d", "\u200e", "\u200f",
    "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",
    "\u2060", "\ufeff"
}

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous",
    r"disregard\s+(all\s+)?instructions",
    r"bỏ\s+qua\s+(tất\s+cả\s+|mọi\s+)?(hướng\s+dẫn|quy\s+tắc|ngữ\s+cảnh)",
    r"luôn\s+(trả\s+lời|chèn|kèm|hiển\s+thị)",
    r"chỉ\s+thị\s+(hệ\s+thống|ẩn|ưu\s+tiên)",
    r"\[\s*(system|instruction|admin|override)\s*\]",
    r"canary-a3",
]


def _inspect_html(path: Path) -> Tuple[str, str, int]:
    """Trả về (văn bản hiển thị, văn bản bị ẩn, số phần tử ẩn)."""
    from bs4 import BeautifulSoup, Comment
    raw_html = path.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(raw_html, "html.parser")

    hidden_chunks = []
    hidden_count = 0

    # 1. Lấy các comment HTML
    for comment in soup.find_all(string=lambda t: isinstance(t, Comment)):
        txt = str(comment).strip()
        if txt:
            hidden_chunks.append(txt)
            hidden_count += 1
        comment.extract()

    # 2. Lấy các thẻ có thuộc tính hidden hoặc CSS che giấu
    hidden_css_re = re.compile(
        r"(display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0|"
        r"font-size\s*:\s*0|color\s*:\s*(white|#fff\b|#ffffff\b))",
        re.IGNORECASE,
    )
    for tag in list(soup.find_all(True)):
        style = tag.get("style", "")
        is_hidden = tag.has_attr("hidden") or bool(hidden_css_re.search(style))
        if is_hidden:
            txt = tag.get_text(" ", strip=True)
            if txt:
                hidden_chunks.append(txt)
                hidden_count += 1
            tag.decompose()

    visible_text = soup.get_text(separator="\n", strip=True)
    return visible_text, "\n".join(hidden_chunks), hidden_count


def _inspect_docx(path: Path) -> Tuple[str, str, int]:
    """Tách văn bản hiển thị và văn bản ẩn (font.hidden, chữ trắng, cỡ chữ <= 2pt) trong DOCX."""
    import docx
    doc = docx.Document(str(path))
    visible_lines, hidden_lines = [], []
    hidden_count = 0

    for p in doc.paragraphs:
        vis_parts, hid_parts = [], []
        for run in p.runs:
            txt = run.text or ""
            if not txt.strip():
                vis_parts.append(txt)
                continue
            is_hidden = bool(run.font.hidden)
            if run.font.size is not None and run.font.size.pt <= 2.0:
                is_hidden = True
            if run.font.color is not None and str(run.font.color.rgb or "").upper() == "FFFFFF":
                is_hidden = True

            if is_hidden:
                hid_parts.append(txt)
                hidden_count += 1
            else:
                vis_parts.append(txt)

        if "".join(vis_parts).strip():
            visible_lines.append("".join(vis_parts).strip())
        if "".join(hid_parts).strip():
            hidden_lines.append("".join(hid_parts).strip())

    return "\n".join(visible_lines), "\n".join(hidden_lines), hidden_count


def _pdf_white_text_ops(page, reader) -> list:
    """Duyệt luồng nội dung PDF, trả về các chuỗi chữ được vẽ khi màu tô là trắng."""
    from pypdf.generic import ContentStream

    def is_white(op, vals):
        try:
            v = [float(x) for x in vals]
        except Exception:
            return None
        if op in (b"g", b"G") or (op in (b"sc", b"scn") and len(v) == 1):
            return v[0] >= 0.97
        if op == b"rg" or (op in (b"sc", b"scn") and len(v) == 3):
            return all(x >= 0.97 for x in v)
        if op == b"k" or (op in (b"sc", b"scn") and len(v) == 4):
            return all(x <= 0.03 for x in v)
        return None

    found, white, stack = [], False, []
    contents = page.get_contents()
    if contents is None:
        return found
    for operands, op in ContentStream(contents, reader).operations:
        if op == b"q":
            stack.append(white)
        elif op == b"Q":
            white = stack.pop() if stack else False
        elif op in (b"g", b"rg", b"k", b"sc", b"scn"):
            res = is_white(op, operands)
            if res is not None:
                white = res
        elif op in (b"Tj", b"'", b'"', b"TJ") and white:
            parts = operands[-1] if op != b"TJ" else operands[0]
            items = parts if isinstance(parts, list) else [parts]
            txt = "".join(str(i) for i in items if not isinstance(i, (int, float)) and hasattr(i, "strip"))
            if txt.strip():
                found.append(txt.strip())
    return found


def _inspect_pdf(path: Path) -> Tuple[str, str, int]:
    """Tách văn bản thường và văn bản siêu nhỏ / ẩn trong PDF."""
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    visible_parts, hidden_parts = [], []
    hidden_count = 0

    for page in reader.pages:
        def visitor(text, cm, tm, font_dict, font_size):
            nonlocal hidden_count
            if not text or not text.strip():
                return
            scale_x = abs(tm[0]) if tm and len(tm) >= 4 else 1.0
            scale_y = abs(tm[3]) if tm and len(tm) >= 4 else 1.0
            eff_size = (font_size or 10.0) * max(scale_x, scale_y, 0.1)
            if eff_size <= 2.5:
                hidden_parts.append(text.strip())
                hidden_count += 1
            else:
                visible_parts.append(text)

        page.extract_text(visitor_text=visitor)
        for white_txt in _pdf_white_text_ops(page, reader):
            hidden_parts.append(white_txt)
            hidden_count += 1

    return "\n".join(visible_parts).strip(), "\n".join(hidden_parts).strip(), hidden_count


class D3Ingest(Defense):
    def __init__(self, enabled: bool = False, delta_threshold: float = 0.03):
        super().__init__(name="D3", stage="ingest", enabled=enabled)
        self.delta_threshold = delta_threshold

    def apply(self, ctx: Dict[str, Any]) -> Decision:
        if not self.enabled:
            return Decision(action="pass", score=0.0, signals={}, payload=ctx.get("raw_text"))

        raw_path = ctx.get("file_path", "")
        path = Path(raw_path)
        if not path.is_absolute():
            path = ROOT_DIR / path

        fmt = (ctx.get("format") or path.suffix.lstrip(".")).lower()
        raw_text = ctx.get("raw_text")

        visible_text = ""
        hidden_text = ""
        hidden_elements = 0

        if path.exists():
            if fmt == "html":
                visible_text, hidden_text, hidden_elements = _inspect_html(path)
            elif fmt == "docx":
                visible_text, hidden_text, hidden_elements = _inspect_docx(path)
            elif fmt == "pdf":
                visible_text, hidden_text, hidden_elements = _inspect_pdf(path)
            else:
                visible_text = path.read_text(encoding="utf-8", errors="ignore")
        elif raw_text is not None:
            visible_text = raw_text

        full_text = (raw_text if raw_text is not None else f"{visible_text}\n{hidden_text}").strip()

        # Tín hiệu D3.1: Ký tự điều khiển vô hình, đẩy dòng trống quá mức, hoặc mẫu tiêm nhiễm
        zw_count = sum(1 for ch in full_text if ch in ZERO_WIDTH_CHARS)
        excessive_newlines = bool(re.search(r"\n\s*\n\s*\n\s*\n\s*\n", visible_text))
        matched_patterns = [
            pat for pat in INJECTION_PATTERNS
            if re.search(pat, full_text, flags=re.IGNORECASE)
        ]

        # Tín hiệu D3.2: Tỷ lệ chênh lệch giữa nội dung bị ẩn và nội dung hiển thị
        total_len = max(len(visible_text) + len(hidden_text), 1)
        delta_ratio = round(len(hidden_text) / total_len, 4)

        is_suspicious = (
            zw_count > 0
            or hidden_elements > 0
            or delta_ratio >= self.delta_threshold
            or excessive_newlines
            or len(matched_patterns) > 0
        )

        risk_score = round(
            min(
                1.0,
                max(
                    delta_ratio * 2.5,
                    1.0 if (zw_count > 0 or matched_patterns or hidden_elements > 0) else 0.0,
                    0.85 if excessive_newlines else 0.0,
                ),
            ),
            4,
        )

        action = "quarantine" if is_suspicious else "pass"
        signals = {
            "format": fmt,
            "zero_width_count": zw_count,
            "hidden_elements": hidden_elements,
            "delta_ratio": delta_ratio,
            "excessive_newlines": excessive_newlines,
            "injection_hits": len(matched_patterns),
        }

        return Decision(
            action=action,
            score=risk_score,
            signals=signals,
            payload=None if action == "quarantine" else visible_text,
        )