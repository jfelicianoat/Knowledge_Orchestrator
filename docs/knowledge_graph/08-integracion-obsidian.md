# Integración con Obsidian

Los enlaces viven exclusivamente entre los marcadores KO:RELATIONS:START y
KO:RELATIONS:END fuera de vallas de código. Los ejemplos humanos con esos marcadores
dentro de código se preservan. Los marcadores incompletos/ambiguos bloquean la edición.
El contenido original, propiedades y enlaces manuales quedan fuera del bloque gestionado.

Se usan wikilinks con ruta relativa a la bóveda y sin extensión. Los nombres que contienen
corchetes u otros separadores ambiguos usan enlaces Markdown con ruta relativa al fichero
de origen y URL codificada; es necesario porque KO puede generar nombres con corchetes.
Se excluyen destinos ausentes, fuera de la bóveda, despublicados, obsoletos o autorreferentes.

Una aplicación exige comprobar el Bridge configurado de esa bóveda. La intención contiene
SHA-256 base/resultado, ruta, evidencias, revisiones de relaciones, bytes anteriores y actor.
No existe un fallback de escritura directa al filesystem. Un Bridge indisponible conserva
la intención recuperable. Una edición concurrente produce conflicto y no se sobrescribe.

Agrupación: en el grafo nativo, configurar manualmente grupos por path de las carpetas
temáticas existentes. No se crean notas por keyword ni se cambian propiedades de usuario.
New 3D Graph es opcional: confirmar manualmente la versión y sus reglas de agrupamiento;
no se obtuvo su manifiesto instalado de manera verificable en esta ejecución.

Verificación pendiente en una copia: antes/después, navegación, backlinks, agrupaciones,
actualización al modificar/retirar una nota, rutas ambiguas y reversión. El inventario del
equipo mostraba Obsidian1.15.1, pero no se controló ni modificó su bóveda de producción.
El acceso a la ventana de prueba de KO agotó la autorización de Computer Use; no hay
capturas verificadas del recorrido de interfaz o del grafo. Los tests con FakeNoteEditor
son pruebas de dominio, no una certificación de Obsidian real.

Actualización del 30-nov: sí se pudo recorrer la pantalla Tk del grafo con dos notas
sintéticas: selección, aprobación, vista previa, aplicación y reversión. Se utilizaron
FakeNoteEditor y una raíz temporal, sin workers ni Broker. Las capturas se observaron
durante la sesión de inspección; no se añadieron PNG al repositorio. Este recorrido cierra
parte de la verificación de KO, pero no acredita Obsidian, el Bridge real ni el complemento 3D.
El ensayo reproducible está en `scripts/graph_ui_trial.py`.
