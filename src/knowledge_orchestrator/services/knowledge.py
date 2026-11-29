"""Reconciliación de conocimiento: observa notas humanas sin sobrescribirlas."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from knowledge_orchestrator.repositories.knowledge_repository import KnowledgeRepository

#: Última observación de cada nota: (base, nota) -> (ruta, tamaño, mtime_ns, hash esperado, hash observado).
#: Con esto una lectura de la biblioteca no vuelve a leer y hashear todos los
#: ficheros de la bóveda cuando no ha cambiado nada (auditoría H18). Si cambian
#: el tamaño o la fecha, o el hash esperado, se vuelve a leer el fichero.
_OBSERVATIONS: dict[tuple[str, int], tuple[str, int, int, str, str | None]] = {}

#: Una sola comprobación completa a la vez: con la bóveda en Drive cada una tarda
#: minutos y dos en paralelo (arranque + pantalla) se estorbaban leyendo lo mismo.
#: La que espera encuentra luego todo en `_OBSERVATIONS` y termina enseguida.
_FULL_CHECK = threading.Lock()


@dataclass
class VaultCheckProgress:
    """Avance de la comprobación completa en curso, para enseñarlo en la ventana."""

    running: bool = False
    done: int = 0
    total: int = 0
    started: float = 0.0

    def remaining_seconds(self) -> float | None:
        if not self.running or self.done < 10:
            return None
        return (time.monotonic() - self.started) / self.done * (self.total - self.done)


VAULT_CHECK = VaultCheckProgress()


def vault_check_text(progress: VaultCheckProgress) -> str:
    """«Comprobando bóveda: 1079 de 2746 notas (39 %) · faltan ~14 min», o vacío si no hay ninguna."""

    if not progress.running or not progress.total:
        return ""
    text = (f"Comprobando bóveda: {progress.done} de {progress.total} notas "
            f"({progress.done * 100 // progress.total} %)")
    remaining = progress.remaining_seconds()
    if remaining is None:
        return text + " · calculando lo que falta…"
    minutes = round(remaining / 60)
    return text + (f" · faltan ~{minutes} min" if minutes >= 1 else " · falta menos de 1 min")


def _observe(database_path: str, note_id: int, vault_path: str, expected: str) -> str | None:
    """Hash actual del fichero, reutilizando la observación anterior si no cambió."""

    path = Path(vault_path)
    stat = path.stat()
    key = (database_path, note_id)
    cached = _OBSERVATIONS.get(key)
    if cached and cached[:4] == (vault_path, stat.st_size, stat.st_mtime_ns, expected):
        return cached[4]
    observed = hashlib.sha256(path.read_bytes()).hexdigest()
    _OBSERVATIONS[key] = (vault_path, stat.st_size, stat.st_mtime_ns, expected, observed)
    return observed


class KnowledgeService:
    def __init__(self, repository: KnowledgeRepository) -> None:
        self.repository = repository

    def reconcile(self, note_ids: list[int] | None = None) -> dict[int, str]:
        """Contrasta las notas publicadas con su fichero; `note_ids` limita a esas notas.

        Leer una sola nota contrastaba la bóveda entera: con 1258 notas en Google Drive
        una vista previa o un GET de documento tardaba de segundos a minutos (5-nov-2026).
        """
        if note_ids is not None and not note_ids:
            return {}
        if note_ids is not None:
            return self._reconcile(note_ids, None)
        with _FULL_CHECK:
            try:
                return self._reconcile(None, VAULT_CHECK)
            finally:
                VAULT_CHECK.running = False

    def _reconcile(self, note_ids: list[int] | None, progress: VaultCheckProgress | None) -> dict[int, str]:
        database = self.repository.database
        only = "" if note_ids is None else f" AND note_id IN ({','.join('?' * len(note_ids))})"
        with closing(database.connect(readonly=True)) as connection:
            notes = connection.execute(
                "SELECT note_id, vault_path, content_hash FROM notes WHERE status = 'PUBLISHED'" + only,
                tuple(note_ids or ()),
            ).fetchall()
        with closing(database.connect(readonly=True)) as connection:
            known = {row['note_id']: (row['state'], row['observed_hash'], row['expected_hash'])
                     for row in connection.execute(
                         'SELECT note_id, state, observed_hash, expected_hash FROM knowledge_reconciliation')}
        result = {}
        if progress is not None:
            progress.done, progress.total, progress.started, progress.running = 0, len(notes), time.monotonic(), True
        for note in notes:
            if progress is not None:
                progress.done += 1
            try:
                observed = _observe(str(database.path), note['note_id'], note['vault_path'], note['content_hash'])
                state = 'IN_SYNC' if observed == note['content_hash'] else 'CONFLICT'
            except OSError:
                observed, state = None, 'MISSING'
            result[note['note_id']] = state
            if known.get(note['note_id']) == (state, observed, note['content_hash']):
                continue  # nada cambió: no se abre una transacción de escritura por nota
            with database.transaction(immediate=True) as connection:
                # Una publicación concurrente invalida la observación; el próximo ciclo reintentará.
                current = connection.execute(
                    'SELECT content_hash FROM notes WHERE note_id = ?', (note['note_id'],),
                ).fetchone()
                if current is None or current[0] != note['content_hash']:
                    continue
                previous = connection.execute(
                    'SELECT state, observed_hash FROM knowledge_reconciliation WHERE note_id = ?', (note['note_id'],),
                ).fetchone()
                connection.execute(
                    'INSERT INTO knowledge_reconciliation(note_id, state, expected_hash, observed_hash) '
                    'VALUES (?, ?, ?, ?) ON CONFLICT(note_id) DO UPDATE SET state = excluded.state, '
                    'expected_hash = excluded.expected_hash, observed_hash = excluded.observed_hash, '
                    "checked_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')",
                    (note['note_id'], state, note['content_hash'], observed),
                )
                if previous is None or (previous['state'], previous['observed_hash']) != (state, observed):
                    connection.execute(
                        "INSERT INTO events(event_type, message, details_json) VALUES "
                        "('KNOWLEDGE_RECONCILED', 'Comprobación de coherencia documental', ?)",
                        (json.dumps({'note_id': note['note_id'], 'state': state}),),
                    )
        self.repository.reconcile_derived_claims()
        return result
