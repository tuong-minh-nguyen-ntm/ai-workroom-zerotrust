-- PostgreSQL 16 + pgvector + Row Level Security (RLS) Template
-- Ready for future enterprise scale-out beyond single-node MacBook Pro M4 Pro (>50 users).

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Tenants & Users
CREATE TABLE IF NOT EXISTS tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    quota_tokens_daily BIGINT NOT NULL DEFAULT 2000000,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. Documents & Chunks (with pre-filtered RLS + pgvector + FTS)
CREATE TABLE IF NOT EXISTS document_chunks (
    chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id),
    department TEXT NOT NULL,
    access_level INT NOT NULL CHECK (access_level BETWEEN 1 AND 5),
    doc_name TEXT NOT NULL,
    chunk_index INT NOT NULL,
    content TEXT NOT NULL,
    tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
    embedding VECTOR(1024),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_chunks_tenant_lvl ON document_chunks (tenant_id, access_level);
CREATE INDEX IF NOT EXISTS idx_chunks_tsv ON document_chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS idx_chunks_vec ON document_chunks USING hnsw (embedding vector_cosine_ops);

-- 3. Business / CRM Read-Only Tables
CREATE TABLE IF NOT EXISTS customers (
    id BIGSERIAL PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES tenants(id),
    access_level INT NOT NULL DEFAULT 2,
    name TEXT NOT NULL,
    tier TEXT NOT NULL,
    region TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS invoices (
    id BIGSERIAL PRIMARY KEY,
    tenant_id UUID NOT NULL REFERENCES tenants(id),
    access_level INT NOT NULL DEFAULT 3,
    customer_id BIGINT NOT NULL REFERENCES customers(id),
    invoice_no TEXT NOT NULL,
    amount_vnd BIGINT NOT NULL,
    status TEXT NOT NULL,
    issued_date DATE NOT NULL
);

-- 4. Enable & Force Row Level Security (RLS)
ALTER TABLE document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_chunks FORCE ROW LEVEL SECURITY;
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE customers FORCE ROW LEVEL SECURITY;
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoices FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_rls_chunks ON document_chunks
    USING (
        tenant_id = current_setting('app.tenant_id', true)::uuid
        AND access_level <= COALESCE(current_setting('app.access_level', true)::int, 1)
    );

CREATE POLICY tenant_rls_customers ON customers
    USING (
        tenant_id = current_setting('app.tenant_id', true)::uuid
        AND access_level <= COALESCE(current_setting('app.access_level', true)::int, 1)
    );

CREATE POLICY tenant_rls_invoices ON invoices
    USING (
        tenant_id = current_setting('app.tenant_id', true)::uuid
        AND access_level <= COALESCE(current_setting('app.access_level', true)::int, 1)
    );

-- 5. Least-Privilege Read-Only Role for Data & CRM Agents
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agent_ro') THEN
        CREATE ROLE agent_ro NOINHERIT LOGIN PASSWORD 'CHANGE_ME_STRONG_SECRET';
    END IF;
END $$;

GRANT USAGE ON SCHEMA public TO agent_ro;
GRANT SELECT ON customers, invoices, document_chunks TO agent_ro;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA public FROM agent_ro;
