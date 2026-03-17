-- yzli/agents — Migration 001
CREATE TABLE IF NOT EXISTS agent_roles (
    id INTEGER PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    level TEXT DEFAULT 'executant',
    model TEXT DEFAULT 'anthropic/claude-sonnet-4-6',
    mission TEXT,
    system_prompt TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS agent_logs (
    id INTEGER PRIMARY KEY,
    agent TEXT NOT NULL,
    level TEXT DEFAULT 'info',
    message TEXT NOT NULL,
    context TEXT,
    logged_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS agent_messages (
    id INTEGER PRIMARY KEY,
    from_agent TEXT NOT NULL,
    to_agent TEXT NOT NULL,
    channel TEXT,
    subject TEXT,
    content TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    reply_to_id INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    read_at TEXT,
    replied_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_agent_logs_agent ON agent_logs(agent);
CREATE INDEX IF NOT EXISTS idx_agent_logs_level ON agent_logs(level);
CREATE INDEX IF NOT EXISTS idx_agent_messages_to ON agent_messages(to_agent);
