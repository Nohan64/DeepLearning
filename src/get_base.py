"""Télécharge le jeu de base (train, val, test) dans data/base/ et vérifie l'empreinte du test.

    python src/get_base.py                  # depuis le dépôt de l'enseignant
    python src/get_base.py --from-dir CHEMIN # copie locale (dossier READBACK/data du dépôt de l'enseignant)

Le jeu de base n'est pas versionné : ce script le recrée à l'identique.
"""
from __future__ import annotations

import argparse
import shutil
import urllib.request
from collections import Counter
from pathlib import Path

from common import BASE_DIR, BASE_URL, SPLITS, check_test_intact, read_jsonl


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-dir", type=Path, help="copier depuis un dossier local au lieu de télécharger")
    ap.add_argument("--force", action="store_true", help="retélécharger même si les fichiers existent")
    args = ap.parse_args()

    BASE_DIR.mkdir(parents=True, exist_ok=True)
    for split in SPLITS:
        dest = BASE_DIR / f"{split}.jsonl"
        if dest.exists() and not args.force:
            print(f"{dest.name} déjà présent")
            continue
        if args.from_dir:
            shutil.copyfile(args.from_dir / f"{split}.jsonl", dest)
            print(f"{dest.name} copié depuis {args.from_dir}")
        else:
            url = f"{BASE_URL}/{split}.jsonl"
            print(f"téléchargement de {url}")
            with urllib.request.urlopen(url, timeout=60) as resp, open(dest, "wb") as out:
                shutil.copyfileobj(resp, out)

    digest = check_test_intact()
    print(f"test intact (SHA-256 {digest[:12]}…)")
    for split in SPLITS:
        rows = read_jsonl(BASE_DIR / f"{split}.jsonl")
        counts = Counter(r["status"] for r in rows)
        print(f"{split:5s} {len(rows):5d} paires  " + "  ".join(f"{k} {v}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    main()
