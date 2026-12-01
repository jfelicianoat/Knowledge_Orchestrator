"""Broker offset counting errors never justify invented or ambiguous evidence."""

from __future__ import annotations

import copy
import json
import unittest

from knowledge_orchestrator.services.graph_content import broker_evidence, evidence, normalize
from tests import test_graph_long_notes as long_notes
from tests import test_knowledge_graph as graph_tests


class BrokerEvidenceTests(unittest.TestCase):
    def test_monte_carlo_variants_share_a_contextual_method_identity(self):
        canonical = normalize("Monte Carlo", "trading")
        self.assertEqual(normalize("Simulaciones Monte Carlo", "trading"), canonical)
        self.assertEqual(normalize("simulación de Monte Carlo", "trading"), canonical)
        self.assertNotEqual(normalize("Monte Carlo", "turismo"), canonical)

    def test_unique_literal_quote_is_located_without_trusting_model_offsets(self):
        text = "Una introducción. La simulación Monte Carlo comprueba la robustez."
        quote = "simulación Monte Carlo"
        value, changed = broker_evidence(text, {"start": 0, "end": 8, "quote": quote})
        self.assertTrue(changed)
        self.assertEqual(text[value["start"]:value["end"]], quote)

    def test_ambiguous_quote_with_invalid_offsets_is_rejected(self):
        with self.assertRaises(ValueError):
            broker_evidence("riesgo. riesgo.", {"start": 1, "end": 2, "quote": "riesgo"})

    def test_invented_or_paraphrased_quote_is_rejected(self):
        for quote in ("Montecarlo", "riesgo inexistente", " "):
            with self.subTest(quote=quote), self.assertRaises(ValueError):
                broker_evidence("Monte Carlo analiza robustez.", {"start": 0, "end": 2, "quote": quote})

    def test_exact_offsets_remain_usable_even_when_the_quote_is_repeated(self):
        original = {"start": 8, "end": 14, "quote": "riesgo"}
        checked, changed = broker_evidence("riesgo. riesgo.", original)
        self.assertFalse(changed)
        self.assertEqual(checked, original)

    def test_public_evidence_contract_keeps_rejecting_incorrect_offsets(self):
        with self.assertRaises(ValueError):
            evidence("El backtesting comprueba resultados.", {"start": 0, "end": 1, "quote": "backtesting"})

    def test_malformed_model_evidence_is_not_repaired(self):
        for value in ({"start": True, "end": 2, "quote": "riesgo"},
                      {"start": 0, "end": 2, "quote": "riesgo", "authorize": True}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                broker_evidence("El riesgo.", value)


class GraphBrokerEvidenceIntegrationTests(unittest.TestCase):
    setUp = graph_tests.GraphTests.setUp
    tearDown = graph_tests.GraphTests.tearDown
    publish = graph_tests.GraphTests.publish
    graph = graph_tests.GraphTests.graph
    pair = graph_tests.GraphTests.pair
    analysis = graph_tests.GraphTests.analysis
    analyzed_pair = graph_tests.GraphTests.analyzed_pair

    def test_broker_extraction_repairs_unique_quotes_and_records_original_positions(self):
        a, _ = self.pair()
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        job = self.runtime.semantic_repository.get_job(self.graph.repository.jobs()[0]["job_id"])
        payload = self.analysis(a.note_id)
        for concept in payload["concepts"]:
            concept["evidence"].update(start=0, end=1)
        before = copy.deepcopy(payload)
        self.graph.process_job_result(job, payload, model={"model_used": "test-fixture"})
        stored = self.graph.repository.indexed(a.note_id)
        model = json.loads(stored["model_json"])
        self.assertEqual(model["evidence_resolution"]["algorithm"], "unique-literal/1")
        self.assertEqual(len(model["evidence_resolution"]["repairs"]), 2)
        self.assertEqual(model["evidence_resolution"]["repairs"][0]["model_end"], 1)
        self.assertEqual(payload, before)
        for concept in json.loads(stored["analysis_json"])["concepts"]:
            evidence(stored["text"], concept["evidence"])

    def test_broker_comparison_repairs_both_sides_without_changing_note_bytes(self):
        a, b = self.analyzed_pair()
        before = (a.vault_path.read_bytes(), b.vault_path.read_bytes())
        self.runtime.note_index.refresh_fragments()
        identifier = self.graph.schedule_comparisons(a.note_id)[0]
        payload = {"type": "COMPLEMENTS", "explanation": "Verifica métodos de robustez", "confidence": 0.9}
        for key, note in (("source", a), ("target", b)):
            text = self.graph.document(note.note_id)["text"]
            payload[key + "_evidence"] = {"start": 0, "end": 1, "quote": text.splitlines()[-1]}
        self.graph.process_job_result(self.runtime.semantic_repository.get_job(identifier), payload, model={})
        relation = self.graph.repository.relations()[0]
        self.assertEqual(len(json.loads(relation["model_json"])["evidence_resolution"]["repairs"]), 2)
        self.assertEqual((a.vault_path.read_bytes(), b.vault_path.read_bytes()), before)

    def test_chunk_quote_is_repaired_locally_before_global_offset_translation(self):
        note = long_notes.LongGraphTests.long_note(self)
        parts = long_notes.LongGraphTests.parts(self, note.note_id)
        context, identifier = parts[-1]
        payload = long_notes.LongGraphTests.answer(self, identifier)
        payload["concepts"][0]["evidence"].update(start=0, end=1)
        self.graph.process_job_result(self.runtime.semantic_repository.get_job(identifier), payload, model={})
        stored = self.graph.repository.context(identifier)
        local = stored["analysis"]["concepts"][0]["evidence"]
        doc = self.graph.document(note.note_id)
        part = doc["text"][context["start"]:context["end"]]
        evidence(part, local)
        self.assertGreater(context["start"] + local["start"], 64000)
        self.assertIsNone(self.graph.repository.indexed(note.note_id))
