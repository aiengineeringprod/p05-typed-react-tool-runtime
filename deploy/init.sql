-- Schema of record for P05. The API also runs an idempotent create_all at start-up, so this file
-- and the ORM models in backend/app/store.py must stay equivalent.
CREATE TABLE IF NOT EXISTS tool_runs (
    id              VARCHAR(36) PRIMARY KEY,
    tenant_id       VARCHAR(80) NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    fingerprint     VARCHAR(64) NOT NULL,
    status          VARCHAR(24) NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT now(),
    record          JSONB NOT NULL,
    CONSTRAINT uq_run_idempotency UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_tool_runs_tenant_id ON tool_runs (tenant_id);
CREATE TABLE IF NOT EXISTS tool_audit_events (
    id              BIGSERIAL PRIMARY KEY,
    run_id          VARCHAR(36) NOT NULL,
    tenant_id       VARCHAR(80) NOT NULL,
    caller_id       VARCHAR(80) NOT NULL,
    sequence        INTEGER NOT NULL,
    action          VARCHAR(32) NOT NULL,
    resource        VARCHAR(80) NOT NULL,
    outcome         VARCHAR(64) NOT NULL,
    policy_version  VARCHAR(64) NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_tool_audit_events_run_id ON tool_audit_events (run_id);
CREATE INDEX IF NOT EXISTS ix_tool_audit_events_tenant_id ON tool_audit_events (tenant_id);
