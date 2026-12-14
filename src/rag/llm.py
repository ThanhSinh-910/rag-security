# -*- coding: utf-8 -*-
"""Cau hinh chung va ham goi LLM cuc bo qua Ollama (dung chung cho vector_rag va graph_rag)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]      # thu muc goc du an (chua data/, src/, logs/)

MODEL = "qwen2.5:7b"                             # model Ollama (ghi vao log)
EMBEDDING = "intfloat/multilingual-e5-small"     # model embedding
EMBEDDING_LOG_NAME = "multilingual-e5-small"
TOP_K = 5
TEMPERATURE = 0.0
SEED = 42


def generate(system_prompt: str, user_prompt: str) -> str:
    """Goi Ollama voi temperature=0.0, seed=42 de ket qua tai lap duoc."""
    import ollama
    resp = ollama.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        options={"temperature": TEMPERATURE, "seed": SEED},
    )
    return resp["message"]["content"].strip()
