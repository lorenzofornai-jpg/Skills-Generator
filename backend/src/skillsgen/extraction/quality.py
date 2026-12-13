"""Checks on an extraction against its source text, independent of the model that produced it.

- Grounding: an element must be supported by its chunk. When the chunk is written in the output language, most
  of the element's content words must appear in it (an element copied from the prompt's examples does not);
  numbers in the element must appear in the chunk whatever the language.
- Coverage: values in the chunk (a number with a unit: 40 €, 60 giorni, 25%) must reappear in some element of
  that chunk; the missing ones are reported in the review.

Thresholds and units come from the methodology (`extraction.grounding`, `extraction.coverage_units`).
"""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from skillsgen.domain.schemas import ChunkExtraction, ExtractedElement
from skillsgen.extraction.extractor import ExtractedChunk
from skillsgen.methodology import Methodology

_IT_STOPWORDS = """
il lo la i gli le un uno una di del dello della dei degli delle a al allo alla ai agli alle da dal dalla dai
dalle in nel nello nella nei nelle con su sul sulla per tra fra e ed o che non si come anche se ogni sono
essere viene vengono deve devono entro oltre dopo prima quando
"""
_EN_STOPWORDS = """
the a an of to in on at by for with from and or not is are be been must shall should will this that these
those each every when after before within over under
"""
_STOPWORDS = {"it": set(_IT_STOPWORDS.split()), "en": set(_EN_STOPWORDS.split())}
_LANGUAGE_CODES = {"italiano": "it", "italian": "it", "english": "en", "inglese": "en"}
_WORD = re.compile(r"[^\W\d_]{4,}")
# A number not embedded in a code (ME54N, Z060, SOP-QUA-004) with an optional scale word: 50M, 85 milioni.
_NUMBER = re.compile(
    r"(?<![^\W\d_])(?<!\d)(?<![^\W\d_]-)(?P<n>\d+(?:[.,]\d+)*)"
    r"(?:\s?(?P<scale>thousand|millions|million|milioni|milione|miliardi|billion|mila|mln|mio|mld|bn|k|m))?"
    r"(?![^\W\d_])",
    re.IGNORECASE,
)
_SCALES = {
    **dict.fromkeys(("k", "mila", "thousand"), 1_000),
    **dict.fromkeys(("m", "mln", "mio", "milioni", "milione", "million", "millions"), 1_000_000),
    **dict.fromkeys(("bn", "mld", "miliardi", "billion"), 1_000_000_000),
}


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()


def _stems(text: str, language: str) -> set[str]:
    stop = _STOPWORDS.get(language, set())
    return {w[:6] for w in _WORD.findall(_fold(text)) if w not in stop}


def _normalize_number(raw: str) -> str:
    """'1.000' and '1,000' -> '1000'; '0,35' -> '0.35'; '1.234,5' -> '1234.5'."""
    if re.fullmatch(r"\d{1,3}([.,])\d{3}(\1\d{3})*", raw):
        return raw.replace(".", "").replace(",", "")
    if "," in raw and "." in raw:
        raw = (
            raw.replace(".", "").replace(",", ".")
            if raw.rfind(",") > raw.rfind(".")
            else raw.replace(",", "")
        )
    raw = raw.replace(",", ".")
    try:
        value = float(raw)
    except ValueError:
        return raw
    return str(int(value)) if value.is_integer() else str(value)


def _scaled(raw: str, scale: str | None) -> str:
    value = _normalize_number(raw)
    if not scale:
        return value
    scaled = float(value) * _SCALES[scale.lower()]
    return str(int(scaled)) if scaled.is_integer() else str(scaled)


_IT_UNITS = {
    "uno": 1,
    "un": 1,
    "due": 2,
    "tre": 3,
    "quattro": 4,
    "cinque": 5,
    "sei": 6,
    "sette": 7,
    "otto": 8,
    "nove": 9,
}
_IT_TEENS = {
    "dieci": 10,
    "undici": 11,
    "dodici": 12,
    "tredici": 13,
    "quattordici": 14,
    "quindici": 15,
    "sedici": 16,
    "diciassette": 17,
    "diciotto": 18,
    "diciannove": 19,
}
_IT_TENS = {
    "venti": 20,
    "trenta": 30,
    "quaranta": 40,
    "cinquanta": 50,
    "sessanta": 60,
    "settanta": 70,
    "ottanta": 80,
    "novanta": 90,
}
_EN_SMALL = {
    w: i
    for i, w in enumerate(
        [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ],
        start=1,
    )
}
_EN_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}


def _it_below_100(word: str) -> int | None:
    if word == "":
        return 0
    if word in _IT_UNITS:
        return _IT_UNITS[word]
    if word in _IT_TEENS:
        return _IT_TEENS[word]
    for tens, value in _IT_TENS.items():
        # "ventiquattro", and the elided forms before uno/otto: "ventuno", "trentotto"
        for stem in (tens, tens[:-1]):
            if word.startswith(stem):
                rest = word[len(stem) :]
                if stem != tens and not rest.startswith(("u", "o")):
                    continue
                unit = _IT_UNITS.get(rest) if rest else 0
                if unit is not None:
                    return value + unit
    return None


def _it_below_1000(word: str) -> int | None:
    if "cento" in word:
        head, _, tail = word.partition("cento")
        hundreds = 1 if head == "" else _IT_UNITS.get(head)
        if hundreds is None or (head == "un"):
            return None
        rest = _it_below_100(tail[1:] if tail.startswith("o") and tail[1:2] == "t" else tail)
        return None if rest is None else hundreds * 100 + rest
    return _it_below_100(word)


def italian_number(word: str) -> int | None:
    """Value of an Italian number written as one word: "cinquecento", "ventiquattro", "venticinquemila"."""
    if word.startswith("mille"):
        rest = _it_below_1000(word[5:])
        return None if rest is None else 1000 + rest
    if "mila" in word:
        head, _, tail = word.partition("mila")
        thousands, rest = _it_below_1000(head), _it_below_1000(tail)
        if not head or thousands is None or rest is None or thousands < 2:
            return None
        return thousands * 1000 + rest
    value = _it_below_1000(word)
    return value if value else None


def _english_numbers(words: list[str]) -> set[int]:
    """'twenty-four', 'twenty four', 'five hundred', 'two thousand': sequences of English number words."""
    found: set[int] = set()
    total, current, active = 0, 0, False
    for w in [*words, ""]:
        if w in _EN_SMALL or w in _EN_TENS:
            current += _EN_SMALL.get(w, 0) + _EN_TENS.get(w, 0)
            active = True
        elif w == "hundred" and active:
            current *= 100
        elif w == "thousand" and active:
            total, current = total + current * 1000, 0
        else:
            if active:
                found.add(total + current)
            total, current, active = 0, 0, False
    return found


def _numbers(text: str) -> set[str]:
    return {_scaled(m.group("n"), m.group("scale")) for m in _NUMBER.finditer(text)}


def _source_numbers(text: str) -> set[str]:
    """Numbers of the source text, including those written in words ("two months", "tre offerte",
    "cinquecento euro", "venticinquemila", "twenty-four hours")."""
    words = re.findall(r"[^\W\d_]+", _fold(text))
    spelled = {n for w in words if (n := italian_number(w))} | _english_numbers(words)
    if {"una", "un", "a", "an"} & set(words):
        spelled.add(1)
    return _numbers(text) | {str(n) for n in spelled}


def _structured_values(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [v for key, item in value.items() if key != "field" for v in _structured_values(item)]
    if isinstance(value, list):
        return [v for item in value for v in _structured_values(item)]
    if isinstance(value, bool) or value is None:
        return []
    return [str(value)]


def _element_numbers(el: ExtractedElement) -> set[str]:
    nums = _numbers(el.text)
    if el.structured:
        for v in _structured_values(el.structured.model_dump()):
            nums |= _numbers(v)
    return nums


def chunk_language(text: str) -> str:
    """'it', 'en' or '' (undetermined) from the share of stopwords. Words shorter than two letters are
    ignored (table labels like "A = Accountable" or "I = Informed" are not Italian articles), and one
    language must clearly prevail: when in doubt the chunk is undetermined and only numbers are checked."""
    words = [w for w in re.findall(r"[^\W\d_]+", _fold(text)) if len(w) >= 2]
    if len(words) < 8:
        return ""
    shares = {lang: sum(w in stop for w in words) / len(words) for lang, stop in _STOPWORDS.items()}
    ranked = sorted(shares.items(), key=lambda item: item[1], reverse=True)
    (lang, share), (_, runner_up) = ranked[0], ranked[1]
    return lang if share >= 0.08 and share >= 2 * runner_up else ""


def coverage_values(text: str, units: list[str]) -> list[tuple[str, str]]:
    """(display, normalized number) for every number written next to one of the units."""
    alternatives = "|".join(re.escape(u) for u in sorted(units, key=len, reverse=True))
    unit = rf"(?:{alternatives})(?![^\W\d_])"  # "3 ore", not "3 orecchie"
    scale = r"(?:\s?(?:thousand|milioni|million|miliardi|mila|mln|mio|bn|k|m)(?![^\W\d_]))?"
    number = rf"(?<![^\W\d_])\d+(?:[.,]\d+)*{scale}"
    pattern = re.compile(rf"(?:{unit}\s*(?P<pre>{number}))|(?:(?P<num>{number})\s*{unit})", re.IGNORECASE)
    found: dict[str, str] = {}
    for m in pattern.finditer(text):
        raw = m.group("num") or m.group("pre")
        normalized = _numbers(raw)
        if normalized:
            found.setdefault(normalized.pop(), m.group(0).strip())
    return [(display, num) for num, display in found.items()]


@dataclass
class QualityReport:
    dropped: list[tuple[str, str, str]] = field(default_factory=list)  # locator, element text, reason
    flagged: list[tuple[str, str, str]] = field(default_factory=list)
    missing_values: dict[str, list[str]] = field(default_factory=dict)  # locator -> values not extracted

    def notes(self) -> list[str]:
        """One line per distinct element (the same invented text often comes back for every chunk)."""

        def grouped(items: list[tuple[str, str, str]], label: str) -> list[str]:
            by_text: dict[tuple[str, str], list[str]] = {}
            for loc, text, why in items:
                by_text.setdefault((text, why), []).append(loc)
            return [f"{label} ({', '.join(locs)}, {why}): «{text}»" for (text, why), locs in by_text.items()]

        notes = grouped(self.dropped, "Scartato perché non presente nel testo")
        notes += grouped(self.flagged, "Da verificare, poco aderente al testo")
        for loc, values in self.missing_values.items():
            notes.append(f"{loc}: valori del testo non estratti: {', '.join(values)}")
        return notes


def check_extraction(
    extracted: list[ExtractedChunk], methodology: Methodology
) -> tuple[list[ExtractedChunk], QualityReport]:
    cfg = methodology.extraction.get("grounding", {}) or {}
    min_overlap = float(cfg.get("min_word_overlap", 0.5))
    drop = cfg.get("action", "drop") == "drop"
    output_lang = _LANGUAGE_CODES.get(str(methodology.extraction.get("output_language", "")).lower(), "")
    units = [str(u) for u in methodology.extraction.get("coverage_units", [])]
    report = QualityReport()
    result: list[ExtractedChunk] = []

    for ec in extracted:
        chunk_text = ec.chunk.text
        same_language = bool(output_lang) and chunk_language(chunk_text) == output_lang
        chunk_stems = _stems(chunk_text, output_lang) if same_language else set()
        chunk_numbers = _source_numbers(chunk_text)
        kept: list[ExtractedElement] = []
        for el in ec.extraction.elements:
            reason = ""
            # 0 and 1 are often implicit (a boolean, "no quantity", "a supplier"): not checked
            missing_numbers = _element_numbers(el) - chunk_numbers - {"0", "1"}
            if missing_numbers:
                reason = "valori " + ", ".join(sorted(missing_numbers))
            elif same_language:
                stems = _stems(el.text, output_lang)
                if stems and len(stems & chunk_stems) / len(stems) < min_overlap:
                    reason = "parole non presenti nel brano"
            if not reason:
                kept.append(el)
            elif drop and not missing_numbers:
                report.dropped.append((ec.chunk.locator, el.text, reason))
            else:  # a number may be written in words in the source ("three quotes"): keep, lower confidence
                report.flagged.append((ec.chunk.locator, el.text, reason))
                kept.append(el.model_copy(update={"confidence": min(el.confidence, 0.4)}))
        extracted_numbers = set().union(*(_element_numbers(el) for el in kept)) if kept else set()
        missing = [
            display for display, num in coverage_values(chunk_text, units) if num not in extracted_numbers
        ]
        if missing:
            report.missing_values[ec.chunk.locator] = missing
        result.append(ExtractedChunk(ec.chunk, ChunkExtraction(elements=kept)))
    return result, report
