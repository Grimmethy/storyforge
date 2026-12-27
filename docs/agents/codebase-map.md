# Codebase Map

Where each file of storyforge is, and what it is for. Written once by the wiki index from git's file list; add or correct
rows by hand. The last column of each table, Context, holds wiki links only.

## Section 1 — root folder

| File | What it is for | Context |
|---|---|---|
| `.gitignore` | Lists directories and file patterns to exclude from version control including virtual environments and output folders. | [[doc/index/storyforge-root]] |
| `README.md` | A stub project for StoryForge, an ordered shots renderer, with a Flask server and an embedded dashboard tab. | [[doc/index/storyforge-root]] |
| `package.json` | It defines a private Node package named storyforge with a description of its architecture and a stub status. | [[doc/index/storyforge-root]] |
| `register.js` | It is an empty module export that explains why the file exists as a no-op placeholder. | [[doc/index/storyforge-root]] |
| `requirements.txt` | Lists Python dependencies including Flask, Pillow, NumPy, and rembg with version constraints. | [[doc/index/storyforge-root]] |
| `run.sh` | It creates a Python virtual environment, installs dependencies, and executes server/app.py on port 7437. | [[doc/index/storyforge-root]] |

## Section 2 — `Docs/`

| File | What it is for | Context |
|---|---|---|
| `Docs/BACKLOG.md` | A backlog tracking open tasks, build steps, render findings, and done items for the StoryForge project. | [[doc/index/storyforge-docs]] |
| `Docs/PRODUCT_SPEC.md` | StoryForge product spec v0.1 describing a story-to-shot rendering system using PromptForge. | [[doc/index/storyforge-docs]] |
| `Docs/REFERENCES.md` | It lists five GitHub reference projects for StoryForge, describing each and explaining their relevance. | [[doc/index/storyforge-docs]] |


| File | What it is for | Context |
|---|---|---|


| File | What it is for | Context |
|---|---|---|

## Section 5 — `server/`

| File | What it is for | Context |
|---|---|---|
| `server/app.py` | A Flask app defining routes for stories, shots, rendering, and backlog, plus a config dictionary describing the StoryForge service. | [[doc/index/storyforge-server]] |

## Section 6 — `server/core/`

| File | What it is for | Context |
|---|---|---|
| `server/core/__init__.py` | an empty file | [[doc/index/storyforge-server-core]] |
| `server/core/layers.py` | It defines functions for generating layered character sprites and backdrops, then compositing them into final images. | [[doc/index/storyforge-server-core]] |
| `server/core/poses.py` | The file defines COCO-18 pose functions that generate normalized skeleton coordinates for image generation. | [[doc/index/storyforge-server-core]] |
| `server/core/render.py` | The file defines Python functions for rendering shots via PromptForge and managing per-shot status in state.json. | [[doc/index/storyforge-server-core]] |
| `server/core/stories.py` | It defines functions to load, save, and list story JSON files from a directory. | [[doc/index/storyforge-server-core]] |
| `server/core/story.py` | The file defines a story data model with validation functions, constants, and regex patterns for a story and shot system. | [[doc/index/storyforge-server-core]] |

## Section 7 — `stories/`

| File | What it is for | Context |
|---|---|---|

## Section 8 — `test/`

| File | What it is for | Context |
|---|---|---|
| `test/test_app.py` | It defines five unittest test cases for a Flask app named storyforge, covering health, config, backlog, 404, and index endpoints. | [[doc/index/storyforge-test]] |
| `test/test_reference.py` | The file contains Python unit tests validating reference picture handling in StoryForge's shot rendering pipeline. | [[doc/index/storyforge-test]] |
| `test/test_story.py` | It contains Python unittest test cases for story model expansion, validation, rendering, and review. | [[doc/index/storyforge-test]] |
| `test/__init__.py` | an empty file | [[doc/index/storyforge-test]] |

## Section 9 — `ui/`

| File | What it is for | Context |
|---|---|---|
| `ui/storyforge-tab.js` | It registers a plugin tab renderer that POSTs to ensure-started, then embeds an iframe at http plus hostname on port 7437. | [[doc/index/storyforge-ui]] |

## Section 10 — `web/`

| File | What it is for | Context |
|---|---|---|
| `web/app.js` | A JavaScript file defining an HTML story management interface with API calls, rendering, and approval workflows. | [[doc/index/storyforge-web]] |
| `web/index.html` | The file defines an HTML page with header controls, a shots container, an about section, and a hidden image viewer. | [[doc/index/storyforge-web]] |
| `web/style.css` | CSS defining dark and light themes, layout grids, shot cards, status indicators, and a full-screen image viewer. | [[doc/index/storyforge-web]] |
