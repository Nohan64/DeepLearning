"""Constantes, chemins et petites fonctions partagés par tous les scripts du projet READBACK.

Règle importante : la seule fonction qui choisit ce qui entre dans un modèle est `pair_texts`.
Les champs source, error_type, split et les identifiants n'en sortent jamais (section 5.5 du sujet).
"""
from __future__ import annotations

import hashlib
import json
import os
import random
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
BASE_DIR = DATA / "base"
ENRICHED_DIR = DATA / "enriched"
TEAM_DIR = DATA / "team"
OUTPUTS = ROOT / "outputs"
REPORTS = OUTPUTS / "reports"
BASELINES_OUT = OUTPUTS / "baselines"
TRANSFORMER_OUT = OUTPUTS / "transformer"

SPLITS = ("train", "val", "test")
STATUSES = ("CORRECT", "INCOMPLET", "ERREUR")
STATUS_TO_ID = {s: i for i, s in enumerate(STATUSES)}
ELEMENTS = ("INDICATIF", "NIVEAU", "CAP", "VITESSE", "ROUTE", "PISTE", "TRANSPONDEUR", "QNH", "FRÉQUENCE")
ELEMENT_TO_ID = {e: i for i, e in enumerate(ELEMENTS)}
VERSIONS = ("ref", "whisper")

TEST_SHA256 = "f82b07671d19b334416a3b76e1157c9f33e10ad696ef0507f704f18dced5511c"
BASE_URL = ("https://raw.githubusercontent.com/ArtificialIntelligenceModules/"
            "Projet-DeepLearning-2026-2027/main/READBACK/data")
SEED = 2026


# --------------------------------------------------------------------------- fichiers

def read_jsonl(path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path, rows) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def save_json(path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_test_intact(path=None) -> str:
    """Arrête le programme si le test fourni a été modifié (section 3.4)."""
    path = Path(path or BASE_DIR / "test.jsonl")
    if not path.exists():
        raise SystemExit(f"Test introuvable : {path}. Lancez d'abord src/get_base.py.")
    digest = sha256_file(path)
    if digest != TEST_SHA256:
        raise SystemExit(f"ARRÊT : le test a été modifié (SHA-256 {digest}, attendu {TEST_SHA256}).")
    return digest


def load_split(split: str, enriched: bool = False) -> list[dict]:
    """Charge un split. Le test vient toujours du jeu de base, vérifié avant lecture."""
    if split == "test":
        check_test_intact()
        return read_jsonl(BASE_DIR / "test.jsonl")
    folder = ENRICHED_DIR if enriched else BASE_DIR
    path = folder / f"{split}.jsonl"
    if not path.exists():
        hint = "src/inject_errors.py" if enriched else "src/get_base.py"
        raise SystemExit(f"Fichier introuvable : {path}. Lancez d'abord {hint}.")
    return read_jsonl(path)


def load_team() -> list[dict]:
    """Paires enregistrées par l'équipe (jamais utilisées pour entraîner)."""
    path = TEAM_DIR / "team.jsonl"
    return read_jsonl(path) if path.exists() else []


# --------------------------------------------------------------------------- entrées et labels

def pair_texts(row: dict, version: str) -> tuple[str, str]:
    """(clairance, collationnement) d'une paire, en version « ref » ou « whisper »."""
    if version == "ref":
        return row.get("clearance_ref") or "", row.get("readback_ref") or ""
    if version == "whisper":
        return row.get("clearance_whisper") or "", row.get("readback_whisper") or ""
    raise ValueError(f"version inconnue : {version}")


def status_id(row: dict) -> int:
    return STATUS_TO_ID[row["status"]]


def elements_vector(row: dict) -> np.ndarray:
    vec = np.zeros(len(ELEMENTS), dtype=np.float32)
    for e in row.get("elements", []):
        vec[ELEMENT_TO_ID[e]] = 1.0
    return vec


def labels(rows: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    y = np.array([status_id(r) for r in rows], dtype=np.int64)
    Y = np.stack([elements_vector(r) for r in rows]) if rows else np.zeros((0, len(ELEMENTS)))
    return y, Y


def examples(rows, versions=("ref", "whisper")):
    """Chaque paire une fois par version demandée, avec le même label (section 6.5)."""
    pairs, ys, Ys = [], [], []
    y, Y = labels(rows)
    for version in versions:
        pairs += [pair_texts(r, version) for r in rows]
        ys.append(y)
        Ys.append(Y)
    return pairs, np.concatenate(ys), np.concatenate(Ys)


# --------------------------------------------------------------------------- reproductibilité

def set_seed(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
    try:
        import torch
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
    except ImportError:
        pass
