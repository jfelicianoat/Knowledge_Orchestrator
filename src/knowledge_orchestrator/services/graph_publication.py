"""Explicit previews and durable graph edits using the existing Obsidian editor only."""

from __future__ import annotations

import difflib
import json
import os
import re
import uuid
from contextlib import closing
from pathlib import Path
from urllib.parse import quote, unquote

from knowledge_orchestrator.domain.knowledge import KnowledgeConflict
from knowledge_orchestrator.integrations.obsidian_bridge import ObsidianBridgeUnavailable
from knowledge_orchestrator.services.graph_content import END, START, digest, encoded, managed_span, semantic_content


class GraphPublicationService:
    def __init__(self, graph, maintenance) -> None:
        self.graph, self.maintenance = graph, maintenance
        self.database = graph.database
        self.checkpoint = lambda _name: None

    def preview(self, note_id: int) -> dict:
        doc = self.graph.document(note_id)
        original = doc["content"]
        span = managed_span(original)
        manual = original[: span[0]] + original[span[1] :] if span else original
        lines, guards, included, targets = [], {}, [], set()
        guards[note_id] = self._guard(doc)
        for relation in self.graph.repository.relations(note_id, status="APPROVED", limit=1000):
            identifier = relation["target_id"] if relation["source_id"] == note_id else relation["source_id"]
            try:
                other = self.graph.document(identifier)
                for key, current in (
                    ("source", doc if relation["source_id"] == note_id else other),
                    ("target", doc if relation["target_id"] == note_id else other),
                ):
                    if current["semantic_hash"] != relation[key + "_hash"]:
                        raise KnowledgeConflict("Relación con evidencia obsoleta")
            except (ValueError, LookupError):
                # Invalidated automatic links disappear from the managed block only.
                continue
            relative = Path(other["path"]).relative_to(self.graph.vault).with_suffix("").as_posix()
            if identifier in targets or self._manual_link(manual, relative, Path(doc["path"])):
                continue
            targets.add(identifier)
            # Escape prose from model/user so it cannot inject extra links or managed markers.
            explanation = re.sub(r"[\[\]<>\r\n|]", " ", relation["explanation"])[:500]
            if any(character in relative for character in ("[", "]", "|", "#", "^", "\n", "\r")):
                # KO's own filenames may contain brackets. Markdown URL encoding is unambiguous
                # and Obsidian indexes these links in its native graph too.
                url = quote(os.path.relpath(other["path"], Path(doc["path"]).parent).replace("\\", "/"), safe="/")
                label = re.sub(r"[\[\]\r\n]", " ", Path(other["path"]).stem)
                link = f"[{label}]({url})"
            else:
                link = f"[[{relative}]]"
            lines.append(f"- {link} — {relation['type']}: {explanation}")
            guards[identifier] = self._guard(other)
            included.append({"relation_id": relation["relation_id"], "revision": relation["revision"]})
        newline = "\r\n" if "\r\n" in original else "\n"
        block = newline.join([START, "## Notas relacionadas — KO", "", *lines, END]) if lines else ""
        if span:
            updated = original[: span[0]] + block + original[span[1] :]
        elif block:
            # Prefix belongs to the managed span, so removing the block restores original bytes.
            updated = (
                original
                + newline * 2
                + START
                + newline
                + "## Notas relacionadas — KO"
                + newline * 2
                + newline.join(lines)
                + newline
                + END
            )
        else:
            updated = original
        if semantic_content(updated)[0] != semantic_content(original)[0]:
            raise KnowledgeConflict("El cambio alteraría el contenido semántico")
        plan = {
            "note_id": note_id,
            "path": doc["path"],
            "base_hash": digest(original),
            "result_hash": digest(updated),
            "before": original,
            "after": updated,
            "guards": list(guards.values()),
            "relations": included,
        }
        self._check_claim_spans(plan)
        return self._with_diff(plan)

    def _manual_link(self, text: str, relative: str, source: Path) -> bool:
        stem = relative.rsplit("/", 1)[-1]
        links = [
            link.split("|", 1)[0].split("#", 1)[0].removesuffix(".md") for link in re.findall(r"\[\[([^\]]+)\]\]", text)
        ]
        if relative in links:
            return True
        if stem in links:
            matches = list(self.graph.vault.rglob(stem + ".md"))
            if len(matches) == 1:
                return True
        for link in re.findall(r"\[[^\]]*\]\(<?([^\s)>]+)>?\)", text):
            candidate = (source.parent / unquote(link)).resolve()
            if candidate == (self.graph.vault / (relative + ".md")).resolve():
                return True
        return False

    @staticmethod
    def _guard(doc: dict) -> dict:
        return {"note_id": doc["note_id"], "path": doc["path"], "semantic_hash": doc["semantic_hash"]}

    @staticmethod
    def _with_diff(plan: dict) -> dict:
        return {
            **plan,
            "plan_hash": digest(encoded(plan)),
            "diff": "".join(
                difflib.unified_diff(
                    plan["before"].splitlines(keepends=True),
                    plan["after"].splitlines(keepends=True),
                    fromfile="antes.md",
                    tofile="despues.md",
                )
            ),
        }

    def _check_claim_spans(self, plan: dict) -> None:
        with closing(self.database.connect(readonly=True)) as c:
            for row in c.execute(
                "SELECT span_start,span_end FROM knowledge_claims WHERE note_id=? AND status='ACTIVE'",
                (plan["note_id"],),
            ):
                start, end = row
                if plan["before"][start:end] != plan["after"][start:end]:
                    raise KnowledgeConflict("El bloque desplazaría afirmaciones; requiere reconciliación")

    def _validate(self, plan: dict, *, replaced: bool = False) -> None:
        for guard in plan["guards"]:
            if replaced and guard["note_id"] == plan["note_id"]:
                path = Path(guard["path"])
                with closing(self.database.connect(readonly=True)) as c:
                    row = c.execute(
                        "SELECT vault_path,status FROM notes WHERE note_id=?", (guard["note_id"],)
                    ).fetchone()
                if (
                    not row
                    or row["status"] != "PUBLISHED"
                    or Path(row["vault_path"]).resolve() != path.resolve()
                    or digest(path.read_bytes().decode("utf-8")) != plan["result_hash"]
                ):
                    raise KnowledgeConflict("La nota cambió durante la aplicación")
            else:
                doc = self.graph.document(guard["note_id"])
                if doc["path"] != guard["path"] or doc["semantic_hash"] != guard["semantic_hash"]:
                    raise KnowledgeConflict("Una nota cambió desde la simulación")
                if guard["note_id"] == plan["note_id"] and doc["content_hash"] != plan["base_hash"]:
                    raise KnowledgeConflict("La nota destino cambió desde la simulación")
        for item in plan["relations"]:
            current = self.graph.repository.relation(item["relation_id"])
            if current["status"] != "APPROVED" or current["revision"] != item["revision"]:
                raise KnowledgeConflict("Una decisión cambió desde la simulación")

    def apply(self, preview: dict, *, expected_plan_hash: str, actor: str = "user:desktop") -> str:
        # A client-supplied hash is not authorization for arbitrary replacement text.
        preview = (
            self.reversion_preview(preview["reverts"]) if preview.get("reverts") else self.preview(preview["note_id"])
        )
        plan = {k: v for k, v in preview.items() if k not in {"plan_hash", "diff"}}
        if digest(encoded(plan)) != expected_plan_hash:
            raise KnowledgeConflict("La autorización no corresponde a esta vista previa")
        if plan["base_hash"] == plan["result_hash"]:
            return ""
        self._validate(plan)
        self._check_claim_spans(plan)
        write_id = "graph_write_" + uuid.uuid4().hex
        with self.database.transaction(immediate=True) as c:
            for guard in plan["guards"]:
                self._reserve_check(c, guard["note_id"])
            c.execute(
                "INSERT INTO graph_writes(write_id,note_id,status,actor,base_hash,result_hash,before_text,"
                "after_text,plan_json,plan_hash) VALUES (?,?,'APPLYING',?,?,?,?,?,?,?)",
                (
                    write_id,
                    plan["note_id"],
                    actor,
                    plan["base_hash"],
                    plan["result_hash"],
                    plan["before"],
                    plan["after"],
                    encoded(plan),
                    expected_plan_hash,
                ),
            )
            c.executemany(
                "INSERT INTO graph_write_notes VALUES (?,?)", [(write_id, guard["note_id"]) for guard in plan["guards"]]
            )
            revision = c.execute(
                "SELECT coalesce(max(revision),0)+1 FROM note_revisions WHERE note_id=?", (plan["note_id"],)
            ).fetchone()[0]
            c.execute(
                "INSERT INTO note_revisions(note_id,revision,content_text,content_hash,reason) VALUES (?,?,?,?,?)",
                (plan["note_id"], revision, plan["before"], plan["base_hash"], "Graph backup " + write_id),
            )
            self.graph.repository.audit(
                c, "WRITE_AUTHORIZED", {"write_id": write_id, "actor": actor, "plan_hash": expected_plan_hash}
            )
        self.checkpoint("graph_intent")
        self._apply(write_id, plan)
        return write_id

    @staticmethod
    def _reserve_check(c, note_id: int) -> None:
        from knowledge_orchestrator.repositories.maintenance_states import claim_in_application, note_in_reversion

        if (
            note_in_reversion(c, note_id)
            or c.execute(
                "SELECT 1 FROM update_candidates WHERE status='APPLYING' AND target_note_id=?", (note_id,)
            ).fetchone()
        ):
            raise KnowledgeConflict("La nota participa en otra edición pendiente")
        for row in c.execute("SELECT claim_id FROM knowledge_claims WHERE note_id=?", (note_id,)):
            if claim_in_application(c, row["claim_id"]):
                raise KnowledgeConflict("La nota respalda una actualización semántica en curso")

    def _apply(self, write_id: str, plan: dict) -> None:
        try:
            path = Path(plan["path"])
            replaced = digest(path.read_bytes().decode("utf-8")) == plan["result_hash"]
            self._validate(plan, replaced=replaced)
            if not replaced:
                self.maintenance._materialize(
                    path,
                    path.with_name("." + write_id + ".tmp"),
                    plan["after"],
                    plan["result_hash"],
                    expected_base_hash=plan["base_hash"],
                )
            self.checkpoint("graph_replaced")
            self._validate(plan, replaced=True)
            with self.database.transaction(immediate=True) as c:
                current = c.execute("SELECT content_hash FROM notes WHERE note_id=?", (plan["note_id"],)).fetchone()
                if current[0] != plan["base_hash"]:
                    raise KnowledgeConflict("La versión registrada cambió durante la edición")
                c.execute(
                    "UPDATE notes SET content_hash=?,revision=(SELECT max(other.revision)+1 FROM notes other "
                    "WHERE other.capture_id=notes.capture_id),"
                    "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                    "WHERE note_id=?",
                    (plan["result_hash"], plan["note_id"]),
                )
                # This edit changes no fragment text or claim spans; reuse the existing vectors.
                c.execute(
                    "UPDATE note_fragments SET content_hash=? WHERE note_id=? AND content_hash=?",
                    (plan["result_hash"], plan["note_id"], plan["base_hash"]),
                )
                c.execute("UPDATE graph_writes SET status='APPLIED' WHERE write_id=?", (write_id,))
                c.execute(
                    "UPDATE knowledge_reconciliation SET state='IN_SYNC',expected_hash=?,observed_hash=? "
                    "WHERE note_id=?",
                    (plan["result_hash"], plan["result_hash"], plan["note_id"]),
                )
                self.graph.repository.audit(c, "WRITE_APPLIED", {"write_id": write_id, "note_id": plan["note_id"]})
        except (ValueError, OSError, LookupError):
            with self.database.transaction(immediate=True) as c:
                c.execute("UPDATE graph_writes SET status='CONFLICT' WHERE write_id=?", (write_id,))
                c.execute(
                    "UPDATE graph_relations SET status='STALE',revision=revision+1 "
                    "WHERE (source_id=? OR target_id=?) AND status IN ('APPROVED','PENDING')",
                    (plan["note_id"], plan["note_id"]),
                )
            raise

    def recover(self) -> None:
        with closing(self.database.connect(readonly=True)) as c:
            rows = c.execute("SELECT write_id,plan_json FROM graph_writes WHERE status='APPLYING'").fetchall()
        for row in rows:
            try:
                self._apply(row["write_id"], json.loads(row["plan_json"]))
            except (ValueError, OSError, LookupError, ObsidianBridgeUnavailable):
                continue

    def reversion_preview(self, write_id: str) -> dict:
        with closing(self.database.connect(readonly=True)) as c:
            row = c.execute("SELECT * FROM graph_writes WHERE write_id=? AND status='APPLIED'", (write_id,)).fetchone()
        if not row:
            raise LookupError("Escritura aplicada inexistente")
        doc = self.graph.document(row["note_id"])
        if doc["content_hash"] != row["result_hash"]:
            raise KnowledgeConflict("La nota cambió; no se puede restaurar aquella copia completa")
        return self._with_diff(
            {
                "note_id": row["note_id"],
                "path": doc["path"],
                "base_hash": row["result_hash"],
                "result_hash": row["base_hash"],
                "before": row["after_text"],
                "after": row["before_text"],
                "guards": [self._guard(doc)],
                "relations": [],
                "reverts": write_id,
            }
        )

    def history(self, note_id: int) -> list[dict]:
        with closing(self.database.connect(readonly=True)) as c:
            return [
                dict(r)
                for r in c.execute(
                    "SELECT write_id,status,actor,base_hash,result_hash,created_at "
                    "FROM graph_writes WHERE note_id=? ORDER BY created_at DESC",
                    (note_id,),
                )
            ]
