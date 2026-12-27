"""Story files: `stories/<id>.json` (yours stay out of git; only sample.json ships). STORYFORGE_STORIES overrides the dir."""

import json
import os

from . import story as model

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = os.environ.get("STORYFORGE_STORIES") or os.path.join(ROOT, "stories")


def _path(sid):
    if not model.SLUG_RE.match(str(sid or "")):
        raise model.StoryError("bad story id")
    return os.path.join(DIR, sid + ".json")


def load(sid):
    try:
        with open(_path(sid), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return None


def save(story):
    model.validate(story)
    os.makedirs(DIR, exist_ok=True)
    tmp = _path(story["id"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(story, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, _path(story["id"]))
    return story["id"]


def list_all():
    out = []
    if os.path.isdir(DIR):
        for fn in sorted(os.listdir(DIR)):
            if fn.endswith(".json"):
                s = load(fn[:-5])
                if s:
                    out.append({"id": s.get("id", fn[:-5]), "title": s.get("title") or fn[:-5],
                                "casts": list((s.get("casts") or {}).keys()), "roles": len(s.get("roles") or {})})
    return out
