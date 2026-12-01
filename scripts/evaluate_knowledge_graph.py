"""Evaluate saved REAL graph predictions against the frozen labeled dataset (no fabricated inference)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
from pathlib import Path


def _relation_contract():
    # Keep the standalone CLI usable without an installed editable package or PYTHONPATH.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from knowledge_orchestrator.domain.graph_contracts import RELATIONS, SYMMETRIC

    return RELATIONS, SYMMETRIC


RELATIONS, SYMMETRIC = _relation_contract()

SPLITS = {"development", "holdout"}


def pair_key(pair: dict) -> frozenset[str]:
    return frozenset((pair["a"], pair["b"]))


def checked_pair(pair: dict, notes: dict) -> None:
    if not isinstance(pair, dict) or not {"a", "b", "relevant", "type"} <= pair.keys():
        raise ValueError("Pareja incompleta")
    a, b = pair["a"], pair["b"]
    if not isinstance(a, str) or not isinstance(b, str) or a not in notes or b not in notes or a == b:
        raise ValueError("Identificadores de pareja desconocidos o autorreferentes")
    if notes[a]["split"] != notes[b]["split"]:
        raise ValueError("Una pareja mezcla desarrollo y holdout")
    if type(pair["relevant"]) is not bool:
        raise ValueError("relevant debe ser un booleano JSON")
    expected = RELATIONS if pair["relevant"] else ("UNRELATED",)
    if pair["type"] not in expected:
        raise ValueError("Tipo de relación incompatible con relevant")
    if not isinstance(pair.get("direction", "forward"), str) or pair.get("direction", "forward") not in {
        "forward", "reverse",
    }:
        raise ValueError("Dirección desconocida")
    if "publishable" in pair and (
        type(pair["publishable"]) is not bool or (pair["publishable"] and not pair["relevant"])
    ):
        raise ValueError("publishable debe ser booleano y solo puede aplicarse a una relación relevante")


def checked_inputs(dataset: dict, predictions: dict, split: str) -> tuple[list[dict], dict]:
    if split not in SPLITS:
        raise ValueError("Partición desconocida")
    if not isinstance(dataset, dict) or not isinstance(dataset.get("notes"), list):
        raise ValueError("Dataset sin inventario de notas")
    notes: dict = {}
    for note in dataset["notes"]:
        if (
            not isinstance(note, dict) or not isinstance(note.get("id"), str) or not note["id"]
            or note["id"] in notes or note.get("split") not in SPLITS
        ):
            raise ValueError("Nota duplicada o sin identidad/partición válida")
        notes[note["id"]] = note
    if not isinstance(dataset.get("pairs"), list) or not isinstance(predictions, dict):
        raise ValueError("Dataset o predicciones fuera del contrato")
    labels, seen = [], set()
    for pair in dataset["pairs"]:
        checked_pair(pair, notes)
        if pair.get("split") != notes[pair["a"]]["split"] or pair_key(pair) in seen:
            raise ValueError("Etiqueta duplicada o en una partición equivocada")
        seen.add(pair_key(pair))
        if pair["split"] == split:
            labels.append(pair)
    if not labels:
        raise ValueError("Partición sin parejas etiquetadas")
    if not isinstance(predictions.get("pairs"), list):
        raise ValueError("Predicciones sin lista de parejas")
    actual: dict = {}
    for pair in predictions["pairs"]:
        checked_pair(pair, notes)
        if pair_key(pair) in actual:
            raise ValueError("Predicción duplicada para la misma pareja")
        actual[pair_key(pair)] = pair
    if any(pair_key(pair) not in actual for pair in labels):
        raise ValueError("Faltan predicciones explícitas para parejas etiquetadas")
    ranking = predictions.get("rankings", {})
    if not isinstance(ranking, dict):
        raise ValueError("rankings debe ser un objeto")
    for note_id, ranked in ranking.items():
        if note_id not in notes or not isinstance(ranked, list) or any(not isinstance(x, str) for x in ranked):
            raise ValueError("Ranking sin nota conocida o sin lista de identificadores")
        if len(set(ranked)) != len(ranked) or note_id in ranked:
            raise ValueError("Ranking duplicado o autorreferente")
        if any(x not in notes or notes[x]["split"] != notes[note_id]["split"] for x in ranked):
            raise ValueError("Ranking con notas desconocidas o de otra partición")
    return labels, actual


def provenance_blockers(predictions: dict, dataset_sha256: str | None) -> list[str]:
    provenance = predictions.get("provenance")
    if not isinstance(provenance, dict):
        return ["Falta procedencia estructurada de la ejecución"]
    blockers = []
    if provenance.get("kind") != "broker_run":
        blockers.append("La ejecución no está declarada como inferencia del Broker")
    for key in ("run_id", "model"):
        if not isinstance(provenance.get(key), str) or not provenance[key].strip():
            blockers.append(f"Falta {key} en la procedencia")
    if not re.fullmatch(r"[0-9a-f]{64}", str(provenance.get("configuration_sha256", ""))):
        blockers.append("Falta huella de configuración")
    if dataset_sha256 is None or provenance.get("dataset_sha256") != dataset_sha256:
        blockers.append("La procedencia no está vinculada a los bytes del dataset evaluado")
    if provenance.get("labels_exposed_to_model") is not False:
        blockers.append("No consta la exclusión de etiquetas de los prompts")
    if provenance.get("candidate_generation_complete") is not True:
        blockers.append("No consta finalización de recuperación de candidatos")
    return blockers


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def wilson(success, total):
    if not total:
        return None
    z, p = 1.96, success / total
    center = (p + z * z / (2 * total)) / (1 + z * z / total)
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return [center - radius, center + radius]


def oriented(value: dict) -> tuple[str, str]:
    ends = (value["a"], value["b"])
    return ends[::-1] if value.get("direction") == "reverse" else ends


def evaluate(dataset: dict, predictions: dict, split: str, *, dataset_sha256: str | None = None) -> dict:
    labels, actual = checked_inputs(dataset, predictions, split)
    tp = fp = fn = tn = typed = exact = published_tp = published_fp = 0
    for pair in labels:
        prediction = actual[pair_key(pair)]
        predicted = prediction["relevant"]
        relevant = pair["relevant"]
        tp += relevant and predicted
        fp += not relevant and predicted
        fn += relevant and not predicted
        tn += not relevant and not predicted
        typed += relevant and predicted and prediction.get("type") == pair["type"]
        exact += relevant and predicted and prediction["type"] == pair["type"] and (
            pair["type"] in SYMMETRIC or oriented(pair) == oriented(prediction)
        )
        published_tp += relevant and prediction.get("publishable", False)
        published_fp += not relevant and prediction.get("publishable", False)
    precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
    ranking = predictions.get("rankings", {})
    p_at_k, r_at_k = [], []
    labeled = {pair_key(pair) for pair in labels}
    unknown = 0
    for note_id in {p["a"] for p in labels} | {p["b"] for p in labels}:
        relevant_ids = {
            p["b"] if p["a"] == note_id else p["a"] for p in labels if p["relevant"] and note_id in {p["a"], p["b"]}
        }
        if not relevant_ids or note_id not in ranking:
            continue
        top = ranking[note_id][:5]
        hits = len(set(top) & relevant_ids)
        unknown += sum(frozenset((note_id, other)) not in labeled for other in top)
        p_at_k.append(hits / 5)
        r_at_k.append(hits / len(relevant_ids))
    publication_complete = all("publishable" in actual[pair_key(pair)] for pair in labels)
    publication_precision = ratio(published_tp, published_tp + published_fp) if publication_complete else None
    blockers = provenance_blockers(predictions, dataset_sha256)
    if not publication_complete:
        blockers.append("Falta clasificación publicable explícita para todas las parejas")
    targets_met = bool(publication_precision is not None and publication_precision >= 0.95 and recall >= 0.8)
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
        "relation_accuracy_on_retrieved_positive": ratio(exact, tp),
        "precision_95_wilson": wilson(tp, tp + fp),
        "recall_95_wilson": wilson(tp, tp + fn),
        "precision_at_5": sum(p_at_k) / len(p_at_k) if p_at_k and not unknown else None,
        "precision_at_5_lower_bound": sum(p_at_k) / len(p_at_k) if p_at_k else None,
        "recall_at_5": sum(r_at_k) / len(r_at_k) if r_at_k else None,
        "ranked_notes_evaluated": len(p_at_k),
        "unlabeled_ranked_neighbors": unknown,
        "publication_predictions": published_tp + published_fp if publication_complete else None,
        "publication_precision": publication_precision,
        "publication_precision_95_wilson": wilson(published_tp, published_tp + published_fp)
        if publication_complete else None,
        "labels_incomplete_for_arbitrary_neighbors": True,
        "point_targets_met": targets_met,
        "acceptance": targets_met and not blockers,
        "acceptance_blockers": blockers,
        "acceptance_scope": "Numeric targets on a declared run, not release or automatic-publication approval",
        "provenance_independently_verified": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("docs/knowledge_graph/dataset.json"))
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    inputs = {args.dataset.resolve()}
    if args.predictions:
        inputs.add(args.predictions.resolve())
    if args.output.resolve() in inputs:
        parser.error("--output no puede sobrescribir el dataset ni las predicciones")
    result = {
        "auto_publication": "NOT_CERTIFIED",
    }
    exit_code = 0

    def strict_json(raw):
        def reject_constant(_value):
            raise ValueError("Constante JSON no finita")

        def unique_keys(items):
            value = {}
            for key, item in items:
                if key in value:
                    raise ValueError("Clave JSON duplicada")
                value[key] = item
            return value

        return json.loads(raw, parse_constant=reject_constant, object_pairs_hook=unique_keys)

    try:
        data_bytes = args.dataset.read_bytes()
        data = strict_json(data_bytes)
        result.update(dataset_sha256=hashlib.sha256(data_bytes).hexdigest(), notes=len(data["notes"]),
                      labeling=data["labeling"])
        if args.predictions:
            prediction_bytes = args.predictions.read_bytes()
            predictions = strict_json(prediction_bytes)
            provenance = predictions.get("provenance")
            if isinstance(provenance, dict) and "dataset_sha256" in provenance:
                if provenance["dataset_sha256"] != result["dataset_sha256"]:
                    raise ValueError("Predicciones vinculadas a otro dataset")
            result.update(
                status="EVALUATED", predictions_sha256=hashlib.sha256(prediction_bytes).hexdigest(),
                metrics=[evaluate(data, predictions, split, dataset_sha256=result["dataset_sha256"])
                         for split in ("development", "holdout")],
                prediction_provenance=predictions.get("provenance", "UNSPECIFIED"),
            )
        else:
            result.update(
                status="NOT_VERIFIED", metrics=None,
                reason="No real extraction/comparison predictions supplied; fixture tests are not semantic metrics.",
            )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        result.update(
            status="INVALID_INPUT", metrics=None,
            reason="Dataset or predictions failed validation; no measurements or acceptance claimed.",
        )
        exit_code = 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(rendered)
    try:
        temporary.replace(args.output)
    finally:
        temporary.unlink(missing_ok=True)
    print(rendered)
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
