"""Cross-encodeur à deux têtes (section 6.3) et outils autour : jeux de données, sauvegarde, prédiction.

    <s> clairance </s></s> collationnement </s>  ->  encodeur (roberta-base)  ->  vecteur du token <s>
        -> tête A : linéaire + softmax sur 3 statuts
        -> tête B : linéaire + sigmoïdes sur 9 éléments
    perte = λ · entropie croisée (statut) + (1 − λ) · entropie croisée binaire (éléments), λ = 0,6 (section 6.4)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer

from common import ELEMENTS, STATUSES, load_json, save_json


class CrossEncoder(nn.Module):
    def __init__(self, encoder_name: str, lam: float = 0.6, dropout: float = 0.1,
                 class_weights=None, pos_weight=None):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(encoder_name)
        hidden = self.encoder.config.hidden_size
        self.dropout = nn.Dropout(dropout)
        self.head_status = nn.Linear(hidden, len(STATUSES))
        self.head_elements = nn.Linear(hidden, len(ELEMENTS))
        self.lam = lam
        cw = torch.ones(len(STATUSES)) if class_weights is None else torch.as_tensor(class_weights, dtype=torch.float)
        pw = torch.ones(len(ELEMENTS)) if pos_weight is None else torch.as_tensor(pos_weight, dtype=torch.float)
        self.register_buffer("class_weights", cw)
        self.register_buffer("pos_weight", pw)

    # pas de **kwargs : le Trainer garde alors son calcul de perte habituel
    def forward(self, input_ids, attention_mask, token_type_ids=None, labels_status=None, labels_elements=None):
        enc_inputs = {"input_ids": input_ids, "attention_mask": attention_mask}
        if token_type_ids is not None:
            enc_inputs["token_type_ids"] = token_type_ids
        h = self.encoder(**enc_inputs).last_hidden_state[:, 0]          # vecteur du token <s>
        h = self.dropout(h)
        out = {"logits_status": self.head_status(h), "logits_elements": self.head_elements(h)}
        if labels_status is not None and labels_elements is not None:
            ce = nn.functional.cross_entropy(out["logits_status"], labels_status, weight=self.class_weights)
            bce = nn.functional.binary_cross_entropy_with_logits(
                out["logits_elements"], labels_elements.float(), pos_weight=self.pos_weight)
            out = {"loss": self.lam * ce + (1 - self.lam) * bce, **out}
        return out


# --------------------------------------------------------------------------- données

def encode(tokenizer, pairs, max_length: int, readback_only: bool):
    if readback_only:
        return tokenizer([r for _, r in pairs], truncation=True, max_length=max_length)
    return tokenizer([c for c, _ in pairs], [r for _, r in pairs], truncation=True, max_length=max_length)


def truncated_share(tokenizer, pairs, max_length: int, readback_only: bool) -> float:
    """Part des paires plus longues que max_length tokens (section 6.5 : regarder si elle dépasse 1 %)."""
    if not pairs:
        return 0.0
    if readback_only:
        enc = tokenizer([r for _, r in pairs])
    else:
        enc = tokenizer([c for c, _ in pairs], [r for _, r in pairs])
    return float(np.mean([len(ids) > max_length for ids in enc["input_ids"]]))


class PairDataset(torch.utils.data.Dataset):
    def __init__(self, encodings, y_status=None, Y_elem=None):
        self.enc = encodings
        self.y = y_status
        self.Y = Y_elem

    def __len__(self):
        return len(self.enc["input_ids"])

    def __getitem__(self, i):
        item = {k: v[i] for k, v in self.enc.items()}
        if self.y is not None:
            item["labels_status"] = int(self.y[i])
            item["labels_elements"] = self.Y[i].tolist()
        return item


class Collator:
    def __init__(self, tokenizer):
        self.tokenizer = tokenizer

    def __call__(self, features):
        keys = ("input_ids", "attention_mask", "token_type_ids")
        batch = self.tokenizer.pad([{k: f[k] for k in keys if k in f} for f in features], return_tensors="pt")
        batch = dict(batch)
        if "labels_status" in features[0]:
            batch["labels_status"] = torch.tensor([f["labels_status"] for f in features], dtype=torch.long)
            batch["labels_elements"] = torch.tensor([f["labels_elements"] for f in features], dtype=torch.float)
        return batch


# --------------------------------------------------------------------------- sauvegarde et prédiction

def save_model(model: CrossEncoder, tokenizer, out_dir, meta: dict) -> None:
    out_dir = Path(out_dir)
    (out_dir / "encoder").mkdir(parents=True, exist_ok=True)
    model.encoder.save_pretrained(out_dir / "encoder")
    tokenizer.save_pretrained(out_dir / "encoder")
    torch.save({"head_status": model.head_status.state_dict(),
                "head_elements": model.head_elements.state_dict()}, out_dir / "heads.pt")
    save_json(out_dir / "meta.json", meta)


def load_model(model_dir, device=None):
    model_dir = Path(model_dir)
    meta = load_json(model_dir / "meta.json")
    model = CrossEncoder(str(model_dir / "encoder"), lam=meta.get("lambda", 0.6))
    heads = torch.load(model_dir / "heads.pt", map_location="cpu", weights_only=True)
    model.head_status.load_state_dict(heads["head_status"])
    model.head_elements.load_state_dict(heads["head_elements"])
    tokenizer = AutoTokenizer.from_pretrained(str(model_dir / "encoder"))
    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device).eval()
    return model, tokenizer, meta


@torch.no_grad()
def predict(model, tokenizer, pairs, max_length: int = 128, readback_only: bool = False, batch_size: int = 32):
    """Probabilités (statut [n, 3], éléments [n, 9]) pour une liste de (clairance, collationnement)."""
    device = next(model.parameters()).device
    collate = Collator(tokenizer)
    P_status, P_elem = [], []
    model.eval()
    for start in range(0, len(pairs), batch_size):
        chunk = pairs[start:start + batch_size]
        enc = encode(tokenizer, chunk, max_length, readback_only)
        batch = collate([{k: enc[k][i] for k in enc} for i in range(len(chunk))])
        batch = {k: v.to(device) for k, v in batch.items()}
        out = model(**batch)
        P_status.append(torch.softmax(out["logits_status"].float(), dim=-1).cpu().numpy())
        P_elem.append(torch.sigmoid(out["logits_elements"].float()).cpu().numpy())
    if not P_status:
        return np.zeros((0, len(STATUSES))), np.zeros((0, len(ELEMENTS)))
    return np.concatenate(P_status), np.concatenate(P_elem)
