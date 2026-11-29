"""El arranque no espera a contrastar la bóveda (21-nov-2026).

Con 2746 notas en Google Drive, `recover_once` leía y hasheaba cada una antes de
arrancar la bandeja y el Broker: ~25 min sin recoger documentos ni enviar nada.
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from knowledge_orchestrator.config import BrokerSettings, PipelinePaths
from knowledge_orchestrator.runtime import build_runtime
from knowledge_orchestrator.services import knowledge
from knowledge_orchestrator.services.knowledge import KnowledgeService, VaultCheckProgress, vault_check_text


class ArranqueSinEsperarBovedaTests(unittest.TestCase):
    def test_workers_start_while_the_vault_check_is_still_running(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        environment = patch.dict(os.environ, {'KO_API_CLIENTS': '[]'})
        environment.start()
        self.addCleanup(environment.stop)
        runtime = build_runtime(
            PipelinePaths.under(Path(temporary.name)), broker_settings=BrokerSettings(base_url='http://127.0.0.1:9'),
        )
        release, entered = threading.Event(), threading.Event()

        def slow_reconcile(self, note_ids=None):
            entered.set()
            release.wait(10)
            return {}

        with patch.object(KnowledgeService, 'reconcile', slow_reconcile):
            started = threading.Thread(target=runtime.start, daemon=True)
            started.start()
            started.join(5)
            try:
                self.assertFalse(started.is_alive(), 'start() se quedó esperando a la bóveda')
                self.assertTrue(entered.wait(2), 'la comprobación de la bóveda no se lanzó')
                self.assertIsNotNone(runtime.watcher._observer, 'la bandeja no se vigila')
            finally:
                release.set()
                runtime.stop()

    def test_start_does_not_ingest_the_inbox_itself(self):
        # 27-nov: 95 .md en la bandeja = ventana vacía minutos y la congelación no los paraba.
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        environment = patch.dict(os.environ, {'KO_API_CLIENTS': '[]'})
        environment.start()
        self.addCleanup(environment.stop)
        runtime = build_runtime(
            PipelinePaths.under(Path(temporary.name)), broker_settings=BrokerSettings(base_url='http://127.0.0.1:9'),
        )
        self.addCleanup(runtime.stop)
        with patch.object(runtime.recovery, 'recover', wraps=runtime.recovery.recover) as recover, \
                patch.object(KnowledgeService, 'reconcile', return_value={}):
            runtime.start()
        recover.assert_called_once_with(ingest_inbox=False)

    def test_once_mode_still_checks_the_vault_inline(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        runtime = build_runtime(
            PipelinePaths.under(Path(temporary.name)), broker_settings=BrokerSettings(base_url='http://127.0.0.1:9'),
        )
        self.addCleanup(runtime.stop)
        with patch.object(KnowledgeService, 'reconcile', return_value={}) as reconcile:
            runtime.recover_once(ingest_inbox=False)
        reconcile.assert_called_once_with()

    def test_two_full_checks_do_not_run_at_the_same_time(self):
        self.assertTrue(knowledge._FULL_CHECK.acquire(blocking=False))
        try:
            service = KnowledgeService.__new__(KnowledgeService)
            calls = []
            service._reconcile = lambda ids, progress: calls.append(ids) or {}
            worker = threading.Thread(target=service.reconcile, daemon=True)
            worker.start()
            time.sleep(0.2)
            self.assertEqual(calls, [], 'entró con otra comprobación completa en marcha')
            self.assertEqual(service.reconcile([1]), {})  # una nota suelta no espera
        finally:
            knowledge._FULL_CHECK.release()
        worker.join(2)
        self.assertEqual(calls, [[1], None])


class VaultCheckTextTests(unittest.TestCase):
    def test_idle_shows_nothing(self):
        self.assertEqual(vault_check_text(VaultCheckProgress()), '')

    def test_running_shows_done_total_and_remaining(self):
        progress = VaultCheckProgress(running=True, done=1000, total=3000, started=time.monotonic() - 500)
        self.assertEqual(vault_check_text(progress), 'Comprobando bóveda: 1000 de 3000 notas (33 %) · faltan ~17 min')

    def test_too_early_to_estimate(self):
        progress = VaultCheckProgress(running=True, done=3, total=3000, started=time.monotonic())
        self.assertIn('calculando', vault_check_text(progress))


if __name__ == '__main__':
    unittest.main()
