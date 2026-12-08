"""Recompute the reported evaluation from the frozen KG-Microbe artifacts."""
import argparse
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import sys
from urllib.parse import unquote

import numpy as np


ROOT = Path(__file__).resolve().parent
PREDICTIONS = ROOT / "predictions"


def baseline_predictions(filename, delimiter):
    with (PREDICTIONS / filename).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter=delimiter))
    labels = {row["subject"]: row["reference_medium"] for row in rows}
    if len(labels) != len(rows):
        raise ValueError(f"Duplicate subject in {filename}")
    return labels, {row["subject"]: row["predicted_medium"] for row in rows}


def candidate_key(candidate):
    triple = candidate["triple"]
    subject = triple["subject"]["localName"].replace("NCBITaxon_", "NCBITaxon:", 1)
    medium = unquote(triple["object"].strip("<>")).removeprefix("urn:unknown:")
    return subject, medium


def rules_predictions(filename):
    winners = {}
    positives = 0
    for task in json.loads((PREDICTIONS / filename).read_text(encoding="utf-8")):
        candidate, = task["candidates"]
        subject, medium = candidate_key(candidate)
        if subject in winners:
            raise ValueError(f"Duplicate subject in {filename}: {subject}")
        winners[subject] = medium
        positives += candidate["predictedResult"] == "Positive"
    return winners, positives


def metrics(reference, predictions):
    support = Counter(reference.values())
    predicted = Counter(predictions.values())
    true_positives = Counter(medium for subject, medium in reference.items()
                             if predictions[subject] == medium)
    per_medium = {}
    for medium, n in sorted(support.items()):
        tp, assigned = true_positives[medium], predicted[medium]
        per_medium[medium] = {
            "support": n, "predicted": assigned,
            "precision": tp / assigned if assigned else 0,
            "recall": tp / n, "f1": 2 * tp / (n + assigned),
        }
    return {
        "correct": sum(true_positives.values()),
        "accuracy": sum(true_positives.values()) / len(reference),
        "macro_f1": sum(row["f1"] for row in per_medium.values()) / len(per_medium),
        "per_medium": per_medium,
    }


def bootstrap(reference, catboost, rdfrules):
    differences = np.array([int(catboost[s] == m) - int(rdfrules[s] == m)
                            for s, m in reference.items()])
    rng = np.random.default_rng(12)
    samples = [differences[rng.integers(len(differences), size=(1000, len(differences)))].mean(axis=1)
               for _ in range(100)]
    return np.quantile(np.concatenate(samples), [0.025, 0.975]).tolist()


def count_contributions(winners):
    counts = {}
    with gzip.open(ROOT / "rule_contributions.ndjson.gz", "rt", encoding="utf-8") as stream:
        for line in stream:
            candidate = json.loads(line)
            key = candidate_key(candidate)
            if key in counts:
                raise ValueError(f"Duplicate candidate attribution: {key}")
            counts[key] = len(candidate["rules"])
    winning = [counts[item] for item in winners.items()]
    return {
        "candidate_pairs": len(counts),
        "median_rules_per_candidate": float(np.median(list(counts.values()))),
        "median_rules_per_winner": float(np.median(winning)),
        "p95_rules_per_winner": int(np.quantile(winning, 0.95, method="higher")),
        "maximum_rules_per_winner": max(winning),
        "single_rule_winners": winning.count(1),
    }


def rule_inventory():
    supports = []
    with (ROOT / "ruleset_obo_pruned.ndjson").open(encoding="utf-8") as stream:
        for line in stream:
            rule = json.loads(line)
            support = next(measure["value"] for measure in rule["measures"]
                           if measure["name"] == "Support")
            supports.append(support)
    return {"saved_rules": len(supports),
            "saved_rules_with_support_at_least_five": sum(s >= 5 for s in supports)}


def check_models(reference, predictions):
    import joblib
    import pandas as pd
    from catboost import CatBoostClassifier

    sys.path.insert(0, str(ROOT.parent / "notebooks"))
    from baseline_40_metrics import positive_scores_tree

    X = pd.read_csv(ROOT.parent / "data/catboost_test.tsv", sep="\t", index_col="subject")
    cart = joblib.load(ROOT / "models/cart/propositional_baseline_40_classes.joblib")
    classes = np.array(cart["classes"])
    catboost = CatBoostClassifier()
    catboost.load_model(ROOT / "models/catboost/20261030T093110_767844Z/selected_model.cbm")
    for name, scores in (("CatBoost", catboost.predict_proba(X)),
                         ("CART", positive_scores_tree(cart["model"], X.to_numpy(dtype=np.float32)))):
        winners = dict(zip(X.index, classes[np.asarray(scores).argmax(axis=1)]))
        if winners != predictions[name] or winners.keys() != reference.keys():
            raise ValueError(f"{name} fitted model does not reproduce the saved winners.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", action="store_true", help="Also replay the two fitted tabular models.")
    args = parser.parse_args()
    reference, catboost = baseline_predictions("catboost_primary_test_predictions.tsv", "\t")
    cart_reference, cart = baseline_predictions("cart_test_predictions.csv", ",")
    noisy_or, noisy_positive = rules_predictions("kg-microbe_prediction_tasks.json")
    maximum, maximum_positive = rules_predictions("prediction_tasks_maximum.json")
    predictions = {"CatBoost": catboost, "CART": cart, "RDFRules": noisy_or, "Maximum": maximum}
    if (len(reference) != 407 or len(set(reference.values())) != 10 or reference != cart_reference
            or any(reference.keys() != winners.keys() for winners in predictions.values())):
        raise ValueError("The four outputs must cover the same 407 reference cases and ten media.")
    summaries = {name: metrics(reference, winners) for name, winners in predictions.items()}
    if args.models:
        check_models(reference, predictions)
    report = {
        "test_cases": len(reference),
        "metrics": summaries,
        "graph_valid_correct": {"RDFRules": noisy_positive, "Maximum": maximum_positive},
        "aggregation_winner_changes": sum(noisy_or[s] != maximum[s] for s in reference),
        "catboost_minus_rdfrules_bootstrap_95_ci": bootstrap(reference, catboost, noisy_or),
        "rule_inventory": rule_inventory(),
        "noisy_or_rule_contributions": count_contributions(noisy_or),
        "tabular_models_checked": args.models,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
