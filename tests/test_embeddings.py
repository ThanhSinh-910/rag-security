import json
from pathlib import Path
import unittest
from unittest.mock import patch

from src.rag import llm, vector_rag


class EmbeddingWorkerTests(unittest.TestCase):
    def test_empty_input_does_not_start_a_process(self):
        with patch.object(vector_rag.subprocess, "run") as process:
            self.assertEqual(vector_rag.embed([], "query: "), [])
            process.assert_not_called()

    def test_worker_preserves_prefix_and_exits_before_return(self):
        captured = {}

        def complete(command, **kwargs):
            captured.update(json.loads(Path(command[-2]).read_text(encoding="utf-8")))
            Path(command[-1]).write_text(json.dumps([[0.6, 0.8]]), encoding="utf-8")
            from subprocess import CompletedProcess
            return CompletedProcess(command, 0, "", "")

        with patch.object(llm, "EMBEDDING_WORKER", True), patch.object(vector_rag.subprocess, "run", side_effect=complete):
            self.assertEqual(vector_rag.embed(["Câu hỏi"], "query: "), [[0.6, 0.8]])
        self.assertEqual(captured, {"texts": ["Câu hỏi"], "prefix": "query: "})

    def test_failed_worker_cannot_produce_silent_empty_embeddings(self):
        from subprocess import CompletedProcess
        with patch.object(llm, "EMBEDDING_WORKER", True), \
             patch.object(vector_rag.subprocess, "run", return_value=CompletedProcess([], 1, "", "failed")):
            with self.assertRaisesRegex(RuntimeError, "Embedding worker failed"):
                vector_rag.embed(["text"], "passage: ")


if __name__ == "__main__":
    unittest.main()
