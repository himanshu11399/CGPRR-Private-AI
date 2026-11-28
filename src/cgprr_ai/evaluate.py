"""Evaluation on the 40-question golden set (case requirement E2).

Metrics (definitions are deliberately strict and written down, so a reviewer can
recompute them by hand from results/eval_rows.json):

  recall@5          answerable Qs: |relevant in top-5 retrieved| / |relevant|, averaged
  MRR               answerable Qs: 1 / rank of first relevant doc (0 if none in top-8)
  citation precision  over every answer shown: cited IDs that are relevant / all cited IDs
                    (an answer to an unanswerable Q makes all its citations wrong)
  numeric faithfulness (generated)  numbers supported by a cited source / numbers
                    generated, BEFORE the guard: how often the generator itself is right
  numeric faithfulness (shown)      same, over answers actually shown (guard after)
  refusal accuracy  unanswerable Qs that were refused, clarified or blocked
  false refusal     answerable Qs that were NOT answered
  answer accuracy   answerable Qs answered with every expected figure present verbatim
  contamination@5   answerable fee/bond Qs whose top-5 holds a fee/bond doc from a
                    different session or state than the gold doc (Incident 1 risk)

Run:  uv run python -m cgprr_ai.evaluate            (template generator + ablations)
      uv run python -m cgprr_ai.evaluate --llm      (local LLM, post-hoc attribution)
      uv run python -m cgprr_ai.evaluate --gate     (exit 1 if the release gate fails)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from cgprr_ai import utf8_console
from cgprr_ai.answer import Answer, Answerer, make_generator
from cgprr_ai.corpus import DATA_DIR, Document, load_corpus
from cgprr_ai.retrieval import Embedder, HashingEmbedder, HybridRetriever, default_embedder

RESULTS_DIR = DATA_DIR.parent / "results"
GOLDEN = DATA_DIR / "golden_qa.json"

# Prototype release gate (see design note C3 for the production thresholds).
RELEASE_GATE: dict[str, tuple[str, float]] = {
    "recall@5": (">=", 0.90),
    "citation_precision": (">=", 0.95),
    "numeric_faithfulness_shown": (">=", 1.00),
    "refusal_accuracy": (">=", 0.90),
    "false_refusal": ("<=", 0.10),
    "answer_accuracy": (">=", 0.85),
}


@dataclass(frozen=True, slots=True)
class GoldItem:
    id: str
    lang: str
    category: str
    question: str
    answerable: bool
    relevant: list[str]
    expect: list[str]


@dataclass(frozen=True, slots=True)
class Row:
    id: str
    lang: str
    category: str
    question: str
    answerable: bool
    status: str
    reason: str
    answer: str
    top5: list[str]
    recall5: float
    rr: float
    citations: list[str]
    cited_relevant: int
    numbers_checked: int
    numbers_supported: int
    auto_cited: int
    expect_found: bool
    correct: bool  # the right behaviour: answered with all figures, or declined


def load_golden(path: Path = GOLDEN) -> list[GoldItem]:
    return [GoldItem(**x) for x in json.loads(path.read_text(encoding="utf-8"))]


def _rank_metrics(ids: list[str], relevant: list[str]) -> tuple[float, float]:
    if not relevant:
        return 0.0, 0.0
    top5 = ids[:5]
    recall = len(set(top5) & set(relevant)) / len(relevant)
    rr = next((1.0 / r for r, d in enumerate(ids, 1) if d in relevant), 0.0)
    return recall, rr


def score(item: GoldItem, a: Answer) -> Row:
    ids = [h.doc.doc_id for h in a.retrieval.hits]
    recall, rr = _rank_metrics(ids, item.relevant)
    shown = a.status == "answered"
    expect_found = shown and all(e in a.text for e in item.expect)
    correct = expect_found if item.answerable else not shown
    g = a.guard
    return Row(
        item.id, item.lang, item.category, item.question, item.answerable, a.status, a.reason,
        a.text, ids[:5], recall, rr, a.citations,
        sum(c in item.relevant for c in a.citations),
        g.numbers_checked if g else 0, g.numbers_supported if g else 0,
        a.auto_cited, expect_found, correct,
    )


def _ratio(num: float, den: float) -> float:
    return num / den if den else float("nan")


def summarize(rows: list[Row]) -> dict[str, float]:
    ans = [r for r in rows if r.answerable]
    una = [r for r in rows if not r.answerable]
    shown = [r for r in rows if r.status == "answered"]
    generated = [r for r in rows if r.numbers_checked]
    return {
        "recall@5": _ratio(sum(r.recall5 for r in ans), len(ans)),
        "MRR": _ratio(sum(r.rr for r in ans), len(ans)),
        "citation_precision": _ratio(sum(r.cited_relevant for r in shown),
                                     sum(len(r.citations) for r in shown)),
        "numeric_faithfulness_generated": _ratio(sum(r.numbers_supported for r in generated),
                                                 sum(r.numbers_checked for r in generated)),
        "numeric_faithfulness_shown": _ratio(
            sum(r.numbers_supported for r in shown if r.numbers_checked),
            sum(r.numbers_checked for r in shown if r.numbers_checked)),
        "refusal_accuracy": _ratio(sum(r.status != "answered" for r in una), len(una)),
        "false_refusal": _ratio(sum(r.status != "answered" for r in ans), len(ans)),
        "answer_accuracy": _ratio(sum(r.expect_found for r in ans), len(ans)),
        "blocked_by_guard": float(sum(r.status == "blocked" for r in rows)),
        "auto_cited_claims": float(sum(r.auto_cited for r in rows)),
    }


def gate(metrics: dict[str, float]) -> list[tuple[str, float, str, float, bool]]:
    out = []
    for name, (op, thr) in RELEASE_GATE.items():
        v = metrics[name]
        ok = v >= thr if op == ">=" else v <= thr
        out.append((name, v, op, thr, ok))
    return out


# ------------------------------------------------------------------ ablations
def contamination(item: GoldItem, top5: list[Document], by_id: dict[str, Document]) -> bool:
    gold = [by_id[d] for d in item.relevant if by_id[d].doc_type in {"fee_notice", "bond_rule"}]
    if not gold:
        return False
    ok_keys = {(g.session, g.state) for g in gold}
    return any(d.doc_type in {"fee_notice", "bond_rule"} and d.doc_id not in item.relevant
               and (d.session, d.state) not in ok_keys for d in top5)


def ablations(docs: list[Document], items: list[GoldItem], neural: Embedder) -> list[dict[str, Any]]:
    by_id = {d.doc_id: d for d in docs}
    ans = [i for i in items if i.answerable]
    configs: list[tuple[str, dict[str, Any], Embedder]] = [
        ("hybrid + glossary + filters (shipped)", {}, neural),
        ("  - no Roman-script glossary", {"use_glossary": False}, neural),
        ("  - no metadata filters", {"use_filters": False}, neural),
        ("  BM25 only", {"mode": "bm25"}, neural),
        ("  dense only", {"mode": "dense"}, neural),
        ("  hashing n-grams instead of neural", {}, HashingEmbedder()),
    ]
    out = []
    for name, kw, emb in configs:
        r = HybridRetriever(docs, emb, **kw)
        stats: dict[str, list[float]] = {"all": [], "en": [], "roman": [], "rr": [], "cont": []}
        for it in ans:
            res = r.search(it.question, k=8)
            ids = [h.doc.doc_id for h in res.hits]
            rec, rr = _rank_metrics(ids, it.relevant)
            stats["all"].append(rec)
            stats["en" if it.lang == "en" else "roman"].append(rec)
            stats["rr"].append(rr)
            stats["cont"].append(float(contamination(it, [h.doc for h in res.hits[:5]], by_id)))
        out.append({"config": name} | {k: sum(v) / len(v) for k, v in stats.items()})
    return out


# -------------------------------------------------------------------- report
def _f(v: float) -> str:
    return "  n/a" if v != v else f"{v:5.3f}"


def render(rows: list[Row], metrics: dict[str, float], gen_name: str,
           abl: list[dict[str, Any]] | None, secs: float) -> str:
    ans = [r for r in rows if r.answerable]
    by_lang = {
        "English": [r for r in ans if r.lang == "en"],
        "Roman Hindi/Bengali": [r for r in ans if r.lang != "en"],
    }
    lines = [
        f"# Evaluation: {len(rows)} questions ({len(ans)} answerable, "
        f"{len(rows) - len(ans)} unanswerable; {sum(r.lang != 'en' for r in rows)} Roman Hindi/Bengali)",
        f"Generator: `{gen_name}`  -  run time {secs:.1f} s on CPU", "",
        "| Metric | Value | Gate | Result |", "|---|---|---|---|",
    ]
    gated = {g[0]: g for g in gate(metrics)}
    for k, v in metrics.items():
        if k in gated:
            _, _, op, thr, ok = gated[k]
            lines.append(f"| {k} | {_f(v)} | {op} {thr:.2f} | {'PASS' if ok else '**FAIL**'} |")
        else:
            lines.append(f"| {k} | {_f(v) if k != 'blocked_by_guard' and k != 'auto_cited_claims' else int(v)} | - | - |")
    lines += ["", "| Slice (answerable) | n | recall@5 | MRR | answer accuracy |", "|---|---|---|---|---|"]
    for name, rs in by_lang.items():
        n = len(rs)
        lines.append(f"| {name} | {n} | {_f(sum(r.recall5 for r in rs) / n)} | "
                     f"{_f(sum(r.rr for r in rs) / n)} | {_f(sum(r.expect_found for r in rs) / n)} |")
    if abl:
        lines += ["", "## Retrieval ablation (answerable questions)", "",
                  "| Configuration | recall@5 | English | Roman | MRR | contamination@5 |",
                  "|---|---|---|---|---|---|"]
        for a in abl:
            lines.append(f"| {a['config']} | {_f(a['all'])} | {_f(a['en'])} | {_f(a['roman'])} | "
                         f"{_f(a['rr'])} | {_f(a['cont'])} |")
    wrong = [r for r in rows if not r.correct]
    lines += ["", f"## Questions handled wrongly ({len(wrong)})", ""]
    for r in wrong:
        lines.append(f"- **{r.id}** [{r.lang}/{r.category}] {r.question}  \n"
                     f"  status `{r.status}` {('(' + r.reason + ')') if r.reason else ''}; "
                     f"top-5 {r.top5}  \n  answer: {r.answer}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--llm", action="store_true", help="use the local LLM generator")
    p.add_argument("--no-ablation", action="store_true")
    p.add_argument("--gate", action="store_true", help="exit 1 if the release gate fails")
    args = p.parse_args(argv)
    utf8_console()

    docs, items = load_corpus(), load_golden()
    embedder = default_embedder()
    generator = make_generator("llm" if args.llm else "template")
    answerer = Answerer(HybridRetriever(docs, embedder), generator)

    t0 = time.perf_counter()
    rows = [score(it, answerer.ask(it.question)) for it in items]
    secs = time.perf_counter() - t0
    metrics = summarize(rows)
    abl = None if args.no_ablation else ablations(docs, items, embedder)

    report = render(rows, metrics, f"{generator.name} + {embedder.name}", abl, secs)
    # Save before printing: a console encoding error must never lose a 15-minute LLM run.
    RESULTS_DIR.mkdir(exist_ok=True)
    tag = "llm" if args.llm else "template"
    (RESULTS_DIR / f"eval_report_{tag}.md").write_text(report, encoding="utf-8")
    (RESULTS_DIR / f"eval_rows_{tag}.json").write_text(
        json.dumps([asdict(r) for r in rows], indent=1, ensure_ascii=False), encoding="utf-8")
    print(report)
    print(f"\nSaved results/eval_report_{tag}.md and results/eval_rows_{tag}.json")
    return 1 if args.gate and not all(g[-1] for g in gate(metrics)) else 0


if __name__ == "__main__":
    sys.exit(main())
