"""Independent arbiter checks. Isolated temporary vault, never production data."""
from __future__ import annotations

import asyncio
import json
import unittest
from contextlib import closing

import httpx

from knowledge_orchestrator.api.application import KnowledgeApi
from knowledge_orchestrator.api.auth import ApiAuth
from knowledge_orchestrator.domain.knowledge import KnowledgeConflict
from knowledge_orchestrator.services.graph_content import END, START
from knowledge_orchestrator.services.note_index import fragment_note
from knowledge_orchestrator.services.semantic_broker import SemanticBrokerProcessor
from tests import test_knowledge_graph as graph_tests
from tests import test_phase_six_semantic_maintenance as phase_six

quote = graph_tests.quote


class GraphAdversarialTests(unittest.TestCase):
    setUp = phase_six.PhaseSixSemanticMaintenanceTests.setUp
    tearDown = phase_six.PhaseSixSemanticMaintenanceTests.tearDown
    publish = phase_six.PhaseSixSemanticMaintenanceTests.publish
    pair = graph_tests.GraphTests.pair
    analysis = graph_tests.GraphTests.analysis
    analyzed_pair = graph_tests.GraphTests.analyzed_pair
    relation = graph_tests.GraphTests.relation
    approve = graph_tests.GraphTests.approve
    apply = graph_tests.GraphTests.apply
    extraction = staticmethod(phase_six.PhaseSixSemanticMaintenanceTests.extraction)
    prepare_candidate = phase_six.PhaseSixSemanticMaintenanceTests.prepare_candidate

    @property
    def graph(self):
        return self.runtime.knowledge_graph

    def test_managed_markers_inside_documented_code_are_not_owned(self):
        """A tutorial may show the KO format; that example is human content."""
        body = '# Example\n\nHuman introduction.\n\n```markdown\n' + START
        body += '\nHuman example that must survive.\n' + END + '\n```\n\nHuman conclusion.\n'
        a = self.publish('arbiter_example', body)
        b = self.publish('arbiter_other', '# Other\n\nHuman introduction.\n')
        identifier = self.graph.manual_relation(a.note_id, b.note_id, 'RELATED_TO',
                                                'Human introduction.', 'Human introduction.', 'A manual relation')
        self.approve(identifier)
        original = a.vault_path.read_bytes().decode('utf-8')
        try:
            preview = self.graph.writer.preview(a.note_id)
        except KnowledgeConflict:
            return  # Failing closed is acceptable for an ambiguous original block.
        self.assertIn('Human example that must survive.', preview['after'],
                      'The renderer deletes a human code sample merely because it contains KO markers')
        self.assertIn(body, preview['after'], 'A code example must remain byte-for-byte intact')
        self.assertEqual(a.vault_path.read_bytes().decode('utf-8'), original)

    def test_unrelated_recheck_invalidates_previous_automatic_suggestion(self):
        a, b = self.analyzed_pair()
        identifier = self.relation(a, b)
        da, db = self.graph.document(a.note_id), self.graph.document(b.note_id)
        self.graph.ingest_comparison(a.note_id, b.note_id, {
            'type': 'UNRELATED', 'explanation': 'Recheck found no meaningful connection.', 'confidence': .99,
            'source_evidence': quote(da['text'], da['text'].splitlines()[-1]),
            'target_evidence': quote(db['text'], db['text'].splitlines()[-1]),
        }, signals={'fts': True}, model={'model_used': 'second-model'})
        self.assertNotEqual(self.graph.repository.relation(identifier)['status'], 'PENDING',
                            'A negative recheck must retire an older automatic pending suggestion')

    def test_fts_fragments_do_not_include_generated_graph_links(self):
        a, b = self.analyzed_pair()
        self.approve(self.relation(a, b))
        self.apply(a.note_id)
        doc = self.graph.document(a.note_id)
        fragments = fragment_note(doc['content'])
        indexed = '\n'.join(text for _, text in fragments)
        self.assertNotIn(START, indexed, 'Generated links contaminate the shared FTS/embedding index')
        self.assertNotIn('[[', indexed, 'The new graph is feeding its own generated links into retrieval')

    def test_cancelled_incremental_job_can_be_resumed_without_duplicate_identity(self):
        a, _ = self.pair()
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        job_id = self.graph.repository.jobs()[0]['job_id']
        self.graph.repository.cancel()
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        self.assertEqual(self.runtime.semantic_repository.get_job(job_id).status, 'READY',
                         'Ordinary resumption silently leaves the deterministic job cancelled forever')

    def test_evidence_alias_is_reused_for_a_later_equivalent_concept(self):
        a, b = self.pair()
        pa, pb = self.analysis(a.note_id), self.analysis(b.note_id)
        pa['concepts'] = [pa['concepts'][0]]
        pb['concepts'] = [pb['concepts'][0]]
        pa['concepts'][0].update(canonical='custom robust validation', aliases=['CRV'])
        pb['concepts'][0].update(canonical='CRV', aliases=[])
        self.graph.ingest_analysis(a.note_id, pa, model={'model_used': 'fixture'})
        self.graph.ingest_analysis(b.note_id, pb, model={'model_used': 'fixture'})
        first = self.graph.repository.concepts(a.note_id)[0]['concept_id']
        second = self.graph.repository.concepts(b.note_id)[0]['concept_id']
        with closing(self.runtime.database.connect(readonly=True)) as c:
            self.assertIsNotNone(c.execute('SELECT * FROM graph_aliases WHERE alias=?', ('crv',)).fetchone())
        self.assertEqual(first, second, 'Stored aliases are never consulted during later normalization')

    def test_isolated_filter_is_a_supported_boolean_query(self):
        token = 'arbiter-test-token-' * 3
        app = KnowledgeApi(self.runtime, ApiAuth([{'name': 'arbiter', 'token': token, 'scopes': ['read']}]))
        with httpx.Client(transport=httpx.WSGITransport(app), base_url='http://localhost/api/v1/') as client:
            response = client.get('graph/notes?isolated=true', headers={'Authorization': 'Bearer ' + token})
        self.assertEqual(response.status_code, 200, response.text)

    def test_forced_reindex_obeys_api_idempotency_key(self):
        a, _ = self.pair()
        token = 'arbiter-test-token-' * 3
        app = KnowledgeApi(self.runtime, ApiAuth([{'name': 'arbiter', 'token': token, 'scopes': ['governance']}]))
        headers = {'Authorization': 'Bearer ' + token, 'Idempotency-Key': 'arbiter-reindex-0001'}
        payload = {'note_id': a.note_id, 'force': True, 'dry_run': False}
        with httpx.Client(transport=httpx.WSGITransport(app), base_url='http://localhost/api/v1/') as client:
            first = client.post('graph/reindex', headers=headers, json=payload)
            second = client.post('graph/reindex', headers=headers, json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(len(self.graph.repository.jobs()), 1, 'Same authorized API request schedules duplicate work')

    def test_completed_queue_extraction_is_integrated_with_real_domain_job(self):
        a, _ = self.pair()
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        job_id = self.graph.repository.jobs()[0]['job_id']
        self.runtime.semantic_repository.claim_job(job_id)
        self.runtime.semantic_repository.accept_job(job_id, {'task_id': 'arbiter-graph-job', 'status_url': '/x'})
        analysis = self.analysis(a.note_id)

        class CompletedBroker:
            async def get_task(self, *args, **kwargs):
                return {'status': 'completed', 'result': {'assistant_content': json.dumps(analysis),
                                                         'model_used': 'fixture-local-model'}}

        processor = SemanticBrokerProcessor(self.runtime.semantic_repository,
                                             self.runtime.semantic_maintenance, CompletedBroker())
        asyncio.run(processor.poll_once())
        self.assertEqual(self.runtime.semantic_repository.get_job(job_id).status, 'SUCCESS',
                         'Production queue result cannot be integrated via SemanticJob domain model')
        self.assertIsNotNone(self.graph.repository.indexed(a.note_id))

    def test_graph_edit_cannot_change_evidence_reserved_by_semantic_application(self):
        _, source, candidate_id, _, new_quote = self.prepare_candidate()
        third = self.publish('arbiter_third', '# Other\n\nA comparison note.\n')
        relation = self.graph.manual_relation(source.note_id, third.note_id, 'RELATED_TO',
                                                new_quote, 'A comparison note.', 'Manual connection')
        self.approve(relation)
        preview = self.graph.writer.preview(source.note_id)
        self.runtime.semantic_maintenance.compare(candidate_id, {
            'relation': 'SUPERSEDES', 'confidence': .95, 'impact': 'HIGH',
            'rationale': 'New local evidence.', 'replacement_text': new_quote})

        def crash(stage):
            if stage == 'semantic_intent':
                raise RuntimeError('Simulated interruption after reserving source evidence')

        self.runtime.semantic_maintenance.checkpoint = crash
        with self.assertRaises(RuntimeError):
            self.runtime.semantic_maintenance.approve(candidate_id)
        with self.assertRaises(KnowledgeConflict):
            self.graph.writer.apply(preview, expected_plan_hash=preview['plan_hash'])

    def test_background_incremental_does_not_silently_undo_user_cancellation(self):
        a, _ = self.pair()
        self.graph.repository.configure(incremental=True)
        self.graph.schedule(note_id=a.note_id, dry_run=False)
        job_id = self.graph.repository.jobs()[0]['job_id']
        self.graph.repository.cancel()
        self.graph._next_scan = 0
        self.graph.incremental_tick()
        self.assertEqual(self.runtime.semantic_repository.get_job(job_id).status, 'ERROR',
                         'A background scan must not silently reenable work explicitly cancelled by the user')

    def test_completed_comparison_queue_supports_new_note_extending_old_note(self):
        a, b = self.analyzed_pair()
        self.runtime.note_index.refresh_fragments()
        jobs = self.graph.schedule_comparisons(a.note_id)
        self.assertTrue(jobs)
        job_id = jobs[0]
        context = self.graph.repository.context(job_id)
        source = self.graph.document(context['source_id'])
        target = self.graph.document(context['target_id'])
        payload = {
            'type': 'EXTENDS', 'direction': 'reverse', 'explanation': 'The newer note extends the older note.',
            'confidence': .95,
            'source_evidence': quote(source['text'], source['text'].splitlines()[-1]),
            'target_evidence': quote(target['text'], target['text'].splitlines()[-1]),
        }
        self.runtime.semantic_repository.claim_job(job_id)
        self.runtime.semantic_repository.accept_job(job_id, {'task_id': 'arbiter-comparison-job', 'status_url': '/x'})

        class CompletedBroker:
            async def get_task(self, *args, **kwargs):
                return {'status': 'completed', 'result': {'assistant_content': json.dumps(payload),
                                                         'model_used': 'fixture-local-model'}}

        processor = SemanticBrokerProcessor(self.runtime.semantic_repository,
                                             self.runtime.semantic_maintenance, CompletedBroker())
        asyncio.run(processor.poll_once())
        self.assertEqual(self.runtime.semantic_repository.get_job(job_id).status, 'SUCCESS')
        relations = self.graph.repository.relations(a.note_id, relation_type='EXTENDS')
        self.assertEqual(len(relations), 1)
        self.assertEqual((relations[0]['source_id'], relations[0]['target_id']), (b.note_id, a.note_id))

    def test_stale_lsh_bucket_never_compares_a_replaced_embedding_digest(self):
        from knowledge_orchestrator.services.note_index import EmbeddingModel, _pack

        a, b = self.analyzed_pair()
        self.runtime.note_index.refresh_fragments()
        model = EmbeddingModel('ollama', 'local', 'arbiter-vector')
        self.runtime.note_index.set_model(model)
        with self.runtime.database.transaction(immediate=True) as c:
            for note in (a, b):
                fragment = c.execute('SELECT fragment_id FROM note_fragments WHERE note_id=?',
                                     (note.note_id,)).fetchone()[0]
                c.execute('INSERT INTO fragment_embeddings(fragment_id,model_key,digest,dimensions,vector) '
                          'VALUES (?,?,?,?,?)', (fragment, model.key, 'old-digest', 4, _pack([1., 0., 0., 0.])))
        self.runtime.note_index.refresh_graph_buckets()
        with self.runtime.database.transaction(immediate=True) as c:
            c.execute("UPDATE fragment_embeddings SET digest='new-digest' WHERE fragment_id IN "
                      '(SELECT fragment_id FROM note_fragments WHERE note_id=?)', (b.note_id,))
        # Backfill is deliberately delayed: its bounded 512/cycle nature makes this a normal state.
        candidates = self.graph.candidates(a.note_id)
        target = next(item for item in candidates if item['note_id'] == b.note_id)
        self.assertNotIn('cosine', target['signals'],
                         'A cached LSH bucket must not authorize similarity across changed model digests')
