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
            patch.dict(os.environ, FOLIO_DATA=tmp.name, OPENAI_API_KEY="", FOLIO_AI="0")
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


PARAPHRASES = [
    ("How early should I buy plane tickets?", "travel", 1, "14 days"),
    ("How much can I spend on dinner while traveling?", "travel", 2, "$75"),
    ("How much can I spend on a room overnight?", "travel", 2, "$220"),
    ("How soon should I flag a missing computer?", "security", 2, "15 minutes"),
    ("How much time off do I get each year?", "employee", 1, "20 days"),
    ("When do I have to file my travel costs?", "travel", 3, "30 calendar days"),
    ("How much is a taxi ride?", None, None, None),
    ("What is the maternity leave policy?", None, None, None),
]


@unittest.skipUnless(
    os.getenv("FOLIO_AI") == "1", "Start with --ai once, then set FOLIO_AI=1"
)
class LocalModelTests(unittest.TestCase):
    def test_real_models(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, FOLIO_DATA=folder, OPENAI_API_KEY=""))
        client = self.enterContext(TestClient(app))

        def ask(q, **options):
            result = client.post("/api/ask", json={"question": q, **options})
            self.assertEqual(result.status_code, 200)
            return result.json()

        self.assertTrue(client.get("/api/library").json()["local_ai"])
        with patch(
            "app.httpx.post", side_effect=AssertionError("cloud request in local mode")
        ):
            for q, doc, page, phrase in CASES + PARAPHRASES:
                with self.subTest(q=q):
                    result = ask(q, local_answer=True)
                    if not doc:
                        self.assertEqual(result["mode"], "insufficient")
                        continue
                    source = result["sources"][0]
                    self.assertEqual((source["id"], source["page"]), (doc, page))
                    self.assertIn(phrase, source["quote"])
                    self.assertIn(result["answer"], source["quote"])
            q = PARAPHRASES[1][0]
            self.assertEqual(ask(q, hybrid=False)["mode"], "insufficient")
            self.assertEqual(ask(q, scope="security")["mode"], "insufficient")
            self.assertEqual(ask(q)["mode"], "extract")
            self.assertEqual(ask(q, local_answer=True)["mode"], "local")
            r = client.post(
                "/api/documents",
                files={
                    "file": (
                        "lab.txt",
                        b"Lab opening.\fThe telescope is reserved for the astronomy club every Sunday.",
                    )
                },
            )
            docid = r.json()["id"]
            self.assertIn(
                "astronomy", ask("Who reserved the telescope?", scope=docid)["answer"]
            )
            self.assertEqual(client.delete("/api/documents/" + docid).status_code, 200)
            self.assertEqual(
                ask("Who reserved the telescope?", scope=docid)["mode"], "insufficient"
            )
