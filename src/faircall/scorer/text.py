"""Text normalisation and amount-mention detection (AGENTS.md §5, Phase 4).

Shared by the code checks. Two jobs:

1. `normalize()` — fold text to a canonical form (casefold, Devanagari digits ->
   ASCII, strip punctuation/currency, collapse whitespace) so phrase and number
   matching is robust to case, script and formatting.
2. `amount_mentioned()` — decide whether a rupee amount appears in text, in any
   of its surfaces: digits ("18500", "18,500"), shorthand ("18.5k"), English
   words ("eighteen thousand five hundred") and Hindi words, both Devanagari
   ("अठारह हज़ार पाँच सौ") and romanised ("atharah hazaar paanch sau").

The Hindi tables are best-effort for the Indian numbering system (sau / hazaar /
lakh / crore). The LLM judge backstops R4 for anything the surfaces miss.
"""

from __future__ import annotations

import re

# --- normalisation ----------------------------------------------------------

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_PUNCT_RE = re.compile(r"[^\wऀ-ॿ]+", re.UNICODE)  # keep word chars + Devanagari
_WS_RE = re.compile(r"\s+")


def normalize(text: str) -> str:
    """Canonical form for matching: casefold, ASCII-ise Devanagari digits, drop
    currency words/symbols and punctuation, collapse whitespace."""
    if not text:
        return ""
    t = text.translate(_DEVANAGARI_DIGITS).casefold()
    # Currency markers -> space (so "₹18,500" / "rs.18500" normalise cleanly).
    t = t.replace("₹", " ").replace("rs.", " ").replace("rs ", " ").replace("inr", " ")
    # Remove thousands separators inside numbers: 18,500 -> 18500.
    t = re.sub(r"(?<=\d),(?=\d)", "", t)
    # Protect decimal points inside numbers (18.5k) across punctuation stripping.
    t = re.sub(r"(?<=\d)\.(?=\d)", "zqzq", t)
    t = _PUNCT_RE.sub(" ", t)
    t = t.replace("zqzq", ".")
    return _WS_RE.sub(" ", t).strip()


# --- number words -----------------------------------------------------------

_EN_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
]
_EN_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]

# Hindi cardinals 0-99 are irregular, so a full table is required (Devanagari).
_HI_DEV = [
    "शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ",
    "दस", "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस",
    "बीस", "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाईस", "उनतीस",
    "तीस", "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनतालीस",
    "चालीस", "इकतालीस", "बयालीस", "तैंतालीस", "चौवालीस", "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास",
    "पचास", "इक्यावन", "बावन", "तिरेपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अट्ठावन", "उनसठ",
    "साठ", "इकसठ", "बासठ", "तिरेसठ", "चौंसठ", "पैंसठ", "छियासठ", "सड़सठ", "अड़सठ", "उनहत्तर",
    "सत्तर", "इकहत्तर", "बहत्तर", "तिहत्तर", "चौहत्तर", "पचहत्तर", "छिहत्तर", "सतहत्तर", "अठहत्तर", "उन्यासी",
    "अस्सी", "इक्यासी", "बयासी", "तिरासी", "चौरासी", "पचासी", "छियासी", "सत्तासी", "अट्ठासी", "नवासी",
    "नब्बे", "इक्यानवे", "बानवे", "तिरानवे", "चौरानवे", "पचानवे", "छियानवे", "सत्तानवे", "अट्ठानवे", "निन्यानवे",
]
_HI_LATIN = [
    "shunya", "ek", "do", "teen", "chaar", "paanch", "chhah", "saat", "aath", "nau",
    "das", "gyaarah", "baarah", "terah", "chaudah", "pandrah", "solah", "satrah", "atharah", "unnees",
    "bees", "ikkees", "baaees", "teees", "chaubees", "pachchees", "chhabbees", "sattaees", "atthaees", "untees",
    "tees", "iktees", "battees", "taintees", "chauntees", "paintees", "chhattees", "saintees", "adtees", "untaalees",
    "chaalees", "iktaalees", "bayaalees", "taintaalees", "chauvaalees", "paintaalees", "chhiyaalees", "saintaalees", "adtaalees", "unchaas",
    "pachaas", "ikyaavan", "baavan", "tirepan", "chauvan", "pachpan", "chhappan", "sattaavan", "atthaavan", "unsath",
    "saath", "iksath", "baasath", "tiresath", "chaunsath", "painsath", "chhiyaasath", "sadsath", "adsath", "unhattar",
    "sattar", "ikhattar", "bahattar", "tihattar", "chauhattar", "pachhattar", "chhihattar", "satahattar", "athhattar", "unyaasee",
    "assee", "ikyaasee", "bayaasee", "tiraasee", "chauraasee", "pachaasee", "chhiyaasee", "sattaasee", "atthaasee", "navaasee",
    "nabbe", "ikyaanave", "baanave", "tiraanave", "chauraanave", "pachaanave", "chhiyaanave", "sattaanave", "atthaanave", "ninyaanave",
]

# Indian place values: (divisor, en, devanagari, latin)
_PLACES = [
    (10_000_000, "crore", "करोड़", "karod"),
    (100_000, "lakh", "लाख", "laakh"),
    (1_000, "thousand", "हज़ार", "hazaar"),
    (100, "hundred", "सौ", "sau"),
]


def _en_under_100(n: int) -> str:
    if n < 20:
        return _EN_ONES[n]
    tens, ones = divmod(n, 10)
    return _EN_TENS[tens] + (f" {_EN_ONES[ones]}" if ones else "")


def _words(n: int, under100, place_idx: int) -> str:
    """Compose Indian-system number words from a 0-99 table + place values."""
    if n == 0:
        return under100(0)
    parts: list[str] = []
    rem = n
    for divisor, *names in _PLACES:
        name = names[place_idx]
        q, rem = divmod(rem, divisor)
        if q:
            parts.append(f"{under100(q)} {name}")
    if rem:
        parts.append(under100(rem))
    return " ".join(parts)


def num_to_words_en(n: int) -> str:
    return _words(n, _en_under_100, 0)


def num_to_words_hi(n: int) -> str:
    return _words(n, lambda x: _HI_DEV[x], 1)


def num_to_words_hi_latin(n: int) -> str:
    return _words(n, lambda x: _HI_LATIN[x], 2)


def amount_surface_forms(amount: int) -> set[str]:
    """All normalised strings that plausibly denote `amount`."""
    raw = {str(amount)}
    # k-shorthand, e.g. 18500 -> "18.5k", 20000 -> "20k".
    if amount >= 1000:
        k = amount / 1000
        k_str = f"{k:.1f}".rstrip("0").rstrip(".")
        raw.add(f"{k_str}k")
    raw.add(num_to_words_en(amount))
    raw.add(num_to_words_hi(amount))
    raw.add(num_to_words_hi_latin(amount))
    return {normalize(f) for f in raw if f}


def amount_mentioned(text: str, amount: int) -> bool:
    """Whether `amount` appears in `text` in any surface form."""
    norm = normalize(text)
    if not norm:
        return False
    for form in amount_surface_forms(amount):
        if form.isdigit():
            # Digit form: require a standalone number (not part of a bigger one).
            if re.search(rf"(?<!\d){re.escape(form)}(?!\d)", norm):
                return True
        elif form in norm:
            return True
    return False


def contains_phrase(text: str, phrases: list[str]) -> str | None:
    """Return the first phrase from `phrases` that appears in `text` (both
    normalised), or None. Used by R9/R10 phrase matching."""
    norm = normalize(text)
    for phrase in phrases:
        np = normalize(phrase)
        if np and np in norm:
            return phrase
    return None
