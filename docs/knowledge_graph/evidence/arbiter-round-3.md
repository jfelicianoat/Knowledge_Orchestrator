# Arbitraje independiente: tercera y última ronda

Fecha: 2026-11-29. Modalidad: agente independiente. Se revisaron los cambios sin recibir
las conclusiones del Constructor. No se modificó código de implementación, no se habilitó
la publicación automática y no se utilizó la bóveda de producción.

## Ejecución y alcance

```powershell
$env:PYTHONPATH='src;.venv/Lib/site-packages'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
py -3.13 scripts/run_graph_mock_tests.py
```

Resultado inicial de esta ronda: **38 passed in 34.45s**. Incluye las dos clases
`GraphTests` y `GraphAdversarialTests`, con contratos de persistencia y edición reales
de KO sobre bóvedas temporales, y respuestas/edición simuladas.

El ejecutor alternativo está limitado a coroutines falsas que terminan sin suspensión;
rechaza cualquier coroutine que suspenda. La ejecución nativa con `asyncio.run` se bloquea
al crear el socketpair interno de Windows en este entorno. No se certifican con esta
adaptación el event loop real, las conexiones de red ni su concurrencia.

## Hallazgos y correcciones revalidados

Las reproducciones de **AG-01–AG-10** pasan en la ejecución de 38 pruebas. Se verificó:

- Conservación de ejemplos humanos que contienen marcadores KO dentro de código.
- Invalidación de sugerencias tras una evaluación negativa y persistencia de decisiones humanas.
- Exclusión de enlaces gestionados del índice compartido.
- Reanudación solicitada por el usuario sin anular silenciosamente una cancelación desde el ciclo de fondo.
- Normalización reutilizando alias persistidos dentro del dominio.
- Booleanos de consulta y repetición idempotente de solicitudes de reindexación.
- Integración de resultados de extracción/comparación desde la cola, usando el modelo de dominio real.
- Reserva de notas usadas como evidencia en aplicaciones semánticas pendientes.
- Encolado de comparaciones sin violar las restricciones heredadas de propuestas de sustitución.
- Relaciones inversas: una nota nueva puede ampliar una antigua aunque sus IDs estén ordenados.
- Reversión exacta, CRLF, enlaces manuales, retiro, reconciliación y conflictos cubiertos por los casos conservados.

## Hallazgo adicional de LSH

**AG-11, gravedad media:** el índice auxiliar de buckets puede estar desactualizado durante
el backfill incremental. La consulta comprobaba el digest del bucket, pero no el digest
del vector unido; tras reemplazar el embedding, permitía una comparación entre versiones
de modelo distintas.

Reproducción:

```powershell
py -3.13 -m pytest tests/test_graph_adversarial.py::GraphAdversarialTests::test_stale_lsh_bucket_never_compares_a_replaced_embedding_digest -q --disable-warnings
```

Resultado observado antes de corregirlo: **1 failed in 1.80s**, con `cosine=1.0` pese al
cambio del digest del vector destino. Corrección solicitada: exigir también
`e.digest=b.digest` y `e.dimensions=b.dimensions` en el JOIN o WHERE.

El Constructor añadió las comprobaciones de digest y dimensiones del vector real.
Verificación final de la corrección dentro de esta misma tercera ronda: el comando
completo indicado arriba terminó con **39 passed in 38.01s**. AG-11 queda **RESUELTO
Y REVALIDADO**, junto con AG-01–AG-10. No quedan fallos reproducidos abiertos en estas
dos clases de pruebas.

El cambio a buckets evita el barrido de todos los vectores para cada nota: el código
limita las consultas y las comparaciones de coseno. No se ha medido ni certificado aquí
el recall del índice aproximado con embeddings reales. El límite depende del
`candidate_limit` configurado; no es una garantía universal de recuperar todos los vecinos.

## Calidad estática y evidencia externa

- Ruff sobre la línea base prístina: un E501 preexistente en
  `ui/dashboard/trabajo_detalle.py:249`.
- Ruff final sobre `src`, las dos clases nuevas y el ejecutor: únicamente el E501
  preexistente de la línea base. El E501 nuevo del test fue corregido y revalidado.
- Mypy con Python 3.13 no llegó al análisis por incompatibilidad de `librt.internal`.
  Se repitió independientemente con el ejecutable Python 3.14 instalado y la
  configuración del repositorio: **Success: no issues found in 176 source files**.
  Se conserva el aviso estándar de que los cuerpos sin tipos no se comprueban
  exhaustivamente con esta configuración.
- `semantic-evaluation.json` declara 30 notas sintéticas, `metrics=null` y
  `NOT_VERIFIED`: es una declaración correcta de falta de predicciones reales.
- `performance.json` distingue escenarios sintéticos con/sin 128 dimensiones, sin
  llamadas reales al Broker y excluyendo inferencia, UI y E/S de la bóveda. Sus cifras
  no son rendimiento completo del flujo real.
- `document-verification.json` registra hash original igual al hash restaurado y hash
  semántico estable, usando `FakeNoteEditor`.

## Estado de los criterios obligatorios del adjunto

| Criterio | Estado independiente | Evidencia y límite |
|---|---|---|
| A. Precision ≥95 %, recall ≥80 %, métricas y etiquetado independiente | NO VERIFICADO | No existen predicciones reales evaluadas ni intervalos de incertidumbre; no se sustituyen con fixtures. |
| B. Casos semánticos y títulos engañosos | NO VERIFICADO en inferencia real | Los contratos y casos controlados no demuestran las decisiones de un modelo real sobre todas las parejas exigidas. |
| C. Integridad documental | APROBADO en los casos aislados ejecutados | Conservación, concurrencia y reversión probadas con editor simulado. No certifica Obsidian real. |
| D. Funcionamiento incremental | APROBADO en los casos aislados ejecutados | Cola, reanudación, hashes, invalidez y direcciones cubiertos por las pruebas; falta validación end-to-end con Broker real. |
| E. Escalabilidad | NO VERIFICADO como flujo completo | Hay medición sintética parcial SQL/candidatos a 100/1.000/5.000/10.000; no incluye latencia/coste de inferencia ni bóveda real. |
| F. Obsidian y New 3D Graph reales | NO VERIFICADO | El editor falso no sustituye grafo, backlinks, navegación y capturas reales. |
| G. Ausencia de regresiones, suite total y calidad estática | NO VERIFICADO globalmente | Suite nueva acotada y mypy configurado ejecutados; no se demuestra la suite de regresión completa. Ruff conserva únicamente una incidencia preexistente. |
| H. Seguridad y autorización | APROBADO en los casos aislados ejecutados | Simulación inicial, aprobación expresa, CAS, decisiones persistentes, compatibilidad de digest/dimensiones y auto-publicación deshabilitada. |

Límite funcional adicional por inspección: las notas con más de 64.000 caracteres
semánticos se rechazan solicitando análisis por secciones; ese procesamiento por secciones
no está implementado. No se puede dar por completada la indexación de todas las notas de
cualquier tamaño.

## Veredicto global

**NO APROBADO como cumplimiento integral del adjunto.** La implementación aporta un flujo
de revisión manual con controles comprobados en aislamiento, pero faltan evidencias
obligatorias de calidad semántica, Obsidian, regresiones globales y operación real.
La publicación automática debe permanecer deshabilitada. Se cierran las **tres rondas**
de arbitraje y sus verificaciones de correcciones, sin abrir una cuarta ronda.
