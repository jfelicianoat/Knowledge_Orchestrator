"""Sandbox-only runner for immediate mocked coroutines; NEVER real asyncio certification.

Normal development: python -m pytest tests/test_knowledge_graph.py tests/test_graph_adversarial.py.
This explicit fallback rejects any coroutine that suspends; it is not used by CI or production.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest


def immediate(coroutine):
    try:
        yielded = coroutine.send(None)
    except StopIteration as completed:
        return completed.value
    finally:
        coroutine.close()
    raise RuntimeError("Mock-only runner cannot execute a coroutine that suspends: " + repr(yielded))


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    asyncio.run = immediate
    print("MOCK-ONLY adaptation: no real event loop, sockets or network concurrency certified.", flush=True)
    raise SystemExit(
        pytest.main(
            sys.argv[1:]
            or [
                "tests/test_graph_adversarial.py::GraphAdversarialTests",
                "tests/test_knowledge_graph.py::GraphTests",
                "-q",
                "--disable-warnings",
            ]
        )
    )


if __name__ == "__main__":
    main()
