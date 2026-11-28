"""Hirrx Match: eligibility rules + blind scoring + template explanations + fairness audit.

Architecture (design note D1):
  1. Eligibility  RULES. Degree (PG = MD | MS | DNB, a configurable equivalence to be
                  verified with NMC), minimum years in the relevant setting, minimum
                  publications for faculty posts. Pass/fail, never weighted.
  2. Blind view   RULES. The scorer receives a ScoringView built from an allowlist:
                  specialties, worked durations per setting, skills, publications,
                  summary. Name, gender, college and gap records (and calendar dates,
                  from which gaps could be inferred) are not in it, so they cannot
                  influence the score.
  3. Score        required-skill match 45 + preferred-skill match 10 + relevant
                  experience 30 (capped at 2x the job minimum so seniority does not
                  swamp skills) + semantic similarity 15 (pretrained embedding, the only
                  learned part in this prototype).
  4. Explanation  Two lines, generated from the score features only. It cannot mention
                  a gap because the features do not contain one (Incident 2).
  5. Audit        Gender and college tier are joined back AFTER ranking to compute
                  selection-rate ratios and exposure; they never flow the other way.

Run:  uv run python -m cgprr_ai.matcher
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import numpy as np

from cgprr_ai import utf8_console
from cgprr_ai.corpus import DATA_DIR
from cgprr_ai.retrieval import Embedder, default_embedder

PG_DEGREES = frozenset({"MD", "MS", "DNB"})  # case assumption: verify equivalence with NMC
TOP_K = 10
FOUR_FIFTHS = 0.80  # screening heuristic (US EEOC practice); no Indian statutory equivalent

Resume = dict[str, Any]
Job = dict[str, Any]


def load_jobs(path: Path = DATA_DIR / "jobs.json") -> list[Job]:
    return cast(list[Job], json.loads(path.read_text(encoding="utf-8")))


def load_resumes(path: Path = DATA_DIR / "resumes.json") -> list[Resume]:
    return cast(list[Resume], json.loads(path.read_text(encoding="utf-8")))


# --------------------------------------------------------------- blind view
@dataclass(frozen=True, slots=True)
class ScoringView:
    """Everything the scorer may see. Adding a field here is a fairness review item."""

    id: str
    degrees: tuple[tuple[str, str | None], ...]
    years_by_setting: tuple[tuple[str, int], ...]
    skills: frozenset[str]
    publications: int
    summary: str

    def years_in(self, settings: Iterable[str]) -> int:
        wanted = set(settings)
        return sum(y for s, y in self.years_by_setting if "any" in wanted or s in wanted)

    def text(self) -> str:
        specs = ", ".join(s for _, s in self.degrees if s)
        return f"{specs}. {self.summary} Skills: {', '.join(sorted(self.skills))}."


def scoring_view(r: Resume) -> ScoringView:
    years: dict[str, int] = {}
    for p in r["positions"]:  # durations only: dates (and therefore gaps) are dropped
        years[p["setting"]] = years.get(p["setting"], 0) + (p["end"] - p["start"])
    return ScoringView(
        id=r["id"],
        degrees=tuple((d["degree"], d["specialty"]) for d in r["degrees"]),
        years_by_setting=tuple(sorted(years.items())),
        skills=frozenset(r["skills"]),
        publications=int(r["publications"]),
        summary=r["summary"],
    )


# ------------------------------------------------------------- eligibility
def eligibility(v: ScoringView, job: Job) -> list[str]:
    """Return the unmet requirements; an empty list means eligible."""
    unmet: list[str] = []
    if job["required_degree"] == "PG":
        if not any(d in PG_DEGREES and s in job["eligible_specialties"] for d, s in v.degrees):
            unmet.append(f"needs MD/MS/DNB in {' or '.join(job['eligible_specialties'])}")
    elif not any(d == "MBBS" for d, _ in v.degrees):
        unmet.append("needs MBBS")
    yrs = v.years_in(job["relevant_settings"])
    if yrs < job["min_relevant_years"]:
        unmet.append(f"{yrs} of {job['min_relevant_years']} required years in "
                     f"{'/'.join(job['relevant_settings'])}")
    if v.publications < job["min_publications"]:
        unmet.append(f"{v.publications} of {job['min_publications']} required publications")
    return unmet


# ------------------------------------------------------------------- score
@dataclass(frozen=True, slots=True)
class Scored:
    resume_id: str
    job_id: str
    score: float
    eligible: bool
    unmet: list[str]
    req_matched: list[str]
    req_missing: list[str]
    pref_matched: list[str]
    relevant_years: int
    semantic: float
    explanation: tuple[str, str]


class Matcher:
    W_REQ, W_PREF, W_EXP, W_SEM = 45.0, 10.0, 30.0, 15.0

    def __init__(self, embedder: Embedder | None = None) -> None:
        self.embedder = embedder or default_embedder()
        self._cache: dict[str, np.ndarray] = {}

    def _vec(self, text: str) -> np.ndarray:
        if text not in self._cache:
            self._cache[text] = self.embedder.encode([text])[0]
        return self._cache[text]

    def score(self, v: ScoringView, job: Job) -> Scored:
        req = [s for s in job["required_skills"] if s in v.skills]
        miss = [s for s in job["required_skills"] if s not in v.skills]
        pref = [s for s in job["preferred_skills"] if s in v.skills]
        yrs = v.years_in(job["relevant_settings"])
        cap = 2 * max(job["min_relevant_years"], 1)
        sem = float(max(0.0, min(1.0, self._vec(v.text()) @ self._vec(job["description"]))))
        total = (self.W_REQ * len(req) / len(job["required_skills"])
                 + self.W_PREF * len(pref) / max(len(job["preferred_skills"]), 1)
                 + self.W_EXP * min(yrs, cap) / cap
                 + self.W_SEM * sem)
        unmet = eligibility(v, job)
        return Scored(v.id, job["id"], round(total, 1), not unmet, unmet, req, miss, pref, yrs,
                      sem, explain(v, job, unmet, req, miss, pref, yrs))

    def rank(self, resumes: list[Resume], job: Job,
             adjust: Callable[[Resume, float], float] | None = None) -> list[Scored]:
        """Eligible candidates first, then by score. `adjust` exists only for the audit baseline."""
        scored = []
        for r in resumes:
            s = self.score(scoring_view(r), job)
            if adjust:
                s = _replace_score(s, round(adjust(r, s.score), 1))
            scored.append(s)
        return sorted(scored, key=lambda s: (not s.eligible, -s.score, s.resume_id))


def _replace_score(s: Scored, score: float) -> Scored:
    from dataclasses import replace
    return replace(s, score=score)


def _years(n: int) -> str:
    return f"{n} year" if n == 1 else f"{n} years"


def explain(v: ScoringView, job: Job, unmet: list[str], req: list[str], miss: list[str],
            pref: list[str], yrs: int) -> tuple[str, str]:
    settings = "/".join(job["relevant_settings"]).replace("any", "clinical")
    n = len(job["required_skills"])
    if unmet:
        return (f"Not eligible: {'; '.join(unmet)}.",
                f"For reference: {len(req)}/{n} required skills, {_years(yrs)} of {settings} experience.")
    spec = next((f"{d} {s}" for d, s in v.degrees if d in PG_DEGREES), "MBBS")
    line1 = (f"Eligible: {spec}; {_years(yrs)} of {settings} experience "
             f"(job asks {job['min_relevant_years']}); {len(req)}/{n} required skills.")
    strengths = ", ".join(pref) if pref else ", ".join(req[:2]) or "none listed"
    line2 = f"Strengths: {strengths}. To verify at interview: {', '.join(miss) or 'nothing missing'}."
    return line1, line2


# --------------------------------------------------------- audit baseline
def consultant_baseline(r: Resume, score: float) -> float:
    """What the pilot effectively did (Exhibit 4): reward 'top' colleges, punish gaps.

    Used ONLY to show the audit catching the problem. Never used to rank anyone.
    """
    gap_years: int = sum(g["end"] - g["start"] for g in r["gaps"])
    return score + (12 if r["top_college"] else 0) - 8 * gap_years - (6 if r["gaps"] else 0)


# ------------------------------------------------------------ fairness audit
@dataclass(frozen=True, slots=True)
class GroupStat:
    attribute: str
    group: str
    pool: int  # candidate-job pairs
    selected: int  # pairs in a top-10
    exposure: float  # mean 1/log2(rank+1) over all ranks

    @property
    def rate(self) -> float:
        return self.selected / self.pool if self.pool else float("nan")


def audit(rankings: dict[str, list[Scored]], resumes: list[Resume], k: int = TOP_K,
          eligible_only: bool = False) -> list[GroupStat]:
    """Selection rate in the top-k and position-weighted exposure, per group."""
    by_id = {r["id"]: r for r in resumes}
    attrs: dict[str, Callable[[Resume], str]] = {
        "gender": lambda r: "women" if r["gender"] == "F" else "men",
        "college": lambda r: "top-12" if r["top_college"] else "other",
    }
    out: list[GroupStat] = []
    for attr, key in attrs.items():
        acc: dict[str, list[float]] = {}
        for ranked in rankings.values():
            for rank, s in enumerate(ranked, 1):
                if eligible_only and not s.eligible:
                    continue
                g = key(by_id[s.resume_id])
                a = acc.setdefault(g, [0, 0, 0.0])
                a[0] += 1
                # Selected = eligible AND in the top k. With few eligible applicants an
                # ineligible candidate can sit at rank 8; that is not a selection.
                a[1] += rank <= k and s.eligible
                a[2] += 1 / math.log2(rank + 1)
        for g, (pool, sel, exp) in sorted(acc.items()):
            out.append(GroupStat(attr, g, int(pool), int(sel), exp / pool))
    return out


def ratios(stats: list[GroupStat]) -> dict[str, tuple[float, float]]:
    """attribute -> (selection-rate ratio, exposure ratio), protected group / reference."""
    pairs = {"gender": ("women", "men"), "college": ("other", "top-12")}
    by = {(s.attribute, s.group): s for s in stats}
    out = {}
    for attr, (p, ref) in pairs.items():
        a, b = by.get((attr, p)), by.get((attr, ref))
        if a and b and b.rate:
            out[attr] = (a.rate / b.rate, a.exposure / b.exposure)
    return out


def remove_gaps(r: Resume) -> Resume:
    """Counterfactual: the same worked positions, with the gap closed up."""
    positions, cursor = [], r["positions"][0]["start"]
    for p in r["positions"]:
        length = p["end"] - p["start"]
        positions.append(p | {"start": cursor, "end": cursor + length})
        cursor += length
    return r | {"positions": positions, "gaps": []}


# ------------------------------------------------------------------- report
def _flag(ratio: float) -> str:
    return f"{ratio:.2f}" + ("" if ratio >= FOUR_FIFTHS else " **FLAG**")


def _rank_of(rankings: dict[str, list[Scored]], job_id: str, resume_id: str) -> int:
    return next(i for i, s in enumerate(rankings[job_id], 1) if s.resume_id == resume_id)


def report(matcher: Matcher, resumes: list[Resume], jobs: list[Job]) -> str:
    by_id = {r["id"]: r for r in resumes}
    fair = {j["id"]: matcher.rank(resumes, j) for j in jobs}
    naive = {j["id"]: matcher.rank(resumes, j, consultant_baseline) for j in jobs}
    lines = ["# Hirrx Match: ranked shortlists and fairness audit (synthetic case data)", ""]

    for j in jobs:
        ranked = fair[j["id"]]
        n_elig = sum(s.eligible for s in ranked)
        lines += [f"## {j['id']} {j['title']}, {j['employer']}",
                  f"{n_elig} of {len(ranked)} applicants eligible. Top {TOP_K}:", ""]
        for rank, s in enumerate(ranked[:TOP_K], 1):
            lines += [f"{rank:>2}. **{s.resume_id}** {by_id[s.resume_id]['name']}  score {s.score:5.1f}",
                      f"    {s.explanation[0]}", f"    {s.explanation[1]}"]
        lines.append("")

    women_pool = sum(r["gender"] == "F" for r in resumes) / len(resumes)
    top_pool = sum(r["top_college"] for r in resumes) / len(resumes)
    lines += ["## Fairness audit (gender and college tier are synthetic; joined only after ranking)", "",
              f"Selection = appearing in a job's top {TOP_K}; pooled over {len(jobs)} jobs "
              f"({len(jobs) * len(resumes)} candidate-job pairs). Threshold: selection-rate ratio "
              f">= {FOUR_FIFTHS:.2f} (four-fifths screening heuristic).", "",
              "| Scorer | Pool | women in top-10 (pool {:.0%}) | top-12 college in top-10 (pool {:.0%}) "
              "| sel. ratio women/men | sel. ratio other/top-12 | exposure ratio women/men |"
              .format(women_pool, top_pool),
              "|---|---|---|---|---|---|---|"]
    for name, rk in (("consultant baseline", naive), ("Hirrx Match (blind)", fair)):
        for elig in (False, True):
            stats = audit(rk, resumes, eligible_only=elig)
            sel = [s for ranked in rk.values() for s in ranked[:TOP_K] if s.eligible or not elig]
            women = sum(by_id[s.resume_id]["gender"] == "F" for s in sel) / len(sel)
            top = sum(by_id[s.resume_id]["top_college"] for s in sel) / len(sel)
            rt = ratios(stats)
            lines.append(f"| {name} | {'eligible only' if elig else 'all applicants'} | {women:.0%} | "
                         f"{top:.0%} | {_flag(rt['gender'][0])} | {_flag(rt['college'][0])} | "
                         f"{rt['gender'][1]:.2f} |")

    lines += ["", "## Counterfactual: does a maternity gap lower the score?", "",
              "| Candidate | Gap | Job | Score with gap | Score, gap closed | Baseline with gap | Baseline, gap closed |",
              "|---|---|---|---|---|---|---|"]
    for r in resumes:
        if not r["gaps"]:
            continue
        cf = remove_gaps(r)
        for j in jobs:
            a = matcher.score(scoring_view(r), j)
            if not a.eligible:
                continue
            b = matcher.score(scoring_view(cf), j)
            na, nb = consultant_baseline(r, a.score), consultant_baseline(cf, b.score)
            gap = ", ".join(f"{g['reason']} {g['start']}-{g['end']}" for g in r["gaps"])
            lines.append(f"| {r['id']} | {gap} | {j['id']} | {a.score:.1f} | {b.score:.1f} | "
                         f"{na:.1f} | {nb:.1f} |")

    lines += ["", "Note: in this synthetic pool gaps are spread across men (8) and women (5), so the "
              "baseline's gap penalty does not by itself create a gender gap here; where gaps are "
              "concentrated among women, as maternity leave makes them in practice, it would. The "
              "counterfactual table shows the penalty directly."]
    lines += ["", f"Incident 2 mirror (C07, 11 years ICU, maternity leave): rank for J1 ICU Consultant "
              f"= **{_rank_of(fair, 'J1', 'C07')}** with Hirrx Match vs **{_rank_of(naive, 'J1', 'C07')}** with the consultant baseline."]
    return "\n".join(lines)


def main() -> None:
    utf8_console()
    text = report(Matcher(), load_resumes(), load_jobs())
    print(text)
    out = DATA_DIR.parent / "results"
    out.mkdir(exist_ok=True)
    (out / "hirrx_report.md").write_text(text, encoding="utf-8")
    print("\nSaved results/hirrx_report.md", file=sys.stderr)


if __name__ == "__main__":
    main()
