"""Additive graph persistence. Jobs remain in the shared semantic repository."""

from __future__ import annotations

import json
from contextlib import closing
from typing import Any

from knowledge_orchestrator.domain.knowledge import KnowledgeConflict
from knowledge_orchestrator.repositories.database import Database
from knowledge_orchestrator.services.graph_content import ALGORITHM, digest, encoded, fold, normalize


class GraphRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    def audit(connection, action: str, details: dict) -> None:
        connection.execute(
            "INSERT INTO events(event_type,message,details_json) VALUES (?,?,?)",
            ("GRAPH_" + action, "Grafo de conocimiento: " + action, encoded(details)),
        )

    def config(self) -> dict:
        with closing(self.database.connect(readonly=True)) as c:
            return dict(c.execute("SELECT * FROM graph_config WHERE config_id=1").fetchone())

    def configure(self, *, actor: str = "user:desktop", **changes) -> dict:
        if not changes or not set(changes) <= {"incremental", "paused", "candidate_limit", "review_threshold"}:
            raise ValueError("Configuración desconocida; publicación automática no certificada")
        for key, value in changes.items():
            if key in {"paused", "incremental"} and type(value) is not bool:
                raise ValueError("Se requiere un booleano")
            if key == "candidate_limit" and (type(value) is not int or not 1 <= value <= 100):
                raise ValueError("Límite de candidatos: 1–100")
            if key == "review_threshold" and (type(value) not in {int, float} or not 0 <= value <= 1):
                raise ValueError("Umbral: 0–1")
        with self.database.transaction(immediate=True) as c:
            c.execute(
                "UPDATE graph_config SET " + ",".join(f"{key}=?" for key in changes) + " WHERE config_id=1",
                list(changes.values()),
            )
            self.audit(c, "CONFIGURED", {"actor": actor, **changes})
        return self.config()

    def indexed(self, note_id: int) -> dict | None:
        with closing(self.database.connect(readonly=True)) as c:
            row = c.execute("SELECT * FROM graph_notes WHERE note_id=?", (note_id,)).fetchone()
            return dict(row) if row else None

    def context(self, job_id: str) -> dict | None:
        with closing(self.database.connect(readonly=True)) as c:
            row = c.execute("SELECT context_json FROM graph_job_context WHERE job_id=?", (job_id,)).fetchone()
            return json.loads(row[0]) if row else None

    def store_analysis(self, note_id: int, text: str, summary: str, analysis: dict, model: dict) -> None:
        semantic_hash = digest(text)
        with self.database.transaction(immediate=True) as c:
            prior = c.execute("SELECT semantic_hash FROM graph_notes WHERE note_id=?", (note_id,)).fetchone()
            if prior and prior[0] != semantic_hash:
                c.execute(
                    "UPDATE graph_relations SET status='STALE',revision=revision+1 "
                    "WHERE (source_id=? OR target_id=?) AND status IN ('PENDING','APPROVED')",
                    (note_id, note_id),
                )
            c.execute(
                "INSERT INTO graph_notes(note_id,semantic_hash,text,summary,analysis_json,model_json,algorithm) "
                "VALUES (?,?,?,?,?,?,?) ON CONFLICT(note_id) DO UPDATE SET semantic_hash=excluded.semantic_hash,"
                "text=excluded.text,summary=excluded.summary,analysis_json=excluded.analysis_json,"
                "model_json=excluded.model_json,algorithm=excluded.algorithm,indexed_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')",
                (note_id, semantic_hash, text, summary, encoded(analysis), encoded(model), ALGORITHM),
            )
            c.execute("DELETE FROM graph_note_concepts WHERE note_id=?", (note_id,))
            for item in analysis["concepts"]:
                canonical, domain = normalize(item["canonical"], item["domain"])
                concept_id = digest(domain + ":" + canonical)[:32]
                known = c.execute(
                    "SELECT concept_id FROM graph_concepts WHERE domain=? AND canonical=?", (domain, canonical)
                ).fetchone()
                alias = c.execute(
                    "SELECT concept_id FROM graph_aliases WHERE domain=? AND alias=?", (domain, canonical)
                ).fetchone()
                if not known and alias:
                    concept_id = alias["concept_id"]
                    canonical = c.execute(
                        "SELECT canonical FROM graph_concepts WHERE concept_id=?", (concept_id,)
                    ).fetchone()[0]
                c.execute(
                    "INSERT OR IGNORE INTO graph_concepts VALUES (?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                    (concept_id, canonical, domain),
                )
                # Equivalence suggestions are auditable data, never unreviewed merge instructions.
                for alias in [item["canonical"], *item["aliases"]]:
                    c.execute(
                        "INSERT OR IGNORE INTO graph_aliases VALUES (?,?,?,?)",
                        (
                            domain,
                            fold(alias),
                            concept_id,
                            encoded({"note_id": note_id, "model": model, "evidence": item["evidence"]}),
                        ),
                    )
                c.execute(
                    "INSERT OR IGNORE INTO graph_note_concepts VALUES (?,?,?,?,?)",
                    (note_id, concept_id, item["role"], item["kind"], encoded(item["evidence"])),
                )
            self.audit(c, "INDEXED", {"note_id": note_id, "semantic_hash": semantic_hash, "model": model})

    def concepts(self, note_id: int) -> list[dict]:
        with closing(self.database.connect(readonly=True)) as c:
            return [
                dict(r)
                for r in c.execute(
                    "SELECT k.*,n.role,n.kind,n.evidence_json FROM graph_note_concepts n "
                    "JOIN graph_concepts k USING(concept_id) WHERE n.note_id=? "
                    "ORDER BY n.role,k.canonical",
                    (note_id,),
                )
            ]

    def relations(
        self,
        note_id: int | None = None,
        *,
        status: str | None = None,
        relation_type: str | None = None,
        limit: int = 500,
    ) -> list[dict]:
        clauses = ["1=1"]
        args: list[Any] = []
        if note_id is not None:
            clauses.append("(source_id=? OR target_id=?)")
            args.extend([note_id, note_id])
        if status:
            clauses.append("status=?")
            args.append(status)
        if relation_type:
            clauses.append("type=?")
            args.append(relation_type)
        with closing(self.database.connect(readonly=True)) as c:
            rows = c.execute(
                "SELECT * FROM graph_relations WHERE "
                + " AND ".join(clauses)
                + " ORDER BY relevance DESC,relation_id LIMIT ?",
                [*args, min(1000, max(1, limit))],
            )
            return [dict(r) for r in rows]

    def relation(self, relation_id: str) -> dict:
        with closing(self.database.connect(readonly=True)) as c:
            row = c.execute("SELECT * FROM graph_relations WHERE relation_id=?", (relation_id,)).fetchone()
            if not row:
                raise LookupError("Relación inexistente")
            return dict(row)

    def decide(self, relation_id: str, status: str, *, expected_revision: int, actor: str) -> dict:
        if status not in {"APPROVED", "REJECTED", "BLOCKED", "PENDING"}:
            raise ValueError("Decisión inválida")
        with self.database.transaction(immediate=True) as c:
            if c.execute(
                "SELECT 1 FROM graph_write_notes n JOIN graph_writes w USING(write_id) "
                "JOIN graph_relations r ON n.note_id IN (r.source_id,r.target_id) "
                "WHERE r.relation_id=? AND w.status='APPLYING'",
                (relation_id,),
            ).fetchone():
                raise KnowledgeConflict("La relación participa en una escritura pendiente")
            changed = c.execute(
                "UPDATE graph_relations SET status=?,human_decision=?,revision=revision+1,"
                "checked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE relation_id=? AND revision=?",
                (status, None if status == "PENDING" else status, relation_id, expected_revision),
            )
            if changed.rowcount != 1:
                raise KnowledgeConflict("La relación cambió; vuelve a revisarla")
            self.audit(c, "DECISION", {"relation_id": relation_id, "actor": actor, "status": status})
        return self.relation(relation_id)

    def save_relation(self, record: dict) -> str:
        with self.database.transaction(immediate=True) as c:
            if record["provenance"] == "automatic":
                blocked = c.execute(
                    "SELECT relation_id FROM graph_relations WHERE "
                    "((source_id=? AND target_id=?) OR (source_id=? AND target_id=?)) "
                    "AND human_decision IN ('REJECTED','BLOCKED') LIMIT 1",
                    (record["source_id"], record["target_id"], record["target_id"], record["source_id"]),
                ).fetchone()
                if blocked:
                    return blocked["relation_id"]
            old = c.execute("SELECT * FROM graph_relations WHERE relation_id=?", (record["relation_id"],)).fetchone()
            if old:
                if old["human_decision"] in {"REJECTED", "BLOCKED"}:
                    return old["relation_id"]
                unchanged = old["source_hash"] == record["source_hash"] and old["target_hash"] == record["target_hash"]
                if unchanged and old["human_decision"] == "APPROVED":
                    return old["relation_id"]
                c.execute("DELETE FROM graph_relations WHERE relation_id=?", (record["relation_id"],))
                record["revision"] = old["revision"] + 1
                record["created_at"] = old["created_at"]
            columns = list(record)
            c.execute(
                "INSERT INTO graph_relations("
                + ",".join(columns)
                + ") VALUES ("
                + ",".join("?" for _ in columns)
                + ")",
                [record[key] for key in columns],
            )
            self.audit(c, "RELATION_EVALUATED", {"relation_id": record["relation_id"], "status": record["status"]})
        return record["relation_id"]

    def jobs(self, limit: int = 200) -> list[dict]:
        with closing(self.database.connect(readonly=True)) as c:
            return [
                dict(r)
                for r in c.execute(
                    "SELECT j.job_id,j.note_id,j.kind,j.status,j.attempt,j.error_code,"
                    "j.error_message,j.updated_at FROM semantic_jobs j "
                    "JOIN graph_job_context g USING(job_id) ORDER BY j.created_at DESC LIMIT ?",
                    (limit,),
                )
            ]

    def cancel(self) -> int:
        with self.database.transaction(immediate=True) as c:
            result = c.execute(
                "UPDATE semantic_jobs SET status='ERROR',error_code='GRAPH_CANCELLED' "
                "WHERE job_id IN (SELECT job_id FROM graph_job_context) "
                "AND status IN ('READY','SUBMITTING','QUEUED','PROCESSING')"
            )
            self.audit(c, "CANCELLED", {"jobs": result.rowcount})
            return result.rowcount

    def notes(self, query: str = "", *, isolated: bool = False, limit: int = 200) -> list[dict[str, Any]]:
        with closing(self.database.connect(readonly=True)) as c:
            rows = c.execute(
                "SELECT n.note_id,c.title,n.topic_id,n.vault_path,g.semantic_hash,g.indexed_at "
                "FROM notes n JOIN captures c USING(capture_id) LEFT JOIN graph_notes g USING(note_id) "
                "WHERE n.status='PUBLISHED' AND (?='' OR instr(lower(c.title),lower(?))>0) "
                "AND (?=0 OR NOT EXISTS(SELECT 1 FROM graph_relations r WHERE r.status='APPROVED' "
                "AND (r.source_id=n.note_id OR r.target_id=n.note_id))) ORDER BY n.note_id LIMIT ?",
                (query, query, isolated, min(1000, max(1, limit))),
            )
            return [dict(r) for r in rows]
