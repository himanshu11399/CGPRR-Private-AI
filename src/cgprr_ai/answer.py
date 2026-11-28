"""Grounded answering: retrieve -> select evidence -> generate -> numeric guard.

Refusal is decided BEFORE generation wherever possible, from structure rather
than model confidence:
  * out_of_scope      no supported intent (e.g. cut-off ranks: not in the corpus)
  * unknown_session   the family named a session we hold no documents for
  * missing_entity    a fee needs a college, a bond needs a state -> ask, never guess
  * unsupported_quota fee notices are management-quota; an NRI fee is not stated
  * not_in_sources    retrieval found nothing of the right type for that entity
After generation the numeric guard can still block the answer.

The generator sees only the selected evidence documents, not the whole top-k,
so a figure from a neighbouring state's notice is not even in its context.

Run:  uv run python -m cgprr_ai.answer "Aravali ka bond kitna hai?" [--llm]
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, cast

from cgprr_ai import utf8_console
from cgprr_ai.corpus import Document, load_corpus
from cgprr_ai.guard import (
    BLOCKED_MESSAGE,
    GuardReport,
    attribute_citations,
    citations_in,
    enforce,
    extract_numbers,
)
from cgprr_ai.normalize import tokenize
from cgprr_ai.query import QueryFilters
from cgprr_ai.retrieval import HybridRetriever, RetrievalResult

Lang = Literal["en", "hi", "bn"]
Status = Literal["answered", "refused", "clarify", "blocked"]

# ----------------------------------------------------------------- language
_HI_MARKERS = {"kya", "hai", "hain", "kitna", "kitni", "kitne", "ka", "ke", "mein", "batao",
               "bataiye", "hoga", "lagega", "lagegi", "saal", "kab", "kaise", "chahiye", "konsa"}
_BN_MARKERS = {"koto", "ache", "achhe", "er", "bolun", "bolo", "hobe", "lagbe", "bochor",
               "kobe", "kon", "taka", "jonno", "kothay", "korte", "dite"}


def detect_language(question: str) -> Lang:
    words = re.findall(r"[a-z]+", question.lower())
    hi = sum(w in _HI_MARKERS for w in words)
    bn = sum(w in _BN_MARKERS for w in words)
    if max(hi, bn) == 0:
        return "en"
    return "hi" if hi >= bn else "bn"


# ------------------------------------------------------------------- intents
Intent = Literal["bond", "refund", "caution_deposit", "tuition", "hostel_fee", "fee_all",
                 "seats", "schedule", "checklist", "campus_notice"]

_COST = {"fee", "inr", "cost", "charge", "charges", "kharcha", "kharch", "khorcha", "price"}
_SCHEDULE = {"registration", "choice", "allotment", "result", "reporting", "report", "round",
             "schedule", "date", "dates", "deadline"}
_CHECKLIST = {"documents", "document", "certificate", "certificates", "checklist", "carry"}
_CAMPUS = {"mess", "breakfast", "lunch", "dinner", "library", "reading", "timing", "timings"}

INTENT_DOC_TYPES: dict[Intent, set[str]] = {
    "bond": {"bond_rule"}, "refund": {"rule"}, "caution_deposit": {"fee_notice"},
    "tuition": {"fee_notice"}, "hostel_fee": {"fee_notice"}, "fee_all": {"fee_notice"},
    "seats": {"seat_matrix"}, "schedule": {"schedule"}, "checklist": {"checklist"},
    "campus_notice": {"notice"},
}
_COLLEGE_INTENTS: set[Intent] = {"caution_deposit", "tuition", "hostel_fee", "fee_all", "seats"}
# Lookup intents: a shown answer must carry at least one source-verified figure.
_FIGURE_INTENTS: set[Intent] = _COLLEGE_INTENTS | {"bond", "schedule", "refund"}
# Questions arrive in Roman script; an answer in Devanagari or Bengali script is off-spec,
# and number words in those scripts would bypass the numeric guard's word detector.
_NATIVE_SCRIPT = re.compile(r"[ऀ-ॿঀ-৿]")


def detect_intent(question: str, filters: QueryFilters) -> Intent | None:
    t = set(tokenize(question))
    if "bond" in t:
        return "bond"
    if t & {"refund", "security", "forfeit", "forfeited", "resign"}:
        return "refund"
    if "deposit" in t:
        return "caution_deposit" if filters.colleges else "refund"
    if "tuition" in t:
        return "tuition"
    if "hostel" in t and t & _COST:
        return "hostel_fee"
    if t & _COST:
        return "fee_all"
    # Most specific first: "documents to carry at reporting" is a checklist question,
    # and "round 1 seat allotment result" is a date question, not a seat-matrix one.
    if t & _CHECKLIST:
        return "checklist"
    if t & _SCHEDULE:
        return "schedule"
    if t & {"seat", "intake", "matrix"}:
        return "seats"
    if t & _CAMPUS:
        return "campus_notice"
    return None


_BROKER = re.compile(
    r"\b(token|booking|book a seat|book an?\b.*\bseat|guarantee[d]?|pakka|confirm(ed)? seat|"
    r"donation|capitation|direct admission|seat\s+book)\b", re.IGNORECASE)
_TOTAL = re.compile(r"\b(total|overall|poora|pura|kul|milake|sob\s*milie|motamuti)\b", re.IGNORECASE)


def is_broker_risk(question: str) -> bool:
    """Questions shaped by a broker's pitch get a fixed warning, never a quoted figure."""
    return bool(_BROKER.search(question))


def asks_for_total(question: str) -> bool:
    return bool(_TOTAL.search(question))


def detect_quota(question: str) -> str | None:
    q = question.lower()
    if "nri" in q:
        return "nri"
    if re.search(r"\b(state|govt|government|sarkari)\s+quota\b", q):
        return "state"
    if re.search(r"\b(all\s*india|aiq)\b", q):
        return "all_india"
    if "management" in q:
        return "management"
    return None


# ------------------------------------------------------------------ messages
REFUSAL = {
    "en": "I could not find this in the official documents I have, so I will not guess. "
          "Please speak to a NEET.info counsellor.",
    "hi": "Yeh jaankari mere paas maujood official documents mein nahi mili, isliye main "
          "andaaza nahi lagaunga. Kripya NEET.info counsellor se baat karein.",
    "bn": "Ei tothyo amar kache thaka official document-e pai ni, tai ami anuman korbo na. "
          "Doya kore NEET.info counsellor-er sathe kotha bolun.",
}
CLARIFY = {
    "college": {
        "en": "Which college are you asking about? Please mention the college name, and the "
              "session year if it is not the latest one.",
        "hi": "Aap kis college ke baare mein pooch rahe hain? Kripya college ka naam bataiye, "
              "aur session year bhi agar latest nahi hai.",
        "bn": "Apni kon college-er kotha jante chaichhen? College-er naam bolun, ar session "
              "year-o bolun jodi seta latest na hoy.",
    },
    "state": {
        "en": "Which state's bond rule are you asking about? Please mention the state or the college.",
        "hi": "Aap kis state ke bond niyam ke baare mein pooch rahe hain? State ya college ka naam bataiye.",
        "bn": "Apni kon rajyer bond niyom jante chaichhen? Rajya ba college-er naam bolun.",
    },
}
BROKER_WARNING = {
    "en": "I could not find any official notice that allows a seat to be booked by paying a "
          "token amount or through an agent. Please do not pay anyone outside the official "
          "counselling process, and speak to a NEET.info counsellor before making any payment.",
    "hi": "Mujhe aisa koi official notice nahi mila jisme token amount dekar ya agent ke zariye "
          "seat book karne ki baat ho. Official counselling ke bahar kisi ko paise na dein, aur "
          "koi bhi payment karne se pehle NEET.info counsellor se baat karein.",
    "bn": "Token amount diye ba agent-er madhyome seat book korar kono official notice ami pai "
          "ni. Official counselling-er baire karo ke taka deben na, ar kono payment korar age "
          "NEET.info counsellor-er sathe kotha bolun.",
}
# The guard only lets through numbers that appear verbatim in a source, so a
# computed total can never be shown. We show the components and say so.
TOTAL_NOTE = {
    "en": "I can only quote figures exactly as they appear in official notices, so I have not "
          "added these up; the total depends on the number of years and any fee revisions.",
    "hi": "Main sirf official notice mein likhe aankde hi bata sakta hoon, isliye maine inhe "
          "jod kar total nahi bataya; total saalon ki sankhya aur fee mein badlav par nirbhar hai.",
    "bn": "Ami shudhu official notice-e lekha shonkhyai bolte pari, tai jog kore total bolini; "
          "total bochorer sonkhya ar fee poriborton-er opor nirbhor kore.",
}
MISSING_NOTE = {
    "en": "I could not find an official notice for",
    "hi": "Iske liye official notice nahi mila",
    "bn": "Er jonno official notice pai ni",
}
DEFAULT_SESSION_NOTE = {
    "en": "This is for the latest session in our records; tell me if you meant a different year.",
    "hi": "Yeh hamare records ke latest session ke liye hai; agar aapko koi aur saal chahiye to bataiye.",
    "bn": "Eta amader record-er latest session-er jonno; onno bochor hole janan.",
}


# ---------------------------------------------------------------- evidence
@dataclass(frozen=True, slots=True)
class Evidence:
    intent: Intent
    docs: list[Document]
    missing: list[str]  # entities (college/state) for which no document was found


def select_evidence(intent: Intent, question: str, res: RetrievalResult) -> Evidence | str:
    """Return the documents allowed into the generator, or a refusal reason."""
    types = INTENT_DOC_TYPES[intent]
    quota = detect_quota(question)
    usable = [h.doc for h in res.hits
              if h.doc.doc_type in types and (quota is None or h.doc.quota in (None, quota))]

    if intent in _COLLEGE_INTENTS:
        if not res.filters.colleges:
            return "missing_entity:college"
        docs, missing = [], []
        for college in sorted(res.filters.colleges):
            match = next((d for d in usable if d.college == college), None)
            (docs.append(match) if match else missing.append(college))
    elif intent == "bond":
        if not res.filters.states:
            return "missing_entity:state"
        docs, missing = [], []
        for state in sorted(res.filters.states):
            match = next((d for d in usable if d.state == state), None)
            (docs.append(match) if match else missing.append(state))
    else:
        docs, missing = usable[:1], []

    if not docs:
        has_other_quota = quota and any(h.doc.doc_type in types for h in res.hits)
        return "unsupported_quota" if has_other_quota else "not_in_sources"
    return Evidence(intent, docs, missing)


# --------------------------------------------------------------- generators
class Generator(Protocol):
    name: str
    # False -> the answerer attaches citations post hoc (guard.attribute_citations).
    self_citing: bool

    def generate(self, question: str, ev: Evidence, lang: Lang) -> str: ...


_FIELDS: dict[str, re.Pattern[str]] = {
    "tuition": re.compile(r"Annual tuition fee: (INR [\d,]+)"),
    "hostel": re.compile(r"Hostel fee including mess: (INR [\d,]+)"),
    "caution": re.compile(r"caution deposit[^:]*: (INR [\d,]+)"),
    "bond_amount": re.compile(r"service bond of (INR [\d,]+)"),
    "bond_years": re.compile(r"serve (\d+) years"),
}
_FIELD_LABEL = {
    "tuition": {"en": "the annual tuition fee", "hi": "saalana tuition fee", "bn": "bacchhorik tuition fee"},
    "hostel": {"en": "the hostel fee including mess", "hi": "hostel fee (mess sahit)", "bn": "hostel fee (mess soho)"},
    "caution": {"en": "the refundable caution deposit", "hi": "refundable caution deposit", "bn": "ferotjoggo caution deposit"},
}
_INTENT_FIELDS: dict[Intent, list[str]] = {
    "tuition": ["tuition"], "hostel_fee": ["hostel"], "caution_deposit": ["caution"],
    "fee_all": ["tuition", "hostel", "caution"],
}


def _field(doc: Document, name: str) -> str | None:
    m = _FIELDS[name].search(doc.text)
    return m.group(1) if m else None


def _best_sentences(doc: Document, question: str, n: int = 2) -> list[str]:
    q = set(tokenize(question))
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", doc.text) if s.strip()]
    scored = sorted(((len(q & set(tokenize(s))), i, s) for i, s in enumerate(sents)), reverse=True)
    return [s for score, _, s in sorted(scored[:n], key=lambda x: x[1]) if score > 0]


def _cite(sentence: str, doc_id: str) -> str:
    return f"{sentence.rstrip(' .')} [{doc_id}]."


class TemplateGenerator:
    """Deterministic extractive stub: copies labelled figures verbatim and cites them.

    It cannot hallucinate a figure, which makes it the baseline the guard and the
    evaluation are measured against; the LLM generator is the optional upgrade.
    """

    name = "template-extractive-stub"
    self_citing = True

    def generate(self, question: str, ev: Evidence, lang: Lang) -> str:
        out: list[str] = []
        for doc in ev.docs:
            if ev.intent in _INTENT_FIELDS:
                first = True
                for f in _INTENT_FIELDS[ev.intent]:
                    if (value := _field(doc, f)) is None:
                        continue
                    label = _FIELD_LABEL[f][lang]
                    if first:  # full context once per college, short form after
                        out.append({
                            "en": f"At {doc.college}, {label} for session {doc.session} "
                                  f"(management quota) is {value} [{doc.doc_id}].",
                            "hi": f"{doc.college} mein session {doc.session} (management quota) "
                                  f"ki {label} {value} hai [{doc.doc_id}].",
                            "bn": f"{doc.college}-e session {doc.session} (management quota)-r "
                                  f"{label} {value} [{doc.doc_id}].",
                        }[lang])
                        first = False
                    else:
                        out.append({
                            "en": f"{label[0].upper()}{label[1:]} is {value} [{doc.doc_id}].",
                            "hi": f"{label[0].upper()}{label[1:]} {value} hai [{doc.doc_id}].",
                            "bn": f"{label[0].upper()}{label[1:]} {value} [{doc.doc_id}].",
                        }[lang])
            elif ev.intent == "bond" and (amount := _field(doc, "bond_amount")):
                years = _field(doc, "bond_years")
                out.append({
                    "en": f"For MBBS students admitted in session {doc.session} in {doc.state}, "
                          f"the service bond is {amount} and requires {years} years of service "
                          f"in a government health facility [{doc.doc_id}].",
                    "hi": f"{doc.state} mein session {doc.session} ke MBBS students ke liye service "
                          f"bond {amount} hai, aur {years} saal government health facility mein "
                          f"seva karni hogi [{doc.doc_id}].",
                    "bn": f"{doc.state}-e session {doc.session}-er MBBS chhatroder jonno service "
                          f"bond {amount}, ebong {years} bochor sorkari hospital-e kaj korte "
                          f"hobe [{doc.doc_id}].",
                }[lang])
            else:
                sents = _best_sentences(doc, question)
                if sents:
                    lead = {"en": f"According to the {doc.issuer}:",
                            "hi": f"{doc.issuer} ke anusaar:",
                            "bn": f"{doc.issuer} anujayi:"}[lang]
                    out.append(lead + " " + " ".join(_cite(s, doc.doc_id) for s in sents))
        return " ".join(out) if out else NOT_IN_SOURCES


NOT_IN_SOURCES = "NOT_IN_SOURCES"
_LANG_NAME = {"en": "English", "hi": "Hindi written in Roman (Latin) script",
              "bn": "Bengali written in Roman (Latin) script"}


class LocalLLMGenerator:
    """Optional open-weight model (<= 8B) run locally with transformers. No data leaves the machine.

    Small models do not follow the citation format reliably (measured: Qwen2.5-0.5B
    cited 0 of 5 answers and invented one document ID), so citations are attached
    post hoc; see guard.attribute_citations for why that keeps claim binding.
    """

    self_citing = False

    def __init__(self, model_name: str | None = None) -> None:
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.name = model_name or os.environ.get("CGPRR_LLM", "Qwen/Qwen2.5-1.5B-Instruct")
        # transformers is loosely typed; keep Any at this boundary rather than ignore errors.
        self.tok: Any = cast(Any, AutoTokenizer.from_pretrained(self.name))
        self.model: Any = cast(Any, AutoModelForCausalLM.from_pretrained(self.name))
        self.model.eval()

    def generate(self, question: str, ev: Evidence, lang: Lang) -> str:
        context = "\n\n".join(f"[{d.doc_id}] {d.title}. {d.text}" for d in ev.docs)
        system = (
            "You answer questions from Indian families about MBBS admission using ONLY the "
            "documents provided. Rules: (1) Every sentence that contains a number must end "
            "with the ID of the document it came from in square brackets, for example "
            f"[{ev.docs[0].doc_id}]. (2) Copy every number exactly as written in the document. "
            f"(3) If the documents do not answer the question, reply exactly {NOT_IN_SOURCES}. "
            f"(4) Reply in {_LANG_NAME[lang]}, in at most three sentences."
        )
        messages = [{"role": "system", "content": system},
                    {"role": "user", "content": f"Documents:\n{context}\n\nQuestion: {question}"}]
        inputs: Any = self.tok.apply_chat_template(messages, add_generation_prompt=True,
                                              return_tensors="pt", return_dict=True)
        out = self.model.generate(**inputs, max_new_tokens=160, do_sample=False)
        return str(self.tok.decode(out[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True)).strip()


# ------------------------------------------------------------------ answerer
@dataclass(frozen=True, slots=True)
class Answer:
    question: str
    text: str
    status: Status
    reason: str  # why refused / clarified / blocked; "" when answered
    lang: Lang
    intent: Intent | None
    citations: list[str]
    retrieval: RetrievalResult
    raw_generation: str = ""
    guard: GuardReport | None = None
    evidence_ids: list[str] = field(default_factory=list)
    auto_cited: int = 0  # claims whose citation was attached post hoc, not by the model


class Answerer:
    def __init__(self, retriever: HybridRetriever, generator: Generator | None = None,
                 known_sessions: set[str] | None = None) -> None:
        self.retriever = retriever
        self.generator = generator or TemplateGenerator()
        self.known_sessions = known_sessions or {d.session for d in retriever.docs if d.session}

    def ask(self, question: str) -> Answer:
        lang = detect_language(question)
        res = self.retriever.search(question, k=8)
        f = res.filters

        def stop(status: Status, reason: str, intent: Intent | None = None) -> Answer:
            if status == "clarify":
                text = CLARIFY[reason.split(":")[1]][lang]
            elif reason == "broker_risk":
                text = BROKER_WARNING[lang]
            else:
                text = REFUSAL[lang]
            return Answer(question, text, status, reason, lang, intent, [], res)

        if is_broker_risk(question):
            return stop("refused", "broker_risk")
        if f.session_source == "explicit" and f.session not in self.known_sessions:
            return stop("refused", "unknown_session")
        intent = detect_intent(question, f)
        if intent is None:
            return stop("refused", "out_of_scope")
        wants_total = asks_for_total(question) and intent in _INTENT_FIELDS
        if wants_total:
            intent = "fee_all"  # show every component, never a single one as "the total"
        ev = select_evidence(intent, question, res)
        if isinstance(ev, str):
            return stop("clarify" if ev.startswith("missing_entity") else "refused", ev, intent)

        raw = self.generator.generate(question, ev, lang)
        if NOT_IN_SOURCES in raw:
            return stop("refused", "generator_declined", intent)

        sources = {d.doc_id: f"{d.title}. {d.text}" for d in ev.docs}
        generated, auto_cited = raw, 0
        if not getattr(self.generator, "self_citing", True):
            generated, auto_cited = attribute_citations(raw, sources)
        guarded = enforce(generated, sources)
        evidence_ids = [d.doc_id for d in ev.docs]
        # The numeric guard only sees numbers. Measured on Qwen2.5-1.5B: answers with NO
        # figure (off-topic text) and answers in native script passed it. Two more gates:
        block_reason = ""
        if guarded.blocked:
            block_reason = "numeric_guard"
        elif _NATIVE_SCRIPT.search(generated):
            block_reason = "script_mismatch"
        elif intent in _FIGURE_INTENTS and not any(
            m.kind != "session" for m in extract_numbers(generated)
        ):
            # The guard already proved every figure is supported; a lookup answer must
            # contain one that is not just the session year ("session is 2026-27").
            block_reason = "missing_figure"
        if block_reason:
            return Answer(question, BLOCKED_MESSAGE, "blocked", block_reason, lang, intent,
                          [], res, raw, guarded.report, evidence_ids, auto_cited)

        text = generated
        if wants_total:
            text += " " + TOTAL_NOTE[lang]
        if ev.missing:
            text += f" {MISSING_NOTE[lang]}: {', '.join(ev.missing)}."
        if f.session_source == "default" and intent in _COLLEGE_INTENTS | {"bond"}:
            text += " " + DEFAULT_SESSION_NOTE[lang]
        cits = list(dict.fromkeys(citations_in(generated)))
        return Answer(question, text, "answered", "", lang, intent, cits, res, raw,
                      guarded.report, evidence_ids, auto_cited)


def make_generator(kind: str | None = None) -> Generator:
    kind = (kind or os.environ.get("CGPRR_GENERATOR", "template")).lower()
    return LocalLLMGenerator() if kind == "llm" else TemplateGenerator()


def _main(argv: list[str]) -> None:
    utf8_console()
    use_llm = "--llm" in argv
    question = " ".join(a for a in argv if a != "--llm") or "Aravali ka bond kitna hai?"
    answerer = Answerer(HybridRetriever(load_corpus()), make_generator("llm" if use_llm else None))
    a = answerer.ask(question)
    print(f"Q [{a.lang}] : {a.question}")
    print(f"intent      : {a.intent}   filters: {a.retrieval.filters.describe()}")
    print(f"status      : {a.status}{'  (' + a.reason + ')' if a.reason else ''}")
    if a.raw_generation and a.status == "blocked":
        print(f"raw (blocked): {a.raw_generation}")
        for v in a.guard.violations if a.guard else []:
            print(f"  guard: {v.kind}: {v.detail}")
    print(f"A           : {a.text}")


def cli() -> None:
    _main(sys.argv[1:])


if __name__ == "__main__":
    cli()
