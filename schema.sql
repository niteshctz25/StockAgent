CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(100) NOT NULL UNIQUE,
    full_name VARCHAR(200),
    email VARCHAR(320),
    password_hash TEXT NOT NULL,
    risk_profile VARCHAR(20) NOT NULL DEFAULT 'MODERATE'
        CHECK (risk_profile IN ('CONSERVATIVE', 'MODERATE', 'AGGRESSIVE')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at TIMESTAMPTZ
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username_lower
    ON users (LOWER(username));

CREATE TABLE IF NOT EXISTS watchlists (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    symbol VARCHAR(40) NOT NULL,
    asset_name VARCHAR(300),
    asset_type VARCHAR(20) NOT NULL CHECK (asset_type IN ('STOCK', 'ETF', 'MUTUAL_FUND')),
    notes TEXT,
    target_buy_price NUMERIC(12,2),
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, symbol)
);

CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    source VARCHAR(30) NOT NULL,
    holdings JSONB NOT NULL DEFAULT '[]'::jsonb,
    invested_value NUMERIC(14,2) NOT NULL DEFAULT 0,
    current_value NUMERIC(14,2) NOT NULL DEFAULT 0,
    total_pnl NUMERIC(14,2) NOT NULL DEFAULT 0,
    pnl_pct NUMERIC(7,2) NOT NULL DEFAULT 0,
    captured_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS analysis_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    symbol VARCHAR(40) NOT NULL,
    asset_type VARCHAR(20) NOT NULL,
    current_price NUMERIC(12,2) NOT NULL,
    target_1m NUMERIC(12,2),
    target_2m NUMERIC(12,2),
    target_3m NUMERIC(12,2),
    target_6m NUMERIC(12,2),
    target_1y NUMERIC(12,2),
    recommendation VARCHAR(20) NOT NULL,
    confidence_score NUMERIC(5,2),
    rationale TEXT,
    context_snapshot_id UUID REFERENCES portfolio_snapshots(id) ON DELETE SET NULL,
    analyzed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE analysis_history
    ADD COLUMN IF NOT EXISTS target_1m NUMERIC(12,2),
    ADD COLUMN IF NOT EXISTS target_2m NUMERIC(12,2);

CREATE TABLE IF NOT EXISTS portfolio_imports (
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    asset_type VARCHAR(20) NOT NULL
        CHECK (asset_type IN ('STOCK', 'MUTUAL_FUND')),
    holdings JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_hash VARCHAR(64) NOT NULL
        CHECK (source_hash ~ '^[0-9a-f]{64}$'),
    source_as_of DATE,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    refreshed_at TIMESTAMPTZ,
    PRIMARY KEY (user_id, asset_type)
);

CREATE TABLE IF NOT EXISTS portfolio_ai_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    context_snapshot_id UUID REFERENCES portfolio_snapshots(id) ON DELETE SET NULL,
    run_type VARCHAR(10) NOT NULL CHECK (run_type IN ('MORNING', 'INTRADAY')),
    market_summary TEXT NOT NULL DEFAULT '',
    recommendations JSONB NOT NULL DEFAULT '[]'::jsonb,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS price_history (
    id BIGSERIAL PRIMARY KEY,
    symbol VARCHAR(40) NOT NULL,
    exchange VARCHAR(10) NOT NULL CHECK (exchange IN ('NSE', 'BSE', 'AMFI')),
    price_date DATE NOT NULL,
    open_price NUMERIC(12,2),
    high_price NUMERIC(12,2),
    low_price NUMERIC(12,2),
    close_price NUMERIC(12,2),
    volume NUMERIC(20,2),
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (symbol, exchange, price_date)
);

CREATE TABLE IF NOT EXISTS user_actions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    symbol VARCHAR(40) NOT NULL,
    asset_type VARCHAR(20) NOT NULL,
    action_type VARCHAR(10) NOT NULL CHECK (action_type IN ('BUY', 'HOLD', 'SELL', 'TRIM', 'WATCH')),
    quantity NUMERIC(12,4),
    execution_price NUMERIC(12,2),
    linked_analysis_id UUID REFERENCES analysis_history(id) ON DELETE SET NULL,
    user_note TEXT,
    acted_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS refresh_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(user_id) ON DELETE CASCADE,
    run_type VARCHAR(10) NOT NULL CHECK (run_type IN ('MORNING', 'MANUAL', 'INTRADAY')),
    status VARCHAR(10) NOT NULL CHECK (status IN ('RUNNING', 'SUCCESS', 'PARTIAL', 'FAILED')),
    records_updated INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS virtual_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    stock_symbol VARCHAR(40) NOT NULL,
    stock_name VARCHAR(300),
    exchange VARCHAR(10) NOT NULL DEFAULT 'NSE' CHECK (exchange IN ('NSE', 'BSE')),
    transaction_type VARCHAR(4) NOT NULL CHECK (transaction_type IN ('BUY', 'SELL')),
    transaction_date DATE NOT NULL,
    quantity NUMERIC(12,4) NOT NULL CHECK (quantity > 0),
    price NUMERIC(12,2) NOT NULL CHECK (price >= 0),
    brokerage NUMERIC(12,2) NOT NULL DEFAULT 0,
    other_charges NUMERIC(12,2) NOT NULL DEFAULT 0,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE virtual_transactions
    ADD COLUMN IF NOT EXISTS allocated_cost_basis NUMERIC(14,2),
    ADD COLUMN IF NOT EXISTS realized_pnl NUMERIC(14,2);

CREATE TABLE IF NOT EXISTS virtual_positions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    stock_symbol VARCHAR(40) NOT NULL,
    stock_name VARCHAR(300),
    exchange VARCHAR(10) NOT NULL DEFAULT 'NSE',
    remaining_quantity NUMERIC(12,4) NOT NULL DEFAULT 0,
    cost_basis NUMERIC(14,2) NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, stock_symbol, exchange)
);

CREATE INDEX IF NOT EXISTS idx_watchlists_user_added ON watchlists(user_id, added_at DESC);
CREATE INDEX IF NOT EXISTS idx_snapshots_user_captured ON portfolio_snapshots(user_id, captured_at DESC);
CREATE INDEX IF NOT EXISTS idx_analysis_user_symbol_date ON analysis_history(user_id, symbol, analyzed_at DESC);
CREATE INDEX IF NOT EXISTS idx_price_symbol_exchange_date ON price_history(symbol, exchange, price_date DESC);
CREATE INDEX IF NOT EXISTS idx_actions_user_acted ON user_actions(user_id, acted_at DESC);
CREATE INDEX IF NOT EXISTS idx_refresh_user_started ON refresh_runs(user_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_portfolio_imports_user_updated ON portfolio_imports(user_id, uploaded_at DESC);
CREATE INDEX IF NOT EXISTS idx_portfolio_ai_reports_user_generated ON portfolio_ai_reports(user_id, generated_at DESC);
CREATE INDEX IF NOT EXISTS idx_virtual_transactions_user_date ON virtual_transactions(user_id, transaction_date DESC);
CREATE INDEX IF NOT EXISTS idx_virtual_positions_user_symbol ON virtual_positions(user_id, stock_symbol);

ALTER TABLE users ALTER COLUMN created_at SET DEFAULT now();
ALTER TABLE watchlists ALTER COLUMN added_at SET DEFAULT now();
ALTER TABLE portfolio_snapshots ALTER COLUMN captured_at SET DEFAULT now();
ALTER TABLE analysis_history ALTER COLUMN analyzed_at SET DEFAULT now();
ALTER TABLE price_history ALTER COLUMN fetched_at SET DEFAULT now();
ALTER TABLE user_actions ALTER COLUMN acted_at SET DEFAULT now();
ALTER TABLE refresh_runs ALTER COLUMN started_at SET DEFAULT now();
ALTER TABLE virtual_transactions ALTER COLUMN created_at SET DEFAULT now();
ALTER TABLE virtual_positions ALTER COLUMN updated_at SET DEFAULT now();

CREATE TABLE IF NOT EXISTS app_migrations (
    migration_key VARCHAR(100) PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS role VARCHAR(20) NOT NULL DEFAULT 'USER';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_users_role'
          AND conrelid = 'users'::regclass
    ) THEN
        ALTER TABLE users
            ADD CONSTRAINT chk_users_role CHECK (role IN ('USER', 'ADMIN'));
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS user_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    token_hash CHAR(64) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    user_agent_hash CHAR(64)
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user_expires
    ON user_sessions(user_id, expires_at DESC);
CREATE INDEX IF NOT EXISTS idx_user_sessions_expires
    ON user_sessions(expires_at);

CREATE TABLE IF NOT EXISTS auth_attempts (
    id BIGSERIAL PRIMARY KEY,
    attempt_key VARCHAR(128) NOT NULL,
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    succeeded BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_auth_attempts_key_time
    ON auth_attempts(attempt_key, attempted_at DESC);
