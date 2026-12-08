"""Top-1 evaluation of 40 marginal medium scores on frozen reference labels."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, precision_recall_fscore_support


def checked_scores(scores, n_rows, classes):
    scores = np.asarray(scores, dtype=float)
    if scores.shape != (n_rows, len(classes)):
        raise ValueError(f"Expected {(n_rows, len(classes))} scores, got {scores.shape}")
    if not np.isfinite(scores).all() or (scores < 0).any() or (scores > 1).any():
        raise ValueError("Medium scores must be finite probabilities in [0, 1].")
    return scores


def positive_scores_tree(model, X):
    """Positive-label probabilities; handle a constant output without column guessing."""
    probabilities = model.predict_proba(X)
    if not isinstance(probabilities, list):
        raise ValueError("Expected a single multioutput decision tree.")
    scores = np.zeros((len(X), len(probabilities)), dtype=float)
    for j, (values, output_classes) in enumerate(zip(probabilities, model.classes_)):
        positive = np.flatnonzero(np.asarray(output_classes) == 1)
        if len(positive):
            scores[:, j] = values[:, positive[0]]
    return scores


def evaluate_top1(y_true, scores, classes):
    """Report 40 rows, distinguishing reference-class and all-40 macro averages.

    All-40 macro F1 assigns zero to unsupported classes by convention; it is not
    evidence of performance on those absent reference classes. Hits@1 is primary.
    """
    classes = list(classes)
    truth = np.asarray(y_true, dtype=str)
    if not set(truth) <= set(classes):
        raise ValueError("A reference label lies outside the frozen class universe.")
    scores = checked_scores(scores, len(truth), classes)
    predicted = np.asarray(classes)[scores.argmax(axis=1)]
    precision, recall, f1, support = precision_recall_fscore_support(
        truth, predicted, labels=classes, zero_division=0
    )
    per_class = pd.DataFrame({
        "medium": classes, "precision": precision, "recall": recall,
        "f1": f1, "support": support,
        "predicted_count": [(predicted == c).sum() for c in classes],
        "has_reference_support": support > 0,
    }).set_index("medium")
    supported = support > 0
    metrics = {
        "n_subjects": len(truth), "candidate_media": len(classes),
        "reference_media": int(supported.sum()),
        "hits_at_1": float(accuracy_score(truth, predicted)),
        "macro_f1_reference_classes": float(f1[supported].mean()),
        "macro_recall_reference_classes": float(recall[supported].mean()),
        "macro_f1_all_40_zero_for_unsupported": float(f1.mean()),
        "weighted_f1": float(np.average(f1, weights=support)),
        "predictions_outside_reference_classes": int(
            (~np.isin(predicted, np.unique(truth))).sum()
        ),
        "tie_break": "first maximum in frozen lexicographically sorted class order",
    }
    return metrics, per_class


def prediction_frame(X, y_true, scores, classes):
    scores = checked_scores(scores, len(X), classes)
    predicted = np.asarray(classes)[scores.argmax(axis=1)]
    frame = pd.DataFrame({
        "subject": X.index.astype(str), "reference_medium": np.asarray(y_true),
        "predicted_medium": predicted,
        "top1_marginal_score": scores.max(axis=1),
        "correct": predicted == np.asarray(y_true),
    })
    # Independent label probabilities need not sum to one.
    return pd.concat([frame, pd.DataFrame(scores, columns=[f"score__{c}" for c in classes])], axis=1)


def save_run_json(path, value):
    def convert(obj):
        if isinstance(obj, np.generic):
            return obj.item()
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, Path):
            return str(obj)
        raise TypeError(f"Cannot JSON-encode {type(obj).__name__}")
    Path(path).write_text(json.dumps(value, indent=2, default=convert), encoding="utf-8")
