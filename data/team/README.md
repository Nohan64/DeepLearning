# Enregistrements de l'équipe (section 5.3)

207 paires dites par nous trois. Elles forment le second jeu de test (voix et micros jamais vus)
et servent à la démo. **Elles ne servent jamais à l'entraînement.**

## La liste : `labels.csv`

- `team-001` à `team-180` : la liste de Nohan (Drive « Projet deep learning », `READBACK_paires_a_enregistrer.xlsx`),
  avec une correction : `team-158`, « speedbird » est l'indicatif radio de British Airways, donc le même avion ;
  le collationnement dit maintenant « british airways three eight eight ».
- `team-181` à `team-207` : compléments pour ce qui manquait (clairances à deux éléments, autocorrections,
  « say again », collationnement sans indicatif, confusion d'éléments).
- Répartition : 76 CORRECT, 63 INCOMPLET, 68 ERREUR ; de 11 à 18 paires en défaut par élément.

Colonnes lues par `src/transcribe.py` : `pair_id`, `status`, `elements` (séparés par `|`), `clearance_ref`,
`readback_ref`. Les autres colonnes (type d'erreur, note, fichiers, voix) servent à l'organisation.

## Qui enregistre quoi : `a_enregistrer/`

Chaque paire a deux voix différentes, en rotation : Hadi → Noé, Noé → Nohan, Nohan → Hadi
(contrôleur → pilote). Chacun a sa liste de 138 fichiers dans `a_enregistrer/<prénom>.txt` :
nom du fichier puis texte à dire. Chacun enregistre chez lui, à son rythme.

- Un fichier par tour de parole : `team-001_ctl.wav` (contrôleur), `team-001_plt.wav` (pilote).
- En anglais, voix naturelle, sans marquer les virgules ; varier un peu le débit. Whisper ne lit que 30 s.
- WAV de préférence (le m4a d'un téléphone marche si ffmpeg est installé).
- Noter ici tout bruit ajouté (filtre radio, grésillement).
- Déposer les fichiers sur le Drive « Projet deep learning », dossier `team_audio`, jamais sur GitHub.

## Transcrire et construire le jeu

Audio copié dans `data/team/audio/`, sur un PC avec GPU ou sur Colab :

```
python src/transcribe.py whisper     # -> data/team/transcriptions.jsonl (à versionner)
python src/transcribe.py build       # -> data/team/team.jsonl (source = team)
```

Le script signale les paires sans transcription et les labels incohérents.

## Bruit ajouté

(à remplir)
