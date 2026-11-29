# Diagnóstico inicial — 29 de noviembre de 2026

Base de trabajo: commit `0aa8692`, árbol inicialmente limpio. Aplicación Python/Tkinter,
SQLite WAL/FTS5. No se migra el frontend ni se modifica otro proyecto del ecosistema.

Se estudiaron README, System_Architecture, Data_Contracts, CURRENT_STATE, Phase_6,
NoteIndexService, KnowledgeAccess, PublicationService, NoteReconciliationService,
SemanticMaintenanceService/SemanticRepository, migraciones 028/031, cliente y complemento
Obsidian Bridge y pruebas relacionadas. La documentación histórica no es una especificación
del estado actual: Phase_6 describe todavía escritura por os.replace, pero el servicio vigente
usa NoteEditor y el diario del Bridge.

Piezas reutilizadas: semantic_jobs, reserva atómica, backoff, claves firmadas de petición,
JSON local_only al Broker, fragmentos FTS5, fragment_embeddings, reconciliación, revisiones,
materializador condicional del mantenimiento y Bridge. Las relaciones entre notas se separan
de update_candidates: no constituyen propuestas de sustitución de afirmaciones.

La línea base completa se intentó tanto sobre el árbol como sobre una copia de HEAD obtenida
con git archive en .local/graph-validation/baseline-source. El entorno Windows se bloquea al
construir el event loop: socket._fallback_socketpair → accept. No hay un resultado global de
pytest que pueda declararse pasado. Python 3.11 incorpora SQLite 3.45 y ya falla en la
migración 006 preexistente; se usó Python 3.13/3.14 con SQLite más reciente. El ejecutable
del virtualenv se comprobó después operativo con Python3.14; el bloqueo de pytest era la
creación del event loop, no la ausencia del intérprete. Mypy pasó con ese Python3.14.

Se preservó una bóveda temporal por caso de prueba. La bóveda de producción no se modificó.
Los tres avisos generales de Ruff preexistentes se distinguen de los nuevos archivos.

Riesgos principales: falsos positivos entre dominios, contaminación recursiva por enlaces,
edición de ejemplos Markdown, concurrencia entre mantenimiento y grafo, recuperación entre
edición y commit, compatibilidad de vectores y apariencia engañosa de pruebas simuladas.
