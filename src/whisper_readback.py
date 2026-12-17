"""Transcrire de l'audio avec Whisper, avec exactement les réglages du jeu de base READBACK.

Réglages (ceux du README du jeu de base) :
    modèle openai/whisper-large-v3-turbo, révision fixée, bibliothèque transformers ;
    audio mono rééchantillonné à 16 kHz ;
    langue anglaise, tâche transcribe, décodage glouton (un seul faisceau, sans échantillonnage),
    sans prompt, sans horodatage ;
    demi-précision (float16) sur GPU (CUDA ou Apple MPS), float32 sur CPU.
Un fichier audio = un tour de parole (une clairance ou un collationnement).

En ligne de commande, pour vos enregistrements :
    python whisper_readback.py enregistrements/ --out transcriptions.jsonl

Dans votre code, par exemple pour la démo (signal venu du micro) :
    from whisper_readback import WhisperASR
    asr = WhisperASR()                      # charge le modèle une seule fois
    texte = asr.transcribe(signal, sr)      # signal : tableau numpy mono, sr : fréquence en Hz
    texte = asr.transcribe_file("tour.wav")
"""
import argparse
import json
import shutil
import subprocess
import sys
import wave
from math import gcd
from pathlib import Path

import numpy as np
import torch
import transformers
from scipy.signal import resample_poly
from transformers import WhisperForConditionalGeneration, WhisperProcessor

MODEL = "openai/whisper-large-v3-turbo"
REVISION = "41f01f3fe87f28c78e2fbf8b568835947dd65ed9"
SR = 16000                      # fréquence attendue par Whisper
MAX_SECONDS = 30                # Whisper ne lit que les 30 premières secondes
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".webm", ".aac", ".mp4"}


def resample(x, sr):
    """Rééchantillonne un signal mono vers 16 kHz (filtre polyphase, comme pour le jeu de base)."""
    if sr == SR:
        return x.astype(np.float32)
    g = gcd(int(sr), SR)
    return resample_poly(x, SR // g, int(sr) // g).astype(np.float32)


def load_audio(path):
    """Lit un fichier audio et renvoie (signal mono float32 à 16 kHz, durée en secondes).

    Les WAV PCM sont lus directement. Les autres formats (mp3, m4a, …) passent par ffmpeg,
    qui doit être installé (il l'est sur Colab).
    """
    path = Path(path)
    if path.suffix.lower() == ".wav":
        try:
            with wave.open(str(path)) as w:
                sr, width, channels = w.getframerate(), w.getsampwidth(), w.getnchannels()
                raw = w.readframes(w.getnframes())
            if width in (1, 2, 4):
                dtype = {1: np.uint8, 2: np.int16, 4: np.int32}[width]
                x = np.frombuffer(raw, dtype=dtype).astype(np.float32)
                x = (x - 128) / 128 if width == 1 else x / float(np.iinfo(dtype).max + 1)
                if channels > 1:
                    x = x.reshape(-1, channels).mean(axis=1)
                return resample(x, sr), len(x) / sr
        except wave.Error:
            pass                    # WAV non PCM (float, 24 bits…) : ffmpeg s'en charge
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(f"{path.name} : installez ffmpeg pour lire ce format, ou convertissez en WAV")
    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(out, dtype=np.float32).copy()
    return x, len(x) / SR


class WhisperASR:
    """Whisper avec les réglages du jeu de base. Chargez-le une fois, puis appelez transcribe()."""

    def __init__(self, device=None):
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
        self.device = device
        self.dtype = torch.float32 if device == "cpu" else torch.float16
        self.processor = WhisperProcessor.from_pretrained(MODEL, revision=REVISION)
        self.model = WhisperForConditionalGeneration.from_pretrained(MODEL, revision=REVISION)
        self.model.to(device=device, dtype=self.dtype).eval()

    @torch.no_grad()
    def transcribe(self, signal, sr=SR):
        """Transcrit un tour de parole. signal : tableau numpy mono (ou stéréo, moyenné), sr en Hz.
        Renvoie le texte, ou une chaîne vide si le signal est vide."""
        x = np.asarray(signal, dtype=np.float32)
        if x.ndim == 2:
            x = x.mean(axis=1) if x.shape[1] <= 2 else x.mean(axis=0)
        if x.size == 0:
            return ""
        x = resample(x, sr)
        feats = self.processor.feature_extractor(x, sampling_rate=SR, return_tensors="pt").input_features
        ids = self.model.generate(feats.to(self.device, self.dtype), language="en", task="transcribe",
                                  num_beams=1, do_sample=False, return_timestamps=False)
        return self.processor.batch_decode(ids, skip_special_tokens=True)[0].strip()

    def transcribe_file(self, path):
        x, _ = load_audio(path)
        return self.transcribe(x, SR)


def list_audio(inputs):
    files = []
    for p in map(Path, inputs):
        if p.is_dir():
            files += sorted(f for f in p.rglob("*") if f.suffix.lower() in AUDIO_EXT)
        elif p.is_file():
            files.append(p)
        else:
            print(f"introuvable : {p}", file=sys.stderr)
    return files


def main():
    ap = argparse.ArgumentParser(description="Transcrit des fichiers audio avec Whisper (réglages du jeu de base READBACK).")
    ap.add_argument("inputs", nargs="+", help="fichiers audio ou dossiers (parcourus récursivement)")
    ap.add_argument("--out", default="transcriptions.jsonl", help="fichier de sortie JSONL (défaut : %(default)s)")
    ap.add_argument("--device", default=None, help="cuda, mps ou cpu (défaut : le plus rapide disponible)")
    args = ap.parse_args()
    transformers.logging.set_verbosity_error()      # masque les avertissements sans conséquence

    files = list_audio(args.inputs)
    if not files:
        sys.exit("aucun fichier audio trouvé")
    asr = WhisperASR(args.device)
    print(f"{len(files)} fichiers, modèle sur {asr.device} ({str(asr.dtype).replace('torch.', '')})")
    with open(args.out, "w", encoding="utf-8") as f:
        for i, path in enumerate(files, 1):
            x, duration = load_audio(path)
            if duration > MAX_SECONDS:
                print(f"attention : {path.name} dure {duration:.0f} s, seules les {MAX_SECONDS} premières "
                      "secondes sont lues (un tour de parole par fichier)", file=sys.stderr)
            text = asr.transcribe(x, SR)
            f.write(json.dumps({"file": str(path), "duration_s": round(duration, 2), "whisper": text},
                               ensure_ascii=False) + "\n")
            print(f"[{i}/{len(files)}] {path.name} : {text}")
    print(f"écrit : {args.out}")


if __name__ == "__main__":
    main()
