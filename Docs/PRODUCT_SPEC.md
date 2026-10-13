# StoryForge -- PRODUCT_SPEC (v0.1, stub)

Story -> ordered shots with a consistent cast and setting, rendered through PromptForge.

**Status:** v0.2: story/shot model, role-based casting, loop expansion, render loop through PromptForge, review gate and a story/shot UI are built (see below). Video, sound and assembly are other forges.
**Roadmap position:** Phase 4 (AdForge roadmap) -- see `SecondBrain/Projects/promptforge-ecosystem.md` (section 4) and `SecondBrain/Projects/adforge-project-status-and-backlog.md`.
**Port:** 7437 (127.0.0.1 only).

## Purpose
Owns the story / shot / sequence concept that PromptForge deliberately does not. Breaks a story into ordered shots, holds the cast and setting consistent across them, calls PromptForge `/api/generate` once per shot, and writes results into the SecondBrain vault.

## Contract (built)
| Route | What it does |
|---|---|
| `GET/POST /api/stories` | list stories; save one (validated) |
| `GET /api/stories/<id>` | the story definition |
| `GET /api/stories/<id>/shots?cast=` | expanded shot list for a cast, with review status and totals |
| `POST /api/stories/<id>/render` | `{cast, shots?, redo?}` render shots one at a time through PromptForge, returns `{job_id}` |
| `GET /api/jobs/<id>` | render progress |
| `POST /api/stories/<id>/shots/<cast>/<shot>/approve\|reject\|reset` | human review gate |

## Model
Stories are authored against ROLES and rendered per CAST (`goat`, `human`): each role binds to a CharacterForge character `<archetype>_<form>` (or an explicit binding). A story has a `loop` (beats repeated per day, seed fixed per beat so the composition repeats, a linear condition ramp over CharacterForge's ladder, `day_plan` to drop beats or shorten a day) and `acts` (explicit shots with a condition per role). At most two characters per shot (PromptForge limit). Output: `StoryImages/<story>/<cast>/<shot>.png` + `.md` sidecar + `state.json` (override with `STORYFORGE_OUT`).

## Connections
- **Consumes:** PromptForge `/api/generate`; characters from CharacterForge by slug (default outfits read from its API)
- **Consumed by:** AdForge and ScriptForge (instead of a lite inline sequencer); may call VideoForge to animate a shot or sequence
- Connects to siblings **only over HTTP**; no shared code.

## Needs before it works
- PromptForge reachable on :7430
- CharacterForge on :7433 (characters and condition ladders), ComfyUI up for PromptForge

## Risks and standing constraints
- Cast consistency across shots is the hard part; PromptForge regional prompting does not carry to video.
- Writes into the user's SecondBrain vault; must only write under StoryImages/.
- Human-in-the-loop on publish, always: nothing here posts to the business account; PostForge owns publishing and its approve gate.

## Out of scope
Generating images itself. Video generation. Posting.

## Agent Manager integration
- `plugins.json` entry (key `storyforge`, group `Forges`, lazy-started process `./.venv/bin/python server/app.py`, health `/api/health`).
- `register.js` is a documented no-op; the dashboard tab is `ui/storyforge-tab.js`.
- The tab's "What to work on" panel reads `Docs/BACKLOG.md`.
