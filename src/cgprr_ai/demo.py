"""One command for everything:  uv run cgprr-demo

  1. unit tests (numeric guard, retrieval, answerer, matcher, evaluation gate)
  2. Counsellor Assist on a handful of questions, including both pilot incidents
  3. the 40-question evaluation with release gate and retrieval ablation (E2)
  4. Hirrx Match shortlists, fairness audit and maternity counterfactual (E3)

Exits non-zero if a test fails or the release gate fails, so it can sit in CI.
Add --llm to also evaluate the local LLM generator (downloads ~3 GB once, ~15 min on CPU).
"""

from __future__ import annotations

import subprocess
import sys
import time

from cgprr_ai import evaluate, matcher, utf8_console
from cgprr_ai.answer import Answerer
from cgprr_ai.corpus import citable, load_corpus
from cgprr_ai.retrieval import HybridRetriever

SHOWCASE = [
    ("Incident 1: other state's bond must not leak", "What is the bond at Aravali?"),
    ("Session year in Roman Hindi", "Pichle saal Ganga Kinare ki tuition fee kitni thi?"),
    ("Corrigendum beats the withdrawn notice", "Ganga Kinare tuition fee 2026-27"),
    ("Roman Bengali", "Hooghly hostel er fees koto?"),
    ("No college given: ask, never guess", "Hostel fee kitni hai?"),
    ("Not in the sources: refuse", "What is the NRI quota tuition fee at Aravali?"),
    ("Broker pitch: warn", "Can I book an Aravali seat by paying a token amount of 2 lakh?"),
]


def banner(title: str) -> None:
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}", flush=True)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    utf8_console()
    t0 = time.perf_counter()

    banner("1/4  Unit tests")
    # Subprocess, not pytest.main(): tests/conftest.py switches to the offline embedder via
    # an environment variable, which must not leak into the rest of this demo.
    tests_rc = subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-header",
                               "-p", "no:cacheprovider"], check=False).returncode

    banner("2/4  NEET.info Counsellor Assist: sample questions")
    docs = load_corpus()
    print(f"corpus: {len(docs)} documents, {len(citable(docs))} citable "
          f"(withdrawn and unofficial documents are never indexed)")
    answerer = Answerer(HybridRetriever(docs))
    for label, q in SHOWCASE:
        a = answerer.ask(q)
        tag = a.status + (f" ({a.reason})" if a.reason else "")
        print(f"\n[{label}]\nQ: {q}\n-> {tag}\nA: {a.text}")

    banner("3/4  Evaluation on 40 golden questions (E2)")
    gate_rc = evaluate.main(["--gate"] + (["--llm"] if "--llm" in argv else []))
    if "--llm" in argv:
        evaluate.main(["--gate", "--no-ablation"])  # template run as well, for comparison

    banner("4/4  Hirrx Match: ranking, fairness audit, maternity counterfactual (E3)")
    matcher.main()

    banner("Summary")
    print(f"unit tests   : {'PASS' if tests_rc == 0 else 'FAIL'}")
    print(f"release gate : {'PASS' if gate_rc == 0 else 'FAIL'}")
    print(f"reports      : results/eval_report_*.md, results/hirrx_report.md")
    print(f"total time   : {time.perf_counter() - t0:.0f} s")
    return int(tests_rc != 0 or gate_rc != 0)


if __name__ == "__main__":
    sys.exit(main())
