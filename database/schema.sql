-- SMC BRAIN AI Production SQLite / SQL-Compatible Schema
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('admin', 'operator')),
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    ip_address TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS system_config (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_protection_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    is_halted INTEGER NOT NULL DEFAULT 0,
    halt_reason TEXT NOT NULL DEFAULT '',
    halted_at TEXT,
    broker_day_start TEXT NOT NULL,
    realized_pnl_today REAL NOT NULL DEFAULT 0.0,
    floating_pnl REAL NOT NULL DEFAULT 0.0,
    commission_today REAL NOT NULL DEFAULT 0.0,
    swap_today REAL NOT NULL DEFAULT 0.0,
    total_daily_loss REAL NOT NULL DEFAULT 0.0,
    consecutive_losses INTEGER NOT NULL DEFAULT 0,
    current_multiplier_step INTEGER NOT NULL DEFAULT 0,
    reset_required INTEGER NOT NULL DEFAULT 0,
    last_reset_at TEXT,
    last_reset_by TEXT
);

CREATE TABLE IF NOT EXISTS mt5_bridge_state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    connected INTEGER NOT NULL DEFAULT 0,
    account_login TEXT NOT NULL DEFAULT '',
    server_name TEXT NOT NULL DEFAULT '',
    broker_company TEXT NOT NULL DEFAULT '',
    account_currency TEXT NOT NULL DEFAULT 'USD',
    balance REAL NOT NULL DEFAULT 0.0,
    equity REAL NOT NULL DEFAULT 0.0,
    margin REAL NOT NULL DEFAULT 0.0,
    free_margin REAL NOT NULL DEFAULT 0.0,
    margin_level REAL NOT NULL DEFAULT 0.0,
    is_demo INTEGER NOT NULL DEFAULT 1,
    ea_version TEXT NOT NULL DEFAULT '',
    broker_time TEXT NOT NULL DEFAULT '',
    last_heartbeat_at TEXT
);

CREATE TABLE IF NOT EXISTS mt5_symbols (
    symbol TEXT PRIMARY KEY,
    digits INTEGER NOT NULL,
    point REAL NOT NULL,
    tick_size REAL NOT NULL,
    tick_value REAL NOT NULL,
    contract_size REAL NOT NULL,
    volume_min REAL NOT NULL,
    volume_max REAL NOT NULL,
    volume_step REAL NOT NULL,
    spread_points INTEGER NOT NULL DEFAULT 0,
    stops_level INTEGER NOT NULL DEFAULT 0,
    bid REAL NOT NULL DEFAULT 0.0,
    ask REAL NOT NULL DEFAULT 0.0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS smc_signals (
    signal_id TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    htf_timeframe TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('BUY', 'SELL')),
    status TEXT NOT NULL CHECK (
        status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED', 'EXECUTED', 'FAILED', 'CANCELLED')
    ),
    entry_price REAL NOT NULL,
    stop_loss REAL NOT NULL,
    take_profit REAL NOT NULL,
    sl_pips REAL NOT NULL,
    risk_reward REAL NOT NULL,
    score INTEGER NOT NULL CHECK (score >= 0 AND score <= 100),
    reason_summary TEXT NOT NULL,
    concepts_json TEXT NOT NULL,
    mtf_alignment_json TEXT NOT NULL,
    is_test_mode INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    approved_by TEXT,
    approved_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_signals_status ON smc_signals(status, created_at);

CREATE TABLE IF NOT EXISTS trade_orders (
    order_id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    signal_id TEXT,
    symbol TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('BUY', 'SELL')),
    requested_lot REAL NOT NULL,
    requested_price REAL NOT NULL,
    sl REAL NOT NULL,
    tp REAL NOT NULL,
    risk_usd REAL NOT NULL,
    multiplier_step INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (
        status IN ('QUEUED', 'SENT_TO_MT5', 'FILLED', 'PARTIAL', 'REJECTED', 'CANCELLED', 'FAILED')
    ),
    mt5_ticket INTEGER,
    mt5_deal_id INTEGER,
    executed_price REAL,
    slippage_points REAL,
    broker_retcode INTEGER,
    broker_message TEXT NOT NULL DEFAULT '',
    is_system_trade INTEGER NOT NULL DEFAULT 1,
    is_test_mode INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (signal_id) REFERENCES smc_signals(signal_id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_status ON trade_orders(status, created_at);

CREATE TABLE IF NOT EXISTS trades (
    trade_id TEXT PRIMARY KEY,
    mt5_ticket INTEGER UNIQUE,
    order_id TEXT,
    signal_id TEXT,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL DEFAULT 'M15',
    direction TEXT NOT NULL CHECK (direction IN ('BUY', 'SELL')),
    lot_size REAL NOT NULL,
    open_price REAL NOT NULL,
    close_price REAL,
    sl REAL NOT NULL,
    tp REAL NOT NULL,
    commission REAL NOT NULL DEFAULT 0.0,
    swap REAL NOT NULL DEFAULT 0.0,
    profit_usd REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL CHECK (status IN ('OPEN', 'CLOSED')),
    is_system_trade INTEGER NOT NULL DEFAULT 1,
    is_test_mode INTEGER NOT NULL DEFAULT 1,
    smc_pattern TEXT NOT NULL DEFAULT '',
    win_loss_reason TEXT NOT NULL DEFAULT '',
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    FOREIGN KEY (order_id) REFERENCES trade_orders(order_id) ON DELETE SET NULL,
    FOREIGN KEY (signal_id) REFERENCES smc_signals(signal_id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status, opened_at);

CREATE TABLE IF NOT EXISTS whatsapp_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    direction TEXT NOT NULL CHECK (direction IN ('INBOUND', 'OUTBOUND')),
    wa_message_id TEXT NOT NULL DEFAULT '',
    phone_number TEXT NOT NULL,
    command_or_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    signature_valid INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    action TEXT NOT NULL,
    resource TEXT NOT NULL,
    details_json TEXT NOT NULL,
    ip_address TEXT NOT NULL DEFAULT '',
    severity TEXT NOT NULL CHECK (severity IN ('INFO', 'WARNING', 'CRITICAL')),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);

CREATE TABLE IF NOT EXISTS learning_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    total_closed_trades INTEGER NOT NULL,
    win_rate REAL NOT NULL,
    profit_factor REAL NOT NULL,
    summary_json TEXT NOT NULL,
    recommendations_json TEXT NOT NULL,
    data_sufficient INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
