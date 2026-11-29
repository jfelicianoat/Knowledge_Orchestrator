"""Reproducible document diffs and exact reversion using an isolated editor double."""

from __future__ import annotations

import difflib
import json
import sys
from pathlib import Path

from knowledge_orchestrator.services.graph_content import digest


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tests.test_knowledge_graph import GraphTests
    destination = Path("docs/knowledge_graph/evidence")
    destination.mkdir(parents=True, exist_ok=True)
    case = GraphTests("test_safe_materialization_and_exact_reversion_with_crlf")
    case.setUp()
    try:
        a, b = case.analyzed_pair()
        case.approve(case.relation(a, b))
        before = a.vault_path.read_bytes().decode("utf-8")
        plan = case.graph.writer.preview(a.note_id)
        write_id = case.graph.writer.apply(plan, expected_plan_hash=plan["plan_hash"])
        after = a.vault_path.read_bytes().decode("utf-8")
        reverse = case.graph.writer.reversion_preview(write_id)
        case.graph.writer.apply(reverse, expected_plan_hash=reverse["plan_hash"])
        restored = a.vault_path.read_bytes().decode("utf-8")
        (destination / "document.diff").write_text(
            "".join(
                difflib.unified_diff(
                    before.splitlines(True), after.splitlines(True), fromfile="before.md", tofile="after.md"
                )
            ),
            encoding="utf-8",
        )
        result = {
            "synthetic_notes": True,
            "editor": "FakeNoteEditor, not real Obsidian",
            "before_sha256": digest(before),
            "after_sha256": digest(after),
            "restored_sha256": digest(restored),
            "exact_reversion": before == restored,
            "semantic_hash_unchanged": plan["guards"][0]["semantic_hash"]
            == case.graph.document(a.note_id)["semantic_hash"],
        }
        (destination / "document-verification.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2))
    finally:
        case.tearDown()


if __name__ == "__main__":
    main()
