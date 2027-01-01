# storyforge: server/core/

<!-- wiki-index:start -->
Back to the [[doc/index/storyforge|repo map]].

## files

- `server/core/__init__.py` -- an empty file
- `server/core/layers.py` -- It defines functions for generating layered character sprites and backdrops, then compositing them into final images.
- `server/core/poses.py` -- The file defines COCO-18 pose functions that generate normalized skeleton coordinates for image generation.
- `server/core/render.py` -- The file defines rendering functions, URL constants, state management, and PromptForge API helpers.
- `server/core/stories.py` -- Provides functions to load, save, and list story JSON files from a directory, with validation and slug checking.
- `server/core/story.py` -- The file defines a story data model with validation, constants, and regex patterns for image references.
<!-- wiki-index:end -->
