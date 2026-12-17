# Enregistrements de l'équipe (section 5.3)

150 à 300 paires écrites puis dites par nous trois. Elles forment le second jeu de test (voix et micros jamais vus)
et servent à la démo. **Elles ne servent jamais à l'entraînement.**

## 1. Écrire les paires

Dans `labels.csv` (partir de `labels_template.csv`), une ligne par paire :

| Colonne | Contenu |
|---|---|
| `pair_id` | `p001`, `p002`… |
| `status` | `CORRECT`, `INCOMPLET` ou `ERREUR` |
| `elements` | éléments en défaut séparés par `\|` (vide pour une paire CORRECT), par exemple `NIVEAU\|CAP` |
| `clearance_ref` | la clairance, en minuscules, chiffres en mots : `csa four alpha bravo climb flight level three four zero` |
| `readback_ref` | le collationnement, même écriture |

Couvrir tous les statuts et les neuf éléments, avec des pièges : collationnements corrects reformulés ou dans
un autre ordre, accusés de réception d'une information de trafic (CORRECT), indicatifs proches (ERREUR INDICATIF),
« wilco » + indicatif après une consigne de niveau (INCOMPLET NIVEAU), QNH et transpondeur (rares dans le train).
Écrire de nouvelles phrases : ne pas recopier des paires du jeu de base.

## 2. Enregistrer

- Un fichier par tour de parole : `p001_clairance.wav` et `p001_collationnement.wav` (Whisper ne lit que 30 s).
- Chacun peut enregistrer chez lui : les rôles de contrôleur et de pilote sont tenus par des personnes différentes.
- Varier les accents et le débit. Noter ici tout bruit ajouté (filtre radio, grésillement).
- Les fichiers audio vont sur le Drive « Projet deep learning », dossier `team_audio`, pas sur GitHub.

## 3. Transcrire et construire le jeu

Sur Colab (GPU), dossier audio copié dans `data/team/audio/` :

```
python src/transcribe.py whisper     # -> data/team/transcriptions.jsonl (à versionner)
python src/transcribe.py build       # -> data/team/team.jsonl (source = team)
```

Le script signale les paires sans transcription et les labels incohérents.

## Bruit ajouté

(à remplir)
