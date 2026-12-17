"""Les deux baselines obligatoires (section 6.2).

Baseline 1, règles : normalisation, extraction des éléments par motifs, comparaison (voir extract.py).
Baseline 2, TF-IDF + régression logistique sur « clairance [SEP] collationnement » normalisés :
    statut = régression logistique multinomiale, éléments = une régression logistique par élément (one-vs-rest).
Un sac de mots voit quels mots et bigrammes sont présents, mais pas quel chiffre de la clairance
correspond à quel chiffre du collationnement : c'est la limite à discuter dans le rapport.
"""
from __future__ import annotations

import warnings

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier

from common import ELEMENT_TO_ID, ELEMENTS, SEED, STATUS_TO_ID
from extract import rule_decision
from normalize import normalize


class RuleBaseline:
    name = "regles"

    def predict(self, pairs: list[tuple[str, str]]):
        status = np.zeros(len(pairs), dtype=int)
        elems = np.zeros((len(pairs), len(ELEMENTS)), dtype=int)
        for i, (c, r) in enumerate(pairs):
            st, el = rule_decision(c, r)
            status[i] = STATUS_TO_ID[st]
            for e in el:
                elems[i, ELEMENT_TO_ID[e]] = 1
        return status, elems


class TfidfBaseline:
    name = "tfidf"

    def __init__(self, readback_only: bool = False, seed: int = SEED):
        self.readback_only = readback_only
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True,
                                          token_pattern=r"[^\s]+")
        self.status_clf = LogisticRegression(max_iter=3000, class_weight="balanced", random_state=seed)
        self.elem_clf = OneVsRestClassifier(
            LogisticRegression(max_iter=3000, class_weight="balanced", random_state=seed))

    def _texts(self, pairs):
        if self.readback_only:
            return [normalize(r) for _, r in pairs]
        return [f"{normalize(c)} [SEP] {normalize(r)}" for c, r in pairs]

    def fit(self, pairs, y_status, Y_elem):
        X = self.vectorizer.fit_transform(self._texts(pairs))
        self.status_clf.fit(X, y_status)
        with warnings.catch_warnings():          # un élément sans exemple positif reste prédit à 0
            warnings.simplefilter("ignore", UserWarning)
            self.elem_clf.fit(X, Y_elem)
        return self

    def predict_proba(self, pairs):
        X = self.vectorizer.transform(self._texts(pairs))
        P_status = np.zeros((X.shape[0], 3))
        P_status[:, self.status_clf.classes_] = self.status_clf.predict_proba(X)
        P_elem = self.elem_clf.predict_proba(X)
        return P_status, P_elem

    def save(self, path) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path) -> "TfidfBaseline":
        return joblib.load(path)
