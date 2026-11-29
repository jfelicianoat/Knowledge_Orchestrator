"""Long-note extraction and excerpt mapping with isolated, explicitly simulated inference."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from knowledge_orchestrator.domain.knowledge import KnowledgeConflict
from knowledge_orchestrator.services.graph_content import (
    ANALYSIS_CHARS,
    analysis_spans,
    digest,
    mapped_evidence,
)
from knowledge_orchestrator.services.knowledge_graph import KnowledgeGraphService
from tests import test_knowledge_graph as graph_tests

quote = graph_tests.quote


class LongGraphTests(unittest.TestCase):
    setUp = graph_tests.GraphTests.setUp
    tearDown = graph_tests.GraphTests.tearDown
    publish = graph_tests.GraphTests.publish
    graph = graph_tests.GraphTests.graph

    def long_note(self, name="long_graph"):
        marker = "Contenido inicial de la nota de ensayo."
        note = self.publish(name, marker)
        body = (
            "# Nombre auxiliar\n\n## Resumen\nValidación de estrategias.\n\n## Desarrollo\n"
            + "El análisis histórico comprueba estrategias sin anticipar el futuro. 🧪\n" * 1100
            + "\n## Conclusión\nWalk Forward Optimization verifica la robustez.\n"
        )
        content = note.vault_path.read_bytes().decode("utf-8").replace(marker, body)
        note.vault_path.write_bytes(content.encode("utf-8"))
        self.runtime.note_reconciliation.adopt_external_version(note.note_id, digest(content))
        return note

    def parts(self, note_id):
        self.graph.schedule(note_id=note_id, dry_run=False)
        return sorted(
            [(self.graph.repository.context(j["job_id"]), j["job_id"])
             for j in self.graph.repository.jobs() if j["note_id"] == note_id],
            key=lambda pair: pair[0]["part_index"],
        )

    def answer(self, identifier, *, canonical="backtesting", main="Trading"):
        context = self.graph.repository.context(identifier)
        text = self.graph.document(context["note_id"])["text"][context["start"]:context["end"]]
        # A controlled fixture, never a claim about a real model's semantic accuracy.
        quoted = text[-min(60, len(text)):]
        return {
            "main_topic": main, "secondary_topics": [], "subtopics": [],
            "concepts": [{
                "canonical": canonical, "domain": "trading", "aliases": [],
                "role": "primary", "kind": "method", "evidence": quote(text, quoted),
            }],
        }

    def deliver(self, identifier, payload):
        repository = self.runtime.semantic_repository
        self.assertIsNotNone(repository.claim_job(identifier))
        repository.accept_job(identifier, {"task_id": "fixture-" + identifier, "status_url": "/tasks/fixture"})
        job, text = repository.update_job_status(
            identifier, {"status": "success", "result": {"assistant_content": json.dumps(payload)}}
        )
        self.runtime.semantic_maintenance.process_job_result(job, text)
        repository.complete_job(identifier)

    def test_chunks_cover_every_non_whitespace_character_with_original_unicode_offsets(self):
        text = ("Párrafo áéí 😀 con contenido.\n\n" * 3000) + "x" * 25000
        spans = analysis_spans(text)
        self.assertGreater(len(spans), 2)
        cursor = 0
        for start, end in spans:
            self.assertFalse(text[cursor:start].strip())
            self.assertLessEqual(end - start, ANALYSIS_CHARS)
            cursor = end
        self.assertFalse(text[cursor:].strip())

    def test_long_note_finishes_only_after_all_parts_and_survives_service_restart(self):
        note = self.long_note()
        before = note.vault_path.read_bytes()
        parts = self.parts(note.note_id)
        self.assertGreater(len(parts), 5)
        self.deliver(parts[-1][1], self.answer(parts[-1][1], canonical="WFO", main="Secundario"))
        self.assertIsNone(self.graph.repository.indexed(note.note_id))
        # Recreate the service over persisted state, without recreating the queue or results.
        graph = KnowledgeGraphService(
            self.runtime.database, self.graph.vault, self.runtime.semantic_maintenance, self.runtime.note_index
        )
        self.runtime.semantic_maintenance.graph_handler = graph
        with patch.object(graph, "schedule_comparisons") as comparisons:
            for context, identifier in parts[:-1]:
                main = "Trading" if context["part_index"] == 0 else "Otro"
                self.deliver(identifier, self.answer(identifier, main=main))
            comparisons.assert_called_once_with(note.note_id)
        indexed = graph.repository.indexed(note.note_id)
        analysis = json.loads(indexed["analysis_json"])
        self.assertEqual(analysis["main_topic"], "Trading")
        self.assertEqual(len(analysis["concepts"]), 2)
        last = next(c for c in analysis["concepts"] if c["canonical"] == "WFO")["evidence"]
        self.assertGreater(last["start"], 64000)
        self.assertEqual(indexed["text"][last["start"]:last["end"]], last["quote"])
        self.assertEqual(len(json.loads(indexed["model_json"])["parts"]), len(parts))
        self.assertEqual(note.vault_path.read_bytes(), before)

    def test_scheduling_is_idempotent_and_explicit_cancel_resume_keeps_completed_parts(self):
        note = self.long_note()
        parts = self.parts(note.note_id)
        first = parts[0][1]
        self.deliver(first, self.answer(first))
        self.graph.repository.cancel()
        self.parts(note.note_id)
        self.assertEqual(len(self.graph.repository.jobs()), len(parts))
        self.assertEqual(self.runtime.semantic_repository.get_job(first).status, "SUCCESS")
        for _, identifier in parts[1:]:
            self.assertEqual(self.runtime.semantic_repository.get_job(identifier).status, "READY")
        self.assertIsNotNone(self.graph.repository.context(first)["analysis"])

    def test_fabricated_chunk_evidence_never_promotes_partial_index(self):
        note = self.long_note()
        parts = self.parts(note.note_id)
        identifier = parts[-1][1]
        payload = self.answer(identifier)
        payload["concepts"][0]["evidence"]["quote"] = "cita inexistente"
        with self.assertRaises(ValueError):
            self.deliver(identifier, payload)
        self.assertNotIn("analysis", self.graph.repository.context(identifier))
        self.assertIsNone(self.graph.repository.indexed(note.note_id))

    def test_edited_note_rejects_stale_chunk_result_after_reconciliation(self):
        note = self.long_note()
        identifier = self.parts(note.note_id)[0][1]
        payload = self.answer(identifier)
        content = note.vault_path.read_bytes().decode("utf-8") + "\nContenido cambiado."
        note.vault_path.write_bytes(content.encode("utf-8"))
        self.runtime.note_reconciliation.adopt_external_version(note.note_id, digest(content))
        with self.assertRaises(KnowledgeConflict):
            self.deliver(identifier, payload)
        self.assertIsNone(self.graph.repository.indexed(note.note_id))

    def test_comparison_uses_bounded_tail_evidence_and_maps_back_to_full_document(self):
        a, b = self.long_note("long_a"), self.long_note("long_b")
        for note in (a, b):
            payload = graph_tests.GraphTests.analysis(self, note.note_id)
            self.graph.ingest_analysis(note.note_id, payload, model={"fixture": True})
        with patch.object(self.graph, "candidates", return_value=[{"note_id": b.note_id, "signals": {"fts": True}}]):
            identifier = self.graph.schedule_comparisons(a.note_id)[0]
        context = self.graph.repository.context(identifier)
        payload = {
            "type": "RELATED_TO", "explanation": "Evidencias de la conclusión", "confidence": 0.9,
        }
        for name in ("source", "target"):
            text = self.graph.document(context[name + "_id"])["text"]
            spans = context[name + "_spans"]
            view = "\n\n".join(text[s["start"]:s["end"]] for s in spans)
            self.assertLessEqual(len(view), ANALYSIS_CHARS)
            payload[name + "_evidence"] = quote(view, "Walk Forward Optimization verifica la robustez.")
        self.deliver(identifier, payload)
        relation = self.graph.repository.relations()[0]
        for value in json.loads(relation["evidence_json"]).values():
            self.assertGreater(value["start"], 64000)
        request = json.loads(self.runtime.semantic_repository.get_job(identifier).request_json)
        self.assertLess(len(request["content"]["prompt"]), 35000)

    def test_artificial_quote_crossing_excerpt_boundary_is_rejected(self):
        text = "abc---def"
        spans = [{"start": 0, "end": 3, "offset": 0}, {"start": 6, "end": 9, "offset": 5}]
        with self.assertRaises(ValueError):
            mapped_evidence(text, "abc\n\ndef", spans, {"start": 2, "end": 6, "quote": "c\n\nd"})

    def test_long_note_without_summary_is_indexed_without_losing_distinct_concepts(self):
        note = self.long_note()
        content = note.vault_path.read_bytes().decode("utf-8").replace("## Resumen", "## Introducción")
        note.vault_path.write_bytes(content.encode("utf-8"))
        self.runtime.note_reconciliation.adopt_external_version(note.note_id, digest(content))
        parts = self.parts(note.note_id)
        for context, identifier in parts:
            payload = self.answer(identifier)
            prototype = payload["concepts"][0]
            payload["concepts"] = [
                {**prototype, "canonical": f"Concepto específico {context['part_index']}-{index}"}
                for index in range(10)
            ]
            self.deliver(identifier, payload)
        indexed = self.graph.repository.indexed(note.note_id)
        self.assertEqual(indexed["summary"], indexed["text"])
        self.assertEqual(len(json.loads(indexed["analysis_json"])["concepts"]), 10 * len(parts))
        self.assertEqual(len(self.graph.repository.concepts(note.note_id)), 10 * len(parts))
        self.assertGreater(10 * len(parts), 50)

    def test_failed_part_never_marks_note_complete_and_force_creates_a_new_batch(self):
        note = self.long_note()
        parts = self.parts(note.note_id)
        for _, identifier in parts[:-1]:
            self.deliver(identifier, self.answer(identifier))
        self.runtime.semantic_repository.fail_job(parts[-1][1], "BROKER_UNAVAILABLE", "Ensayo sin red")
        self.assertIsNone(self.graph.repository.indexed(note.note_id))
        self.graph.schedule(note_id=note.note_id, force=True, dry_run=False, request_key="retry-long")
        jobs = self.graph.repository.jobs()
        self.assertEqual(len(jobs), 2 * len(parts))
        self.assertEqual(sum(j["status"] == "READY" for j in jobs), len(parts))
        self.assertTrue(note.vault_path.exists())

    def test_long_note_dry_run_creates_no_jobs_or_partial_results(self):
        note = self.long_note()
        before = note.vault_path.read_bytes()
        plan = self.graph.schedule(note_id=note.note_id)
        self.assertEqual(plan["pending"], [note.note_id])
        self.assertEqual(plan["conflicts"], [])
        self.assertEqual(self.graph.repository.jobs(), [])
        self.assertEqual(note.vault_path.read_bytes(), before)
