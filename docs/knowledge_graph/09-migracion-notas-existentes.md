# Procedimiento seguro para notas existentes

1. Crear una copia integral con el mecanismo de backup existente de KO. Restaurarla en
   otra raíz/bóveda y verificar sus rutas antes de iniciar workers. No usar producción como prueba.
2. Iniciar esa copia con el código actualizado: la migración032 se aplica de forma aditiva.
3. Resolver en Biblioteca notas editadas, movidas o ausentes. No adoptar cambios sin revisar.
4. En Grafo de conocimiento, simular la indexación. La simulación no crea jobs ni toca notas.
5. Seleccionar una muestra representativa: trading, IA, SEO, ambiguas, aisladas y multilingües.
6. Indexar selección. Consultar conceptos/evidencias y jobs; la indisponibilidad del Broker
   mantiene el trabajo en la cola/reintentos existentes. Las notas publicadas no se pierden.
7. Aprobar/rechazar/bloquear relaciones individualmente. Corregir errores de sentido antes
   de preparar enlaces. Reabrir una decisión es una acción explícita.
8. Simular enlaces; revisar el diff de todas las notas seleccionadas. Aplicar ese lote
   expresamente con Obsidian abierto y el Bridge apuntando a la copia.
9. Comprobar navegación/grafo/backlinks y revertir una modificación de prueba.
10. Solo tras la evaluación externa y la aprobación global, ampliar progresivamente la muestra.

Indexar por temática/todas no vuelve a ingerir las fuentes ni vuelve a resumir los vídeos.
Pausa detiene nuevos envíos del grafo; las respuestas ya en curso pueden finalizar.
Cancelar invalida resultados pendientes localmente; no es una orden de eliminar tareas del
Broker. Una nueva programación expresa puede reanudar un trabajo cancelado con la misma
identidad. El ciclo incremental no lo reanuda por sí solo.

Incremental es opcional y inicialmente desactivado. Un contenido semántico idéntico no
genera un nuevo análisis por escribir sus enlaces KO. Movimientos conservan note_id;
hay que localizar en Biblioteca la ruta nueva. Si una relación quedó obsoleta durante una
ausencia, revisar su aprobación antes de volver a aplicarla.

Las notas largas se analizan por fragmentos de hasta 12.000 caracteres, sin volver a resumir
los originales. Cada fragmento conserva su trabajo y resultado; la nota solo figura como
indexada cuando terminan todos. Cancelar y programar expresamente reanuda las partes pendientes
del mismo lote y conserva las completadas. Si un fragmento falla, revisar la incidencia;
forzar un análisis crea un lote nuevo y conserva el anterior. No se activa publicación automática.
