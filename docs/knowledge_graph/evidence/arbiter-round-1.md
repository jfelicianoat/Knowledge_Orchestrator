# Arbitraje independiente: ronda 1

Fecha: 2026-11-29. Modalidad: agente independiente, sin recibir conclusiones del Constructor.
No se ha modificado la implementación ni utilizado una bóveda de producción.

Comando reproducible desde la raíz del repositorio:

```powershell
$env:PYTHONPATH='src;.venv/Lib/site-packages'
py -3.13 -m pytest tests/test_graph_adversarial.py::GraphAdversarialTests -q --disable-warnings
```

Resultado observado: **7 failed in 6.91s**. Los siete casos usan la misma construcción real de
runtime y persistencia de KO sobre directorios temporales. La edición usa `FakeNoteEditor`;
esto no certifica Obsidian real ni calidad de inferencias de un modelo real.

| ID | Gravedad | Test reproducible | Evidencia y requisito | Corrección propuesta | Revalidación |
|---|---|---|---|---|---|
| AG-01 | Alta (P1) | `test_managed_markers_inside_documented_code_are_not_owned` | `preview` elimina `Human example that must survive.` de un ejemplo humano dentro de una valla Markdown con marcadores KO. Incumple conservación del original. | Reconocer bloques de código y fallar cerrado ante marcadores ambiguos; nunca asumir que una muestra documental pertenece a KO. | Pendiente |
| AG-02 | Media (P2) | `test_unrelated_recheck_invalidates_previous_automatic_suggestion` | Tras una nueva evaluación `UNRELATED`, la relación automática anterior conserva `PENDING`. Incumple actualización de resultados y trazabilidad de decisiones. | Registrar la evaluación negativa y retirar las sugerencias automáticas anteriores afectadas, preservando las decisiones humanas. | Pendiente |
| AG-03 | Media (P2) | `test_fts_fragments_do_not_include_generated_graph_links` | `fragment_note` devuelve `KO:RELATIONS:START`, enlaces y explicación generada. Contamina FTS y embeddings reutilizados por el grafo. | Excluir bloques gestionados antes de fragmentar, sin descartar contenido humano válido; documentar invalidación de fragmentos previamente contaminados. | Pendiente |
| AG-04 | Media (P2) | `test_cancelled_incremental_job_can_be_resumed_without_duplicate_identity` | Cancelar y ejecutar `schedule` de nuevo conserva el trabajo determinista como `ERROR`, aunque se devuelve como pendiente. | Reanudación explícita segura y visible, conservando auditoría y decisión de cancelar hasta que la persona solicite reanudar. | Pendiente |
| AG-05 | Media (P2) | `test_evidence_alias_is_reused_for_a_later_equivalent_concept` | Un alias persistido `CRV` de `custom robust validation` no se consulta al procesar otra nota; genera otro `concept_id`. No hay normalización persistente reutilizable fuera del glosario fijo. | Ofrecer validación de equivalencias y consultar las equivalencias aprobadas; evitar fusionar automáticamente sugerencias ambiguas. | Pendiente |
| AG-06 | Media (P2) | `test_isolated_filter_is_a_supported_boolean_query` | La ruta documentada `GET /graph/notes?isolated=true` devuelve 400. | Parsear booleanos de consulta de manera explícita y estricta antes de validar el esquema. | Pendiente |
| AG-07 | Media (P2) | `test_forced_reindex_obeys_api_idempotency_key` | Dos POST idénticos con la misma `Idempotency-Key` y `force=true` crean dos trabajos. | Persistir identidad de solicitud y payload; repetir devuelve el mismo resultado, reutilizar la clave con otro payload genera conflicto. | Pendiente |

La presencia de citas literales en estas pruebas verifica contratos de integridad. No demuestra
que una relación tenga sentido; la evaluación semántica independiente exigida por el adjunto sigue
siendo un criterio distinto.

Veredicto de esta ronda: **NO APROBADO**, especialmente por AG-01.
