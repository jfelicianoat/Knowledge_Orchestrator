# Arbitraje independiente: ronda 2

Fecha: 2026-11-29. Ámbito: revalidación de AG-01–07 y comprobación del flujo completo
de resultados, direcciones y reservas de edición. Sin cambios a la implementación.

## Resultados observados

Primera revalidación: **1 failed, 6 passed in 7.46s**. AG-04 reveló que la corrección
accedía a `SemanticJob.error_code`, atributo inexistente. Se comunicó y el Constructor
lo corrigió durante esta ronda.

También se identificó **AG-08 (alta)**: `_job_model` consultaba `SemanticJob.result_json`,
otro atributo inexistente, que impedía integrar cualquier resultado real de la cola.
Se añadió `test_completed_queue_extraction_is_integrated_with_real_domain_job` y el
Constructor corrigió el acceso leyendo la persistencia.

Ejecución ampliada tras esas correcciones: **2 failed, 29 passed in 29.08s** para
`GraphAdversarialTests` y `GraphTests`. Los siete defectos de la ronda 1 y AG-08 pasan
sus reproducciones en esta ejecución.

## Adaptación explícita del entorno

`asyncio.run` se bloquea antes de ejecutar las coroutines en este sandbox Windows:
`socket._fallback_socketpair` → `socket.accept` → `asyncio.proactor_events._make_self_pipe`.
Se obtuvo la traza con `-o faulthandler_timeout=10`; no es una conclusión basada en
falta de salida ni un defecto atribuido a KO.

Para las dos clases indicadas se sustituyó **solo en el proceso de pruebas**
`asyncio.run` por un ejecutor inmediato: avanza la coroutine una vez y exige
`StopIteration`; si la coroutine suspende, falla explícitamente. Los dos casos
asíncronos ejecutan respuestas falsas inmediatas del Broker, sin red ni suspensión.
No se ha modificado ningún test fuente para hacer pasar un fallo de la implementación.
Esto no verifica funcionamiento del event loop real ni concurrencia de red real.

## Defectos pendientes al cerrar la ejecución

| ID | Gravedad | Evidencia reproducible | Requisito | Corrección propuesta | Revalidación |
|---|---|---|---|---|---|
| AG-09 | Media | `GraphAdversarialTests.test_graph_edit_cannot_change_evidence_reserved_by_semantic_application`: no se lanza `KnowledgeConflict` y el grafo modifica una nota usada como evidencia por una aplicación semántica `APPLYING`. | Concurrencia, reservas y preservación de las versiones de evidencia. | Consultar las reservas de claims y la cadena de procedencia, no únicamente el `target_note_id` de propuestas pendientes. | Pendiente |
| AG-10 | Alta | `GraphTests.test_shared_context_retrieves_candidates_and_persists_explanation`: `sqlite3.IntegrityError` al crear una comparación de grafo porque la tabla existente exige `kind='COMPARE'` con `candidate_id IS NOT NULL`. | Motor de relaciones y reutilización funcional de la cola durable. | Adaptar el uso del contrato existente o ampliar su esquema de manera compatible, sin crear claims/propuestas ficticios. | Pendiente |

Se comunicó además la imposibilidad inicial de representar direcciones inversas al ordenar
siempre los IDs y carecer el resultado de un campo de dirección. El Constructor añadió
`direction=forward|reverse`; se preparó la prueba
`test_completed_comparison_queue_supports_new_note_extending_old_note` para la ronda final.

Veredicto de esta ronda: **NO APROBADO** por AG-09 y AG-10; los controles que sí pasan no
certifican la calidad semántica ni el grafo real de Obsidian.
