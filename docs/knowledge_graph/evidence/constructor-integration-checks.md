# Comprobaciones adicionales de integración del constructor

Después de las tres rondas independientes se añadieron dos reproducciones de integración,
sin abrir una cuarta ronda de arbitraje. Estos controles adicionales son autoevaluación.

**CI-01. Reconciliación intercalada con una edición autorizada.**
Una comprobación de bóveda entre la escritura del Bridge y el commit SQLite observaba el
hash nuevo contra la versión registrada anterior. El trigger invalidaba la relación de la
propia escritura y la aplicación terminaba en conflicto. La prueba
test_reconciliation_during_own_write_does_not_invalidate_the_relation falló antes del arreglo
(KnowledgeConflict: Una decisión cambió desde la simulación) y pasó después (1passed in1.34s).
La corrección excluye de la invalidación transitoria las notas reservadas por una intención
APPLYING y las devuelve a IN_SYNC al terminar. Un conflicto real invalida las aristas afectadas.

**CI-02. Trabajos de grafo confundidos con extracción de afirmaciones.**
La ocupación de cola legacy EXTRACT exige filtrar graph_job_context en los consumidores
que cuentan/reintentan extracción de claims. Se ajustaron cobertura, errores, flujo de
Actividad y evaluación de propuestas. La prueba
test_graph_jobs_do_not_shadow_claim_extraction_coverage_or_errors comprueba que un job
fallido del grafo no oculta el estado de los claims ni provoca un reintento equivocado.

La batería final completa de estas clases, incluidos los casos independientes, queda
registrada en graph-tests-final.txt. Su alcance sigue siendo dominio aislado con simulaciones.
