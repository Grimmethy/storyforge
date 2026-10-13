# StoryForge -- PRODUCT_SPEC (v0.1, stub)

Story -> ordered shots with a consistent cast and setting, rendered through PromptForge.

**Status:** STUB. The repo, Flask server, dashboard tab and ports exist so the plugin is visible and its backlog is tracked in Agent Manager. None of the routes below are built.
**Roadmap position:** Phase 4 (AdForge roadmap) -- see `SecondBrain/Projects/promptforge-ecosystem.md` (section 4) and `SecondBrain/Projects/adforge-project-status-and-backlog.md`.
**Port:** 7437 (127.0.0.1 only).

## Purpose
Owns the story / shot / sequence concept that PromptForge deliberately does not. Breaks a story into ordered shots, holds the cast and setting consistent across them, calls PromptForge `/api/generate` once per shot, and writes results into the SecondBrain vault.

## Planned contract
| Route | What it will do |
|---|---|
| `POST /api/story` | story outline + cast -> shot sequence |
| `POST /api/story/<id>/render` | render every shot through PromptForge |
| `GET /api/stories` | story selector data |

Until built, each returns `501 {"error": "not built yet"}`.

## Connections
- **Consumes:** PromptForge `/api/generate`; character definitions in `SECOND_BRAIN_DIR/Characters/*.md` (read-only, CharacterForge is the store)
- **Consumed by:** AdForge and ScriptForge (instead of a lite inline sequencer); may call VideoForge to animate a shot or sequence
- Connects to siblings **only over HTTP**; no shared code.

## Needs before it works
- PromptForge reachable on :7430
- SECOND_BRAIN_DIR with Characters/ and a writable StoryImages/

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
