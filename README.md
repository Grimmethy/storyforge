# StoryForge

Turns a written story into an ordered list of pictures with the same cast and places all the way through.

**Status: works, early.** You describe roles, places and scenes in one JSON file. StoryForge works out every shot, sends them to
PromptForge one at a time, lets you approve or reject each picture, and hands the approved ones to CutForge as a timeline.
A cast can be swapped without rewriting the story, and a character can look more tired (or happier) as the days go by.
Keeping a face exactly the same from picture to picture is still the hard part.

## Run
```
./run.sh            # http://127.0.0.1:7437 (creates .venv on first run)
```
Pictures need PromptForge; characters come from CharacterForge. `stories/sample.json` is a small made-up example: copy it to start your own.
Your stories (`stories/`) and pictures (`StoryImages/`) stay on your computer: git ignores them.

Tests: `.venv/bin/python -m unittest discover -s test`

## Part of a family
Each tool is its own small Flask app with a browser page, and also opens as a tab in Agent Manager's dashboard.
PromptForge (stills) -> SceneForge (layered scenes) -> VideoForge (moving clips) -> CutForge (the finished film).
StageForge (3D staging) and VoiceForge (voice, music, sound) are planned pieces.

MIT licence. The models and their weights have their own licences: check those before you use the output commercially.
