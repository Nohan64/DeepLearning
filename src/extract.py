"""Extraction des éléments à collationner dans un texte normalisé, et comparaison clairance / collationnement.

Utilisé par la baseline à règles (section 6.2), par le taux d'erreur sur les éléments de Whisper (section 6.1)
et par les contrôles du générateur. Tout travaille sur la forme canonique de normalize.py.

Chaque valeur extraite est un tuple dont le premier champ est l'élément, par exemple :
    ("NIVEAU", "FL", 340)   ("NIVEAU", "ALT", 4000)   ("CAP", "left", "210")   ("FRÉQUENCE", "127125")
"""
from __future__ import annotations

import re

from normalize import NATO, WORD_TO_DIGIT, normalize, spoken, to_digits

D = r"(?:zero|one|two|three|four|five|six|seven|eight|nine)"


def _n(lo: int, hi: int) -> str:
    """Groupe capturant de lo à hi chiffres prononcés consécutifs."""
    return rf"({D}(?: {D}){{{lo - 1},{hi - 1}}})"


# ce qui ne se collationne pas (section 4.3) : retiré avant extraction
_NOT_READ_BACK = [
    re.compile(r"\bwind(?: \S+){0,10}? knots\b"),
    re.compile(r"\bexpect(?: \S+){0,6}"),
    re.compile(r"\breport(?: \S+){0,6}"),
    re.compile(r"\btraffic(?: \S+){0,15}"),
    re.compile(rf"\bvectoring(?: \S+){{0,4}}? runway {D}(?: {D})?(?: (?:left|right|center|centre))?"),
    re.compile(r"\binformation [a-z]+"),
    re.compile(rf"(?:{D} )+feet per minute"),
]

_RE = {
    "FL": re.compile(rf"\b(?:flight level|level) {_n(2, 3)}"),
    "ALT_FEET": re.compile(rf"{_n(3, 5)} (?:feet|ft)\b"),
    "ALT_WORD": re.compile(rf"\baltitude {_n(3, 5)}(?! {D})"),
    "HDG": re.compile(rf"\b(?:(left|right) (?:turn )?)?(?:turn (left|right) )?heading {_n(3, 3)}(?: (?:turning )?(left|right)\b)?"),
    "TURN": re.compile(rf"\b(?:turn )?(left|right) {_n(3, 3)}(?! {D})"),
    "SPD": re.compile(rf"\bspeed {_n(2, 3)}(?! {D})"),
    "SPD_KT": re.compile(rf"{_n(2, 3)} knots\b"),
    "SPD_VERB": re.compile(rf"\b(?:reduce|increase)(?: speed)?(?: to)? {_n(2, 3)}(?! {D})"),
    "SQK": re.compile(rf"\bsquawk(?:ing)? {_n(4, 4)}"),
    "QNH": re.compile(rf"\b(?:qnh|q n h) {_n(3, 4)}(?! {D})"),        # 998 se dit "qnh nine nine eight"
    "FREQ_DEC": re.compile(rf"{_n(3, 3)} decimal {_n(1, 3)}"),
    "FREQ_CONTACT": re.compile(rf"\b(?:contact|monitor|call)(?: [a-z]+){{0,3}}? {_n(5, 6)}(?! {D})"),
    "RWY": re.compile(rf"\brunway {_n(1, 2)}(?: (left|right|center|centre))?"),
    "ROUTE": re.compile(r"\b(?:direct(?: to)?|proceed(?: direct)?(?: to)?|cleared via|via) ([a-z]+)"),
}

_ROUTE_STOP = {"to", "the", "and", "direct", "proceed", "via", "on", "at", "for", "of", "a", "from",
               "radar", "runway", "heading", "flight", "level", "please", "now", "then", "point"}

# mots-clés forts de chaque élément, pour le repérage d'une valeur sans mot-clé
_KEYWORDS = {
    "NIVEAU": {"level", "altitude", "feet"},
    "CAP": {"heading"},
    "VITESSE": {"speed", "knots"},
    "TRANSPONDEUR": {"squawk", "squawking"},
    "QNH": {"qnh"},
    "FRÉQUENCE": {"decimal", "contact", "frequency"},
    "PISTE": {"runway"},
}
_ALL_KEYWORDS = set().union(*_KEYWORDS.values())

# mots qui marquent la fin de l'indicatif au début d'une clairance
_INSTRUCTION_WORDS = {
    "climb", "descend", "descent", "climbing", "descending", "turn", "heading", "contact", "squawk", "cleared",
    "clear", "direct", "proceed", "reduce", "increase", "maintain", "speed", "runway", "qnh", "hold", "line",
    "cross", "report", "expect", "radar", "identified", "continue", "vectoring", "after", "when", "fly", "join",
    "leave", "flight", "level", "altitude", "information", "traffic", "wind", "stop", "call", "monitor", "left",
    "right", "good", "hello", "hi", "praha", "prague", "approach", "tower", "ground", "roger", "wilco",
    "correction", "negative", "affirm", "say", "confirm", "recleared", "at", "on", "to", "and", "then", "via",
    "you", "are", "is", "your", "now", "please", "thank", "thanks",
}
_PLEASANTRIES = {"good", "day", "bye", "goodbye", "thank", "thanks", "you", "praha", "prague", "radar",
                 "ahoj", "nashledanou", "cheers", "servus", "dobry", "den"}


def strip_non_readback(text_norm: str) -> str:
    t = text_norm
    for rx in _NOT_READ_BACK:
        t = rx.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def _int(spoken_digits: str) -> int:
    return int(to_digits(spoken_digits))


def freq_key(digits: str) -> str:
    """Clé de comparaison d'une fréquence : chiffres sans les zéros de fin (127.100 -> 1271)."""
    return digits.rstrip("0") or "0"


def extract(text_norm: str) -> dict[str, list[tuple]]:
    """Valeurs trouvées pour chaque élément (hors INDICATIF), sans doublons, dans l'ordre d'apparition."""
    t = strip_non_readback(text_norm)
    vals: dict[str, list[tuple]] = {e: [] for e in _KEYWORDS}
    vals["ROUTE"] = []

    def add(element: str, value: tuple) -> None:
        if value not in vals[element]:
            vals[element].append(value)

    for m in _RE["FL"].finditer(t):
        add("NIVEAU", ("FL", _int(m.group(1))))
    for rx in (_RE["ALT_FEET"], _RE["ALT_WORD"]):
        for m in rx.finditer(t):
            v = _int(m.group(1))
            if 500 <= v <= 20000 and v % 100 == 0:
                add("NIVEAU", ("ALT", v))
    for m in _RE["HDG"].finditer(t):
        add("CAP", (m.group(1) or m.group(2) or m.group(4), to_digits(m.group(3))))
    for m in _RE["TURN"].finditer(t):
        hdg = to_digits(m.group(2))
        if not any(v[1] == hdg for v in vals["CAP"]):
            add("CAP", (m.group(1), hdg))
    for rx in (_RE["SPD"], _RE["SPD_KT"], _RE["SPD_VERB"]):
        for m in rx.finditer(t):
            v = _int(m.group(1))
            if 60 <= v <= 400:
                add("VITESSE", (v,))
    for m in _RE["SQK"].finditer(t):
        add("TRANSPONDEUR", (to_digits(m.group(1)),))
    for m in _RE["QNH"].finditer(t):
        add("QNH", (to_digits(m.group(1)),))
    for m in _RE["FREQ_DEC"].finditer(t):
        digits = to_digits(m.group(1)) + to_digits(m.group(2))
        if digits[:2] in ("11", "12", "13"):
            add("FRÉQUENCE", (freq_key(digits),))
    for m in _RE["FREQ_CONTACT"].finditer(t):
        digits = to_digits(m.group(1))
        if digits[:2] in ("11", "12", "13"):
            add("FRÉQUENCE", (freq_key(digits),))
    for m in _RE["RWY"].finditer(t):
        side = {"centre": "center"}.get(m.group(2), m.group(2))
        add("PISTE", (to_digits(m.group(1)).lstrip("0") or "0", side))
    for m in _RE["ROUTE"].finditer(t):
        word = m.group(1)
        if word not in _ROUTE_STOP and word not in WORD_TO_DIGIT:
            add("ROUTE", (word,))
    return vals


def value_spoken(element: str, value: tuple) -> list[str]:
    """Formes prononcées possibles d'une valeur, pour la chercher sans son mot-clé."""
    if element == "NIVEAU":
        kind, v = value
        forms = [spoken(str(v))] + ([spoken(f"{v:03d}")] if kind == "FL" else [])
        return list(dict.fromkeys(forms))
    if element == "CAP":
        return [spoken(value[1])]
    if element == "VITESSE":
        return [spoken(str(value[0]))]
    if element in ("TRANSPONDEUR", "QNH", "PISTE"):
        return [spoken(value[0])]
    if element == "ROUTE":
        return [value[0]]
    return []


def _digit_runs(text_norm: str) -> list[str]:
    """Suites de chiffres d'un texte, "decimal" ignoré : "one two seven decimal one two five" -> ["127125"]."""
    runs, cur = [], ""
    for w in text_norm.split():
        if w in WORD_TO_DIGIT:
            cur += WORD_TO_DIGIT[w]
        elif w == "decimal" and cur:
            continue
        else:
            if cur:
                runs.append(cur)
            cur = ""
    if cur:
        runs.append(cur)
    return runs


def mentioned_without_keyword(text_norm: str, element: str, value: tuple, strict: bool = True) -> bool:
    """La valeur figure-t-elle dans le texte, même sans son mot-clé ?
    strict=True (comparaison clairance / collationnement) : pas collée à d'autres chiffres à gauche, ni sous le
    mot-clé d'un autre élément. strict=False (taux d'erreur de Whisper) : simple présence des chiffres."""
    toks = text_norm.split()
    if element == "FRÉQUENCE":
        key = value[0]
        keys = [key] + ([key[1:]] if key.startswith("1") and len(key) >= 5 else [])   # 133.285 dit "three three two eight five"
        return any(k in run for run in _digit_runs(text_norm) for k in keys)
    if element == "ROUTE":
        wp = value[0]
        return any(len(w) >= 3 and len(wp) >= 2 and (w.startswith(wp) or wp.startswith(w)) for w in toks)
    foreign = _ALL_KEYWORDS - _KEYWORDS.get(element, set())
    for target in value_spoken(element, value):
        tgt = target.split()
        n = len(tgt)
        for i in range(len(toks) - n + 1):
            if toks[i:i + n] != tgt:
                continue
            if strict and i > 0 and toks[i - 1] in WORD_TO_DIGIT:   # "two one zero" ne valide pas "one zero"
                continue
            if strict and (foreign & set(toks[max(0, i - 2):i]) or foreign & set(toks[i + n:i + n + 1])):
                continue
            return True
    return False


def _same(element: str, c: tuple, r: tuple) -> bool:
    if element == "NIVEAU":
        return c[1] == r[1]
    if element == "CAP":
        return c[1] == r[1] and (c[0] is None or r[0] == c[0])
    if element == "PISTE":
        return c[0] == r[0] and (c[1] is None or r[1] == c[1])
    if element == "ROUTE":        # un nom de point coupé en fin d'enregistrement compte comme le même
        return r[0].startswith(c[0]) or c[0].startswith(r[0])
    return c == r


def callsign(clearance_norm: str) -> list[str]:
    """Indicatif supposé : les mots du début de la clairance, avant la première instruction (6 au plus)."""
    out = []
    for w in clearance_norm.split():
        if w in _INSTRUCTION_WORDS or len(out) == 6:
            break
        out.append(w)
    return out


def _callsign_like(w: str) -> bool:
    return w in WORD_TO_DIGIT or w in NATO


def check_callsign(clearance_norm: str, readback_norm: str) -> str:
    """'ok', 'wrong' ou 'unknown', de façon prudente (indicatifs abrégés ou coupés fréquents) :
    'ok' si le collationnement partage un bigramme de l'indicatif ;
    'wrong' si ses lettres et chiffres d'indicatif sont ceux de la clairance dans un autre ordre
    (« four alpha bravo » -> « four bravo alpha ») ; 'unknown' sinon. Jamais 'missing'."""
    cs = [w for w in callsign(clearance_norm) if _callsign_like(w)]
    if len(cs) < 2:
        return "unknown"
    rb = readback_norm.split()
    cs_bigrams = {tuple(cs[i:i + 2]) for i in range(len(cs) - 1)}
    rb_bigrams = {tuple(rb[i:i + 2]) for i in range(len(rb) - 1)}
    if cs_bigrams & rb_bigrams:
        return "ok"
    run, best = [], []
    for w in rb:
        run = run + [w] if _callsign_like(w) else []
        if len(run) >= len(best):
            best = list(run)
    if len(best) >= 2 and sorted(best[-len(cs):]) == sorted(cs) and best[-len(cs):] != cs:
        return "wrong"
    return "unknown"


def compare(clearance_norm: str, readback_norm: str) -> dict[str, str]:
    """Verdict par élément présent dans la clairance : 'ok', 'missing' ou 'wrong'."""
    cv = extract(clearance_norm)
    rv = extract(readback_norm)
    verdicts: dict[str, str] = {}
    for element, c_values in cv.items():
        if not c_values:
            continue
        r_values = rv.get(element, [])
        worst = "ok"
        for c in c_values:
            if any(_same(element, c, r) for r in r_values):
                continue
            if element == "CAP" and any(c[1] == r[1] for r in r_values):
                worst = "wrong" if any(r[0] and c[0] and r[0] != c[0] for r in r_values if c[1] == r[1]) else (
                    "missing" if worst == "ok" else worst)       # sens du virage oublié : INCOMPLET (CAP)
                continue
            if element == "CAP" and c[0] is not None and mentioned_without_keyword(readback_norm, element, c):
                worst = "missing" if worst == "ok" else worst    # cap répété sans le sens du virage
                continue
            if mentioned_without_keyword(readback_norm, element, c):
                continue
            if r_values:
                worst = "wrong"
            elif worst == "ok":
                worst = "missing"
        verdicts[element] = worst
    cs = check_callsign(clearance_norm, readback_norm)
    if cs == "wrong":
        verdicts["INDICATIF"] = "wrong"
    return verdicts


def rule_decision(clearance: str, readback: str) -> tuple[str, list[str]]:
    """Baseline à règles : normalise, extrait, compare. Renvoie (statut, éléments en défaut)."""
    verdicts = compare(normalize(clearance), normalize(readback))
    wrong = [e for e, v in verdicts.items() if v == "wrong"]
    missing = [e for e, v in verdicts.items() if v == "missing"]
    if wrong:
        return "ERREUR", sorted(set(wrong + missing))
    if missing:
        return "INCOMPLET", sorted(missing)
    return "CORRECT", []
