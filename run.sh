#!/usr/bin/env bash
# Enchaîne toute la chaîne READBACK (section 9.3 du sujet) :
#   jeu de base -> erreurs simulées -> audit -> baselines -> cross-encodeur -> seuils -> évaluation.
#
#   bash run.sh                     # chaîne complète, évaluation sur la validation (le test reste fermé)
#   QUICK=1 bash run.sh             # essai rapide du cross-encodeur : 200 paires, 1 époque
#   SKIP_TRANSFORMER=1 bash run.sh  # sans GPU : données, audits, baselines seulement
#   FINAL=1 bash run.sh             # fin de projet : ajoute l'évaluation sur le test (modèle et seuils figés,
#                                   # commit tagué avant ; chaque lecture du test est notée dans outputs/reports)
# Variables : PYTHON, MODEL_DIR, RBO_DIR, TRANSFORMER_ARGS (ex. "--model-name roberta-base --batch-size 8")
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONUTF8=1   # accents dans la console Windows

PY=${PYTHON:-$(command -v python3 || command -v python)}
TRANSFORMER_ARGS=${TRANSFORMER_ARGS:-}
QUICK_FLAG=""
PREFIX=""
if [ "${QUICK:-0}" = "1" ]; then QUICK_FLAG="--quick"; PREFIX="quick_"; fi
# l'essai rapide a ses propres dossiers : l'entraînement complet ne doit pas reprendre ses checkpoints
MODEL_DIR=${MODEL_DIR:-outputs/transformer/${PREFIX}main}
RBO_DIR=${RBO_DIR:-outputs/transformer/${PREFIX}readback_only}

echo "== 1. Jeu de base (téléchargé, test vérifié)"
$PY src/get_base.py

echo "== 2. Erreurs simulées dans train et val (graine fixée)"
$PY src/inject_errors.py

echo "== 3. Audit des fuites"
$PY src/audit_leakage.py

if [ -f data/team/labels.csv ]; then
  echo "== 4. Enregistrements de l'équipe (transcriptions fournies dans data/team/transcriptions.jsonl)"
  $PY src/transcribe.py build
fi

echo "== 5. Whisper : WER et taux d'erreur sur les éléments"
$PY src/eval.py asr

echo "== 6. Baselines"
$PY src/train.py baselines
$PY src/eval.py baselines --split val
$PY src/eval.py readback-audit --model tfidf

if [ "${SKIP_TRANSFORMER:-0}" != "1" ]; then
  echo "== 7. Cross-encodeur"
  # shellcheck disable=SC2086
  $PY src/train.py transformer $QUICK_FLAG --output-dir "$MODEL_DIR" $TRANSFORMER_ARGS
  $PY src/eval.py thresholds --model-dir "$MODEL_DIR"
  $PY src/eval.py transformer --model-dir "$MODEL_DIR" --split val

  if [ "${SKIP_AUDIT:-0}" != "1" ]; then
    echo "== 8. Audit « collationnement seul » (même modèle, sans la clairance)"
    # shellcheck disable=SC2086
    $PY src/train.py transformer --readback-only $QUICK_FLAG --output-dir "$RBO_DIR" $TRANSFORMER_ARGS
    $PY src/eval.py readback-audit --model transformer --model-dir "$RBO_DIR"
  fi
fi

if [ "${FINAL:-0}" = "1" ]; then
  echo "== 9. Évaluation finale sur le test fourni et les enregistrements de l'équipe"
  $PY src/eval.py baselines --split test --allow-test
  $PY src/eval.py transformer --model-dir "$MODEL_DIR" --split test --allow-test
fi

echo "== Terminé. Résultats dans outputs/reports/. Démo : $PY src/demo.py --model-dir $MODEL_DIR"
