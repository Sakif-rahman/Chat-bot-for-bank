"""Checks every reply before the customer sees it. Pure functions, no LLM."""

import re

from backend.language import BANGLA_DIGITS, CITATION, LANGUAGE_NAMES, reply_matches_language

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
# FAQ answers spell some numbers out ("one working day"); a reply may use the digit.
_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10,
    "এক": 1, "দুই": 2, "তিন": 3,
}  # fmt: skip
_ALWAYS_ALLOWED = {0.0, 1.0, 2.0, 3.0}  # list markers, "attempt 2 of 3"
# "10-digit account number", "6 ডিজিটের ওটিপি", "last 4 digits": formats, not bank facts
_FORMAT_PHRASE = re.compile(r"\d+[\s\u2010-\u2015-]*(?:digit|ডিজিট|সংখ্যা|অঙ্ক|songkha)|(?:last|শেষ|shesh)\s+\d\b", re.IGNORECASE)


# "I'm transferring you", "হস্তান্তর করছি", "connect kore dicchi" - but not "I can connect you".
_TRANSFER_CLAIM = re.compile(
    r"\bI(?:['’]m| am|['’]ve| have|['’]ll| will)(?: now| just)? (?:transfer|connect|hand(?:ing|ed)|pass(?:ing|ed)|forward)"
    r"|(?:হস্তান্তর|ট্রান্সফার|যুক্ত|সংযুক্ত|সংযোগ|কানেক্ট)\s+(?:করছি|করেছি|করলাম|করে দিচ্ছি|করে দিয়েছি|করা হচ্ছে|করা হয়েছে)"
    r"|(?:transfer|connect|hand ?over|forward|jukto) (?:korchi|korsi|korlam|korechi|kore dicchi|kore dilam|kore diyechi|kora hocche|kora hoyeche)",
    re.IGNORECASE,
)


_VAT = re.compile(r"\bVAT\b|ভ্যাট", re.IGNORECASE)


def claims_transfer(text: str) -> bool:
    """Does the reply say a transfer is happening? Only true if the handoff tool ran."""
    return bool(_TRANSFER_CLAIM.search(text))


def normalise_citations(text: str) -> str:
    """Models also write 【F04】, (F04), [F12, F14] or a bare F04; make them all [F04]."""
    text = re.sub(
        r"[\[(【](F\d{2}[^\])】]*)[\])】]",
        lambda m: " ".join(f"[{i}]" for i in re.findall(r"F\d{2}", m.group(1))),
        text,
    )
    text = re.sub(r"\s*\[[a-z]+(?:_[a-z]+)+\]", "", text)  # stray tool words such as [cannot_answer]
    return re.sub(r"(?<!\[)\b(F\d{2})\b(?!\])", r"[\1]", text)


def numbers_in(text: str) -> set[float]:
    text = _FORMAT_PHRASE.sub(" ", CITATION.sub(" ", text).translate(BANGLA_DIGITS))
    found = set()
    for match in _NUMBER.finditer(text):
        found.add(float(match.group().replace(",", "").rstrip(".")))
    return found


def percentages_in(text: str) -> set[float]:
    text = text.translate(BANGLA_DIGITS)
    return {float(n) for n in re.findall(r"(\d+(?:\.\d+)?)\s*(?:%|percent|per cent|শতাংশ|ভাগ)", text, re.I)}


def find_problems(
    reply: str, language: str, faq: dict[str, str], other_evidence: str, earlier_replies: str = ""
) -> list[str]:
    """Return what is wrong with a reply; an empty list means it may be sent.

    faq:             {FAQ id: text} of the entries the model was shown
    other_evidence:  customer messages and account data from tools
    earlier_replies: already reviewed, so their numbers are fine, but FAQ facts
                     repeated from them still need a citation
    """
    problems = []
    cited = {c.strip("[]") for c in CITATION.findall(reply)}
    # A reply with citations must be supported by exactly those entries, not by others it was shown.
    faq_text = "\n".join(text for i, text in faq.items() if i in cited or not cited)
    evidence = f"{faq_text}\n{other_evidence}\n{earlier_replies}"

    supported = numbers_in(evidence) | _ALWAYS_ALLOWED
    supported |= {float(n) for word, n in _NUMBER_WORDS.items() if word in evidence.lower()}
    supported |= {float(n[-4:]) for n in re.findall(r"\d{10}", evidence.translate(BANGLA_DIGITS))}  # "ending 7890"
    invented = numbers_in(reply) - supported
    invented |= percentages_in(reply) - percentages_in(evidence)
    if invented:
        listed = ", ".join(f"{n:g}" for n in sorted(invented))
        problems.append(f"ungrounded: these numbers are not in the FAQ entries you cite or in tool results: {listed}")
    if _VAT.search(reply) and not _VAT.search(evidence):
        problems.append("ungrounded: the FAQ entries you cite say nothing about VAT")

    if cited - faq.keys():
        problems.append(f"citation: {', '.join(sorted(cited - faq.keys()))} was not among the FAQ entries")
    faq_only = numbers_in(faq_text) - numbers_in(other_evidence) - _ALWAYS_ALLOWED
    if not cited and numbers_in(reply) & faq_only:
        problems.append("citation: the reply uses FAQ facts without the FAQ ID, e.g. [F03]")

    if not reply_matches_language(reply, language):
        problems.append(f"language: the reply must be entirely in {LANGUAGE_NAMES[language]}")
    return problems
