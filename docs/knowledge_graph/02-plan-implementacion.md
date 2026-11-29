# Plan y estado de implementación

| Fase | Trabajo realizado | Límite de verificación |
|---|---|---|
| 0 | Análisis del código, aislamiento, intento de línea base, dataset congelado | Suite total bloqueada por socketpair |
| 1 | Contratos, contenido canónico, conceptos, entidades y alias contextuales persistentes | Calidad de extracción real pendiente |
| 2 | Candidatos híbridos, comparación tipada, orientación inversa, puntuación y evidencia | Umbrales de revisión provisionales |
| 3 | Enlaces, preview, lotes explícitos, Bridge, reservas, copia, recuperación y reversión | Bridge/Obsidian reales sin certificar |
| 4 | Nota/tema/todas, incremental opcional, pausa, cancelación y reanudación explícita | Sin migración de producción |
| 5 | Sección Tk y Knowledge API autenticada | Inspección visual no completada |
| 6 | Pruebas dirigidas, benchmark y tres rondas de arbitraje | Aceptación global pendiente |

Antes de aprobar para explotación: ejecutar suite completa en un entorno normal, recoger
predicciones reales del Broker sobre el dataset reservado, revisar una muestra de una copia
real y recorrer navegación/grafo/backlinks/reversión en una bóveda aislada de Obsidian.

Continuación del 29-nov: el límite de 64.000 caracteres se sustituye por extracción
fragmentada persistente y comparación con extractos acotados. Se reutilizan TextChunker,
semantic_jobs y graph_job_context, sin otra cola ni migración. Las comprobaciones posteriores
son autoevaluación del constructor; las tres rondas independientes ya están cerradas.
