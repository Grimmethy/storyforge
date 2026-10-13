'use strict';

// StoryForge dashboard tab (manifest-driven, docs/PLUGIN_API.md in agent-manager). plugins.json entry:
//
//   "tab": { "key": "storyforge", "label": "📖 StoryForge", "kind": "script",
//            "script": "ui/storyforge-tab.js", "group": "Forges" }
//
// No `replaces`: there is no hardcoded core tab of this name. Asks core to lazy-start the local server
// (POST /api/plugins/storyforge/ensure-started), then embeds it as an iframe, reusing the element across
// the 5s dashboard re-render cycle.
registerPluginTabRenderer('storyforge', async function renderStoryForgeTab() {
  const main = document.getElementById('main');
  const url = 'http://' + location.hostname + ':7437/';
  if (main.querySelector('iframe.storyforge-frame') || main.querySelector('[data-storyforge-starting]')) return;
  main.innerHTML = '<div data-storyforge-starting style="padding:16px;color:var(--muted,#9a9aa2)">Starting the StoryForge server...</div>';
  let ok = false, why = '';
  try {
    const r = await fetch('/api/plugins/storyforge/ensure-started', { method: 'POST' });
    const j = await r.json().catch(() => ({}));
    ok = r.ok && j.healthy !== false; why = r.ok ? 'the server did not become healthy in time' : (j.error || r.status);
  } catch (e) { why = String(e); }
  if (!ok) {
    main.innerHTML = `<div style="padding:16px"><strong>StoryForge server did not start</strong><p>${escapeAttr(String(why))}</p><p>Start it by hand: <code>cd <repos>/storyforge &amp;&amp; ./run.sh</code></p></div>`;
    return;
  }
  main.innerHTML = `<iframe class="viz storyforge-frame" src="${escapeAttr(url)}" style="width:100%;height:calc(100vh - 120px);border:2px solid var(--border);border-radius:8px"></iframe>`;
});
