# Pruebas funcionales reproducibles

En un entorno de desarrollo normal con dependencias instaladas y Python3.13/3.14
(en este equipo, `.venv/Scripts/python.exe` es Python3.14):

```powershell
$env:PYTHONPATH='src'
python -m pytest tests/test_knowledge_graph.py tests/test_graph_adversarial.py -q
python -m pytest -q
python -m ruff check .
python -m mypy
```

En el sandbox utilizado, la creación de un event loop Windows se bloquea en socketpair.
La alternativa explícita `scripts/run_graph_mock_tests.py` ejecuta únicamente coroutines
simuladas que terminan sin suspenderse y falla si alguna hace yield. No cambia assertions,
no se activa en CI ni en producción y no certifica red, concurrencia ni asyncio reales.

```powershell
$env:PYTHONPATH='src;.venv/Lib/site-packages'
py -3.13 scripts/run_graph_mock_tests.py
py -3.13 scripts/verify_graph_documents.py
```

La batería final dirigida obtuvo **41 passed in35.73s**. Incluye contratos y spans, títulos engañosos, ausencia de resumen,
normalización contextual/multilingüe, idempotencia, pausa/cancelación, fallos del Broker,
lectura de resultados por la cola real, relaciones asimétricas, enlaces manuales, CRLF,
hashes, reversión, caída entre editor y commit, edición humana concurrente, movimiento,
retirada y reconciliación, aislamiento por modelo/digest, permisos e idempotencia HTTP.

Las cifras finales e incidencias de arbitraje se recogen en 11/12 y evidence/arbiter-round-3.md.
document-verification.json y document.diff muestran un antes/después y restauración exacta
de notas sintéticas. FakeNoteEditor no sustituye una prueba real del complemento.

La suite global se intentó sobre una copia prístina y el árbol modificado; ambos recorridos
se bloquearon en la infraestructura de sockets. La prueba de navegación se amplió con la
nueva página graph, porque cambia deliberadamente el contrato visible de navegación. No se
alteraron expectativas de comportamientos ajenos al grafo para ocultar errores. Se conservan
tres avisos Ruff preexistentes fuera de esta funcionalidad.

Regresión seleccionada:9 pruebas de NoteIndex y43 de publicación/Bridge/semántica/Knowledge API
pasadas;1 fallo de publicación reproducido también en HEAD prístino. Véase
[contraste reproducible](evidence/regression-subset.md). No representa la suite completa.

Después del ajuste de integración se repitieron SemanticAuditTests, PhaseTenKnowledgeApiTests
y ObsidianMaintenanceIntegrationTests:28passed y7subtests en24.89s (adaptación mock-only).
Las pruebas síncronas de presentación y usabilidad se ejecutaron con pytest nativo:
30passed in1.29s. Incluyen la navegación ampliada y los snapshots existentes.
La comprobación nativa del event loop se conserva en evidence/asyncio-probe.json.

Continuación posterior: 10 pruebas nuevas de notas largas y 3 de base de datos pasan con
pytest nativo. La regresión seleccionada ampliada pasa 133 pruebas y 13 subtests, con la
misma adaptación mock-only para los casos que usan coroutines simuladas. No es la suite
global. Resultados, comandos y límites en [la continuación](13-continuacion-notas-largas.md).
