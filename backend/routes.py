"""
yzli/agents — Routes FastAPI
Gestion des agents, rôles, logs, sessions.
"""

import json
import yaml
from pathlib import Path
from typing import Optional, List
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

router = APIRouter(tags=["agents"])


# ─── Database helpers ─────────────────────────────────────────────────────────

_db = None

def get_db():
    global _db
    if _db is None:
        from core.db import get_db as core_get_db
        _db = core_get_db()
    return _db


def q(sql: str, params: tuple = (), one: bool = False):
    return get_db().q(sql, params, one)


def run(sql: str, params: tuple = ()):
    return get_db().run(sql, params)


async def emit(event: str, data: dict, level: str = "info"):
    from core.bus import get_bus
    await get_bus().emit(event, data, level)


def get_clients_dir() -> Path:
    from core.config import get_config
    return get_config().clients_dir


# ─── Models ───────────────────────────────────────────────────────────────────

class RoleIn(BaseModel):
    slug: str
    name: str
    level: str = "executant"
    model: str = "anthropic/claude-sonnet-4-6"
    mission: Optional[str] = None
    system_prompt: Optional[str] = None


class AgentRunIn(BaseModel):
    agent_slug: str
    task: str
    model: Optional[str] = None
    client_slug: Optional[str] = None
    project_slug: Optional[str] = None


# ─── Agent Scanning ───────────────────────────────────────────────────────────

def scan_agents() -> list[dict]:
    """Scanne le filesystem pour les agents configurés."""
    agents = []
    clients_dir = get_clients_dir()
    
    for agent_yaml in sorted(clients_dir.rglob("agent.yaml")):
        if "_template" in str(agent_yaml):
            continue
        try:
            data = yaml.safe_load(agent_yaml.read_text())
        except Exception:
            continue
        
        parts = agent_yaml.parts
        if "projects" in parts:
            level = "project"
            proj_idx = list(parts).index("projects")
            project = parts[proj_idx + 1] if proj_idx + 1 < len(parts) else None
            client_idx = list(parts).index("clients")
            client = parts[client_idx + 1] if client_idx + 1 < len(parts) else None
        else:
            level = "client"
            client_idx = list(parts).index("clients")
            client = parts[client_idx + 1] if client_idx + 1 < len(parts) else None
            project = None
        
        agents.append({
            "slug": f"{client}-{project or 'po'}",
            "name": data.get("name", f"Agent {client}"),
            "role": data.get("role", ""),
            "model": data.get("model", "claude-sonnet"),
            "level": level,
            "client": client,
            "project": project,
        })
    
    return agents


# ─── Routes: Roles ────────────────────────────────────────────────────────────

@router.get("/roles")
def list_roles():
    """Liste tous les rôles d'agents."""
    return q("SELECT * FROM agent_roles ORDER BY CASE level WHEN 'pilote' THEN 0 WHEN 'agent' THEN 1 ELSE 2 END, name")


@router.get("/roles/{slug}")
def get_role(slug: str):
    """Détails d'un rôle avec ses cellules."""
    role = q("SELECT * FROM agent_roles WHERE slug=?", (slug,), one=True)
    if not role:
        raise HTTPException(404)
    
    role["cells"] = q(
        """SELECT c.*, cr.is_lead FROM cells c
           JOIN cell_roles cr ON c.slug = cr.cell_slug
           WHERE cr.role_slug = ?""",
        (slug,)
    )
    return role


@router.post("/roles", status_code=201)
async def create_role(r: RoleIn):
    """Créer un nouveau rôle."""
    existing = q("SELECT id FROM agent_roles WHERE slug=?", (r.slug,), one=True)
    if existing:
        raise HTTPException(409, f"Role {r.slug} exists")
    
    lid = run(
        "INSERT INTO agent_roles (slug,name,level,model,mission,system_prompt) VALUES (?,?,?,?,?,?)",
        (r.slug, r.name, r.level, r.model, r.mission, r.system_prompt)
    )
    
    await emit("role.created", {"slug": r.slug, "name": r.name}, "success")
    return q("SELECT * FROM agent_roles WHERE id=?", (lid,), one=True)


@router.put("/roles/{slug}")
async def update_role(slug: str, r: RoleIn):
    """Mettre à jour un rôle."""
    run(
        "UPDATE agent_roles SET name=?,level=?,model=?,mission=?,system_prompt=? WHERE slug=?",
        (r.name, r.level, r.model, r.mission, r.system_prompt, slug)
    )
    await emit("role.updated", {"slug": slug}, "info")
    return q("SELECT * FROM agent_roles WHERE slug=?", (slug,), one=True)


@router.delete("/roles/{slug}")
async def delete_role(slug: str):
    """Supprimer un rôle."""
    run("DELETE FROM cell_roles WHERE role_slug=?", (slug,))
    run("DELETE FROM agent_roles WHERE slug=?", (slug,))
    await emit("role.deleted", {"slug": slug}, "warn")
    return {"deleted": slug}


# ─── Routes: Agents ───────────────────────────────────────────────────────────

@router.get("/")
def list_agents():
    """Liste tous les agents (filesystem + DB)."""
    return scan_agents()


@router.post("/run")
async def run_agent(req: AgentRunIn):
    """Spawner un agent pour exécuter une tâche."""
    from core.openclaw import oc_invoke
    
    role = q("SELECT * FROM agent_roles WHERE slug=?", (req.agent_slug,), one=True)
    model = req.model or (role["model"] if role else "anthropic/claude-sonnet-4-6")
    
    # Map model names
    model_map = {
        "opus": "anthropic/claude-opus-4-5",
        "sonnet": "anthropic/claude-sonnet-4-6",
        "mistral-7b": "anthropic/claude-sonnet-4-6",
        "phi3:mini": "anthropic/claude-haiku-3-5",
    }
    oc_model = model_map.get(model, model)
    
    # Build prompt
    prompt_parts = []
    if role:
        prompt_parts.append(
            f"# Rôle : {role['name']}\n"
            f"Niveau : {role['level']} | Modèle : {role['model']}\n\n"
            f"**Mission :** {role['mission']}"
        )
    
    prompt_parts.append(f"# Tâche\n\n{req.task}")
    full_task = "\n\n---\n\n".join(prompt_parts)
    
    try:
        result = await oc_invoke("sessions_spawn", {
            "task": full_task,
            "mode": "run",
            "runtime": "subagent",
            "model": oc_model,
        })
        
        session_key = result.get("childSessionKey", "unknown")
        run_id = result.get("runId", "unknown")
        
        await emit("agent.spawned", {
            "slug": req.agent_slug,
            "task": req.task[:80],
            "sessionKey": session_key,
            "model": oc_model,
        }, "success")
        
        get_db().log(req.agent_slug, f"Agent spawned: {req.task[:80]} → {session_key}", "info")
        
        return {
            "status": "spawned",
            "agent": req.agent_slug,
            "sessionKey": session_key,
            "runId": run_id,
            "model": oc_model,
        }
    except Exception as e:
        get_db().log(req.agent_slug, f"Spawn failed: {e}", "error")
        raise HTTPException(500, str(e))


# ─── Routes: Sessions ─────────────────────────────────────────────────────────

@router.get("/sessions")
async def list_sessions():
    """Liste les sessions actives via OpenClaw."""
    from core.openclaw import oc_invoke
    
    try:
        result = await oc_invoke("sessions_list", {"limit": 30})
        sessions = result.get("sessions", [])
        mc_sessions = [s for s in sessions if "subagent" in s.get("key", "")]
        return {"sessions": mc_sessions, "total": len(sessions)}
    except Exception as e:
        return {"sessions": [], "error": str(e)}


@router.delete("/sessions/{session_key:path}")
async def kill_session(session_key: str):
    """Kill une session sub-agent."""
    from core.openclaw import oc_invoke
    
    try:
        await oc_invoke("subagents", {"action": "kill", "target": session_key})
        await emit("agent.killed", {"sessionKey": session_key}, "warn")
        get_db().log("Nancy", f"Agent killed: {session_key}", "warn")
        return {"status": "killed", "sessionKey": session_key}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.post("/sweep")
async def sweep_workers(max_age_minutes: int = 30):
    """Kill tous les workers inactifs."""
    from core.openclaw import oc_invoke
    import time
    
    try:
        result = await oc_invoke("sessions_list", {"limit": 50})
        sessions = result.get("sessions", [])
        now_ms = time.time() * 1000
        killed = []
        
        for s in sessions:
            key = s.get("key", "")
            if "subagent" not in key:
                continue
            age_min = (now_ms - s.get("updatedAt", now_ms)) / 60000
            if age_min >= max_age_minutes:
                try:
                    await oc_invoke("subagents", {"action": "kill", "target": key})
                    killed.append({"key": key[-12:], "age_min": round(age_min)})
                except Exception:
                    pass
        
        await emit("workers.swept", {"killed": len(killed), "max_age_minutes": max_age_minutes}, "info")
        get_db().log("Nancy", f"Sweep: {len(killed)} workers killed (>{max_age_minutes}min)", "info")
        
        return {"killed": len(killed), "details": killed}
    except Exception as e:
        raise HTTPException(500, str(e))


# ─── Routes: Agent Tree ───────────────────────────────────────────────────────

@router.get("/tree")
async def get_agent_tree():
    """Vue hiérarchique complète : Nancy → PO Agents → Project Agents → Workers."""
    from core.openclaw import oc_invoke
    
    configured = scan_agents()
    
    # Sessions actives
    active_sessions = {}
    try:
        result = await oc_invoke("sessions_list", {"limit": 30})
        for s in result.get("sessions", []):
            key = s.get("key", "")
            active_sessions[key] = s
    except Exception:
        pass
    
    # Rôles et clients
    roles_db = {r["slug"]: r for r in q("SELECT * FROM agent_roles")}
    clients_db = {c["slug"]: c for c in q("SELECT * FROM clients WHERE status='active'")}
    
    # Nancy
    nancy_session = active_sessions.get("agent:main:main", {})
    tree = {
        "agent": {
            "slug": "nancy",
            "name": "Nancy",
            "level": "pilote",
            "model": "claude-opus",
            "status": "active" if nancy_session else "idle",
            "tokens": nancy_session.get("totalTokens", 0),
        },
        "clients": []
    }
    
    # PO Agents par client
    po_agents = [a for a in configured if a["level"] == "client"]
    
    for po in po_agents:
        client_slug = po["client"]
        client_info = clients_db.get(client_slug, {})
        
        # Project agents
        proj_agents = [a for a in configured if a["level"] == "project" and a["client"] == client_slug]
        projects = []
        
        for proj in proj_agents:
            proj_slug = proj["project"]
            
            # Workers actifs
            workers = []
            for key, s in active_sessions.items():
                if "subagent" in key and proj_slug and proj_slug in key:
                    workers.append({
                        "session_key": key,
                        "tokens": s.get("totalTokens", 0),
                        "model": s.get("model", "?"),
                        "status": "running",
                    })
            
            # Tasks
            tasks = q(
                "SELECT column_name, COUNT(*) as n FROM kanban_cards WHERE project_slug=? GROUP BY column_name",
                (proj_slug,)
            )
            task_summary = {t["column_name"]: t["n"] for t in tasks}
            
            projects.append({
                "slug": proj_slug,
                "name": proj["name"],
                "workers": workers,
                "task_summary": task_summary,
            })
        
        tree["clients"].append({
            "slug": client_slug,
            "name": client_info.get("name", client_slug),
            "po_agent": {
                "slug": po["slug"],
                "name": po["name"],
                "model": po["model"],
            },
            "projects": projects,
        })
    
    tree["stats"] = {
        "total_configured": len(configured),
        "active_sessions": len(active_sessions),
        "clients": len(tree["clients"]),
    }
    
    return tree


# ─── Routes: Logs ─────────────────────────────────────────────────────────────

@router.get("/logs")
def get_logs(
    agent: Optional[str] = None,
    level: Optional[str] = None,
    limit: int = Query(100, le=500),
    offset: int = 0,
):
    """Liste les logs des agents."""
    conds, params = [], []
    if agent:
        conds.append("agent=?")
        params.append(agent)
    if level:
        conds.append("level=?")
        params.append(level)
    
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    params += [limit, offset]
    
    return q(f"SELECT * FROM agent_logs {where} ORDER BY logged_at DESC LIMIT ? OFFSET ?", tuple(params))


@router.post("/logs")
async def post_log(agent: str, message: str, level: str = "info", context: Optional[str] = None):
    """Créer un log."""
    lid = run("INSERT INTO agent_logs (agent,level,message,context) VALUES (?,?,?,?)",
              (agent, level, message, context))
    row = q("SELECT * FROM agent_logs WHERE id=?", (lid,), one=True)
    await emit("log", row, level)
    return row


# ─── Health ───────────────────────────────────────────────────────────────────

@router.get("/health")
def agents_health():
    """Health check."""
    agents = scan_agents()
    roles = q("SELECT COUNT(*) as n FROM agent_roles", one=True)["n"]
    return {
        "status": "ok",
        "agents": len(agents),
        "roles": roles,
    }
