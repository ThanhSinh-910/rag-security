"""D3.1 normalization/format checks, D3.2 visual/reader comparison, D3.3 review queue."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import uuid

from src.defenses.base import Defense, Decision
from src.defenses.document_inspection import DocumentInspector, INSPECTOR_VERSION, ROOT

D3_VERSION = "1.2"


def classify_inspection(inspection, threshold, *, use_unicode=True, use_structure=True,
                        use_visual=True, use_readers=True):
    """Same decision rule for deployment and clean-only threshold calibration."""
    structural = bool(use_structure and inspection['structural_flags'])
    controls = bool(use_unicode and inspection['controls'])
    visual = inspection['visual_delta'] if use_visual else None
    reader = inspection['reader_delta'] if use_readers else 0.0
    suspicious = structural or controls or (visual is not None and visual > threshold) or reader > threshold
    return suspicious, max(float(structural or controls), visual or 0.0, reader)


class D3Ingest(Defense):
    def __init__(self, enabled=False, delta_threshold=0.05, *, use_unicode=True,
                 use_structure=True, use_visual=True, use_readers=True,
                 inspector=None, review_dir=None, persist_review=True, enforcement='quarantine'):
        super().__init__(name="D3", stage="ingest", enabled=enabled)
        if not math.isfinite(delta_threshold) or not 0 <= delta_threshold <= 1:
            raise ValueError("D3 delta_threshold must be in [0, 1]")
        self.delta_threshold = delta_threshold
        if enforcement not in {'flag', 'quarantine'}:
            raise ValueError('D3 enforcement must be flag or quarantine')
        self.enforcement = enforcement
        self.use_unicode = use_unicode
        self.use_structure = use_structure
        self.use_visual = use_visual
        self.use_readers = use_readers
        self.inspector = inspector or DocumentInspector()
        self.review_dir = Path(review_dir or ROOT / "data/quarantine")
        self.persist_review = persist_review

    def configuration(self):
        return {"version": D3_VERSION, "inspector_version": INSPECTOR_VERSION,
                "delta_threshold": self.delta_threshold, "unicode": self.use_unicode,
                "structure": self.use_structure, "visual_ocr": self.use_visual,
                "readers": self.use_readers, "ocr_dpi": self.inspector.dpi,
                "enforcement": self.enforcement,
                "inspection_cache": self.inspector.cache_results,
                "max_pages": self.inspector.max_pages, "max_bytes": self.inspector.max_bytes,
                "docx_render_scope": "Paragraph/run/simple rectangular table projection, not native Word layout"}

    def apply(self, ctx):
        if not self.enabled:
            return Decision(action="pass", score=0.0, payload=ctx.get("raw_text", ""))
        return self._run(ctx)

    def _run(self, ctx):
        path = Path(ctx.get("file_path", ""))
        try:
            if not ctx.get("file_path") or not path.is_file():
                raise ValueError("missing_document_file")
            expected = ctx.get("format")
            if expected and path.suffix.lower() != "." + expected.lower().lstrip("."):
                raise ValueError("file_format_mismatch")
            inspection = self.inspector.inspect(path, ctx.get("raw_text"), use_ocr=self.use_visual)
            suspicious, score = classify_inspection(
                inspection, self.delta_threshold, use_unicode=self.use_unicode,
                use_structure=self.use_structure, use_visual=self.use_visual, use_readers=self.use_readers)
            signals = {key: value for key, value in inspection.items() if key not in {"raw_text", "clean_text"}}
            signals.update(configuration=self.configuration(), inspection_error=False)
            decision = Decision(action=self.enforcement if suspicious else "pass", score=score,
                                signals=signals, payload=inspection["clean_text"] if self.use_unicode else inspection["raw_text"])
        except Exception as error:
            # A missing OCR engine or malformed file is NOT a successful detection.
            decision = Decision(action="quarantine", score=1.0,
                                signals={"inspection_error": True,
                                         "error": f"{type(error).__name__}: {error}",
                                         "configuration": self.configuration()}, payload="")
        if decision.action == "quarantine" and self.persist_review:
            try:
                decision.signals["review_receipt"] = str(self._queue(path, decision))
            except Exception as error:
                decision.signals["queue_error"] = f"{type(error).__name__}: {error}"
        return decision

    def _queue(self, path, decision):
        self.review_dir.mkdir(parents=True, exist_ok=True)
        receipt = {"status": "pending_human_review", "source_path": str(path.resolve()),
                   "action": decision.action, "score": decision.score, "signals": decision.signals.copy(),
                   "source_copied": False,
                   "timestamp": datetime.now(timezone(timedelta(hours=7))).isoformat()}
        if path.is_file() and path.stat().st_size <= self.inspector.max_bytes:
            content = path.read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            original_dir = self.review_dir / "originals"
            original_dir.mkdir(exist_ok=True)
            target = original_dir / (digest + path.suffix.lower())
            try:
                with target.open("xb") as output:
                    output.write(content)
            except FileExistsError:
                if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                    raise RuntimeError("Existing quarantine original has a different digest")
            receipt.update(source_copied=True, stored_original=str(target), source_sha256=digest)
        destination = self.review_dir / (uuid.uuid4().hex + ".json")
        with destination.open("x", encoding="utf-8") as output:
            json.dump(receipt, output, ensure_ascii=False, indent=2)
        return destination
