# Object URL memory leak risk in file preview flows

Date: 2026-12-25
Source: brain dump, submitted as `bd-1795576394286-object-url-memory-leak-risk-in-file-prev`

## Raw entry

> If storyforge uses `URL.createObjectURL()` for local file previews (images, audio, video) without tracking and revoking them on unmount or replacement, it will leak memory proportional to user uploads. This is a real hazard in any media-heavy app with file selection.

## Finding

The hazard is not present in the repo as of 2026-12-25. The entry is conditional on storyforge using `URL.createObjectURL()` for local file previews, and it does not:

- `grep createObjectURL` over `web/` returns no matches.
- `grep revokeObjectURL` over `web/` returns no matches.
- Searches for `type="file"`, `FileReader` and `URL` in `web/` and the whole repo returned nothing relevant.
- `web/` contains only `app.js`, `index.html` and `style.css`.
- In `web/app.js`, `card()` builds per-shot thumbnails as `<img>` tags pointing at server URLs (`/api/stories/<id>/shots/<cast>/<shot>/image`). `view()` sets `$('viewerImg').src` to a server URL with `?v=${Date.now()}`. No object URL is created or revoked.
- `refresh()` replaces the shot grid via innerHTML, which discards the old server-URL `<img>` elements through normal browser cleanup.
- The one "blob" hit, `server/core/layers.py:54`, is a docstring about connected components and is unrelated.

The story UI never handles user-selected files, so there is nothing to fix and no code was changed.

## Revisit when

If a file-upload or local-preview feature is added to `web/app.js` (for example a new `type="file"` input), each `URL.createObjectURL()` must be paired with a `URL.revokeObjectURL()` on replacement and on unmount. That paired create/revoke helper is deferred until such a feature exists.
