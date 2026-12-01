# Evaluación de calidad semántica

Dataset congelado: dataset.json, 30 notas sintéticas en español/inglés, con trading, IA,
SEO, programación, finanzas, jardinería, cocina y un reloj aislado. Contiene ambigüedades,
un título engañoso, resúmenes explícitos y cuerpos sin resumen.

Separación: desarrollo8 notas/6 parejas (3 positivas y3 negativas); holdout22 notas/17 parejas
(7 positivas y10 negativas). Los identificadores y textos no se solapan entre particiones.
Las etiquetas fueron redactadas por el constructor según conexiones explícitas de los textos;
no hubo doble anotación humana independiente. Son casos controlados, no una muestra aleatoria
de la bóveda ni una medición de prevalencia real. No se calibró ningún parámetro con el holdout.

Las etiquetas de tipo son deliberadamente exigentes; algunas distinciones RELATED_TO/SIMILAR_TO
admiten desacuerdo razonable. Antes de certificación, deben revisarse por un anotador independiente.
Las notas aisladas tienen pares negativos explícitos; el resto del universo de parejas queda sin
etiquetar y no debe tratarse silenciosamente como negativo.

El evaluador calcula precision, recall, F1, FPR, exactitud de tipo e intervalos Wilson95%.
Precision@5/Recall@5 requieren rankings suministrados; los vecinos no etiquetados limitan su
interpretación. Se acepta como objetivo puntual ≥95% de precisión y ≥80% de recall, con tamaño
de muestra e incertidumbre informados, sin convertir muestras pequeñas en garantías.

```powershell
python scripts/evaluate_knowledge_graph.py --predictions ruta/predicciones-reales.json --output resultado.json
```

Predicciones: objeto provenance, pairs [{a,b,relevant,type,publishable,direction}] y
rankings {note_id:[ids]}. relevant y publishable son booleanos JSON; direction es opcional
(forward por defecto, reverse para invertir). UNRELATED exige relevant=false. Debe existir
una predicción explícita para cada pareja etiquetada; la ausencia no equivale a un negativo.
Se rechazan duplicados de pareja, IDs desconocidos, autorreferencias y mezcla de particiones.
Los rankings tampoco pueden contener duplicados ni referencias de otra partición.

publishable identifica el subconjunto propuesto para publicación automática, aunque esta
siga deshabilitada. Su precisión y su intervalo se calculan aparte de las relaciones para
revisión. Si falta esa clasificación, publication_precision=null y acceptance=false.
Las métricas de tipo y de relación exacta se distinguen: una relación direccional invertida
puede recuperar la pareja, pero no cuenta como relación exacta correcta.

Cuando un ranking incluye vecinos sin etiqueta, precision_at_5=null, se informa el número de
desconocidos y precision_at_5_lower_bound. Recall@5 se refiere solo a las relaciones etiquetadas.
No se convierte un vecino desconocido en falso positivo ni en negativo real.

Para comprobar objetivos numéricos, provenance debe declarar kind="broker_run", run_id,
model, dataset_sha256, configuration_sha256, labels_exposed_to_model=false y
candidate_generation_complete=true. La huella del dataset se contrasta con los bytes del
archivo leído; un desacuerdo invalida la entrada. Las declaraciones de procedencia no se
verifican independientemente por este script: acceptance solo informa objetivos numéricos
en esa ejecución declarada y no autoriza publicación ni certifica una entrega.

Se deben obtener los resultados ejecutando extracción y comparación reales, sin enviar
etiquetas al modelo. Conservar solicitudes, respuestas, modelo/digest, configuración y hashes.
El CLI rechaza NaN, infinitos y claves JSON duplicadas. Una entrada inválida guarda
INVALID_INPUT, metrics=null y devuelve código 2, sustituyendo un posible informe antiguo;
--output no puede apuntar al dataset ni a las predicciones. El informe se reemplaza atómicamente.
El evaluador puede ejecutarse sin instalar KO ni configurar PYTHONPATH; comparte el vocabulario
de relaciones del dominio, que no depende de red ni de paquetes externos.

Resultado actual: evidence/semantic-evaluation.json contiene metrics=null y NOT_VERIFIED.
No se sustituyen inferencias por etiquetas ni se presentan mocks como precision/recall real.
El entorno bloqueó el event loop antes de completar la comprobación de salud del Broker.
Una comprobación HTTP síncrona posterior al endpoint configurado también falló con
ConnectError; se conservó el resultado sin credenciales en evidence/broker-health.json.
La publicación automática sigue desactivada y NO está aprobada.

La continuación del 30-nov valida el propio evaluador con fixtures de aritmética y entradas
adversarias. No son inferencias ni métricas reales. `evidence/semantic-evaluation-latest.json`
conserva NOT_VERIFIED y metrics=null. Detalle en [la revisión posterior](14-validacion-evaluador-y-revision.md).

El seguimiento posterior ya conecta con el Broker 2.12 mediante Core y procesa dos notas
de desarrollo con inferencias reales. Esa muestra sirve para comprobar el contrato y
resolver defectos de citas/normalización; no se envían etiquetas al modelo ni se toca el
holdout. Las repeticiones reutilizan tareas idempotentes y no cuentan como muestras nuevas.
Las métricas globales siguen sin verificar. [Evidencia](15-verificacion-broker-real.md).
