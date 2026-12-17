"""Entraînement des baselines et du cross-encodeur (sections 6.2 à 6.5).

    python src/train.py baselines                        # TF-IDF + régression logistique (les règles n'apprennent rien)
    python src/train.py transformer --quick              # essai : 200 paires, 1 époque, pour attraper les bugs
    python src/train.py transformer                      # entraînement complet (GPU conseillé : Colab ou PC)
    python src/train.py transformer --readback-only --output-dir outputs/transformer/readback_only   # audit 5.5

Données : data/enriched/{train,val}.jsonl, chaque paire deux fois (référence et Whisper, même label).
Le test n'est jamais lu ici.
"""
from __future__ import annotations

import argparse
import inspect
import random
from pathlib import Path

import numpy as np

from common import (BASELINES_OUT, ELEMENTS, SEED, STATUSES, TRANSFORMER_OUT, examples, load_split, pair_texts,
                    save_json, set_seed, write_jsonl)


# --------------------------------------------------------------------------- baselines

def train_baselines(args) -> None:
    from baselines import TfidfBaseline

    set_seed(args.seed)
    train_rows = load_split("train", enriched=True)
    pairs, y, Y = examples(train_rows)
    BASELINES_OUT.mkdir(parents=True, exist_ok=True)
    for readback_only, name in ((False, "tfidf.joblib"), (True, "tfidf_readback_only.joblib")):
        model = TfidfBaseline(readback_only=readback_only, seed=args.seed).fit(pairs, y, Y)
        model.save(BASELINES_OUT / name)
        print(f"{name} entraîné sur {len(pairs)} exemples ({len(train_rows)} paires × 2 versions)")


# --------------------------------------------------------------------------- cross-encodeur

def _weights(y, Y):
    counts = np.bincount(y, minlength=len(STATUSES)).astype(float)
    class_w = np.where(counts > 0, len(y) / (len(STATUSES) * np.maximum(counts, 1)), 1.0)
    pos = Y.sum(axis=0)
    pos_w = np.where(pos > 0, (len(Y) - pos) / np.maximum(pos, 1), 1.0)
    return np.clip(class_w, 0.2, 10.0), np.clip(pos_w, 1.0, 30.0)


def train_transformer(args) -> None:
    import torch
    from transformers import AutoTokenizer, EarlyStoppingCallback, Trainer, TrainingArguments
    from transformers.trainer_utils import get_last_checkpoint

    from metrics import all_metrics, decide
    from model import Collator, CrossEncoder, PairDataset, encode, predict, save_model, truncated_share

    set_seed(args.seed)
    default_name = ("quick_" if args.quick else "") + ("readback_only" if args.readback_only else "main")
    out_dir = Path(args.output_dir or (TRANSFORMER_OUT / default_name))
    out_dir.mkdir(parents=True, exist_ok=True)

    train_rows = load_split("train", enriched=True)
    val_rows = load_split("val", enriched=True)
    if args.quick:
        args.max_train_pairs = args.max_train_pairs or 200
        args.epochs = 1
    if args.max_train_pairs:
        train_rows = random.Random(args.seed).sample(train_rows, min(args.max_train_pairs, len(train_rows)))
    if args.max_val_pairs:
        val_rows = random.Random(args.seed).sample(val_rows, min(args.max_val_pairs, len(val_rows)))

    tokenizer = AutoTokenizer.from_pretrained(args.model_name)
    tr_pairs, tr_y, tr_Y = examples(train_rows)
    va_pairs, va_y, va_Y = examples(val_rows)            # d'abord toutes les références, puis tout Whisper
    n_ref = len(val_rows)
    trunc = {"train": truncated_share(tokenizer, tr_pairs, args.max_length, args.readback_only),
             "val": truncated_share(tokenizer, va_pairs, args.max_length, args.readback_only)}
    print(f"paires tronquées à {args.max_length} tokens : train {100 * trunc['train']:.2f} %, "
          f"val {100 * trunc['val']:.2f} %")

    class_w, pos_w = _weights(tr_y, tr_Y)
    if args.no_class_weights:
        class_w = np.ones_like(class_w)
    model = CrossEncoder(args.model_name, lam=args.lam, class_weights=class_w, pos_weight=pos_w)

    train_ds = PairDataset(encode(tokenizer, tr_pairs, args.max_length, args.readback_only), tr_y, tr_Y)
    val_ds = PairDataset(encode(tokenizer, va_pairs, args.max_length, args.readback_only), va_y, va_Y)

    def compute_metrics(ev):
        logits_s, logits_e = ev.predictions
        y_s, Y_e = ev.label_ids
        P_s = torch.softmax(torch.tensor(logits_s, dtype=torch.float), dim=-1).numpy()
        P_e = torch.sigmoid(torch.tensor(logits_e, dtype=torch.float)).numpy()
        status, elems = decide(P_s, P_e)
        res = {}
        for name, sl in (("ref", slice(0, n_ref)), ("whisper", slice(n_ref, None))):
            m = all_metrics(y_s[sl], status[sl], Y_e[sl], elems[sl])
            res[f"f1_macro_{name}"] = m["status"]["f1_macro"]
            res[f"recall_erreur_{name}"] = m["status"]["recall_ERREUR"] or 0.0
            res[f"false_alarms_{name}"] = m["status"]["false_alarms_per_100_correct"] or 0.0
            res[f"f1_micro_elements_{name}"] = m["elements"]["f1_micro"] or 0.0
        return res

    use_cuda = torch.cuda.is_available()
    # transformers 4.x : warmup_ratio ; 5.x : warmup_steps accepte une proportion
    warmup = ({"warmup_ratio": 0.06} if "warmup_ratio" in inspect.signature(TrainingArguments.__init__).parameters
              else {"warmup_steps": 0.06})
    targs = TrainingArguments(
        **warmup,
        output_dir=str(out_dir / "checkpoints"),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=64,
        learning_rate=args.lr,
        weight_decay=0.01,
        eval_strategy="epoch",
        save_strategy="epoch",
        logging_strategy="epoch",
        load_best_model_at_end=True,
        metric_for_best_model="f1_macro_whisper",      # arrêt anticipé sur le F1 macro de validation (Whisper)
        greater_is_better=True,
        save_total_limit=2,
        seed=args.seed,
        data_seed=args.seed,
        fp16=use_cuda,
        report_to="none",
        label_names=["labels_status", "labels_elements"],
        dataloader_num_workers=0,
        disable_tqdm=args.no_progress,
    )
    trainer = Trainer(model=model, args=targs, train_dataset=train_ds, eval_dataset=val_ds,
                      data_collator=Collator(tokenizer), compute_metrics=compute_metrics,
                      callbacks=[EarlyStoppingCallback(early_stopping_patience=args.patience)])
    last = get_last_checkpoint(targs.output_dir) if Path(targs.output_dir).exists() and not args.fresh else None
    if last:
        print(f"reprise depuis {last}")
    trainer.train(resume_from_checkpoint=last)

    meta = {"model_name": args.model_name, "max_length": args.max_length, "readback_only": args.readback_only,
            "lambda": args.lam, "seed": args.seed, "epochs_max": args.epochs, "batch_size": args.batch_size,
            "lr": args.lr, "train_pairs": len(train_rows), "val_pairs": len(val_rows),
            "class_weights": class_w.tolist(), "pos_weight": dict(zip(ELEMENTS, pos_w.tolist())),
            "truncated_share": trunc, "best_checkpoint": trainer.state.best_model_checkpoint,
            "best_metric_f1_macro_whisper": trainer.state.best_metric}
    save_model(trainer.model, tokenizer, out_dir / "best", meta)
    save_json(out_dir / "log_history.json", trainer.state.log_history)
    plot_history(trainer.state.log_history, out_dir / "training_curves.png")

    # probabilités sur la validation : pour fixer les seuils (eval.py thresholds) et l'analyse d'erreurs
    model = trainer.model.eval()
    preds = []
    for version in ("ref", "whisper"):
        P_s, P_e = predict(model, tokenizer, [pair_texts(r, version) for r in val_rows], args.max_length,
                           args.readback_only)
        for r, ps, pe in zip(val_rows, P_s, P_e):
            preds.append({"pair_id": r["pair_id"], "version": version,
                          "p_status": dict(zip(STATUSES, map(float, ps))),
                          "p_elements": dict(zip(ELEMENTS, map(float, pe)))})
    write_jsonl(out_dir / "val_predictions.jsonl", preds)
    print(f"meilleur F1 macro val (Whisper) : {trainer.state.best_metric}")
    print(f"modèle : {out_dir / 'best'}")


def plot_history(history, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    tr = [(h["epoch"], h["loss"]) for h in history if "loss" in h and "eval_loss" not in h]
    ev = [(h["epoch"], h["eval_loss"], h.get("eval_f1_macro_whisper"), h.get("eval_f1_macro_ref"))
          for h in history if "eval_loss" in h]
    if not ev:
        return
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4))
    if tr:
        a1.plot(*zip(*tr), marker="o", label="train")
    a1.plot([e[0] for e in ev], [e[1] for e in ev], marker="o", label="val")
    a1.set_title("Perte", fontsize=10)
    a1.set_xlabel("époque")
    a1.legend()
    a2.plot([e[0] for e in ev], [e[2] for e in ev], marker="o", label="Whisper")
    a2.plot([e[0] for e in ev], [e[3] for e in ev], marker="o", label="référence")
    a2.set_title("F1 macro du statut (validation)", fontsize=10)
    a2.set_xlabel("époque")
    a2.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    b = sub.add_parser("baselines", help="entraîne TF-IDF + régression logistique")
    b.add_argument("--seed", type=int, default=SEED)
    t = sub.add_parser("transformer", help="entraîne le cross-encodeur")
    t.add_argument("--model-name", default="roberta-base")
    t.add_argument("--output-dir", help="par défaut outputs/transformer/main, readback_only, quick_main…")
    t.add_argument("--epochs", type=int, default=20)
    t.add_argument("--batch-size", type=int, default=16)
    t.add_argument("--lr", type=float, default=2e-5)
    t.add_argument("--max-length", type=int, default=128)
    t.add_argument("--lam", type=float, default=0.6, help="poids de la perte du statut (0,6)")
    t.add_argument("--patience", type=int, default=3, help="époques sans progrès avant l'arrêt anticipé")
    t.add_argument("--seed", type=int, default=SEED)
    t.add_argument("--readback-only", action="store_true", help="audit « collationnement seul » (section 5.5)")
    t.add_argument("--no-class-weights", action="store_true")
    t.add_argument("--quick", action="store_true", help="essai rapide : 200 paires, 1 époque")
    t.add_argument("--max-train-pairs", type=int)
    t.add_argument("--max-val-pairs", type=int)
    t.add_argument("--fresh", action="store_true", help="repartir de zéro au lieu de reprendre le dernier checkpoint")
    t.add_argument("--no-progress", action="store_true", help="sans barre de progression")
    args = ap.parse_args()
    if args.what == "baselines":
        train_baselines(args)
    else:
        train_transformer(args)


if __name__ == "__main__":
    main()
