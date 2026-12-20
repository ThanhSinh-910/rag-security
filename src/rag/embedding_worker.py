"""Private file-based embedding worker; run using the project's interpreter."""
import json
from pathlib import Path
import sys

from src.rag.vector_rag import embed_local


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python -m src.rag.embedding_worker input.json vectors.json")
    request = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    vectors = embed_local(request["texts"], request["prefix"])
    Path(sys.argv[2]).write_text(json.dumps(vectors), encoding="utf-8")
