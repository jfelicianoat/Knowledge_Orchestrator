"""Shared relation vocabulary, with no UI, network or third-party dependencies."""

RELATIONS = (
    "RELATED_TO",
    "EXTENDS",
    "COMPLEMENTS",
    "CONTRADICTS",
    "SUPPORTS",
    "PREREQUISITE",
    "APPLIES",
    "EXAMPLE_OF",
    "SIMILAR_TO",
    "POTENTIAL_DUPLICATE",
    "SUPERSEDES",
)
SYMMETRIC = {"RELATED_TO", "COMPLEMENTS", "CONTRADICTS", "SIMILAR_TO", "POTENTIAL_DUPLICATE"}
