"""Corpus loading and validation for NEET.info Counsellor Assist.

Every document carries the metadata needed for filtering (state, college,
session, quota) and for lifecycle control (status, supersedes). Retrieval
only ever sees documents for which `is_citable` is True: an unofficial
forward or a withdrawn notice can never be cited, which is how we stop the
"old fee PDF still in the index" failure from the October pilot.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Status = Literal["active", "superseded", "unofficial"]

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
DEFAULT_CORPUS = DATA_DIR / "corpus.json"

_VALID_STATUS: frozenset[str] = frozenset({"active", "superseded", "unofficial"})
_VALID_SESSIONS: frozenset[str] = frozenset({"2025-26", "2026-27"})


@dataclass(frozen=True, slots=True)
class Document:
    doc_id: str
    title: str
    doc_type: str
    issuer: str
    state: str | None
    college: str | None
    session: str | None
    quota: str | None
    status: Status
    supersedes: str | None
    issued_on: str
    text: str

    @property
    def is_citable(self) -> bool:
        """Only active, official documents may be retrieved and cited."""
        return self.status == "active"


class CorpusError(ValueError):
    """Raised when the corpus violates an integrity rule."""


def load_corpus(path: Path = DEFAULT_CORPUS) -> list[Document]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    docs = [Document(**item) for item in raw]
    validate_corpus(docs)
    return docs


def validate_corpus(docs: list[Document]) -> None:
    """Fail loudly on data problems instead of letting them reach a family."""
    ids = [d.doc_id for d in docs]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise CorpusError(f"Duplicate doc_id(s): {sorted(duplicates)}")

    by_id = {d.doc_id: d for d in docs}
    for d in docs:
        if d.status not in _VALID_STATUS:
            raise CorpusError(f"{d.doc_id}: unknown status {d.status!r}")
        if d.session is not None and d.session not in _VALID_SESSIONS:
            raise CorpusError(f"{d.doc_id}: unknown session {d.session!r}")
        if d.doc_type in {"fee_notice", "bond_rule"} and d.session is None:
            raise CorpusError(f"{d.doc_id}: fee/bond documents must carry a session year")
        if d.supersedes is not None:
            old = by_id.get(d.supersedes)
            if old is None:
                raise CorpusError(f"{d.doc_id}: supersedes unknown {d.supersedes!r}")
            if old.status != "superseded":
                raise CorpusError(
                    f"{d.doc_id} supersedes {old.doc_id}, but {old.doc_id} is still "
                    f"{old.status!r}; retire it so both cannot be cited"
                )
            if old.session != d.session:
                raise CorpusError(f"{d.doc_id}: a corrigendum must share its session year")


def citable(docs: list[Document]) -> list[Document]:
    return [d for d in docs if d.is_citable]
