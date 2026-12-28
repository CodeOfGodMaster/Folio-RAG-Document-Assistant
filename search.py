"""Small single-user library. Only extracted text is stored on disk."""

import io
import json
import math
import re
from collections import Counter
from pathlib import Path
from threading import RLock
from uuid import uuid4

from pypdf import PdfReader
from qdrant_client import QdrantClient, models

BASE = Path(__file__).resolve().parent
STOP = set(
    """the a an for how much many does do it is are can could may i my in from
what when who which why where me your of you we our to have has at with as by if and or
please about get tell be on up there that this should would need take us per company
policy according document documents before after will allowed""".split()
)
ALIASES = {
    "remotely": "remote",
    "reimbursement": "expense",
    "reimbursements": "expense",
    "vacation": "leave",
    "holidays": "leave",
    "holiday": "leave",
    "lodging": "hotel",
    "hotels": "hotel",
    "meals": "meal",
    "laptops": "laptop",
    "days": "day",
    "employees": "employee",
    "lost": "lose",
    "learning": "training",
    "expenses": "expense",
    "receipts": "receipt",
    "reports": "report",
    "annually": "annual",
    "flights": "flight",
    "books": "book",
    "costs": "cost",
    "refunds": "refund",
    "deadline": "due",
    "authentication": "mfa",
}


def terms(text):
    return Counter(
        ALIASES.get(t, t)
        for t in re.findall(r"[^\W_]+", text.casefold())
        if t not in STOP
    )


def extract(name, raw, sample=False):
    if not raw or len(raw) > 5 * 1024**2:
        raise ValueError("Select a file between 1 byte and 5 MB.")
    if name.lower().endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(raw))
            if reader.is_encrypted or len(reader.pages) > 80:
                raise ValueError()
            pages = [page.extract_text() or "" for page in reader.pages]
        except Exception as e:
            raise ValueError(
                "Use an unlocked, text-based PDF with at most 80 pages."
            ) from e
    elif name.lower().endswith((".txt", ".md")):
        try:
            pages = raw.decode("utf-8-sig").split("\f")
        except UnicodeError as e:
            raise ValueError("Save your file as UTF-8 text.") from e
    else:
        raise ValueError("Choose a PDF, TXT or Markdown file.")
    if len(pages) > 80 or sum(map(len, pages)) > 200_000:
        raise ValueError("Limit each document to 80 pages and 200,000 characters.")
    clean = []
    for text in pages:
        if sample:
            # The included PDFs have running headers, footers and short section titles.
            lines = text.strip().splitlines()[2:-2]
            text = "\n".join(lines)
            text = re.sub(r"(?m)^([^.!?\n]{2,23})\n(?=[A-Z])", r"\n\n\1\n\n", text)
        clean.append(
            "\n\n".join(
                " ".join(s.split()) for s in re.split(r"\n\s*\n", text) if s.strip()
            )
        )
    if not any(terms(s) for s in clean):
        raise ValueError("No readable text. Scanned PDFs need OCR first.")
    return clean


def chunks(text):
    for paragraph in text.split("\n\n"):
        while len(paragraph) > 540:
            pos = paragraph.rfind(". ", 200, 540) + 1
            if not pos:
                pos = paragraph.rfind(" ", 200, 540)
            if pos <= 0:
                pos = 540
            yield paragraph[:pos].strip()
            paragraph = paragraph[pos:].strip()
        if paragraph:
            yield paragraph


class Library:
    def __init__(self, folder, ai=None, samples=None):
        self.ai = ai
        self.vectors = {}
        self.folder = Path(folder)
        self.folder.mkdir(exist_ok=True, parents=True)
        self.lock = RLock()
        self.docs = {}
        sample_dir = BASE / "samples"
        files = (
            (sample_dir / name for name in samples)
            if samples is not None
            else sample_dir.glob("*.pdf")
        )
        for path in sorted(files):
            self.docs[path.stem.split()[0].lower()] = {
                "name": path.name,
                "pages": extract(path.name, path.read_bytes(), True),
                "sample": True,
            }
        for path in self.folder.glob("*.json"):
            self.docs[path.stem] = json.loads(path.read_text(encoding="utf-8"))
        self.index(self.docs)

    def index(self, docs):
        rows = []
        df = Counter()
        for key, doc in docs.items():
            for n, page in enumerate(doc["pages"], 1):
                for passage in chunks(page):
                    counts = terms(passage)
                    if not counts or (doc["sample"] and len(passage) < 25):
                        continue
                    df.update(counts.keys())
                    rows.append(
                        (
                            {
                                "id": key,
                                "name": doc["name"],
                                "page": n,
                                "quote": passage,
                            },
                            counts,
                        )
                    )
                    if len(rows) > 3000 or len(df) > 80000:
                        raise ValueError(
                            "Library is full. Try removing a document first."
                        )
        vocab = {
            word: (i, 1 + math.log((1 + len(rows)) / (1 + freq)))
            for i, (word, freq) in enumerate(df.items())
        }
        # Reuse embeddings for unchanged passages. Only retain current library text.
        dense = {}
        if self.ai:
            quotes = list(dict.fromkeys(meta["quote"] for meta, _ in rows))
            dense = {q: self.vectors[q] for q in quotes if q in self.vectors}
            new = [q for q in quotes if q not in dense]
            dense.update(zip(new, self.ai.embed(new), strict=True))
        db = QdrantClient(":memory:")
        db.create_collection(
            "library",
            vectors_config={
                "meaning": models.VectorParams(
                    size=384, distance=models.Distance.COSINE
                )
            }
            if self.ai
            else {},
            sparse_vectors_config={"text": models.SparseVectorParams()},
        )
        for start in range(0, len(rows), 128):
            points = [
                models.PointStruct(
                    id=i,
                    vector={
                        "text": self.vector(counts, vocab),
                        **({"meaning": dense[meta["quote"]]} if self.ai else {}),
                    },
                    payload=meta,
                )
                for i, (meta, counts) in enumerate(rows[start : start + 128], start)
            ]
            db.upsert("library", points=points)
        if hasattr(self, "db"):
            self.db.close()
        self.db, self.vocab, self.docs, self.vectors = db, vocab, docs, dense

    @staticmethod
    def vector(counts, vocab):
        weights = [
            (vocab[t][0], (1 + math.log(c)) * vocab[t][1])
            for t, c in counts.items()
            if t in vocab
        ]
        length = math.sqrt(sum(v * v for _, v in weights))
        return models.SparseVector(
            indices=[i for i, _ in weights], values=[v / length for _, v in weights]
        )

    def change(self, key, doc=None):
        with self.lock:
            old = self.docs
            updated = old.copy()
            path = self.folder / (key + ".json")
            if doc:
                if len(old) >= 23:
                    raise ValueError("Remove an upload before adding another file.")
                if any(
                    d["name"].casefold() == doc["name"].casefold() for d in old.values()
                ):
                    raise ValueError("That filename is already in the library.")
                updated[key] = doc
            elif key in old and not old[key]["sample"]:
                del updated[key]
            else:
                raise ValueError("Only uploaded documents can be removed.")
            self.index(updated)
            try:
                if doc:
                    temp = path.with_suffix(".tmp")
                    temp.write_text(json.dumps(doc), encoding="utf-8")
                    temp.replace(path)
                else:
                    path.unlink()
            except OSError:
                self.index(old)
                raise
            return key

    def upload(self, name, raw):
        name = Path(name).name.strip()
        if not 1 <= len(name) <= 120:
            raise ValueError("Use a filename of 1 to 120 characters.")
        return self.change(
            uuid4().hex, {"name": name, "pages": extract(name, raw), "sample": False}
        )

    def find(self, question, scope=None, hybrid=True):
        with self.lock:
            counts = terms(question)
            vector = self.vector(counts, self.vocab)
            semantic = bool(hybrid and self.ai)
            if not vector.indices and not semantic:
                return []
            filt = (
                models.Filter(
                    must=[
                        models.FieldCondition(
                            key="id", match=models.MatchValue(value=scope)
                        )
                    ]
                )
                if scope
                else None
            )
            hits = (
                self.db.query_points(
                    "library", query=vector, using="text", query_filter=filt, limit=6
                ).points
                if vector.indices
                else []
            )
            lexical = {}
            for hit in hits:
                overlap = len(counts.keys() & terms(hit.payload["quote"]).keys())
                if hit.score < 0.14 or overlap / len(counts) < 0.42:
                    continue
                if overlap == 1 and len(counts) > 1:
                    continue
                lexical[hit.id] = hit
            if not semantic:
                return [hit.payload for hit in list(lexical.values())[:3]]
            # Apply the same file filter before retrieving either group of candidates.
            dense = self.db.query_points(
                "library",
                query=self.ai.embed(
                    [re.sub(r"(?i)work from home", "work remotely", question)]
                )[0],
                using="meaning",
                query_filter=filt,
                limit=8,
            ).points
            candidates = {h.id: h for h in dense if h.score >= 0.48}
            candidates.update(lexical)
            if not candidates:
                return []
            similarity = {h.id: h.score for h in dense}
            scored = [
                (
                    0.85 * similarity.get(k, 0)
                    + 0.15 * (lexical[k].score if k in lexical else 0),
                    h.payload,
                )
                for k, h in candidates.items()
            ]
            scored.sort(key=lambda item: item[0], reverse=True)
            return [item for score, item in scored[:3] if score >= scored[0][0] * 0.68]
