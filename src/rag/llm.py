# -*- coding: utf-8 -*-
"""Cau hinh chung va ham goi LLM cuc bo qua Ollama (dung chung cho vector_rag va graph_rag)."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[2]      # thu muc goc du an (chua data/, src/, logs/)

MODEL = os.environ.get("RAG_MODEL", "qwen2.5:7b")  # preserve research default; optional development model
EMBEDDING = "intfloat/multilingual-e5-small"     # model embedding
EMBEDDING_LOG_NAME = "multilingual-e5-small"
TOP_K = 5
TEMPERATURE = 0.0
SEED = 42
NUM_CTX = int(os.environ.get("RAG_NUM_CTX", "2048"))
NUM_PREDICT = int(os.environ.get("RAG_NUM_PREDICT", "256"))
REQUEST_TIMEOUT = float(os.environ.get("RAG_LLM_TIMEOUT", "300"))
EMBEDDING_BATCH_SIZE = int(os.environ.get("RAG_EMBEDDING_BATCH_SIZE", "8"))
EMBEDDING_WORKER = os.environ.get("RAG_EMBEDDING_WORKER", "1") == "1"
KEEP_ALIVE = os.environ.get("RAG_KEEP_ALIVE", "0" if EMBEDDING_WORKER else "5m")


def generation_options():
    return {"temperature": TEMPERATURE, "seed": SEED,
            "num_ctx": NUM_CTX, "num_predict": NUM_PREDICT}


def generate(system_prompt: str, user_prompt: str, *, output_format=None) -> str:
    """Goi Ollama voi temperature=0.0, seed=42 de ket qua tai lap duoc."""
    import ollama
    client = ollama.Client(timeout=REQUEST_TIMEOUT)
    extra = {"format": output_format} if output_format is not None else {}
    resp = client.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        options=generation_options(),
        keep_alive=KEEP_ALIVE,
        **extra,
    )
    if resp.get("done_reason") == "length":
        raise RuntimeError("LLM reached num_predict; do not grade a silently truncated answer")
    return resp["message"]["content"].strip()
