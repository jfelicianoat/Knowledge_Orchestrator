"""Synthetic SQL/candidate benchmark; no LLM/Obsidian or production vault is used."""

from __future__ import annotations

import argparse
import json
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path
from types import SimpleNamespace

from knowledge_orchestrator.repositories.database import Database
from knowledge_orchestrator.services.graph_content import ALGORITHM, digest
from knowledge_orchestrator.services.knowledge_graph import KnowledgeGraphService
from knowledge_orchestrator.services.note_index import EmbeddingModel, _pack
from knowledge_orchestrator.services.vector_buckets import vector_bucket


def benchmark(size: int, *, vectors: bool = False) -> dict:
    with tempfile.TemporaryDirectory(prefix="ko-graph-benchmark-") as temporary:
        root = Path(temporary).resolve()
        db = Database(root / "state.db")
        db.initialize()
        tracemalloc.start()
        start = time.perf_counter()
        with db.transaction(immediate=True) as c:
            for identifier in range(1, size + 1):
                group = (identifier - 1) // 20
                text = f"Backtesting aplicado al caso técnico grupo{group}."
                content_hash = digest(text)
                c.execute(
                    "INSERT INTO captures(capture_id,contract_version,source_type,title,status,sha256,"
                    "original_filename,metadata_json,transcript_content) VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        str(identifier),
                        "1.0",
                        "generic",
                        f"Nota {identifier}",
                        "COMPLETED",
                        content_hash,
                        f"{identifier}.md",
                        "{}",
                        text,
                    ),
                )
                c.execute(
                    "INSERT INTO notes(note_id,capture_id,vault_path,status,content_hash) VALUES (?,?,?,?,?)",
                    (identifier, str(identifier), str(root / f"{identifier}.md"), "PUBLISHED", content_hash),
                )
                c.execute(
                    "INSERT INTO graph_notes(note_id,semantic_hash,text,summary,analysis_json,model_json,algorithm) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (identifier, content_hash, text, text, "{}", "{}", ALGORITHM),
                )
                concept = f"group-{group}"
                c.execute(
                    "INSERT OR IGNORE INTO graph_concepts(concept_id,canonical,domain) VALUES (?,?,?)",
                    (concept, f"grupo{group}", "benchmark"),
                )
                c.execute(
                    "INSERT INTO graph_note_concepts VALUES (?,?,?,?,?)",
                    (identifier, concept, "primary", "concept", "{}"),
                )
                fragment = c.execute(
                    "INSERT INTO note_fragments(note_id,content_hash,ordinal,heading,text) VALUES (?,?,0,?,?)",
                    (identifier, content_hash, "", text),
                )
                if vectors:
                    # Deterministic synthetic 128-dimensional vectors, shared within each group.
                    import random

                    randomizer = random.Random(group)
                    vector = [randomizer.uniform(-1, 1) for _ in range(128)]
                    c.execute(
                        "INSERT INTO fragment_embeddings(fragment_id,model_key,digest,dimensions,vector) "
                        "VALUES (?,?,?,?,?)",
                        (fragment.lastrowid, "fixture/local/synthetic", "fixture-v1", 128, _pack(vector)),
                    )
                    c.execute(
                        "INSERT INTO graph_vector_buckets VALUES (?,?,?,?,?)",
                        (fragment.lastrowid, "fixture/local/synthetic", "fixture-v1", 128, vector_bucket(vector)),
                    )
        seed_seconds = time.perf_counter() - start
        model = EmbeddingModel("fixture", "local", "synthetic") if vectors else None
        graph = KnowledgeGraphService(db, root, None, SimpleNamespace(model=lambda: model))
        timings, counts = [], []
        for identifier in [1, size // 4 + 1, size // 2 + 1, size * 3 // 4 + 1, size]:
            start = time.perf_counter()
            candidates = graph.candidates(identifier)
            timings.append(time.perf_counter() - start)
            counts.append(len(candidates))
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        return {
            "notes": size,
            "synthetic": True,
            "seed_seconds": seed_seconds,
            "candidate_seconds_median": statistics.median(timings),
            "candidate_seconds_max": max(timings),
            "comparisons_per_increment_max": max(counts),
            "candidate_queries": len(timings),
            "peak_python_bytes": peak,
            "database_bytes": db.path.stat().st_size,
            "broker_calls_actual": 0,
            "embeddings_enabled": vectors,
            "embedding_dimensions": 128 if vectors else None,
            "vector_candidates_bound_per_query": 180 if vectors else 0,
            "scope": "SQL ingestion + concept/FTS/optional LSH candidates; excludes inference, UI and vault IO",
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {
        "results": [benchmark(n, vectors=v) for v in (False, True) for n in (100, 1000, 5000, 10000)],
        "baseline": "New capability: no prior graph engine; compare growth, not end-to-end latency.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
