"""Même chaîne que run.sh, en Python : pour Windows sans bash.

    python run.py                  # chaîne complète, évaluation sur la validation
    python run.py --quick          # essai rapide du cross-encodeur (200 paires, 1 époque)
    python run.py --skip-transformer
    python run.py --final          # fin de projet seulement : ajoute l'évaluation sur le test
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def step(title: str, *args: str) -> None:
    print(f"\n== {title}", flush=True)
    env = dict(os.environ, PYTHONUTF8="1")
    code = subprocess.call([sys.executable, *args], cwd=ROOT, env=env)
    if code != 0:
        print(f"\nÉCHEC à l'étape : {title} (code {code})", flush=True)
        sys.exit(code)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--skip-transformer", action="store_true")
    ap.add_argument("--skip-audit", action="store_true")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--transformer-args", default="", help='ex. "--batch-size 8"')
    args = ap.parse_args()

    prefix = "quick_" if args.quick else ""
    model_dir = f"outputs/transformer/{prefix}main"
    rbo_dir = f"outputs/transformer/{prefix}readback_only"
    quick = ["--quick"] if args.quick else []
    extra = args.transformer_args.split()

    step("1. Jeu de base (téléchargé, test vérifié)", "src/get_base.py")
    step("2. Erreurs simulées dans train et val (graine fixée)", "src/inject_errors.py")
    step("3. Audit des fuites", "src/audit_leakage.py")
    if (ROOT / "data/team/labels.csv").exists():
        step("4. Enregistrements de l'équipe", "src/transcribe.py", "build")
    step("5. Whisper : WER et taux d'erreur sur les éléments", "src/eval.py", "asr")
    step("6. Baselines : entraînement", "src/train.py", "baselines")
    step("6. Baselines : évaluation", "src/eval.py", "baselines", "--split", "val")
    step("6. Audit « collationnement seul » (TF-IDF)", "src/eval.py", "readback-audit", "--model", "tfidf")
    if not args.skip_transformer:
        step("7. Cross-encodeur : entraînement", "src/train.py", "transformer", *quick, "--output-dir", model_dir, *extra)
        step("7. Seuils sur la validation", "src/eval.py", "thresholds", "--model-dir", model_dir)
        step("7. Cross-encodeur : évaluation", "src/eval.py", "transformer", "--model-dir", model_dir, "--split", "val")
        if not args.skip_audit:
            step("8. Audit « collationnement seul » : entraînement", "src/train.py", "transformer", "--readback-only",
                 *quick, "--output-dir", rbo_dir, *extra)
            step("8. Audit « collationnement seul » : mesure", "src/eval.py", "readback-audit", "--model",
                 "transformer", "--model-dir", rbo_dir)
    if args.final:
        step("9. Test final : baselines", "src/eval.py", "baselines", "--split", "test", "--allow-test")
        step("9. Test final : cross-encodeur", "src/eval.py", "transformer", "--model-dir", model_dir,
             "--split", "test", "--allow-test")
    print(f"\n== Terminé. Résultats dans outputs/reports/. Démo : python src/demo.py --model-dir {model_dir}")


if __name__ == "__main__":
    main()
