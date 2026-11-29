# Arbitraje Gauntlet

Modalidad: **árbitro independiente**, agente separado con acceso a requisitos, código y
pruebas. No recibió las conclusiones del constructor para formular sus hallazgos.
Sus pruebas están en tests/test_graph_adversarial.py; informes en evidence/arbiter-round-N.md.
Se limitó el proceso a tres rondas de arbitraje.

Ronda1: siete fallos reproducidos: marcadores en ejemplos humanos, negativa UNRELATED,
contaminación del índice, reanudación tras cancelar, alias no reutilizados, booleano HTTP
e idempotencia de reindexado. Se corrigieron conservando las reproducciones del árbitro.

Ronda2: se identificaron también accesos a campos inexistentes de SemanticJob, bloqueo
incompleto de notas que sirven como evidencia de mantenimiento y la restricción de cola
que impedía crear comparaciones de notas. La ejecución registró29 pasadas y2 fallidas
en ese snapshot. Las correcciones reutilizan la cola y las reservas existentes; no relajan
controles ni transforman enlaces en sustituciones de claims.

Se añadió dirección inversa de relaciones y se sustituyó el barrido completo de vectores
por recuperación acotada mediante un índice auxiliar. Las pruebas de vectores son sintéticas.

La tercera ronda y el veredicto independiente definitivo se conservan en su informe, sin
sustituirlo por la interpretación del constructor. Las limitaciones de los mocks, de red y
de la verificación real forman parte del veredicto; pasar tests no aprueba la semántica.

Resultado independiente final:39 pruebas pasadas en38.01s; AG-01–AG-11 corregidos y
revalidados. Después se añadieron dos comprobaciones de integración del constructor
(intercalado de reconciliación y separación de métricas de claims):41 pruebas finales
pasadas en35.73s. Estas dos comprobaciones adicionales son autoevaluación y se documentan
en evidence/constructor-integration-checks.md; no constituyen una cuarta ronda independiente.
