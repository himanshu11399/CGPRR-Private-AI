"""Numeric guard: no number reaches a family unless a cited source states it.

Rules (all fail-closed; any violation blocks the whole answer):

1. Claim binding. The answer is split into sentences ("claims"). Every number in
   a claim must appear in a document cited IN THAT CLAIM. Checking against the
   union of all retrieved chunks is not enough: in Incident 1 the INR 5 lakh came
   from a different state's notice that was also in the retrieved set.
2. Unit compatibility. "5 years" in a source does not license "INR 5" or "5%".
   Money, duration, percent, time and session are kinds; a bare number in the
   answer may match any kind, a typed number must match the same kind.
3. Value, not string. "INR 10 lakh", "10,00,000", "1,000,000" and "ten lakh" are
   the same value. Spelled-out numbers (English, and Hindi/Bengali in Roman
   script when followed by lakh/crore/saal etc.) are caught, so a generator cannot
   slip a figure past the guard by writing it in words.
4. Citation hygiene. A claim containing a number must cite something, and every
   cited ID must be one of the documents actually retrieved for this question.

Blocking rather than rewriting is deliberate: deleting one sentence can change
the meaning of the rest, and the founder's own rule is that a wrong fee is worse
than no answer.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

Kind = Literal["money", "duration", "percent", "time", "session", "plain"]

# ----------------------------------------------------------------- citations
CITATION = re.compile(r"\[([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+(?:\s*[,;]\s*[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)*)\]")


def citations_in(text: str) -> list[str]:
    return [cid.strip() for group in CITATION.findall(text) for cid in re.split(r"[,;]", group)]


def strip_citations(text: str) -> str:
    return CITATION.sub(" ", text)


# ------------------------------------------------------------ number mentions
@dataclass(frozen=True, slots=True)
class Mention:
    raw: str
    key: str  # canonical value: "1000000", "7.5", "2026-27", "7:30"
    kind: Kind


_SESSION = re.compile(r"\b(20\d{2})\s*[-–]\s*(\d{2})\b")
_TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")
_NUM = re.compile(
    r"""
    (?P<cur>\b(?:inr|rs\.?|rupees?)\s*)?
    (?<![\d.,])(?P<num>\d+(?:,\d+)*(?:\.\d+)?)
    (?:\s*(?P<scale>lakhs?|lacs?|crores?|cr|thousand|hazaa?r|million|k)\b)?
    (?:\s*(?P<unit>%|per\s?cent\b|percent\b|years?\b|yrs?\b|months?\b|days?\b|saal\b|sal\b
        |bochh?or\b|borsho\b|rupees?\b|rupaye\b|taka\b|inr\b))?
    """,
    re.IGNORECASE | re.VERBOSE,
)

_SCALE = {
    "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000,
    "crore": 10_000_000, "crores": 10_000_000, "cr": 10_000_000,
    "thousand": 1_000, "hazar": 1_000, "hazaar": 1_000, "k": 1_000, "million": 1_000_000,
    "hundred": 100, "sau": 100,
}
_DURATION_UNITS = {"year", "years", "yr", "yrs", "month", "months", "day", "days",
                   "saal", "sal", "bochor", "bochhor", "borsho"}
_MONEY_UNITS = {"rupee", "rupees", "rupaye", "taka", "inr"}
_MONEY_SCALES = {"lakh", "lakhs", "lac", "lacs", "crore", "crores", "cr"}

_EN_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}
# Roman-script Hindi / Bengali. Ambiguous words ("do" = two/do, "noy" = nine/not)
# are left out; these only count when followed by a scale or unit word.
_IN_WORDS = {
    "ek": 1, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6,
    "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "dus": 10, "bees": 20,
    "pachaas": 50, "dui": 2, "tin": 3, "chhoy": 6, "aat": 8, "dosh": 10,
}


def _fmt(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _kind(cur: str | None, scale: str | None, unit: str | None) -> Kind:
    u = (unit or "").lower().replace(" ", "")  # "per cent" -> "percent"
    if u in {"%", "percent"}:
        return "percent"
    if u in _DURATION_UNITS:
        return "duration"
    if cur or u in _MONEY_UNITS or (scale or "").lower() in _MONEY_SCALES:
        return "money"
    return "plain"


def _blank(text: str, m: re.Match[str]) -> str:
    return text[: m.start()] + " " * (m.end() - m.start()) + text[m.end() :]


def _word_mentions(text: str) -> list[Mention]:
    tokens = re.findall(r"[a-z]+|%", text.lower())
    out: list[Mention] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        a_scale = tok == "a" and i + 1 < len(tokens) and tokens[i + 1] in _SCALE
        if tok not in _EN_WORDS and tok not in _IN_WORDS and not a_scale:
            i += 1
            continue
        start, total, current = i, Decimal(0), Decimal(0)
        has_scale, indic = False, False
        if a_scale:
            current, i = Decimal(1), i + 1
        while i < len(tokens):
            w = tokens[i]
            if w in _EN_WORDS or w in _IN_WORDS:
                indic |= w in _IN_WORDS
                current += Decimal((_EN_WORDS | _IN_WORDS)[w])
            elif w == "half":
                current += Decimal("0.5")
            elif w in ("and", "a") and i + 1 < len(tokens) and (
                tokens[i + 1] in ("a", "half") or tokens[i + 1] in _EN_WORDS
            ):
                pass
            elif w in ("hundred", "sau"):
                current *= 100
                has_scale = True
            elif w in _SCALE:
                total += current * _SCALE[w]
                current = Decimal(0)
                has_scale = True
            else:
                break
            i += 1
        value = total + current
        unit = tokens[i] if i < len(tokens) and (
            tokens[i] in _DURATION_UNITS | _MONEY_UNITS | {"%", "percent"}
        ) else None
        if unit:
            i += 1
        raw = " ".join(tokens[start:i])
        # "one-time deposit", "ek baar": a lone one/ek, or an Indic word without a
        # scale/unit, is too ambiguous to treat as a figure.
        if (indic or value == 1) and not (has_scale or unit):
            continue
        scale_word = next((t for t in tokens[start:i] if t in _SCALE and _SCALE[t] >= 100_000), None)
        out.append(Mention(raw, _fmt(value), _kind(None, scale_word, unit)))
    return out


def extract_numbers(text: str) -> list[Mention]:
    """Every numeric claim in `text`, with a canonical value and a kind."""
    text = strip_citations(text).replace("₹", " INR ")
    out: list[Mention] = []
    for m in list(_SESSION.finditer(text)):
        out.append(Mention(m.group(0), f"{m.group(1)}-{m.group(2)}", "session"))
        text = _blank(text, m)
    for m in list(_TIME.finditer(text)):
        out.append(Mention(m.group(0), f"{int(m.group(1))}:{m.group(2)}", "time"))
        text = _blank(text, m)
    for m in _NUM.finditer(text):
        scale = (m.group("scale") or "").lower()
        value = Decimal(m.group("num").replace(",", "")) * _SCALE.get(scale, 1)
        out.append(Mention(m.group(0).strip(), _fmt(value),
                           _kind(m.group("cur"), scale or None, m.group("unit"))))
    out.extend(_word_mentions(text))
    return out


def _compatible(answer: Mention, source: Mention) -> bool:
    if answer.key != source.key:
        return False
    if answer.kind in ("session", "time") or source.kind in ("session", "time"):
        return answer.kind == source.kind
    return answer.kind == "plain" or source.kind == "plain" or answer.kind == source.kind


# ---------------------------------------------------------------- the guard
@dataclass(frozen=True, slots=True)
class Claim:
    text: str
    citations: tuple[str, ...]


ViolationKind = Literal["unsupported_number", "uncited_number", "unknown_citation"]


@dataclass(frozen=True, slots=True)
class Violation:
    kind: ViolationKind
    claim: str
    detail: str


@dataclass(frozen=True, slots=True)
class GuardReport:
    numbers_checked: int
    numbers_supported: int
    violations: list[Violation] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations


_LEADING_CITATIONS = re.compile(rf"^(?:\s*{CITATION.pattern}[\s.;,]*)+")


def split_claims(answer: str) -> list[Claim]:
    """Sentence split. Citations that open a fragment ("... 10,00,000. [BOND-HR-2026] Mess
    ...") belong to the previous sentence, the usual convention for trailing citations."""
    text = re.sub(r"\bRs\.", "Rs", answer)
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", text) if p.strip()]
    claims: list[Claim] = []
    for p in parts:
        lead = _LEADING_CITATIONS.match(p)
        if claims and lead:
            prev = claims.pop()
            claims.append(Claim(prev.text + " " + lead.group(0).strip(),
                                prev.citations + tuple(citations_in(lead.group(0)))))
            p = p[lead.end():].strip()
            if not p:
                continue
        claims.append(Claim(p, tuple(citations_in(p))))
    return claims


@dataclass(frozen=True, slots=True)
class MentionCheck:
    """One figure in an answer and whether a document cited in its own claim supports it."""

    raw: str
    key: str
    kind: Kind
    supported: bool
    claim: int  # index into split_claims(answer)


def annotate(answer: str, sources: Mapping[str, str]) -> tuple[list[Claim], list[MentionCheck]]:
    """Per-figure verdicts, using exactly the rules of check_answer (for UIs and debugging)."""
    source_mentions = {doc_id: extract_numbers(txt) for doc_id, txt in sources.items()}
    claims = split_claims(answer)
    checks: list[MentionCheck] = []
    for i, claim in enumerate(claims):
        pool = [s for c in claim.citations if c in sources for s in source_mentions[c]]
        for m in extract_numbers(claim.text):
            checks.append(MentionCheck(m.raw, m.key, m.kind, any(_compatible(m, s) for s in pool), i))
    return claims, checks


def check_answer(answer: str, sources: Mapping[str, str]) -> GuardReport:
    """`sources` maps each retrieved doc_id to the exact chunk text shown to the generator."""
    source_mentions = {doc_id: extract_numbers(txt) for doc_id, txt in sources.items()}
    violations: list[Violation] = []
    checked = supported = 0
    for claim in split_claims(answer):
        unknown = [c for c in claim.citations if c not in sources]
        for c in unknown:
            violations.append(Violation("unknown_citation", claim.text, f"{c} was not retrieved"))
        mentions = extract_numbers(claim.text)
        if not mentions:
            continue
        cited = [c for c in claim.citations if c in sources]
        if not claim.citations:
            violations.append(Violation("uncited_number", claim.text,
                                        ", ".join(m.raw for m in mentions)))
        pool = [s for c in cited for s in source_mentions[c]]
        for m in mentions:
            checked += 1
            if any(_compatible(m, s) for s in pool):
                supported += 1
            elif claim.citations:
                violations.append(Violation(
                    "unsupported_number", claim.text,
                    f"{m.raw!r} ({m.kind}, value {m.key}) not in {', '.join(claim.citations)}"))
    return GuardReport(checked, supported, violations)


def attribute_citations(answer: str, sources: Mapping[str, str]) -> tuple[str, int]:
    """Post-hoc attribution for generators that do not cite reliably (small LLMs).

    For each claim that contains numbers but no citation, attach the source
    document(s) that on their own support EVERY number in that claim. A claim
    whose numbers need two different documents stays uncited and is blocked by
    the guard, so the claim-binding rule (Incident 1) is not weakened. Claims the
    model cited itself are left untouched, including invented IDs, which the
    guard then blocks.

    Returns the rewritten answer and the number of claims that were attributed.
    """
    source_mentions = {doc_id: extract_numbers(txt) for doc_id, txt in sources.items()}
    out: list[str] = []
    attributed = 0
    for claim in split_claims(answer):
        mentions = extract_numbers(claim.text)
        if claim.citations or not mentions:
            out.append(claim.text)
            continue
        supporting = [doc_id for doc_id, src in source_mentions.items()
                      if all(any(_compatible(m, s) for s in src) for m in mentions)]
        if not supporting:
            out.append(claim.text)
            continue
        body = claim.text.rstrip()
        end = body[-1] if body[-1] in ".!?" else ""
        body = body[:-1] if end else body
        out.append(f"{body} [{', '.join(supporting)}]{end or '.'}")
        attributed += 1
    return " ".join(out), attributed


BLOCKED_MESSAGE = (
    "I could not verify every figure in this answer against the official documents, "
    "so I am not showing it. Please check the source notices listed below or speak to "
    "a NEET.info counsellor."
)


@dataclass(frozen=True, slots=True)
class GuardedAnswer:
    text: str
    blocked: bool
    report: GuardReport


def enforce(answer: str, sources: Mapping[str, str]) -> GuardedAnswer:
    report = check_answer(answer, sources)
    return GuardedAnswer(answer if report.ok else BLOCKED_MESSAGE, not report.ok, report)
