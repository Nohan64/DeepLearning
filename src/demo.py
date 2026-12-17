"""Démo en temps réel (section 8) : micro -> Whisper -> appariement -> cross-encodeur -> interface.

    python src/demo.py --model-dir outputs/transformer/main          # micro, interface Gradio dans le navigateur
    python src/demo.py --model-dir outputs/transformer/main --text   # sans micro : on tape les tours (tests)

Simplification autorisée : deux micros « Contrôleur » et « Pilote » (appuyer pour parler) donnent le rôle.
Le collationnement est le premier tour du pilote après un tour du contrôleur ; sans réponse du pilote en 10 s,
l'interface affiche PAS DE COLLATIONNEMENT. Une transcription vide ne fait pas planter la démo.
Seuils : ceux de <model-dir>/thresholds.json, fixés sur la validation (section 7.3).

Version 0 : la logique d'appariement (classe Session) est testable sans micro ; l'interface est à éprouver
sur le PC ou sur Colab (share=True), puis à filmer sur les quatre scénarios obligatoires (section 8.2).
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np

from common import ELEMENTS, STATUSES, load_json

TIMEOUT_S = 10.0
NO_READBACK = "PAS DE COLLATIONNEMENT"


class Session:
    """Appariement clairance -> collationnement, indépendant de l'interface.
    judge(clairance, collationnement) -> {"status", "confidence", "elements": [(nom, proba), …]}."""

    def __init__(self, judge, timeout: float = TIMEOUT_S, clock=time.monotonic):
        self.judge, self.timeout, self.clock = judge, timeout, clock
        self.clearance = self.readback = self.result = None
        self.t_clearance = None

    def controller(self, text: str) -> dict:
        self.clearance = (text or "").strip()
        self.t_clearance = self.clock()
        self.readback = self.result = None
        return self.view()

    def pilot(self, text: str) -> dict:
        if self.clearance is None or self.result is not None:
            return self.view(note="Tour du pilote sans clairance en attente : ignoré.")
        if self.clock() - self.t_clearance > self.timeout:
            self.result = {"status": NO_READBACK}
            return self.view(note="Réponse arrivée après 10 s.")
        text = (text or "").strip()
        self.readback = text
        self.result = self.judge(self.clearance, text) if text else {"status": NO_READBACK}
        return self.view()

    def tick(self) -> dict:
        if self.clearance is not None and self.result is None and self.clock() - self.t_clearance > self.timeout:
            self.result = {"status": NO_READBACK}
        return self.view()

    def view(self, note: str = "") -> dict:
        res = self.result or {}
        status = res.get("status", "en attente du pilote…" if self.clearance is not None else "")
        if "confidence" in res:
            status = f"{status} ({res['confidence']:.2f})"
        elements = ", ".join(f"{e} ({p:.2f})" for e, p in res.get("elements", [])) or ("—" if res else "")
        return {"CLAIRANCE": self.clearance or "", "COLLATIONNEMENT": self.readback or "",
                "STATUT": status, "ÉLÉMENTS": elements, "note": note}


def make_judge(model_dir: Path):
    from metrics import decide
    from model import load_model, predict
    model, tokenizer, meta = load_model(model_dir / "best")
    thr_path = model_dir / "thresholds.json"
    thresholds = load_json(thr_path) if thr_path.exists() else None
    if thresholds is None:
        print("attention : pas de thresholds.json, seuils par défaut (lancez src/eval.py thresholds)")

    def judge(clearance: str, readback: str) -> dict:
        P_s, P_e = predict(model, tokenizer, [(clearance, readback)], meta["max_length"], meta["readback_only"])
        status, elems = decide(P_s, P_e, thresholds)
        s = int(status[0])
        return {"status": STATUSES[s], "confidence": float(P_s[0, s]),
                "elements": [(e, float(P_e[0, k])) for k, e in enumerate(ELEMENTS) if elems[0, k]]}
    return judge


def to_float_mono(audio) -> tuple[np.ndarray, int]:
    """Sortie de gr.Audio(type="numpy") : (sr, tableau int16 ou float) -> (float32 mono dans [-1, 1], sr)."""
    if audio is None:
        return np.zeros(0, dtype=np.float32), 16000
    sr, x = audio
    x = np.asarray(x)
    if np.issubdtype(x.dtype, np.integer):
        x = x.astype(np.float32) / float(np.iinfo(x.dtype).max + 1)
    x = x.astype(np.float32)
    if x.ndim == 2:
        x = x.mean(axis=1)
    return x, int(sr)


def build_ui(session: Session, asr=None, text_mode: bool = False):
    import gradio as gr

    keys = ("CLAIRANCE", "COLLATIONNEMENT", "STATUT", "ÉLÉMENTS", "note")

    def show(view):
        return [view[k] for k in keys]

    def on_controller(x):
        text = x if text_mode else asr.transcribe(*to_float_mono(x))
        return show(session.controller(text))

    def on_pilot(x):
        text = x if text_mode else asr.transcribe(*to_float_mono(x))
        return show(session.pilot(text))

    with gr.Blocks(title="READBACK") as ui:
        gr.Markdown("## READBACK · détecteur d'erreurs de collationnement")
        with gr.Row():
            if text_mode:
                ctrl = gr.Textbox(label="Contrôleur (Entrée pour envoyer)")
                pil = gr.Textbox(label="Pilote (Entrée pour envoyer)")
            else:
                ctrl = gr.Audio(sources=["microphone"], type="numpy", label="Contrôleur : appuyer pour parler")
                pil = gr.Audio(sources=["microphone"], type="numpy", label="Pilote : appuyer pour parler")
        outs = [gr.Textbox(label=k, interactive=False) for k in keys[:4]] + [gr.Markdown()]
        if text_mode:
            ctrl.submit(on_controller, ctrl, outs)
            pil.submit(on_pilot, pil, outs)
        else:
            ctrl.stop_recording(on_controller, ctrl, outs)
            pil.stop_recording(on_pilot, pil, outs)
        gr.Timer(1.0).tick(lambda: show(session.tick()), None, outs)
    return ui


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model-dir", default="outputs/transformer/main")
    ap.add_argument("--text", action="store_true", help="tours tapés au clavier au lieu du micro")
    ap.add_argument("--share", action="store_true", help="lien public Gradio (utile sur Colab)")
    args = ap.parse_args()
    session = Session(make_judge(Path(args.model_dir)))
    asr = None
    if not args.text:
        from whisper_readback import WhisperASR
        asr = WhisperASR()                 # chargé une seule fois
    build_ui(session, asr, args.text).launch(share=args.share)


if __name__ == "__main__":
    main()
