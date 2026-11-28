"""Text normalisation shared by retrieval and the numeric guard.

Two jobs:
1. Canonicalise numbers so "INR 10,00,000", "10 lakh" and "1000000" are the
   same token. Indian digit grouping (10,00,000) is handled explicitly.
2. Map Hindi / Bengali typed in Roman script onto the English vocabulary of
   the official documents ("fees kitni hai" -> "fee"). This is a deliberately
   small, auditable glossary; see the design note (C2) for why it is the
   first line of defence and multilingual embeddings are the second.
"""

from __future__ import annotations

import re

_DIGIT_COMMA = re.compile(r"(?<=\d),(?=\d)")
_SCALED = re.compile(r"(\d+(?:\.\d+)?)\s*(lakhs?|lacs?|lakh|crores?|cr)\b", re.IGNORECASE)
_TOKEN = re.compile(r"[a-z0-9]+")

_SCALE = {"lakh": 100_000, "lac": 100_000, "crore": 10_000_000, "cr": 10_000_000}


def canonical_numbers(text: str) -> str:
    """'INR 10,00,000' -> 'INR 1000000'; '7.5 lakh' -> '750000'."""
    text = _DIGIT_COMMA.sub("", text)

    def _expand(m: re.Match[str]) -> str:
        unit = m.group(2).lower().rstrip("s")
        value = float(m.group(1)) * _SCALE[unit]
        return str(int(round(value)))

    return _SCALED.sub(_expand, text)


# Roman-script Hindi / Bengali (and common misspellings) -> document vocabulary.
GLOSSARY: dict[str, str] = {
    # money and fees
    "fees": "fee", "fis": "fee", "phees": "fee", "fij": "fee", "shulk": "fee",
    "tution": "tuition", "tuision": "tuition", "tushan": "tuition", "padhai": "tuition",
    "rupaye": "inr", "rupees": "inr", "rupee": "inr", "rs": "inr", "taka": "inr",
    "jamanat": "deposit", "jama": "deposit", "amanat": "deposit", "caution": "deposit",
    # hostel / mess
    "hostal": "hostel", "chhatrawas": "hostel", "chatrabas": "hostel", "khana": "mess",
    # bond / service
    "bondh": "bond", "bandpatra": "bond", "seva": "service", "naukri": "service",
    "chakri": "service",
    # seats
    "seats": "seat", "aasan": "seat", "sit": "seat",
    # time
    "saal": "year", "sal": "year", "baras": "year", "bochor": "year", "bochhor": "year",
    "borsho": "year", "years": "year",
    # states
    "hariyana": "haryana", "bangal": "bengal", "bongo": "bengal", "bengol": "bengal",
    "paschimbanga": "bengal", "poschimbongo": "bengal", "orissa": "odisha", "odisa": "odisha",
    "udisa": "odisha", "maharastra": "maharashtra", "tamilnadu": "tamil",
    # documents
    "kagaz": "documents", "kagaj": "documents", "dastavez": "documents", "nathi": "documents",
}

STOPWORDS: frozenset[str] = frozenset(
    # English
    "a an the of for in at to is are was be will what how much many which who when where "
    "and or on me my i we our it this that please tell do does with by from per about any "
    "can you your there have has should"
    # Hindi (Roman)
    " kya hai hain ka ki ke ko mein me main se kitna kitni kitne batao bataiye bataye hoga "
    "hogi lagega lagegi lagta wala wali aur ya bhi tha thi kaun kab kaise kahan hum mujhe "
    "humko apna ji sir madam"
    # Bengali (Roman)
    " koto ki ache achhe er te bolun bolo hobe lagbe kon kobe kothay amar amake ar o na "
    "theke diye dada didi".split()
)


def tokenize(text: str, *, use_glossary: bool = True) -> list[str]:
    """Lowercase, canonicalise numbers, split, map glossary, drop stopwords."""
    text = canonical_numbers(text.lower())
    tokens = _TOKEN.findall(text)
    if use_glossary:
        tokens = [GLOSSARY.get(t, t) for t in tokens]
    return [t for t in tokens if t not in STOPWORDS]


def normalize_query(query: str, *, use_glossary: bool = True) -> str:
    """Normalised query string fed to the dense encoder."""
    return " ".join(tokenize(query, use_glossary=use_glossary))
