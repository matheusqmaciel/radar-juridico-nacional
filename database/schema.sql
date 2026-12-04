-- Radar Juridico Brasil: Esquema SQLite v1.0.0
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS execution_runs (
    run_id TEXT PRIMARY KEY,
    run_type TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    day_of_week TEXT,
    sources_planned INTEGER DEFAULT 0,
    sources_attempted INTEGER DEFAULT 0,
    sources_succeeded INTEGER DEFAULT 0,
    sources_partial INTEGER DEFAULT 0,
    sources_failed INTEGER DEFAULT 0,
    new_opportunities INTEGER DEFAULT 0,
    updated_opportunities INTEGER DEFAULT 0,
    alerts_critical INTEGER DEFAULT 0,
    alerts_high INTEGER DEFAULT 0,
    alerts_ordinary INTEGER DEFAULT 0,
    recovery_window_start TEXT,
    recovery_window_end TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS sources_registry (
    source_id TEXT PRIMARY KEY,
    institution TEXT NOT NULL,
    uf TEXT,
    municipality TEXT,
    category TEXT NOT NULL,
    career_group TEXT,
    source_type TEXT NOT NULL,
    url TEXT NOT NULL,
    method TEXT NOT NULL,
    frequency TEXT NOT NULL,
    priority_tier TEXT NOT NULL,
    fallback_source_id TEXT,
    etag TEXT,
    last_modified TEXT,
    last_content_hash TEXT,
    last_attempt_at TEXT,
    last_success_at TEXT,
    next_run_at TEXT,
    status TEXT NOT NULL DEFAULT 'nao_implementada',
    consecutive_failures INTEGER DEFAULT 0,
    documents_count INTEGER DEFAULT 0,
    last_error TEXT,
    gaps TEXT
);

CREATE TABLE IF NOT EXISTS opportunities (
    opportunity_id TEXT PRIMARY KEY,
    stable_key TEXT UNIQUE NOT NULL,
    institution TEXT NOT NULL,
    role TEXT NOT NULL,
    specialty TEXT,
    uf TEXT,
    municipality TEXT,
    banca TEXT,
    edital_number TEXT,
    edital_year INTEGER,
    vacancies TEXT,
    reserve_list TEXT,
    salary_initial_brl REAL,
    salary_base_brl REAL,
    salary_notes TEXT,
    salary_group TEXT NOT NULL,
    requirements TEXT,
    workload TEXT,
    fee_brl REAL,
    registration_start TEXT,
    registration_end TEXT,
    exam_date TEXT,
    priority_level TEXT NOT NULL,
    eligibility_status TEXT NOT NULL,
    eligibility_reason TEXT NOT NULL,
    temporal_status TEXT NOT NULL,
    reliability_status TEXT NOT NULL,
    is_teaching INTEGER DEFAULT 0,
    is_bahia INTEGER DEFAULT 0,
    is_monitored INTEGER DEFAULT 0,
    is_excluded INTEGER DEFAULT 0,
    exclusion_reason TEXT,
    official_url TEXT,
    edital_url TEXT,
    published_at TEXT,
    first_seen_at TEXT NOT NULL,
    last_verified_at TEXT NOT NULL,
    last_changed_at TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    recommended_action TEXT,
    source_ids_json TEXT,
    raw_metadata_json TEXT
);

CREATE TABLE IF NOT EXISTS opportunity_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    opportunity_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    changed_fields_json TEXT,
    previous_snapshot_json TEXT,
    new_snapshot_json TEXT,
    document_hash TEXT,
    detected_at TEXT NOT NULL,
    FOREIGN KEY (opportunity_id) REFERENCES opportunities(opportunity_id)
);

CREATE TABLE IF NOT EXISTS monitored_contests (
    contest_id TEXT PRIMARY KEY,
    institution TEXT NOT NULL,
    unit TEXT,
    role TEXT NOT NULL,
    banca TEXT NOT NULL,
    edital_number TEXT,
    candidate_status TEXT NOT NULL,
    official_url TEXT,
    edital_url TEXT,
    registration_start TEXT,
    registration_end TEXT,
    exam_date TEXT,
    salary_initial_brl REAL,
    fee_brl REAL,
    last_event_summary TEXT,
    last_verified_at TEXT,
    auth_portal_note TEXT,
    active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS monitored_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    contest_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_date TEXT,
    title TEXT NOT NULL,
    details TEXT,
    source_url TEXT,
    detected_at TEXT NOT NULL,
    is_critical INTEGER DEFAULT 0,
    FOREIGN KEY (contest_id) REFERENCES monitored_contests(contest_id)
);

CREATE TABLE IF NOT EXISTS deadlines (
    deadline_id TEXT PRIMARY KEY,
    opportunity_id TEXT,
    contest_id TEXT,
    deadline_type TEXT NOT NULL,
    due_at TEXT NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'America/Bahia',
    description TEXT NOT NULL,
    reminded_d15 INTEGER DEFAULT 0,
    reminded_d7 INTEGER DEFAULT 0,
    reminded_d3 INTEGER DEFAULT 0,
    reminded_d1 INTEGER DEFAULT 0,
    reminded_d0 INTEGER DEFAULT 0,
    active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS source_failures (
    failure_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    http_status INTEGER,
    error_type TEXT NOT NULL,
    error_message TEXT NOT NULL,
    recovered INTEGER DEFAULT 0,
    recovered_at TEXT,
    recovery_run_id TEXT
);

CREATE TABLE IF NOT EXISTS exclusions (
    exclusion_id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    institution TEXT,
    career TEXT,
    edital_number TEXT,
    edital_year INTEGER,
    permanent INTEGER DEFAULT 0,
    reversible INTEGER DEFAULT 1,
    reason TEXT NOT NULL,
    needs_confirmation INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS bahia_territories (
    ibge_code TEXT PRIMARY KEY,
    municipality TEXT NOT NULL,
    region TEXT,
    official_portal_url TEXT,
    gazette_source TEXT,
    monitoring_mechanism TEXT NOT NULL,
    frequency TEXT NOT NULL,
    last_success_at TEXT,
    coverage_status TEXT NOT NULL,
    gaps TEXT
);

CREATE TABLE IF NOT EXISTS notification_log (
    notification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    channel TEXT NOT NULL,
    report_hash TEXT NOT NULL,
    sent_at TEXT NOT NULL,
    status TEXT NOT NULL,
    details TEXT
);

CREATE INDEX IF NOT EXISTS idx_opp_stable ON opportunities(stable_key);
CREATE INDEX IF NOT EXISTS idx_opp_priority ON opportunities(priority_level, temporal_status);
CREATE INDEX IF NOT EXISTS idx_opp_bahia ON opportunities(is_bahia);
CREATE INDEX IF NOT EXISTS idx_opp_teaching ON opportunities(is_teaching);
CREATE INDEX IF NOT EXISTS idx_deadlines_due ON deadlines(due_at, active);
CREATE INDEX IF NOT EXISTS idx_failures_recovered ON source_failures(recovered, source_id);
