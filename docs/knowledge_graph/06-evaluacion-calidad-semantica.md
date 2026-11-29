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

Predicciones: objeto provenance, pairs [{a,b,relevant,type}] y rankings {note_id:[ids]}.
Se deben obtener ejecutando extracción y comparación reales, sin enviar etiquetas al modelo.
Conservar solicitudes, respuestas, modelo/digest, configuración y hashes del dataset.

Resultado actual: evidence/semantic-evaluation.json contiene metrics=null y NOT_VERIFIED.
No se sustituyen inferencias por etiquetas ni se presentan mocks como precision/recall real.
El entorno bloqueó el event loop antes de completar la comprobación de salud del Broker.
Una comprobación HTTP síncrona posterior al endpoint configurado también falló con
ConnectError; se conservó el resultado sin credenciales en evidence/broker-health.json.
La publicación automática sigue desactivada y NO está aprobada.
