from __future__ import annotations

import asyncio
import queue
import threading
import time
from collections.abc import Awaitable, Callable

from knowledge_orchestrator.config import BrokerSettings
from knowledge_orchestrator.domain.broker_contracts import (
    MINIMUM_CONTRACT_VERSION,
    contract_at_least,
)
from knowledge_orchestrator.domain.models import ApplicationEvent
from knowledge_orchestrator.integrations.broker_client import BrokerClientError
from knowledge_orchestrator.services.api_ingestion import ApiIngestionService
from knowledge_orchestrator.services.broker_dispatch import BrokerDispatcher, BrokerPoller
from knowledge_orchestrator.services.knowledge_query import KnowledgeQueryProcessor
from knowledge_orchestrator.services.model_discovery import ModelDiscoveryService
from knowledge_orchestrator.services.note_index import NoteIndexProcessor
from knowledge_orchestrator.services.publication import PublicationService
from knowledge_orchestrator.services.semantic_broker import SemanticBrokerProcessor
from knowledge_orchestrator.services.workflow_planner import WorkflowPlanner


class BrokerWorker:
    """Bucle de red asíncrono aislado de la UI y del worker de filesystem."""

    _MAX_CRASH_BACKOFF_SECONDS = 30.0
    _DISCOVERY_RETRY_SECONDS = 30.0

    def __init__(
        self,
        planner: WorkflowPlanner,
        dispatcher: BrokerDispatcher,
        poller: BrokerPoller,
        discovery: ModelDiscoveryService,
        events: queue.Queue[ApplicationEvent],
        settings: BrokerSettings,
        publisher: PublicationService | None = None,
        semantic_processor: SemanticBrokerProcessor | None = None,
        query_processor: KnowledgeQueryProcessor | None = None,
        api_ingestion: ApiIngestionService | None = None,
        index_processor: NoteIndexProcessor | None = None,
    ) -> None:
        self.planner = planner
        self.dispatcher = dispatcher
        self.poller = poller
        self.discovery = discovery
        self.events = events
        self.settings = settings
        self.publisher = publisher
        self.semantic_processor = semantic_processor
        self.query_processor = query_processor
        self.api_ingestion = api_ingestion
        self.index_processor = index_processor
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._broker_online: bool | None = None
        self._capabilities_lock = threading.Lock()
        self._capabilities: dict = {}
        self._settings_lock = threading.Lock()
        self._pending_settings: BrokerSettings | None = None
        self._settings_changed = threading.Event()
        self._dispatch_lock = threading.Lock()
        self._requested_task_ids: set[str] = set()
        self._dispatch_requested = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="broker-worker", daemon=True)
        self._thread.start()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def stop(self, timeout: float | None = None) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            wait_seconds = timeout if timeout is not None else self.settings.request_timeout_seconds + 2.0
            self._thread.join(wait_seconds)
            if self._thread.is_alive():
                raise TimeoutError("El worker del Broker no se detuvo a tiempo")

    def capabilities_snapshot(self) -> dict:
        with self._capabilities_lock:
            return dict(self._capabilities)

    def request_cancel(self, task_id: str) -> bool:
        """Cancela el documento entero al que pertenece la tarea."""

        return self.poller.repository.request_cancel(task_id)

    def request_cancel_capture(self, capture_id: str) -> bool:
        return self.poller.repository.cancel_capture(capture_id)

    def reconfigure(self, settings: BrokerSettings) -> None:
        """Solicita al hilo del worker que cambie la conexión en el siguiente ciclo."""

        with self._settings_lock:
            self.settings = settings
            self._pending_settings = settings
            self._settings_changed.set()

    def request_dispatch(self, task_ids: list[str]) -> None:
        """Prioriza el envío inmediato de las tareas seleccionadas en la UI."""

        with self._dispatch_lock:
            self._requested_task_ids.update(task_ids)
            if self._requested_task_ids:
                self._dispatch_requested.set()

    def _run(self) -> None:
        crash_backoff = 1.0
        while not self._stop.is_set():
            try:
                asyncio.run(self._run_async())
            except Exception as error:  # protección de la frontera del hilo
                self._emit("BROKER_WORKER_CRASH", str(error))
                if self._stop.is_set():
                    return
                self._stop.wait(crash_backoff)
                crash_backoff = min(crash_backoff * 2, self._MAX_CRASH_BACKOFF_SECONDS)
            else:
                return

    async def _run_async(self) -> None:
        next_poll = 0.0
        next_discovery = 0.0
        next_health = 0.0
        next_capabilities = 0.0
        consecutive_errors = 0
        while not self._stop.is_set():
            if await self._apply_pending_settings():
                next_poll = 0.0
                next_discovery = 0.0
                next_health = 0.0
                next_capabilities = 0.0
                consecutive_errors = 0
            now = time.monotonic()
            try:
                if self.api_ingestion is not None:
                    self.api_ingestion.deliver_pending()
                # La salud es la puerta de toda operación remota. En particular,
                # nunca reclamamos una tarea READY ni intentamos un POST mientras
                # el Broker siga desconectado.
                if now >= next_health:
                    await self._check_health()
                    next_health = now + self.settings.health_interval_seconds
                if self._broker_online is True and now >= next_capabilities:
                    await self._refresh_capabilities()
                    next_capabilities = now + self.settings.discovery_interval_seconds
                if getattr(self.planner, 'system1', None) is not None:
                    planned = await self._interruptible(self.planner.plan_unplanned_async())
                else:
                    planned = self.planner.plan_unplanned()
                if self._stop.is_set():
                    break
                accepted = 0
                if self._broker_online is True:
                    # El contrato se negocia antes de enviar. Así nunca sale un
                    # payload 2.7 hacia un Broker antiguo durante el arranque.
                    if now >= next_capabilities:
                        await self._refresh_capabilities()
                        next_capabilities = now + self.settings.discovery_interval_seconds
                    await self._cancel_requested_tasks()
                    requested_task_ids = self._take_dispatch_request()
                    accepted = await self.dispatcher.dispatch_once(requested_task_ids or None)
                if planned or accepted:
                    self._emit(
                        "BROKER_QUEUE_UPDATED",
                        f"Workflows planificados: {len(planned)}; tareas aceptadas: {accepted}",
                        {"planned": len(planned), "accepted": accepted},
                    )
                if self._broker_online is True and now >= next_poll:
                    updated = await self.poller.poll_once()
                    if updated:
                        self._emit("BROKER_TASKS_UPDATED", f"Tareas actualizadas: {updated}", {"updated": updated})
                    next_poll = now + self.settings.poll_interval_seconds
                # Cada etapa se aísla de las demás: un documento o un trabajo
                # que rompe la suya no puede dejar sin publicar, analizar ni
                # consultar a todos los demás en cada ciclo (auditoría H03/H04).
                if self.publisher is not None:
                    await self._stage("publicación", self._publish_ready)
                if self._broker_online is True and self.semantic_processor is not None:
                    await self._stage("análisis semántico", self._semantic_cycle)
                if self._broker_online is True and now >= next_discovery:
                    try:
                        count = await self.discovery.refresh()
                    except BrokerClientError as error:
                        # El catálogo es grande y, con el Broker ocupado generando,
                        # tardaba más que el límite. Antes esto se anunciaba como
                        # «Broker no disponible» (la barra lateral se quedaba en
                        # «con incidencia» con el Broker sano) y no se reintentaba
                        # hasta 5 minutos después: Ajustes solo ofrecía «Automático».
                        self._emit("BROKER_MODELS_UNAVAILABLE", f"No se pudo leer el catálogo de modelos: {error}")
                        next_discovery = now + min(self._DISCOVERY_RETRY_SECONDS,
                                                   self.settings.discovery_interval_seconds)
                    else:
                        self._emit("BROKER_MODELS_UPDATED", f"Modelos disponibles: {count}", {"count": count})
                        next_discovery = now + self.settings.discovery_interval_seconds
                if self._broker_online is True and self.query_processor is not None:
                    await self._stage("consultas", self._query_cycle)
                if self._broker_online is True and self.index_processor is not None:
                    await self._stage("índice de notas", self._index_cycle)
            except BrokerClientError as error:
                self._emit("BROKER_OFFLINE", str(error))
                # La salud solo se anuncia al cambiar: sin esto, tras un fallo
                # suelto la interfaz seguía en «con incidencia» aunque el
                # siguiente chequeo fuera bien. Se vuelve a confirmar.
                self._broker_online = None
                consecutive_errors += 1
            except Exception as error:
                self._emit("BROKER_CYCLE_ERROR", str(error))
                consecutive_errors += 1
            else:
                consecutive_errors = 0
            await self._sleep_until_next_cycle(consecutive_errors)

        client = self.dispatcher.client
        await client.close()

    async def _stage(self, name: str, action: Callable[[], Awaitable[None]]) -> None:
        try:
            await action()
        except BrokerClientError:
            raise
        except Exception as error:  # frontera de la etapa: se informa y se sigue
            self._emit("BROKER_CYCLE_ERROR", f"Fallo en {name}: {error}", {"stage": name})

    async def _publish_ready(self) -> None:
        assert self.publisher is not None
        published = self.publisher.publish_ready()
        if published:
            self._emit("NOTES_PUBLISHED", f"Notas publicadas: {published}", {"published": published})

    async def _semantic_cycle(self) -> None:
        assert self.semantic_processor is not None
        graph = getattr(self.semantic_processor.service, 'graph_handler', None)
        if graph is not None:
            await self._stage('grafo de conocimiento', self._graph_cycle)
        semantic_accepted = await self.semantic_processor.dispatch_once()
        semantic_updated = await self.semantic_processor.poll_once()
        if semantic_accepted or semantic_updated:
            self._emit(
                "SEMANTIC_JOBS_UPDATED",
                f"Jobs semánticos aceptados: {semantic_accepted}; actualizados: {semantic_updated}",
                {"accepted": semantic_accepted, "updated": semantic_updated},
            )

    async def _graph_cycle(self) -> None:
        assert self.semantic_processor is not None
        self.semantic_processor.service.graph_handler.incremental_tick()

    async def _query_cycle(self) -> None:
        assert self.query_processor is not None
        await self._interruptible(self.query_processor.dispatch_once())
        await self.query_processor.poll_once()

    async def _index_cycle(self) -> None:
        assert self.index_processor is not None
        await self.index_processor.cycle()

    async def _interruptible(self, action):
        """Los nuevos juicios pueden esperar 75 s; detener la app cancela esa espera."""
        task = asyncio.create_task(action)
        try:
            while not task.done():
                if self._stop.is_set():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    return []
                await asyncio.wait({task}, timeout=0.1)
            return await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def _apply_pending_settings(self) -> bool:
        with self._settings_lock:
            settings = self._pending_settings
            self._pending_settings = None
            self._settings_changed.clear()
        if settings is None:
            return False
        await self.dispatcher.client.reconfigure(settings)
        with self._capabilities_lock:
            self._capabilities = {}
        self._broker_online = None
        self._emit("BROKER_CONNECTION_UPDATED", f"Conexión activa: {settings.base_url}")
        return True

    def _take_dispatch_request(self) -> tuple[str, ...]:
        with self._dispatch_lock:
            task_ids = tuple(self._requested_task_ids)
            self._requested_task_ids.clear()
            self._dispatch_requested.clear()
        return task_ids

    async def _refresh_capabilities(self) -> None:
        try:
            capabilities = await self.dispatcher.client.capabilities()
        except BrokerClientError as error:
            # La especificación 2.7 exige degradación amable: no poder leer
            # capacidades nunca implica que la operación solicitada no exista.
            self._emit("BROKER_CAPABILITIES_UNAVAILABLE", str(error))
            return
        with self._capabilities_lock:
            self._capabilities = dict(capabilities)
        contract_version = capabilities.get("contract_version")
        # El contrato del Broker crece de forma ADITIVA: un 2.10 sirve todo lo
        # que servía un 2.9. Comparar por igualdad convertía cada versión nueva
        # en un aviso permanente que el operador aprende a ignorar, y entonces
        # el aviso deja de servir para lo que existe: avisar de un Broker
        # demasiado antiguo. Se compara contra un mínimo.
        if not contract_at_least(contract_version, MINIMUM_CONTRACT_VERSION):
            self._emit(
                "BROKER_CONTRACT_WARNING",
                f"Contrato Broker anunciado: {contract_version or 'desconocido'}; "
                f"mínimo requerido: {MINIMUM_CONTRACT_VERSION}",
                {
                    "contract_version": contract_version,
                    "minimum_contract_version": MINIMUM_CONTRACT_VERSION,
                },
            )
        self._emit(
            "BROKER_CAPABILITIES_UPDATED",
            f"Contrato Broker {capabilities.get('contract_version')}",
            capabilities,
        )

    async def _cancel_requested_tasks(self) -> None:
        # Las que se cancelaron con el envío en vuelo y no llegaron a aceptarse
        # no existen en el Broker: se cierran aquí. Es seguro porque este mismo
        # bucle es el que envía, y ahora no está enviando nada.
        self.poller.repository.settle_orphan_cancellations()
        for task in self.poller.repository.list_cancel_requested():
            if not task.broker_task_id:
                continue
            try:
                payload = await self.dispatcher.client.cancel_task(
                    task.broker_task_id,
                    cancel_url=task.cancel_url,
                )
            except BrokerClientError as error:
                self._emit(
                    "BROKER_CANCEL_PENDING",
                    f"No se pudo confirmar todavía la cancelación de {task.task_id}: {error}",
                    {"task_id": task.task_id},
                )
                continue
            self.poller.repository.apply_status(task.task_id, payload)
            self.planner.advance_workflow(task.workflow_id)
            self._emit(
                "BROKER_TASK_CANCELLED",
                f"Tarea cancelada: {task.task_id}",
                {"task_id": task.task_id},
            )

    async def _check_health(self) -> None:
        try:
            await self.dispatcher.client.health()
            authentication = await self.dispatcher.client.auth_check()
        except BrokerClientError as error:
            if self._broker_online is not False:
                self._emit("BROKER_OFFLINE", str(error))
            self._broker_online = False
        else:
            if self._broker_online is not True:
                credential = "credencial válida" if authentication["auth_required"] else "sin credencial requerida"
                self._emit("BROKER_ONLINE", f"Broker disponible · {credential}")
            self._broker_online = True

    async def _sleep_until_next_cycle(self, consecutive_errors: int = 0) -> None:
        interval = self.settings.dispatcher_interval_seconds
        if consecutive_errors:
            interval = min(interval * (2**consecutive_errors), self._MAX_CRASH_BACKOFF_SECONDS)
        deadline = time.monotonic() + interval
        while (
            not self._stop.is_set()
            and not self._settings_changed.is_set()
            and not (self._dispatch_requested.is_set() and self._broker_online is True)
            and time.monotonic() < deadline
        ):
            await asyncio.sleep(min(0.1, max(0.0, deadline - time.monotonic())))

    def _emit(self, event_type: str, message: str, details: dict | None = None) -> None:
        self.events.put(
            ApplicationEvent(
                event_type=event_type,
                capture_id=None,
                message=message,
                details=details or {},
            )
        )
