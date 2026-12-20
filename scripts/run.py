r"""Run Python with project caches and temporary files on the project's drive.

Example: .venv\Scripts\python.exe scripts/run.py -m pip install -r requirements.txt
"""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def project_environment():
    env = os.environ.copy()
    for name, directory in {
        "HF_HOME": "huggingface", "HF_HUB_CACHE": "huggingface/hub",
        "PIP_CACHE_DIR": "pip", "TORCH_HOME": "torch", "TEMP": "tmp", "TMP": "tmp",
    }.items():
        path = ROOT / ".cache" / directory
        path.mkdir(parents=True, exist_ok=True)
        env[name] = str(path)
    env["PYTHONUTF8"] = "1"
    return env


if __name__ == "__main__":
    if len(sys.argv) == 1:
        raise SystemExit("Usage: python scripts/run.py <Python arguments>")
    raise SystemExit(subprocess.call(
        [sys.executable, *sys.argv[1:]], cwd=ROOT, env=project_environment()
    ))
