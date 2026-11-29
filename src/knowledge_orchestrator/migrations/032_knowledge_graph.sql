-- Graph work reuses semantic_jobs, Broker submission and the existing editor.
CREATE TABLE graph_config (
    config_id INTEGER PRIMARY KEY CHECK(config_id = 1),
    incremental INTEGER NOT NULL DEFAULT 0 CHECK(incremental IN (0,1)),
    paused INTEGER NOT NULL DEFAULT 0 CHECK(paused IN (0,1)),
    candidate_limit INTEGER NOT NULL DEFAULT 20 CHECK(candidate_limit BETWEEN 1 AND 100),
    review_threshold REAL NOT NULL DEFAULT 0.55 CHECK(review_threshold BETWEEN 0 AND 1),
    auto_publish INTEGER NOT NULL DEFAULT 0 CHECK(auto_publish = 0)
);
INSERT INTO graph_config(config_id) VALUES(1);

CREATE TABLE graph_notes (
    note_id INTEGER PRIMARY KEY REFERENCES notes(note_id) ON DELETE CASCADE,
    semantic_hash TEXT NOT NULL,
    text TEXT NOT NULL,
    summary TEXT NOT NULL,
    analysis_json TEXT NOT NULL,
    model_json TEXT NOT NULL,
    algorithm TEXT NOT NULL,
    indexed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE graph_concepts (
    concept_id TEXT PRIMARY KEY,
    canonical TEXT NOT NULL,
    domain TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    UNIQUE(domain, canonical)
);
CREATE TABLE graph_aliases (
    domain TEXT NOT NULL,
    alias TEXT NOT NULL,
    concept_id TEXT NOT NULL REFERENCES graph_concepts(concept_id),
    provenance TEXT NOT NULL,
    PRIMARY KEY(domain, alias)
);
CREATE TABLE graph_note_concepts (
    note_id INTEGER NOT NULL REFERENCES graph_notes(note_id) ON DELETE CASCADE,
    concept_id TEXT NOT NULL REFERENCES graph_concepts(concept_id),
    role TEXT NOT NULL CHECK(role IN ('primary','secondary','incidental')),
    kind TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    PRIMARY KEY(note_id, concept_id)
);
CREATE INDEX idx_graph_concept_notes ON graph_note_concepts(concept_id, note_id);

CREATE TABLE graph_relations (
    relation_id TEXT PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES notes(note_id),
    target_id INTEGER NOT NULL REFERENCES notes(note_id),
    type TEXT NOT NULL CHECK(type IN ('RELATED_TO','EXTENDS','COMPLEMENTS','CONTRADICTS','SUPPORTS',
        'PREREQUISITE','APPLIES','EXAMPLE_OF','SIMILAR_TO','POTENTIAL_DUPLICATE','SUPERSEDES')),
    status TEXT NOT NULL CHECK(status IN ('PENDING','APPROVED','REJECTED','BLOCKED','STALE')),
    provenance TEXT NOT NULL CHECK(provenance IN ('automatic','manual')),
    human_decision TEXT CHECK(human_decision IN ('APPROVED','REJECTED','BLOCKED')),
    source_hash TEXT NOT NULL,
    target_hash TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    shared_json TEXT NOT NULL,
    explanation TEXT NOT NULL,
    relevance REAL NOT NULL CHECK(relevance BETWEEN 0 AND 1),
    confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1),
    signals_json TEXT NOT NULL,
    model_json TEXT NOT NULL,
    algorithm TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    checked_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    CHECK(source_id <> target_id),
    UNIQUE(source_id,target_id,type)
);
CREATE INDEX idx_graph_relation_target ON graph_relations(target_id,status);
CREATE INDEX idx_graph_relation_source ON graph_relations(source_id,status);
-- Lifecycle invalidation is transactional with KO's existing reconciliation.
CREATE TRIGGER graph_note_retired AFTER UPDATE OF status ON notes WHEN new.status<>'PUBLISHED' BEGIN
    UPDATE graph_relations SET status='STALE',revision=revision+1
    WHERE (source_id=new.note_id OR target_id=new.note_id) AND status IN ('PENDING','APPROVED');
END;
CREATE TRIGGER graph_note_conflict AFTER UPDATE OF state ON knowledge_reconciliation
WHEN new.state IN ('CONFLICT','MISSING') AND NOT EXISTS (
    SELECT 1 FROM graph_write_notes wn JOIN graph_writes w USING(write_id)
    WHERE wn.note_id=new.note_id AND w.status='APPLYING'
) BEGIN
    UPDATE graph_relations SET status='STALE',revision=revision+1
    WHERE (source_id=new.note_id OR target_id=new.note_id) AND status IN ('PENDING','APPROVED');
END;
CREATE TRIGGER graph_note_conflict_insert AFTER INSERT ON knowledge_reconciliation
WHEN new.state IN ('CONFLICT','MISSING') AND NOT EXISTS (
    SELECT 1 FROM graph_write_notes wn JOIN graph_writes w USING(write_id)
    WHERE wn.note_id=new.note_id AND w.status='APPLYING'
) BEGIN
    UPDATE graph_relations SET status='STALE',revision=revision+1
    WHERE (source_id=new.note_id OR target_id=new.note_id) AND status IN ('PENDING','APPROVED');
END;
CREATE TABLE graph_job_context (
    job_id TEXT PRIMARY KEY REFERENCES semantic_jobs(job_id) ON DELETE CASCADE,
    context_json TEXT NOT NULL
);

-- Previews are immutable authorized plans. Intents carry exact bytes for recovery/revert.
CREATE TABLE graph_writes (
    write_id TEXT PRIMARY KEY,
    note_id INTEGER NOT NULL REFERENCES notes(note_id),
    status TEXT NOT NULL CHECK(status IN ('PREVIEW','APPLYING','APPLIED','CONFLICT')),
    actor TEXT NOT NULL,
    base_hash TEXT NOT NULL,
    result_hash TEXT NOT NULL,
    before_text TEXT NOT NULL,
    after_text TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    plan_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE UNIQUE INDEX idx_graph_write_pending ON graph_writes(note_id) WHERE status = 'APPLYING';
CREATE TABLE graph_write_notes (
    write_id TEXT NOT NULL REFERENCES graph_writes(write_id) ON DELETE CASCADE,
    note_id INTEGER NOT NULL REFERENCES notes(note_id),
    PRIMARY KEY(write_id,note_id)
);
CREATE TABLE graph_requests (
    request_key TEXT PRIMARY KEY,
    payload_hash TEXT NOT NULL,
    response_json TEXT
);
CREATE TABLE graph_vector_buckets (
    fragment_id INTEGER NOT NULL,
    model_key TEXT NOT NULL,
    digest TEXT NOT NULL,
    dimensions INTEGER NOT NULL,
    bucket INTEGER NOT NULL,
    PRIMARY KEY(fragment_id,model_key),
    FOREIGN KEY(fragment_id,model_key) REFERENCES fragment_embeddings(fragment_id,model_key) ON DELETE CASCADE
);
CREATE INDEX idx_graph_vector_bucket ON graph_vector_buckets(model_key,digest,dimensions,bucket);
