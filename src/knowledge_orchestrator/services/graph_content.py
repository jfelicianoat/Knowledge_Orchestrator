"""Pure content/evidence contracts for the note graph. No inference or filesystem IO."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata

from knowledge_orchestrator.domain.graph_contracts import RELATIONS
from knowledge_orchestrator.domain.graph_contracts import SYMMETRIC as SYMMETRIC
from knowledge_orchestrator.services.prompting import TextChunker
from knowledge_orchestrator.services.semantic_maintenance.prompts import _body_start

START = "<!-- KO:RELATIONS:START -->"
END = "<!-- KO:RELATIONS:END -->"
ALGORITHM = "ko-note-graph/1"
ANALYSIS_CHARS = 12000


def analysis_spans(text: str) -> list[tuple[int, int]]:
    """Reuse KO's chunker, retaining offsets into the complete canonical text."""
    spans = []
    cursor = 0
    for part in TextChunker().split(text, max_tokens=ANALYSIS_CHARS // 4):
        start = text.index(part, cursor)
        spans.append((start, start + len(part)))
        cursor = start + len(part)
    return spans


def comparison_view(doc: dict, concepts: list[dict], shared: set[str]) -> tuple[str, list[dict]]:
    """Bound a comparison to literal, mapped excerpts; never send an entire long note."""
    text = doc["text"]
    if len(text) <= ANALYSIS_CHARS:
        return text, []
    intervals: list[tuple[int, int]] = []
    # Shared evidence takes precedence over an introductory section of a long note.
    ordered = sorted(concepts, key=lambda x: (x["concept_id"] not in shared, x["role"] != "primary"))
    for item in ordered:
        if item["role"] == "incidental":
            continue
        value = evidence(text, json.loads(item["evidence_json"]))
        start, end = max(0, value["start"] - 400), min(len(text), value["end"] + 400)
        proposed = sorted([*intervals, (start, end)])
        merged: list[tuple[int, int]] = []
        for a, b in proposed:
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
            else:
                merged.append((a, b))
        if sum(b - a for a, b in merged) + 2 * (len(merged) - 1) <= ANALYSIS_CHARS - 2002:
            intervals = merged
    summary_start = text.find(doc["summary"]) if doc["summary"] != text else 0
    intro = (max(0, summary_start), min(len(text), max(0, summary_start) + 2000))
    if not any(a <= intro[0] and b >= intro[1] for a, b in intervals):
        intervals.append(intro)
    selected, mapping = "", []
    for start, end in sorted(intervals):
        if selected:
            selected += "\n\n"
        offset = len(selected)
        selected += text[start:end]
        mapping.append({"start": start, "end": end, "offset": offset})
    return selected, mapping


def mapped_evidence(text: str, view: str, spans: list[dict], value: dict) -> dict:
    """Validate a quote locally before translating it to canonical document offsets."""
    checked = evidence(view, value)
    if not spans:
        return evidence(text, checked)
    for span in spans:
        if span["offset"] <= checked["start"] < checked["end"] <= span["offset"] + span["end"] - span["start"]:
            start = span["start"] + checked["start"] - span["offset"]
            return evidence(text, {"start": start, "end": start + len(checked["quote"]), "quote": checked["quote"]})
    raise ValueError("La cita cruza extractos discontinuos del documento")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def encoded(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def fold(text: str) -> str:
    return " ".join(
        re.findall(
            r"\w+", "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
        )
    )


def managed_span(document: str) -> tuple[int, int] | None:
    markers: list[tuple[str, int]] = []
    offset = 0
    fence: str | None = None
    for line in document.splitlines(keepends=True):
        match = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if match:
            token = match.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
        elif fence is None and line.rstrip("\r\n") in {START, END}:
            markers.append((line.rstrip("\r\n"), offset))
        offset += len(line)
    if not markers:
        return None
    if len(markers) != 2 or [item[0] for item in markers] != [START, END]:
        raise ValueError("Marcadores KO ambiguos; requiere revisión")
    return markers[0][1], markers[1][1] + len(END)


def without_managed(document: str) -> str:
    span = managed_span(document)
    return document[: span[0]] + document[span[1] :] if span else document


def semantic_content(document: str) -> tuple[str, str]:
    """Canonical analysis bytes: excludes properties, titles, history, generated links.

    Whitespace normalization prevents an appended managed block from causing a loop.
    Summary is sent first, full relevant body is kept as separate evidence text.
    """
    text = without_managed(document)
    text = text[_body_start(text) :].replace("\r\n", "\n")
    text = re.split(r"(?im)^#{1,6}\s+(?:Histórico|Historial(?: de revisiones)?|Revision history)\s*$", text)[0]
    text = re.sub(r"(?m)^#\s+[^\n]*\n?", "", text)
    text = re.sub(r"(?m)^\*\*(?:Canal|Duración|Publicado|Capturado|Fuente):\*\*[^\n]*\n?", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    summary = re.search(
        r"(?im)^#{2,6}\s+(?:Resumen(?: ejecutivo)?|Summary|Idea principal)\s*\n"
        r"([\s\S]*?)(?=^#{1,6}\s|\Z)",
        text,
    )
    return text, summary.group(1).strip() if summary else text


def evidence(text: str, value: dict) -> dict:
    if not isinstance(value, dict) or set(value) != {"start", "end", "quote"}:
        raise ValueError("Evidencia fuera del contrato")
    start, end, quote = value["start"], value["end"], value["quote"]
    if (
        type(start) is not int
        or type(end) is not int
        or not isinstance(quote, str)
        or not quote.strip()
        or not 0 <= start < end <= len(text)
        or text[start:end] != quote
    ):
        raise ValueError("La evidencia debe ser una cita literal del contenido semántico")
    return dict(value)


def broker_evidence(text: str, value: dict) -> tuple[dict, bool]:
    """Resolve a model's miscounted offsets only for a unique verbatim quote.

    Public ingestion still uses evidence() and remains strict. No fuzzy matching,
    paraphrase or normalization is allowed at this Broker response boundary.
    """
    try:
        return evidence(text, value), False
    except ValueError:
        if not isinstance(value, dict) or set(value) != {"start", "end", "quote"}:
            raise
        quote = value["quote"]
        if (
            type(value["start"]) is not int or type(value["end"]) is not int
            or not isinstance(quote, str) or not quote.strip()
        ):
            raise
        start = text.find(quote)
        if start < 0 or text.find(quote, start + 1) >= 0:
            raise
        return evidence(text, {"start": start, "end": start + len(quote), "quote": quote}), True


def object_schema(properties: dict) -> dict:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


TEXT = {"type": "string", "minLength": 1, "maxLength": 500}
EVIDENCE = object_schema(
    {
        "start": {"type": "integer", "minimum": 0},
        "end": {"type": "integer", "minimum": 1},
        "quote": {"type": "string", "minLength": 1, "maxLength": 2000},
    }
)
CONCEPT = object_schema(
    {
        "canonical": TEXT,
        "domain": TEXT,
        "aliases": {"type": "array", "maxItems": 10, "items": TEXT},
        "role": {"type": "string", "enum": ["primary", "secondary", "incidental"]},
        "kind": {"type": "string", "enum": ["concept", "entity", "technology", "method", "keyword"]},
        "evidence": EVIDENCE,
    }
)
EXTRACTION = object_schema(
    {
        "main_topic": TEXT,
        "secondary_topics": {"type": "array", "maxItems": 10, "items": TEXT},
        "subtopics": {"type": "array", "maxItems": 20, "items": TEXT},
        "concepts": {"type": "array", "maxItems": 50, "items": CONCEPT},
    }
)
COMPARISON = object_schema(
    {
        "type": {"type": "string", "enum": [*RELATIONS, "UNRELATED"]},
        "explanation": {"type": "string", "minLength": 1, "maxLength": 2000},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "source_evidence": EVIDENCE,
        "target_evidence": EVIDENCE,
    }
)
# Optional for compatibility with already queued v1 requests; newer prompts always explain orientation.
COMPARISON['properties']['direction'] = {'type': 'string', 'enum': ['forward', 'reverse']}

# Explicit contextual glossary. Same spelling in another domain is a separate identity.
GLOSSARY = {
    "trading": {
        "monte carlo": (
            "monte carlo", "simulacion monte carlo", "simulaciones monte carlo",
            "simulación de monte carlo", "simulaciones de monte carlo", "monte carlo simulation",
        ),
        "backtesting": ("backtest", "prueba retrospectiva", "backtesting"),
        "walk forward optimization": ("wfo", "walk forward optimization"),
        "strategyquant x": ("sqx", "strategyquant x"),
        "sobreoptimizacion": ("overfitting", "sobreoptimización"),
    },
    "inteligencia artificial": {
        "modelo de lenguaje de gran tamano": ("llm", "large language model", "modelo de lenguaje de gran tamaño"),
        "retrieval augmented generation": (
            "rag",
            "retrieval augmented generation",
            "generación aumentada por recuperación",
        ),
        "aprendizaje automatico": ("machine learning", "aprendizaje automático"),
        "embeddings": ("embeddings", "representaciones vectoriales", "búsqueda por significado"),
    },
}


def normalize(canonical: str, domain: str) -> tuple[str, str]:
    domain, canonical = fold(domain), fold(canonical)
    for name, aliases in GLOSSARY.get(domain, {}).items():
        if canonical in {fold(name), *(fold(a) for a in aliases)}:
            return name, domain
    return canonical, domain
