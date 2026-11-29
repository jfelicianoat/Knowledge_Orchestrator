# Pruebas de rendimiento

```powershell
$env:PYTHONPATH='src'
python scripts/benchmark_knowledge_graph.py --output docs/knowledge_graph/evidence/performance.json
```

Se ejecutaron tamaños100,1000,5000 y10000, con conceptos/FTS y también con vectores
sintéticos de128 dimensiones. Se registran tiempo de carga, mediana/máximo de cinco
consultas incrementales, máximo de candidatos, memoria Python trazada y tamaño SQLite.
La memoria trazada no equivale a RSS completo del proceso; el tamaño puede dejar fuera WAL.

En la ejecución guardada con10000 notas y vectores, la carga sintética tardó aproximadamente14s;
la mediana de recuperación de candidatos,21ms. Se produjeron como máximo19 candidatos
en ese dataset; la configuración limita a20. No se realizaron llamadas al Broker.
La cota de puntuación de vectores es180 por nota con el límite predeterminado, evitando
comparar la nota contra todos los vectores de la bóveda. El backfill se realiza por lotes de512.

Son mediciones de persistencia/recuperación sobre datos controlados. No incluyen lectura
de10000 ficheros reales, extracción LLM, tiempos de cola, publicación, UI ni Obsidian.
El agrupamiento sintético favorece coincidencias: no permite inferir recall del índice LSH.
No hay comparación numérica extremo a extremo contra un motor anterior porque KO no tenía
esta funcionalidad. El estado anterior se conserva en el commit de línea base.

Quedan NO VERIFICADOS: datos reales, otras dimensiones/modelos, coste de inferencia,
RSS total, largos recorridos incrementales y latencia completa de indexación masiva.
