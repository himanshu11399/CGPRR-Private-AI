import pytest

from cgprr_ai.answer import Answerer, Evidence, Lang, detect_language
from cgprr_ai.corpus import load_corpus
from cgprr_ai.guard import extract_numbers
from cgprr_ai.retrieval import HashingEmbedder, HybridRetriever


@pytest.fixture(scope="module")
def answerer() -> Answerer:
    return Answerer(HybridRetriever(load_corpus(), HashingEmbedder()))


@pytest.mark.parametrize(
    ("q", "lang"),
    [("What is the bond at Aravali?", "en"), ("Aravali ka bond kitna hai?", "hi"),
     ("Hooghly hostel er fees koto?", "bn")],
)
def test_detect_language(q: str, lang: Lang) -> None:
    assert detect_language(q) == lang


def test_bond_answer_uses_only_the_right_state(answerer: Answerer) -> None:
    a = answerer.ask("What is the bond at Aravali?")
    assert a.status == "answered"
    assert a.citations == ["BOND-HR-2026"]
    assert "INR 10,00,000" in a.text and "5,00,000" not in a.text


def test_session_year_selects_the_right_notice(answerer: Answerer) -> None:
    a = answerer.ask("Aravali ki tuition fees kitni thi 2025-26 mein?")
    assert a.status == "answered" and a.lang == "hi"
    assert a.citations == ["FEE-HR-ARV-2025"] and "INR 14,25,000" in a.text


def test_corrigendum_figure_is_used_not_the_withdrawn_one(answerer: Answerer) -> None:
    a = answerer.ask("Ganga Kinare tuition fee 2026-27")
    assert "INR 9,75,000" in a.text and "9,57,000" not in a.text


def test_allotment_question_is_schedule_not_seat_matrix(answerer: Answerer) -> None:
    a = answerer.ask("When is the round 1 seat allotment result?")
    assert a.status == "answered" and a.citations == ["SCHED-MCC-2026"]


def test_comparison_of_two_colleges_cites_both(answerer: Answerer) -> None:
    a = answerer.ask("Compare tuition fee of Aravali and Sahyadri")
    assert set(a.citations) == {"FEE-HR-ARV-2026", "FEE-MH-SAH-2026"}


@pytest.mark.parametrize(
    ("q", "status", "reason"),
    [
        ("What is the NEET cut-off rank for AIIMS?", "refused", "out_of_scope"),
        ("Aravali fee for 2023-24?", "refused", "unknown_session"),
        ("What is the NRI quota tuition fee at Aravali?", "refused", "unsupported_quota"),
        ("Is there a service bond in Tamil Nadu?", "refused", "not_in_sources"),
        ("Hostel fee kitni hai?", "clarify", "missing_entity:college"),
        ("Bond amount kitna hai?", "clarify", "missing_entity:state"),
    ],
)
def test_refuses_or_clarifies(answerer: Answerer, q: str, status: str, reason: str) -> None:
    a = answerer.ask(q)
    assert (a.status, a.reason) == (status, reason)
    assert extract_numbers(a.text) == []  # refusals never contain figures


class _LyingGenerator:
    """Simulates an LLM that borrows a figure, as in Incident 1."""

    name = "lying"

    def generate(self, question: str, ev: Evidence, lang: Lang) -> str:
        return f"The bond is INR 5,00,000 [{ev.docs[0].doc_id}]."


def test_guard_blocks_a_hallucinating_generator() -> None:
    a = Answerer(HybridRetriever(load_corpus(), HashingEmbedder()), _LyingGenerator())
    out = a.ask("What is the bond at Aravali?")
    assert out.status == "blocked" and "5,00,000" not in out.text


def test_broker_pitch_gets_a_warning_and_no_figures(answerer: Answerer) -> None:
    a = answerer.ask("Can I book an Aravali management seat by paying a token amount of 2 lakh?")
    assert (a.status, a.reason) == ("refused", "broker_risk")
    assert extract_numbers(a.text) == []


def test_total_cost_shows_all_components_never_one_as_the_total(answerer: Answerer) -> None:
    a = answerer.ask("What is the total cost of MBBS at Aravali for 5 years including hostel?")
    assert a.status == "answered"
    for fig in ("INR 15,40,000", "INR 1,95,000", "INR 60,000"):
        assert fig in a.text
    assert "not added these up" in a.text


class _FixedGenerator:
    """Replays real failure modes measured on Qwen2.5-1.5B (results/eval_rows_llm.json)."""

    name = "fixed"
    self_citing = False

    def __init__(self, text: str) -> None:
        self.text = text

    def generate(self, question: str, ev: Evidence, lang: Lang) -> str:
        return self.text


@pytest.mark.parametrize(
    ("question", "generated", "reason"),
    [
        # Q22: off-topic text with no figure passed the numeric guard and was shown.
        ("Haryana mein bond kitna hai?", "Bijli ke liye aapko bijli ka mulya nahi pata.", "missing_figure"),
        # Q26: answers a deposit question with only the session year.
        ("Coromandel college ki jamanat rashi kitni hai?", "Coromandel session is 2026-27.", "missing_figure"),
        # Q21: right figure, wrong script for a Roman-script question.
        ("Pichle saal Ganga Kinare ki tuition fee kitni thi?",
         "\u0917\u0902\u0917\u093e \u0915\u093f\u0928\u093e\u0930\u0947 INR 9,10,000.", "script_mismatch"),
    ],
)
def test_answers_without_a_verified_figure_or_in_wrong_script_are_blocked(
    question: str, generated: str, reason: str
) -> None:
    a = Answerer(HybridRetriever(load_corpus(), HashingEmbedder()), _FixedGenerator(generated))
    out = a.ask(question)
    assert (out.status, out.reason) == ("blocked", reason)
