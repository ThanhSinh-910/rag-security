"""Fetch OCR language data from a pinned official Tesseract release into D.

PyMuPDF's embedded OCR engine uses these data files; no system installation,
PATH change, Administrator rights or standalone Tesseract executable is needed.
"""
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / ".cache" / "tessdata"
RELEASE = "4.1.0"


def setup():
    DESTINATION.mkdir(parents=True, exist_ok=True)
    files = {}
    for name in ("eng.traineddata", "vie.traineddata", "LICENSE"):
        url = f"https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/{RELEASE}/{name}"
        target = DESTINATION / name
        if not target.exists():
            with urllib.request.urlopen(url, timeout=120) as response:
                data = response.read(32 * 1024 * 1024 + 1)
            if len(data) > 32 * 1024 * 1024 or (name.endswith("traineddata") and len(data) < 10000):
                raise RuntimeError(f"Unexpected OCR data size: {name}")
            temporary = target.with_suffix(target.suffix + ".part")
            temporary.write_bytes(data)
            temporary.replace(target)
        files[name] = {"url": url, "size": target.stat().st_size,
                       "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}
        print(f"Ready: {target}", flush=True)
    manifest = {"repository": "tesseract-ocr/tessdata_fast", "release": RELEASE,
                "note": "Observed download hashes for reproducibility, not an independently verified signature",
                "files": files}
    (DESTINATION / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    setup()
