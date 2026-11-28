from cgprr_ai.answer import Answerer
from cgprr_ai.corpus import load_corpus
from cgprr_ai.evaluate import gate, load_golden, score, summarize
from cgprr_ai.retrieval import HashingEmbedder, HybridRetriever


def test_golden_set_meets_case_requirements() -> None:
    items = load_golden()
    assert len(items) == 40
    assert sum(i.lang in {"hi", "bn"} for i in items) >= 10
    assert sum(not i.answerable for i in items) >= 8
    ids = {d.doc_id for d in load_corpus()}
    assert all(set(i.relevant) <= ids for i in items)


def test_release_gate_passes_offline() -> None:
    answerer = Answerer(HybridRetriever(load_corpus(), HashingEmbedder()))
    rows = [score(it, answerer.ask(it.question)) for it in load_golden()]
    failed = [(name, v) for name, v, _, _, ok in gate(summarize(rows)) if not ok]
    assert not failed, failed
