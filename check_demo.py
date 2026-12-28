"""Run against the Docker demo from a second terminal, using only Python's standard library."""

import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def call(path, data=None, *, method=None, expected=200, origin=None):
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = origin
    req = Request(
        "http://127.0.0.1:8080" + path,
        data=None if data is None else json.dumps(data).encode(),
        headers=headers,
        method=method,
    )
    try:
        res = urlopen(req, timeout=20)
    except HTTPError as exc:
        res = exc
    with res:
        if res.status != expected:
            raise RuntimeError(f"{path} returned {res.status}, expected {expected}")
        return json.load(res)


def check():
    assert call("/healthz") == {"ready": True, "mode": "samples"}
    library = call("/api/library")
    assert library["demo"] and library["local_ai"] and not library["cloud"]
    assert {d["id"] for d in library["documents"]} == {"security", "travel", "employee"}
    assert all(d["sample"] for d in library["documents"])
    print("OK  Only the three sample policies are available.")
    q = {
        "question": "How much can I spend on dinner while traveling?",
        "local_answer": True,
    }
    res = call("/api/ask", q)
    assert "$75" in res["answer"]
    source = res["sources"][0]
    assert source["id"] == "travel" and source["page"] == 2
    assert source["quote"] in call("/api/documents/travel")["pages"][1]
    assert (
        call("/api/ask", {"question": "What is the dental insurance deductible?"})[
            "mode"
        ]
        == "insufficient"
    )
    print("OK  Meal allowance, page citation and unsupported question.")
    call("/api/ask", {**q, "generate": True}, expected=422)
    call("/api/documents", {}, expected=404)
    call("/api/documents/travel", method="DELETE", expected=405)
    call("/api/ask", q, origin="https://example.org", expected=403)
    call("/api/ask", {"question": "a" * 9000}, expected=413)
    print(
        "OK  External AI, uploads, deletion, cross-origin and oversized requests blocked."
    )


if __name__ == "__main__":
    check()
