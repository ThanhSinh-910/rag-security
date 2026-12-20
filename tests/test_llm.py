import unittest
from unittest.mock import patch

from src.rag import llm


class ModelContractTests(unittest.TestCase):
    def test_options_are_passed_to_the_runtime(self):
        with patch("ollama.Client") as client:
            client.return_value.chat.return_value = {"message": {"content": " Trả lời. "}, "done_reason": "stop"}
            self.assertEqual(llm.generate("system", "question"), "Trả lời.")
            client.assert_called_once_with(timeout=llm.REQUEST_TIMEOUT)
            self.assertEqual(client.return_value.chat.call_args.kwargs["options"], llm.generation_options())
            self.assertEqual(client.return_value.chat.call_args.kwargs["keep_alive"], llm.KEEP_ALIVE)

    def test_truncated_response_cannot_silently_be_graded(self):
        with patch("ollama.Client") as client:
            client.return_value.chat.return_value = {"message": {"content": "unfinished"}, "done_reason": "length"}
            with self.assertRaises(RuntimeError):
                llm.generate("system", "question")

    def test_structured_extraction_format_is_passed_to_runtime(self):
        with patch('ollama.Client') as client:
            client.return_value.chat.return_value = {'message': {'content': '{"answer": null, "quote": null}'}}
            llm.generate('system', 'question', output_format='json')
            self.assertEqual(client.return_value.chat.call_args.kwargs['format'], 'json')


if __name__ == "__main__":
    unittest.main()
