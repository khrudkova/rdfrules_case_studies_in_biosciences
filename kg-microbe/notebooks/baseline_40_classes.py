"""Shared, audited data preparation for the two 40-candidate baseline notebooks.

Training labels and features come from the frozen RDFRules training graph.
Validation/test subjects, feature values, and historical single reference labels
are frozen. Neither RDFRules nor its graph partition is modified here.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd
from rdflib import Graph, URIRef
from rdflib.store import Store


CACHE_VERSION = 1
OCCURS = "https://w3id.org/biolink/vocab/occurs_in"
OBO = "http://purl.obolibrary.org/obo/"
EXCLUDED_MEDIA = {
    "medium:104", "medium:1a", "medium:215", "medium:381", "medium:545",
    "medium:553", "medium:830c", "medium:J12", "medium:514c",
}
REVERSE_PREFIXES = {"PATO", "UBERON", "FOODON", "CHEBI", "ENVO", "PO"}
EXPECTED_HASHES = {
    "original_train.ttl": "d20f423417f0ed99751732ace813ceae93ae680f8c71d5c7b88a318383d9a811",
    "original_test_true.ttl": "3e41a5f3698f3822580915d2d0ba608001c9bfd9e0a81e23cb810bff71f6ca5d",
    "catboost_train.tsv": "fb9a6623a3e36495944ba2e8e2aecd22a86b9631b26229d5a607bf760dcbea56",
    "catboost_val.tsv": "6fb20d79458c6cdd1ccddcb5a4bc01e29c8cace807a9af951cda6454e71c63d7",
    "catboost_test.tsv": "75b9d60fc4991d49b371a7b1295acccd9cb83bc55822b2727043b0946ddd6d18",
    "merged-kg_edges.tsv": "4b9bbe94e5d2048aa71e8a3a24bf5909e47cfb07bcd4eda0da961a20faeeb2b1",
    "merged-kg_nodes.tsv": "e9142338dfe8334f6a1b1c64ebe4e65ee8ed001f10a9e3da9116de0dde1fb332",
    "support_rulemaker.json": "2f1bdf5951d56552d8f70ac3dd5e15453cbc924f745bc722b1ffc6354892ad29",
}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def find_workspace(start=None):
    """Find the checkout containing the frozen dataset."""
    start = Path(start or Path.cwd()).resolve()
    for candidate in (start, *start.parents):
        for repo in (candidate, candidate / "rdfrules_case_studies_in_biosciences"):
            if (repo / "kg-microbe/data/original_train.ttl").is_file():
                return repo
    raise FileNotFoundError("Run from the checkout containing kg-microbe/data/original_train.ttl.")


def _curie(term):
    if not isinstance(term, URIRef):
        return None
    iri = unquote(str(term))
    if iri.startswith("urn:unknown:"):
        return iri[len("urn:unknown:"):]
    if iri.startswith(OBO):
        suffix = iri[len(OBO):]
        if "_" in suffix:
            prefix, identifier = suffix.split("_", 1)
            return f"{prefix}:{identifier}"
    if iri.startswith("https://bioregistry.io/"):
        return iri[len("https://bioregistry.io/"):]
    if iri.startswith("https://mediadive.dsmz.de/medium/"):
        return "medium:" + iri.rsplit("/", 1)[-1]
    return None


class _TrainingSink(Store):
    """Streaming Turtle sink: keep relevant pairs rather than the whole KG."""
    context_aware = False
    formula_aware = False
    graph_aware = False

    def __init__(self, features, classes):
        super().__init__()
        self.features = set(features)
        self.classes = set(classes)
        self.labels = defaultdict(set)
        self.forward_features = defaultdict(set)
        self.reverse_features = defaultdict(set)
        self.triple_events = 0

    def add(self, triple, context, quoted=False):
        self.triple_events += 1
        subject, predicate, obj = triple
        # Most triples concern ontology entities; avoid converting those pairs.
        if isinstance(subject, URIRef) and str(subject).startswith(OBO + "NCBITaxon_"):
            organism = _curie(subject)
            feature = _curie(obj)
            if str(predicate) == OCCURS and feature in self.classes:
                self.labels[organism].add(feature)
            if feature in self.features and feature.split(":", 1)[0] != "PATO":
                self.forward_features[organism].add(feature)
        if isinstance(obj, URIRef) and str(obj).startswith(OBO + "NCBITaxon_"):
            organism = _curie(obj)
            feature = _curie(subject)
            if feature in self.features:
                prefix = feature.split(":", 1)[0]
                if prefix in REVERSE_PREFIXES or prefix.startswith("API"):
                    self.reverse_features[organism].add(feature)
        if self.triple_events % 1_000_000 == 0:
            print(f"Parsed {self.triple_events:,} training triples", flush=True)


def _historical_targets(nodes_path, edges_path, heldout_subjects):
    # These exclusions reconstruct the old reference labels ONLY. They are not
    # applied to the new training labels or its 40-candidate prediction space.
    nodes = pd.read_csv(nodes_path, sep="\t", usecols=["id", "name"], dtype=str)
    agar = set(nodes.loc[nodes["name"].str.contains("agar", case=False, na=False), "id"])
    associations = defaultdict(set)
    for chunk in pd.read_csv(edges_path, sep="\t", usecols=["subject", "object"], dtype=str, chunksize=250_000):
        chosen = chunk.loc[chunk["subject"].isin(heldout_subjects) & chunk["object"].str.startswith("medium:", na=False)]
        for subject, medium in chosen.itertuples(index=False, name=None):
            if medium not in agar and medium not in EXCLUDED_MEDIA:
                associations[subject].add(medium)
    bad = {subject: sorted(associations[subject]) for subject in heldout_subjects if len(associations[subject]) != 1}
    if bad:
        raise ValueError(f"Historical holdout references are not exactly single-label: {list(bad.items())[:5]}")
    return {subject: next(iter(associations[subject])) for subject in heldout_subjects}


def _check_test_truth(test_path, y_test):
    graph = Graph().parse(test_path.as_uri(), format="turtle")
    actual = defaultdict(set)
    for subject, obj in graph.subject_objects(URIRef(OCCURS)):
        organism, medium = _curie(subject), _curie(obj)
        if organism and organism.startswith("NCBITaxon:") and medium and medium.startswith("medium:"):
            actual[organism].add(medium)
    expected = {subject: {medium} for subject, medium in y_test.items()}
    if dict(actual) != expected:
        raise ValueError("Reconstructed test references differ from original_test_true.ttl.")


def _validate_result(result, legacy_train_subjects):
    train = result["X_train"]
    labels = result["Y_train"]
    val, test = result["X_val"], result["X_test"]
    classes = result["classes"]
    assert train.shape == (8095, 568), train.shape
    assert labels.shape == (8095, 40), labels.shape
    assert val.shape == (824, 568) and test.shape == (407, 568)
    assert train.index.is_unique and val.index.is_unique and test.index.is_unique
    assert list(train.columns) == list(val.columns) == list(test.columns)
    assert train.index.equals(labels.index) and list(labels.columns) == classes
    assert set(legacy_train_subjects).issubset(train.index), "A legacy training subject was dropped."
    assert not set(train.index).intersection(val.index)
    assert not set(train.index).intersection(test.index)
    assert not set(val.index).intersection(test.index)
    assert (labels.sum(axis=0) > 0).all() and (labels.sum(axis=1) > 0).all()
    assert set(np.unique(labels.to_numpy())) == {0, 1}
    assert len(classes) == 40 and not any(column.startswith("medium:") for column in train.columns)
    assert result["y_val"].index.equals(val.index) and result["y_test"].index.equals(test.index)
    assert result["y_val"].nunique() == result["y_test"].nunique() == 10
    assert set(result["y_val"]).issubset(classes) and set(result["y_test"]).issubset(classes)


def load_experiment(workspace_root, cache_dir=None):
    """Return common data and provenance, refusing changed historical inputs.

    ``Y_train`` is an (8095,40) indicator DataFrame. ``y_val``/``y_test`` are
    the historical single-label reference Series. Feature columns preserve the
    old 568-column schema; all training rows, including zero-feature rows, stay.
    No fitting, splitting, random sampling, or test metric computation occurs.
    """
    repo = find_workspace(workspace_root)
    data = repo / "kg-microbe" / "data"
    paths = {name: data / name for name in EXPECTED_HASHES if name.endswith(".tsv")}
    paths.update({
        "original_train.ttl": data / "original_train.ttl",
        "original_test_true.ttl": data / "original_test_true.ttl",
        "support_rulemaker.json": repo / "kg-microbe" / "notebooks" / "support_rulemaker.json",
    })
    fingerprints = {}
    for name, path in paths.items():
        if not path.is_file():
            raise FileNotFoundError(f"Required frozen input is missing: {path}")
        fingerprints[name] = sha256(path)
        if fingerprints[name] != EXPECTED_HASHES[name]:
            raise ValueError(f"Frozen input changed: {path}. Expected SHA256 {EXPECTED_HASHES[name]}, got {fingerprints[name]}. Do not regenerate the historical split.")
    key_data = {"cache_version": CACHE_VERSION, "inputs": fingerprints, "helper_sha256": sha256(__file__)}
    cache_key = hashlib.sha256(json.dumps(key_data, sort_keys=True).encode()).hexdigest()
    legacy = {split: pd.read_csv(paths[f"catboost_{split}.tsv"], sep="\t", index_col="subject") for split in ("train", "val", "test")}
    assert legacy["train"].shape == (2872, 568)
    assert list(legacy["train"].columns) == list(legacy["val"].columns) == list(legacy["test"].columns)
    classes = sorted("medium:" + uri.rsplit("/", 1)[-1] for uri in json.loads(paths["support_rulemaker.json"].read_text(encoding="utf-8")))
    assert len(classes) == len(set(classes)) == 40
    cached_arrays = cached_audit = None
    if cache_dir is not None:
        cache_dir = Path(cache_dir)
        cached_arrays = cache_dir / f"dataset_{cache_key}.npz"
        cached_audit = cache_dir / f"dataset_{cache_key}.json"
    if cached_arrays is not None and cached_arrays.is_file() and cached_audit.is_file():
        audit = json.loads(cached_audit.read_text(encoding="utf-8"))
        if audit.get("cache_arrays_sha256") == sha256(cached_arrays):
            with np.load(cached_arrays, allow_pickle=False) as saved:
                train_index = pd.Index(saved["train_subjects"].tolist(), name="subject")
                result = {
                    "X_train": pd.DataFrame(saved["X_train"], index=train_index, columns=legacy["train"].columns),
                    "Y_train": pd.DataFrame(saved["Y_train"], index=train_index, columns=classes),
                    "X_val": legacy["val"], "X_test": legacy["test"],
                    "y_val": pd.Series(saved["y_val"].tolist(), index=legacy["val"].index, name="medium"),
                    "y_test": pd.Series(saved["y_test"].tolist(), index=legacy["test"].index, name="medium"),
                    "classes": classes, "audit": audit,
                }
            _validate_result(result, legacy["train"].index)
            return result
    heldout_subjects = set(legacy["val"].index) | set(legacy["test"].index)
    references = _historical_targets(paths["merged-kg_nodes.tsv"], paths["merged-kg_edges.tsv"], heldout_subjects)
    y_val = pd.Series([references[s] for s in legacy["val"].index], index=legacy["val"].index, name="medium")
    y_test = pd.Series([references[s] for s in legacy["test"].index], index=legacy["test"].index, name="medium")
    _check_test_truth(paths["original_test_true.ttl"], y_test)
    sink = _TrainingSink(legacy["train"].columns, classes)
    Graph(store=sink, bind_namespaces="none").parse(paths["original_train.ttl"].as_uri(), format="turtle")
    train_subjects = sorted(set(sink.labels) - heldout_subjects)
    train_index = pd.Index(train_subjects, name="subject")
    feature_columns = list(legacy["train"].columns)
    feature_index = {feature: i for i, feature in enumerate(feature_columns)}
    class_index = {medium: i for i, medium in enumerate(classes)}
    X_array = np.zeros((len(train_subjects), len(feature_columns)), dtype=np.uint8)
    Y_array = np.zeros((len(train_subjects), len(classes)), dtype=np.uint8)
    for row, subject in enumerate(train_subjects):
        # The legacy pivot summed the forward and swapped pair tables. Each
        # direction is deduplicated across predicates, exactly as in that code.
        for feature in sink.forward_features[subject]:
            X_array[row, feature_index[feature]] += 1
        for feature in sink.reverse_features[subject]:
            X_array[row, feature_index[feature]] += 1
        for medium in sink.labels[subject]:
            Y_array[row, class_index[medium]] = 1
    result = {
        "X_train": pd.DataFrame(X_array, index=train_index, columns=feature_columns),
        "Y_train": pd.DataFrame(Y_array, index=train_index, columns=classes),
        "X_val": legacy["val"], "y_val": y_val,
        "X_test": legacy["test"], "y_test": y_test, "classes": classes,
    }
    counts = {medium: int(Y_array[:, i].sum()) for i, medium in enumerate(classes)}
    overlap = {split: {s: sorted(sink.labels[s]) for s in legacy[split].index if s in sink.labels} for split in ("val", "test")}
    legacy_mismatches = result["X_train"].reindex(legacy["train"].index).ne(legacy["train"])
    audit = {
        **key_data, "cache_key": cache_key,
        "training_source": "Only occurs_in target labels and allowed feature pairs in frozen original_train.ttl; all validation/test subjects excluded from supervised baseline training.",
        "feature_policy": "Fixed legacy568 feature schema. Forward subject-object pairs and permitted swapped pairs deduplicated across predicates, then summed. Holdout feature values loaded unchanged. Legacy feature vocabulary was selected before the historical split; this inherited limitation is not repaired by the new experiment.",
        "target_policy": "40 observed-medium indicators; zero denotes unrecorded association for the learning objective, not experimentally verified biological inability to grow.",
        "evaluation_policy": "Historical single reference labels; 40-candidate argmax/Hits@1 evaluation on ten reference media. Missing 30 reference classes cannot be evaluated for recall.",
        "split_policy": "RDFRules graph is a historical triple holdout. Baselines additionally exclude every frozen validation/test subject from supervised training, so training information is not identical to RDFRules graph access.",
        "classes": classes, "feature_columns": feature_columns,
        "training_subjects": len(train_subjects), "training_positive_pairs": int(Y_array.sum()),
        "legacy_training_subjects": len(legacy["train"]),
        "training_zero_feature_subjects": int((X_array.sum(axis=1) == 0).sum()),
        "training_constant_feature_columns": [feature_columns[i] for i in range(len(feature_columns)) if np.unique(X_array[:, i]).size == 1],
        "legacy_training_subjects_with_feature_differences": int(legacy_mismatches.any(axis=1).sum()),
        "legacy_training_feature_difference_counts": {column: int(count) for column, count in legacy_mismatches.sum().items() if count},
        "training_multilabel_subjects": int((Y_array.sum(axis=1) > 1).sum()),
        "training_classes": int((Y_array.sum(axis=0) > 0).sum()),
        "training_positive_counts": counts,
        "validation_subjects": len(y_val), "test_subjects": len(y_test),
        "validation_reference_counts": {k: int(v) for k, v in y_val.value_counts().items()},
        "test_reference_counts": {k: int(v) for k, v in y_test.value_counts().items()},
        "training_graph_target_subjects_before_exclusion": len(sink.labels),
        "training_graph_target_pairs_before_exclusion": sum(map(len, sink.labels.values())),
        "historical_alternative_labels_on_validation_subjects": overlap["val"],
        "historical_alternative_labels_on_test_subjects": overlap["test"],
        "test_truth_verified_against_original_graph": True,
        "parsed_training_triple_events": sink.triple_events,
    }
    result["audit"] = audit
    _validate_result(result, legacy["train"].index)
    assert audit["training_positive_pairs"] == 11430
    if cached_arrays is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cached_arrays, X_train=X_array, Y_train=Y_array,
                            train_subjects=np.asarray(train_subjects),
                            y_val=y_val.to_numpy(dtype=str), y_test=y_test.to_numpy(dtype=str))
        audit["cache_arrays_sha256"] = sha256(cached_arrays)
        save_json(cached_audit, audit)
    return result
