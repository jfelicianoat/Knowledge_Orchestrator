"""Evaluate saved REAL graph predictions against the frozen labeled dataset (no fabricated inference)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def wilson(success, total):
    if not total:
        return None
    z, p = 1.96, success / total
    center = (p + z * z / (2 * total)) / (1 + z * z / total)
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return [center - radius, center + radius]


def evaluate(dataset: dict, predictions: dict, split: str) -> dict:
    labels = [pair for pair in dataset["pairs"] if pair["split"] == split]
    actual = {frozenset((p["a"], p["b"])): p for p in predictions.get("pairs", [])}
    tp = fp = fn = tn = typed = 0
    for pair in labels:
        prediction = actual.get(frozenset((pair["a"], pair["b"])), {})
        predicted = bool(prediction.get("relevant", False))
        relevant = pair["relevant"]
        tp += relevant and predicted
        fp += not relevant and predicted
        fn += relevant and not predicted
        tn += not relevant and not predicted
        typed += relevant and predicted and prediction.get("type") == pair["type"]
    precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
    ranking = predictions.get("rankings", {})
    p_at_k, r_at_k = [], []
    for note_id in {p["a"] for p in labels} | {p["b"] for p in labels}:
        relevant_ids = {
            p["b"] if p["a"] == note_id else p["a"] for p in labels if p["relevant"] and note_id in {p["a"], p["b"]}
        }
        if not relevant_ids or note_id not in ranking:
            continue
        top = ranking[note_id][:5]
        hits = len(set(top) & relevant_ids)
        p_at_k.append(hits / 5)
        r_at_k.append(hits / len(relevant_ids))
    return {
        "split": split,
        "labeled_pairs": len(labels),
        "positive": tp + fn,
        "negative": tn + fp,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": precision,
        "recall": recall,
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "false_positive_rate": ratio(fp, fp + tn),
        "type_accuracy_on_retrieved_positive": ratio(typed, tp),
        "precision_95_wilson": wilson(tp, tp + fp),
        "recall_95_wilson": wilson(tp, tp + fn),
        "precision_at_5": sum(p_at_k) / len(p_at_k) if p_at_k else None,
        "recall_at_5": sum(r_at_k) / len(r_at_k) if r_at_k else None,
        "labels_incomplete_for_arbitrary_neighbors": True,
        "acceptance": bool(precision is not None and precision >= 0.95 and recall is not None and recall >= 0.8),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("docs/knowledge_graph/dataset.json"))
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data_bytes = args.dataset.read_bytes()
    data = json.loads(data_bytes)
    result = {
        "dataset_sha256": hashlib.sha256(data_bytes).hexdigest(),
        "notes": len(data["notes"]),
        "auto_publication": "NOT_CERTIFIED",
        "labeling": data["labeling"],
    }
    if args.predictions:
        predictions = json.loads(args.predictions.read_text(encoding="utf-8"))
        result["metrics"] = [evaluate(data, predictions, split) for split in ("development", "holdout")]
        result["prediction_provenance"] = predictions.get("provenance", "UNSPECIFIED")
    else:
        result.update(
            status="NOT_VERIFIED",
            metrics=None,
            reason="No real extraction/comparison predictions supplied; fixture tests are not semantic metrics.",
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
