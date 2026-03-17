/**
 * yzli/agents — Frontend view
 */
(function () {
  const view = document.createElement('div');
  view.id = 'view-agents-v2';
  view.className = 'view module-view';
  view.innerHTML = `
    <div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:1.5rem">
        <h1 style="font-size:1.4rem">Agents</h1>
        <div style="display:flex;gap:0.5rem">
          <button onclick="agentsV2Sweep()" style="background:var(--surface);border:1px solid var(--border);padding:0.4rem 0.8rem;border-radius:6px;cursor:pointer;font-size:0.8rem;color:var(--text)">
            🧹 Nettoyer
          </button>
          <button onclick="agentsV2Load()" style="background:var(--surface);border:1px solid var(--border);padding:0.4rem 0.8rem;border-radius:6px;cursor:pointer;font-size:0.8rem;color:var(--text)">
            ↻ Refresh
          </button>
        </div>
      </div>

      <h2 style="font-size:0.9rem;color:var(--muted);margin-bottom:0.75rem;text-transform:uppercase;letter-spacing:0.08em">Sessions actives</h2>
      <div id="agents-v2-sessions" style="margin-bottom:2rem"></div>

      <h2 style="font-size:0.9rem;color:var(--muted);margin-bottom:0.75rem;text-transform:uppercase;letter-spacing:0.08em">Rôles configurés</h2>
      <div id="agents-v2-roles"></div>
    </div>`;
  document.getElementById('main').appendChild(view);

  async function agentsV2Load() {
    try {
      // Sessions
      const { sessions } = await mcApi('/api/agents-v2/sessions');
      const sessEl = document.getElementById('agents-v2-sessions');
      sessEl.innerHTML = sessions.length
        ? sessions.map(s => `
            <div style="background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:0.75rem 1rem;margin-bottom:0.5rem;display:flex;justify-content:space-between;align-items:center">
              <span style="font-family:monospace;font-size:0.8rem">${s.key?.slice(-30) || '—'}</span>
              <button onclick="agentsV2Kill('${s.key}')" style="background:transparent;border:1px solid #e74c3c33;color:#e74c3c;padding:0.25rem 0.5rem;border-radius:4px;cursor:pointer;font-size:0.75rem">kill</button>
            </div>`).join('')
        : '<p style="color:var(--muted)">Aucune session active.</p>';

      // Roles
      const roles = await mcApi('/api/agents-v2/roles');
      const rolesEl = document.getElementById('agents-v2-roles');
      rolesEl.innerHTML = roles.map(r => `
        <div style="background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:0.75rem 1rem;margin-bottom:0.5rem;display:flex;justify-content:space-between;align-items:center">
          <div>
            <span style="font-weight:600">${r.name}</span>
            <span style="font-size:0.75rem;color:var(--muted);margin-left:0.5rem">${r.slug}</span>
          </div>
          <span style="font-size:0.75rem;padding:0.2rem 0.5rem;background:var(--accent-dim);border-radius:4px">${r.level}</span>
        </div>`).join('') || '<p style="color:var(--muted)">Aucun rôle configuré.</p>';
    } catch (e) { console.error('[agents-v2]', e); }
  }

  window.agentsV2Load = agentsV2Load;
  window.agentsV2Kill = async (key) => {
    if (!confirm('Kill cette session ?')) return;
    await mcApi(`/api/agents-v2/sessions/${encodeURIComponent(key)}`, { method: 'DELETE' });
    agentsV2Load();
  };
  window.agentsV2Sweep = async () => {
    await mcApi('/api/agents-v2/sessions/sweep', { method: 'POST' }).catch(() => {});
    agentsV2Load();
  };

  document.addEventListener('click', e => {
    if (e.target.closest('[data-view="agents-v2"]')) agentsV2Load();
  });
})();
