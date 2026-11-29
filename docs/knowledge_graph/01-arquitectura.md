# Arquitectura

KnowledgeGraphService prepara contenido canónico, orquesta extracción y comparaciones,
valida contratos y evidencias y coordina GraphRepository. No invoca modelos directamente.
Todas las inferencias recorren PromptsMixin → semantic_jobs → SemanticBrokerProcessor → AI Broker.
El catálogo y la política existentes eligen modelos; las solicitudes mantienen local_only.

graph_content elimina propiedades, título H1, historial y el bloque gestionado fuera de
vallas de código. Prioriza el resumen si existe; acepta el cuerpo cuando falta. Conserva
un hash semántico independiente del SHA-256 completo que autoriza una edición.

Recuperación de candidatos: conceptos normalizados contextualmente, FTS5 existente,
candidatos de claims y vectores existentes. La comparación contextual posterior exige
citas literales de ambos contenidos. Compartir temática o una palabra no crea por sí solo un enlace.

Los vectores no se duplican: graph_vector_buckets es un índice auxiliar de proyecciones
LSH deterministas sobre fragment_embeddings. El índice se completa a razón de 512 vectores
por ciclo existente. Se consultan el bucket y sus diez vecinos de un bit; se puntúan como
máximo tres grupos de candidate_limit×3 vectores. Modelo, digest y dimensión deben coincidir.
El límite evita barrer todos los pares; la aproximación puede omitir vecinos y necesita evaluación real.

GraphPublicationService genera vistas previas puras. Una aprobación de relación no escribe
notas. Una aplicación expresa persiste intención, copia previa y reservas de todas las notas
implicadas; reutiliza SemanticMaintenanceService._materialize y el Bridge. Después verifica
el recibo, hashes y decisiones antes de actualizar SQLite. La recuperación usa la intención.

Las relaciones no generan nodos artificiales por palabra. La agrupación visual puede usar
las carpetas temáticas existentes de KO. Ninguna configuración de Obsidian se cambia.

La migración 032 es aditiva: no reconstruye los índices actuales. Las comparaciones del
grafo usan la ocupación de nota EXTRACT de la cola legacy, con operation=compare en
graph_job_context: el tipo legacy COMPARE exige un candidato de sustitución de claims y no
se puede reutilizar semánticamente para enlaces. El consumidor distingue el prefijo graph_.
