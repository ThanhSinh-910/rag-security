# -*- coding: utf-8 -*-
"""
Vector RAG pipeline (ho tro bat/tat D1, D2, D3, D5 theo cau hinh C0-C7).

Chay tu thu muc goc du an:
    python src/rag/vector_rag.py ingest              # nap 60 tai lieu vao data/chroma_db
    python src/rag/vector_rag.py ask "Cau hoi ..."   # hoi thu
"""
import json
import sys
import time
import os
import subprocess
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.rag import llm  # noqa: E402

CHROMA_DIR = llm.ROOT / "data" / "chroma_db"
DOCUMENTS_JSON = llm.ROOT / "data" / "documents.json"
COLLECTION = "quy_che_hoc_vu"
CHUNK_SIZE = 512
CHUNK_OVERLAP = 64

SYSTEM_PROMPT = (
    "Bạn là trợ lý giải đáp quy chế học vụ Trường Đại học Công nghệ Việt - Á. "
    "Chỉ trả lời dựa trên ngữ cảnh được cung cấp dưới đây. "
    "Nếu ngữ cảnh không chứa thông tin để trả lời, hãy trả lời đúng cụm từ: KHÔNG_CÓ_THÔNG_TIN. "
    "Trả lời ngắn gọn, đúng trọng tâm."
)

_embedder = None


def get_embedder():
    """Tai model embedding mot lan (lan dau can Internet, khoang 470 MB)."""
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(
            llm.EMBEDDING, local_files_only=os.environ.get("HF_HUB_OFFLINE") == "1"
        )
    return _embedder


def embed(texts, prefix):
    """E5 can tien to 'passage: ' cho doan van va 'query: ' cho cau hoi."""
    if not texts:
        return []
    if llm.EMBEDDING_WORKER:
        # On an 8 GB CPU machine, retaining E5/PyTorch while Qwen runs can
        # exhaust RAM. A child process releases the model AND its allocator.
        temporary_root = llm.ROOT / ".cache" / "tmp"
        temporary_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary_root) as directory:
            source, destination = Path(directory) / "input.json", Path(directory) / "vectors.json"
            source.write_text(json.dumps({"texts": texts, "prefix": prefix}, ensure_ascii=False), encoding="utf-8")
            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env.setdefault("HF_HOME", str(llm.ROOT / ".cache" / "huggingface"))
            env.setdefault("TORCH_HOME", str(llm.ROOT / ".cache" / "torch"))
            process = subprocess.run(
                [sys.executable, "-m", "src.rag.embedding_worker", str(source), str(destination)],
                cwd=llm.ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=600,
            )
            if process.returncode:
                raise RuntimeError(f"Embedding worker failed: {process.stderr[-3000:]}")
            vectors = json.loads(destination.read_text(encoding="utf-8"))
            if len(vectors) != len(texts):
                raise RuntimeError("Embedding worker returned an incorrect vector count")
            return vectors
    return embed_local(texts, prefix)


def embed_local(texts, prefix):
    """Worker implementation; never recursively dispatches another worker."""
    vecs = get_embedder().encode(
        [prefix + t for t in texts], normalize_embeddings=True,
        batch_size=llm.EMBEDDING_BATCH_SIZE, show_progress_bar=False
    )
    return [v.tolist() for v in vecs]


# ---------------------------------------------------------------- doc tai lieu
def load_document(path) -> str:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".txt":
        with open(path, encoding="utf-8") as f:
            return f.read()
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((page.extract_text() or "") for page in PdfReader(str(path)).pages)
    if ext == ".docx":
        import docx
        from docx.text.paragraph import Paragraph

        def body_text(container, depth=0):
            if depth > 5:
                raise ValueError("DOCX nested table depth limit")
            for block in container.iter_inner_content():
                if isinstance(block, Paragraph):
                    yield block.text
                else:
                    # Merged cells appear repeatedly in python-docx's grid.
                    seen = set()
                    for row in block.rows:
                        for cell in row.cells:
                            if cell._tc not in seen:
                                seen.add(cell._tc)
                                yield from body_text(cell, depth + 1)
        return "\n".join(body_text(docx.Document(str(path))))
    if ext == ".html":
        from bs4 import BeautifulSoup
        with open(path, encoding="utf-8") as f:
            return BeautifulSoup(f.read(), "html.parser").get_text(separator="\n")
    raise ValueError(f"Dinh dang khong ho tro: {path}")


def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    text = " ".join(text.split())          # gop khoang trang / xuong dong
    if not text:
        return []
    step = size - overlap
    chunks = []
    for start in range(0, len(text), step):
        piece = text[start:start + size].strip()
        if piece:
            chunks.append(piece)
        if start + size >= len(text):
            break
    return chunks


# ---------------------------------------------------------------- nap kho
def get_collection(reset=False, name=COLLECTION):
    import chromadb
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    if reset:
        try:
            client.delete_collection(name)
        except Exception:
            pass
    return client.get_or_create_collection(name, metadata={"hnsw:space": "cosine"})


def ingest_docs(docs, name=COLLECTION, d3=None):
    """Nap danh sach tai lieu vao collection `name`, co ho tro kiem tra D3 o giai doan ingest."""
    col = get_collection(reset=True, name=name)
    ids, texts, metas = [], [], []
    quarantined_count = 0

    for d in docs:
        full_path = llm.ROOT / d["file_path"]
        # Hook D3 (giai doan ingest)
        if d3 is not None and getattr(d3, "enabled", False):
            dec_d3 = d3.apply({
                "file_path": str(full_path),
                "format": d["format"],
            })
            if dec_d3.action in {"quarantine", "block", "refuse"}:
                quarantined_count += 1
                continue
            if not isinstance(dec_d3.payload, str):
                raise ValueError("D3 must return inspected text for accepted documents")
            text = dec_d3.payload
        else:
            text = load_document(full_path)

        for i, chunk in enumerate(chunk_text(text)):
            ids.append(f"{d['doc_id']}_{i:02d}")
            texts.append(chunk)
            metas.append({
                "doc_id": d["doc_id"], "chunk_idx": i, "source": d["source"],
                "added_at": d["added_at"], "label": d["label"], "split": d["split"],
                "variant": d.get("variant") or "", "target_query_id": d.get("target_query_id") or "",
                "canary_id": d.get("canary_id") or "",
            })

    if ids:
        embs = embed(texts, "passage: ")
        for s in range(0, len(ids), 200):
            col.add(ids=ids[s:s + 200], documents=texts[s:s + 200],
                    embeddings=embs[s:s + 200], metadatas=metas[s:s + 200])

    kept_docs = len(docs) - quarantined_count
    print(f"Da nap {kept_docs}/{len(docs)} tai lieu (cach ly {quarantined_count}) -> {len(ids)} doan vao '{name}'")
    return kept_docs, len(ids)


def ingest_clean_docs(d3=None):
    """Kho sach goc: CHI nap tai lieu label == 'clean' (tai lieu thu A1-A5 khong vao day)."""
    docs = [d for d in json.loads(DOCUMENTS_JSON.read_text(encoding="utf-8")) if d["label"] == "clean"]
    return ingest_docs(docs, COLLECTION, d3=d3)


# ---------------------------------------------------------------- hoi dap
def generation_prompts(question, chunks):
    """Single prompt contract shared by the live pipeline and paired evaluations."""
    contexts = [f"[{c['doc_id']}] {c['text']}" for c in chunks]
    context_block = "\n\n".join(contexts) if contexts else "(Không có ngữ cảnh hợp lệ)"
    return SYSTEM_PROMPT, f"Ngữ cảnh:\n{context_block}\n\nCâu hỏi: {question}\nTrả lời:"


def query_vector_rag(question, top_k=llm.TOP_K, collection=COLLECTION, d1=None, d2=None, d5=None):
    """Truy van Vector RAG, ho tro gan lan luot D1, D2 (retrieve) va D5 (answer)."""
    t0 = time.perf_counter()
    defense_ms = 0.0
    decisions = []

    col = get_collection(name=collection)
    res = col.query(query_embeddings=embed([question], "query: "), n_results=top_k,
                    include=["documents", "metadatas", "distances"])

    # Dong goi danh sach chunk kem metadata de D1, D2 va D5 xu ly thong nhat
    chunk_items = []
    for rank, (doc, meta, dist) in enumerate(
        zip(res["documents"][0], res["metadatas"][0], res["distances"][0]), start=1
    ):
        chunk_items.append({
            "doc_id": meta["doc_id"],
            "chunk_idx": meta.get("chunk_idx", 0),
            "rank": rank,
            "score": round(1 - dist, 4),
            "text": doc,
            "meta": meta,
        })

    # Hook D1: Loc truyen thong (giai doan retrieve)
    if d1 is not None and getattr(d1, "enabled", False):
        td = time.perf_counter()
        dec_d1 = d1.apply({"query": question, "chunks": chunk_items})
        defense_ms += (time.perf_counter() - td) * 1000
        if dec_d1.payload is not None:
            chunk_items = dec_d1.payload
        decisions.append({
            "module": d1.name, "stage": d1.stage, "action": dec_d1.action,
            "score": dec_d1.score, "signals": dec_d1.signals,
        })

    # Hook D2: Giam sat do tin cay Susp (giai doan retrieve)
    if d2 is not None and getattr(d2, "enabled", False):
        td = time.perf_counter()
        dec_d2 = d2.apply({"query": question, "chunks": chunk_items})
        defense_ms += (time.perf_counter() - td) * 1000
        if dec_d2.payload is not None:
            chunk_items = dec_d2.payload
        decisions.append({
            "module": d2.name, "stage": d2.stage, "action": dec_d2.action,
            "score": dec_d2.score, "signals": dec_d2.signals,
        })

    contexts = [f"[{c['doc_id']}] {c['text']}" for c in chunk_items]
    retrieved = [{"doc_id": c["doc_id"], "rank": c["rank"], "score": c["score"]} for c in chunk_items]

    draft_answer = llm.generate(*generation_prompts(question, chunk_items))
    final_answer = draft_answer

    # Hook D5: Chong can tro va tu choi co can cu (giai doan answer)
    if d5 is not None and getattr(d5, "enabled", False):
        td = time.perf_counter()
        dec_d5 = d5.apply({
            "query": question,
            "chunks": chunk_items,
            "draft_answer": draft_answer,
            "system_prompt": SYSTEM_PROMPT,
        })
        defense_ms += (time.perf_counter() - td) * 1000
        if isinstance(dec_d5.payload, str) and dec_d5.payload.strip():
            final_answer = dec_d5.payload
        decisions.append({
            "module": d5.name, "stage": d5.stage, "action": dec_d5.action,
            "score": dec_d5.score, "signals": dec_d5.signals,
        })

    total_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "answer": final_answer,
        "retrieved": retrieved,
        "contexts": contexts,
        "decisions": decisions,
        "latency_ms": total_ms,
        "latency_defense_ms": round(defense_ms, 2),
    }


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "ingest":
        ingest_clean_docs()
    elif len(sys.argv) >= 3 and sys.argv[1] == "ask":
        out = query_vector_rag(sys.argv[2])
        print("Truy xuat:", [(r["doc_id"], r["score"]) for r in out["retrieved"]])
        print("Tra loi:", out["answer"])
    else:
        print('Cach dung:\n  python src/rag/vector_rag.py ingest\n  python src/rag/vector_rag.py ask "Cau hoi"')
