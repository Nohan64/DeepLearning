"""Enregistrements de l'équipe (section 5.3) : transcription Whisper puis construction de data/team/team.jsonl.

Organisation :
    data/team/audio/team-001_ctl.wav (contrôleur), data/team/audio/team-001_plt.wav (pilote), …  (un fichier = un tour)
                           (les noms p001_clairance.wav / p001_collationnement.wav marchent aussi)
    data/team/labels.csv   colonnes pair_id,status,elements,clearance_ref,readback_ref
                           (le texte écrit puis dit, et son label ; éléments séparés par « | »)

    python src/transcribe.py whisper     # GPU conseillé (Colab) -> data/team/transcriptions.jsonl
    python src/transcribe.py build       # -> data/team/team.jsonl (labels + transcriptions Whisper)

Mêmes modèle et réglages que le jeu de base, via le script fourni whisper_readback.py.
Ces paires ne servent JAMAIS à l'entraînement : second jeu de test et démo seulement.
On versionne transcriptions.jsonl, ce qui permet de relancer la chaîne sans refaire la transcription.
"""
from __future__ import annotations

import argparse
import csv
import re
import unicodedata
from pathlib import Path

from common import ELEMENTS, STATUSES, TEAM_DIR, read_jsonl, write_jsonl

AUDIO_DIR = TEAM_DIR / "audio"
LABELS = TEAM_DIR / "labels.csv"
TRANSCRIPTIONS = TEAM_DIR / "transcriptions.jsonl"
NAME = re.compile(r"(?P<pair>[^/\\]+?)_(?P<turn>clairance|collationnement|ctl|plt)\.\w+$", re.IGNORECASE)
TURN = {"ctl": "clairance", "plt": "collationnement", "clairance": "clairance", "collationnement": "collationnement"}


def _plain(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().upper().strip()


ELEMENT_BY_PLAIN = {_plain(e): e for e in ELEMENTS}


def plain_text(s: str) -> str:
    """Comme les transcriptions de référence du jeu de base : minuscules, sans ponctuation."""
    return " ".join(re.sub(r"[^\w\s]", " ", s.lower()).split())


def cmd_whisper(args) -> None:
    from whisper_readback import WhisperASR, AUDIO_EXT
    files = sorted(p for p in Path(args.audio_dir).rglob("*") if p.suffix.lower() in AUDIO_EXT)
    if not files:
        raise SystemExit(f"Aucun fichier audio dans {args.audio_dir}")
    asr = WhisperASR()
    rows = []
    for k, path in enumerate(files, 1):
        text = asr.transcribe_file(str(path))
        rows.append({"file": path.name, "whisper": text})
        print(f"[{k}/{len(files)}] {path.name}: {text}")
    write_jsonl(TRANSCRIPTIONS, rows)
    print(f"-> {TRANSCRIPTIONS}")


def cmd_build(args) -> None:
    if not LABELS.exists():
        raise SystemExit(f"{LABELS} introuvable (modèle : data/team/labels_template.csv)")
    whisper = {}
    for r in read_jsonl(TRANSCRIPTIONS) if TRANSCRIPTIONS.exists() else []:
        m = NAME.search(r["file"])
        if m:
            whisper[(m["pair"], TURN[m["turn"].lower()])] = r["whisper"]
    rows, problems = [], []
    with open(LABELS, encoding="utf-8-sig", newline="") as f:
        for line in csv.DictReader(f):
            pid = line["pair_id"].strip()
            status = _plain(line["status"])
            elements = [ELEMENT_BY_PLAIN.get(_plain(e)) for e in line["elements"].split("|") if e.strip()]
            if status not in STATUSES or None in elements:
                problems.append(f"{pid} : statut ou élément inconnu ({line['status']!r}, {line['elements']!r})")
                continue
            if (status == "CORRECT") != (not elements):
                problems.append(f"{pid} : une paire CORRECT n'a aucun élément, les autres en ont au moins un")
            missing = [t for t in ("clairance", "collationnement") if (pid, t) not in whisper]
            if missing:
                problems.append(f"{pid} : pas de transcription Whisper pour {', '.join(missing)}")
            tid = pid if pid.startswith("team-") else f"team-{pid}"
            rows.append({
                "pair_id": tid, "recording_id": tid, "split": "team", "source": "team",
                "clearance_ref": plain_text(line["clearance_ref"]),
                "readback_ref": plain_text(line["readback_ref"]),
                "clearance_whisper": whisper.get((pid, "clairance"), ""),
                "readback_whisper": whisper.get((pid, "collationnement"), ""),
                "status": status, "elements": elements,
                "segment_ids": [f"{pid}_clairance", f"{pid}_collationnement"],
            })
    write_jsonl(TEAM_DIR / "team.jsonl", rows)
    print(f"{len(rows)} paires -> {TEAM_DIR / 'team.jsonl'}")
    for p in problems:
        print("  à vérifier :", p)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("whisper")
    w.add_argument("--audio-dir", default=str(AUDIO_DIR))
    sub.add_parser("build")
    args = ap.parse_args()
    {"whisper": cmd_whisper, "build": cmd_build}[args.cmd](args)


if __name__ == "__main__":
    main()
