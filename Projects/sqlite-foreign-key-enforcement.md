---
folder: Projects
file: sqlite-foreign-key-enforcement.md
belongsToProject: storyforge
actionable: true
relatedNotes:
  - silent-failure-error-swallow
  - 2026-11-17-silent-failure-design-trade-off
---

# SQLite foreign key enforcement

## Hazard

If StoryForge uses SQLite with multiple connection engines (for example one for reads and one for writes) and does not consistently set `PRAGMA foreign_keys = ON`, cascade deletes and referential integrity checks may silently fail, allowing orphaned rows. This is a correctness hazard if any code path opens a connection without the pragma.

## Condition

The guard applies when StoryForge adopts SQLite. It is not active today.

## Current state

The StoryForge repo (`/workspace/GitHub/storyforge`) has no SQLite. Searches for `foreign_keys`, `PRAGMA`, `sqlite`, `ON DELETE`, `CREATE TABLE`, and `database` returned nothing. Persistence is JSON files under `stories/`. The UI file `ui/storyforge-tab.js` has no database code.

Not read: `server/app.py`, `server/core/`, and `requirements.txt`. Whether a database library is present there is assumed absent and still needs verifying.

## Guard for when SQLite is introduced

Every connection-opening path must set `PRAGMA foreign_keys = ON` in one shared connection factory. That factory does not exist yet, so this note does not name one. Confirm when adoption happens.

## Related notes

The `relatedNotes` targets `silent-failure-error-swallow` and `2026-11-17-silent-failure-design-trade-off` were not found in this checkout (a grep for `silent-failure` in `docs/index/` returned nothing). They are listed as the notes that share the silent-failure theme and must be confirmed in the brain.
