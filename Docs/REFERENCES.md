# Reference projects for StoryForge

Scouted on GitHub (2026-10-13) as prior art for this project (story to shots). Read them for ideas, data models, pitfalls and
code worth adapting; check each licence before copying anything.

These are also the leads Agent Manager's **Scouted Repos** pipeline works on **when this repo is the active project**: it
only picks up leads whose "Relevant to" tag is exactly `storyforge` (this repo's directory name) in the shared index
`UsefulProjectIndex/INDEX.md`. To add one, add a table row and a matching `### org/repo` note there, tagged with that name:

    | [org/repo](https://github.com/org/repo) | github | what it is | storyforge -- why it matters here | lead |

## References

### [ArcReel/ArcReel](https://github.com/ArcReel/ArcReel)

Self-hosted video workbench: novel/script to characters, scenes, props, storyboard, video, with cross-shot consistency and cost tracking.

**Why it matters here:** The closest whole-pipeline analogue to StoryForge: asset model (characters/scenes/props), shot lists and consistency handling. Also relevant to: scriptforge, characterforge.

### [waooAI/waoowaoo](https://github.com/waooAI/waoowaoo)

Production platform for AI film and video with an agent-driven workflow.

**Why it matters here:** Large-scale reference for story-to-shot orchestration and review gates.

### [NomaDamas/CozyClay](https://github.com/NomaDamas/CozyClay)

Browser previs: block a scene, pose characters, author camera moves.

**Why it matters here:** Posing and camera blocking before generation; relevant to our pose skeletons and SceneForge's hand-placed scenes. Also relevant to: sceneforge.

### [Yuuhann1999/agent-storyboard](https://github.com/Yuuhann1999/agent-storyboard)

Local-first storyboard workbench driven through MCP by Claude Code or Codex.

**Why it matters here:** Agent-driven storyboard editing and asset backfill; a model for letting an agent operate StoryForge.

### [Heroesjouney/AIMovieStudiov2](https://github.com/Heroesjouney/AIMovieStudiov2)

Model-agnostic AI filmmaking workstation: 3D storyboard, local ComfyUI plus cloud video.

**Why it matters here:** Local ComfyUI first, cloud as fallback: same constraint we have; shot-to-clip handoff. Also relevant to: videoforge.
