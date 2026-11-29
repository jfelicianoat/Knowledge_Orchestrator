"""Graph regressions on an isolated vault; FakeNoteEditor is NOT a real Obsidian check."""

from __future__ import annotations

import asyncio
import json
import unittest
from contextlib import closing
from unittest.mock import patch

import httpx

from knowledge_orchestrator.api.application import KnowledgeApi
from knowledge_orchestrator.api.auth import ApiAuth
from knowledge_orchestrator.domain.knowledge import KnowledgeConflict
from knowledge_orchestrator.services.graph_content import END, START, digest, normalize, semantic_content
from knowledge_orchestrator.services.semantic_broker import SemanticBrokerProcessor
from tests import test_phase_six_semantic_maintenance as phase_six


def quote(text: str, value: str) -> dict:
    start = text.index(value)
    return {"start": start, "end": start + len(value), "quote": value}


class GraphTests(unittest.TestCase):
    setUp = phase_six.PhaseSixSemanticMaintenanceTests.setUp
    tearDown = phase_six.PhaseSixSemanticMaintenanceTests.tearDown
    publish = phase_six.PhaseSixSemanticMaintenanceTests.publish

    @property
    def graph(self):
        return self.runtime.knowledge_graph

    def pair(self):
        a = self.publish(
            "graph_a", "# Título engañoso SEO\n\n## Resumen\nEl backtesting y WFO evalúan estrategias de trading.\n"
        )
        b = self.publish(
            "graph_b", "# Otra cosa\n\nLa prueba retrospectiva y Walk Forward Optimization validan trading.\n"
        )
        return a, b

    def analysis(self, note_id: int) -> dict:
        doc = self.graph.document(note_id)
        return {
            "main_topic": "Trading",
            "secondary_topics": ["Estadística"],
            "subtopics": ["Robustez"],
            "concepts": [
                {
                    "canonical": name,
                    "domain": "trading",
                    "aliases": [],
                    "role": "primary",
                    "kind": "method",
                    "evidence": quote(doc["text"], doc["text"].splitlines()[-1]),
                }
                for name in ["backtesting", "walk forward optimization"]
            ],
        }

    def analyzed_pair(self):
        a, b = self.pair()
        for note in (a, b):
            self.graph.ingest_analysis(note.note_id, self.analysis(note.note_id), model={"model_used": "fixture"})
        return a, b

    def relation(self, a, b, *, manual=False, relation_type="COMPLEMENTS") -> str:
        da, db = self.graph.document(a.note_id), self.graph.document(b.note_id)
        return self.graph.ingest_comparison(
            a.note_id,
            b.note_id,
            {
                "type": relation_type,
                "explanation": "Comparte validación mediante backtesting y WFO.",
                "confidence": 0.95,
                "source_evidence": quote(da["text"], da["text"].splitlines()[-1]),
                "target_evidence": quote(db["text"], db["text"].splitlines()[-1]),
            },
            signals={"fts": True, "concepts": ["backtesting"]},
            model={"model_used": "fixture"},
            manual=manual,
        )

    def approve(self, identifier):
        relation = self.graph.repository.relation(identifier)
        return self.graph.decide(identifier, "APPROVED", expected_revision=relation["revision"])

    def apply(self, note_id):
        preview = self.graph.writer.preview(note_id)
        return self.graph.writer.apply(preview, expected_plan_hash=preview["plan_hash"])

    def test_excludes_title_properties_history_and_ko_links(self):
        content = "---\ntags: [seo]\n---\n# SEO\n\n## Resumen\nTrading.\n" + START + "\n[[SEO]]\n" + END
        content += "\n## Historial de revisiones\nSEO antiguo."
        text, summary = semantic_content(content)
        self.assertNotIn("SEO", text)
        self.assertEqual(summary, "Trading.")
        self.assertEqual(semantic_content(content.replace("# SEO", "# Cocina")), (text, summary))
        self.assertEqual(semantic_content("# Sin resumen\n\nCuerpo útil.")[0], "Cuerpo útil.")

    def test_contextual_normalization_and_multilingual_glossary(self):
        self.assertEqual(normalize("SQX", "trading"), normalize("StrategyQuant X", "trading"))
        self.assertEqual(
            normalize("LLM", "inteligencia artificial"),
            normalize("modelo de lenguaje de gran tamaño", "inteligencia artificial"),
        )
        self.assertNotEqual(normalize("opciones", "configuración"), normalize("opciones", "finanzas"))

    def test_dry_run_does_not_change_database_or_files(self):
        a, _ = self.pair()
        before = a.vault_path.read_bytes()
        with closing(self.runtime.database.connect()) as c:
            changes = c.total_changes
            rows = c.execute("SELECT count(*) FROM semantic_jobs").fetchone()[0]
            self.graph.schedule()
            self.graph.writer.preview(a.note_id)
            self.assertEqual(c.total_changes, changes)
            self.assertEqual(c.execute("SELECT count(*) FROM semantic_jobs").fetchone()[0], rows)
        self.assertEqual(a.vault_path.read_bytes(), before)

    def test_extraction_is_durable_and_uses_existing_private_broker_contract(self):
        a, _ = self.pair()
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        jobs = self.graph.repository.jobs()
        self.assertEqual(len(jobs), 1)
        job = self.runtime.semantic_repository.get_job(jobs[0]["job_id"])
        request = json.loads(job.request_json)
        self.assertEqual(request["risk"]["data_classification"], "local_only")
        self.assertEqual(request["idempotency_key"], job.idempotency_key)
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        self.assertEqual(len(self.graph.repository.jobs()), 1)
        self.assertEqual(len(self.runtime.semantic_repository.extraction_jobs(a.note_id)), 1)

    def test_pause_cancel_and_atomic_job_claim(self):
        a, _ = self.pair()
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        job_id = self.graph.repository.jobs()[0]["job_id"]
        self.graph.repository.configure(paused=True)
        self.assertIsNone(self.runtime.semantic_repository.claim_job(job_id))
        self.graph.repository.configure(paused=False)
        self.assertIsNotNone(self.runtime.semantic_repository.claim_job(job_id))
        self.assertIsNone(self.runtime.semantic_repository.claim_job(job_id))
        self.runtime.semantic_repository.recover_jobs()
        self.assertEqual(self.runtime.semantic_repository.get_job(job_id).status, "READY")
        self.graph.repository.cancel()
        self.assertEqual(self.runtime.semantic_repository.get_job(job_id).status, "ERROR")

    def test_rejects_fabricated_evidence_and_unknown_fields(self):
        a, _ = self.pair()
        payload = self.analysis(a.note_id)
        payload["concepts"][0]["evidence"]["quote"] = "inventado"
        with self.assertRaises(ValueError):
            self.graph.ingest_analysis(a.note_id, payload, model={})
        payload = self.analysis(a.note_id)
        payload["authorize"] = True
        with self.assertRaises(ValueError):
            self.graph.ingest_analysis(a.note_id, payload, model={})

    def test_shared_context_retrieves_candidates_and_persists_explanation(self):
        a, b = self.analyzed_pair()
        self.runtime.note_index.refresh_fragments()
        candidates = self.graph.candidates(a.note_id)
        self.assertEqual(candidates[0]["note_id"], b.note_id)
        identifier = self.relation(a, b)
        self.assertEqual(self.graph.repository.relation(identifier)["status"], "PENDING")
        self.assertEqual(self.relation(a, b), identifier)
        self.assertEqual(len(self.graph.repository.relations()), 1)
        self.assertTrue(self.graph.schedule_comparisons(a.note_id))

    def test_manual_rejection_and_block_survive_new_extraction(self):
        a, b = self.analyzed_pair()
        identifier = self.relation(a, b)
        self.graph.decide(identifier, "BLOCKED", expected_revision=1)
        self.graph.ingest_analysis(a.note_id, self.analysis(a.note_id), model={})
        self.relation(a, b)
        self.assertEqual(self.graph.repository.relation(identifier)["status"], "BLOCKED")
        self.graph.decide(identifier, "REJECTED", expected_revision=2)
        self.relation(a, b)
        self.assertEqual(self.graph.repository.relation(identifier)["status"], "REJECTED")
        self.assertEqual(self.relation(a, b, relation_type="RELATED_TO"), identifier)
        self.assertEqual(len(self.graph.repository.relations()), 1)

    def test_manual_relation_requires_quotes_and_review(self):
        a, b = self.pair()
        identifier = self.graph.manual_relation(
            a.note_id, b.note_id, "RELATED_TO", "backtesting", "prueba retrospectiva", "Conexión revisable"
        )
        self.assertEqual(self.graph.repository.relation(identifier)["status"], "PENDING")
        self.assertEqual(self.graph.repository.relation(identifier)["provenance"], "manual")

    def test_safe_materialization_and_exact_reversion_with_crlf(self):
        a, b = self.analyzed_pair()
        identifier = self.relation(a, b)
        self.approve(identifier)
        original = a.vault_path.read_bytes()
        initial_hash = self.graph.document(a.note_id)["semantic_hash"]
        preview = self.graph.writer.preview(a.note_id)
        self.assertTrue("[[" in preview["after"] or "](" in preview["after"])
        self.assertIn(START, preview["after"])
        write_id = self.graph.writer.apply(preview, expected_plan_hash=preview["plan_hash"])
        self.assertEqual(self.graph.document(a.note_id)["semantic_hash"], initial_hash)
        self.assertEqual(self.apply(a.note_id), "")
        reverted = self.graph.writer.reversion_preview(write_id)
        self.graph.writer.apply(reverted, expected_plan_hash=reverted["plan_hash"])
        self.assertEqual(a.vault_path.read_bytes(), original)

    def test_concurrent_edit_prevents_apply_and_revert(self):
        a, b = self.analyzed_pair()
        self.approve(self.relation(a, b))
        preview = self.graph.writer.preview(a.note_id)
        a.vault_path.write_bytes(a.vault_path.read_bytes() + b"\nEdicion humana.")
        with self.assertRaises(KnowledgeConflict):
            self.graph.writer.apply(preview, expected_plan_hash=preview["plan_hash"])
        self.assertTrue(a.vault_path.read_bytes().endswith(b"Edicion humana."))

    def test_concurrent_decision_invalidates_preview(self):
        a, b = self.analyzed_pair()
        relation = self.approve(self.relation(a, b))
        preview = self.graph.writer.preview(a.note_id)
        self.graph.decide(relation["relation_id"], "BLOCKED", expected_revision=relation["revision"])
        with self.assertRaises(KnowledgeConflict):
            self.graph.writer.apply(preview, expected_plan_hash=preview["plan_hash"])

    def test_recovery_after_write_before_commit(self):
        a, b = self.analyzed_pair()
        self.approve(self.relation(a, b))
        preview = self.graph.writer.preview(a.note_id)

        def crash(stage):
            if stage == "graph_replaced":
                raise RuntimeError("Simulated power loss")

        self.graph.writer.checkpoint = crash
        with self.assertRaises(RuntimeError):
            self.graph.writer.apply(preview, expected_plan_hash=preview["plan_hash"])
        self.graph.writer.checkpoint = lambda _: None
        self.graph.writer.recover()
        self.assertEqual(self.graph.document(a.note_id)["content_hash"], preview["result_hash"])
        self.assertEqual(self.graph.writer.history(a.note_id)[0]["status"], "APPLIED")

    def test_human_edit_after_bridge_receipt_is_never_overwritten(self):
        a, b = self.analyzed_pair()
        self.approve(self.relation(a, b))
        preview = self.graph.writer.preview(a.note_id)

        def edit(stage):
            if stage == "graph_replaced":
                a.vault_path.write_bytes(a.vault_path.read_bytes() + b"\nHumano")

        self.graph.writer.checkpoint = edit
        with self.assertRaises(KnowledgeConflict):
            self.graph.writer.apply(preview, expected_plan_hash=preview["plan_hash"])
        self.assertTrue(a.vault_path.read_bytes().endswith(b"Humano"))

    def test_retired_or_missing_note_is_not_a_link_target(self):
        a, b = self.analyzed_pair()
        identifier = self.relation(a, b)
        self.approve(identifier)
        self.apply(a.note_id)
        b.vault_path.unlink()
        self.graph.refresh_validity()
        self.assertEqual(self.graph.repository.relation(identifier)["status"], "STALE")
        self.apply(a.note_id)
        self.assertNotIn(START, a.vault_path.read_bytes().decode("utf-8"))

    def test_identity_survives_move_and_preview_uses_new_path(self):
        a, b = self.analyzed_pair()
        self.approve(self.relation(a, b))
        old_preview = self.graph.writer.preview(a.note_id)
        moved = b.vault_path.with_name("movida.md")
        b.vault_path.rename(moved)
        self.runtime.note_reconciliation.relocate(b.note_id, moved)
        preview = self.graph.writer.preview(a.note_id)
        self.assertIn("movida", preview["after"])
        self.assertNotEqual(old_preview["plan_hash"], preview["plan_hash"])
        self.assertEqual(self.graph.repository.indexed(b.note_id)["note_id"], b.note_id)

    def test_wrong_plan_hash_and_injected_replacement_are_rejected(self):
        a, b = self.analyzed_pair()
        self.approve(self.relation(a, b))
        preview = self.graph.writer.preview(a.note_id)
        preview["after"] = "# Texto malicioso"
        with self.assertRaises(KnowledgeConflict):
            self.graph.writer.apply(preview, expected_plan_hash=digest("forged"))

    def test_materialization_does_not_reschedule_semantic_analysis(self):
        a, b = self.analyzed_pair()
        self.approve(self.relation(a, b))
        self.apply(a.note_id)
        result = self.graph.schedule(dry_run=False)
        self.assertEqual(result["pending"], [])

    def test_automatic_publication_cannot_be_enabled(self):
        with self.assertRaises(ValueError):
            self.graph.repository.configure(auto_publish=True)
        self.assertFalse(self.graph.status()["automatic_publication_certified"])

    def test_read_api_authentication_and_review_scope(self):
        a, b = self.analyzed_pair()
        identifier = self.relation(a, b)
        token = "reader-graph-test-token-" * 3
        app = KnowledgeApi(self.runtime, ApiAuth([{"name": "reader", "token": token, "scopes": ["read"]}]))
        with httpx.Client(transport=httpx.WSGITransport(app), base_url="http://localhost/api/v1/") as client:
            self.assertEqual(client.get("graph").status_code, 401)
            headers = {"Authorization": "Bearer " + token}
            self.assertEqual(client.get(f"graph/notes/{a.note_id}", headers=headers).status_code, 200)
            self.assertEqual(
                client.patch(
                    f"graph/relations/{identifier}",
                    headers=headers,
                    json={"status": "APPROVED", "expected_revision": 1},
                ).status_code,
                403,
            )

    def test_broker_offline_keeps_retry_and_published_note(self):
        from knowledge_orchestrator.integrations.broker_client import TransientBrokerError

        a, _ = self.pair()
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        job_id = self.graph.repository.jobs()[0]["job_id"]
        client = self.runtime.semantic_broker.client
        with patch.object(client, "create_task", side_effect=TransientBrokerError("offline")):
            processor = SemanticBrokerProcessor(
                self.runtime.semantic_repository, self.runtime.semantic_maintenance, client
            )
            asyncio.run(processor.dispatch_once())
        self.assertEqual(self.runtime.semantic_repository.get_job(job_id).status, "READY")
        self.assertTrue(a.vault_path.exists())

    def test_crlf_bytes_and_properties_survive_apply_and_reversion(self):
        a, b = self.analyzed_pair()
        original = a.vault_path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        a.vault_path.write_bytes(original)
        self.runtime.note_reconciliation.adopt_external_version(a.note_id, digest(original.decode("utf-8")))
        self.approve(self.relation(a, b))
        write_id = self.apply(a.note_id)
        after = a.vault_path.read_bytes()
        self.assertTrue(after.startswith(original))
        generated = after[len(original) :]
        self.assertNotIn(b"\n", generated.replace(b"\r\n", b""))
        plan = self.graph.writer.reversion_preview(write_id)
        self.graph.writer.apply(plan, expected_plan_hash=plan["plan_hash"])
        self.assertEqual(a.vault_path.read_bytes(), original)

    def test_reconciliation_and_retirement_invalidate_incoming_relations(self):
        a, b = self.analyzed_pair()
        identifier = self.relation(a, b)
        self.approve(identifier)
        b.vault_path.unlink()
        self.runtime.knowledge.reconcile([b.note_id])
        self.assertEqual(self.graph.repository.relation(identifier)["status"], "STALE")

    def test_retirement_invalidates_without_background_scan(self):
        a, b = self.analyzed_pair()
        identifier = self.relation(a, b)
        self.approve(identifier)
        self.runtime.note_reconciliation.retire(b.note_id)
        self.assertEqual(self.graph.repository.relation(identifier)["status"], "STALE")

    def test_existing_manual_markdown_link_is_preserved_and_not_duplicated(self):
        from urllib.parse import quote as url_quote

        a, b = self.analyzed_pair()
        manual = "\nEnlace humano: [Mi referencia](" + url_quote(b.vault_path.name) + ")\n"
        content = a.vault_path.read_bytes().decode("utf-8") + manual
        a.vault_path.write_bytes(content.encode("utf-8"))
        self.runtime.note_reconciliation.adopt_external_version(a.note_id, digest(content))
        self.graph.ingest_analysis(a.note_id, self.analysis(a.note_id), model={})
        self.approve(self.relation(a, b))
        preview = self.graph.writer.preview(a.note_id)
        self.assertEqual(preview["after"], content)
        self.assertIn(manual, preview["after"])

    def test_vector_candidates_require_same_model_digest_and_dimensions(self):
        from knowledge_orchestrator.services.note_index import EmbeddingModel, _pack

        a, b = self.analyzed_pair()
        self.runtime.note_index.refresh_fragments()
        model = EmbeddingModel("ollama", "local", "fixture-vector")
        self.runtime.note_index.set_model(model)
        with self.runtime.database.transaction(immediate=True) as c:
            for note, model_digest in ((a, "old"), (b, "new")):
                fragment = c.execute(
                    "SELECT fragment_id FROM note_fragments WHERE note_id=?", (note.note_id,)
                ).fetchone()[0]
                c.execute(
                    "INSERT INTO fragment_embeddings(fragment_id,model_key,digest,dimensions,vector) "
                    "VALUES (?,?,?,?,?)",
                    (fragment, model.key, model_digest, 4, _pack([1.0, 0.0, 0.0, 0.0])),
                )
        self.runtime.note_index.refresh_graph_buckets()
        candidates = self.graph.candidates(a.note_id)
        self.assertNotIn("cosine", candidates[0]["signals"])
        with self.runtime.database.transaction(immediate=True) as c:
            c.execute("UPDATE fragment_embeddings SET digest='old'")
        self.runtime.note_index.refresh_graph_buckets()
        candidates = self.graph.candidates(a.note_id)
        self.assertAlmostEqual(candidates[0]["signals"]["cosine"], 1.0)

    def test_full_request_replay_with_other_payload_is_a_conflict(self):
        a, b = self.pair()
        self.graph.schedule(note_id=a.note_id, force=True, dry_run=False, request_key="user:request")
        with self.assertRaises(KnowledgeConflict):
            self.graph.schedule(note_id=b.note_id, force=True, dry_run=False, request_key="user:request")

    def test_reconciliation_during_own_write_does_not_invalidate_the_relation(self):
        a, b = self.analyzed_pair()
        identifier = self.relation(a, b)
        self.approve(identifier)
        self.graph.writer.checkpoint = lambda stage: (
            self.runtime.knowledge.reconcile([a.note_id]) if stage == "graph_replaced" else None
        )
        self.apply(a.note_id)
        self.assertEqual(self.graph.repository.relation(identifier)["status"], "APPROVED")
        self.assertEqual(self.graph.writer.history(a.note_id)[0]["status"], "APPLIED")

    def test_graph_jobs_do_not_shadow_claim_extraction_coverage_or_errors(self):
        from knowledge_orchestrator.ui.operations_snapshots import OperationsSnapshots
        a, _ = self.pair()
        snapshots = OperationsSnapshots(self.runtime.database)
        before = snapshots.knowledge_coverage()
        self.graph.schedule(note_id=a.note_id, force=True, dry_run=False)
        job_id = self.graph.repository.jobs()[0]['job_id']
        self.runtime.semantic_repository.fail_job(job_id, 'GRAPH_FIXTURE_FAILURE', 'Controlled failure')
        self.assertEqual(snapshots.knowledge_coverage(), before)
        self.assertNotIn(a.note_id, snapshots.failed_analysis_targets()[0])
