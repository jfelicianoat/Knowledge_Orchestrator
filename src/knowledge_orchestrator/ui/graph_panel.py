"""Existing Tk interface: review knowledge relationships without duplicating Obsidian's graph."""

from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
import webbrowser
from functools import partial
from tkinter import messagebox, simpledialog, ttk

from knowledge_orchestrator.ui.dashboard.servicios import ServiciosMixin


class GraphMixin(ServiciosMixin):
    def _build_graph(self) -> None:
        page = self._new_page("graph")
        page.columnconfigure(0, weight=1)
        page.rowconfigure(4, weight=1)
        self._page_heading(
            page,
            "Grafo de conocimiento",
            "Conceptos, evidencias y relaciones entre tus notas. Los cambios se revisan antes de aplicarlos.",
        )
        self.graph_summary = tk.StringVar(value="Selecciona Actualizar para consultar el índice.")
        ttk.Label(page, textvariable=self.graph_summary, wraplength=1000).grid(row=1, column=0, sticky="ew", padx=28)
        filters = ttk.Frame(page)
        filters.grid(row=2, column=0, sticky="ew", padx=28, pady=8)
        self.graph_search = tk.StringVar()
        ttk.Label(filters, text="Buscar nota:").pack(side="left")
        entry = ttk.Entry(filters, textvariable=self.graph_search, width=30)
        entry.pack(side="left", padx=5)
        entry.bind("<Return>", lambda _event: self._refresh_graph())
        self.graph_isolated = tk.BooleanVar(value=False)
        ttk.Checkbutton(filters, text="Solo aisladas", variable=self.graph_isolated, command=self._refresh_graph).pack(
            side="left"
        )
        ttk.Button(filters, text="Actualizar", command=self._refresh_graph).pack(side="left", padx=6)
        actions = ttk.Frame(page)
        actions.grid(row=3, column=0, sticky="ew", padx=28, pady=5)
        for index, (label, action) in enumerate(
            [
                ("Simular indexación", self._graph_scan),
                ("Indexar selección", self._graph_index),
                ("Indexar temática", self._graph_topic),
                ("Indexar toda la bóveda", self._graph_all),
                ("Pausar / reanudar", self._graph_pause),
                ("Cancelar pendientes", self._graph_cancel),
                ("Configurar", self._graph_config),
                ("Ver errores y trabajos", self._graph_jobs),
            ]
        ):
            ttk.Button(actions, text=label, command=action).grid(
                row=index // 4, column=index % 4, sticky="ew", padx=2, pady=2
            )
        split = ttk.Panedwindow(page, orient="horizontal")
        split.grid(row=4, column=0, sticky="nsew", padx=28, pady=10)
        left, right = ttk.Frame(split), ttk.Frame(split)
        split.add(left, weight=1)
        split.add(right, weight=2)
        self.graph_notes = ttk.Treeview(left, columns=("title", "indexed"), show="headings", selectmode="extended")
        self.graph_notes.heading("title", text="Nota publicada (ID)")
        self.graph_notes.heading("indexed", text="Indexada")
        self.graph_notes.column("title", width=250)
        self.graph_notes.column("indexed", width=65)
        self.graph_notes.pack(fill="both", expand=True)
        self.graph_notes.bind("<<TreeviewSelect>>", self._graph_selected)
        note_actions = ttk.Frame(left)
        note_actions.pack(fill="x", pady=5)
        for label, action in [
            ("Abrir en Obsidian", self._graph_open),
            ("Simular enlaces", self._graph_preview),
            ("Revertir último cambio", self._graph_revert),
            ("Relación manual", self._graph_manual),
        ]:
            ttk.Button(note_actions, text=label, command=action).pack(fill="x", pady=2)
        self.graph_relations = ttk.Treeview(right, columns=("target", "type", "status"), show="headings", height=7)
        for key, label in [("target", "Nota vinculada"), ("type", "Relación"), ("status", "Estado")]:
            self.graph_relations.heading(key, text=label)
            self.graph_relations.column(key, width=130)
        self.graph_relations.pack(fill="x")
        self.graph_relations.bind("<<TreeviewSelect>>", self._graph_relation_selected)
        decisions = ttk.Frame(right)
        decisions.pack(fill="x", pady=4)
        for label, status in [
            ("Aprobar", "APPROVED"),
            ("Rechazar", "REJECTED"),
            ("Bloquear", "BLOCKED"),
            ("Reabrir decisión", "PENDING"),
        ]:
            ttk.Button(decisions, text=label, command=partial(self._graph_decide, status)).pack(side="left", padx=2)
        self.graph_detail = tk.Text(right, wrap="word", height=14, bg=self.colors["surface"], fg=self.colors["text"])
        self.graph_detail.pack(fill="both", expand=True)
        self._graph_data: dict = {}
        self._graph_busy = False
        self._graph_selection_pending = False

    def _graph_task(self, operation, callback=None) -> None:
        if self._graph_busy:
            self.status_var.set("Hay una operación del grafo en curso; espera a que termine.")
            return
        self._graph_busy = True
        results: queue.Queue = queue.Queue()

        def work():
            try:
                results.put((True, operation()))
            except Exception as error:
                results.put((False, str(error)))

        def finish():
            try:
                ok, result = results.get_nowait()
            except queue.Empty:
                self.after(80, finish)
                return
            self._graph_busy = False
            try:
                if not ok:
                    messagebox.showerror("Grafo de conocimiento", result, parent=self)
                elif callback:
                    callback(result)
            finally:
                if self._graph_selection_pending and not self._graph_busy:
                    self._graph_selection_pending = False
                    self.after_idle(self._graph_selected)

        threading.Thread(target=work, name="ko-graph-action", daemon=True).start()
        self.after(80, finish)

    def _refresh_graph(self) -> None:
        if self._graph_busy:
            return
        query, isolated = self.graph_search.get(), self.graph_isolated.get()
        graph = self.runtime.knowledge_graph
        self._graph_task(lambda: (graph.status(), graph.repository.notes(query, isolated=isolated)), self._graph_paint)

    def _graph_paint(self, result) -> None:
        status, notes = result
        r, j = status["relations"], status["jobs"]
        self.graph_summary.set(
            f"Indexadas {status['indexed']} · Pendientes {status['pending']} · "
            f"Activas {r.get('APPROVED', 0)} · Por revisar {r.get('PENDING', 0)} · "
            f"Rechazadas {r.get('REJECTED', 0)} · Aisladas {status['isolated']} · "
            f"Conflictos {status['conflicts']} · Errores {j.get('ERROR', 0)} · "
            "Publicación automática sin certificar: desactivada"
        )
        selected = self.graph_notes.selection()
        self.graph_notes.delete(*self.graph_notes.get_children())
        for note in notes:
            self.graph_notes.insert(
                "",
                "end",
                iid=str(note["note_id"]),
                values=(f"{note['title']} ({note['note_id']})", "Sí" if note["indexed_at"] else "No"),
            )
        for item in selected:
            if self.graph_notes.exists(item):
                self.graph_notes.selection_add(item)
        if not self._graph_ids():
            self._graph_clear_detail()

    def _graph_ids(self) -> list[int]:
        return [int(item) for item in self.graph_notes.selection()]

    def _graph_clear_detail(self) -> None:
        self._graph_data = {}
        self.graph_relations.delete(*self.graph_relations.get_children())
        self._graph_show("Selecciona una nota para consultar sus conceptos y relaciones.")

    def _graph_selected(self, _event=None) -> None:
        ids = self._graph_ids()
        self._graph_clear_detail()
        self._graph_selection_pending = bool(ids) and self._graph_busy
        if ids and not self._graph_busy:
            self._graph_task(lambda: self.runtime.knowledge_graph.note(ids[0]), self._graph_paint_note)

    def _graph_paint_note(self, data: dict) -> None:
        ids = self._graph_ids()
        if not ids or data["note_id"] != ids[0]:
            self._graph_clear_detail()
            self._graph_selection_pending = bool(ids)
            return
        self._graph_data = data
        self.graph_relations.delete(*self.graph_relations.get_children())
        for relation in data["relations"]:
            target = relation["target_id"] if relation["source_id"] == data["note_id"] else relation["source_id"]
            self.graph_relations.insert(
                "", "end", iid=relation["relation_id"], values=(target, relation["type"], relation["status"])
            )
        self._graph_show(
            json.dumps({"analysis": data["analysis"], "concepts": data["concepts"]}, ensure_ascii=False, indent=2)
        )

    def _graph_show(self, text: str) -> None:
        self.graph_detail.configure(state="normal")
        self.graph_detail.delete("1.0", "end")
        self.graph_detail.insert("1.0", text)
        self.graph_detail.configure(state="disabled")

    def _graph_relation_selected(self, _event=None) -> None:
        ids = self._graph_ids()
        if not ids or self._graph_data.get("note_id") != ids[0]:
            self._graph_clear_detail()
            return
        selected = self.graph_relations.selection()
        if selected:
            relation = next((r for r in self._graph_data.get("relations", []) if r["relation_id"] == selected[0]), None)
            if relation:
                self._graph_show(json.dumps(relation, ensure_ascii=False, indent=2))

    def _graph_decide(self, status: str) -> None:
        ids = self._graph_ids()
        if not ids or self._graph_data.get("note_id") != ids[0]:
            self.status_var.set("Espera a que se carguen las relaciones de la nota seleccionada.")
            return
        selected = self.graph_relations.selection()
        if not selected:
            return
        relation = next((r for r in self._graph_data.get("relations", []) if r["relation_id"] == selected[0]), None)
        if relation is None or ids[0] not in (relation["source_id"], relation["target_id"]):
            return
        self._graph_task(
            lambda: self.runtime.knowledge_graph.decide(
                relation["relation_id"], status, expected_revision=relation["revision"]
            ),
            lambda _: self._graph_selected(),
        )

    def _graph_scan(self) -> None:
        self._graph_task(
            lambda: self.runtime.knowledge_graph.schedule(),
            lambda result: self._graph_show(json.dumps(result, ensure_ascii=False, indent=2)),
        )

    def _graph_index(self) -> None:
        ids = self._graph_ids()
        self._graph_task(
            lambda: [self.runtime.knowledge_graph.schedule(note_id=i, force=True, dry_run=False) for i in ids],
            lambda _: self._refresh_graph(),
        )

    def _graph_all(self) -> None:
        if messagebox.askyesno(
            "Indexar notas existentes", "¿Analizar todas las notas registradas? No modifica sus archivos.", parent=self
        ):
            self._graph_task(
                lambda: self.runtime.knowledge_graph.schedule(dry_run=False), lambda _: self._refresh_graph()
            )

    def _graph_topic(self) -> None:
        topic = simpledialog.askstring("Temática", "Identificador de temática (ver Organización):", parent=self)
        if topic:
            self._graph_task(
                lambda: self.runtime.knowledge_graph.schedule(topic_id=topic, force=True, dry_run=False),
                lambda _: self._refresh_graph(),
            )

    def _graph_pause(self) -> None:
        repo = self.runtime.knowledge_graph.repository
        self._graph_task(
            lambda: repo.configure(paused=not bool(repo.config()["paused"])), lambda _: self._refresh_graph()
        )

    def _graph_cancel(self) -> None:
        if messagebox.askyesno("Cancelar", "¿Descartar los resultados de trabajos pendientes del grafo?", parent=self):
            self._graph_task(self.runtime.knowledge_graph.repository.cancel, lambda _: self._refresh_graph())

    def _graph_config(self) -> None:
        enabled = messagebox.askyesno(
            "Automatización",
            "¿Activar análisis incremental de notas nuevas y reconciliadas?\n"
            "Los enlaces siguen requiriendo revisión y aplicación expresa.",
            parent=self,
        )
        self._graph_task(
            lambda: self.runtime.knowledge_graph.repository.configure(incremental=enabled),
            lambda _: self._refresh_graph(),
        )

    def _graph_jobs(self) -> None:
        self._graph_task(
            self.runtime.knowledge_graph.repository.jobs,
            lambda result: self._graph_show(json.dumps(result, ensure_ascii=False, indent=2)),
        )

    def _graph_open(self) -> None:
        ids = self._graph_ids()
        if ids:
            self._graph_task(lambda: self.runtime.knowledge_graph.obsidian_uri(ids[0]), webbrowser.open)

    def _graph_preview(self) -> None:
        ids = self._graph_ids()
        if ids:
            self._graph_task(
                lambda: [self.runtime.knowledge_graph.writer.preview(i) for i in ids], self._graph_preview_dialog
            )

    def _graph_preview_dialog(self, previews: list[dict]) -> None:
        window = tk.Toplevel(self)
        window.title("Vista previa de enlaces — aplicación autorizada")
        window.geometry("950x650")
        text = tk.Text(window, wrap="word")
        text.pack(fill="both", expand=True)
        text.insert("1.0", "\n\n".join(p["diff"] or "Sin cambios." for p in previews))
        text.configure(state="disabled")

        def apply():
            window.destroy()

            def batch():
                result = []
                for preview in previews:
                    try:
                        write_id = self.runtime.knowledge_graph.writer.apply(
                            preview, expected_plan_hash=preview["plan_hash"]
                        )
                        result.append({"note_id": preview["note_id"], "write_id": write_id})
                    except Exception as error:
                        result.append({"note_id": preview["note_id"], "error": str(error)})
                return result

            self._graph_task(batch, lambda result: self._graph_show(json.dumps(result, ensure_ascii=False, indent=2)))

        ttk.Button(window, text="Aplicar este lote y conservar copias para revertir", command=apply).pack(pady=8)

    def _graph_revert(self) -> None:
        ids = self._graph_ids()
        if not ids:
            return

        def preview():
            history = self.runtime.knowledge_graph.writer.history(ids[0])
            last = next(row for row in history if row["status"] == "APPLIED")
            return [self.runtime.knowledge_graph.writer.reversion_preview(last["write_id"])]

        self._graph_task(preview, self._graph_preview_dialog)

    def _graph_manual(self) -> None:
        ids = self._graph_ids()
        if not ids:
            return
        target = simpledialog.askinteger("Relación manual", "ID de la nota destino:", parent=self)
        if target is None:
            return
        kind = simpledialog.askstring(
            "Tipo",
            "RELATED_TO, EXTENDS, COMPLEMENTS, CONTRADICTS, SUPPORTS, PREREQUISITE, "
            "APPLIES, EXAMPLE_OF, SIMILAR_TO, POTENTIAL_DUPLICATE o SUPERSEDES:",
            parent=self,
        )
        a = simpledialog.askstring("Evidencia de origen", "Cita literal de la nota seleccionada:", parent=self)
        b = simpledialog.askstring("Evidencia de destino", "Cita literal de la otra nota:", parent=self)
        why = simpledialog.askstring("Explicación", "¿Qué conexión concreta existe?", parent=self)
        if kind and a and b and why:
            self._graph_task(
                lambda: self.runtime.knowledge_graph.manual_relation(ids[0], target, kind, a, b, why),
                lambda _: self._graph_selected(),
            )
