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
| Umbrales calibrados y objetivos 95%/80% | Evaluador endurecido, precisión publicable separada; faltan predicciones reales | NO VERIFICADO en semántica real |
| Enlaces existentes, sin selflinks y sin duplicados | GraphPublicationService, pruebas | APROBADO con editor simulado |
| Preservación manual/CRLF/propiedades | Pruebas y document.diff | APROBADO con editor simulado |
| CAS, reservas, recuperación y reversión | graph_writes, graph_write_notes, tests | APROBADO de dominio |
| Bóveda real y agrupaciones/colores en Obsidian | Documentado por carpetas; sin recorrido real completo | NO VERIFICADO |
| New 3D Graph instalado | No se obtuvo manifiesto ni recorrido verificable | NO VERIFICADO |
| Nota/tema/todas, incremental, pausa/cancelación/reanudación | schedule/config/jobs y UI | APROBADO de dominio |
| Modificadas/movidas/retiradas | Reconciliación y triggers, identidad por note_id | APROBADO de dominio |
| Notas largas sin resumir originales | TextChunker, resultados parciales durables y citas globales; test_graph_long_notes | APROBADO de dominio con notas sintéticas superiores a 64k; inferencia real NO VERIFICADA |
| Simulación sin escritura y vista previa | Tests de base/archivos, preview regenerado al aplicar | APROBADO |
| Aplicación por lotes autorizados | Dominio y recorrido visual de aprobación, preview, aplicación y reversión con dos notas sintéticas | APROBADO de dominio/UI en ese caso; Bridge real NO VERIFICADO |
| Sección UI y controles | Recorrido Tk con datos sintéticos; guardas de selección y resultados tardíos | APROBADO parcial; no acredita todos los controles ni inferencia real |
| AI Broker/Core y privacidad | Autenticación Core, Broker 2.12 y tres trabajos reales sobre dos notas sintéticas locales | APROBADO en esa muestra; evaluación semántica completa NO VERIFICADA |
| Knowledge API, scopes y evidencia | /graph, /graph/notes, /graph/relations, /graph/reindex | APROBADO con WSGI en proceso |
| Publicación automática habilitable tras aceptación | Bloqueada; no existe certificación real para habilitarla | NO APROBADO como automatización completa |
| Escala 100/1000/5000/10000 | Con/sin vectores sintéticos128D | APROBADO parcial; extremo a extremo NO VERIFICADO |
| Suite existente completa y estática | Suite nativa ejecutada, incidencias Tk/plataforma y revalidación documentadas en 15 | NO APROBADO como suite global completamente verde |
| Documentación, dataset y arbitraje | Esta carpeta, scripts y evidencia independiente | APROBADO |

Los incumplimientos y las verificaciones externas pendientes impiden aprobar globalmente
la funcionalidad. No se debe activar en producción como sistema semánticamente certificado.
