# Veredicto final de entrega

**NO APROBADO GLOBALMENTE para explotación automática.** Hay implementación funcional
integrada y pruebas de dominio, pero faltan comprobaciones obligatorias del adjunto.

Entregado: migración032, extracción y normalización, candidatos híbridos, once tipos con
evidencia y orientación, revisión persistente, publicación condicional por Bridge, copias,
recuperación/reversión, modo simulación, lotes expresos, incremental opcional, UI Tk,
Knowledge API autenticada, pruebas, dataset y scripts reproducibles.

APROBADO dentro del alcance probado: contratos, persistencia, idempotencia, aislamiento,
preservación manual/CRLF, reservas, detección de conflictos, recuperación y reversión con
editor simulado; recuperación de candidatos en conjuntos sintéticos de hasta10000 notas.
Mypy sin errores; el código nuevo supera Ruff. Los avisos generales preexistentes se
registran sin modificar pruebas ajenas para ocultarlos.

Evidencia numérica:39 pruebas del cierre independiente y41 en la batería final tras dos
comprobaciones adicionales del constructor. Regresión seleccionada:52 pruebas pasadas,
un fallo de publicación reproducido también en HEAD original; nueva repetición de28
pruebas de integración pasadas. No se suman ejecuciones repetidas como pruebas distintas.
Mypy comprueba176 archivos. La prueba de navegación se actualiza por la nueva sección graph.
Las pruebas síncronas de presentación y usabilidad dieron30passed con pytest nativo.

NO VERIFICADO: precisión≥95% y recall≥80% con inferencias reales sobre holdout; recorrido
completo de UI y de Obsidian/Bridge reales; New 3D Graph instalado; escalabilidad de toda
la ingesta semántica con datos/modelos reales. La primera línea base quedó bloqueada por
el entorno; el seguimiento posterior sí ejecuta asyncio nativo, conecta con Core/Broker y
recorre la suite global, con incidencias documentadas. No se declara una suite global verde.

NO APROBADO como funcionalidad completa: publicación automática habilitable. La continuación
elimina el rechazo de notas superiores a 64.000 caracteres mediante análisis fragmentado
persistente y comparaciones por extractos, probado con inferencia simulada. La configuración inicial permite simulación y revisión,
con automatización de publicación bloqueada. La bóveda de producción permaneció intacta.

Consultar [trazabilidad completa](04-trazabilidad-requisitos.md), [pruebas](05-pruebas-funcionales.md),
[evaluación](06-evaluacion-calidad-semantica.md), [rendimiento](07-pruebas-rendimiento.md) y
el informe independiente de la tercera ronda. Para aprobar la entrega se deben cerrar los
puntos anteriores en un entorno con Broker y bóveda de prueba operativos.

Las comprobaciones posteriores y sus límites se recogen en
[continuación de la implementación](13-continuacion-notas-largas.md). Los informes de las tres
rondas independientes se conservan como evidencia de sus snapshots; no se abre otra ronda.

**Continuación del 30-nov:** evaluador reforzado y revisión de selección corregida; recorrido
visual parcial de KO acreditado con datos sintéticos. La comprobación no equivale a
Broker/Bridge/Obsidian reales y no cambia el veredicto global ni activa publicación automática.
[Detalle de la continuación](14-validacion-evaluador-y-revision.md).

**Broker real, seguimiento posterior del 30-nov:** salud y autenticación verificadas,
dos extracciones y una comparación procesadas desde la cola real usando un modelo local.
La relación queda PENDING tras corregir offsets de citas y equivalencia contextual de
Monte Carlo. Hay evidencia real de integración en esa muestra, sin métricas de holdout
ni aprobación de automatización. [Evidencia actual](15-verificacion-broker-real.md).
