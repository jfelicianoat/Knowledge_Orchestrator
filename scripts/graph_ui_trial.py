"""Open a temporary KO graph screen with synthetic fixtures; no workers, Broker or real vault."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from knowledge_orchestrator.ui.dashboard import OrchestratorDashboard


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=300, help="Tiempo máximo de la ventana de ensayo")
    args = parser.parse_args()
    if not 30 <= args.seconds <= 900:
        parser.error("--seconds debe estar entre 30 y 900")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tests.test_knowledge_graph import GraphTests

    case = GraphTests("test_shared_context_retrieves_candidates_and_persists_explanation")
    case.setUp()
    try:
        a, b = case.analyzed_pair()
        case.relation(a, b)
        window = OrchestratorDashboard(case.runtime)
        window.title("KO - Ensayo aislado del grafo - datos sintéticos")
        window.geometry("1440x900")
        window.protocol("WM_DELETE_WINDOW", window.destroy)
        window.service_var.set("Ensayo aislado: workers desactivados")
        window.broker_var.set("Datos sintéticos; sin inferencias")
        window.status_var.set("Bóveda temporal. No se utilizan notas del usuario.")
        window._show_page("graph")
        window._refresh_graph()
        window.after(args.seconds * 1000, window.destroy)
        print("TRIAL_READY: temporary synthetic notes; no Broker or production vault", flush=True)
        window.mainloop()
    finally:
        case.tearDown()


if __name__ == "__main__":
    main()
