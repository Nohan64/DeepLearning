"""Générateur d'erreurs simulées (section 5.1). Version 0 : un seul type, un chiffre changé dans un niveau de vol.

    python src/inject_errors.py            # écrit data/enriched/{train,val}.jsonl et outputs/reports/generator_report.md

Règles du sujet appliquées :
 1. seul le collationnement est modifié, jamais la clairance ;
 2. la même modification est faite dans la référence et dans Whisper ; si Whisper n'a pas reconnu la valeur,
    la paire est laissée de côté ;
 3. la valeur est réécrite au format de Whisper dans cette transcription (chiffres ou mots, casse, séparateurs) ;
 4. valeurs plausibles : niveau de vol par pas de 10, entre 10 et 450 ;
 5. chaque paire modifiée garde parent_pair_id et le split de sa paire d'origine ;
 6. rien n'est injecté dans le test.
Le chiffre changé n'est jamais le dernier (toujours 0 pour un niveau de vol). La nouvelle valeur est tirée parmi
celles qui diffèrent d'un seul chiffre, avec un poids égal à sa fréquence dans les vrais collationnements du train
(plus un petit lissage), doublé si les deux chiffres se confondent à l'oreille. Sans cela, les niveaux fabriqués
(170, 390, 210…) ne ressemblent pas aux vrais (340, 290, 160…) et l'audit « collationnement seul » repère le
générateur (essai du 17 décembre : 84 % des versions modifiées jugées plus suspectes, contre 50 % attendus).

Pour ajouter un type d'erreur : écrire une fonction comme `inject_level_digit` et l'ajouter à INJECTORS.
"""
from __future__ import annotations

import argparse
import random
import re
from collections import Counter, defaultdict

from common import ENRICHED_DIR, REPORTS, SEED, load_split, write_jsonl
from extract import extract
from normalize import DIGIT_WORDS, VARIANTS, WORD_TO_DIGIT, normalize

# chiffres qui se confondent à l'oreille (radio, accents) : tirés avec une probabilité de 0,7
CONFUSABLE = {"0": "4", "1": "79", "2": "3", "3": "28", "4": "50", "5": "94", "6": "7", "7": "16",
              "8": "3", "9": "51"}
WORD_FORMS = {d: [w] + [v for v, base in VARIANTS.items() if base == w] for d, w in
              ((str(i), w) for i, w in enumerate(DIGIT_WORDS))}
SEPARATORS = r"[\s,\-]*"


class Skip(Exception):
    """La paire ne peut pas recevoir cette erreur ; le message dit pourquoi (statistiques du générateur)."""


# fréquence des niveaux de vol dans les vrais collationnements du train (remplie par run())
LEVEL_FREQ: Counter = Counter()


def level_frequencies(rows) -> Counter:
    freq = Counter()
    for r in rows:
        if r["source"] == "corpus":
            for kind, v in extract(normalize(r["readback_ref"]))["NIVEAU"]:
                if kind == "FL":
                    freq[v] += 1
    return freq


def pick_level(digits: str, forbidden: set, rng: random.Random):
    """Nouvelle valeur qui diffère d'un chiffre (jamais le dernier), tirée comme les vrais niveaux."""
    candidates, weights = [], []
    for pos in range(len(digits) - 1):
        for d in "0123456789":
            if d == digits[pos]:
                continue
            new = digits[:pos] + d + digits[pos + 1:]
            value = int(new)
            if not 10 <= value <= 450 or value in forbidden:
                continue
            w = (LEVEL_FREQ[value] + 0.5) * (2.0 if d in CONFUSABLE[digits[pos]] else 1.0)
            candidates.append((pos, d))
            weights.append(w)
    if not candidates:
        raise Skip("pas de valeur plausible")
    return rng.choices(candidates, weights=weights, k=1)[0]


def _case_like(word: str, model: str) -> str:
    if model.isupper() and len(model) > 1:
        return word.upper()
    if model[:1].isupper():
        return word.capitalize()
    return word


def find_value_whisper(text: str, digits: str) -> list[list[tuple[int, int, str]]]:
    """Occurrences de la valeur dans une transcription Whisper brute, en chiffres ("340", "3-4-0", "FL340")
    ou en mots ("three four zero", "Three, four, zero"). Chaque occurrence = liste de (début, fin, forme)
    par chiffre, forme valant 'digit' ou 'word'."""
    found = []
    rx_digits = re.compile(r"(?<!\d)" + SEPARATORS.join(f"({d})" for d in digits) + r"(?!\d)")
    for m in rx_digits.finditer(text):
        found.append([(m.start(k), m.end(k), "digit") for k in range(1, len(digits) + 1)])
    words = [r"\b(" + "|".join(WORD_FORMS[d]) + r")\b" for d in digits]
    rx_words = re.compile(r"[\s,\-]+".join(words), re.IGNORECASE)
    for m in rx_words.finditer(text):
        found.append([(m.start(k), m.end(k), "word") for k in range(1, len(digits) + 1)])
    return found


def _level_context(text: str, start: int) -> bool:
    before = text[max(0, start - 16):start].lower()
    return bool(re.search(r"(level|fl|flight)\W*$", before))


def replace_whisper(text: str, occurrence: list[tuple[int, int, str]], pos: int, digit: str) -> str:
    s, e, form = occurrence[pos]
    old = text[s:e]
    new = digit if form == "digit" else _case_like(DIGIT_WORDS[int(digit)], old)
    return text[:s] + new + text[e:]


def inject_level_digit(row: dict, rng: random.Random) -> dict:
    """Chiffre changé dans le niveau de vol collationné : « three four zero » -> « three five zero »."""
    rb = row["readback_ref"].split()
    spots = []
    for i, w in enumerate(rb):
        if w != "level":
            continue
        j = i + 1
        while j < len(rb) and rb[j] in WORD_TO_DIGIT and j - i <= 3:
            j += 1
        if 2 <= j - i - 1 <= 3:
            spots.append(list(range(i + 1, j)))
    if not spots:
        raise Skip("pas de niveau de vol dans le collationnement")
    if len(spots) > 1:
        raise Skip("plusieurs niveaux dans le collationnement")
    idx = spots[0]
    digits = "".join(WORD_TO_DIGIT[rb[k]] for k in idx)
    value = int(digits)
    if digits[-1] != "0":
        raise Skip("niveau de vol qui ne finit pas par 0")
    clearance_levels = {v[1] for v in extract(normalize(row["clearance_ref"]))["NIVEAU"] if v[0] == "FL"}
    if value not in clearance_levels:
        raise Skip("niveau collationné absent de la clairance")

    occurrences = find_value_whisper(row["readback_whisper"], digits)
    if not occurrences:
        raise Skip("Whisper n'a pas reconnu le niveau")
    if len(occurrences) > 1:
        tagged = [o for o in occurrences if _level_context(row["readback_whisper"], o[0][0])]
        if len(tagged) != 1:
            raise Skip("niveau ambigu dans Whisper")
        occurrences = tagged
    occ = occurrences[0]

    pos, d = pick_level(digits, clearance_levels, rng)

    new_rb = list(rb)
    new_rb[idx[pos]] = DIGIT_WORDS[int(d)]
    out = {
        "pair_id": None,
        "parent_pair_id": row["pair_id"],
        "recording_id": row["recording_id"],
        "split": row["split"],
        "source": "student_injected",
        "clearance_ref": row["clearance_ref"],
        "readback_ref": " ".join(new_rb),
        "clearance_whisper": row["clearance_whisper"],
        "readback_whisper": replace_whisper(row["readback_whisper"], occ, pos, d),
        "status": "ERREUR",
        "elements": ["NIVEAU"],
        "segment_ids": row["segment_ids"],
        "error_type": "chiffre_change",
    }
    return out


# type d'erreur -> (fonction, élément visé)
INJECTORS = {
    "chiffre_change_niveau": (inject_level_digit, "NIVEAU"),
}


def run(splits=("train", "val"), seed: int = SEED, max_per_parent: int = 1):
    rng = random.Random(seed)
    LEVEL_FREQ.clear()
    LEVEL_FREQ.update(level_frequencies(load_split("train")))
    stats = defaultdict(Counter)            # (split) -> Counter(type)
    skips = defaultdict(Counter)            # (type) -> Counter(raison)
    examples = []
    enriched = {}
    for split in splits:
        base = load_split(split)
        new_rows = []
        for row in base:
            if row["status"] != "CORRECT" or row["source"] != "corpus":
                continue
            made = 0
            for name, (fn, _element) in INJECTORS.items():
                if made >= max_per_parent:
                    break
                try:
                    out = fn(row, rng)
                except Skip as why:
                    skips[name][str(why)] += 1
                    continue
                made += 1
                out["pair_id"] = f"{row['pair_id']}_e{made}"
                new_rows.append(out)
                stats[split][name] += 1
                examples.append((row, out))
        enriched[split] = base + new_rows
        write_jsonl(ENRICHED_DIR / f"{split}.jsonl", enriched[split])
    write_report(enriched, stats, skips, examples, rng)
    return enriched


def write_report(enriched, stats, skips, examples, rng) -> None:
    lines = ["# Rapport du générateur d'erreurs", "",
             "Généré par `src/inject_errors.py` (graine fixée). Version 0 : un seul type d'erreur.", "",
             "## Paires modifiées par type et par split", "",
             "| Type | Élément | " + " | ".join(enriched) + " |", "|---|---|" + "---|" * len(enriched)]
    for name, (_fn, element) in INJECTORS.items():
        lines.append(f"| {name} | {element} | " + " | ".join(str(stats[s][name]) for s in enriched) + " |")
    lines += ["", "## Répartition des statuts après enrichissement", "",
              "| Split | Paires | CORRECT | INCOMPLET | ERREUR |", "|---|---|---|---|---|"]
    for split, rows in enriched.items():
        c = Counter(r["status"] for r in rows)
        n = len(rows)
        lines.append(f"| {split} | {n} | " + " | ".join(
            f"{c[s]} ({100 * c[s] / n:.0f} %)" for s in ("CORRECT", "INCOMPLET", "ERREUR")) + " |")
    lines += ["", "Cible du sujet (section 5.2) : environ 50 % CORRECT, 20 % INCOMPLET, 30 % ERREUR.", "",
              "## Exemples par élément en défaut (train + val)", "", "| Élément | " + " | ".join(enriched) + " |",
              "|---|" + "---|" * len(enriched)]
    for element in sorted({e for rows in enriched.values() for r in rows for e in r["elements"]}):
        lines.append(f"| {element} | " + " | ".join(
            str(sum(element in r["elements"] for r in rows)) for rows in enriched.values()) + " |")
    lines += ["", "## Paires écartées et pourquoi", ""]
    for name, counter in skips.items():
        lines.append(f"- {name} : " + ", ".join(f"{why} ({n})" for why, n in counter.most_common()))
    lines += ["", "## 20 paires tirées au hasard, à relire à la main", ""]
    for parent, out in rng.sample(examples, min(20, len(examples))):
        lines += [f"**{out['pair_id']}** ({out['split']}, {out['error_type']})", "",
                  f"- clairance réf : {parent['clearance_ref']}",
                  f"- collationnement réf : {parent['readback_ref']}  →  {out['readback_ref']}",
                  f"- clairance Whisper : {parent['clearance_whisper']}",
                  f"- collationnement Whisper : {parent['readback_whisper']}  →  {out['readback_whisper']}", ""]
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "generator_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--max-per-parent", type=int, default=1, help="variantes au plus par paire d'origine (5 max)")
    args = ap.parse_args()
    enriched = run(seed=args.seed, max_per_parent=min(args.max_per_parent, 5))
    for split, rows in enriched.items():
        c = Counter(r["status"] for r in rows)
        print(f"{split}: {len(rows)} paires  " + "  ".join(f"{k} {v}" for k, v in sorted(c.items())))
    print(f"rapport : {REPORTS / 'generator_report.md'}")


if __name__ == "__main__":
    main()
