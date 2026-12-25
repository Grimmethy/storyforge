'use strict';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));
// The one fetch helper: JSON in, JSON out, server error text surfaced (no raw fetch elsewhere).
async function api(path, body) {
  const init = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
  const r = await fetch(path, init);
  let j = null; try { j = await r.json(); } catch (e) { /* non-JSON error page */ }
  if (!r.ok) throw new Error((j && j.error) || r.statusText || 'HTTP ' + r.status);
  return j;
}
let STORY = null, SHOTS = [], busy = false;

async function loadStories() {
  const list = await api('/api/stories');
  $('story').innerHTML = list.map(s => `<option value="${esc(s.id)}">${esc(s.title)}</option>`).join('');
  if (list.length) await pickStory();
  else $('shots').innerHTML = '<p class="muted">No stories yet: add stories/&lt;id&gt;.json.</p>';
}
async function pickStory() {
  STORY = await api('/api/stories/' + $('story').value);
  $('cast').innerHTML = Object.keys(STORY.casts).flatMap(c => [[c, `cast: ${c}`], [c + '-layered', `cast: ${c} (layered)`]])
    .map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('');
  await refresh();
}
async function refresh() {
  const j = await api(`/api/stories/${STORY.id}/shots?cast=${encodeURIComponent($('cast').value)}`);
  SHOTS = j.shots;
  const c = j.counts, n = SHOTS.length;
  $('summary').textContent = `${n} shots, ${j.total_duration_s}s · ${c.approved || 0} approved, ${c.rendered || 0} to review, ${c.rejected || 0} rejected, ${c.pending || 0} not rendered`;
  const groups = [];
  for (const s of SHOTS) {
    const key = s.act === 'loop' ? 'Day ' + s.day : s.act;
    let g = groups[groups.length - 1];
    if (!g || g.key !== key) { g = {key, shots: []}; groups.push(g); }
    g.shots.push(s);
  }
  $('shots').innerHTML = groups.map(g => `<h2 class="group">${esc(g.key)}</h2><div class="grid">${g.shots.map(card).join('')}</div>`).join('');
  document.querySelectorAll('[data-act]').forEach(b => b.onclick = voidPromise(e => { e.stopPropagation(); return act(b.dataset.shot, b.dataset.act); }));
  document.querySelectorAll('.img[data-view]').forEach(el => el.onclick = () => view(el.dataset.view));
}
function card(s) {
  const url = `/api/stories/${STORY.id}/shots/${$('cast').value}/${s.id}/image`;
  const chars = s.characters.map(c => `<span class="chip">${esc(c.character.replace(/_/g, ' '))}</span>${c.condition ? `<span class="chip cond">${esc(c.condition)}</span>` : ''}`).join('');
  const btn = (a, label) => `<button class="small" data-shot="${esc(s.id)}" data-act="${a}">${label}</button>`;
  return `<div class="shot st-${s.status}"><div class="img" ${s.image ? `data-view="${esc(s.id)}"` : ''}>${s.image ? `<img loading="lazy" src="${url}?v=${s.status}${Date.now() % 100000}">` : 'not rendered'}</div>
    <div class="meta"><b>${esc(s.id)}</b> <span class="muted">${s.duration_s}s · ${esc(s.status)}</span><div class="chips">${chars}</div><div class="muted">${esc(s.setting)}</div>${s.note ? `<div class="muted">note: ${esc(s.note)}</div>` : ''}</div>
    <div class="actions">${btn('render', s.image ? 'Re-render' : 'Render')}${s.image ? btn('approve', 'Approve') + btn('reject', 'Reject') : ''}</div></div>`;
}
function view(id) {
  const s = SHOTS.find(x => x.id === id);
  $('viewerImg').src = `/api/stories/${STORY.id}/shots/${$('cast').value}/${id}/image?v=${Date.now()}`;
  $('viewerCap').textContent = `${id} · ${s.setting}`; $('viewer').hidden = false;
}
$('viewer').onclick = () => { $('viewer').hidden = true; };

async function watch(jid) {
  for (;;) {
    const j = await api('/api/jobs/' + jid);
    $('jobstatus').textContent = j.status === 'done' ? '' : `rendering ${j.done.length + Object.keys(j.failed).length}/${j.queued.length}${j.current ? ' · ' + j.current : ''}`;
    await refresh();
    if (j.status === 'done') return j;
    await sleep(4000);
  }
}
async function renderShots(shots, redo) {
  if (busy) return;
  busy = true; $('renderMissing').disabled = true;
  try {
    const {job_id, queued} = await api(`/api/stories/${STORY.id}/render`, {cast: $('cast').value, shots, redo});
    if (!queued.length) { $('jobstatus').textContent = 'nothing to render'; return; }
    const j = await watch(job_id);
    const bad = Object.entries(j.failed);
    if (bad.length) alert(`${bad.length} shot(s) failed. First: ${bad[0][0]}: ${bad[0][1]}\n(PromptForge and ComfyUI must be running.)`);
  } catch (e) { alert('Render failed: ' + e.message); }
  finally { busy = false; $('renderMissing').disabled = false; $('jobstatus').textContent = ''; voidCall(refresh()); }
}
async function act(shot, action) {
  if (action === 'render') return renderShots([shot], true);
  try { await api(`/api/stories/${STORY.id}/shots/${$('cast').value}/${shot}/${action}`, {}); } catch (e) { alert(e.message); }
  await refresh();
}
$('renderMissing').onclick = voidPromise(() => renderShots(null, false));
$('story').onchange = voidPromise(pickStory);
$('cast').onchange = voidPromise(refresh);

async function about() {
  const [cfg, backlog] = await Promise.all([api('/api/storyforge/config'), api('/api/backlog')]);
  $('tagline').textContent = cfg.tagline; $('role').textContent = cfg.role;
  $('consumes').textContent = cfg.consumes; $('consumed_by').textContent = cfg.consumed_by;
  $('routes').innerHTML = (cfg.routes || []).map(r => `<tr><td><code>${esc(r.method)} ${esc(r.path)}</code></td><td>${esc(r.desc)}</td></tr>`).join('');
  $('deps').innerHTML = (cfg.deps || []).map(d => `<li>${esc(d)}</li>`).join('');
  $('risks').innerHTML = (cfg.risks || []).map(d => `<li>${esc(d)}</li>`).join('');
  $('backlog').innerHTML = backlog.map(s => `<h3>${esc(s.section)}</h3><ul>${s.items.map(i => `<li class="${i.done ? 'done' : ''}">${i.done ? '&#9745;' : '&#9744;'} ${esc(i.text)}</li>`).join('')}</ul>`).join('') || '<span class="muted">Docs/BACKLOG.md not found.</span>';
}
loadStories().catch(e => { $('shots').innerHTML = `<p class="muted">${esc(e.message)}</p>`; });
voidCall(about());
