# Trazabilidad de requisitos

APROBADO significa demostrado dentro del alcance indicado, no aprobación de la entrega global.

| Requisito del adjunto | Implementación/evidencia | Estado |
|---|---|---|
| Análisis y reutilización | 00/01, cola y editor existentes | APROBADO |
| Extracción priorizando resumen y fallback cuerpo | graph_content, contratos y tests | APROBADO estructural; semántica NO VERIFICADA |
| Temas/conceptos/entidades/alias y citas | graph_notes, graph_concepts, graph_aliases | APROBADO persistencia; calidad NO VERIFICADA |
| Recuperación híbrida y sin todos los pares | knowledge_graph, vector_buckets, performance.json | APROBADO sintético |
| Once tipos y dirección | COMPARISON, prueba de cola inversa | APROBADO contractual |
| Explicación, señales, modelo, fechas y hashes | graph_relations, eventos | APROBADO |
| Umbrales calibrados y objetivos 95%/80% | Dataset y evaluador preparados; faltan predicciones reales | NO VERIFICADO |
| Enlaces existentes, sin selflinks y sin duplicados | GraphPublicationService, pruebas | APROBADO con editor simulado |
| Preservación manual/CRLF/propiedades | Pruebas y document.diff | APROBADO con editor simulado |
| CAS, reservas, recuperación y reversión | graph_writes, graph_write_notes, tests | APROBADO de dominio |
| Bóveda real y agrupaciones/colores en Obsidian | Documentado por carpetas; sin recorrido real completo | NO VERIFICADO |
| New 3D Graph instalado | No se obtuvo manifiesto ni recorrido verificable | NO VERIFICADO |
| Nota/tema/todas, incremental, pausa/cancelación/reanudación | schedule/config/jobs y UI | APROBADO de dominio |
| Modificadas/movidas/retiradas | Reconciliación y triggers, identidad por note_id | APROBADO de dominio |
| Notas largas sin resumir originales | TextChunker, resultados parciales durables y citas globales; test_graph_long_notes | APROBADO de dominio con notas sintéticas superiores a 64k; inferencia real NO VERIFICADA |
| Simulación sin escritura y vista previa | Tests de base/archivos, preview regenerado al aplicar | APROBADO |
| Aplicación por lotes autorizados | UI aplica previews independientes, con copias e informe por nota | APROBADO de dominio; UI NO VERIFICADA |
| Sección UI y controles | graph_panel Tk; ventana creada en entorno aislado | NO VERIFICADO recorrido visual |
| AI Broker/Core y privacidad | Misma cola, política y solicitud local_only | APROBADO contractual; ejecución real NO VERIFICADA |
| Knowledge API, scopes y evidencia | /graph, /graph/notes, /graph/relations, /graph/reindex | APROBADO con WSGI en proceso |
| Publicación automática habilitable tras aceptación | Bloqueada; no existe certificación real para habilitarla | NO APROBADO como automatización completa |
| Escala 100/1000/5000/10000 | Con/sin vectores sintéticos128D | APROBADO parcial; extremo a extremo NO VERIFICADO |
| Suite existente completa y estática | Mypy limpio; Ruff nuevo limpio; suite completa bloqueada | NO VERIFICADO global |
| Documentación, dataset y arbitraje | Esta carpeta, scripts y evidencia independiente | APROBADO |

Los incumplimientos y las verificaciones externas pendientes impiden aprobar globalmente
la funcionalidad. No se debe activar en producción como sistema semánticamente certificado.
