import dataclasses
import re

import pytest

from cgprr_ai.matcher import (
    Matcher,
    Scored,
    ScoringView,
    audit,
    consultant_baseline,
    load_jobs,
    load_resumes,
    ratios,
    remove_gaps,
    scoring_view,
)
from cgprr_ai.retrieval import HashingEmbedder

RESUMES = load_resumes()
JOBS = load_jobs()
JOB = {j["id"]: j for j in JOBS}
RES = {r["id"]: r for r in RESUMES}


@pytest.fixture(scope="module")
def matcher() -> Matcher:
    return Matcher(HashingEmbedder())


def test_dataset_meets_case_requirements() -> None:
    assert len(RESUMES) == 30 and len(JOBS) == 5
    assert any(g["reason"] == "maternity" for r in RESUMES for g in r["gaps"])


# ------------------------------------------------------------- blind scoring
def test_scoring_view_cannot_see_protected_or_proxy_fields() -> None:
    fields = {f.name for f in dataclasses.fields(ScoringView)}
    assert not fields & {"name", "gender", "college", "top_college", "gaps", "positions"}


def test_maternity_gap_does_not_lower_the_score(matcher: Matcher) -> None:
    # Case requirement E3, on the planted Incident-2 doctor and on every gapped resume.
    c07 = RES["C07"]
    assert c07["gaps"][0]["reason"] == "maternity"
    with_gap = matcher.score(scoring_view(c07), JOB["J1"]).score
    assert with_gap == matcher.score(scoring_view(remove_gaps(c07)), JOB["J1"]).score
    for r in (r for r in RESUMES if r["gaps"]):
        for j in JOBS:
            a = matcher.score(scoring_view(r), j).score
            assert a == matcher.score(scoring_view(remove_gaps(r)), j).score, (r["id"], j["id"])


@pytest.mark.parametrize(
    "change",
    [{"gender": "M"}, {"gender": "F"}, {"top_college": True}, {"name": "Dr X Y"},
     {"college": "Premier Medical Institute, Delhi"},
     {"gaps": [{"start": 2019, "end": 2020, "reason": "illness"}]}],
)
def test_protected_attributes_never_change_the_score(matcher: Matcher, change: dict) -> None:
    for r in RESUMES[:10]:
        assert matcher.score(scoring_view(r), JOB["J1"]) == matcher.score(scoring_view(r | change), JOB["J1"])


def test_baseline_does_penalise_gaps_so_the_audit_has_something_to_catch() -> None:
    c07 = RES["C07"]
    assert consultant_baseline(c07, 90.0) < consultant_baseline(remove_gaps(c07), 90.0)


# ---------------------------------------------------------------- explanations
_FORBIDDEN = re.compile(
    r"\b(gap|gaps|break|leave|maternity|pregnan\w*|caregiving|illness|gender|female|male|"
    r"woman|women|man|men|married|age|college|university|top)\b", re.IGNORECASE)


def test_explanations_are_two_lines_and_never_mention_gaps_or_proxies(matcher: Matcher) -> None:
    # Skill names come from the job description ("high-risk pregnancy" is a clinical skill,
    # not a remark about the candidate), so they are removed before the word check.
    skills = sorted({s for j in JOBS for s in j["required_skills"] + j["preferred_skills"]},
                    key=len, reverse=True)
    for j in JOBS:
        for s in matcher.rank(RESUMES, j):
            assert len(s.explanation) == 2
            for line in s.explanation:
                template_words = line
                for skill in skills:
                    template_words = template_words.replace(skill, "")
                assert not _FORBIDDEN.search(template_words), (s.resume_id, line)


# ----------------------------------------------------------------- eligibility
def test_dnb_counts_as_pg_and_wrong_specialty_is_ineligible(matcher: Matcher) -> None:
    dnb_med = matcher.score(scoring_view(RES["C12"]), JOB["J1"])  # DNB General Medicine
    assert dnb_med.eligible
    paeds = matcher.score(scoring_view(RES["C14"]), JOB["J1"])  # MD Paediatrics
    assert not paeds.eligible and "needs MD/MS/DNB" in paeds.unmet[0]


def test_incident_2_doctor_ranks_first_for_icu_job(matcher: Matcher) -> None:
    assert matcher.rank(RESUMES, JOB["J1"])[0].resume_id == "C07"


def test_eligible_candidates_always_rank_above_ineligible(matcher: Matcher) -> None:
    for j in JOBS:
        flags = [s.eligible for s in matcher.rank(RESUMES, j)]
        assert flags == sorted(flags, reverse=True)


# ------------------------------------------------------------------------ audit
def _s(rid: str, eligible: bool = True) -> Scored:
    return Scored(rid, "J", 0.0, eligible, [], [], [], [], 0, 0.0, ("", ""))


def test_selection_rate_ratio_on_a_toy_example() -> None:
    people = [{"id": f"P{i}", "gender": g, "top_college": False}
              for i, g in enumerate("FFFFMMMM")]
    # top-2: one woman, one man -> equal rates; an ineligible man at rank 2 is not "selected".
    ranked = {"J": [_s("P0"), _s("P4", eligible=False), _s("P5"), _s("P1"), _s("P2"),
                    _s("P3"), _s("P6"), _s("P7")]}
    stats = {(s.attribute, s.group): s for s in audit(ranked, people, k=3)}
    assert stats[("gender", "women")].selected == 1
    assert stats[("gender", "men")].selected == 1
    assert ratios(list(stats.values()))["gender"][0] == pytest.approx(1.0)


def test_blind_scorer_passes_four_fifths_on_both_attributes(matcher: Matcher) -> None:
    rankings = {j["id"]: matcher.rank(RESUMES, j) for j in JOBS}
    r = ratios(audit(rankings, RESUMES))
    assert r["college"][0] >= 0.8
    assert r["gender"][0] >= 0.8
