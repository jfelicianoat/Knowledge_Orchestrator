# Contratos semánticos

Extracción: main_topic, secondary_topics, subtopics y hasta 50 concepts. Cada concepto
incluye canonical, domain, aliases, role (primary/secondary/incidental), kind
(concept/entity/technology/method/keyword) y evidencia start/end/quote.

Offsets: caracteres Python base cero sobre text canónico, no bytes ni posiciones del
Markdown original. Se exige igualdad literal con text[start:end]. Campos desconocidos,
números no finitos y evidencias inventadas se rechazan. El resumen es una prioridad de
análisis; el texto completo define el espacio de evidencias.

La frontera de respuesta del Broker puede resolver offsets mal contados únicamente si la
cita es literal y aparece una sola vez en el texto enviado. No admite aproximación,
normalización, paráfrasis ni selección arbitraria entre ocurrencias. Si los offsets ya
son correctos, se conservan. Los offsets propuestos y resueltos quedan en model_json
bajo evidence_resolution (unique-literal/1); la respuesta original permanece en el trabajo.
La API de ingesta y la función evidence() conservan su validación estricta, sin corrección.
En fragmentos y extractos, la resolución es local antes de trasladarse al texto completo.

En notas largas se reutiliza TextChunker para dividir el texto en fragmentos de hasta
12.000 caracteres. El contrato anterior se aplica a cada fragmento, con offsets locales.
KO verifica cada cita y la traslada a su posición en el texto completo. graph_job_context
conserva el lote, límites, índice y número de partes, análisis y modelo por fragmento.
Solo al disponer de todas las partes válidas se guarda graph_notes y se recuperan candidatos.
La agregación conserva todos los conceptos distintos; el máximo de 50 rige por respuesta,
no por documento. El resumen tiene prioridad para elegir el tema principal.

Las comparaciones de notas largas utilizan extractos de hasta 12.000 caracteres por nota,
priorizando evidencia de conceptos compartidos e incluyendo contexto del resumen. El trabajo
guarda el mapa de posiciones; la respuesta se valida en el extracto antes de traducirse al
texto completo. Se rechazan citas que atraviesen separaciones artificiales. La cobertura
semántica de esta selección necesita evaluación real; no demuestra por sí sola ausencia
de relaciones omitidas ni duplicidad global de documentos.

Normalización: dominio + forma sin tildes/casefold, glosario contextual y alias persistidos
con modelo, nota y evidencia de procedencia. Una identidad canónica existente prevalece
sobre un alias; no se fusionan dominios distintos por tener el mismo término. Las sugerencias
de equivalencia proceden del modelo y requieren evaluación semántica, no son verdades externas.

Comparación: type, explanation, confidence, source_evidence, target_evidence y direction
opcional forward/reverse. La dirección permite que una nota nueva amplíe una anterior aunque
los candidatos se ordenen por ID. Los tipos son RELATED_TO, EXTENDS, COMPLEMENTS, CONTRADICTS,
SUPPORTS, PREREQUISITE, APPLIES, EXAMPLE_OF, SIMILAR_TO, POTENTIAL_DUPLICATE y SUPERSEDES;
UNRELATED registra una evaluación negativa sin materializar una arista.

Cada arista guarda ID estable, origen/destino, tipo, hashes semánticos, citas, conceptos,
explicación, relevance, confidence, señales, algoritmo/modelo, fechas, revisión, estado y
procedencia. relevance combina señales recuperadas; confidence es la opinión del modelo.
Ninguna de ambas autoriza una escritura. PENDING/APPROVED/REJECTED/BLOCKED/STALE separan el
resultado de la decisión humana y de la validez de su evidencia. Rechazos/bloqueos humanos
se conservan incluso si un nuevo análisis propone otra tipología para la misma pareja.

Umbral inicial de revisión: 0,55. Candidate limit: 20 (1–100). Coseno mínimo orientativo:
0,65 dentro del mismo espacio compatible. Son parámetros provisionales, sin calibración
empírica certificada. auto_publish permanece bloqueado en cero por diseño de esta entrega.
