"""Extract hard metadata filters (session, state, college) from a question.

These filters are applied BEFORE ranking, not as a soft boost. That is the
structural fix for Incident 1: if a family asks about a Haryana college, a
West Bengal bond notice is not in the candidate set at all, so the generator
cannot borrow its figure.
"""

from __future__ import annotations

import difflib
from collections.abc import Mapping
import re
from dataclasses import dataclass, field
from typing import Literal

from cgprr_ai.normalize import tokenize

CURRENT_SESSION = "2026-27"
PREVIOUS_SESSION = "2025-26"

SessionSource = Literal["explicit", "relative", "default"]

# alias (single token or space-joined tokens) -> (college, state)
COLLEGE_ALIASES: dict[str, tuple[str, str]] = {
    "aravali": ("Aravali Institute of Medical Sciences", "Haryana"),
    "aravalli": ("Aravali Institute of Medical Sciences", "Haryana"),
    "arawali": ("Aravali Institute of Medical Sciences", "Haryana"),
    "hooghly": ("Hooghly Valley Medical College", "West Bengal"),
    "hugli": ("Hooghly Valley Medical College", "West Bengal"),
    "hoogly": ("Hooghly Valley Medical College", "West Bengal"),
    "ganga kinare": ("Ganga Kinare Medical College", "Bihar"),
    "gangakinare": ("Ganga Kinare Medical College", "Bihar"),
    "kalinga": ("Kalinga Coast Institute of Medical Sciences", "Odisha"),
    "sahyadri": ("Sahyadri Medical College", "Maharashtra"),
    "sahyadree": ("Sahyadri Medical College", "Maharashtra"),
    "coromandel": ("Coromandel Medical College", "Tamil Nadu"),
}

STATE_ALIASES: dict[str, str] = {
    "haryana": "Haryana",
    "bengal": "West Bengal",
    "bihar": "Bihar",
    "odisha": "Odisha",
    "maharashtra": "Maharashtra",
    "tamil": "Tamil Nadu",
}

_PREVIOUS_MARKERS = (
    "last year", "previous year", "pichle year", "pichhle year", "pichla year",
    "gata year", "goto year", "gotobochor", "last session", "previous session",
)
_CURRENT_MARKERS = ("this year", "is year", "ei year", "current year", "this session")

# Restricted to 2020-2039 so that an amount such as "INR 2000" is not read as a year.
_SESSION_RANGE = re.compile(r"\b(20[23]\d)\s*[-/]\s*(\d{2}|20[23]\d)\b")
_SINGLE_YEAR = re.compile(r"\b(20[23]\d)\b")


@dataclass(frozen=True, slots=True)
class QueryFilters:
    session: str | None
    session_source: SessionSource
    states: frozenset[str] = field(default_factory=frozenset)
    colleges: frozenset[str] = field(default_factory=frozenset)
    # Query tokens consumed by the filters (e.g. "aravali"). The retriever drops
    # them from the ranking query: once a college is a hard filter, its name must
    # not also boost documents that happen to repeat it (seat matrix over bond rule).
    entity_terms: frozenset[str] = field(default_factory=frozenset)

    def describe(self) -> str:
        parts = [f"session={self.session} ({self.session_source})"]
        if self.states:
            parts.append("state=" + "|".join(sorted(self.states)))
        if self.colleges:
            parts.append("college=" + "|".join(sorted(self.colleges)))
        return ", ".join(parts)


def _session_from_year(start: int) -> str:
    return f"{start}-{str(start + 1)[-2:]}"


def parse_session(query: str) -> tuple[str, SessionSource]:
    q = query.lower()
    if m := _SESSION_RANGE.search(q):
        return _session_from_year(int(m.group(1))), "explicit"
    if m := _SINGLE_YEAR.search(q):
        # "admission in 2026" -> the session that starts in 2026
        return _session_from_year(int(m.group(1))), "explicit"
    joined = " ".join(tokenize(query, use_glossary=True))
    if any(marker in joined or marker in q for marker in _PREVIOUS_MARKERS):
        return PREVIOUS_SESSION, "relative"
    if any(marker in joined or marker in q for marker in _CURRENT_MARKERS):
        return CURRENT_SESSION, "relative"
    return CURRENT_SESSION, "default"


def _match_alias(tokens: list[str], aliases: Mapping[str, object]) -> dict[str, set[str]]:
    """Map matched alias -> the query tokens it consumed.

    Exact match on unigrams/bigrams first, then fuzzy match for typos (>= 5 chars).
    """
    grams = {t: {t} for t in tokens} | {f"{a} {b}": {a, b} for a, b in zip(tokens, tokens[1:])}
    hits = {alias: grams[alias] for alias in aliases if alias in grams}
    if hits:
        return hits
    keys = list(aliases)
    for tok in tokens:
        if len(tok) >= 5:
            for alias in difflib.get_close_matches(tok, keys, n=1, cutoff=0.85):
                hits.setdefault(alias, set()).add(tok)
    return hits


def parse_filters(query: str) -> QueryFilters:
    session, source = parse_session(query)
    tokens = tokenize(query, use_glossary=True)

    colleges: set[str] = set()
    states: set[str] = set()
    consumed: set[str] = set()
    for alias, toks in _match_alias(tokens, COLLEGE_ALIASES).items():
        college, state = COLLEGE_ALIASES[alias]
        colleges.add(college)
        states.add(state)
        consumed |= toks
    for alias, toks in _match_alias(tokens, STATE_ALIASES).items():
        states.add(STATE_ALIASES[alias])
        consumed |= toks
    # Generic words that accompany names but carry no ranking signal once filtered.
    if consumed:
        consumed |= {"west", "nadu", "college", "medical", "institute"} & set(tokens)

    return QueryFilters(session, source, frozenset(states), frozenset(colleges), frozenset(consumed))
