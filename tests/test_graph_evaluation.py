"""Adversarial checks for the offline evaluator; fixture answers are not model quality evidence."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.evaluate_knowledge_graph import evaluate


class GraphEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.dataset = {
            "notes": [
                {"id": name, "split": split, "title": name, "body": "Texto de ensayo " + name}
                for split, names in (("development", ("a", "b", "c")), ("holdout", ("d", "e", "f")))
                for name in names
            ],
            "pairs": [
                {"a": "a", "b": "b", "relevant": True, "type": "RELATED_TO", "split": "development"},
                {"a": "a", "b": "c", "relevant": False, "type": "UNRELATED", "split": "development"},
                {"a": "d", "b": "e", "relevant": True, "type": "EXTENDS", "split": "holdout"},
                {"a": "d", "b": "f", "relevant": False, "type": "UNRELATED", "split": "holdout"},
            ],
            "labeling": "Synthetic unit test only",
        }
        # This deliberate copy is only a perfect-score fixture for arithmetic/validation tests.
        self.predictions = {"pairs": copy.deepcopy(self.dataset["pairs"]), "rankings": {}}

    def test_strings_are_not_accepted_as_booleans(self):
        self.predictions["pairs"][1]["relevant"] = "false"
        with self.assertRaises(ValueError):
            evaluate(self.dataset, self.predictions, "development")

    def test_missing_negative_predictions_do_not_silently_become_true_negatives(self):
        self.predictions["pairs"].pop(1)
        with self.assertRaises(ValueError):
            evaluate(self.dataset, self.predictions, "development")

    def test_duplicate_unordered_pairs_cannot_override_a_previous_prediction(self):
        self.predictions["pairs"].append({"a": "b", "b": "a", "relevant": False, "type": "UNRELATED"})
        with self.assertRaises(ValueError):
            evaluate(self.dataset, self.predictions, "development")

    def test_unknown_notes_self_pairs_and_cross_split_pairs_are_rejected(self):
        for a, b in (("unknown", "b"), ("a", "a"), ("a", "d")):
            with self.subTest(a=a, b=b):
                predictions = copy.deepcopy(self.predictions)
                predictions["pairs"][0].update(a=a, b=b)
                with self.assertRaises(ValueError):
                    evaluate(self.dataset, predictions, "development")

    def test_negative_relation_type_and_publishable_flag_are_consistent(self):
        for update in ({"type": "EXTENDS"}, {"publishable": True}, {"publishable": "false"}):
            with self.subTest(update=update):
                predictions = copy.deepcopy(self.predictions)
                predictions["pairs"][1].update(update)
                with self.assertRaises(ValueError):
                    evaluate(self.dataset, predictions, "development")

    def test_invalid_rankings_cannot_hide_duplicates_or_partition_leakage(self):
        for ranked in (["b", "b"], ["a"], ["missing"], ["d"], "b"):
            with self.subTest(ranking=ranked):
                predictions = {**self.predictions, "rankings": {"a": ranked}}
                with self.assertRaises(ValueError):
                    evaluate(self.dataset, predictions, "development")

    def test_perfect_fixture_score_does_not_approve_automatic_publication(self):
        result = evaluate(self.dataset, self.predictions, "holdout")
        self.assertEqual(result["precision"], 1.0)
        self.assertEqual(result["recall"], 1.0)
        self.assertFalse(result["acceptance"])
        self.assertIsNone(result["publication_precision"])
        self.assertTrue(result["acceptance_blockers"])

    def test_publication_precision_is_measured_separately_from_review_relations(self):
        self.predictions["pairs"][2]["publishable"] = True
        self.predictions["pairs"][3].update(relevant=True, type="RELATED_TO", publishable=False)
        result = evaluate(self.dataset, self.predictions, "holdout")
        self.assertEqual(result["precision"], 0.5)
        self.assertEqual(result["publication_precision"], 1.0)
        self.assertEqual(result["publication_predictions"], 1)
        self.assertFalse(result["acceptance"])

    def test_reversed_direction_is_not_an_exact_match_of_a_directional_relation(self):
        self.predictions["pairs"][2].update(a="e", b="d")
        result = evaluate(self.dataset, self.predictions, "holdout")
        self.assertEqual(result["tp"], 1)
        self.assertEqual(result["relation_accuracy_on_retrieved_positive"], 0)

    def test_numeric_targets_require_dataset_binding_and_blind_complete_run(self):
        for pair in self.predictions["pairs"]:
            pair["publishable"] = pair["relevant"]
        expected_hash = "1" * 64
        self.predictions["provenance"] = {
            "kind": "broker_run", "run_id": "arithmetic-fixture-only", "model": "fixture",
            "dataset_sha256": expected_hash, "configuration_sha256": "2" * 64,
            "labels_exposed_to_model": False, "candidate_generation_complete": True,
        }
        result = evaluate(self.dataset, self.predictions, "holdout", dataset_sha256=expected_hash)
        self.assertTrue(result["point_targets_met"])
        self.assertTrue(result["acceptance"])
        self.assertFalse(result["provenance_independently_verified"])
        for change in ({"dataset_sha256": "0" * 64}, {"labels_exposed_to_model": True},
                       {"candidate_generation_complete": False}, {"kind": "synthetic"}):
            with self.subTest(change=change):
                predictions = copy.deepcopy(self.predictions)
                predictions["provenance"].update(change)
                checked = evaluate(self.dataset, predictions, "holdout", dataset_sha256=expected_hash)
                self.assertFalse(checked["acceptance"])

    def test_output_path_cannot_replace_input_dataset(self):
        with tempfile.TemporaryDirectory() as temporary:
            dataset = Path(temporary) / "dataset.json"
            original = json.dumps(self.dataset)
            dataset.write_text(original, encoding="utf-8")
            environment = os.environ.copy()
            environment.pop("PYTHONPATH", None)
            process = subprocess.run(
                [sys.executable, "scripts/evaluate_knowledge_graph.py", "--dataset", str(dataset),
                 "--output", str(dataset)], capture_output=True, text=True, timeout=15, env=environment,
            )
            self.assertEqual(process.returncode, 2)
            self.assertEqual(dataset.read_text(encoding="utf-8"), original)

    def test_unlabeled_ranked_neighbor_is_reported_as_unknown(self):
        self.predictions["rankings"] = {"b": ["a", "c"]}
        result = evaluate(self.dataset, self.predictions, "development")
        self.assertIsNone(result["precision_at_5"])
        self.assertEqual(result["unlabeled_ranked_neighbors"], 1)
        self.assertEqual(result["precision_at_5_lower_bound"], 0.2)

    def test_dataset_labels_must_not_cross_partitions_or_have_duplicate_ids(self):
        for change in ("cross_pair", "duplicate_id", "boolean_string"):
            with self.subTest(change=change):
                dataset = copy.deepcopy(self.dataset)
                if change == "cross_pair":
                    dataset["pairs"][0]["b"] = "d"
                elif change == "duplicate_id":
                    dataset["notes"].append(dict(dataset["notes"][0]))
                else:
                    dataset["pairs"][0]["relevant"] = "true"
                with self.assertRaises(ValueError):
                    evaluate(dataset, self.predictions, "development")

    def test_cli_invalid_input_replaces_old_success_report_and_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            dataset = root / "dataset.json"
            predictions = root / "predictions.json"
            report = root / "result.json"
            dataset.write_text(json.dumps(self.dataset), encoding="utf-8")
            predictions.write_text('{"pairs": [], "score": NaN}', encoding="utf-8")
            report.write_text('{"status":"old-success"}', encoding="utf-8")
            process = subprocess.run(
                [sys.executable, "scripts/evaluate_knowledge_graph.py", "--dataset", str(dataset),
                 "--predictions", str(predictions), "--output", str(report)],
                capture_output=True, text=True, timeout=15, env=os.environ.copy(),
            )
            self.assertEqual(process.returncode, 2, process.stderr)
            result = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(result["status"], "INVALID_INPUT")
            self.assertIsNone(result["metrics"])
            self.assertEqual(result["auto_publication"], "NOT_CERTIFIED")
