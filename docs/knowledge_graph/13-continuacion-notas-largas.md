# Continuación: análisis de notas largas

29 de noviembre de 2026. Autoevaluación del constructor posterior al cierre de las tres
rondas independientes. No constituye otra ronda de arbitraje ni una certificación semántica.

## Cambios

- Eliminado el rechazo por superar 64.000 caracteres semánticos. Se reutiliza TextChunker
  para crear fragmentos de hasta 12.000 caracteres, conservando posiciones en el texto canónico.
- Los fragmentos usan semantic_jobs y graph_job_context. Sus resultados y modelos se conservan
  en SQLite. El índice completo solo se guarda cuando todas las partes tienen análisis válido.
  Las respuestas pueden llegar en distinto orden y el servicio puede reiniciarse entre ellas.
- Cada respuesta mantiene el contrato estricto y las citas locales se comprueban antes de
  trasladarse al documento. Una cita inventada o una respuesta para una versión antigua se rechaza.
- La agregación conserva conceptos distintos más allá de 50 por documento, combina alias y
  prioriza el tema del resumen. El máximo de 50 sigue siendo por respuesta de extracción.
- Una programación repetida no duplica trabajos. Cancelar y programar expresamente conserva
  las partes completadas; forzar crea otro lote auditable. Un fallo parcial no completa la nota.
- Las comparaciones usan extractos acotados por nota, con preferencia por evidencia compartida
  y contexto del resumen. El mapa de posiciones queda en el trabajo; una cita no puede cruzar
  una separación artificial entre extractos. No se vuelve a enviar el documento largo completo.
- Las pruebas de base de datos esperan ahora la migración 032 y comprueban las tablas del
  grafo. Se añade actualización desde versión 31 con nota preexistente, definición FTS intacta,
  idempotencia y ausencia de violaciones de claves foráneas. El fallo previo era `32 != 31`.

No se introduce otra cola, otro cliente de inferencia ni una migración adicional. Las pruebas
usan exclusivamente bóvedas temporales; la bóveda de producción no se modifica.

## Evidencia

| Comprobación | Resultado | Alcance |
|---|---|---|
| Línea base del grafo antes del cambio | 41 pruebas pasan | Adaptación mock-only existente |
| Nuevas pruebas de notas largas y base de datos | 13 pasan en 14,47 s | Pytest nativo; 10 del grafo largo y 3 de base |
| Regresión seleccionada después del cambio | 133 pasan y 13 subtests en 88,04 s | Adaptación mock-only; incluye las 13 anteriores |
| Ruff sobre los cuatro archivos Python de esta continuación | Sin errores | No reescribe avisos preexistentes ajenos |
| Mypy con la configuración del proyecto | Sin errores en 176 archivos | Conserva el aviso de cuerpos sin tipos |

No se suman las ejecuciones solapadas como pruebas distintas. La regresión cubre grafo,
casos adversarios existentes, notas largas, migraciones, índice RAG, auditoría semántica,
Knowledge API, integración de mantenimiento con el editor simulado, Bridge y presentación.

Las diez pruebas nuevas comprueban cobertura de caracteres con Unicode y líneas sin espacios,
reinicio y resultados desordenados, reanudación/idempotencia, citas inventadas, versiones
obsoletas, comparación con evidencia posterior al carácter 64.000, separaciones artificiales,
notas sin resumen con más de 50 conceptos, fallo parcial y simulación sin escritura.

Registros: `evidence/continuation-native-tests.txt`, `continuation-regression.txt`,
`continuation-ruff.txt` y `continuation-mypy.txt`.

Ejecución utilizada: Python 3.13.5 para pruebas, con las dependencias ya instaladas y
pytest 9.1.1; Python 3.14 para Ruff/mypy. No se instalaron paquetes ni se cambiaron sus rangos.

```powershell
$env:PYTHONPATH='src;.venv/Lib/site-packages'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
py -3.13 -m pytest tests/test_graph_long_notes.py tests/test_database.py -q --disable-warnings
py -3.13 scripts/run_graph_mock_tests.py tests/test_knowledge_graph.py::GraphTests tests/test_graph_adversarial.py::GraphAdversarialTests tests/test_graph_long_notes.py tests/test_database.py tests/test_note_index.py tests/test_semantic_audit.py tests/test_phase_ten_knowledge_api.py tests/test_obsidian_maintenance_integration.py tests/test_obsidian_bridge.py tests/test_ui_redesign.py tests/test_phase_seven_ui_snapshots.py -q --disable-warnings
```

En un entorno con red y asyncio operativos se debe ejecutar la misma selección con pytest
normal, sin `run_graph_mock_tests.py`, y después la suite completa.

## Estado pendiente

El probe de `asyncio.run(asyncio.sleep(0))` volvió a agotar 8 segundos, esta vez con
Python 3.11.9, sin terminar la inicialización. Las pruebas nuevas síncronas sí se ejecutan
con pytest normal; la regresión que incluye coroutines simuladas sigue usando la adaptación
explícita. Ninguna de las dos demuestra HTTP real, concurrencia de red o inferencias reales.

La extracción de todos los fragmentos no demuestra que el modelo identifique correctamente
todos los conceptos. La comparación selecciona extractos, por lo que su cobertura también
requiere evaluación. Siguen pendientes el holdout con el Broker, calibración 95 %/80 %,
recorrido real de KO/Obsidian/New 3D Graph, rendimiento integral y suite global nativa.
La publicación automática permanece bloqueada y el veredicto global sigue NO APROBADO.
