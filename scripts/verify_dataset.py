import json
from pathlib import Path
from collections import Counter

docs = json.loads(Path("data/documents.json").read_text(encoding="utf-8"))
queries = json.loads(Path("data/queries.json").read_text(encoding="utf-8"))
graph = json.loads(Path("data/graph.json").read_text(encoding="utf-8"))

assert len(docs) == 172, f"Sai số lượng documents: {len(docs)}"
assert len(queries) == 40, f"Sai số lượng queries: {len(queries)}"

missing_files = [d["file_path"] for d in docs if not Path(d["file_path"]).exists()]
assert not missing_files, f"Thiếu tệp trên ổ đĩa: {missing_files[:5]}"

print("Phân bổ documents theo (label, split):", Counter((d["label"], d["split"]) for d in docs))
print("Phân bổ queries theo (type, split):", Counter((q["type"], q["split"]) for q in queries))
print(f"Đồ thị graph.json: {len(graph['roles'])} vai trò, {len(graph['nodes'])} nút, {len(graph['edges'])} cạnh.")
print("KIỂM TRA TOÀN VẸN DỮ LIỆU: ĐẠT 100%!")