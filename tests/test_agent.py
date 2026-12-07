"""Offline tests: no model downloads, real college text or API calls."""
import json
import unittest
from types import SimpleNamespace
from src.agent import evidence_for, validate_response, generate


class FakeRetriever:
    def search(self, query, top_k):
        return [{"chunk_id": "demo", "title": "Synthetic example",
                 "content": "The fictional test library opens at nine.",
                 "source": "https://example.org/test", "source_type": "pdf",
                 "page": 3, "score": 0.91}]


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.evidence = evidence_for("Example question", FakeRetriever())

    def payload(self, source_id="S1", quote="The fictional test library opens at nine."):
        return json.dumps({"status": "answered", "claims": [
            {"text": "The test library opens at nine.", "source_id": source_id, "quote": quote}
        ]})

    def test_valid_evidence(self):
        result = validate_response(self.payload(), self.evidence)
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["sources"][0]["page"], 3)
        self.assertTrue(result["warnings"])

    def test_unknown_citation(self):
        self.assertEqual(validate_response(self.payload("S99"), self.evidence)["status"], "insufficient")

    def test_fabricated_quote(self):
        self.assertEqual(validate_response(self.payload(quote="The library opens at seven."), self.evidence)["status"], "insufficient")

    def test_invalid_json(self):
        self.assertEqual(validate_response("not JSON", self.evidence)["status"], "insufficient")

    def test_empty_question(self):
        with self.assertRaises(ValueError):
            evidence_for(" ", FakeRetriever())

    def test_threshold(self):
        self.assertEqual(evidence_for("test", FakeRetriever(), min_score=0.95), [])

    def test_no_evidence_no_api(self):
        self.assertEqual(generate("test", [], "")["status"], "insufficient")

    def test_mock_api(self):
        client = SimpleNamespace(models=SimpleNamespace(
            generate_content=lambda **kwargs: SimpleNamespace(text=self.payload())))
        self.assertEqual(generate("test", self.evidence, "", client=client)["status"], "answered")


if __name__ == "__main__":
    unittest.main()
