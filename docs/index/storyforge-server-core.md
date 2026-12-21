# storyforge: server/core/

<!-- wiki-index:start -->
Back to the [[doc/index/storyforge|repo map]].

## files

- `server/core/__init__.py` -- an empty file
- `server/core/layers.py` -- It defines functions for generating layered character sprites and backdrops, then compositing them into final images.
- `server/core/poses.py` -- The file defines COCO-18 pose functions that generate normalized skeleton coordinates for image generation.
- `server/core/render.py` -- The file defines Python functions for rendering shots via PromptForge and managing per-shot status in state.json.
- `server/core/stories.py` -- It defines functions to load, save, and list story JSON files from a directory.
- `server/core/story.py` -- The file defines a story data model with validation functions, constants, and regex patterns for a story and shot system.
<!-- wiki-index:end -->
