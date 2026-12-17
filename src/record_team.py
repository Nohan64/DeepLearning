"""Page d'enregistrement de l'équipe : affiche chaque phrase, enregistre au micro, range le fichier sous le bon nom.

    python src/record_team.py --qui Hadi        # (ou Noe, Nohan) ouvre la page dans le navigateur

La liste vient de data/team/labels.csv (colonnes voix_controleur / voix_pilote). Les fichiers sont écrits en WAV
dans data/team/audio/ ; ceux qui existent déjà sont sautés, on peut donc s'arrêter et reprendre plus tard.
"""
from __future__ import annotations

import argparse
import csv
import wave

import numpy as np

from common import TEAM_DIR

AUDIO = TEAM_DIR / "audio"


def load_items(who: str) -> list[dict]:
    items = []
    with open(TEAM_DIR / "labels.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            for role, voice, file, text in (("contrôleur", "voix_controleur", "fichier_controleur", "clearance_ref"),
                                            ("pilote", "voix_pilote", "fichier_pilote", "readback_ref")):
                if r.get(voice, "").strip().lower() == who.lower():
                    items.append({"role": role, "file": r[file], "text": r[text].replace(",", "")})
    return items


def save_wav(path, sr: int, x) -> None:
    """Signal de gr.Audio (int16 ou float, mono ou stéréo) -> WAV mono 16 bits."""
    x = np.asarray(x)
    if x.ndim == 2:
        x = x.mean(axis=1)
    if not np.issubdtype(x.dtype, np.integer):
        x = np.clip(x, -1, 1) * 32767
    x = x.astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(x.tobytes())


def build_ui(who: str):
    import gradio as gr
    items = load_items(who)
    if not items:
        raise SystemExit(f"Personne nommée {who!r} dans data/team/labels.csv (voix_controleur / voix_pilote).")
    n = len(items)

    def done_count():
        return sum((AUDIO / it["file"]).exists() for it in items)

    def next_todo(start: int) -> int:
        for k in list(range(start, n)) + list(range(0, start)):
            if not (AUDIO / items[k]["file"]).exists():
                return k
        return -1

    def show(k: int, note: str = ""):
        if k < 0:
            return (k, f"## Tout est enregistré, {who} ({n}/{n}).", "",
                    "Dépose le dossier `data/team/audio` sur le Drive, dans `team_audio`.", None)
        it = items[k]
        status = "déjà enregistré (le refaire l'écrase)" if (AUDIO / it["file"]).exists() else "à enregistrer"
        head = f"## {who} · phrase {k + 1} / {n} · rôle **{it['role']}**"
        info = f"Fichier `{it['file']}` · {status} · faits : **{done_count()} / {n}** {note}"
        return k, head, it["text"], info, None

    def on_save(k, audio):
        if k < 0:
            return show(k)
        if audio is None:
            return show(k, "· enregistre d'abord la phrase avec le micro")
        sr, x = audio
        if len(x) < sr * 0.4:
            return show(k, "· enregistrement trop court, recommence")
        save_wav(AUDIO / items[k]["file"], sr, x)
        return show(next_todo(k + 1), f"· `{items[k]['file']}` enregistré")

    def on_skip(k):
        return show((k + 1) % n if k >= 0 else 0)

    def on_prev(k):
        return show((k - 1) % n if k >= 0 else n - 1)

    with gr.Blocks(title=f"READBACK · enregistrements de {who}") as ui:
        head = gr.Markdown()
        text = gr.Textbox(label="Phrase à dire (en anglais, voix naturelle)", interactive=False, lines=2)
        info = gr.Markdown()
        mic = gr.Audio(sources=["microphone"], type="numpy", label="Micro : appuie pour enregistrer, puis arrête")
        with gr.Row():
            prev = gr.Button("← Précédente")
            save = gr.Button("Valider et passer à la suivante", variant="primary")
            skip = gr.Button("Passer →")
        idx = gr.State(-1)
        outs = [idx, head, text, info, mic]
        ui.load(lambda: show(next_todo(0)), None, outs)
        save.click(on_save, [idx, mic], outs)
        skip.click(on_skip, idx, outs)
        prev.click(on_prev, idx, outs)
    return ui


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--qui", required=True, help="Hadi, Noe ou Nohan")
    args = ap.parse_args()
    build_ui(args.qui).launch(inbrowser=True)


if __name__ == "__main__":
    main()
