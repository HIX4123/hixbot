from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from typing import TYPE_CHECKING, Any

import aiohttp.web

from .models import BotMessageRecord, WikiChunk
from .storage import now_ts

if TYPE_CHECKING:
    from .bot import HixbotClient

LOGGER = logging.getLogger(__name__)

_HTML = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hixbot Dashboard</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Segoe UI',sans-serif;background:#0f1117;color:#e0e0e0;font-size:14px}
header{background:#1a1d2e;padding:12px 20px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #2a2d3e;position:sticky;top:0;z-index:10}
header h1{font-size:18px;color:#7c8cf8;letter-spacing:.5px}
#status-bar{display:flex;gap:12px;align-items:center;font-size:12px;color:#888}
#live-dot{width:8px;height:8px;border-radius:50%;background:#4ade80;display:inline-block;animation:pulse 2s infinite}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
main{padding:16px;display:grid;gap:16px}
.card{background:#1a1d2e;border:1px solid #2a2d3e;border-radius:8px;padding:16px}
.card h2{font-size:13px;font-weight:600;color:#7c8cf8;text-transform:uppercase;letter-spacing:.8px;margin-bottom:12px}
.grid-2{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}
.grid-3{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px}
/* Health badges */
.health-grid{display:flex;flex-wrap:wrap;gap:8px}
.badge{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:20px;font-size:12px;font-weight:500}
.badge.ok{background:#14532d;color:#4ade80;border:1px solid #166534}
.badge.fail{background:#450a0a;color:#f87171;border:1px solid #7f1d1d}
.badge .dot{width:6px;height:6px;border-radius:50%}
.badge.ok .dot{background:#4ade80}
.badge.fail .dot{background:#f87171}
/* Tables */
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;padding:6px 8px;color:#888;font-weight:500;border-bottom:1px solid #2a2d3e}
td{padding:6px 8px;border-bottom:1px solid #1e2133;vertical-align:top}
tr:last-child td{border-bottom:none}
tr:hover td{background:#1e2133}
/* Buttons */
.btn{padding:4px 10px;border:none;border-radius:4px;font-size:12px;cursor:pointer;font-weight:500;transition:.15s}
.btn-red{background:#7f1d1d;color:#fca5a5}.btn-red:hover{background:#991b1b}
.btn-blue{background:#1e3a5f;color:#93c5fd}.btn-blue:hover{background:#1d4ed8}
.btn-green{background:#14532d;color:#86efac}.btn-green:hover{background:#166534}
/* Status chips */
.chip{display:inline-block;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600}
.chip-run{background:#1e3a5f;color:#93c5fd}
.chip-idle{background:#1a1d2e;color:#888;border:1px solid #333}
.chip-stop{background:#451a03;color:#fdba74}
.chip-done{background:#14532d;color:#86efac}
.chip-fail{background:#450a0a;color:#f87171}
/* Persona */
#persona-text{background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:10px;max-height:180px;overflow-y:auto;white-space:pre-wrap;font-size:12px;color:#ccc;font-family:monospace}
/* Config */
.cfg-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:6px}
.cfg-row{display:flex;gap:6px;align-items:baseline}
.cfg-key{color:#888;min-width:0;word-break:break-all;font-size:12px}
.cfg-val{color:#e0e0e0;font-family:monospace;font-size:12px;word-break:break-all}
/* Audit */
#audit-wrap{max-height:220px;overflow-y:auto}
/* Modal */
.modal-bg{display:none;position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:100;align-items:center;justify-content:center}
.modal-bg.show{display:flex}
.modal{background:#1a1d2e;border:1px solid #2a2d3e;border-radius:8px;padding:20px;width:340px;display:flex;flex-direction:column;gap:12px}
.modal h3{color:#7c8cf8;font-size:14px}
.modal label{font-size:12px;color:#888;display:flex;flex-direction:column;gap:4px}
.modal input{background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:6px 8px;color:#e0e0e0;font-size:13px;outline:none}
.modal input:focus{border-color:#7c8cf8}
.modal textarea{background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:6px 8px;color:#e0e0e0;font-size:12px;outline:none;resize:vertical;font-family:monospace;width:100%}
.modal textarea:focus{border-color:#7c8cf8}
.modal-btns{display:flex;gap:8px;justify-content:flex-end}
.empty{color:#555;font-size:12px;text-align:center;padding:16px 0}
/* Wiki section */
.wiki-src-summary{background:#1e3a5f;color:#93c5fd;padding:2px 7px;border-radius:10px;font-size:11px;font-weight:600}
.wiki-src-history{background:#451a03;color:#fdba74;padding:2px 7px;border-radius:10px;font-size:11px;font-weight:600}
#wiki-search{background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:5px 8px;color:#e0e0e0;font-size:13px;outline:none;width:200px}
#wiki-search:focus{border-color:#7c8cf8}
#wiki-guild-id{background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:5px 8px;color:#e0e0e0;font-size:13px;width:160px;outline:none}
#wiki-guild-id:focus{border-color:#7c8cf8}
/* Tabs */
.tab-btn{background:none;border:none;padding:7px 14px;color:#888;font-size:13px;cursor:pointer;border-bottom:2px solid transparent;margin-bottom:-1px;transition:.15s}
.tab-btn:hover{color:#e0e0e0}
.tab-active{color:#7c8cf8 !important;border-bottom-color:#7c8cf8 !important}
/* RAG results */
.rag-score{display:inline-block;padding:2px 7px;border-radius:10px;font-size:11px;font-weight:600;background:#1a2a1a;color:#4ade80}
.rag-score.mid{background:#2a2a1a;color:#facc15}
.rag-score.low{background:#2a1a1a;color:#f87171}
/* Persona inline edit */
#persona-edit-area{background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:8px;color:#e0e0e0;font-family:monospace;font-size:12px;width:100%;min-height:120px;resize:vertical;outline:none}
#persona-edit-area:focus{border-color:#7c8cf8}
</style>
</head>
<body>
<header>
  <h1>&#x1F916; Hixbot Dashboard</h1>
  <div id="status-bar">
    <span id="live-dot"></span>
    <span id="last-updated">-</span>
  </div>
</header>

<main>
  <!-- Health -->
  <div class="card">
    <h2>&#x2764; Health</h2>
    <div class="health-grid" id="health-grid">Loading...</div>
  </div>

  <div class="grid-2">
    <!-- Learn Jobs -->
    <div class="card">
      <h2>&#x1F4DA; Learn Jobs</h2>
      <div id="learn-jobs-wrap"><div class="empty">No data</div></div>
    </div>

    <!-- Persona -->
    <div class="card">
      <h2>&#x1F9E0; Persona Profile</h2>
      <div id="persona-wrap"><div class="empty">No data</div></div>
    </div>

    <!-- Tone -->
    <div class="card">
      <h2>&#x1F3A4; Learned Tone</h2>
      <div id="tone-wrap"><div class="empty">No data</div></div>
    </div>
  </div>

  <!-- Decision Log Stats -->
  <div class="card">
    <h2>&#x1F4CA; Decision Log 통계</h2>
    <div id="decision-stats-wrap"><div class="empty">Loading...</div></div>
  </div>

  <div class="grid-2">
    <!-- Mutes -->
    <div class="card">
      <h2>&#x1F507; Active Mutes</h2>
      <div id="mutes-wrap"><div class="empty">No active mutes</div></div>
      <div style="margin-top:10px">
        <button class="btn btn-blue" onclick="openMuteModal()">+ Add Mute</button>
      </div>
    </div>

    <!-- Channel Policies -->
    <div class="card">
      <h2>&#x2699;&#xFE0F; Channel Policies</h2>
      <div id="policies-wrap" style="overflow-x:auto"><div class="empty">No policies configured</div></div>
    </div>
  </div>

  <!-- Config -->
  <div class="card">
    <h2>&#x1F527; Configuration</h2>
    <div class="cfg-grid" id="cfg-grid"><div class="empty">Loading...</div></div>
  </div>

  <!-- Audit Log -->
  <div class="card">
    <h2>&#x1F4CB; Audit Log</h2>
    <div id="audit-wrap"><div class="empty">No entries</div></div>
  </div>

  <!-- Wiki Entries -->
  <div class="card">
    <h2>&#x1F4D6; 학습된 내용</h2>
    <!-- 서버 선택 -->
    <div style="margin-bottom:10px">
      <select id="wiki-guild-select" onchange="onGuildChange()" style="background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:5px 8px;color:#e0e0e0;font-size:13px;outline:none">
        <option value="">서버 선택...</option>
      </select>
    </div>
    <!-- 탭 -->
    <div style="display:flex;gap:0;margin-bottom:12px;border-bottom:1px solid #2a2d3e">
      <button id="tab-list" class="tab-btn tab-active" onclick="switchTab('list')">&#x1F4CB; 전체 목록</button>
      <button id="tab-rag" class="tab-btn" onclick="switchTab('rag')">&#x1F50D; RAG 검색 테스트</button>
    </div>
    <!-- 목록 탭 -->
    <div id="panel-list">
      <div style="display:flex;gap:8px;align-items:center;margin-bottom:10px">
        <input type="text" id="wiki-search" placeholder="제목 필터..." oninput="filterWiki()">
        <span id="wiki-count" style="color:#888;font-size:12px"></span>
      </div>
      <div id="wiki-wrap"><div class="empty">위에서 서버를 선택하세요</div></div>
    </div>
    <!-- RAG 검색 탭 -->
    <div id="panel-rag" style="display:none">
      <div style="display:flex;gap:8px;align-items:center;margin-bottom:10px">
        <input type="text" id="rag-query" placeholder="검색할 내용을 입력하세요..." style="flex:1;background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:5px 8px;color:#e0e0e0;font-size:13px;outline:none" onkeydown="if(event.key==='Enter')searchRag()">
        <select id="rag-limit" style="background:#0f1117;border:1px solid #2a2d3e;border-radius:4px;padding:5px 8px;color:#e0e0e0;font-size:13px">
          <option value="5">상위 5개</option>
          <option value="10">상위 10개</option>
          <option value="20">상위 20개</option>
        </select>
        <button class="btn btn-blue" onclick="searchRag()">검색</button>
      </div>
      <div id="rag-wrap"><div class="empty">검색어를 입력하면 봇이 실제로 사용하는 벡터 검색 결과를 보여줍니다</div></div>
    </div>
  </div>

  <!-- Few-shot Examples -->
  <div class="card">
    <h2>&#x1F3AF; Few-shot 예시 (위에서 선택한 서버)</h2>
    <div class="grid-2">
      <div>
        <h2 style="font-size:12px;margin-bottom:8px">승인된 예시</h2>
        <div id="examples-approved-wrap"><div class="empty">서버를 선택하세요</div></div>
      </div>
      <div>
        <h2 style="font-size:12px;margin-bottom:8px">미승인 후보 (반응 많은 순)</h2>
        <div id="examples-candidates-wrap"><div class="empty">서버를 선택하세요</div></div>
      </div>
    </div>
  </div>
</main>

<!-- Add Mute Modal -->
<div class="modal-bg" id="mute-modal">
  <div class="modal">
    <h3>Add Mute</h3>
    <label>Guild ID *<input id="m-guild" type="number" placeholder="123456789"></label>
    <label>Channel ID (blank = server-wide)<input id="m-channel" type="number" placeholder="optional"></label>
    <label>Duration (minutes, 1-1440)<input id="m-duration" type="number" value="30" min="1" max="1440"></label>
    <div class="modal-btns">
      <button class="btn btn-red" onclick="closeMuteModal()">Cancel</button>
      <button class="btn btn-green" onclick="submitMute()">Add</button>
    </div>
  </div>
</div>

<!-- Wiki Edit Modal -->
<div class="modal-bg" id="wiki-modal">
  <div class="modal" style="width:520px">
    <h3>Wiki 항목 편집</h3>
    <label>제목<textarea id="wm-heading" rows="2"></textarea></label>
    <label>내용<textarea id="wm-content" rows="9"></textarea></label>
    <div class="modal-btns">
      <button class="btn btn-red" onclick="closeWikiModal()">취소</button>
      <button class="btn btn-green" onclick="submitWikiEdit()">저장</button>
    </div>
  </div>
</div>

<script>
const POLL_MS = 5000;

function fmt_ts(ts) {
  if (!ts) return '-';
  return new Date(ts * 1000).toLocaleString('ko-KR', {hour12: false});
}

function mins_until(ts) {
  const diff = ts - Date.now() / 1000;
  if (diff <= 0) return '만료됨';
  if (diff < 60) return Math.round(diff) + '초';
  return Math.round(diff / 60) + '분';
}

function chip(status) {
  const map = {running:'chip-run', idle:'chip-idle', stop_requested:'chip-stop',
               completed:'chip-done', failed:'chip-fail'};
  const cls = map[status] || 'chip-idle';
  return `<span class="chip ${cls}">${status}</span>`;
}

function badge(name, ok, detail) {
  const cls = ok ? 'ok' : 'fail';
  const icon = ok ? '✓' : '✗';
  return `<span class="badge ${cls}" title="${detail || ''}"><span class="dot"></span>${name} ${icon}</span>`;
}

function renderHealth(data) {
  const g = document.getElementById('health-grid');
  g.innerHTML = Object.entries(data).map(([k, v]) => badge(k, v.ok, v.detail)).join('');
}

function renderLearnJobs(data) {
  const wrap = document.getElementById('learn-jobs-wrap');
  if (!data.jobs || data.jobs.length === 0) {
    wrap.innerHTML = '<div class="empty">No learn jobs</div>'; return;
  }
  let rows = data.jobs.map(j => {
    const stopBtn = (j.status === 'running' || j.status === 'stop_requested')
      ? `<button class="btn btn-red" onclick="stopLearn(${j.guild_id})">Stop</button>` : '';
    const ch = `${j.completed_count}/${j.channel_count} ch`;
    return `<tr>
      <td>${j.guild_id}</td>
      <td>${chip(j.status)}</td>
      <td>${j.processed_messages} msg<br><small style="color:#888">${ch}</small></td>
      <td>${j.wiki_summaries} wiki</td>
      <td>${stopBtn}</td>
    </tr>`;
  }).join('');
  wrap.innerHTML = `<table><thead><tr><th>Guild</th><th>Status</th><th>Progress</th><th>Wiki</th><th></th></tr></thead><tbody>${rows}</tbody></table>`;
}

let _personaMarkdown = '';

function renderPersona(data) {
  const wrap = document.getElementById('persona-wrap');
  if (!data.profile_markdown) {
    wrap.innerHTML = '<div class="empty">No persona profile yet</div>'; return;
  }
  _personaMarkdown = data.profile_markdown;
  wrap.innerHTML = `
    <div id="persona-view">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <span style="font-size:12px;color:#888">${data.message_count} 메시지 · ${fmt_ts(data.updated_at)}</span>
        <div style="display:flex;gap:6px">
          <button class="btn btn-blue" onclick="editPersona()">편집</button>
          <button class="btn btn-red" onclick="resetPersona()">초기화</button>
        </div>
      </div>
      <div id="persona-text">${escHtml(data.profile_markdown)}</div>
    </div>
    <div id="persona-edit" style="display:none">
      <textarea id="persona-edit-area"></textarea>
      <div style="display:flex;gap:6px;justify-content:flex-end;margin-top:8px">
        <button class="btn btn-red" onclick="cancelPersonaEdit()">취소</button>
        <button class="btn btn-green" onclick="savePersona()">저장</button>
      </div>
    </div>`;
}

function editPersona() {
  document.getElementById('persona-edit-area').value = _personaMarkdown;
  document.getElementById('persona-view').style.display = 'none';
  document.getElementById('persona-edit').style.display = 'block';
}

function cancelPersonaEdit() {
  document.getElementById('persona-view').style.display = 'block';
  document.getElementById('persona-edit').style.display = 'none';
}

async function savePersona() {
  const md = document.getElementById('persona-edit-area').value.trim();
  if (!md) { alert('내용을 입력하세요'); return; }
  const r = await fetch('/api/persona', {
    method: 'PUT',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({profile_markdown: md}),
  });
  const d = await r.json();
  if (!d.ok) { alert('Error: ' + d.error); return; }
  await fetchAll();
}

let _toneMarkdown = '';

function renderTone(data) {
  const wrap = document.getElementById('tone-wrap');
  if (!data.tone_markdown) {
    wrap.innerHTML = '<div class="empty">No learned tone yet</div>'; return;
  }
  _toneMarkdown = data.tone_markdown;
  const switchLabel = data.tone_learning_enabled ? '켜짐' : '꺼짐 (킬스위치, 기본 톤 사용)';
  wrap.innerHTML = `
    <div id="tone-view">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
        <span style="font-size:12px;color:#888">톤 학습: ${switchLabel} · ${fmt_ts(data.updated_at)}</span>
        <div style="display:flex;gap:6px">
          <button class="btn btn-blue" onclick="editTone()">편집</button>
          <button class="btn btn-red" onclick="resetTone()">초기화</button>
        </div>
      </div>
      <div id="persona-text">${escHtml(data.tone_markdown)}</div>
    </div>
    <div id="tone-edit" style="display:none">
      <textarea id="tone-edit-area"></textarea>
      <div style="display:flex;gap:6px;justify-content:flex-end;margin-top:8px">
        <button class="btn btn-red" onclick="cancelToneEdit()">취소</button>
        <button class="btn btn-green" onclick="saveTone()">저장</button>
      </div>
    </div>`;
}

function editTone() {
  document.getElementById('tone-edit-area').value = _toneMarkdown;
  document.getElementById('tone-view').style.display = 'none';
  document.getElementById('tone-edit').style.display = 'block';
}

function cancelToneEdit() {
  document.getElementById('tone-view').style.display = 'block';
  document.getElementById('tone-edit').style.display = 'none';
}

async function saveTone() {
  const md = document.getElementById('tone-edit-area').value.trim();
  if (!md) { alert('내용을 입력하세요'); return; }
  const r = await fetch('/api/tone', {
    method: 'PUT',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({tone_markdown: md}),
  });
  const d = await r.json();
  if (!d.ok) { alert('Error: ' + d.error); return; }
  await fetchAll();
}

async function resetTone() {
  if (!confirm('학습된 톤을 초기화하시겠습니까?')) return;
  const r = await fetch('/api/tone/reset', {method: 'POST'});
  const d = await r.json();
  if (!d.ok) alert('Error: ' + d.error);
  await fetchAll();
}

function renderDecisionStats(data) {
  const wrap = document.getElementById('decision-stats-wrap');
  if (!data.lines_scanned) {
    wrap.innerHTML = '<div class="empty">아직 decisions.log에 쌓인 데이터가 없어요</div>'; return;
  }
  const reasonRows = Object.entries(data.gate_reasons)
    .sort((a, b) => b[1] - a[1])
    .map(([reason, count]) => `<tr><td>${escHtml(reason)}</td><td>${count}</td></tr>`)
    .join('');
  const verdictRows = Object.entries(data.judge_verdicts)
    .sort((a, b) => b[1] - a[1])
    .map(([verdict, count]) => `<tr><td>${escHtml(verdict)}</td><td>${count}</td></tr>`)
    .join('');
  const replyRate = data.reply_total ? Math.round(100 * data.reply_sent / data.reply_total) : 0;
  wrap.innerHTML = `
    <div class="grid-3">
      <div>
        <div style="color:#888;font-size:12px;margin-bottom:6px">게이트 탈락 사유 (최근 ${data.lines_scanned}줄)</div>
        <table><thead><tr><th>사유</th><th>횟수</th></tr></thead><tbody>${reasonRows || '<tr><td colspan="2" class="empty">없음</td></tr>'}</tbody></table>
      </div>
      <div>
        <div style="color:#888;font-size:12px;margin-bottom:6px">판단 LLM 결과</div>
        <table><thead><tr><th>판정</th><th>횟수</th></tr></thead><tbody>${verdictRows || '<tr><td colspan="2" class="empty">없음</td></tr>'}</tbody></table>
        <div style="color:#888;font-size:12px;margin-top:8px">지연시간 p50/p95: ${data.judge_latency_p50_ms ?? '-'}ms / ${data.judge_latency_p95_ms ?? '-'}ms</div>
      </div>
      <div>
        <div style="color:#888;font-size:12px;margin-bottom:6px">답장 전송 비율</div>
        <div style="font-size:22px;color:#7c8cf8">${replyRate}%</div>
        <div style="color:#888;font-size:12px">${data.reply_sent} / ${data.reply_total} sent</div>
      </div>
    </div>`;
}

function renderMutes(data) {
  const wrap = document.getElementById('mutes-wrap');
  if (!data.mutes || data.mutes.length === 0) {
    wrap.innerHTML = '<div class="empty">No active mutes</div>'; return;
  }
  let rows = data.mutes.map(m => `<tr>
    <td>${m.guild_id}</td>
    <td>${m.channel_id ? m.channel_id : '<em style="color:#888">server-wide</em>'}</td>
    <td>${mins_until(m.expires_at)}</td>
    <td><button class="btn btn-red" onclick="removeMute(${m.id})">Remove</button></td>
  </tr>`).join('');
  wrap.innerHTML = `<table><thead><tr><th>Guild</th><th>Channel</th><th>Expires</th><th></th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderPolicies(data) {
  const wrap = document.getElementById('policies-wrap');
  if (!data.policies || data.policies.length === 0) {
    wrap.innerHTML = '<div class="empty">No custom policies</div>'; return;
  }
  let rows = data.policies.map(p => `<tr>
    <td>${p.guild_id}</td>
    <td>${p.channel_id}</td>
    <td style="text-align:center">${p.observe_enabled ? '✓' : '✗'}</td>
    <td style="text-align:center">${p.respond_enabled ? '✓' : '✗'}</td>
    <td style="text-align:center">${p.remember_enabled ? '✓' : '✗'}</td>
    <td>${p.cooldown_seconds ?? '-'}s</td>
  </tr>`).join('');
  wrap.innerHTML = `<table><thead><tr><th>Guild</th><th>Channel</th><th>Obs</th><th>Resp</th><th>Rem</th><th>Cool</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderConfig(data) {
  const g = document.getElementById('cfg-grid');
  g.innerHTML = Object.entries(data).map(([k, v]) =>
    `<div class="cfg-row"><span class="cfg-key">${k}</span><span class="cfg-val">${JSON.stringify(v)}</span></div>`
  ).join('');
}

function renderAudit(data) {
  const wrap = document.getElementById('audit-wrap');
  if (!data.entries || data.entries.length === 0) {
    wrap.innerHTML = '<div class="empty">No audit entries</div>'; return;
  }
  let rows = data.entries.map(e => `<tr>
    <td style="white-space:nowrap;color:#888">${fmt_ts(e.created_at)}</td>
    <td>${e.guild_id ?? '-'}</td>
    <td>${e.actor_id ?? '-'}</td>
    <td><strong>${escHtml(e.action)}</strong></td>
    <td style="color:#888">${escHtml(e.detail)}</td>
  </tr>`).join('');
  wrap.innerHTML = `<div id="audit-wrap" style="max-height:220px;overflow-y:auto"><table><thead><tr><th>Time</th><th>Guild</th><th>Actor</th><th>Action</th><th>Detail</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function escHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function renderOrFail(elementId, data, renderFn) {
  // Some panels (e.g. learn-jobs, channel-policies) call SQLiteStore
  // methods that don't exist yet and 500 (see ROADMAP.md 2.5). One
  // panel failing shouldn't blank the rest, so each card renders itself
  // independently instead of behind a single Promise.all.
  if (data === null) {
    document.getElementById(elementId).innerHTML = '<div class="empty" style="color:#f87171">불러오기 실패</div>';
    return;
  }
  renderFn(data);
}

async function fetchAll() {
  const specs = [
    ['/api/health', 'health-grid', renderHealth],
    ['/api/learn-jobs', 'learn-jobs-wrap', renderLearnJobs],
    ['/api/persona', 'persona-wrap', renderPersona],
    ['/api/tone', 'tone-wrap', renderTone],
    ['/api/decision-stats', 'decision-stats-wrap', renderDecisionStats],
    ['/api/channel-policies', 'policies-wrap', renderPolicies],
    ['/api/mutes', 'mutes-wrap', renderMutes],
    ['/api/audit-log', 'audit-wrap', renderAudit],
    ['/api/config', 'cfg-grid', renderConfig],
  ];
  const results = await Promise.allSettled(specs.map(([url]) => fetch(url).then(r => r.json())));
  results.forEach((result, i) => {
    const [, elementId, renderFn] = specs[i];
    renderOrFail(elementId, result.status === 'fulfilled' ? result.value : null, renderFn);
  });
  document.getElementById('last-updated').textContent = new Date().toLocaleTimeString('ko-KR', {hour12:false});
}

async function stopLearn(guildId) {
  if (!confirm('학습 작업을 중지하시겠습니까?')) return;
  const r = await fetch('/api/learn-jobs/'+guildId+'/stop', {method:'POST'});
  const d = await r.json();
  if (!d.ok) alert('Error: ' + d.error);
  await fetchAll();
}

async function resetPersona() {
  if (!confirm('페르소나 프로필을 초기화하시겠습니까? 이 작업은 되돌릴 수 없습니다.')) return;
  const r = await fetch('/api/persona/reset', {method:'POST'});
  const d = await r.json();
  if (!d.ok) alert('Error: ' + d.error);
  await fetchAll();
}

async function removeMute(muteId) {
  const r = await fetch('/api/mutes/'+muteId, {method:'DELETE'});
  const d = await r.json();
  if (!d.ok) alert('Error: ' + d.error);
  await fetchAll();
}

function openMuteModal() { document.getElementById('mute-modal').classList.add('show'); }
function closeMuteModal() { document.getElementById('mute-modal').classList.remove('show'); }

async function submitMute() {
  const guild_id = parseInt(document.getElementById('m-guild').value);
  const channel_raw = document.getElementById('m-channel').value.trim();
  const duration_minutes = parseInt(document.getElementById('m-duration').value);
  if (!guild_id) { alert('Guild ID를 입력하세요'); return; }
  if (!duration_minutes || duration_minutes < 1 || duration_minutes > 1440) {
    alert('Duration은 1~1440분이어야 합니다'); return;
  }
  const body = {guild_id, channel_id: channel_raw ? parseInt(channel_raw) : null, duration_minutes};
  const r = await fetch('/api/mutes', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  const d = await r.json();
  if (!d.ok) { alert('Error: ' + d.error); return; }
  closeMuteModal();
  await fetchAll();
}

fetchAll();
initGuildSelect();
setInterval(fetchAll, """ + str(5000) + """);

// ── Wiki ──────────────────────────────────────────────────────────────
let _wikiGuildId = null;
let _wikiChunks = [];
let _wikiEditId = null;

// ── 탭 전환 ──────────────────────────────────────────────────────────
let _activeTab = 'list';
function switchTab(tab) {
  _activeTab = tab;
  document.getElementById('panel-list').style.display = tab === 'list' ? '' : 'none';
  document.getElementById('panel-rag').style.display = tab === 'rag' ? '' : 'none';
  document.getElementById('tab-list').className = 'tab-btn' + (tab === 'list' ? ' tab-active' : '');
  document.getElementById('tab-rag').className = 'tab-btn' + (tab === 'rag' ? ' tab-active' : '');
}

function onGuildChange() {
  _wikiChunks = [];
  document.getElementById('wiki-wrap').innerHTML = '<div class="empty">로딩 중...</div>';
  document.getElementById('rag-wrap').innerHTML = '<div class="empty">검색어를 입력하면 봇이 실제로 사용하는 벡터 검색 결과를 보여줍니다</div>';
  loadWiki();
  loadExamples();
}

async function loadExamples() {
  const gid = document.getElementById('wiki-guild-select').value;
  const approvedWrap = document.getElementById('examples-approved-wrap');
  const candidatesWrap = document.getElementById('examples-candidates-wrap');
  if (!gid) {
    approvedWrap.innerHTML = '<div class="empty">서버를 선택하세요</div>';
    candidatesWrap.innerHTML = '<div class="empty">서버를 선택하세요</div>';
    return;
  }
  const r = await fetch('/api/examples?guild_id=' + gid);
  const d = await r.json();
  if (!d.ok) { approvedWrap.innerHTML = '<div class="empty">Error: ' + escHtml(d.error) + '</div>'; return; }
  renderExamples(approvedWrap, d.approved, gid, 'revoke');
  renderExamples(candidatesWrap, d.candidates, gid, 'approve');
}

function renderExamples(wrap, items, gid, action) {
  if (!items.length) { wrap.innerHTML = '<div class="empty">없음</div>'; return; }
  const btnLabel = action === 'approve' ? '승인' : '취소';
  const btnCls = action === 'approve' ? 'btn-green' : 'btn-red';
  const rows = items.map(item => `<tr>
    <td style="color:#888">${item.reaction_count}</td>
    <td>${escHtml(item.trigger_content.slice(0, 60))}</td>
    <td>${escHtml(item.reply_content.slice(0, 60))}</td>
    <td><button class="btn ${btnCls}" onclick="${action}Example(${item.message_id}, '${gid}')">${btnLabel}</button></td>
  </tr>`).join('');
  wrap.innerHTML = `<div style="overflow-x:auto"><table><thead><tr><th>반응</th><th>트리거</th><th>답장</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

async function approveExample(messageId, gid) {
  const r = await fetch('/api/examples/' + messageId + '/approve?guild_id=' + gid, {method: 'POST'});
  const d = await r.json();
  if (!d.ok) { alert('Error: ' + d.error); return; }
  loadExamples();
}

async function revokeExample(messageId, gid) {
  const r = await fetch('/api/examples/' + messageId + '/revoke?guild_id=' + gid, {method: 'POST'});
  const d = await r.json();
  if (!d.ok) { alert('Error: ' + d.error); return; }
  loadExamples();
}

async function searchRag() {
  const gid = document.getElementById('wiki-guild-select').value;
  if (!gid) { alert('서버를 먼저 선택하세요'); return; }
  const q = document.getElementById('rag-query').value.trim();
  if (!q) { alert('검색어를 입력하세요'); return; }
  const limit = document.getElementById('rag-limit').value;
  const wrap = document.getElementById('rag-wrap');
  wrap.innerHTML = '<div class="empty">검색 중...</div>';
  const r = await fetch('/api/wiki/search?guild_id=' + gid + '&q=' + encodeURIComponent(q) + '&limit=' + limit);
  const d = await r.json();
  if (!d.ok) { wrap.innerHTML = '<div class="empty" style="color:#f87171">Error: ' + escHtml(d.error) + '</div>'; return; }
  if (!d.results || !d.results.length) {
    wrap.innerHTML = '<div class="empty">결과 없음 (Qdrant에 색인된 항목이 없을 수 있습니다)</div>'; return;
  }
  const rows = d.results.map((item, i) => {
    const pct = Math.round(item.score * 100);
    const scoreCls = pct >= 70 ? '' : pct >= 40 ? 'mid' : 'low';
    return `<tr>
      <td style="text-align:center;color:#888">${i+1}</td>
      <td><strong>${escHtml(item.heading)}</strong></td>
      <td style="color:#aaa;max-width:360px;word-break:break-word">${escHtml((item.text||'').slice(0,200))}${(item.text||'').length>200?'…':''}</td>
      <td><span class="rag-score ${scoreCls}">${pct}%</span></td>
    </tr>`;
  }).join('');
  wrap.innerHTML = `<div style="overflow-x:auto"><table>
    <thead><tr><th>#</th><th>제목</th><th>내용</th><th>유사도</th></tr></thead>
    <tbody>${rows}</tbody>
  </table></div>`;
}

async function initGuildSelect() {
  const r = await fetch('/api/guilds');
  const d = await r.json();
  const sel = document.getElementById('wiki-guild-select');
  if (!d.guilds || !d.guilds.length) return;
  d.guilds.forEach(g => {
    const opt = document.createElement('option');
    opt.value = g.id;
    opt.textContent = g.name ? `${g.name} (${g.id})` : g.id;
    sel.appendChild(opt);
  });
  // 길드가 하나면 자동 선택 후 조회
  if (d.guilds.length === 1) {
    sel.value = d.guilds[0].id;
    loadWiki();
    loadExamples();
  }
}

async function loadWiki() {
  const gid = document.getElementById('wiki-guild-select').value;
  if (!gid) return;
  _wikiGuildId = gid;
  const r = await fetch('/api/wiki?guild_id=' + gid);
  const d = await r.json();
  if (!d.ok) { alert('Error: ' + d.error); return; }
  _wikiChunks = d.chunks;
  document.getElementById('wiki-search').value = '';
  renderWiki(_wikiChunks);
}

function filterWiki() {
  const q = document.getElementById('wiki-search').value.toLowerCase();
  renderWiki(q ? _wikiChunks.filter(c => c.heading.toLowerCase().includes(q)) : _wikiChunks);
}

function renderWiki(chunks) {
  const wrap = document.getElementById('wiki-wrap');
  document.getElementById('wiki-count').textContent = chunks.length + '개 항목';
  if (!chunks.length) {
    wrap.innerHTML = '<div class="empty">항목이 없습니다</div>'; return;
  }
  const rows = chunks.map(c => {
    const preview = escHtml((c.content || '').slice(0, 100).replace(/\\n/g, ' '));
    const srcCls = c.source === 'history' ? 'wiki-src-history' : 'wiki-src-summary';
    const srcLabel = c.source === 'history' ? '과거학습' : '대화요약';
    return `<tr>
      <td style="min-width:120px"><strong>${escHtml(c.heading)}</strong></td>
      <td style="color:#aaa;max-width:300px;word-break:break-word">${preview}${c.content && c.content.length > 100 ? '…' : ''}</td>
      <td><span class="${srcCls}">${srcLabel}</span></td>
      <td style="white-space:nowrap;color:#888">${fmt_ts(c.created_at)}</td>
      <td style="white-space:nowrap">
        <button class="btn btn-blue" style="margin-right:4px" onclick="openWikiModal(${JSON.stringify(c.id)},${JSON.stringify(c.heading)},${JSON.stringify(c.content)})">편집</button>
        <button class="btn btn-red" onclick="deleteWiki(${JSON.stringify(c.id)})">삭제</button>
      </td>
    </tr>`;
  }).join('');
  wrap.innerHTML = `<div style="overflow-x:auto"><table><thead><tr><th>제목</th><th>내용 미리보기</th><th>출처</th><th>생성일</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function openWikiModal(id, heading, content) {
  _wikiEditId = id;
  document.getElementById('wm-heading').value = heading;
  document.getElementById('wm-content').value = content;
  document.getElementById('wiki-modal').classList.add('show');
}

function closeWikiModal() {
  document.getElementById('wiki-modal').classList.remove('show');
  _wikiEditId = null;
}

async function submitWikiEdit() {
  const heading = document.getElementById('wm-heading').value.trim();
  const content = document.getElementById('wm-content').value.trim();
  if (!heading || !content) { alert('제목과 내용을 모두 입력하세요'); return; }
  const r = await fetch('/api/wiki/' + encodeURIComponent(_wikiEditId) + '?guild_id=' + _wikiGuildId, {
    method: 'PUT',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({heading, content}),
  });
  const d = await r.json();
  if (!d.ok) { alert('Error: ' + d.error); return; }
  closeWikiModal();
  await loadWiki();
}

async function deleteWiki(chunkId) {
  if (!confirm('이 Wiki 항목을 삭제하시겠습니까?')) return;
  const r = await fetch('/api/wiki/' + encodeURIComponent(chunkId) + '?guild_id=' + _wikiGuildId, {method: 'DELETE'});
  const d = await r.json();
  if (!d.ok) { alert('Error: ' + d.error); return; }
  await loadWiki();
}
</script>
</body>
</html>"""


def _json_response(data: Any, status: int = 200) -> aiohttp.web.Response:
    return aiohttp.web.Response(
        text=json.dumps(data, ensure_ascii=False),
        content_type="application/json",
        status=status,
    )


# How many of the most recent decisions.log lines to scan for the stats
# panel. Bounds the cost of re-reading the file on every poll instead of
# tracking an incremental offset — the log is small enough for a friends
# server that this is not worth the extra state.
_DECISION_STATS_MAX_LINES = 5000


def _percentile(sorted_values: list[int], fraction: float) -> int | None:
    if not sorted_values:
        return None
    index = min(len(sorted_values) - 1, int(len(sorted_values) * fraction))
    return sorted_values[index]


def aggregate_decision_log_lines(lines: list[str]) -> dict[str, Any]:
    """Pure aggregation over raw decisions.log JSON lines, split out from
    the HTTP handler so it's testable without an aiohttp request."""
    gate_reasons: dict[str, int] = {}
    judge_verdicts: dict[str, int] = {}
    judge_latencies: list[int] = []
    reply_sent = 0
    reply_total = 0
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("event")
        if kind == "gate":
            reason = str(event.get("reason", "unknown"))
            gate_reasons[reason] = gate_reasons.get(reason, 0) + 1
        elif kind == "judge":
            verdict = str(event.get("verdict", "unknown"))
            judge_verdicts[verdict] = judge_verdicts.get(verdict, 0) + 1
            latency = event.get("latency_ms")
            if isinstance(latency, (int, float)):
                judge_latencies.append(int(latency))
        elif kind == "reply":
            reply_total += 1
            if event.get("sent"):
                reply_sent += 1
    judge_latencies.sort()
    return {
        "lines_scanned": len(lines),
        "gate_reasons": gate_reasons,
        "judge_verdicts": judge_verdicts,
        "judge_latency_p50_ms": _percentile(judge_latencies, 0.50),
        "judge_latency_p95_ms": _percentile(judge_latencies, 0.95),
        "reply_sent": reply_sent,
        "reply_total": reply_total,
    }


class DashboardServer:
    def __init__(self, bot: HixbotClient) -> None:
        self._bot = bot
        self._app = aiohttp.web.Application()
        self._runner: aiohttp.web.AppRunner | None = None
        self._site: aiohttp.web.TCPSite | None = None
        self._setup_routes()

    def _setup_routes(self) -> None:
        self._app.router.add_get("/", self.handle_index)
        self._app.router.add_get("/api/health", self.handle_health)
        self._app.router.add_get("/api/learn-jobs", self.handle_learn_jobs)
        self._app.router.add_post("/api/learn-jobs/{guild_id}/stop", self.handle_learn_stop)
        self._app.router.add_get("/api/persona", self.handle_persona)
        self._app.router.add_post("/api/persona/reset", self.handle_persona_reset)
        self._app.router.add_get("/api/channel-policies", self.handle_channel_policies)
        self._app.router.add_get("/api/mutes", self.handle_mutes)
        self._app.router.add_post("/api/mutes", self.handle_mutes_add)
        self._app.router.add_delete("/api/mutes/{mute_id}", self.handle_mutes_delete)
        self._app.router.add_get("/api/audit-log", self.handle_audit_log)
        self._app.router.add_get("/api/config", self.handle_config)
        self._app.router.add_get("/api/guilds", self.handle_guilds)
        self._app.router.add_get("/api/wiki/search", self.handle_wiki_search)
        self._app.router.add_get("/api/wiki", self.handle_wiki_list)
        self._app.router.add_delete("/api/wiki/{chunk_id}", self.handle_wiki_delete)
        self._app.router.add_put("/api/wiki/{chunk_id}", self.handle_wiki_edit)
        self._app.router.add_put("/api/persona", self.handle_persona_update)
        self._app.router.add_get("/api/tone", self.handle_tone)
        self._app.router.add_put("/api/tone", self.handle_tone_update)
        self._app.router.add_post("/api/tone/reset", self.handle_tone_reset)
        self._app.router.add_get("/api/examples", self.handle_examples)
        self._app.router.add_post("/api/examples/{message_id}/approve", self.handle_examples_approve)
        self._app.router.add_post("/api/examples/{message_id}/revoke", self.handle_examples_revoke)
        self._app.router.add_get("/api/decision-stats", self.handle_decision_stats)

    async def start(self, host: str, port: int) -> None:
        self._runner = aiohttp.web.AppRunner(self._app, handle_signals=False)
        await self._runner.setup()
        self._site = aiohttp.web.TCPSite(self._runner, host, port)
        await self._site.start()

    async def stop(self) -> None:
        if self._runner is not None:
            await self._runner.cleanup()

    async def handle_index(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        return aiohttp.web.Response(text=_HTML, content_type="text/html")

    async def handle_health(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        bot = self._bot
        discord_ok = bot.is_ready()
        discord_detail = str(bot.user) if bot.user is not None else "connecting..."

        results = await asyncio.gather(
            bot.chat.component_health(),
            bot.embeddings.health(),
            bot.retriever.health(),
            return_exceptions=True,
        )

        chat_healths, embed_health, qdrant_health = results

        data: dict[str, dict] = {
            "discord": {"ok": discord_ok, "detail": discord_detail},
        }

        if isinstance(chat_healths, Exception):
            data["llm"] = {"ok": False, "detail": str(chat_healths)}
        else:
            for h in chat_healths:
                data[h.name] = {"ok": h.ok, "detail": h.detail}

        if isinstance(embed_health, Exception):
            data["embeddings"] = {"ok": False, "detail": str(embed_health)}
        else:
            data[embed_health.name] = {"ok": embed_health.ok, "detail": embed_health.detail}

        if isinstance(qdrant_health, Exception):
            data["qdrant"] = {"ok": False, "detail": str(qdrant_health)}
        else:
            data[qdrant_health.name] = {"ok": qdrant_health.ok, "detail": qdrant_health.detail}

        return _json_response(data)

    async def handle_learn_jobs(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        jobs = self._bot.store.list_learn_jobs()
        result = []
        for job in jobs:
            channel_count, completed_count, last_cursor = self._bot.store.learn_progress_stats(
                job.guild_id
            )
            task = self._bot._learn_tasks.get(job.guild_id)
            task_alive = task is not None and not task.done()
            result.append({
                "guild_id": job.guild_id,
                "status": job.status,
                "current_channel_id": job.current_channel_id,
                "processed_messages": job.processed_messages,
                "wiki_summaries": job.wiki_summaries,
                "skipped_channels": job.skipped_channels,
                "last_error": job.last_error,
                "started_at": job.started_at,
                "stopped_at": job.stopped_at,
                "completed_at": job.completed_at,
                "updated_at": job.updated_at,
                "task_alive": task_alive,
                "channel_count": channel_count,
                "completed_count": completed_count,
                "last_cursor": last_cursor,
            })
        return _json_response({"jobs": result})

    async def handle_learn_stop(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        try:
            guild_id = int(request.match_info["guild_id"])
        except (KeyError, ValueError):
            return _json_response({"ok": False, "error": "invalid guild_id"}, 400)
        job = self._bot.store.request_learn_stop(guild_id)
        if job is None:
            return _json_response({"ok": False, "error": "no active job"}, 409)
        return _json_response({"ok": True, "status": job.status})

    async def handle_persona(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        profile = self._bot.store.get_persona_profile()
        if profile is None:
            return _json_response({"profile_markdown": None, "message_count": 0, "updated_at": None})
        return _json_response({
            "profile_markdown": profile.profile_markdown,
            "message_count": profile.message_count,
            "updated_at": profile.updated_at,
        })

    async def handle_persona_reset(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        deleted = self._bot.store.reset_persona_profile()
        return _json_response({"ok": True, "deleted": deleted})

    async def handle_channel_policies(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guild_id_str = request.rel_url.query.get("guild_id")
        guild_id = int(guild_id_str) if guild_id_str else None
        rows = self._bot.store.list_channel_policies(guild_id)
        return _json_response({"policies": rows})

    async def handle_mutes(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guild_id_str = request.rel_url.query.get("guild_id")
        guild_id = int(guild_id_str) if guild_id_str else None
        rows = self._bot.store.list_mutes(guild_id)
        return _json_response({"mutes": rows})

    async def handle_mutes_add(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        try:
            body = await request.json()
            guild_id = int(body["guild_id"])
            channel_id_raw = body.get("channel_id")
            channel_id = int(channel_id_raw) if channel_id_raw is not None else None
            duration_minutes = int(body.get("duration_minutes", 30))
        except Exception as exc:
            return _json_response({"ok": False, "error": f"bad request: {exc}"}, 400)

        if duration_minutes < 1 or duration_minutes > 1440:
            return _json_response({"ok": False, "error": "duration_minutes must be 1-1440"}, 400)

        expires_at = now_ts() + duration_minutes * 60
        mute_id = self._bot.store.add_mute(guild_id, channel_id, duration_minutes * 60)
        return _json_response({"ok": True, "id": mute_id, "expires_at": expires_at})

    async def handle_mutes_delete(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        try:
            mute_id = int(request.match_info["mute_id"])
        except (KeyError, ValueError):
            return _json_response({"ok": False, "error": "invalid mute_id"}, 400)
        deleted = self._bot.store.delete_mute(mute_id)
        if not deleted:
            return _json_response({"ok": False, "error": "not found"}, 404)
        return _json_response({"ok": True})

    async def handle_audit_log(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guild_id_str = request.rel_url.query.get("guild_id")
        guild_id = int(guild_id_str) if guild_id_str else None
        limit_str = request.rel_url.query.get("limit", "50")
        try:
            limit = max(1, min(200, int(limit_str)))
        except ValueError:
            limit = 50
        entries = self._bot.store.list_audit_log(guild_id, limit)
        return _json_response({"entries": entries})

    async def handle_config(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        s = self._bot.settings
        return _json_response({
            "primary_provider": s.primary_provider,
            "fallback_provider": s.fallback_provider,
            "ollama_base_url": s.ollama_base_url,
            "ollama_chat_model": s.ollama_chat_model,
            "ollama_embed_model": s.ollama_embed_model,
            "gemini_model": s.gemini_model,
            "qdrant_url": s.qdrant_url,
            "qdrant_collection_prefix": s.qdrant_collection_prefix,
            "data_dir": str(s.data_dir),
            "message_ttl_seconds": s.message_ttl_seconds,
            "summary_interval_seconds": s.summary_interval_seconds,
            "min_summary_messages": s.min_summary_messages,
            "max_context_messages": s.max_context_messages,
            "default_reply_cooldown_seconds": s.default_reply_cooldown_seconds,
            "max_response_chars": s.max_response_chars,
            "response_context_window_seconds": s.response_context_window_seconds,
            "response_context_min_messages": s.response_context_min_messages,
            "response_context_min_authors": s.response_context_min_authors,
            "response_judge_max_context_messages": s.response_judge_max_context_messages,
            "learn_batch_messages": s.learn_batch_messages,
            "learn_sleep_seconds": s.learn_sleep_seconds,
            "learn_history_ttl_seconds": s.learn_history_ttl_seconds,
            "dashboard_enabled": s.dashboard_enabled,
            "dashboard_host": s.dashboard_host,
            "dashboard_port": s.dashboard_port,
            "discord_guild_ids": list(s.discord_guild_ids),
            "bot_owner_ids": list(s.bot_owner_ids),
        })

    async def handle_guilds(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guilds = [{"id": str(g.id), "name": g.name} for g in self._bot.guilds]
        return _json_response({"guilds": guilds})

    async def handle_wiki_search(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guild_id_str = request.rel_url.query.get("guild_id")
        query = request.rel_url.query.get("q", "").strip()
        if not guild_id_str:
            return _json_response({"ok": False, "error": "guild_id required"}, 400)
        if not query:
            return _json_response({"ok": False, "error": "q required"}, 400)
        try:
            guild_id = int(guild_id_str)
            limit = max(1, min(20, int(request.rel_url.query.get("limit", "5"))))
        except ValueError:
            return _json_response({"ok": False, "error": "invalid parameter"}, 400)
        try:
            vector = await self._bot.embeddings.embed(query)
            results = await self._bot.retriever.search(guild_id, vector, limit=limit)
        except Exception as exc:
            return _json_response({"ok": False, "error": str(exc)}, 500)
        return _json_response({
            "ok": True,
            "results": [
                {"heading": r.chunk.heading, "text": r.chunk.text, "score": r.score}
                for r in results
            ],
        })

    async def handle_wiki_list(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guild_id_str = request.rel_url.query.get("guild_id")
        if not guild_id_str:
            return _json_response({"ok": False, "error": "guild_id required"}, 400)
        try:
            guild_id = int(guild_id_str)
        except ValueError:
            return _json_response({"ok": False, "error": "invalid guild_id"}, 400)
        chunks = self._bot.store.list_wiki_chunks(guild_id)
        return _json_response({"ok": True, "chunks": chunks})

    async def handle_wiki_delete(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        chunk_id = request.match_info["chunk_id"]
        guild_id_str = request.rel_url.query.get("guild_id")
        if not guild_id_str:
            return _json_response({"ok": False, "error": "guild_id required"}, 400)
        try:
            guild_id = int(guild_id_str)
        except ValueError:
            return _json_response({"ok": False, "error": "invalid guild_id"}, 400)
        deleted = self._bot.store.delete_wiki_chunk_by_id(chunk_id)
        if not deleted:
            return _json_response({"ok": False, "error": "chunk not found"}, 404)
        try:
            await self._bot.retriever.delete_points(guild_id, [chunk_id])
        except Exception as exc:
            LOGGER.warning("Qdrant delete_points failed for chunk %s: %s", chunk_id, exc)
        return _json_response({"ok": True})

    async def handle_wiki_edit(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        old_chunk_id = request.match_info["chunk_id"]
        guild_id_str = request.rel_url.query.get("guild_id")
        if not guild_id_str:
            return _json_response({"ok": False, "error": "guild_id required"}, 400)
        try:
            guild_id = int(guild_id_str)
        except ValueError:
            return _json_response({"ok": False, "error": "invalid guild_id"}, 400)
        try:
            body = await request.json()
            new_heading = str(body["heading"]).strip()
            new_content = str(body["content"]).strip()
        except Exception as exc:
            return _json_response({"ok": False, "error": f"bad request: {exc}"}, 400)
        if not new_heading or not new_content:
            return _json_response({"ok": False, "error": "heading and content must not be empty"}, 400)
        existing = self._bot.store.list_wiki_chunks(guild_id)
        old_row = next((c for c in existing if c["id"] == old_chunk_id), None)
        if old_row is None:
            return _json_response({"ok": False, "error": "chunk not found"}, 404)
        new_id = hashlib.sha256(
            f"{guild_id}\n{new_heading}\n{new_content}".encode("utf-8")
        ).hexdigest()[:32]
        self._bot.store.delete_wiki_chunk_by_id(old_chunk_id)
        self._bot.store.add_wiki_chunks([{
            "id": new_id,
            "guild_id": guild_id,
            "heading": new_heading,
            "content": new_content,
            "source": old_row["source"],
            "channel_ids": old_row["channel_ids"],
            "message_count": old_row.get("message_count"),
            "period_start": old_row.get("period_start"),
            "period_end": old_row.get("period_end"),
            "created_at": old_row["created_at"],
        }])
        new_chunk = WikiChunk(id=new_id, guild_id=guild_id, heading=new_heading, text=new_content, path="")
        try:
            await self._bot.retriever.delete_points(guild_id, [old_chunk_id])
            await self._bot.indexer.index_chunk(new_chunk)
        except Exception as exc:
            LOGGER.warning("Qdrant update failed for chunk %s -> %s: %s", old_chunk_id, new_id, exc)
        return _json_response({"ok": True, "new_id": new_id})

    async def handle_persona_update(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        try:
            body = await request.json()
            profile_markdown = str(body["profile_markdown"]).strip()
        except Exception as exc:
            return _json_response({"ok": False, "error": f"bad request: {exc}"}, 400)
        if not profile_markdown:
            return _json_response({"ok": False, "error": "profile_markdown must not be empty"}, 400)
        try:
            profile = self._bot.store.save_persona_profile(profile_markdown, message_count_delta=0)
        except ValueError as exc:
            return _json_response({"ok": False, "error": str(exc)}, 400)
        return _json_response({"ok": True, "message_count": profile.message_count, "updated_at": profile.updated_at})

    async def handle_tone(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        profile = self._bot.store.get_tone_profile()
        return _json_response({
            "tone_markdown": profile.tone_markdown if profile else None,
            "updated_at": profile.updated_at if profile else None,
            "tone_learning_enabled": self._bot.settings.tone_learning_enabled,
        })

    async def handle_tone_update(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        try:
            body = await request.json()
            tone_markdown = str(body["tone_markdown"]).strip()
        except Exception as exc:
            return _json_response({"ok": False, "error": f"bad request: {exc}"}, 400)
        if not tone_markdown:
            return _json_response({"ok": False, "error": "tone_markdown must not be empty"}, 400)
        try:
            profile = self._bot.store.save_tone_profile(tone_markdown, source="manual")
        except ValueError as exc:
            return _json_response({"ok": False, "error": str(exc)}, 400)
        return _json_response({"ok": True, "updated_at": profile.updated_at})

    async def handle_tone_reset(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        deleted = self._bot.store.reset_tone_profile()
        return _json_response({"ok": True, "deleted": deleted})

    @staticmethod
    def _example_dict(record: BotMessageRecord) -> dict[str, Any]:
        return {
            "message_id": record.message_id,
            "trigger_author_name": record.trigger_author_name,
            "trigger_content": record.trigger_content,
            "reply_content": record.reply_content,
            "reaction_count": record.reaction_count,
            "created_at": record.created_at,
        }

    async def handle_examples(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guild_id_str = request.rel_url.query.get("guild_id")
        if not guild_id_str:
            return _json_response({"ok": False, "error": "guild_id required"}, 400)
        try:
            guild_id = int(guild_id_str)
        except ValueError:
            return _json_response({"ok": False, "error": "invalid guild_id"}, 400)
        candidates = self._bot.store.list_bot_message_candidates(guild_id=guild_id, limit=20)
        approved = self._bot.store.list_approved_examples(guild_id=guild_id, limit=20)
        return _json_response({
            "ok": True,
            "candidates": [self._example_dict(r) for r in candidates],
            "approved": [self._example_dict(r) for r in approved],
        })

    async def handle_examples_approve(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guild_id_str = request.rel_url.query.get("guild_id")
        if not guild_id_str:
            return _json_response({"ok": False, "error": "guild_id required"}, 400)
        try:
            guild_id = int(guild_id_str)
            message_id = int(request.match_info["message_id"])
        except ValueError:
            return _json_response({"ok": False, "error": "invalid id"}, 400)
        approved = self._bot.store.approve_bot_message_example(message_id, guild_id=guild_id)
        if not approved:
            return _json_response({"ok": False, "error": "not found"}, 404)
        return _json_response({"ok": True})

    async def handle_examples_revoke(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        guild_id_str = request.rel_url.query.get("guild_id")
        if not guild_id_str:
            return _json_response({"ok": False, "error": "guild_id required"}, 400)
        try:
            guild_id = int(guild_id_str)
            message_id = int(request.match_info["message_id"])
        except ValueError:
            return _json_response({"ok": False, "error": "invalid id"}, 400)
        revoked = self._bot.store.revoke_bot_message_example(message_id, guild_id=guild_id)
        if not revoked:
            return _json_response({"ok": False, "error": "not found"}, 404)
        return _json_response({"ok": True})

    async def handle_decision_stats(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        path = self._bot.settings.decision_log_path
        lines: list[str] = []
        if path.exists():
            lines = path.read_text(encoding="utf-8").splitlines()[-_DECISION_STATS_MAX_LINES:]
        return _json_response(aggregate_decision_log_lines(lines))
