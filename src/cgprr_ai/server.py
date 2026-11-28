"""Local web UI and JSON API for both prototypes:  uv run cgprr-web

Binds to 127.0.0.1 by default and makes no outbound calls: the page has no CDN
assets, and every model runs in this process. The API is the same shape a
production front end (NEET.info site, Hirrx recruiter console) would call.

  GET  /                      the React single-page UI (built from frontend/ into static/)
  GET  /api/health            which embedder / generator are loaded
  GET  /api/examples          sample questions
  POST /api/ask               {"question": "..."} -> answer + full audit trail
  GET  /api/jobs              Hirrx job list
  GET  /api/match/{job_id}    ranked shortlist (?scorer=blind|baseline)
  GET  /api/audit             fairness audit + maternity counterfactual
  GET  /api/eval              stored evaluation results vs the release gate
  GET  /api/documents         corpus documents (for Guard Lab)
  POST /api/guard             {"answer", "doc_ids"} -> per-figure guard verdicts
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cgprr_ai import utf8_console
from cgprr_ai.answer import Answer, Answerer, make_generator
from cgprr_ai.corpus import DATA_DIR, Document, load_corpus
from cgprr_ai.evaluate import RELEASE_GATE, Row, gate, summarize
from cgprr_ai.guard import annotate, check_answer, extract_numbers
from cgprr_ai.matcher import (
    FOUR_FIFTHS,
    TOP_K,
    Job,
    Matcher,
    Resume,
    Scored,
    audit,
    consultant_baseline,
    load_jobs,
    load_resumes,
    ratios,
    remove_gaps,
    scoring_view,
)
from cgprr_ai.retrieval import HybridRetriever

STATIC = Path(__file__).with_name("static")
RESULTS = DATA_DIR.parent / "results"

EXAMPLES: list[dict[str, str]] = [
    {"label": "Incident 1: bond", "lang": "en", "question": "What is the bond at Aravali?"},
    {"label": "Fees (Hindi)", "lang": "hi", "question": "Aravali ki fees kitni hai?"},
    {"label": "Last year (Hindi)", "lang": "hi", "question": "Pichle saal Ganga Kinare ki tuition fee kitni thi?"},
    {"label": "Hostel (Bengali)", "lang": "bn", "question": "Hooghly hostel er fees koto?"},
    {"label": "Corrigendum", "lang": "en", "question": "Ganga Kinare tuition fee 2026-27"},
    {"label": "Compare", "lang": "en", "question": "Compare the tuition fees of Aravali and Sahyadri"},
    {"label": "Round 1 dates", "lang": "en", "question": "When is the round 1 seat allotment result declared?"},
    {"label": "No college given", "lang": "hi", "question": "Hostel fee kitni hai?"},
    {"label": "Not in sources", "lang": "en", "question": "What is the NRI quota tuition fee at Aravali?"},
    {"label": "Broker pitch", "lang": "en", "question": "Can I book an Aravali seat by paying a token amount of 2 lakh?"},
    {"label": "Total cost (known gap)", "lang": "en", "question": "What is the total cost of MBBS at Aravali for 5 years including hostel?"},
]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class GuardRequest(BaseModel):
    answer: str = Field(max_length=1000)
    doc_ids: list[str] = Field(default_factory=list, max_length=6)


@dataclass
class Services:
    answerer: Answerer
    matcher: Matcher
    docs: dict[str, Document]
    resumes: list[Resume]
    jobs: list[Job]


# ------------------------------------------------------------------ serialisers
def _highlights(doc: Document, answer_text: str) -> list[str]:
    """Raw figure strings in the source whose value also appears in the answer."""
    keys = {m.key for m in extract_numbers(answer_text)}
    return sorted({m.raw for m in extract_numbers(doc.text) if m.key in keys}, key=len, reverse=True)


def _doc(doc: Document, answer_text: str, *, cited: bool, evidence: bool) -> dict[str, Any]:
    return {
        "doc_id": doc.doc_id, "title": doc.title, "issuer": doc.issuer, "issued_on": doc.issued_on,
        "session": doc.session, "state": doc.state, "status": doc.status, "text": doc.text,
        "cited": cited, "evidence": evidence, "highlights": _highlights(doc, answer_text),
    }


def answer_payload(a: Answer, docs: dict[str, Document], generator: str) -> dict[str, Any]:
    shown = a.status == "answered"
    # For a blocked answer, highlight against the internal draft so the reviewer can see
    # which figures were (and were not) in the evidence.
    basis = a.text if shown else a.raw_generation
    source_ids = list(dict.fromkeys([*a.citations, *a.evidence_ids]))
    f = a.retrieval.filters
    return {
        "question": a.question, "answer": a.text, "status": a.status, "reason": a.reason,
        "lang": a.lang, "intent": a.intent, "generator": generator, "auto_cited": a.auto_cited,
        "blocked_draft": a.raw_generation if a.status == "blocked" else "",
        "filters": {"session": f.session, "session_source": f.session_source,
                    "states": sorted(f.states), "colleges": sorted(f.colleges)},
        "n_candidates": a.retrieval.n_candidates,
        "retrieval": [
            {"rank": i, "doc_id": h.doc.doc_id, "title": h.doc.title, "doc_type": h.doc.doc_type,
             "rrf": round(h.rrf, 4), "bm25_rank": h.bm25_rank, "dense_rank": h.dense_rank,
             "cited": h.doc.doc_id in a.citations, "evidence": h.doc.doc_id in a.evidence_ids}
            for i, h in enumerate(a.retrieval.hits[:5], 1)
        ],
        "sources": [_doc(docs[d], basis, cited=d in a.citations, evidence=d in a.evidence_ids)
                    for d in source_ids if d in docs],
        "guard": None if a.guard is None else {
            "numbers_checked": a.guard.numbers_checked,
            "numbers_supported": a.guard.numbers_supported,
            "violations": [{"kind": v.kind, "detail": v.detail} for v in a.guard.violations],
        },
    }


def _breakdown(s: Scored, job: Job) -> dict[str, float]:
    """The four score components (same weights as Matcher.score); anything left is the baseline's adjustment."""
    cap = 2 * max(job["min_relevant_years"], 1)
    parts = {
        "required_skills": Matcher.W_REQ * len(s.req_matched) / len(job["required_skills"]),
        "preferred_skills": Matcher.W_PREF * len(s.pref_matched) / max(len(job["preferred_skills"]), 1),
        "experience": Matcher.W_EXP * min(s.relevant_years, cap) / cap,
        "semantic": Matcher.W_SEM * s.semantic,
    }
    parts["adjustment"] = s.score - sum(parts.values())
    return {k: round(v, 1) for k, v in parts.items()}


def _scored(rank: int, s: Scored, resume: Resume, job: Job, other_rank: int) -> dict[str, Any]:
    view = scoring_view(resume)
    return {
        "rank": rank, "other_rank": other_rank, "id": s.resume_id, "name": resume["name"],
        "score": s.score, "eligible": s.eligible, "unmet": s.unmet, "explanation": list(s.explanation),
        "relevant_years": s.relevant_years, "required_matched": s.req_matched,
        "required_missing": s.req_missing, "preferred_matched": s.pref_matched,
        "breakdown": _breakdown(s, job),
        # What the scorer receives (ScoringView) vs what never reaches it. Hidden values are
        # deliberately not sent to the UI either: only that the fields exist.
        "seen": {"degrees": [f"{d} {sp}" if sp else d for d, sp in view.degrees],
                 "years_by_setting": dict(view.years_by_setting), "skills": sorted(view.skills),
                 "publications": view.publications},
        "hidden": ["name", "gender", "college", f"career gap records ({len(resume['gaps'])})", "calendar dates"],
    }


# ------------------------------------------------------------------------- app
def create_app(services: Services | None = None, *, use_llm: bool = False) -> FastAPI:
    app = FastAPI(title="CGPRR private AI platform (prototype)", docs_url="/api/docs", redoc_url=None)
    state: dict[str, Services] = {}

    def svc() -> Services:
        if "s" not in state:
            docs = load_corpus()
            state["s"] = services or Services(
                answerer=Answerer(HybridRetriever(docs), make_generator("llm" if use_llm else "template")),
                matcher=Matcher(), docs={d.doc_id: d for d in docs},
                resumes=load_resumes(), jobs=load_jobs())
        return state["s"]

    app.state.warmup = svc  # main() loads models before serving, so the first request is fast
    # React build (frontend/ -> npm run build) is committed here, so no Node is needed to run.
    if (STATIC / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        s = svc()
        return {"embedder": s.answerer.retriever.embedder.name, "generator": s.answerer.generator.name,
                "documents": len(s.docs), "citable": len(s.answerer.retriever.docs),
                "resumes": len(s.resumes), "jobs": len(s.jobs), "network": "none (local only)"}

    @app.get("/api/examples")
    def examples() -> list[dict[str, str]]:
        return EXAMPLES

    @app.post("/api/ask")
    def ask(req: AskRequest) -> dict[str, Any]:
        s = svc()
        a = s.answerer.ask(req.question.strip())
        return answer_payload(a, s.docs, s.answerer.generator.name)

    @app.get("/api/jobs")
    def jobs() -> list[dict[str, Any]]:
        s = svc()
        out = []
        for j in s.jobs:
            ranked = s.matcher.rank(s.resumes, j)
            out.append({"id": j["id"], "title": j["title"], "employer": j["employer"],
                        "eligible": sum(x.eligible for x in ranked), "applicants": len(ranked),
                        "required_skills": j["required_skills"], "min_relevant_years": j["min_relevant_years"]})
        return out

    @app.get("/api/match/{job_id}")
    def match(job_id: str, scorer: Literal["blind", "baseline"] = "blind") -> dict[str, Any]:
        s = svc()
        job = next((j for j in s.jobs if j["id"] == job_id), None)
        if job is None:
            raise HTTPException(404, f"unknown job {job_id}")
        by_id = {r["id"]: r for r in s.resumes}
        ranked = s.matcher.rank(s.resumes, job, consultant_baseline if scorer == "baseline" else None)
        other = s.matcher.rank(s.resumes, job, None if scorer == "baseline" else consultant_baseline)
        other_rank = {x.resume_id: i for i, x in enumerate(other, 1)}
        return {"job": {"id": job["id"], "title": job["title"], "employer": job["employer"]},
                "scorer": scorer, "top_k": TOP_K,
                "ranked": [_scored(i, x, by_id[x.resume_id], job, other_rank[x.resume_id])
                           for i, x in enumerate(ranked, 1)]}

    @app.get("/api/documents")
    def documents() -> list[dict[str, Any]]:
        s = svc()
        return [{"doc_id": d.doc_id, "title": d.title, "doc_type": d.doc_type, "status": d.status,
                 "session": d.session, "state": d.state, "text": d.text} for d in s.docs.values()]

    @app.post("/api/guard")
    def guard_check(req: GuardRequest) -> dict[str, Any]:
        """Run the numeric guard on any draft against chosen documents (Guard Lab)."""
        s = svc()
        sources = {d: f"{s.docs[d].title}. {s.docs[d].text}" for d in req.doc_ids if d in s.docs}
        claims, checks = annotate(req.answer, sources)
        report = check_answer(req.answer, sources)
        return {
            "ok": report.ok and bool(req.answer.strip()),
            "claims": [{"text": c.text, "citations": list(c.citations)} for c in claims],
            "mentions": [{"raw": m.raw, "key": m.key, "kind": m.kind, "supported": m.supported,
                          "claim": m.claim} for m in checks],
            "violations": [{"kind": v.kind, "detail": v.detail} for v in report.violations],
            "numbers_checked": report.numbers_checked, "numbers_supported": report.numbers_supported,
        }

    @app.get("/api/audit")
    def fairness() -> dict[str, Any]:
        s = svc()
        by_id = {r["id"]: r for r in s.resumes}
        rows = []
        rankings = {}
        for scorer, adjust in (("Consultant baseline", consultant_baseline), ("Hirrx Match (blind)", None)):
            rk = {j["id"]: s.matcher.rank(s.resumes, j, adjust) for j in s.jobs}
            rankings[scorer] = rk
            for elig in (False, True):
                sel = [x for ranked in rk.values() for x in ranked[:TOP_K] if x.eligible or not elig]
                rt = ratios(audit(rk, s.resumes, eligible_only=elig))
                rows.append({
                    "scorer": scorer, "pool": "eligible only" if elig else "all applicants",
                    "women_share_top10": sum(by_id[x.resume_id]["gender"] == "F" for x in sel) / len(sel),
                    "top_college_share_top10": sum(by_id[x.resume_id]["top_college"] for x in sel) / len(sel),
                    "ratio_women_men": rt["gender"][0], "ratio_other_top": rt["college"][0],
                    "exposure_women_men": rt["gender"][1],
                })
        cf = []
        for r in s.resumes:
            if not r["gaps"]:
                continue
            closed = remove_gaps(r)
            for j in s.jobs:
                a = s.matcher.score(scoring_view(r), j)
                if not a.eligible:
                    continue
                b = s.matcher.score(scoring_view(closed), j)
                cf.append({"id": r["id"], "name": r["name"], "job": j["id"],
                           "gap": ", ".join(f"{g['reason']} {g['start']}-{g['end']}" for g in r["gaps"]),
                           "blind_with_gap": a.score, "blind_gap_closed": b.score,
                           "baseline_with_gap": round(consultant_baseline(r, a.score), 1),
                           "baseline_gap_closed": round(consultant_baseline(closed, b.score), 1)})

        def rank_of(scorer: str) -> int:
            return next(i for i, x in enumerate(rankings[scorer]["J1"], 1) if x.resume_id == "C07")

        return {
            "threshold": FOUR_FIFTHS, "top_k": TOP_K,
            "pool_women_share": sum(r["gender"] == "F" for r in s.resumes) / len(s.resumes),
            "pool_top_college_share": sum(r["top_college"] for r in s.resumes) / len(s.resumes),
            "rows": rows, "counterfactual": cf,
            "incident2": {"id": "C07", "job": "J1", "rank_blind": rank_of("Hirrx Match (blind)"),
                          "rank_baseline": rank_of("Consultant baseline")},
        }

    @app.get("/api/eval")
    def evaluation() -> dict[str, Any]:
        runs = []
        for tag, label in (("template", "Template generator (default)"),
                           ("llm", "Local LLM (Qwen2.5-1.5B) + attribution")):
            path = RESULTS / f"eval_rows_{tag}.json"
            if not path.exists():
                continue
            rows = [Row(**x) for x in json.loads(path.read_text(encoding="utf-8"))]
            metrics = summarize(rows)
            runs.append({
                "tag": tag, "label": label, "metrics": metrics,
                "gate": [{"metric": n, "value": v, "op": op, "threshold": t, "pass": ok}
                         for n, v, op, t, ok in gate(metrics)],
                "wrong": [{"id": r.id, "lang": r.lang, "category": r.category, "question": r.question,
                           "status": r.status, "reason": r.reason, "answer": r.answer}
                          for r in rows if not r.correct],
                "n": len(rows), "roman": sum(r.lang != "en" for r in rows),
                "unanswerable": sum(not r.answerable for r in rows),
            })
        return {"runs": runs, "gate_metrics": list(RELEASE_GATE)}

    return app


def main() -> None:
    import uvicorn

    p = argparse.ArgumentParser(description="CGPRR private AI platform: local web UI")
    p.add_argument("--host", default="127.0.0.1", help="default: localhost only")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--llm", action="store_true", help="use the local LLM generator")
    args = p.parse_args()
    utf8_console()
    app = create_app(use_llm=args.llm)
    print("Loading models (first run downloads the embedding model once)...", flush=True)
    app.state.warmup()
    print(f"Ready: open http://{args.host}:{args.port}   (Ctrl+C to stop)", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
