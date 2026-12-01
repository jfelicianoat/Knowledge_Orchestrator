"""A late UI read must never authorize a relationship belonging to another selected note."""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from knowledge_orchestrator.ui.dashboard import GraphMixin


class Tree:
    def __init__(self, selected=(), rows=()):
        self.selected = list(selected)
        self.rows = dict.fromkeys(rows)

    def selection(self):
        return tuple(self.selected)

    def get_children(self):
        return tuple(self.rows)

    def delete(self, *items):
        for item in items:
            self.rows.pop(item, None)
        self.selected = [x for x in self.selected if x in self.rows]

    def insert(self, _parent, _position, *, iid, values):
        self.rows[iid] = values

    def exists(self, item):
        return item in self.rows

    def selection_add(self, item):
        self.selected.append(item)


class Harness:
    _graph_ids = GraphMixin._graph_ids
    _graph_paint = GraphMixin._graph_paint
    _graph_paint_note = GraphMixin._graph_paint_note
    _graph_selected = GraphMixin._graph_selected
    _graph_decide = GraphMixin._graph_decide
    _graph_relation_selected = GraphMixin._graph_relation_selected
    _graph_clear_detail = GraphMixin._graph_clear_detail

    def __init__(self):
        self.graph_notes = Tree(["1"], ["1", "2"])
        self.graph_relations = Tree(["r1"], ["r1"])
        self._graph_busy = False
        self._graph_selection_pending = False
        self.relation = {"relation_id": "r1", "source_id": 1, "target_id": 9, "type": "RELATED_TO",
                         "status": "PENDING", "revision": 1}
        self._graph_data = {"note_id": 1, "relations": [self.relation]}
        self.runtime = SimpleNamespace(knowledge_graph=SimpleNamespace(decide=Mock(), note=Mock()))
        self.graph_summary = Mock()
        self.status_var = Mock()
        self._graph_show = Mock()
        self._graph_task = Mock()
        self.after = Mock()
        self.after_idle = Mock()


class GraphReviewSelectionTests(unittest.TestCase):
    def setUp(self):
        self.ui = Harness()

    def test_changed_selection_cannot_approve_a_previous_notes_relation(self):
        self.ui.graph_notes.selected = ["2"]
        self.ui._graph_decide("APPROVED")
        self.ui._graph_task.assert_not_called()
        self.ui.runtime.knowledge_graph.decide.assert_not_called()

    def test_late_read_does_not_repaint_old_note_over_current_selection(self):
        self.ui.graph_notes.selected = ["2"]
        self.ui._graph_paint_note({"note_id": 1, "relations": [self.ui.relation], "analysis": {}, "concepts": []})
        self.assertEqual(self.ui._graph_data, {})
        self.assertEqual(self.ui.graph_relations.get_children(), ())
        self.assertTrue(self.ui._graph_selection_pending)

    def test_selection_during_an_operation_clears_old_review_and_queues_latest_read(self):
        self.ui._graph_busy = True
        self.ui.graph_notes.selected = ["2"]
        self.ui._graph_selected()
        self.assertEqual(self.ui._graph_data, {})
        self.assertEqual(self.ui.graph_relations.selection(), ())
        self.assertTrue(self.ui._graph_selection_pending)
        self.ui._graph_task.assert_not_called()

    def test_filtering_out_selected_note_clears_its_relationships(self):
        status = {"relations": {}, "jobs": {}, "indexed": 0, "pending": 1, "isolated": 1, "conflicts": 0}
        notes = [{"note_id": 2, "title": "Segunda", "indexed_at": None}]
        self.ui._graph_paint((status, notes))
        self.assertEqual(self.ui._graph_data, {})
        self.assertEqual(self.ui.graph_relations.get_children(), ())

    def test_missing_or_stale_relation_selection_does_not_raise_or_dispatch(self):
        self.ui.graph_relations.selected = ["removed"]
        self.ui._graph_decide("APPROVED")
        self.ui._graph_task.assert_not_called()

    def test_current_selection_dispatches_exact_relation_and_revision(self):
        self.ui._graph_decide("APPROVED")
        operation, callback = self.ui._graph_task.call_args.args
        operation()
        self.ui.runtime.knowledge_graph.decide.assert_called_once_with("r1", "APPROVED", expected_revision=1)
        self.assertTrue(callable(callback))

    def test_operation_completion_reloads_latest_selection_after_discarding_late_read(self):
        pending_work = []

        class ControlledThread:
            def __init__(self, *, target, **_kwargs):
                self.target = target

            def start(self):
                pending_work.append(self.target)

        old_data = {"note_id": 1, "relations": [self.ui.relation], "analysis": {}, "concepts": []}
        with patch("knowledge_orchestrator.ui.graph_panel.threading.Thread", ControlledThread):
            GraphMixin._graph_task(self.ui, lambda: old_data, self.ui._graph_paint_note)
            self.ui.graph_notes.selected = ["2"]
            self.ui._graph_selected()
            pending_work.pop()()
            finish = self.ui.after.call_args.args[1]
            finish()
        self.assertFalse(self.ui._graph_busy)
        self.ui.after_idle.assert_called_once_with(self.ui._graph_selected)
        self.ui.after_idle.call_args.args[0]()
        operation, _callback = self.ui._graph_task.call_args.args
        operation()
        self.ui.runtime.knowledge_graph.note.assert_called_once_with(2)

    def test_relationship_selection_without_its_note_clears_stale_detail(self):
        self.ui.graph_notes.selected = []
        self.ui._graph_relation_selected()
        self.assertEqual(self.ui._graph_data, {})
        self.assertEqual(self.ui.graph_relations.get_children(), ())
