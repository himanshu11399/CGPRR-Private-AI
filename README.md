# CGPRR private AI platform: Part E prototype

Two CPU-only prototypes on synthetic case data. No paid API is called, and no data leaves the machine.
- **NEET.info Counsellor Assist** answers grounded Q&A with a citation on every figure.
- **Hirrx Match** ranks resumes against jobs blind and audits the ranking for fairness.

## Run everything (one command)

```bash
uv run cgprr-demo          # or: make demo
```

Needs Python ≥ 3.11 and [uv](https://docs.astral.sh/uv/). The first run installs CPU-only torch and downloads a 470 MB embedding model. The demo runs 105 unit tests, 7 sample questions, the 40-question evaluation with release gate and ablations, and the Hirrx shortlists with the fairness audit. It exits non-zero if a test or the gate fails. Reports are written to `results/`. Other commands: `uv run cgprr-ask "Aravali ka bond kitna hai?"`, `make eval-llm`, `make typecheck` (mypy strict, clean), `make calc` (rebuilds the calculations workbook and checks every formula).

**Web UI:** `uv run cgprr-web` (or `make web`), then open http://127.0.0.1:8000. It is built in React, TypeScript, Tailwind and Radix, and the built bundle is committed, so **no Node.js is needed to run it**. It serves only on localhost, and the page loads nothing from the internet: fonts are bundled, and a test enforces this. To change the UI: `make ui-dev` (hot reload) and `make ui` (rebuild). It has four tabs:
- **Counsellor Assist** shows each answer with a five-stage pipeline strip, hover previews of the cited sources, and an audit trail (on phones it opens as a bottom sheet).
- **Guard Lab** lets you type any draft answer, including Incident 1, figures in words and invented IDs, and watch the guard check every figure live.
- **Hirrx Match** shows the blind ranking against the baseline with animated rank changes, a candidate drawer (score breakdown, and what the scorer sees vs what's hidden), the fairness audit and the gap counterfactual.
- **Evaluation** shows each metric against its release-gate threshold.

Press Ctrl+K for the command palette. Deep links work for demos, e.g. `/#q=What is the bond at Aravali?` or `/#tab=hirrx`. The JSON API is documented at `/api/docs`.

## What is real, what is stubbed

| Component | Status |
|---|---|
| Corpus: 28 documents (12 fee notices across 6 colleges × 2 sessions, 1 corrected notice, 5 bond rules, 1 broker forward, 9 distractors); 30 resumes, 5 jobs | **Synthetic.** Every figure is invented. |
| BM25 (written by hand) + multilingual dense embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) + RRF fusion | **Real** |
| Hard filters for session / state / college / status, applied *before* ranking. Withdrawn and unofficial documents are never indexed. | **Real.** This is the structural fix for Incident 1. |
| Glossary for Hindi and Bengali typed in Roman script, Indian number formats (lakh/crore) | **Real, but small.** About 60 entries, written by hand. |
| **Numeric guard.** Each sentence is checked on its own: every number must appear, with a matching unit, in a document cited in that same sentence. Numbers written as words are caught. A failure blocks the whole answer. | **Real.** 43 unit tests. |
| Generator | **Default: an extractive template stub** that copies labelled figures word for word. **Optional:** a local Qwen2.5 model (≤ 8B), with citations attached after generation because small models don't cite reliably. |
| Refusal and clarification: out of scope, unknown session, unsupported quota, missing college/state, broker pitch | **Real.** Decided by rules from the retrieved structure, not from model confidence. |
| Hirrx: eligibility rules, a **blind scoring view** (no name, gender, college, gaps or dates), a two-line explanation built from the score features, a selection-rate and exposure audit | **Real.** The PG = MD/MS/DNB equivalence and the faculty norms are case placeholders, to be verified against NMC regulations. The structured resume parser is stubbed: the input is already structured JSON. |

## Results (template generator, CPU, about 1 s for 40 questions)

recall@5 **1.00** · MRR **0.97** · citation precision **1.00** · numeric faithfulness **1.00** · refusal accuracy **1.00** (8/8) · false refusals **0.00** · answer accuracy **0.97**. Release gate: **PASS**.

- **Removing the metadata filters** leaves recall unchanged but puts a wrong-session or wrong-state fee/bond notice in the top 5 for **78%** of questions. That is Incident 1, measured.
- **Hirrx:** the consultant-style baseline is flagged for college bias (selection-rate ratio 0.62). The blind scorer passes: 1.15 for college, 0.83 for women vs men. A maternity gap leaves every score unchanged, and the Incident 2 doctor (C07) ranks #1 for the ICU job.
- **Local LLM path (`make eval-llm`):** Qwen2.5-0.5B cited 0 of 5 answers itself and made up a document ID; the guard blocked all 5. Qwen2.5-1.5B with citations attached post hoc: **31% of the figures it generated were unsupported**, but **0% reached a family** (numeric faithfulness of shown answers 1.00). It answered Roman Hindi and Bengali questions in native script, and some answers were off-topic with no figure at all, which a number-only guard lets through. Two more checks now block these: `script_mismatch` and `missing_figure`. Answer accuracy is 0.56 and false refusals 0.38, so it **fails the gate**. That is why lookups use the structured path, and why a small model is not enough for B4.

**A failure I couldn't fix: Q19, "total cost of MBBS at Aravali for 5 years".** The family needs ₹86,75,000, but that figure appears in no source. The case rule (every number must appear in a cited chunk) therefore forbids it, and I didn't weaken the guard. The system shows each fee component with its citation and says it hasn't added them up. The fix would be a calculator tool whose output the guard re-derives from cited figures. That's a deliberate change to the rule, not a patch.

**Caveat:** I wrote both the golden set and the corpus, so a recall of 1.00 on 28 documents is optimistic. Real numbers need questions from counsellors over the full index (design note, C3).

## With two more weeks
1. Build a **500-question golden set from real (anonymised) family chats** with the two counsellors, and add inter-annotator agreement.
2. Add a **cross-encoder re-ranker** and **field-level number binding** (tuition vs hostel). Today the guard proves a figure is *in* the cited source, not that it's the *right field*.
3. Replace the glossary with a **transliteration model** plus a glossary learned from query logs, and measure it on a Bengali slice of at least 100 questions.
4. Add a **verified calculator** for totals (fixes Q19). Run **Model L on the real GPU** with vLLM and measure p95 latency against the Part B estimates.
5. Hirrx: a real PDF and OCR extractor, **erasure across every store** (vector index, caches, logs) under the DPDP Act, and recruiter-labelled evaluation with agreement checks.

```
src/cgprr_ai/  corpus · normalize · query · retrieval · guard · answer · evaluate · hirrx_data · matcher · demo · server (+ static/index.html)
data/          corpus.json · golden_qa.json · resumes.json · jobs.json
analysis/      CGPRR_calculations.xlsx (Parts B and F, live formulas) · build and verify scripts
tests/         105 tests      results/  evaluation and Hirrx reports
```
