"""Unit tests for the numeric guard (case requirement E4)."""

import pytest

from cgprr_ai.guard import (
    BLOCKED_MESSAGE,
    attribute_citations,
    check_answer,
    enforce,
    extract_numbers,
    split_claims,
)

HR = ("Service bond for MBBS students admitted in session 2026-27 to medical colleges in "
      "Haryana. Each student shall execute a service bond of INR 10,00,000 at admission. "
      "The student must serve 5 years in a Haryana government health facility.")
WB = ("Service bond for MBBS students admitted in session 2026-27 to medical colleges in "
      "West Bengal. Each student shall execute a service bond of INR 5,00,000 at admission. "
      "The student must serve 3 years in a West Bengal government health facility.")
FEE = ("Annual tuition fee: INR 15,40,000 per year. Hostel fee including mess: INR 1,95,000 "
       "per year. Refundable caution deposit: INR 60,000. Session 2026-27.")
MESS = "Breakfast from 7:30 to 9:00, dinner from 8:00 to 9:30."
SRC = {"BOND-HR-2026": HR, "BOND-WB-2026": WB, "FEE-HR-ARV-2026": FEE, "NOTICE-HVM-MESS": MESS}


def keys(text: str) -> list[tuple[str, str]]:
    return [(m.key, m.kind) for m in extract_numbers(text)]


# ------------------------------------------------------------------ extraction
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("INR 10,00,000", [("1000000", "money")]),
        ("Rs. 10 lakh", [("1000000", "money")]),
        ("₹10 lakh", [("1000000", "money")]),
        ("1,000,000", [("1000000", "plain")]),
        ("7.5 lakh", [("750000", "money")]),
        ("1.2 crore", [("12000000", "money")]),
        ("5 years", [("5", "duration")]),
        ("15%", [("15", "percent")]),
        ("session 2026-27", [("2026-27", "session")]),
        ("at 7:30", [("7:30", "time")]),
        ("ten lakh rupees", [("1000000", "money")]),
        ("seven and a half lakh", [("750000", "money")]),
        ("das lakh", [("1000000", "money")]),
        ("paanch saal", [("5", "duration")]),
        ("a lakh", [("100000", "money")]),
        ("a one-time deposit", []),
        ("ek baar check karein", []),
        ("no numbers here", []),
    ],
)
def test_extract_numbers(text: str, expected: list[tuple[str, str]]) -> None:
    assert keys(text) == expected


def test_digits_inside_citation_ids_are_ignored() -> None:
    assert extract_numbers("See [FEE-HR-ARV-2026] and [BOND-HR-2026, BOND-WB-2026].") == []


def test_citation_after_full_stop_attaches_to_previous_claim() -> None:
    claims = split_claims("The bond is INR 10,00,000. [BOND-HR-2026] Mess opens at 7:30.")
    assert claims[0].citations == ("BOND-HR-2026",)
    assert claims[1].citations == ()


# ---------------------------------------------------------------- guard: passes
@pytest.mark.parametrize(
    "answer",
    [
        "The Haryana bond for 2026-27 is INR 10,00,000 [BOND-HR-2026].",
        "The Haryana bond is ₹10 lakh with 5 years of service [BOND-HR-2026].",
        "Bond: ten lakh rupees [BOND-HR-2026].",
        "Aravali bond 10 lakh hai aur 5 saal seva [BOND-HR-2026].",  # Roman Hindi
        "Tuition is INR 15,40,000 [FEE-HR-ARV-2026]. The bond is INR 10,00,000 [BOND-HR-2026].",
        "Breakfast starts at 7:30 [NOTICE-HVM-MESS].",
        "There is a one-time refundable caution deposit [FEE-HR-ARV-2026].",
    ],
)
def test_guard_passes_supported_answers(answer: str) -> None:
    report = check_answer(answer, SRC)
    assert report.ok, report.violations
    assert report.numbers_checked == report.numbers_supported


# --------------------------------------------------------------- guard: blocks
def test_incident_1_number_from_another_cited_document_is_blocked() -> None:
    # Both bond notices were retrieved; the claim cites Haryana but uses West Bengal's figure.
    answer = "The bond at the Haryana college is INR 5 lakh [BOND-HR-2026]. See also [BOND-WB-2026]."
    report = check_answer(answer, SRC)
    assert not report.ok
    assert report.violations[0].kind == "unsupported_number"


@pytest.mark.parametrize(
    ("answer", "kind"),
    [
        ("The bond is INR 12,00,000 [BOND-HR-2026].", "unsupported_number"),
        ("The bond is five lakh [BOND-HR-2026].", "unsupported_number"),  # number in words
        ("Bond paanch lakh hai [BOND-HR-2026].", "unsupported_number"),  # Roman Hindi words
        ("The bond is INR 5 [BOND-HR-2026].", "unsupported_number"),  # 5 years != INR 5
        ("The bond is 5% of fees [BOND-HR-2026].", "unsupported_number"),
        ("The fee for 2025-26 is INR 15,40,000 [FEE-HR-ARV-2026].", "unsupported_number"),
        ("Breakfast starts at 7:00 [NOTICE-HVM-MESS].", "unsupported_number"),
        ("The bond is INR 10,00,000.", "uncited_number"),
        ("The bond is INR 10,00,000 [BOND-OD-2026].", "unknown_citation"),
    ],
)
def test_guard_blocks(answer: str, kind: str) -> None:
    report = check_answer(answer, SRC)
    assert not report.ok
    assert kind in {v.kind for v in report.violations}


def test_enforce_replaces_text_and_blocked_message_has_no_numbers() -> None:
    out = enforce("The bond is INR 12,00,000 [BOND-HR-2026].", SRC)
    assert out.blocked and out.text == BLOCKED_MESSAGE
    assert extract_numbers(BLOCKED_MESSAGE) == []


def test_answer_without_numbers_passes() -> None:
    assert check_answer("I could not find this in the official documents.", SRC).ok


# ------------------------------------------------------- post-hoc attribution
def test_attribution_cites_the_single_supporting_document() -> None:
    text, n = attribute_citations("The Haryana bond is INR 10,00,000 for 5 years.", SRC)
    assert n == 1 and "[BOND-HR-2026]" in text
    assert check_answer(text, SRC).ok


def test_attribution_never_merges_two_documents_into_one_claim() -> None:
    # Needs HR (10 lakh) and WB (5 lakh) together: no single source supports it -> blocked.
    text, n = attribute_citations("Haryana is INR 10,00,000 and Bengal is INR 5,00,000.", SRC)
    assert n == 0
    assert not check_answer(text, SRC).ok


def test_attribution_does_not_rescue_an_invented_figure_or_id() -> None:
    text, _ = attribute_citations("The bond is INR 12,00,000.", SRC)
    assert not check_answer(text, SRC).ok
    text, _ = attribute_citations("The bond is INR 10,00,000 [ARAVALI-HR-2026].", SRC)
    assert "unknown_citation" in {v.kind for v in check_answer(text, SRC).violations}


# ------------------------------------------------------------------ annotate
def test_annotate_agrees_with_check_answer() -> None:
    from cgprr_ai.guard import annotate

    answer = "The Haryana bond is INR 10,00,000 [BOND-HR-2026]. Bengal is INR 7 lakh [BOND-WB-2026]."
    claims, checks = annotate(answer, SRC)
    assert len(claims) == 2
    assert [(c.key, c.supported, c.claim) for c in checks] == [("1000000", True, 0), ("700000", False, 1)]
    report = check_answer(answer, SRC)
    assert report.numbers_supported == sum(c.supported for c in checks)
