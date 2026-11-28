import re

import pytest
from fastapi.testclient import TestClient

from cgprr_ai.answer import Answerer
from cgprr_ai.corpus import load_corpus
from cgprr_ai.matcher import Matcher, load_jobs, load_resumes
from cgprr_ai.retrieval import HashingEmbedder, HybridRetriever
from cgprr_ai.server import Services, create_app


@pytest.fixture(scope="module")
def client() -> TestClient:
    docs = load_corpus()
    services = Services(
        answerer=Answerer(HybridRetriever(docs, HashingEmbedder())),
        matcher=Matcher(HashingEmbedder()),
        docs={d.doc_id: d for d in docs},
        resumes=load_resumes(),
        jobs=load_jobs(),
    )
    return TestClient(create_app(services))


def test_ui_loads_nothing_from_the_network(client: TestClient) -> None:
    html = client.get("/").text
    assert "<title>CGPRR Private AI</title>" in html
    # Every script, stylesheet and font must be served locally: the page works offline
    # and no request (and no IP or referrer) reaches a CDN or font service.
    refs = re.findall(r'(?:src|href)="([^"]+)"', html)
    assert refs and all(not r.startswith(("http:", "https:", "//")) for r in refs), refs
    for ref in (r for r in refs if r.startswith("/assets/")):
        res = client.get(ref)
        assert res.status_code == 200, ref
        if ref.endswith(".css"):
            urls = re.findall(r"url\(([^)]+)\)", res.text)
            assert all(not u.strip("'\"").startswith(("http:", "https:", "//")) for u in urls), urls


def test_ask_returns_answer_with_audit_trail_and_highlight(client: TestClient) -> None:
    a = client.post("/api/ask", json={"question": "What is the bond at Aravali?"}).json()
    assert a["status"] == "answered"
    assert a["filters"]["states"] == ["Haryana"]
    src = next(s for s in a["sources"] if s["doc_id"] == "BOND-HR-2026")
    assert src["cited"] and "INR 10,00,000" in src["highlights"]
    assert a["guard"]["numbers_checked"] == a["guard"]["numbers_supported"] > 0
    assert all(h["doc_id"] != "BOND-WB-2026" for h in a["retrieval"])


def test_ask_refusal_and_validation(client: TestClient) -> None:
    a = client.post("/api/ask", json={"question": "What is the NRI quota tuition fee at Aravali?"}).json()
    assert (a["status"], a["reason"], a["sources"]) == ("refused", "unsupported_quota", [])
    assert client.post("/api/ask", json={"question": ""}).status_code == 422


def test_match_audit_and_eval_endpoints(client: TestClient) -> None:
    jobs = client.get("/api/jobs").json()
    assert len(jobs) == 5
    blind = client.get("/api/match/J1").json()
    assert blind["ranked"][0]["id"] == "C07" and len(blind["ranked"][0]["explanation"]) == 2
    assert "gender" not in blind["ranked"][0] and "college" not in blind["ranked"][0]
    assert client.get("/api/match/J9").status_code == 404
    audit = client.get("/api/audit").json()
    for row in audit["counterfactual"]:
        assert row["blind_with_gap"] == row["blind_gap_closed"]
    assert client.get("/api/eval").status_code == 200


def test_guard_lab_endpoint_flags_incident_1(client: TestClient) -> None:
    ok = client.post("/api/guard", json={"answer": "The bond is INR 10,00,000 [BOND-HR-2026].",
                                          "doc_ids": ["BOND-HR-2026"]}).json()
    assert ok["ok"] and ok["mentions"][0]["supported"]
    bad = client.post("/api/guard", json={"answer": "The bond is INR 5 lakh [BOND-HR-2026].",
                                           "doc_ids": ["BOND-HR-2026", "BOND-WB-2026"]}).json()
    assert not bad["ok"] and not bad["mentions"][0]["supported"]
    assert len(client.get("/api/documents").json()) == 28


def test_match_breakdown_sums_to_score_and_hides_protected_values(client: TestClient) -> None:
    for scorer in ("blind", "baseline"):
        top = client.get(f"/api/match/J1?scorer={scorer}").json()["ranked"][0]
        assert abs(sum(top["breakdown"].values()) - top["score"]) < 0.3
        assert "maternity" not in str(top) and "gender" not in top["seen"]
    c07 = next(r for r in client.get("/api/match/J1").json()["ranked"] if r["id"] == "C07")
    assert c07["breakdown"]["adjustment"] == 0 and c07["other_rank"] >= 1
