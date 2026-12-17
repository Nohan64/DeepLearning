"""Évaluation (section 7) : baselines, cross-encodeur, Whisper, seuils, audit « collationnement seul ».

    python src/eval.py asr                                   # WER et taux d'erreur sur les éléments de Whisper
    python src/eval.py baselines --split val                 # règles et TF-IDF, référence et Whisper
    python src/eval.py thresholds --model-dir outputs/transformer/main     # τ_E choisi sur la validation
    python src/eval.py transformer --model-dir outputs/transformer/main --split val
    python src/eval.py readback-audit --model tfidf           # ou --model transformer --model-dir ...
    python src/eval.py baselines --split test --allow-test   # UNE fois, en fin de projet, modèle et seuils figés

Le test est fermé : il n'est lu qu'avec --allow-test, après vérification de son empreinte, et chaque lecture
est notée dans outputs/reports/test_evaluations.log (à citer dans le rapport si vous évaluez plusieurs fois).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import statistics
import subprocess
from collections import defaultdict
from pathlib import Path

import numpy as np

from common import (BASELINES_OUT, ELEMENTS, REPORTS, ROOT, STATUSES, TRANSFORMER_OUT, check_test_intact, labels,
                    load_json, load_split, load_team, pair_texts, read_jsonl, save_json)
from metrics import all_metrics, choose_thresholds, decide, plot_confusion, plot_pr_erreur


# --------------------------------------------------------------------------- jeux d'évaluation

def eval_sets(split: str, allow_test: bool) -> dict[str, list[dict]]:
    """{nom: lignes}. Validation enrichie (avec nos erreurs), ou test fourni + enregistrements de l'équipe."""
    if split == "test":
        if not allow_test:
            raise SystemExit("Le test est fermé : ajoutez --allow-test seulement pour l'évaluation finale, "
                             "modèle et seuils figés dans un commit tagué (section 3.4).")
        check_test_intact()
        log_test_use()
        sets = {"test": load_split("test")}
        team = load_team()
        if team:
            sets["team"] = team
        return sets
    return {split: load_split(split, enriched=True)}


def log_test_use() -> None:
    try:
        commit = subprocess.run(["git", "describe", "--tags", "--always", "--dirty"], cwd=ROOT,
                                capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = "inconnu"
    REPORTS.mkdir(parents=True, exist_ok=True)
    with open(REPORTS / "test_evaluations.log", "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now().isoformat(timespec='seconds')}  commit {commit or 'hors git'}\n")


def score(rows, status, elems) -> dict:
    """Métriques globales, puis par valeur du champ source (corpus, test_injected, mined, student_injected…)."""
    y, Y = labels(rows)
    res = all_metrics(y, status, Y, elems)
    by_source = defaultdict(list)
    for k, r in enumerate(rows):
        by_source[r.get("source", "?")].append(k)
    if len(by_source) > 1:
        res["by_source"] = {}
        for src, idx in sorted(by_source.items()):
            idx = np.array(idx)
            m = all_metrics(y[idx], status[idx], Y[idx], elems[idx])
            m["status"]["correct_count"] = int((y[idx] == status[idx]).sum())   # en effectifs (vraies erreurs)
            res["by_source"][src] = m
    return res


def versions_for(set_name: str):
    return ("whisper",) if set_name == "team" else ("ref", "whisper")


def summary_line(name: str, m: dict) -> str:
    s, e = m["status"], m["elements"]
    fmt = lambda v: "  –  " if v is None else f"{v:.3f}"
    return (f"{name:28s} F1 macro {fmt(s['f1_macro'])}  exact. {fmt(s['accuracy'])}  "
            f"rappel E {fmt(s['recall_ERREUR'])}  rappel I {fmt(s['recall_INCOMPLET'])}  "
            f"FA/100 {s['false_alarms_per_100_correct'] if s['false_alarms_per_100_correct'] is None else round(s['false_alarms_per_100_correct'], 1)}  "
            f"F1 µ élém. {fmt(e['f1_micro'])}")


def write_outputs(model_name: str, split: str, results: dict, out_dir: Path) -> None:
    """metrics_<split>.json dans le dossier du modèle, et mise à jour de outputs/reports/."""
    save_json(out_dir / f"metrics_{split}.json", results)
    report_path = REPORTS / "metrics.json"
    allm = load_json(report_path) if report_path.exists() else {}
    allm.setdefault(model_name, {})[split] = results
    save_json(report_path, allm)
    rows = []
    for set_version, m in results.items():
        for el, v in m["elements"]["per_element"].items():
            rows.append([model_name, split, set_version, el, v["support"],
                         "" if v["recall"] is None else round(v["recall"], 4), v["predicted"]])
        plot_confusion(m["status"]["confusion_matrix"], out_dir / f"confusion_{set_version}.png",
                       f"{model_name} · {set_version}")
    path = REPORTS / "element_report.csv"
    old = []
    if path.exists():
        with open(path, encoding="utf-8", newline="") as f:
            old = [r for r in csv.reader(f)][1:]
        old = [r for r in old if not (r[0] == model_name and r[1] == split)]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["modele", "split", "jeu", "element", "support", "rappel", "predits"])
        w.writerows(old + rows)


# --------------------------------------------------------------------------- commandes

def cmd_baselines(args) -> None:
    from baselines import RuleBaseline, TfidfBaseline
    models = {"regles": RuleBaseline(), "tfidf": TfidfBaseline.load(BASELINES_OUT / "tfidf.joblib")}
    for name, model in models.items():
        results = {}
        for set_name, rows in eval_sets(args.split, args.allow_test).items():
            for version in versions_for(set_name):
                pairs = [pair_texts(r, version) for r in rows]
                if name == "regles":
                    status, elems = model.predict(pairs)
                else:
                    status, elems = decide(*model.predict_proba(pairs))
                results[f"{set_name}_{version}"] = score(rows, status, elems)
                print(summary_line(f"{name} · {set_name} · {version}", results[f"{set_name}_{version}"]))
        out = BASELINES_OUT / name
        out.mkdir(parents=True, exist_ok=True)
        write_outputs(f"baseline_{name}", args.split, results, out)
    if args.split != "test":
        main_cm = load_json(REPORTS / "metrics.json")["baseline_tfidf"][args.split][f"{args.split}_whisper"]
        plot_confusion(main_cm["status"]["confusion_matrix"], REPORTS / "confusion_matrix.png",
                       f"TF-IDF · {args.split} · Whisper")


def cmd_transformer(args) -> None:
    from model import load_model, predict
    model_dir = Path(args.model_dir)
    model, tokenizer, meta = load_model(model_dir / "best")
    thr_path = model_dir / "thresholds.json"
    thresholds = load_json(thr_path) if thr_path.exists() else None
    print("seuils utilisés :", thresholds or "par défaut (classe la plus probable, éléments ≥ 0,5)")
    results = {}
    for set_name, rows in eval_sets(args.split, args.allow_test).items():
        for version in versions_for(set_name):
            P_s, P_e = predict(model, tokenizer, [pair_texts(r, version) for r in rows], meta["max_length"],
                               meta["readback_only"])
            status, elems = decide(P_s, P_e, thresholds)
            results[f"{set_name}_{version}"] = score(rows, status, elems)
            print(summary_line(f"transformer · {set_name} · {version}", results[f"{set_name}_{version}"]))
    write_outputs("transformer", args.split, results, model_dir)
    key = f"{args.split}_whisper" if args.split != "test" else "test_whisper"
    plot_confusion(results[key]["status"]["confusion_matrix"], REPORTS / "confusion_matrix.png",
                   f"Cross-encodeur · {key}")


def cmd_thresholds(args) -> None:
    """τ_E choisi sur la validation (Whisper, ce que voit le système en direct), puis figé."""
    model_dir = Path(args.model_dir)
    val_rows = {r["pair_id"]: r for r in load_split("val", enriched=True)}
    preds = [p for p in read_jsonl(model_dir / "val_predictions.jsonl") if p["version"] == "whisper"]
    P = np.array([[p["p_status"][s] for s in STATUSES] for p in preds])
    y = np.array([STATUSES.index(val_rows[p["pair_id"]]["status"]) for p in preds])
    chosen = choose_thresholds(P, y, budget=args.budget)
    chosen["budget_false_alarms_per_100_correct"] = args.budget
    chosen["tau_elements"] = {e: 0.5 for e in ELEMENTS}
    chosen["chosen_on"] = "validation, transcriptions Whisper"
    save_json(model_dir / "thresholds.json", chosen)
    plot_pr_erreur(P, y, chosen, REPORTS / "pr_curve_erreur_val.png")
    print(f"seuils : {chosen}")


def cmd_readback_audit(args) -> None:
    """Section 5.5 : le modèle sans clairance juge-t-il la version modifiée plus suspecte que l'original ?"""
    val = load_split("val", enriched=True)
    by_id = {r["pair_id"]: r for r in val}
    injected = [r for r in val if r.get("parent_pair_id") in by_id]
    if args.model == "tfidf":
        from baselines import TfidfBaseline
        clf = TfidfBaseline.load(BASELINES_OUT / "tfidf_readback_only.joblib")
        proba = lambda pairs: clf.predict_proba(pairs)[0]
        meta = {}
    else:
        from model import load_model, predict
        model, tokenizer, meta = load_model(Path(args.model_dir) / "best")
        if not meta.get("readback_only"):
            raise SystemExit("Ce modèle a vu la clairance : entraînez-le avec --readback-only.")
        proba = lambda pairs: predict(model, tokenizer, pairs, meta["max_length"], True)[0]
    out = {"model": args.model, "split": "val", "n_modified_pairs": len(injected)}
    for version in ("ref", "whisper"):
        p_mod = 1 - proba([pair_texts(r, version) for r in injected])[:, 0]            # 1 − P(CORRECT)
        p_orig = 1 - proba([pair_texts(by_id[r["parent_pair_id"]], version) for r in injected])[:, 0]
        frac = float(np.mean(p_mod > p_orig)) if len(injected) else None
        status, elems = decide(proba([pair_texts(r, version) for r in val]), np.zeros((len(val), len(ELEMENTS))))
        y, Y = labels(val)
        out[version] = {
            "share_modified_more_suspicious": frac,
            "mean_suspicion_modified": float(p_mod.mean()) if len(injected) else None,
            "mean_suspicion_original": float(p_orig.mean()) if len(injected) else None,
            "f1_macro_status_val": all_metrics(y, status, Y, elems)["status"]["f1_macro"],
        }
        print(f"{version:8s} version modifiée plus suspecte que l'original : "
              f"{'–' if frac is None else f'{100 * frac:.0f} %'} des {len(injected)} paires  "
              f"(F1 macro val du modèle sans clairance : {out[version]['f1_macro_status_val']:.3f})")
    out["reading"] = ("Proche de 50 % : pas d'empreinte nette. Nettement au-dessus : le générateur laisse une trace "
                      "que le modèle repère sans regarder la clairance ; la trouver et la corriger.")
    save_json(REPORTS / "readback_only_audit.json", out)


def cmd_asr(args) -> None:
    """WER de Whisper (jiwer) et taux d'erreur sur les éléments, par split, sur des textes normalisés."""
    import jiwer
    from extract import extract, mentioned_without_keyword
    from normalize import normalize
    results = {}
    for split in args.splits:
        rows = load_split(split)          # le test est vérifié avant lecture ; aucun modèle n'est évalué ici
        refs, hyps, per_turn = [], [], []
        missing, total = defaultdict(int), defaultdict(int)
        correct_pairs_changed = 0
        for r in rows:
            changed = False
            for turn in ("clearance", "readback"):
                ref = normalize(r[f"{turn}_ref"])
                hyp = normalize(r[f"{turn}_whisper"])
                if ref:
                    refs.append(ref)
                    hyps.append(hyp)
                    per_turn.append(jiwer.wer(ref, hyp))
                for element, values in extract(ref).items():
                    for v in values:
                        total[element] += 1
                        if not mentioned_without_keyword(hyp, element, v, strict=False):
                            missing[element] += 1
                            changed = changed or (turn == "readback")
            if r["status"] == "CORRECT" and r.get("source") == "corpus" and changed:
                correct_pairs_changed += 1
        n_total = sum(total.values())
        results[split] = {
            "wer_corpus": float(jiwer.wer(refs, hyps)),
            "wer_median_per_turn": float(statistics.median(per_turn)),
            "turns": len(refs),
            "element_error_rate": (sum(missing.values()) / n_total) if n_total else None,
            "element_error_rate_by_element": {e: missing[e] / total[e] for e in total if total[e]},
            "element_values": dict(total),
            "correct_pairs_with_value_lost_by_whisper": correct_pairs_changed,
        }
        res = results[split]
        print(f"{split:5s} WER {res['wer_corpus']:.3f} (médiane par tour {res['wer_median_per_turn']:.3f}), "
              f"taux d'erreur sur les éléments {res['element_error_rate']:.3f} sur {n_total} valeurs, "
              f"paires CORRECT dont Whisper perd une valeur : {correct_pairs_changed}")
    save_json(REPORTS / "asr_metrics.json", results)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("asr")
    a.add_argument("--splits", nargs="+", default=["train", "val", "test"])
    for name in ("baselines", "transformer"):
        p = sub.add_parser(name)
        p.add_argument("--split", default="val", choices=["val", "test"])
        p.add_argument("--allow-test", action="store_true")
        if name == "transformer":
            p.add_argument("--model-dir", default=str(TRANSFORMER_OUT / "main"))
    t = sub.add_parser("thresholds")
    t.add_argument("--model-dir", default=str(TRANSFORMER_OUT / "main"))
    t.add_argument("--budget", type=float, default=20.0, help="fausses alarmes tolérées pour 100 corrects")
    r = sub.add_parser("readback-audit")
    r.add_argument("--model", choices=["tfidf", "transformer"], default="tfidf")
    r.add_argument("--model-dir", default=str(TRANSFORMER_OUT / "readback_only"))
    args = ap.parse_args()
    {"asr": cmd_asr, "baselines": cmd_baselines, "transformer": cmd_transformer, "thresholds": cmd_thresholds,
     "readback-audit": cmd_readback_audit}[args.cmd](args)


if __name__ == "__main__":
    main()
