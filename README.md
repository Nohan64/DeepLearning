# READBACK : détecteur d'erreurs de collationnement

Projet de groupe du module de Deep Learning, ELISA Aerospace, 2026-2027.
Le système écoute une clairance du contrôleur et le collationnement du pilote, puis dit si ce collationnement
est CORRECT, INCOMPLET ou ERREUR, et quels éléments posent problème.
Sujet : dépôt de l'enseignant, `READBACK/Sujet_READBACK.pdf`.

Rendu au plus tard le **dimanche 10 janvier 2027 à 23 h 59**.

## Installation

```
pip install -r requirements.txt
```

Python 3.10 ou plus. Un GPU est conseillé pour le cross-encodeur et Whisper (Colab, ou un PC avec carte NVIDIA).

## Lancer la chaîne

```
bash run.sh                      # tout : données, audits, baselines, cross-encodeur, évaluation sur la validation
QUICK=1 bash run.sh              # essai rapide du cross-encodeur (200 paires, 1 époque) pour attraper les bugs
SKIP_TRANSFORMER=1 bash run.sh   # sans GPU : données, audits et baselines seulement
FINAL=1 bash run.sh              # fin de projet seulement : ajoute l'évaluation sur le test
```

Les mêmes étapes, une par une (sous Windows sans bash, par exemple) :

```
python src/get_base.py                    # télécharge le jeu de base dans data/base/, vérifie le test
python src/inject_errors.py               # erreurs simulées -> data/enriched/, outputs/reports/generator_report.md
python src/audit_leakage.py               # test intact, splits respectés, quasi-doublons
python src/eval.py asr                    # WER et taux d'erreur sur les éléments de Whisper
python src/train.py baselines             # TF-IDF + régression logistique (les règles n'apprennent rien)
python src/eval.py baselines --split val
python src/eval.py readback-audit --model tfidf
python src/train.py transformer --quick   # puis sans --quick pour l'entraînement complet
python src/eval.py thresholds             # τ_E choisi sur la validation, budget de 20 fausses alarmes / 100
python src/eval.py transformer --split val
python src/demo.py --text                 # démo au clavier ; sans --text : au micro
```

Sur Colab : `notebooks/colab_readback.ipynb` (GPU, Drive monté, checkpoints sur le Drive « Projet deep learning »).

## Le test est fermé

- Ni entraînement, ni réglage de seuil sur le test. `src/eval.py` refuse de le lire sans `--allow-test`.
- Son empreinte SHA-256 est vérifiée à chaque lecture (`src/common.py`).
- Avant l'évaluation finale : modèle et seuils figés dans un commit tagué (`v3.0-transformer`).
  Chaque lecture du test est notée dans `outputs/reports/test_evaluations.log` : une seconde évaluation
  doit être signalée dans le rapport, avec sa raison.

## Organisation du dépôt

```
run.sh                      enchaîne toute la chaîne
src/common.py               chemins, labels, lecture des fichiers ; pair_texts() = seule entrée des modèles
src/normalize.py            normalisation commune (chiffres prononcés, niner -> nine, minuscules)
src/extract.py              extraction et comparaison des éléments (baseline à règles, WER sur les éléments)
src/get_base.py             télécharge le jeu de base
src/inject_errors.py        générateur d'erreurs (graine fixée)
src/audit_leakage.py        audit des fuites
src/baselines.py            règles ; TF-IDF + régression logistique
src/model.py                cross-encodeur roberta-base, deux têtes
src/train.py                entraînement des baselines et du cross-encodeur
src/metrics.py              métriques, seuils de décision, figures
src/eval.py                 évaluation, seuils, audit « collationnement seul », Whisper
src/transcribe.py           Whisper sur l'audio de l'équipe -> data/team/team.jsonl
src/demo.py                 micro -> Whisper -> appariement -> modèle -> interface Gradio
src/whisper_readback.py     script fourni par l'enseignant, inchangé
data/base/                  jeu de base (téléchargé, non versionné)
data/enriched/              train et val enrichis
data/team/                  nos enregistrements : mode d'emploi dans data/team/README.md
outputs/reports/            métriques, rapport du générateur, audits, figures
```

Les gros fichiers (checkpoints, audio de l'équipe, vidéo) vont sur le Drive « Projet deep learning » :
ajouter ici les liens au moment du rendu.

## Où en est le projet

Version 0 (17 décembre) : la chaîne minimale tourne de bout en bout.

- Générateur : un seul type d'erreur, un chiffre changé dans un niveau de vol (185 paires en train, 31 en val).
  Les nouvelles valeurs sont tirées comme les vrais niveaux du corpus : sans cela, l'audit
  « collationnement seul » repérait le générateur.
- Baseline à règles et TF-IDF entraînées et évaluées sur la validation, référence et Whisper.
- Cross-encodeur : code testé sur un petit modèle hors ligne ; premier vrai entraînement roberta-base à lancer
  sur GPU (`QUICK=1 bash run.sh`, puis `bash run.sh`).
- Démo : logique d'appariement testée (délai de 10 s, transcription vide) ; interface à essayer au micro.

À faire ensuite (semaine 2) :

- [ ] Générateur : chiffres inversés, confusion d'éléments, côté de piste, indicatif proche (INDICATIF absent du
      train et de la val), omissions et « roger / wilco » ; viser 50 / 20 / 30 % et au moins 100 exemples par
      élément (50 pour QNH, TRANSPONDEUR, ROUTE) ; relire 20 paires par type.
- [ ] Baseline à règles : indicatif (compagnie + lettres et chiffres), autocorrections (« correction »).
- [ ] Premier entraînement complet du cross-encodeur sur 2 graines.
- [ ] Écrire et enregistrer les 150 à 300 paires de l'équipe (data/team/README.md).

## Données, licence et citation

Les paires viennent du corpus UWB-ATCC (version `Jzuluaga/uwb_atcc` sur Hugging Face), sous licence
CC BY-NC-SA 4.0 : usage non commercial, citation du corpus, partage dans les mêmes conditions.
Nos jeux enrichis sont distribués sous la même licence.

- J. Šmídl, J. Švec, D. Tihelka, J. Matoušek, J. Romportl, P. Ircing. « Air traffic control communication
  (ATCC) speech corpora and their use for ASR and TTS development ». Language Resources and Evaluation, 53(3),
  p. 449-464, 2019.
- J. Zuluaga-Gomez et al. « How Does Pre-trained Wav2Vec 2.0 Perform on Domain-Shifted ASR? An Extensive
  Benchmark on Air Traffic Control Communications ». IEEE Spoken Language Technology Workshop (SLT), 2022.

## Équipe

Hadi Al Serghani, Noé, Nohan.
