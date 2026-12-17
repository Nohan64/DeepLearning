"""Générateur d'erreurs simulées sur train et val (v0 : chiffre changé sur niveau de vol)."""
import random
import re
from collections import Counter, defaultdict

from common import ENRICHED_DIR, REPORTS, SEED, load_split, write_jsonl
from extract import extract
from normalize import DIGIT_WORDS, VARIANTS, WORD_TO_DIGIT, normalize

CONFUSABLE = {
    "0": "4", "1": "79", "2": "3", "3": "28", "4": "50",
    "5": "94", "6": "7", "7": "16", "8": "3", "9": "51",
}
WORD_FORMS = {
    str(i): [w] + [v for v, base in VARIANTS.items() if base == w]
    for i, w in enumerate(DIGIT_WORDS)
}
SEPARATORS = r"[\s,\-]*"
LEVEL_FREQ = Counter()


class Skip(Exception):
    pass


def level_frequencies(rows):
    freq = Counter()
    for r in rows:
        if r["source"] == "corpus":
            for kind, v in extract(normalize(r["readback_ref"]))["NIVEAU"]:
                if kind == "FL":
                    freq[v] += 1
    return freq


def pick_level(digits, forbidden, rng):
    candidates, weights = [], []
    for pos in range(len(digits) - 1):
        for d in "0123456789":
            if d == digits[pos]:
                continue
            value = int(digits[:pos] + d + digits[pos + 1:])
            if not 10 <= value <= 450 or value in forbidden:
                continue
            w = (LEVEL_FREQ[value] + 0.5) * (2.0 if d in CONFUSABLE[digits[pos]] else 1.0)
            candidates.append((pos, d))
            weights.append(w)
    if not candidates:
        raise Skip("pas de valeur plausible")
    return rng.choices(candidates, weights=weights, k=1)[0]


def find_value_whisper(text, digits):
    found = []
    rx_digits = re.compile(r"(?<!\d)" + SEPARATORS.join(f"({d})" for d in digits) + r"(?!\d)")
    for m in rx_digits.finditer(text):
        found.append([(m.start(k), m.end(k), "digit") for k in range(1, len(digits) + 1)])
    words = [r"\b(" + "|".join(WORD_FORMS[d]) + r")\b" for d in digits]
    rx_words = re.compile(r"[\s,\-]+".join(words), re.IGNORECASE)
    for m in rx_words.finditer(text):
        found.append([(m.start(k), m.end(k), "word") for k in range(1, len(digits) + 1)])
    return found


def replace_whisper(text, occurrence, pos, digit):
    s, e, form = occurrence[pos]
    old = text[s:e]
    if form == "digit":
        new = digit
    else:
        word = DIGIT_WORDS[int(digit)]
        if old.isupper() and len(old) > 1:
            new = word.upper()
        elif old[:1].isupper():
            new = word.capitalize()
        else:
            new = word
    return text[:s] + new + text[e:]


def inject_level_digit(row, rng):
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
    if digits[-1] != "0":
        raise Skip("niveau qui ne finit pas par 0")

    clearance_levels = {v[1] for v in extract(normalize(row["clearance_ref"]))["NIVEAU"] if v[0] == "FL"}
    if int(digits) not in clearance_levels:
        raise Skip("niveau absent de la clairance")

    rb_w = row["readback_whisper"]
    occurrences = find_value_whisper(rb_w, digits)
    if not occurrences:
        raise Skip("Whisper n'a pas reconnu le niveau")
    if len(occurrences) > 1:
        tagged = [
            o for o in occurrences
            if re.search(r"(level|fl|flight)\W*$", rb_w[max(0, o[0][0] - 16):o[0][0]].lower())
        ]
        if len(tagged) != 1:
            raise Skip("niveau ambigu dans Whisper")
        occurrences = tagged

    pos, d = pick_level(digits, clearance_levels, rng)
    new_rb = list(rb)
    new_rb[idx[pos]] = DIGIT_WORDS[int(d)]

    return {
        "pair_id": None,
        "parent_pair_id": row["pair_id"],
        "recording_id": row["recording_id"],
        "split": row["split"],
        "source": "student_injected",
        "clearance_ref": row["clearance_ref"],
        "readback_ref": " ".join(new_rb),
        "clearance_whisper": row["clearance_whisper"],
        "readback_whisper": replace_whisper(rb_w, occurrences[0], pos, d),
        "status": "ERREUR",
        "elements": ["NIVEAU"],
        "segment_ids": row["segment_ids"],
        "error_type": "chiffre_change",
    }


INJECTORS = {
    "chiffre_change_niveau": (inject_level_digit, "NIVEAU"),
}


def run(splits=("train", "val"), seed=SEED, max_per_parent=1):
    rng = random.Random(seed)
    LEVEL_FREQ.clear()
    LEVEL_FREQ.update(level_frequencies(load_split("train")))

    stats = defaultdict(Counter)
    skips = defaultdict(Counter)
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
def write_report(enriched, stats, skips, examples, rng):
    lines = ["# Rapport générateur d'erreurs", ""]
    for name, (_fn, element) in INJECTORS.items():
        counts = ", ".join(f"{s}={stats[s][name]}" for s in enriched)
        lines.append(f"- {name} ({element}) : {counts}")

    lines.append("\n## Statuts")
    for split, rows in enriched.items():
        c = Counter(r["status"] for r in rows)
        n = len(rows)
        detail = ", ".join(f"{s} {c[s]} ({100 * c[s] / n:.0f}%)" for s in ("CORRECT", "INCOMPLET", "ERREUR"))
        lines.append(f"- {split} ({n}) : {detail}")

    lines.append("\n## Rejets")
    for name, counter in skips.items():
        lines.append(f"- {name} : " + ", ".join(f"{why} ({n})" for why, n in counter.most_common()))

    lines.append("\n## Échantillon (20 paires)")
    for parent, out in rng.sample(examples, min(20, len(examples))):
        lines.append(
            f"\n**{out['pair_id']}** ({out['split']})\n"
            f"- ctl: {parent['clearance_ref']} | {parent['clearance_whisper']}\n"
            f"- ref: {parent['readback_ref']} -> {out['readback_ref']}\n"
            f"- wsp: {parent['readback_whisper']} -> {out['readback_whisper']}"
        )

    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "generator_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    enriched = run(seed=SEED, max_per_parent=1)
    for split, rows in enriched.items():
        c = Counter(r["status"] for r in rows)
        print(f"{split}: {len(rows)} paires | " + " ".join(f"{k}={v}" for k, v in sorted(c.items())))
    print(f"rapport : {REPORTS / 'generator_report.md'}")
