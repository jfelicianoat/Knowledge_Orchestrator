"""Exercise graph indexing through the configured real Broker on a fresh synthetic vault."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import time
import uuid
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from knowledge_orchestrator.config import PipelinePaths
from knowledge_orchestrator.runtime import build_runtime
from knowledge_orchestrator.services.broker_connection import load_broker_settings
from knowledge_orchestrator.services.file_stability import FileStabilityChecker
from knowledge_orchestrator.services.markdown_import import build_capture
from knowledge_orchestrator.services.model_selection import analysis_policy
from knowledge_orchestrator.services.path_settings import PipelinePathStore, load_pipeline_paths


def connection_settings(use_user_connection: bool):
    if not use_user_connection:
        return load_broker_settings(load_pipeline_paths())
    # Read the existing installation, retaining this process's isolated test data root.
    local = Path.home() / "AppData" / "Local"
    locations = PipelinePathStore(local / "Knowledge Orchestrator" / "config" / "paths.json").load()
    root = locations.get("data_root", local / "Knowledge Orchestrator" / "data")
    settings = load_broker_settings(PipelinePaths.under(root))
    registration = local / "AIOSCore" / "conexion" / "knowledge_orchestrator.json"
    try:
        data = json.loads(registration.read_text(encoding="utf-8"))
        url, token = data.get("core_url"), data.get("token")
        if isinstance(url, str) and isinstance(token, str) and url and token and not settings.core_url:
            settings = replace(settings, core_url=url, core_token=token)
    except (OSError, ValueError, AttributeError):
        pass
    return settings


async def run(args, report: dict) -> None:
    raw = args.dataset.read_bytes()
    dataset = json.loads(raw)
    notes = [n for n in dataset["notes"] if n["split"] == args.split][:args.notes]
    if len(notes) != args.notes:
        raise ValueError("No hay suficientes notas en la partición")
    run_id = "broker-graph-" + uuid.uuid4().hex
    root = (args.work_root / run_id).resolve()
    settings = connection_settings(args.use_user_connection)
    runtime = build_runtime(PipelinePaths.under(root), broker_settings=settings)
    client = runtime.semantic_broker.client
    report.update(
        run_id=run_id, synthetic_notes=True, production_vault_used=False, real_inference_requested=True,
        real_inference_completed=False, submitted_tasks=0,
        scope="Broker contract and queue integration; not semantic quality certification",
        auto_publication="NOT_CERTIFIED", labels_exposed_to_model=False,
        dataset_sha256=hashlib.sha256(raw).hexdigest(), split=args.split, state_root=str(root),
        connection_source="existing_user_profile" if args.use_user_connection else "process_configuration",
    )
    # Import existing finished notes. Other semantic maintenance is outside this isolated check.
    runtime.publication.on_published = lambda _note: None
    runtime.ingestion.stability_checker = FileStabilityChecker(interval_seconds=0)
    imported = []
    originals = root / "frozen-notes"
    originals.mkdir()
    for note in notes:
        original = originals / (note["id"] + ".md")
        original.write_text("# " + note["title"] + "\n\n" + note["body"], encoding="utf-8")
        capture_id, content = build_capture(original, own_notes=True)
        source = runtime.paths.inbox / (capture_id + ".md")
        source.write_text(content, encoding="utf-8")
        if not runtime.ingestion.ingest(source).accepted:
            raise ValueError("No se pudo importar una nota sintética")
        runtime.workflow_planner.plan_capture(capture_id)
        if runtime.publication.publish_ready() != 1:
            raise ValueError("La nota sintética no se publicó")
        published = next(n for n in runtime.publication_repository.list_notes_by_status("PUBLISHED")
                         if n.capture_id == capture_id)
        imported.append({"dataset_id": note["id"], "note_id": published.note_id})
    report["notes"] = imported
    started = time.monotonic()
    try:
        report["health"] = {k: v for k, v in (await client.health()).items()
                            if k in {"status", "contract_version"}}
        report["contract_version"] = (await client.capabilities()).get("contract_version")
        report["core_gate_configured"] = client.core is not None
        report["credential_configured"] = bool(settings.admin_token or settings.core_token)
        report["stage"] = "authentication"
        authentication = await client.auth_check()
        report["authentication"] = {k: authentication.get(k) for k in ("authenticated", "auth_required")}
        report["stage"] = "model_discovery"
        await runtime.broker_worker.discovery.refresh()
        profile_id = runtime.semantic_repository.note_context(imported[0]["note_id"])["profile_id"]
        policy = analysis_policy(runtime.database, profile_id=profile_id)
        report["requested_model"] = policy.model
        report["allowed_providers"] = list(policy.providers)
        runtime.note_index.refresh_fragments()
        runtime.knowledge_graph.schedule(dry_run=False)
        report["stage"] = "graph_jobs"
        previous = None
        while time.monotonic() - started < args.max_seconds:
            await runtime.semantic_broker.dispatch_once()
            await runtime.semantic_broker.poll_once()
            jobs = runtime.knowledge_graph.repository.jobs(limit=10000)
            statuses = {status: sum(j["status"] == status for j in jobs)
                        for status in sorted({j["status"] for j in jobs})}
            if statuses != previous:
                print(json.dumps({"elapsed_seconds": round(time.monotonic()-started), "jobs": statuses}), flush=True)
                previous = statuses
            if jobs and all(j["status"] in {"SUCCESS", "ERROR"} for j in jobs):
                report["status"] = "PASS" if all(j["status"] == "SUCCESS" for j in jobs) else "FAIL"
                break
            await asyncio.sleep(2)
        else:
            report["status"] = "TIMEOUT"
        report["jobs"] = runtime.knowledge_graph.repository.jobs(limit=10000)
        report["graph_status"] = runtime.knowledge_graph.status()
        report["relations"] = runtime.knowledge_graph.repository.relations()
        with closing(runtime.database.connect(readonly=True)) as c:
            report["models_used"] = [json.loads(row[0]) for row in c.execute("SELECT model_json FROM graph_notes")]
    finally:
        # Cancel only this run's unfinished tasks, keeping its durable state and receipts.
        with closing(runtime.database.connect(readonly=True)) as c:
            active = c.execute("SELECT broker_task_id FROM semantic_jobs WHERE broker_task_id IS NOT NULL "
                               "AND status IN ('QUEUED','PROCESSING')").fetchall()
            report["submitted_tasks"] = c.execute(
                "SELECT count(*) FROM semantic_jobs WHERE broker_task_id IS NOT NULL"
            ).fetchone()[0]
            report["real_inference_completed"] = bool(c.execute(
                "SELECT 1 FROM semantic_jobs WHERE result_json IS NOT NULL AND broker_task_id IS NOT NULL LIMIT 1"
            ).fetchone())
            report["validated_results"] = c.execute(
                "SELECT count(*) FROM semantic_jobs WHERE status='SUCCESS' AND broker_task_id IS NOT NULL"
            ).fetchone()[0]
            report["broker_task_ids"] = [r[0] for r in c.execute(
                "SELECT broker_task_id FROM semantic_jobs WHERE broker_task_id IS NOT NULL ORDER BY job_id"
            )]
        cancellations = []
        for row in active:
            try:
                await client.cancel_task(row[0])
                cancellations.append({"task_id": row[0], "status": "CANCEL_REQUESTED"})
            except Exception as error:
                cancellations.append({"task_id": row[0], "error_type": type(error).__name__})
        report["unfinished_tasks"] = cancellations
        report["elapsed_seconds"] = round(time.monotonic()-started, 3)
        await client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("docs/knowledge_graph/dataset.json"))
    parser.add_argument("--split", choices=("development", "holdout"), default="development")
    parser.add_argument("--notes", type=int, default=2)
    parser.add_argument("--max-seconds", type=int, default=240)
    parser.add_argument("--work-root", type=Path, default=Path(".local/graph-validation"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--use-user-connection", action="store_true",
                        help="Lee la conexión existente del perfil de Windows sin modificarla")
    args = parser.parse_args()
    if args.notes < 1 or not 30 <= args.max_seconds <= 1800:
        parser.error("--notes debe ser positivo y --max-seconds debe estar entre 30 y 1800")
    if args.output.resolve() == args.dataset.resolve():
        parser.error("El informe no puede sobrescribir el dataset")
    report = {"status": "NOT_RUN", "auto_publication": "NOT_CERTIFIED"}
    try:
        asyncio.run(run(args, report))
    except Exception as error:
        report.update(status="BLOCKED", error_type=type(error).__name__, error_code=getattr(error, "code", None),
                      http_status=getattr(error, "status_code", None))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "stage", "run_id", "requested_model", "error_type",
                                           "error_code", "http_status", "core_gate_configured", "credential_configured")
                      if k in report}), flush=True)
    raise SystemExit(0 if report["status"] == "PASS" else 2)


if __name__ == "__main__":
    main()
