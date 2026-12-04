BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 001

CREATE TABLE agents (
    id VARCHAR(64) NOT NULL,
    credential_hash VARCHAR(64) NOT NULL,
    environments JSON NOT NULL,
    actions JSON NOT NULL,
    resources JSON NOT NULL,
    active BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (credential_hash)
);

CREATE TABLE events (
    id SERIAL NOT NULL,
    correlation_id VARCHAR(36) NOT NULL,
    timestamp FLOAT NOT NULL,
    actor VARCHAR(64) NOT NULL,
    kind VARCHAR(40) NOT NULL,
    payload JSON NOT NULL,
    PRIMARY KEY (id)
);

CREATE TABLE policies (
    version SERIAL NOT NULL,
    rules JSON NOT NULL,
    created_by VARCHAR(64) NOT NULL,
    created_at FLOAT NOT NULL,
    PRIMARY KEY (version)
);

CREATE TABLE resources (
    id VARCHAR(180) NOT NULL,
    revision INTEGER NOT NULL,
    deleted BOOLEAN NOT NULL,
    value VARCHAR(200) NOT NULL,
    PRIMARY KEY (id)
);

CREATE TABLE state (
    id SERIAL NOT NULL,
    policy_version INTEGER NOT NULL,
    mode VARCHAR(20) NOT NULL,
    PRIMARY KEY (id)
);

CREATE TABLE users (
    username VARCHAR(64) NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(20) NOT NULL,
    PRIMARY KEY (username)
);

CREATE TABLE decisions (
    id VARCHAR(36) NOT NULL,
    agent_id VARCHAR(64) NOT NULL,
    fingerprint VARCHAR(64) NOT NULL,
    request JSON NOT NULL,
    outcome VARCHAR(32) NOT NULL,
    reason VARCHAR(128) NOT NULL,
    policy_version INTEGER NOT NULL,
    mode VARCHAR(20) NOT NULL,
    executed BOOLEAN NOT NULL,
    result JSON,
    created_at FLOAT NOT NULL,
    latency_ms FLOAT NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(agent_id) REFERENCES agents (id)
);

CREATE TABLE sessions (
    digest VARCHAR(64) NOT NULL,
    username VARCHAR(64) NOT NULL,
    expires_at FLOAT NOT NULL,
    PRIMARY KEY (digest),
    FOREIGN KEY(username) REFERENCES users (username)
);

CREATE TABLE approvals (
    id VARCHAR(36) NOT NULL,
    decision_id VARCHAR(36) NOT NULL,
    fingerprint VARCHAR(64) NOT NULL,
    policy_version INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL,
    expires_at FLOAT NOT NULL,
    reviewer VARCHAR(64),
    PRIMARY KEY (id),
    UNIQUE (decision_id),
    FOREIGN KEY(decision_id) REFERENCES decisions (id)
);

CREATE INDEX ix_events_correlation_id ON events (correlation_id);

CREATE FUNCTION reject_audit_mutation() RETURNS trigger AS $$ BEGIN RAISE EXCEPTION 'Audit events are append-only'; END; $$ LANGUAGE plpgsql;

CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON events FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_mutation();

INSERT INTO alembic_version (version_num) VALUES ('001') RETURNING alembic_version.version_num;

COMMIT;
