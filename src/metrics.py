"""Métriques (section 7.1), règle de décision par seuils (section 7.3) et figures.

Statut : exactitude, F1 macro, rappel(ERREUR), rappel(INCOMPLET), fausses alarmes pour 100 corrects, matrice.
Éléments : F1 micro et rappel par élément.
"""
from __future__ import annotations

import numpy as np
from sklearn.metrics import confusion_matrix, f1_score, precision_recall_curve

from common import ELEMENTS, STATUS_TO_ID, STATUSES

C, I, E = STATUS_TO_ID["CORRECT"], STATUS_TO_ID["INCOMPLET"], STATUS_TO_ID["ERREUR"]


def status_metrics(y_true, y_pred) -> dict:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    labels = list(range(len(STATUSES)))

    def recall(k):
        mask = y_true == k
        return float((y_pred[mask] == k).mean()) if mask.any() else None

    correct = y_true == C
    return {
        "n": int(len(y_true)),
        "accuracy": float((y_true == y_pred).mean()) if len(y_true) else None,
        "f1_macro": float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        "recall_ERREUR": recall(E),
        "recall_INCOMPLET": recall(I),
        "false_alarms_per_100_correct": float(100 * (y_pred[correct] != C).mean()) if correct.any() else None,
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "support": {s: int((y_true == k).sum()) for k, s in enumerate(STATUSES)},
    }


def element_metrics(Y_true, Y_pred) -> dict:
    Y_true, Y_pred = np.asarray(Y_true).astype(int), np.asarray(Y_pred).astype(int)
    per = {}
    for k, name in enumerate(ELEMENTS):
        pos = Y_true[:, k] == 1
        per[name] = {"support": int(pos.sum()),
                     "recall": float(Y_pred[pos, k].mean()) if pos.any() else None,
                     "predicted": int(Y_pred[:, k].sum())}
    tp = int((Y_true & Y_pred).sum())
    fp = int(((1 - Y_true) & Y_pred).sum())
    fn = int((Y_true & (1 - Y_pred)).sum())
    micro = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    return {"f1_micro": micro, "per_element": per}


def all_metrics(y_true, y_pred, Y_true, Y_pred) -> dict:
    return {"status": status_metrics(y_true, y_pred), "elements": element_metrics(Y_true, Y_pred)}


def decide(P_status, P_elem, thresholds: dict | None = None):
    """Probabilités -> (statut, éléments).
    Sans seuils : statut = classe la plus probable, éléments = probabilité ≥ 0,5.
    Avec seuils (fixés sur la validation) : ERREUR si p_E ≥ τ_E, sinon INCOMPLET si p_I ≥ τ_I, sinon CORRECT ;
    élément k retenu si p_k ≥ τ_k (section 7.3)."""
    P_status, P_elem = np.asarray(P_status), np.asarray(P_elem)
    if thresholds is None:
        status = P_status.argmax(axis=1)
        elems = (P_elem >= 0.5).astype(int)
        return status, elems
    tau_e, tau_i = thresholds["tau_E"], thresholds["tau_I"]
    tau_k = np.array([thresholds.get("tau_elements", {}).get(e, 0.5) for e in ELEMENTS])
    status = np.where(P_status[:, E] >= tau_e, E, np.where(P_status[:, I] >= tau_i, I, C))
    elems = (P_elem >= tau_k).astype(int)
    return status, elems


def choose_thresholds(P_status, y_true, budget: float = 20.0, tau_I: float = 0.5) -> dict:
    """τ_E qui maximise rappel(ERREUR) avec au plus `budget` fausses alarmes pour 100 corrects,
    sur la VALIDATION uniquement. τ_I reste à 0,5 par défaut."""
    P_status, y_true = np.asarray(P_status), np.asarray(y_true)
    best = None
    for tau_e in np.round(np.arange(0.02, 0.99, 0.01), 2):
        status, _ = decide(P_status, np.zeros((len(P_status), len(ELEMENTS))),
                           {"tau_E": float(tau_e), "tau_I": tau_I})
        m = status_metrics(y_true, status)
        fa, rec = m["false_alarms_per_100_correct"], m["recall_ERREUR"] or 0.0
        if fa is not None and fa <= budget and (best is None or rec > best["recall_ERREUR"]):
            best = {"tau_E": float(tau_e), "tau_I": tau_I, "recall_ERREUR": rec, "false_alarms_per_100_correct": fa}
    return best or {"tau_E": 0.5, "tau_I": tau_I, "note": "aucun seuil ne tient le budget"}


def plot_confusion(cm, path, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cm = np.asarray(cm)
    fig, ax = plt.subplots(figsize=(4.2, 3.6))
    ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(3), STATUSES, rotation=20)
    ax.set_yticks(range(3), STATUSES)
    ax.set_xlabel("prédit")
    ax.set_ylabel("vrai")
    ax.set_title(title, fontsize=10)
    for a in range(3):
        for b in range(3):
            ax.text(b, a, int(cm[a, b]), ha="center", va="center",
                    color="white" if cm[a, b] > cm.max() / 2 else "black")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_pr_erreur(P_status, y_true, chosen: dict, path) -> None:
    """Courbe précision-rappel de ERREUR sur la validation, avec le point choisi."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    y = (np.asarray(y_true) == E).astype(int)
    if y.sum() == 0:
        return
    prec, rec, thr = precision_recall_curve(y, np.asarray(P_status)[:, E])
    fig, ax = plt.subplots(figsize=(4.5, 3.6))
    ax.plot(rec, prec, color="#2b6cb0")
    if chosen and "tau_E" in chosen and len(thr):
        k = int(np.argmin(np.abs(thr - chosen["tau_E"])))
        ax.scatter([rec[k]], [prec[k]], color="#c53030", zorder=3, label=f"τ_E = {chosen['tau_E']:.2f}")
        ax.legend(loc="lower left")
    ax.set_xlabel("rappel ERREUR")
    ax.set_ylabel("précision ERREUR")
    ax.set_title("Validation : courbe précision-rappel de ERREUR", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
