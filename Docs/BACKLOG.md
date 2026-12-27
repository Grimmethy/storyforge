# StoryForge backlog

Shown in the dashboard tab. `- [ ]` open, `- [x]` done. Edit this file; the tab re-reads it on every load.

## Needs you
- [x] Stories are not only for ads (decided 2026-10-13: StoryForge sequences non-ad work)
- [ ] Pose library: more two-person poses (arguing, carrying together, fleeing) and one-person poses to pin single-character composition across the loop days

## Next build
- [ ] Pin the pose per beat (ControlNet) so the composition really repeats; seeds alone only roughly repeat it
- [x] Story and shot data model (`server/core/story.py`)
- [ ] Cast/setting consistency: seed and prompt-fragment strategy per character
- [x] Render loop calling PromptForge per shot
- [x] Write `StoryImages/<story>/<shot>.png` plus `.md` sidecar (prompt, seed, model, [[Character]] wikilinks)
- [x] Story-selector UI
- [ ] Hand a sequence to VideoForge for animation

## Done
- [x] 2026-10-14: a shot (or beat) may name a SceneForge scene via `scene` (string, or per-cast object). Rendering such a shot fetches `SCENEFORGE_URL/api/scenes/<id>/export` (default http://localhost:7439), resizes to the story's style size and saves it — PromptForge is never called; the sidecar records the scene id and URL, and a down/404/non-image SceneForge fails only that shot (`server/core/story.py` validate+expand, `server/core/render.py` render_scene)
- [x] Stub repo, tab and ports reserved


## Layered rendering (2026-10-13)
- Cast `<cast>-layered` draws a shot as layers (server/core/layers.py): one backdrop per location, one cut-out sprite per character (rembg isnet-anime, model in .models), composited with ground line, contact shadow and tint. Layers cached in StoryImages/<story>/_layers. Beats opt in with `parts` (per-role action), `layout` (x/h/flip), `part_poses` (stand|cower|arm_up|none). Shots with 2+ roles and no `parts` fall back to single pass.
