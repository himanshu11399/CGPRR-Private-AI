import pytest

from cgprr_ai.corpus import load_corpus
from cgprr_ai.normalize import canonical_numbers, tokenize
from cgprr_ai.query import CURRENT_SESSION, parse_filters
from cgprr_ai.retrieval import BM25, HashingEmbedder, HybridRetriever


@pytest.fixture(scope="module")
def retriever() -> HybridRetriever:
    return HybridRetriever(load_corpus(), HashingEmbedder())


def ids(retriever: HybridRetriever, q: str, k: int = 5) -> list[str]:
    return [h.doc.doc_id for h in retriever.search(q, k).hits]


# ---- normalisation
@pytest.mark.parametrize(
    ("raw", "expected"),
    [("INR 10,00,000", "INR 1000000"), ("10 lakh", "1000000"), ("7.5 lakh", "750000"),
     ("1.2 crore", "12000000"), ("INR 96,000", "INR 96000")],
)
def test_canonical_numbers(raw: str, expected: str) -> None:
    assert canonical_numbers(raw) == expected


def test_roman_hindi_maps_to_document_vocabulary() -> None:
    assert tokenize("Aravali ki fees kitni hai?") == ["aravali", "fee"]


# ---- filters
def test_session_defaults_to_current_and_reads_explicit_and_relative() -> None:
    assert parse_filters("Aravali fee").session == CURRENT_SESSION
    assert parse_filters("Aravali fee 2025-26").session == "2025-26"
    assert parse_filters("pichle saal Aravali ki fees").session == "2025-26"


def test_college_implies_state_and_tolerates_typos() -> None:
    f = parse_filters("bond at Aravalli college")
    assert f.states == {"Haryana"}
    f = parse_filters("Coromandal hostel fee")  # typo
    assert f.colleges == {"Coromandel Medical College"}


# ---- BM25
def test_bm25_prefers_document_with_rare_term() -> None:
    bm = BM25([["fee", "hostel"], ["fee", "bond"], ["fee", "mess"]])
    s = bm.scores(["bond"])
    assert s.argmax() == 1 and s[0] == 0


# ---- retrieval behaviour that the case cares about
def test_incident_1_other_state_bond_is_never_retrieved(retriever: HybridRetriever) -> None:
    got = ids(retriever, "What is the bond amount at Aravali private college in Haryana?")
    assert got[0] == "BOND-HR-2026"
    assert "BOND-WB-2026" not in got


def test_filtered_entity_name_does_not_outrank_the_asked_topic(retriever: HybridRetriever) -> None:
    # Regression: "aravali" used to lift the seat matrix above the state bond rule.
    assert ids(retriever, "What is the bond at Aravali?")[0] == "BOND-HR-2026"


def test_session_filter_separates_fee_years(retriever: HybridRetriever) -> None:
    assert ids(retriever, "Aravali tuition fee 2025-26")[0] == "FEE-HR-ARV-2025"
    assert "FEE-HR-ARV-2025" not in ids(retriever, "Aravali tuition fee 2026-27")


def test_withdrawn_and_broker_documents_never_returned(retriever: HybridRetriever) -> None:
    for q in ["Ganga Kinare tuition fee 2026-27", "Aravali management seat token amount"]:
        got = ids(retriever, q, k=10)
        assert "FEE-BR-GKM-2026" not in got
        assert "UNOFF-BROKER-FWD" not in got
    assert ids(retriever, "Ganga Kinare tuition fee 2026-27")[0] == "FEE-BR-GKM-2026-C1"


def test_unknown_session_returns_no_dated_document(retriever: HybridRetriever) -> None:
    # Session-less documents (news, notices) may pass; no fee/bond from another year may.
    hits = retriever.search("Aravali fee for 2023-24").hits
    assert all(h.doc.session is None for h in hits)
