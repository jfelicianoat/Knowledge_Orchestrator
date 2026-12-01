# Manual de usuario — Grafo de conocimiento

La nueva entrada está en la barra lateral, dentro de Conocimiento. No sustituye el grafo
visual de Obsidian: permite entender y revisar las conexiones antes de escribir enlaces.

Buscar nota filtra por título. Solo aisladas muestra notas sin relaciones aprobadas.
Los contadores distinguen indexadas, pendientes, activas, por revisar, rechazadas,
aisladas, conflictos y errores. Una nota aislada puede ser correcta: no hay que forzar enlaces.
Los datos se cargan en segundo plano para no bloquear Tk.

Simular indexación enumera cambios necesarios sin escribir. Indexar selección fuerza un
nuevo análisis; Indexar temática utiliza el ID visible en Organización. Indexar toda la
bóveda programa únicamente notas publicadas registradas por KO.

Las notas largas se dividen automáticamente en trabajos pequeños. Ver errores y trabajos
muestra cada fragmento: la nota termina de indexarse cuando han finalizado todos. Pausar o
reiniciar conserva los resultados ya obtenidos. Si cancelas, una nueva programación expresa
reanuda los pendientes; forzar un nuevo análisis empieza otro lote. No se reescribe el texto
de la nota para analizarlo.

Al seleccionar una nota se muestran temas, conceptos, palabras clave, entidades y sus
evidencias; las relaciones incluyen destino, tipo, estado y explicación detallada. Aprobar
solo aprueba la relación. Rechazar/Bloquear conserva la decisión frente al reprocesamiento;
Reabrir decisión permite revisarla explícitamente. Relación manual pide dos citas literales,
tipo y explicación, y también queda pendiente de revisión.

Al cambiar de nota se limpia el detalle anterior. Si llega tarde una lectura de otra nota,
se descarta y se carga la selección vigente. Aprobar, Rechazar y Bloquear solo actúan sobre
una relación que pertenece al detalle de la nota seleccionada; filtrar esa nota fuera de
la lista limpia su revisión.

Simular enlaces abre un diff por nota seleccionada. Aplicar este lote exige la acción expresa
en esa ventana y guarda copias anteriores. Se informa el resultado por nota: un lote puede
tener notas aplicadas y otras en conflicto. Revertir último cambio prepara otra vista previa;
no restaura si alguien editó después. Abrir en Obsidian utiliza su URI de apertura.

Configurar permite activar el análisis incremental. La publicación automática permanece
bloqueada hasta disponer de validación semántica real; esta entrega no está certificada.
Pausar/reanudar controla nuevos envíos; Cancelar pendientes descarta resultados en curso
sin borrar notas. Ver errores y trabajos permite conocer estado, intentos y causa de error.

Si aparece un conflicto, revisar Biblioteca → notas cambiadas fuera de la app; localizar,
adoptar o retirar según corresponda, y después volver a simular. No editar la base SQLite.
