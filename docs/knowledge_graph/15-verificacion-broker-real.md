# Verificación con Broker real

30 de noviembre de 2026. Seguimiento de construcción y autoevaluación; no se abre otra
ronda de arbitraje independiente. Se mantienen las tres rondas anteriores y sus snapshots.

## Acceso confirmado

El Broker estaba en funcionamiento. La comprobación real devuelve HTTP 200,
status=healthy y contract_version=2.12. También responde su catálogo de modelos.
Los fallos de acceso anteriores no acreditaban una caída del servicio.

Había dos diferencias en el proceso de pruebas:

- HTTPX intentaba inicializar el proxy SOCKS de ALL_PROXY sin socksio instalado.
  La primera consulta de salud se hizo mediante el HTTPS_PROXY ya configurado;
  después se instaló socksio en una carpeta de dependencias de pruebas del repositorio.
  Se conservaron los proxies y la validación TLS.
- LOCALAPPDATA del proceso apuntaba a un perfil aislado sin conexión registrada de KO.
  El chequeo de autenticación devolvía 403. El runner puede leer explícitamente la
  configuración existente del perfil de Windows con --use-user-connection. Con ella
  se utiliza el gate de Core y su mecanismo habitual de obtención del token del Broker.

No se modificaron permisos, certificados, credenciales ni configuración de la instalación.
Los secretos no se imprimen ni se guardan en los informes. Las notas del usuario no se usan.

## Prueba de integración

`scripts/verify_graph_broker.py` crea una raíz nueva con UUID y dos notas sintéticas del
conjunto de desarrollo (t1/t2). Se importan como apuntes ya terminados, sin resumirlos.
No se inicia el worker general ni el editor Obsidian; solo se ejecutan los trabajos del grafo
mediante los servicios, cliente, autorización, cola y polling existentes de KO.

Resultado final en `evidence/real-broker-smoke.json`:

| Comprobación | Resultado |
|---|---|
| Salud | healthy; HTTP 200; contrato 2.12 |
| Autenticación | authenticated=true, auth_required=true |
| Core | Gate configurado y utilizado |
| Modelo reportado | granite4.1:30b; ollama; deployment local |
| Notas publicadas/indexadas en la raíz de prueba | 2 / 2 |
| Trabajos de extracción | 2 SUCCESS |
| Trabajos de comparación | 1 SUCCESS |
| Relación | SUPPORTS, PENDING, relevancia 0,65 |
| Publicación automática | 0; NOT_CERTIFIED |
| Bóveda de producción | No utilizada |

El PASS del runner significa contrato y cola integrados en esa muestra. No certifica la
tipología elegida por el modelo ni objetivos de precisión/recall sobre el conjunto reservado.

Las tres tareas originales sí ejecutaron inferencias reales. Las repeticiones recuperan
esos mismos IDs mediante idempotencia: la comprobación final registra tres tareas reutilizadas,
no tres inferencias nuevas ni una muestra estadística independiente. Se conservan sus
peticiones y respuestas reales, sin cabeceras de autenticación, en:

- `evidence/real-broker-first-responses.json`;
- `evidence/real-broker-validated-responses.json`;
- `evidence/real-broker-final-responses.json`.

## Defectos que reveló la prueba

**BR-01. Posiciones de citas mal contadas.** El modelo devolvió frases literales, pero
los números start/end no coincidían con su longitud o ubicación. Las dos extracciones
acababan en SEMANTIC_CONTRACT_FAILED. La frontera del Broker ahora puede localizar la
frase solo si existe exactamente y tiene una única aparición. Si hay ambigüedad, texto
inventado, paráfrasis o una estructura inválida, se rechaza. Se guardan los offsets
propuestos/resueltos y se conserva la respuesta original. La API de ingesta sigue siendo
estricta. Se cubren documentos completos, fragmentos y comparación de extractos.

**BR-02. Variante de concepto sin normalizar.** Después de resolver las citas, el modelo
proponía una conexión, pero solo se contaba un concepto compartido: relevancia 0,40 y
REJECTED. “Simulaciones Monte Carlo” y “Monte Carlo”, ambos en dominio trading, no coincidían.
Se añade una equivalencia contextual al glosario, sin cambiar el umbral 0,55 ni fusionar
dominios. La misma respuesta real, revalidada, obtiene dos conceptos compartidos y queda
PENDING con relevancia 0,65. No se aprueba ni materializa un enlace automáticamente.
El antes se conserva en `evidence/real-broker-before-normalization.json`.

Las correcciones utilizan únicamente desarrollo. No se calibraron parámetros con holdout.
El runner mantiene los estados de prueba para inspección y solicita cancelar solo sus
propias tareas que sigan activas al vencer el plazo; nunca cancela trabajos ajenos.

## Pruebas nativas

La inicialización real de asyncio ya funciona. Se ejecutó la suite completa con Python 3.13,
sin `run_graph_mock_tests.py`: **799 passed, 3 failed, 1 skipped, 211 subtests passed** en
524,78 s. Registro: `evidence/native-full-suite.txt`. Esa ejecución precede a BR-01/BR-02.

Dos fallos de Tk referían tk.tcl/cursors.tcl de la instalación Python 3.13. Los dos mismos
casos pasan al ejecutarlos con Python 3.14, compatible con el entorno de desarrollo.
El tercer caso de publicacion_conflicts sigue fallando: intercepta os.link para provocar
una caída, pero Windows utiliza otra vía de instalación. Ya se había reproducido sobre
HEAD original; PublicationService y ese test no tienen diferencias entre 0aa8692 y HEAD
ni cambios de esta continuación. No se cambia una expectativa para presentar una suite verde.
Revalidación: `evidence/native-failure-recheck.txt` (2 pasan, 1 falla).

Después de BR-01/BR-02 se ejecutó, con Python 3.14 y asyncio nativo, la selección de grafo,
notas largas, citas del Broker, índice RAG, migraciones, auditoría, Knowledge API, Bridge,
revisión y presentación: **165 passed, 36 subtests passed en 86,59 s**.
Registro: `evidence/native-final-graph-regression.txt`. Incluye diez casos nuevos para
citas exactas/ambiguas, conservación del contrato público y equivalencia de Monte Carlo.

La selección nativa verifica también los casos antes ejecutados con el adaptador mock-only,
pero sus fixtures de IA y de editor siguen siendo fixtures. No se confunden con las tres
tareas remotas de la prueba de integración ni con Obsidian real.

## Reproducción

Desde el repositorio, con sus dependencias de desarrollo. Si el entorno utiliza SOCKS,
debe disponer también de la dependencia socksio que requiere HTTPX; no desactivar proxies
ni verificación TLS para evitar un error de inicialización.

```powershell
$env:PYTHONPATH='src;.venv/Lib/site-packages;.local/graph-validation/proxy-dependencies'
py -3.13 scripts/verify_graph_broker.py --use-user-connection --output docs/knowledge_graph/evidence/real-broker-smoke.json
```

--use-user-connection solo lee la conexión existente. Los datos de trabajo se crean bajo
una carpeta nueva de .local/graph-validation; la base habitual no se migra ni se escribe.
Los informes no contienen secretos. La repetición puede reutilizar resultados remotos;
los IDs del Broker se registran para distinguir esa situación.

## Pendientes

La accesibilidad del Broker y esta muestra de integración dejan de estar pendientes.
Siguen pendientes evaluación completa del holdout, precisión/recall exigidos, anotación
independiente, rendimiento integral, suite global sin incidencias y recorrido de escritura,
backlinks/grafo y reversión a través de Obsidian/Bridge reales. No se activa publicación automática.
