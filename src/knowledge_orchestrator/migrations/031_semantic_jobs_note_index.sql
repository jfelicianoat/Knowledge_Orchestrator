-- El arranque busca el análisis de cada nota publicada (27-nov-2026).
-- Sin este índice SQLite recorría `semantic_jobs` entera por nota: con 2930 notas
-- y 5666 trabajos el arranque pasaba minutos ahí antes de enviar nada al Broker.
CREATE INDEX IF NOT EXISTS idx_semantic_jobs_note
    ON semantic_jobs(note_id, kind, created_at);
