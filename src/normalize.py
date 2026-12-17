"""Normalisation commune des transcriptions (section 6.1 du sujet).

Tout le monde importe cette fonction : générateur, baselines, WER, extraction des éléments.
Forme canonique choisie :
  - tout en minuscules, sans ponctuation ;
  - chaque nombre écrit en chiffres prononcés, un mot par chiffre :
        "340"            -> "three four zero"
        "4,000 feet"     -> "four zero zero zero feet"   (comme "four thousand feet" dans la référence)
        "133.410"        -> "one three three decimal four one zero"
        "1-3-3"          -> "one three three"
        "two fifty"      -> "two five zero"               (vitesse dite à l'anglaise)
        "fifteen hundred"-> "one five zero zero"
  - variantes OACI ramenées à la forme courante : niner -> nine, tree -> three, fife -> five, fower -> four ;
  - "point" entre deux chiffres -> "decimal" ; "fl" -> "flight level" ; "x-ray" -> "xray".

Exemple : normalize("Climb FL340, CSA 4 Alpha Bravo.") == "climb flight level three four zero csa four alpha bravo"
"""
from __future__ import annotations

import re

DIGIT_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
WORD_TO_DIGIT = {w: str(i) for i, w in enumerate(DIGIT_WORDS)}
VARIANTS = {"niner": "nine", "tree": "three", "fife": "five", "fower": "four", "tousand": "thousand",
            "hundert": "hundred", "fourty": "forty"}
TEENS = {"ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
         "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
        "eighty": 80, "ninety": 90}
NATO = ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet",
        "juliett", "kilo", "lima", "mike", "november", "oscar", "papa", "quebec", "romeo", "sierra",
        "tango", "uniform", "victor", "whiskey", "xray", "yankee", "zulu")


def _prepare(text: str) -> list[str]:
    """Minuscules, formats de nombres de Whisper, ponctuation retirée, puis découpage en mots."""
    t = (text or "").lower().replace("’", "'")
    t = re.sub(r"x[\s-]?ray", "xray", t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)              # 4,000 -> 4000
    t = re.sub(r"(?<=\d)\.(?=\d)", " decimal ", t)              # 133.410 -> 133 decimal 410
    t = re.sub(r"(?<=\d)[-–](?=\d)", " ", t)                    # 1-3-3 -> 1 3 3
    t = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", t)   # fl340 -> fl 340
    t = t.replace("'", "")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    toks = [VARIANTS.get(w, w) for w in t.split()]
    out = []
    for w in toks:
        if w == "fl":
            out += ["flight", "level"]
        else:
            out.append(w)
    return out


def _digit(tok: str) -> str | None:
    """Chiffre unique porté par un mot ("four") ou un caractère ("4"), sinon None."""
    if tok in WORD_TO_DIGIT:
        return WORD_TO_DIGIT[tok]
    if len(tok) == 1 and tok.isdigit():
        return tok
    return None


def _is_number_word(tok: str) -> bool:
    return _digit(tok) is not None or tok in TEENS or tok in TENS or tok.isdigit()


def _after_hundred(toks: list[str], j: int, base: str) -> tuple[str, int]:
    """Complète "X hundred" : rien -> X00, "fifty" -> X50, "fifty five" -> X55, "five" -> X05."""
    n = len(toks)
    if j < n and toks[j] in TENS:
        tens = TENS[toks[j]]
        j += 1
        d = _digit(toks[j]) if j < n else None
        if d is not None and d != "0":
            tens += int(d)
            j += 1
        return base + f"{tens:02d}", j
    if j < n and toks[j] in TEENS:
        return base + str(TEENS[toks[j]]), j + 1
    d = _digit(toks[j]) if j < n else None
    if d is not None and d != "0" and not (j + 1 < n and toks[j + 1] in ("hundred", "thousand")):
        return base + "0" + d, j + 1
    return base + "00", j


def _number_at(toks: list[str], i: int) -> tuple[str, int]:
    """Lit un nombre à partir de toks[i] et renvoie (chiffres, indice suivant)."""
    n = len(toks)
    w = toks[i]
    nxt = toks[i + 1] if i + 1 < n else None
    if w.isdigit() and len(w) > 1:                     # "340", "4000" tels qu'écrits par Whisper
        if nxt == "thousand":
            return w + "000", i + 2
        if nxt == "hundred":
            return _after_hundred(toks, i + 2, w)
        return w, i + 1
    d = _digit(w)
    if d is not None:
        if nxt == "thousand":
            j = i + 2
            d2 = _digit(toks[j]) if j < n else None
            if d2 is not None and j + 1 < n and toks[j + 1] == "hundred":
                return d + d2 + "00", j + 2               # one thousand five hundred -> 1500
            return d + "000", j
        if nxt == "hundred":
            return _after_hundred(toks, i + 2, d)
        return d, i + 1
    if w in TEENS:
        base = str(TEENS[w])
        if nxt == "hundred":
            return _after_hundred(toks, i + 2, base)     # fifteen hundred -> 1500
        if nxt == "thousand":
            return base + "000", i + 2
        return base, i + 1
    if w in TENS:
        val = TENS[w]
        j = i + 1
        d2 = _digit(toks[j]) if j < n else None
        if d2 is not None and d2 != "0":
            val += int(d2)
            j += 1
        if j < n and toks[j] == "thousand":
            return str(val) + "000", j + 1
        return str(val), j
    return w, i + 1


def normalize_tokens(text: str) -> list[str]:
    toks = _prepare(text)
    out: list[str] = []
    i, n = 0, len(toks)
    while i < n:
        w = toks[i]
        if _is_number_word(w):
            digits, i = _number_at(toks, i)
            out.extend(DIGIT_WORDS[int(c)] for c in digits)
            continue
        if w == "point" and out and out[-1] in WORD_TO_DIGIT and i + 1 < n and _is_number_word(toks[i + 1]):
            out.append("decimal")
            i += 1
            continue
        out.append(w)
        i += 1
    return out


def normalize(text: str) -> str:
    """Forme canonique d'une transcription (référence ou Whisper)."""
    return " ".join(normalize_tokens(text))


def spoken(digits: str) -> str:
    """"340" -> "three four zero"."""
    return " ".join(DIGIT_WORDS[int(c)] for c in digits)


def to_digits(spoken_text: str) -> str:
    """"three four zero" -> "340" (ignore tout ce qui n'est pas un chiffre)."""
    return "".join(WORD_TO_DIGIT[w] for w in spoken_text.split() if w in WORD_TO_DIGIT)


if __name__ == "__main__":
    tests = {
        "Climb FL340, CSA 4 Alpha Bravo.": "climb flight level three four zero csa four alpha bravo",
        "descend four thousand feet": "descend four zero zero zero feet",
        "Descend 4,000 feet, QNH 1021.": "descend four zero zero zero feet qnh one zero two one",
        "contact Praha 133.410. Goodbye.": "contact praha one three three decimal four one zero goodbye",
        "one three two point one five five": "one three two decimal one five five",
        "1-3-3.": "one three three",
        "speed two fifty": "speed two five zero",
        "speed two ten": "speed two one zero",
        "fifteen hundred or greater": "one five zero zero or greater",
        "one thousand five hundred feet per minute": "one five zero zero feet per minute",
        "reduce two hundred knots": "reduce two zero zero knots",
        "climb flight level fl three hundred": "climb flight level flight level three zero zero",
        "Niner X-ray tree": "nine xray three",
        "ten dme": "one zero dme",
        "twenty five": "two five",
    }
    bad = 0
    for raw, want in tests.items():
        got = normalize(raw)
        if got != want:
            bad += 1
            print(f"ÉCHEC  {raw!r}\n   obtenu {got!r}\n   voulu  {want!r}")
    print(f"{len(tests) - bad}/{len(tests)} cas corrects")
