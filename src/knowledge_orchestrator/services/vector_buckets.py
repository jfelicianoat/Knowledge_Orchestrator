"""Deterministic bounded candidate lookup over existing vectors (not a second embedding store)."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence


def vector_bucket(vector: Sequence[float]) -> int:
    if not vector:
        raise ValueError("Vector vacío")
    bucket = 0
    for plane in range(10):
        projection = 0.0
        for sample in range(16):
            value = hashlib.sha256(f"ko-graph-lsh-v1:{plane}:{sample}".encode()).digest()
            coordinate = int.from_bytes(value[:4], "little") % len(vector)
            projection += vector[coordinate] * (1 if value[4] & 1 else -1)
        if projection >= 0:
            bucket |= 1 << plane
    return bucket


def adjacent_buckets(bucket: int) -> tuple[int, ...]:
    return (bucket, *(bucket ^ (1 << bit) for bit in range(10)))
