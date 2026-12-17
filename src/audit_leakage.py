"""Audit des fuites de données (section 5.5) : à relancer après chaque génération.

    python src/audit_leakage.py

Vérifie :
 1. le test est identique au fichier fourni (SHA-256) ;
 2. chaque paire modifiée est dans le split de sa paire d'origine, et aucune n'est dans le test ;
 3. aucun texte quasi identique n'apparaît dans deux splits, pour ce que nous ajoutons
    (paires modifiées, enregistrements de l'équipe). Les quasi-doublons du jeu de base sont seulement comptés :
    le découpage de l'enseignant est fait par enregistrement et nous n'y touchons pas.
Écrit outputs/reports/leakage_audit.json et s'arrête avec un code d'erreur si un contrôle bloquant échoue.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from common import BASE_DIR, ENRICHED_DIR, REPORTS, check_test_intact, load_team, read_jsonl, save_json
from normalize import normalize

NEAR_DUP = 0.98   # textes courts et formulaires : 0,95 confond deux indicatifs proches


def pair_key(row: dict) -> str:
    return normalize(row["clearance_ref"]) + " || " + normalize(row["readback_ref"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--threshold", type=float, default=NEAR_DUP, help="similarité cosinus d'un quasi-doublon")
    args = ap.parse_args()

    report: dict = {"checks": {}}
    failures = []

    # 1. test intact
    report["checks"]["test_sha256"] = check_test_intact()

    # 2. paires modifiées dans le split de leur paire d'origine
    base = {s: read_jsonl(BASE_DIR / f"{s}.jsonl") for s in ("train", "val", "test")}
    split_of = {r["pair_id"]: s for s, rows in base.items() for r in rows}
    enriched = {s: read_jsonl(ENRICHED_DIR / f"{s}.jsonl") for s in ("train", "val")
                if (ENRICHED_DIR / f"{s}.jsonl").exists()}
    bad_split, unknown_parent, in_test = [], [], []
    for s, rows in enriched.items():
        for r in rows:
            parent = r.get("parent_pair_id")
            if not parent:
                continue
            if parent not in split_of:
                unknown_parent.append(r["pair_id"])
            elif split_of[parent] == "test":
                in_test.append(r["pair_id"])
            elif split_of[parent] != s or r["split"] != s:
                bad_split.append(r["pair_id"])
    report["checks"]["injected_pairs"] = sum(1 for rows in enriched.values() for r in rows if r.get("parent_pair_id"))
    report["checks"]["injected_in_wrong_split"] = bad_split
    report["checks"]["injected_unknown_parent"] = unknown_parent
    report["checks"]["injected_from_test"] = in_test
    if bad_split or unknown_parent or in_test:
        failures.append("paires modifiées hors du split de leur paire d'origine")

    # 3. quasi-doublons entre splits
    rows, tags = [], []
    for s in ("train", "val"):
        for r in enriched.get(s, base[s]):
            rows.append(r)
            tags.append((s, "injected" if r.get("parent_pair_id") else "base"))
    for r in base["test"]:
        rows.append(r)
        tags.append(("test", "base"))
    for r in load_team():
        rows.append(r)
        tags.append(("team", "team"))
    texts = [pair_key(r) for r in rows]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit(texts)
    X = vec.transform(texts)
    split_arr = np.array([t[0] for t in tags])
    kind_arr = np.array([t[1] for t in tags])

    def near_dups(query_mask):
        """Paires (i, j) de splits différents, i dans query_mask, similarité ≥ seuil."""
        out = []
        q_idx = np.where(query_mask)[0]
        if len(q_idx) == 0:
            return out
        sims = (X[q_idx] @ X.T).tocsr()
        for a, i in enumerate(q_idx):
            row = sims.getrow(a)
            for j, v in zip(row.indices, row.data):
                if v >= args.threshold and split_arr[j] != split_arr[i]:
                    out.append((int(i), int(j), float(v)))
        return out

    # Une paire modifiée ne diffère de sa paire d'origine que par une valeur : si l'origine était déjà
    # aussi proche d'une paire d'un autre split (même indicatif dans un autre enregistrement), ce n'est pas
    # nous qui avons créé la ressemblance. On ne retient que ce que la modification a rapproché.
    index = {r["pair_id"]: k for k, r in enumerate(rows)}
    ours_list, inherited = [], 0
    for i, j, v in near_dups(kind_arr != "base"):
        parent = rows[i].get("parent_pair_id")
        if parent in index:
            parent_sim = float((X[index[parent]] @ X[j].T).toarray()[0, 0])
            if v <= parent_sim + 0.02:
                inherited += 1
                continue
        ours_list.append({"pair": rows[i]["pair_id"], "split": split_arr[i], "other": rows[j]["pair_id"],
                          "other_split": split_arr[j], "similarity": round(v, 3)})
    report["checks"]["near_duplicates_ours"] = ours_list
    report["checks"]["near_duplicates_inherited_from_parent"] = inherited
    base_dups = near_dups((kind_arr == "base") & (split_arr == "test"))
    report["info"] = {
        "near_duplicate_threshold": args.threshold,
        "base_test_vs_train_val_near_duplicates": len(base_dups),
        "note": "quasi-doublons du jeu de base : phraséologie répétitive, découpage de l'enseignant, non bloquant",
        "pairs_per_split": dict(Counter(split_arr.tolist())),
    }
    if ours_list:
        failures.append("textes quasi identiques entre splits dans ce que nous ajoutons")

    report["status"] = "ÉCHEC" if failures else "OK"
    report["failures"] = failures
    save_json(REPORTS / "leakage_audit.json", report)
    print(f"test intact : {report['checks']['test_sha256'][:12]}…")
    print(f"paires modifiées : {report['checks']['injected_pairs']}, hors de leur split : {len(bad_split)}, "
          f"parent inconnu : {len(unknown_parent)}, venant du test : {len(in_test)}")
    print(f"quasi-doublons entre splits créés par nos ajouts : {len(ours_list)} "
          f"(hérités de la paire d'origine : {inherited} ; jeu de base, test contre train/val : "
          f"{len(base_dups)}, pour information)")
    print(f"audit : {report['status']}  ->  {REPORTS / 'leakage_audit.json'}")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
