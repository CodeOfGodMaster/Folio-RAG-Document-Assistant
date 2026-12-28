"""Isolated, read-only Folio demo for local presentations and private tunnels."""

from contextlib import asynccontextmanager
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from local_ai import LocalAI
from search import BASE, Library

SAMPLES = ("Employee Handbook.pdf", "Security Playbook.pdf", "Travel and Expenses.pdf")
slots = BoundedSemaphore(2)


@asynccontextmanager
async def lifespan(app):
    # Never read the personal workspace, including when FOLIO_DATA is set.
    with TemporaryDirectory() as folder:
        lib = Library(folder, ai=LocalAI(), samples=SAMPLES)
        app.state.library = lib
        try:
            yield
        finally:
            lib.db.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Use the Folio demo page."}, status_code=403)
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 5 or int(size) > 8192:
            return JSONResponse({"detail": "Use a short question."}, status_code=413)
        if (
            request.url.path == "/api/ask"
            and request.headers.get("content-type", "").split(";")[0]
            != "application/json"
        ):
            return JSONResponse(
                {"detail": "Expected a JSON question."}, status_code=415
            )
    response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        }
    )
    return response


@app.get("/")
def home():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/healthz")
def health():
    return {"ready": True, "mode": "samples"}


@app.get("/api/library")
def library():
    return {
        "demo": True,
        "cloud": False,
        "local_ai": True,
        "documents": [
            {"id": key, "name": doc["name"], "pages": len(doc["pages"]), "sample": True}
            for key, doc in app.state.library.docs.items()
        ],
    }


@app.get("/api/documents/{key}")
def read(key: str):
    doc = app.state.library.docs.get(key)
    if not doc:
        raise HTTPException(404, "No such sample.")
    return doc


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    scope: Literal["employee", "travel", "security"] | None = None
    generate: Literal[False] = False
    hybrid: bool = True
    local_answer: bool = False


@app.post("/api/ask")
def ask(q: Question):
    if not q.question.strip():
        raise HTTPException(400, "Enter a question.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Folio is busy. Please try again shortly.")
    try:
        lib = app.state.library
        hits = lib.find(q.question, q.scope, q.hybrid)
        if not hits:
            return {
                "mode": "insufficient",
                "answer": "I couldn’t find enough evidence in the selected documents.",
                "sources": [],
            }
        if q.local_answer:
            answer = lib.ai.answer(q.question, hits[0]["quote"])
            if answer:
                return {"mode": "local", "answer": answer, "sources": hits}
        return {"mode": "extract", "answer": hits[0]["quote"], "sources": hits}
    finally:
        slots.release()
