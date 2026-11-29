# Regresión seleccionada y contraste con HEAD

29-nov-2026. Misma adaptación mock-only descrita en scripts/run_graph_mock_tests.py.
No se modificaron estos tests existentes. No equivale a una suite completa ni a validación async real.

| Selección | Resultado observado |
|---|---|
| tests/test_note_index.py::NoteIndexTests | 9 passed in21.29s |
| PublicationConflictTests, ObsidianBridgeTests, WindowsMaintenanceNewlinesTests, SemanticAuditTests, PhaseTenKnowledgeApiTests, ObsidianMaintenanceIntegrationTests | 43 passed,1 failed,13 subtests passed in32.81s |
| Test fallido aislado sobre HEAD0aa8692 prístino | 1 failed in1.43s |
| Mismo test aislado sobre árbol modificado | 1 failed in1.44s |

Fallo preexistente reproducido:
`tests/test_publication_conflicts.py::PublicationConflictTests::test_recovery_detaches_leftover_link_before_recreating_a_moved_destination`.
Espera SimulatedCrash al interceptar os.link; no se lanza en la vía de instalación Windows
del código original. La entrega no modificó PublicationService ni esa prueba.

Reproducción en el árbol actual:

```powershell
$env:PYTHONPATH='src;.venv/Lib/site-packages'
python scripts/run_graph_mock_tests.py tests/test_publication_conflicts.py::PublicationConflictTests::test_recovery_detaches_leftover_link_before_recreating_a_moved_destination -q
```

La copia prístina utilizada para contrastar se obtuvo con git archive HEAD. Las pruebas
asíncronas globales no terminaron por bloqueo socketpair del sandbox. El contraste de este
fallo síncrono sí concluyó en ambos árboles, y no se atribuye al grafo.
