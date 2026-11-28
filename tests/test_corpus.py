from dataclasses import replace

import pytest

from cgprr_ai.corpus import CorpusError, citable, load_corpus, validate_corpus


def test_corpus_meets_case_requirements() -> None:
    docs = load_corpus()
    assert len(docs) >= 25
    fee = [d for d in docs if d.doc_type == "fee_notice" and d.is_citable]
    assert len({d.college for d in fee}) == 6
    assert {d.session for d in fee} == {"2025-26", "2026-27"}
    assert len([d for d in docs if d.doc_type == "bond_rule"]) >= 4


def test_withdrawn_and_unofficial_documents_are_not_citable() -> None:
    ids = {d.doc_id for d in citable(load_corpus())}
    assert "FEE-BR-GKM-2026" not in ids  # withdrawn by corrigendum
    assert "UNOFF-BROKER-FWD" not in ids  # broker forward
    assert "FEE-BR-GKM-2026-C1" in ids


def test_corrigendum_must_retire_the_old_notice() -> None:
    docs = load_corpus()
    reactivated = [
        replace(d, status="active") if d.doc_id == "FEE-BR-GKM-2026" else d for d in docs
    ]
    with pytest.raises(CorpusError, match="retire it"):
        validate_corpus(reactivated)


def test_fee_notice_without_session_is_rejected() -> None:
    docs = load_corpus()
    broken = [replace(d, session=None) if d.doc_id == "FEE-HR-ARV-2026" else d for d in docs]
    with pytest.raises(CorpusError, match="session year"):
        validate_corpus(broken)
