from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from knowledge_orchestrator.api.server import ApiServerController
from knowledge_orchestrator.config import BrokerSettings, PipelinePaths
from knowledge_orchestrator.integrations.broker_client import BrokerClient
from knowledge_orchestrator.integrations.obsidian_bridge import NoteEditor
from knowledge_orchestrator.repositories.automation_repository import AutomationRepository
from knowledge_orchestrator.repositories.automation_run_repository import AutomationRunRepository
from knowledge_orchestrator.repositories.automation_schedule_repository import AutomationScheduleRepository
from knowledge_orchestrator.repositories.capture_repository import CaptureRepository
from knowledge_orchestrator.repositories.database import Database
from knowledge_orchestrator.repositories.domain_repository import DomainRepository
from knowledge_orchestrator.repositories.knowledge_repository import KnowledgeRepository
from knowledge_orchestrator.repositories.publication_repository import PublicationRepository
from knowledge_orchestrator.repositories.query_repository import QueryRepository
from knowledge_orchestrator.repositories.reversion_repository import ReversionRepository
from knowledge_orchestrator.repositories.review_batch_repository import ReviewBatchRepository
from knowledge_orchestrator.repositories.semantic_repository import SemanticRepository
from knowledge_orchestrator.repositories.source_repository import SourceRepository
from knowledge_orchestrator.repositories.workflow_repository import WorkflowRepository
from knowledge_orchestrator.services.api_ingestion import ApiIngestionService
from knowledge_orchestrator.services.automation_execution import AutomationExecutionService
from knowledge_orchestrator.services.automation_governance import AutomationGovernanceService
from knowledge_orchestrator.services.automation_scheduler import AutomationScheduler
from knowledge_orchestrator.services.automation_simulation import AutomationSimulationService
from knowledge_orchestrator.services.broker_connection import load_broker_settings
from knowledge_orchestrator.services.broker_dispatch import BrokerDispatcher, BrokerPoller
from knowledge_orchestrator.services.classification import TopicClassifier
from knowledge_orchestrator.services.domain_enrichment import DomainEnrichmentService
from knowledge_orchestrator.services.graph_publication import GraphPublicationService
from knowledge_orchestrator.services.ingestion import IngestionService
from knowledge_orchestrator.services.knowledge import KnowledgeService
from knowledge_orchestrator.services.knowledge_access import KnowledgeAccess
from knowledge_orchestrator.services.knowledge_graph import KnowledgeGraphService
from knowledge_orchestrator.services.knowledge_query import KnowledgeQueryProcessor, KnowledgeQueryService
from knowledge_orchestrator.services.maintenance_reversion import MaintenanceReversionService
from knowledge_orchestrator.services.model_discovery import ModelDiscoveryService
from knowledge_orchestrator.services.note_index import NoteIndexProcessor, NoteIndexService
from knowledge_orchestrator.services.note_reconciliation import NoteReconciliationService
from knowledge_orchestrator.services.obsidian_connection import ObsidianConnection
from knowledge_orchestrator.services.operations import configure_logging
from knowledge_orchestrator.services.profile_service import ProfileService
from knowledge_orchestrator.services.publication import PublicationService
from knowledge_orchestrator.services.recovery import RecoveryReport, RecoveryService
from knowledge_orchestrator.services.review_batches import ReviewBatchService
from knowledge_orchestrator.services.semantic_broker import SemanticBrokerProcessor
from knowledge_orchestrator.services.semantic_maintenance import SemanticMaintenanceService
from knowledge_orchestrator.services.source_monitoring import SourceMonitoringService
from knowledge_orchestrator.services.system1 import System1Service
from knowledge_orchestrator.services.system1_settings import System1Settings, load_system1_settings
from knowledge_orchestrator.services.topic_service import TopicService
from knowledge_orchestrator.services.workflow_planner import WorkflowPlanner
from knowledge_orchestrator.ui.event_bridge import UiEventBridge
from knowledge_orchestrator.worker.automation_worker import AutomationWorker
from knowledge_orchestrator.worker.backup_worker import BackupWorker
from knowledge_orchestrator.worker.broker_worker import BrokerWorker
from knowledge_orchestrator.worker.event_log_worker import EventLogWorker
from knowledge_orchestrator.worker.inbox_watcher import InboxWatcher
from knowledge_orchestrator.worker.ingestion_worker import IngestionWorker
from knowledge_orchestrator.worker.review_worker import ReviewWorker
from knowledge_orchestrator.worker.source_worker import SourceWorker

logger = logging.getLogger(__name__)

@dataclass(slots=True)
class OrchestratorRuntime:
    """Agrupa los servicios vivos del Orchestrator y marca el orden de arranque.

    Ojo con cambiar esta coreografia sin revisar recuperacion:
    - Primero se recompone SQLite/filesystem.
    - Luego se reabren publicaciones y jobs semanticos pendientes.
    - Solo al final arrancan watcher y worker Broker, cuando el estado ya esta cuadrado.
    """

    paths: PipelinePaths
    database: Database
    repository: CaptureRepository
    domain_repository: DomainRepository
    workflow_repository: WorkflowRepository
    publication_repository: PublicationRepository
    semantic_repository: SemanticRepository
    profiles: ProfileService
    topics: TopicService
    domain_enrichment: DomainEnrichmentService
    ingestion: IngestionService
    recovery: RecoveryService
    bridge: UiEventBridge
    worker: IngestionWorker
    watcher: InboxWatcher
    workflow_planner: WorkflowPlanner
    broker_worker: BrokerWorker
    publication: PublicationService
    semantic_maintenance: SemanticMaintenanceService
    semantic_broker: SemanticBrokerProcessor
    knowledge: KnowledgeService
    knowledge_access: KnowledgeAccess
    knowledge_queries: KnowledgeQueryService
    note_index: NoteIndexService
    api_ingestion: ApiIngestionService
    sources: SourceMonitoringService
    source_worker: SourceWorker
    review_batches: ReviewBatchService
    review_worker: ReviewWorker
    automation_policies: AutomationRepository
    automation_simulation: AutomationSimulationService
    automation_execution: AutomationExecutionService
    automation_scheduler: AutomationScheduler
    automation_worker: AutomationWorker
    automation_governance: AutomationGovernanceService
    maintenance_reversion: MaintenanceReversionService
    obsidian_connection: ObsidianConnection
    api_server: ApiServerController = field(init=False)
    note_reconciliation: NoteReconciliationService = field(init=False)
    event_log: EventLogWorker = field(init=False)
    backup_worker: BackupWorker | None = None
    knowledge_graph: KnowledgeGraphService = field(init=False)

    def __post_init__(self) -> None:
        self.knowledge_graph = KnowledgeGraphService(self.database, self.paths.obsidian_vault,
                                                   self.semantic_maintenance, self.note_index)
        self.knowledge_graph.writer = GraphPublicationService(self.knowledge_graph, self.semantic_maintenance)
        self.semantic_maintenance.graph_handler = self.knowledge_graph
        previous_published = self.publication.on_published

        def on_published(note) -> None:
            if previous_published is not None:
                previous_published(note)
            # Publication is already durable. A graph error never loses the note.
            try:
                self.knowledge_graph.on_published(note.note_id)
            except Exception as error:
                self.repository.record_event('GRAPH_DEFERRED', 'Indexación del grafo pendiente',
                                             details={'note_id': note.note_id, 'error': str(error)})

        self.publication.on_published = on_published
        self.api_server = ApiServerController(self)
        self.event_log = EventLogWorker(self.database)
        self.note_reconciliation = NoteReconciliationService(
            self.database, self.paths.obsidian_vault, self.semantic_maintenance,
        )

    def recover_once(self, *, ingest_inbox: bool = True, check_vault: bool = True) -> RecoveryReport:
        """Deja el sistema en un estado reanudable antes de meter trabajo nuevo.

        `check_vault=False` deja fuera el contraste de todas las notas con la bóveda:
        con 2746 notas en Google Drive tardaba ~25 min y retenía la bandeja y el
        Broker (21-nov-2026). `start()` lo hace después, en segundo plano.
        """

        self.sources.deliver_ready()
        self.api_ingestion.deliver_pending()
        self.knowledge_queries.repository.recover()
        report = self.recovery.recover(ingest_inbox=ingest_inbox)
        self.topics.ensure_all_folders()
        self.domain_enrichment.enrich_unassigned_pending()
        self.workflow_repository.recover_interrupted_submissions()
        self.workflow_repository.upgrade_legacy_ready_requests()
        self.publication.recover()
        self.semantic_maintenance.recover()
        self.knowledge_graph.writer.recover()
        self.maintenance_reversion.recover()
        self.review_batches.repository.recover()
        self.automation_execution.repository.recover()
        if check_vault:
            self.knowledge.reconcile()
        # Cada nota y cada documento se recuperan por separado (auditoría H03):
        # una nota movida o ilegible se anota y exige atención, pero el
        # escritorio y los workers arrancan igual para todo lo demás.
        for note in self.publication_repository.list_notes_by_status("PUBLISHED"):
            try:
                self.semantic_maintenance.schedule_extraction(note.note_id)
            except (ValueError, OSError) as error:
                self.publication_repository.record_note_incident(note, "NOTE_ANALYSIS_BLOCKED", error)
        if self.workflow_planner.system1 is None or not self.workflow_planner.system1.settings.transcript_enabled:
            self.workflow_planner.plan_unplanned()
        for workflow_id in self.workflow_repository.list_resumable_workflow_ids():
            try:
                self.workflow_planner.advance_workflow(workflow_id)
            except (ValueError, RuntimeError, OSError) as error:
                self.workflow_repository.record_workflow_event(
                    workflow_id, "WORKFLOW_RECOVERY_FAILED", f"{type(error).__name__}: {error}",
                )
        return report

    def start(self) -> RecoveryReport:
        # La bandeja la vacía el vigilante (rescan inmediato): ingerirla aquí retenía la
        # ventana ~2 s por fichero e ignoraba «Congelar ingesta» (27-nov-2026).
        report = self.recover_once(ingest_inbox=False, check_vault=False)
        threading.Thread(target=self._check_vault, name="vault-check", daemon=True).start()
        self.event_log.start()
        self.watcher.start()
        self.broker_worker.start()
        self.source_worker.start()
        self.review_worker.start()
        self.automation_worker.start()
        if self.backup_worker is not None:
            self.backup_worker.start()
        return report

    def _check_vault(self) -> None:
        try:
            self.knowledge.reconcile()
        except Exception:
            logger.exception("Falló la comprobación de la bóveda en segundo plano")

    def stop(self) -> None:
        if self.backup_worker is not None:
            self.backup_worker.stop()
        self.api_server.stop()
        self.automation_worker.stop()
        self.review_worker.stop()
        self.source_worker.stop()
        self.broker_worker.stop()
        self.watcher.stop()
        self.event_log.stop()

    def run_forever(self) -> None:
        report = self.start()
        print(f"Recuperación inicial: {report}")
        print(f"Vigilando inbox: {self.paths.inbox}. Pulsa Ctrl+C para detener.")
        try:
            while True:
                for event in self.bridge.drain():
                    print(f"[{event.event_type}] {event.message}")
                time.sleep(0.25)
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()


def build_runtime(
    paths: PipelinePaths | None = None,
    *,
    scan_interval_seconds: float = 5.0,
    broker_settings: BrokerSettings | None = None,
    enable_logging: bool = False,
    note_editor: NoteEditor | None = None,
    system1_settings: System1Settings | None = None,
    backup_dir: Path | None = None,
) -> OrchestratorRuntime:
    """Construye el grafo de dependencias sin arrancar hilos todavia."""

    pipeline_paths = paths or PipelinePaths.defaults()
    pipeline_paths.ensure_directories()
    settings = broker_settings or load_broker_settings(pipeline_paths)
    if enable_logging:
        configure_logging(pipeline_paths, known_secrets=(settings.admin_token,) if settings.admin_token else ())
    database = Database(pipeline_paths.database)
    database.initialize()
    repository = CaptureRepository(database)
    domain_repository = DomainRepository(database)
    workflow_repository = WorkflowRepository(database)
    publication_repository = PublicationRepository(database)
    semantic_repository = SemanticRepository(database)
    knowledge = KnowledgeService(KnowledgeRepository(database))
    knowledge_access = KnowledgeAccess(knowledge, pipeline_paths.obsidian_vault)
    broker_client = BrokerClient(settings)
    system1 = System1Service(broker_client, system1_settings or load_system1_settings(pipeline_paths.state))
    knowledge_queries = KnowledgeQueryService(knowledge_access, QueryRepository(database), system1)
    # Las capacidades del Broker (lotes de embeddings) las conoce el worker, que se crea después.
    note_index = NoteIndexService(database, knowledge_access, capabilities=dict)
    api_ingestion = ApiIngestionService(database, pipeline_paths)
    sources = SourceMonitoringService(SourceRepository(database), api_ingestion)
    profiles = ProfileService(domain_repository)
    topics = TopicService(pipeline_paths, domain_repository)
    domain_enrichment = DomainEnrichmentService(
        repository,
        domain_repository,
        topics,
        profiles,
        TopicClassifier(),
    )
    ingestion = IngestionService(
        pipeline_paths,
        repository,
        on_accepted=domain_enrichment.enrich_capture,
    )
    recovery = RecoveryService(pipeline_paths, repository, ingestion_service=ingestion)
    bridge = UiEventBridge()
    worker = IngestionWorker(ingestion, bridge.queue)
    watcher = InboxWatcher(
        pipeline_paths,
        worker,
        scan_interval_seconds=scan_interval_seconds,
    )
    workflow_planner = WorkflowPlanner(
        repository,
        domain_repository,
        workflow_repository,
        max_context_tokens=settings.max_context_tokens,
        system1=system1,
    )
    dispatcher = BrokerDispatcher(
        workflow_repository,
        broker_client,
        backoff_seconds=settings.submission_backoff_seconds,
        max_in_flight=settings.max_in_flight_tasks,
    )
    poller = BrokerPoller(workflow_repository, broker_client, workflow_planner)
    discovery = ModelDiscoveryService(workflow_repository, broker_client)
    obsidian_connection = ObsidianConnection(pipeline_paths)
    semantic_maintenance = SemanticMaintenanceService(
        semantic_repository, note_editor=note_editor if note_editor is not None else obsidian_connection,
    )
    review_batches = ReviewBatchService(ReviewBatchRepository(database), semantic_maintenance)
    automation_policies = AutomationRepository(database)
    automation_simulation = AutomationSimulationService(automation_policies, semantic_maintenance)
    automation_execution = AutomationExecutionService(AutomationRunRepository(database), semantic_maintenance)
    automation_scheduler = AutomationScheduler(AutomationScheduleRepository(database), automation_simulation,
                                                automation_execution)
    publication = PublicationService(
        pipeline_paths,
        repository,
        domain_repository,
        publication_repository,
        workflow_planner,
        on_published=lambda note: semantic_maintenance.schedule_extraction(note.note_id),
    )
    semantic_broker = SemanticBrokerProcessor(
        semantic_repository,
        semantic_maintenance,
        broker_client,
        backoff_seconds=settings.submission_backoff_seconds,
    )
    broker_worker = BrokerWorker(
        workflow_planner,
        dispatcher,
        poller,
        discovery,
        bridge.queue,
        settings,
        publication,
        semantic_processor=semantic_broker,
        query_processor=KnowledgeQueryProcessor(knowledge_queries, broker_client),
        api_ingestion=api_ingestion,
        index_processor=NoteIndexProcessor(note_index, broker_client),
    )
    note_index.capabilities = broker_worker.capabilities_snapshot
    return OrchestratorRuntime(
        paths=pipeline_paths,
        database=database,
        repository=repository,
        domain_repository=domain_repository,
        workflow_repository=workflow_repository,
        publication_repository=publication_repository,
        semantic_repository=semantic_repository,
        profiles=profiles,
        topics=topics,
        domain_enrichment=domain_enrichment,
        ingestion=ingestion,
        recovery=recovery,
        bridge=bridge,
        worker=worker,
        watcher=watcher,
        workflow_planner=workflow_planner,
        broker_worker=broker_worker,
        publication=publication,
        semantic_maintenance=semantic_maintenance,
        semantic_broker=semantic_broker,
        knowledge=knowledge,
        knowledge_access=knowledge_access,
        knowledge_queries=knowledge_queries,
        note_index=note_index,
        api_ingestion=api_ingestion,
        sources=sources,
        source_worker=SourceWorker(sources),
        review_batches=review_batches,
        review_worker=ReviewWorker(review_batches),
        automation_policies=automation_policies,
        automation_simulation=automation_simulation,
        automation_execution=automation_execution,
        automation_scheduler=automation_scheduler,
        automation_worker=AutomationWorker(automation_scheduler),
        automation_governance=AutomationGovernanceService(automation_simulation),
        maintenance_reversion=MaintenanceReversionService(ReversionRepository(database), semantic_maintenance),
        obsidian_connection=obsidian_connection,
        backup_worker=BackupWorker(database, pipeline_paths, backup_dir) if backup_dir else None,
    )
