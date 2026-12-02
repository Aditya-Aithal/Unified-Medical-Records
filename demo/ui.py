"""Mobile-first portrait remote control HTML UI (zero external frameworks)."""

from __future__ import annotations

import html
import json


def render_control_page(
    scenes: list[dict],
    capabilities: dict[str, bool],
) -> str:
    """Render the dark-theme phone control interface."""
    has_access = bool(capabilities.get("access_requests"))
    has_hospital_b = bool(capabilities.get("second_hospital"))

    hidden_reasons: list[str] = []
    if not has_hospital_b:
        hidden_reasons.append("Hospital B doctor login: no second hospital in backend/seed.py")
    if not has_access:
        hidden_reasons.append(
            "Access requests jump, Send access request, Approve access request: endpoints not present in this build"
        )

    hidden_html = "".join(
        f'<div class="muted-note">Hidden: {html.escape(reason)}</div>'
        for reason in hidden_reasons
    )

    scene_buttons_html = "".join(
        f'<button type="button" class="btn scene-pill" data-scene="{s["num"]}" '
        f'onclick="trigger(\'/scenes/{s["num"]}\', \'Scene {s["num"]}: {html.escape(s["name"])}\')">'
        f'<span class="pill-num">{s["num"]}</span>'
        f'<span class="pill-name">{html.escape(s["short"])}'
        f'{" (skip)" if not s.get("available", True) else ""}</span>'
        f"</button>"
        for s in scenes
    )

    hospital_b_btn = (
        '<button type="button" class="btn secondary" '
        'onclick="trigger(\'/login/hospital-b\', \'Login Hospital B doctor\')">Hospital B doctor</button>'
        if has_hospital_b
        else ""
    )

    access_goto_btn = (
        '<button type="button" class="btn secondary" '
        'onclick="trigger(\'/goto/access-requests\', \'Go to Access requests\')">Access requests</button>'
        if has_access
        else ""
    )

    access_action_btns = (
        '<button type="button" class="btn action" '
        'onclick="trigger(\'/action/send-access-request\', \'Send access request\')">Send access request</button>'
        '<button type="button" class="btn action" '
        'onclick="trigger(\'/action/approve-access-request\', \'Approve access request\')">Approve access request</button>'
        if has_access
        else ""
    )

    scenes_json = json.dumps(scenes)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no" />
  <title>ClarityChart Demo Remote</title>
  <style>
    :root {{
      --bg: #0c1117;
      --card: #161d26;
      --card-alt: #1d2633;
      --border: #2b3748;
      --text: #eef3f8;
      --muted: #93a3b8;
      --primary: #179ba6;
      --primary-press: #127c85;
      --accent: #3b82f6;
      --amber: #d97706;
      --danger: #dc2626;
      --ok: #10b981;
    }}
    * {{
      box-sizing: border-box;
      -webkit-tap-highlight-color: transparent;
    }}
    body {{
      margin: 0;
      padding: 12px 12px 32px;
      background: var(--bg);
      color: var(--text);
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      font-size: 15px;
      line-height: 1.35;
      max-width: 540px;
      margin-inline: auto;
    }}
    header.top {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 10px;
      padding: 10px 12px;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
    }}
    .brand {{
      font-weight: 700;
      font-size: 16px;
      letter-spacing: 0.2px;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      background: #1f2937;
      color: var(--muted);
      border: 1px solid var(--border);
    }}
    .badge.running {{
      background: rgba(23, 155, 166, 0.2);
      color: #67e8f9;
      border-color: var(--primary);
    }}
    .badge.paused {{
      background: rgba(217, 119, 6, 0.22);
      color: #fcd34d;
      border-color: var(--amber);
    }}
    .scene-banner {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 12px;
      margin-bottom: 12px;
    }}
    .scene-now {{
      font-size: 16px;
      font-weight: 700;
      color: #fff;
    }}
    .patient-line {{
      margin-top: 4px;
      font-size: 13px;
      color: var(--muted);
      word-break: break-word;
    }}
    section.card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px;
      margin-bottom: 12px;
    }}
    section.card h2 {{
      margin: 0 0 10px;
      font-size: 12px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.8px;
      color: var(--muted);
    }}
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 8px;
    }}
    .grid-3 {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
    }}
    .btn {{
      appearance: none;
      border: 1px solid var(--border);
      background: var(--card-alt);
      color: var(--text);
      border-radius: 10px;
      min-height: 50px;
      padding: 10px 10px;
      font-size: 14px;
      font-weight: 600;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      text-align: center;
      transition: transform 0.06s ease, background 0.12s ease;
      touch-action: manipulation;
    }}
    .btn:active {{
      transform: scale(0.97);
    }}
    .btn.primary {{
      background: var(--primary);
      border-color: #21b2be;
      color: #fff;
    }}
    .btn.primary:active {{
      background: var(--primary-press);
    }}
    .btn.warn {{
      background: rgba(217, 119, 6, 0.22);
      border-color: var(--amber);
      color: #fde68a;
    }}
    .btn.danger {{
      background: rgba(220, 38, 38, 0.22);
      border-color: var(--danger);
      color: #fecaca;
    }}
    .btn.action {{
      background: rgba(59, 130, 246, 0.16);
      border-color: #35588c;
      color: #dbeafe;
    }}
    .btn.full {{
      grid-column: 1 / -1;
    }}
    .scene-list {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 6px;
      margin-top: 10px;
    }}
    .scene-pill {{
      min-height: 44px;
      justify-content: flex-start;
      gap: 7px;
      padding: 6px 9px;
      font-size: 12.5px;
      text-align: left;
    }}
    .scene-pill.active {{
      border-color: var(--primary);
      background: rgba(23, 155, 166, 0.22);
    }}
    .pill-num {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 22px;
      height: 22px;
      border-radius: 999px;
      background: #0c1117;
      color: #67e8f9;
      font-weight: 700;
      font-size: 12px;
      flex-shrink: 0;
    }}
    .pill-name {{
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}
    .muted-note {{
      margin-top: 8px;
      font-size: 12px;
      color: var(--muted);
      background: #111720;
      border-left: 3px solid #374151;
      padding: 6px 8px;
      border-radius: 4px;
    }}
    .status-box {{
      background: #0d131b;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 13px;
      min-height: 44px;
      margin-bottom: 10px;
      word-break: break-word;
    }}
    .status-box.error {{
      border-color: var(--danger);
      color: #fecaca;
    }}
    .status-box.ok {{
      border-color: #1f4d3f;
      color: #a7f3d0;
    }}
    .preview-wrap {{
      width: 100%;
      aspect-ratio: 16 / 10;
      background: #070a0e;
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .preview-wrap img {{
      width: 100%;
      height: 100%;
      object-fit: contain;
      display: block;
    }}
  </style>
</head>
<body>
  <header class="top">
    <div class="brand">ClarityChart Demo Remote</div>
    <span id="state-badge" class="badge">IDLE</span>
  </header>

  <div class="scene-banner">
    <div id="scene-title" class="scene-now">Scene 1: Loading...</div>
    <div id="patient-info" class="patient-line">Demo patient: initializing...</div>
  </div>

  <!-- 1. Navigation -->
  <section class="card">
    <h2>1. Navigation</h2>
    <div class="grid-2">
      <button type="button" class="btn" onclick="trigger('/control/prev', 'Previous scene')">◀ Previous</button>
      <button type="button" class="btn primary" onclick="trigger('/control/next', 'Next scene')">Next ▶</button>
      <button type="button" class="btn" onclick="trigger('/control/replay', 'Replay current')">↻ Replay current</button>
      <button type="button" class="btn" onclick="trigger('/control/home', 'Home (login page)')">⌂ Home</button>
      <button type="button" class="btn warn full" onclick="trigger('/control/reset', 'Reset demo patient & scene 1')">↺ Reset (New Patient & Scene 1)</button>
    </div>
    <div id="scene-list" class="scene-list">
      {scene_buttons_html}
    </div>
  </section>

  <!-- 2. Login -->
  <section class="card">
    <h2>2. Login</h2>
    <div class="grid-3">
      <button type="button" class="btn" onclick="trigger('/login/doctor', 'Login Doctor')">Doctor</button>
      <button type="button" class="btn" onclick="trigger('/login/admin', 'Login Admin')">Admin</button>
      <button type="button" class="btn" onclick="trigger('/login/patient', 'Login Patient')">Patient</button>
      {hospital_b_btn}
    </div>
  </section>

  <!-- 3. Go to -->
  <section class="card">
    <h2>3. Go to</h2>
    <div class="grid-3">
      <button type="button" class="btn" onclick="trigger('/goto/patient-list', 'Go to Patient list')">Patient list</button>
      <button type="button" class="btn" onclick="trigger('/goto/patient-page', 'Go to Patient page')">Patient page</button>
      <button type="button" class="btn" onclick="trigger('/goto/timeline', 'Go to Timeline')">Timeline</button>
      <button type="button" class="btn" onclick="trigger('/goto/lab-trends', 'Go to Lab trends')">Lab trends</button>
      <button type="button" class="btn" onclick="trigger('/goto/documents', 'Go to Documents')">Documents</button>
      <button type="button" class="btn" onclick="trigger('/goto/alerts', 'Go to Alerts')">Alerts</button>
      <button type="button" class="btn" onclick="trigger('/goto/review-queue', 'Go to Review queue')">Review queue</button>
      <button type="button" class="btn" onclick="trigger('/goto/audit-log', 'Go to Audit log')">Audit log</button>
      <button type="button" class="btn" onclick="trigger('/goto/users', 'Go to Users')">Users</button>
      {access_goto_btn}
    </div>
  </section>

  <!-- 4. Actions -->
  <section class="card">
    <h2>4. Actions</h2>
    <div class="grid-2">
      <button type="button" class="btn action" onclick="trigger('/action/upload-clean-pdf', 'Upload clean lab PDF')">Upload clean lab PDF</button>
      <button type="button" class="btn action" onclick="trigger('/action/upload-noisy-png', 'Upload noisy PNG')">Upload noisy PNG</button>
      <button type="button" class="btn action" onclick="trigger('/action/edit-review-value', 'Edit value in review queue')">Edit value in review queue</button>
      <button type="button" class="btn action" onclick="trigger('/action/confirm-item', 'Confirm item')">Confirm item</button>
      {access_action_btns}
    </div>
    {hidden_html}
  </section>

  <!-- 5. Playback Controls -->
  <section class="card">
    <h2>5. Playback Controls</h2>
    <div class="grid-3">
      <button id="pause-btn" type="button" class="btn warn" onclick="trigger('/control/pause', 'Pause / Resume')">⏸ Pause</button>
      <button type="button" class="btn danger" onclick="trigger('/control/stop', 'Stop')">■ Stop</button>
      <button type="button" class="btn primary" onclick="trigger('/control/run-all', 'Run all')">▶▶ Run all</button>
    </div>
  </section>

  <!-- 6. Status & Live Screenshot Preview -->
  <section class="card">
    <h2>6. Status &amp; Browser Preview</h2>
    <div id="status-box" class="status-box">Ready.</div>
    <div class="preview-wrap">
      <img id="preview-img" alt="Live browser screenshot" src="/screenshot" />
    </div>
  </section>

  <script>
    const SCENES = {scenes_json};

    async function trigger(path, label) {{
      const box = document.getElementById('status-box');
      try {{
        const resp = await fetch(path, {{
          method: 'POST',
          credentials: 'same-origin',
        }});
        const data = await resp.json().catch(() => ({{}}));
        if (resp.status === 401) {{
          box.className = 'status-box error';
          box.textContent = 'Unauthorized (401): reopen with ?token=YOUR_TOKEN.';
          return;
        }}
        if (!resp.ok || data.ignored) {{
          box.className = 'status-box error';
          box.textContent = data.message || data.detail || `${{label}}: HTTP ${{resp.status}}`;
        }} else {{
          box.className = 'status-box ok';
          box.textContent = data.message || `${{label}} started`;
        }}
      }} catch (err) {{
        box.className = 'status-box error';
        box.textContent = `${{label}} failed: ${{err.message}}`;
      }}
      refreshStatus();
    }}

    async function refreshStatus() {{
      try {{
        const resp = await fetch('/status', {{ credentials: 'same-origin', cache: 'no-store' }});
        if (resp.status === 401) {{
          document.getElementById('state-badge').textContent = '401';
          return;
        }}
        if (!resp.ok) return;
        const s = await resp.json();

        const badge = document.getElementById('state-badge');
        if (s.paused) {{
          badge.className = 'badge paused';
          badge.textContent = 'PAUSED';
        }} else if (s.running) {{
          badge.className = 'badge running';
          badge.textContent = 'RUNNING';
        }} else {{
          badge.className = 'badge';
          badge.textContent = 'IDLE';
        }}

        const pauseBtn = document.getElementById('pause-btn');
        pauseBtn.textContent = s.paused ? '▶ Resume' : '⏸ Pause';

        const stateLabel = s.running ? (s.paused ? 'paused' : 'running') : 'idle';
        document.getElementById('scene-title').textContent =
          `Scene ${{s.current_scene}}: ${{s.current_scene_name}} (${{stateLabel}})`;

        const pName = s.patient_name || 'Not created yet';
        const pPortal = s.patient_portal_user ? ` · Portal: ${{s.patient_portal_user}}` : '';
        document.getElementById('patient-info').textContent = `Demo patient: ${{pName}}${{pPortal}}`;

        document.querySelectorAll('.scene-pill').forEach((el) => {{
          const n = Number(el.getAttribute('data-scene'));
          el.classList.toggle('active', n === s.current_scene);
        }});

        const box = document.getElementById('status-box');
        if (s.last_error) {{
          box.className = 'status-box error';
          box.textContent = s.last_error;
        }} else if (s.running && s.running_label) {{
          box.className = 'status-box';
          box.textContent = `Running: ${{s.running_label}}...`;
        }} else if (s.last_result) {{
          box.className = 'status-box ok';
          box.textContent = s.last_result;
        }}
      }} catch (_err) {{
        // Ignore transient network poll glitch
      }}
    }}

    function refreshScreenshot() {{
      if (document.hidden) return;
      const img = document.getElementById('preview-img');
      const nextUrl = `/screenshot?t=${{Date.now()}}`;
      const preloader = new Image();
      preloader.onload = () => {{ img.src = nextUrl; }};
      preloader.src = nextUrl;
    }}

    refreshStatus();
    setInterval(refreshStatus, 1000);
    setInterval(refreshScreenshot, 2000);
  </script>
</body>
</html>
"""
