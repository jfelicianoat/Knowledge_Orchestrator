# Continuación: evaluador y revisión del grafo

30 de noviembre de 2026. Base de trabajo: commit `52bcbad`. Autoevaluación del constructor;
las tres rondas de arbitraje independiente anteriores permanecen cerradas.

## Defectos reproducidos y corregidos

| Área | Comportamiento anterior | Corrección comprobada |
|---|---|---|
| Booleanos | `"false"` se interpretaba como verdadero | relevant/publishable exigen booleanos JSON |
| Cobertura | Una predicción ausente se trataba como negativa | Se exige predicción explícita de cada pareja etiquetada |
| Duplicados | La última pareja equivalente sustituía a la anterior | Duplicados, incluso invertidos, invalidan la entrada |
| Particiones | No se verificaban IDs, autorreferencias ni mezcla de holdout | Inventario y rankings validados contra particiones |
| Publicables | La precisión general se usaba como criterio de aceptación | publication_precision e intervalo independientes del conjunto para revisión |
| Dirección | Una relación direccional invertida contaba como tipo correcto | Métrica adicional de relación exacta, incluida orientación |
| Ranking | Vecinos sin etiqueta se contaban implícitamente como errores | Precisión puntual nula, desconocidos y cota inferior explícitos |
| Procedencia | Un fixture perfecto podía dar acceptance=true | Objetivos numéricos ligados a procedencia declarada, clasificación publicable y huella del dataset |
| CLI | JSON no finito e informes incompletos podían dejar resultados engañosos | INVALID_INPUT, código 2, rechazo de claves duplicadas y reemplazo atómico del informe |
| Archivos | --output podía coincidir con un archivo de entrada | Rechazo sin sobrescribir dataset o predicciones |
| Revisión | Una selección nueva podía conservar relaciones anteriores | Detalle limpiado, pertenencia verificada antes de decidir |
| Lecturas tardías | El resultado de otra nota podía repintar la selección actual | Resultado descartado y nueva lectura de la selección vigente |
| Filtro/filas | Desaparecer una nota no limpiaba el detalle; una fila retirada lanzaba StopIteration | Limpieza de revisión y decisión inexistente sin envío |

Las guardas de selección afectan por igual a Aprobar, Rechazar y Bloquear. Las lecturas
se mantienen en segundo plano y las actualizaciones de widgets permanecen en el hilo Tk.
No se cambian los controles de publicación, los hashes ni las autorizaciones de mantenimiento.

El vocabulario de relaciones se comparte desde `domain/graph_contracts.py`, sin dependencias
externas. graph_content conserva sus exportaciones; no cambia el contrato de sus consumidores.
El evaluador sigue funcionando como CLI independiente, sin instalar KO ni definir PYTHONPATH.

## Verificación

Las pruebas del evaluador y de selección reprodujeron los defectos antes de las correcciones.
Resultado nativo final de los 22 casos nuevos: **22 passed, 18 subtests passed en 0,81 s**.
Son 14 pruebas del evaluador y 8 de selección. Los fixtures de respuestas perfectas prueban
aritmética/contratos; no son métricas de un modelo ni se exportan como evaluación real.

La regresión seleccionada incluye estos casos y las 133 pruebas anteriores de grafo,
notas largas, migraciones, RAG, auditoría, Knowledge API, Bridge/editor y presentación.
El resultado final está en `evidence/continuation-review-regression.txt`. El ejecutor
mock-only sigue sin certificar event loop, red ni concurrencia reales. No es la suite global.

Resultado final tras el último cambio: **155 passed, 31 subtests passed en 98,34 s**.
Ruff no encuentra errores en los siete archivos Python de esta continuación; mypy pasa
sobre 177 archivos con la configuración existente y su aviso de cuerpos sin tipos.

Registros adicionales:

- `evidence/continuation-review-native.txt`: pytest nativo de los 22 casos nuevos.
- `evidence/continuation-review-ruff.txt`: calidad estática de los archivos modificados.
- `evidence/continuation-review-mypy.txt`: comprobación configurada de src.
- `evidence/semantic-evaluation-latest.json`: **NOT_VERIFIED**, metrics=null, sin predicciones reales.

La primera comprobación con la selección completa dio 155 pruebas y 31 subtests correctos;
se repitió tras aislar el vocabulario compartido para verificar también ese último cambio.
No se suman ejecuciones solapadas como casos independientes.

## Recorrido visual de KO

Se ejecutó `scripts/graph_ui_trial.py` sobre una raíz temporal exclusiva con dos notas
sintéticas y una relación pendiente. El script no inicia workers ni envía inferencias;
utiliza FakeNoteEditor. Se controló la ventana Tk real desde la herramienta de inspección.

| Acción | Resultado observado |
|---|---|
| Abrir Grafo de conocimiento | Dos notas indexadas y una relación por revisar |
| Seleccionar la primera nota | Conceptos/citas visibles y relación COMPLEMENTS hacia nota 2 |
| Seleccionar y aprobar la relación | Estado visible pasa de PENDING a APPROVED |
| Simular enlaces | Diff incorpora solo el bloque KO y el enlace relativo a la nota destino |
| Aplicar el lote temporal | Resultado por nota con write_id y sin error |
| Revertir último cambio | Diff retira el bloque gestionado y la acción devuelve otro write_id sin error |
| Cambiar a la segunda nota | Destino mostrado pasa a nota 1 y se cargan sus propias evidencias |
| Filtrar por graph_a | Desaparece la nota 2 y se limpia el detalle de revisión anterior |
| Cerrar | Ventana de ensayo desaparece; proceso termina con código 0 |

Las capturas se observaron en la sesión de inspección; no se generaron archivos PNG en
el repositorio. No se afirma una nueva comparación byte a byte a partir del recorrido
visual: esa propiedad sigue cubierta por las pruebas automatizadas de dominio existentes.

Reproducción del ensayo, desde la raíz del repositorio y con dependencias de desarrollo:

```powershell
$env:PYTHONPATH='src;.venv/Lib/site-packages'
py -3.13 scripts/graph_ui_trial.py --seconds 600
```

El ensayo ejecuta el código fuente y no recompila el ejecutable instalado. La ventana
identifica los datos como sintéticos y cierra como máximo al acabar el plazo; no configura
ni utiliza la bóveda de producción.

## Límites que permanecen

- El evaluador contrasta la estructura de la procedencia, no autentica por sí solo que
  se ejecutó el modelo declarado. acceptance solo describe objetivos numéricos de esa
  ejecución declarada. El informe conserva siempre auto_publication=NOT_CERTIFIED.
- Faltan predicciones reales, evaluación del holdout, calibración y revisión independiente
  del etiquetado. El conjunto congelado tiene solo 30 notas sintéticas.
- La comprobación síncrona del Broker devolvió ConnectError; la inicialización de asyncio
  agotó 8 segundos. Sus registros se conservan en continuation-broker-health.json y
  continuation-asyncio-probe.json. No se cambiaron TLS, permisos ni aislamiento.
- El recorrido visual de KO no demuestra Obsidian, backlinks, grafo real, New 3D Graph
  ni comunicación con el Bridge instalado. La inspección del manifiesto en Y: recibió
  acceso denegado y no se reintentó por otra ruta.
- Siguen pendientes suite global nativa, rendimiento integral y automatización habilitable
  tras la aceptación. No se activa publicación automática ni cambia el veredicto global.
