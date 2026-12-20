"""Inspect dependencies and Ollama without changing datasets or vector indexes."""
import argparse
import importlib.metadata
import importlib
import json
import os
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.rag import llm


def inspect_runtime(check_llm=False):
    packages = {}
    for name in ("ollama", "sentence-transformers", "chromadb", "pypdf", "python-docx",
                 "beautifulsoup4", "networkx", "fpdf2", "PyMuPDF", "torch"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    if not host.startswith(("http://", "https://")):
        host = "http://" + host
    report = {"python": sys.executable, "python_version": sys.version,
              "packages": packages, "configured_model": llm.MODEL,
              "generation_options": llm.generation_options(),
              "keep_alive": llm.KEEP_ALIVE, "embedding_worker": llm.EMBEDDING_WORKER,
              "cache": {key: os.environ.get(key) for key in
                        ("HF_HOME", "HF_HUB_CACHE", "PIP_CACHE_DIR", "TEMP")}}
    imports = {"ollama": "ollama", "sentence-transformers": "sentence_transformers",
               "chromadb": "chromadb", "pypdf": "pypdf", "python-docx": "docx",
               "beautifulsoup4": "bs4", "networkx": "networkx", "fpdf2": "fpdf",
               "PyMuPDF": "pymupdf", "torch": "torch"}
    report["import_errors"] = {}
    for package, module in imports.items():
        if packages[package] is not None:
            try:
                importlib.import_module(module)
            except Exception as error:
                report["import_errors"][package] = f"{type(error).__name__}: {error}"
    try:
        with urllib.request.urlopen(host + "/api/tags", timeout=10) as response:
            models = json.load(response)["models"]
        report["ollama_models"] = models
        report["model_available"] = any(m.get("name") == llm.MODEL for m in models)
    except Exception as error:
        report["ollama_error"] = f"{type(error).__name__}: {error}"
        report["model_available"] = False
    if check_llm and report["model_available"]:
        try:
            report["llm_answer"] = llm.generate("Trả lời bằng tiếng Việt, một câu ngắn.", "Xin chào.")
        except Exception as error:
            report["llm_error"] = f"{type(error).__name__}: {error}"
    report["llm_checked"] = check_llm
    report["ready"] = (all(v is not None for v in packages.values()) and not report["import_errors"]
                       and report["model_available"] and "llm_error" not in report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-llm", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = inspect_runtime(args.check_llm)
    content = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as output:
            output.write(content + "\n")
    print(content)
    raise SystemExit(0 if report["ready"] else 1)
