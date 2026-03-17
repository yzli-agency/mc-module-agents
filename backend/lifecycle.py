"""
yzli/agents — Module Lifecycle Hooks
"""

import logging

logger = logging.getLogger("yzli.agents")


def on_activate(config: dict):
    """Called when the agents module is activated."""
    logger.info("Agents module activated")
    _ensure_tables()
    return True


def on_deactivate():
    """Called when the agents module is deactivated."""
    logger.info("Agents module deactivated")


def _ensure_tables():
    """Ensure required database tables exist."""
    from core.db import get_db
    
    db = get_db()
    db.execute_script("""
        -- Agent roles
        CREATE TABLE IF NOT EXISTS agent_roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            level TEXT DEFAULT 'executant',
            model TEXT DEFAULT 'anthropic/claude-sonnet-4-6',
            mission TEXT,
            system_prompt TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_roles_slug ON agent_roles(slug);
        
        -- Agent logs (high frequency)
        CREATE TABLE IF NOT EXISTS agent_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent TEXT NOT NULL,
            level TEXT DEFAULT 'info',
            message TEXT NOT NULL,
            context TEXT,
            logged_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_logs_agent ON agent_logs(agent);
        CREATE INDEX IF NOT EXISTS idx_logs_logged_at ON agent_logs(logged_at);
        
        -- Agent messages (bus)
        CREATE TABLE IF NOT EXISTS agent_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            from_agent TEXT NOT NULL,
            to_agent TEXT NOT NULL,
            channel TEXT,
            subject TEXT,
            content TEXT NOT NULL,
            reply_to_id INTEGER,
            status TEXT DEFAULT 'pending',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            read_at DATETIME,
            replied_at DATETIME
        );
        CREATE INDEX IF NOT EXISTS idx_messages_to ON agent_messages(to_agent);
        CREATE INDEX IF NOT EXISTS idx_messages_from ON agent_messages(from_agent);
    """)
    
    # Insert default roles if empty
    count = db.q("SELECT COUNT(*) as n FROM agent_roles", one=True)["n"]
    if count == 0:
        _seed_default_roles(db)
    
    logger.info("Agents tables initialized")


def _seed_default_roles(db):
    """Seed default agent roles."""
    roles = [
        ("pilote", "Nancy", "pilote", "opus", "Orchestration globale, coordination des agents, décisions stratégiques."),
        ("agent-client", "Agent Client", "agent", "sonnet", "Product Owner pour un client, connaissance métier, mémoire persistante."),
        ("architecte", "Architecte", "executant", "opus", "Définit l'architecture technique, évalue les stacks, conçoit les évolutions."),
        ("analyste", "Analyste", "executant", "sonnet", "Analyse fonctionnelle, rédaction de specs, user stories."),
        ("developpeur", "Développeur", "executant", "sonnet", "Implémentation, code, tests, intégration."),
        ("reviewer", "Reviewer", "executant", "sonnet", "Revue de code, assurance qualité, validation."),
        ("veilleur", "Veilleur", "executant", "sonnet", "Veille technologique, synthèse, alertes."),
        ("stratege", "Stratège", "executant", "opus", "Stratégie produit, roadmap, priorisation."),
        ("planificateur", "Planificateur", "executant", "sonnet", "Planning, allocation ressources, coordination."),
    ]
    
    for slug, name, level, model, mission in roles:
        db.run(
            "INSERT INTO agent_roles (slug,name,level,model,mission) VALUES (?,?,?,?,?)",
            (slug, name, level, model, mission)
        )
    
    logger.info(f"Seeded {len(roles)} default roles")
