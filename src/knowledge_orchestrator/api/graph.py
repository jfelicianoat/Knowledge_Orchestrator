"""Graph routes use the existing authentication, scopes and validation boundary."""

from __future__ import annotations

from knowledge_orchestrator.api.contracts import PAGINATION
from knowledge_orchestrator.services.graph_content import RELATIONS, object_schema

REINDEX = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "note_id": {"type": "integer", "minimum": 1},
        "topic_id": {"type": "string", "minLength": 1, "maxLength": 200},
        "force": {"type": "boolean"},
        "dry_run": {"type": "boolean"},
    },
}
DECISION = object_schema(
    {
        "status": {"type": "string", "enum": ["PENDING", "APPROVED", "REJECTED", "BLOCKED"]},
        "expected_revision": {"type": "integer", "minimum": 1},
    }
)
ROUTES = [
    ("GET", "/graph", "read", "Estado del grafo y trabajos", None, {}),
    (
        "GET",
        "/graph/notes",
        "read",
        "Notas del grafo",
        None,
        {
            "q": {"type": "string", "maxLength": 500, "default": ""},
            "isolated": {"type": "boolean"},
            "limit": PAGINATION["limit"],
        },
    ),
    ("GET", "/graph/notes/{document_id}", "read", "Conceptos, evidencias y vecindad directa", None, {}),
    (
        "GET",
        "/graph/relations",
        "read",
        "Relaciones tipadas con evidencias",
        None,
        {
            "note_id": {"type": "integer", "minimum": 1},
            "relation_type": {"type": "string", "enum": list(RELATIONS)},
            "status": {"type": "string", "enum": ["PENDING", "APPROVED", "REJECTED", "BLOCKED", "STALE"]},
            "limit": PAGINATION["limit"],
        },
    ),
    ("POST", "/graph/reindex", "governance", "Simular o programar indexación", REINDEX, {}),
    ("PATCH", "/graph/relations/{relation_id}", "review", "Decisión explícita sobre una relación", DECISION, {}),
]


def dispatch(runtime, method, route, ids, query, body, owner, key):
    graph = runtime.knowledge_graph
    if route == "/graph":
        return {**graph.status(), "recent_jobs": graph.repository.jobs()}
    if route == "/graph/notes":
        return {
            "items": graph.repository.notes(
                query.get("q", ""), isolated=query.get("isolated", False), limit=query.get("limit", 200)
            )
        }
    if route == "/graph/notes/{document_id}":
        return graph.note(ids["document_id"])
    if route == "/graph/relations":
        return {"items": graph.repository.relations(**query)}
    if route == "/graph/reindex":
        return graph.schedule(**body, request_key=owner + ":" + key)
    if route == "/graph/relations/{relation_id}":
        return graph.decide(ids["relation_id"], actor=owner, **body)
    raise LookupError("Ruta del grafo inexistente")
