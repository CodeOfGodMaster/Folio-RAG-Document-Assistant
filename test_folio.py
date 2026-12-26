import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app
from search import BASE

CASES = [
    ("What is the daily meal allowance?", "travel", 2, "$75"),
    ("What is the hotel limit?", "travel", 2, "$220"),
    ("When do I submit my expense report?", "travel", 3, "30 calendar days"),
    ("Who approves business travel?", "travel", 1, "manager"),
    ("How many days can I work remotely?", "employee", 2, "three days"),
    ("What is my learning budget?", "employee", 3, "$1,200"),
    ("How much paid vacation do employees get?", "employee", 1, "20 days"),
    ("When should I report a lost laptop?", "security", 2, "15 minutes"),
    ("How long do we keep audit logs?", "security", 3, "90 days"),
    ("Do accounts require multi-factor authentication?", "security", 1, "required"),
    ("What is our dental insurance deductible?", None, None, None),
    ("Can I bring a pet to the office?", None, None, None),
]


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(
            patch.dict(os.environ, FOLIO_DATA=tmp.name, OPENAI_API_KEY="")
        )
        self.client = self.enterContext(TestClient(app))

    def ask(self, q, **kwargs):
        return self.client.post("/api/ask", json=dict(question=q, **kwargs))

    def test_retrieval(self):
        for question, doc, page, text in CASES:
            with self.subTest(question=question):
                out = self.ask(question).json()
                if not doc:
                    self.assertEqual(out["mode"], "insufficient")
                    continue
                src = out["sources"][0]
                self.assertEqual((doc, page), (src["id"], src["page"]))
                self.assertIn(text, src["quote"])
                actual = self.client.get("/api/documents/" + doc).json()["pages"][
                    page - 1
                ]
                self.assertIn(src["quote"], actual)

    def test_documents(self):
        path = "/api/documents"
        res = self.client.post(
            path,
            files={
                "file": (
                    "example.txt",
                    b"Opening dates.\fAutumn registration starts on October 12.",
                )
            },
        )
        key = res.json()["id"]
        question = "When does autumn registration start?"
        self.assertEqual(self.ask(question, scope=key).json()["sources"][0]["page"], 2)
        self.assertEqual(self.ask(question, scope="travel").json()["sources"], [])
        self.assertEqual(self.client.delete(path + "/" + key).status_code, 200)
        self.assertEqual(self.ask(question).json()["sources"], [])
        self.assertEqual(self.client.delete(path + "/travel").status_code, 400)

    def test_uploads(self):
        for name, data in [
            ("bad.pdf", b"%PDF-1.4\n%%EOF"),
            ("empty.md", b""),
            ("other.png", b"abc"),
        ]:
            self.assertEqual(
                self.client.post(
                    "/api/documents", files={"file": (name, data)}
                ).status_code,
                400,
            )
        pdf = (BASE / "samples" / "Travel and Expenses.pdf").read_bytes()
        key = self.client.post(
            "/api/documents", files={"file": ("trip.pdf", pdf)}
        ).json()["id"]
        self.assertEqual(
            self.ask("daily meal allowance", scope=key).json()["sources"][0]["page"], 2
        )

    def test_generation_is_opt_in(self):
        q = CASES[0][0]
        self.assertEqual(self.ask(q, generate=True).status_code, 400)
        with (
            patch.dict(os.environ, OPENAI_API_KEY="test"),
            patch("app.httpx.post") as post,
        ):
            self.ask(q)
            self.ask(CASES[-2][0], generate=True)
            post.assert_not_called()

            def respond(idx):
                post.return_value.json.return_value = {
                    "output": [
                        {
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": '{"answer":"$75","source":'
                                    + str(idx)
                                    + "}",
                                }
                            ]
                        }
                    ]
                }
                return self.ask(q, generate=True)

            self.assertEqual(respond(1).json()["sources"][0]["page"], 2)
            self.assertEqual(respond(42).status_code, 502)

    def test_cross_origin(self):
        res = self.client.post(
            "/api/ask",
            json={"question": "test"},
            headers={"Origin": "https://example.org"},
        )
        self.assertEqual(res.status_code, 403)
