"""Rendering shots through PromptForge, and the review state of every shot.

StoryForge never draws anything: each shot becomes one PromptForge `/api/generate` request, and
the finished still is copied to

    <OUT>/<story>/<cast>/<shot id>.png      the image
    <OUT>/<story>/<cast>/<shot id>.md       sidecar: prompt, seed, model, [[Character]] wikilinks
    <OUT>/<story>/<cast>/state.json         per-shot status (rendered|approved|rejected) + notes

OUT is `STORYFORGE_OUT`, else `<repo>/StoryImages` (git-ignored). Shots render ONE AT A TIME
(PromptForge claims the GPU per generation). Nothing moves on to a later stage without an
explicit approve: `approved` is set only by a human through the API.
"""

import json
import os
import threading
import time
import urllib.request
import uuid

from . import poses

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("STORYFORGE_OUT") or os.path.join(ROOT, "StoryImages")
PF_URL = (os.environ.get("PROMPTFORGE_URL") or "http://localhost:7430").rstrip("/")
CF_URL = (os.environ.get("CHARACTERFORGE_URL") or "http://localhost:7433").rstrip("/")
STATES = ("rendered", "approved", "rejected")

_jobs = {}
_lock = threading.Lock()
_state_lock = threading.Lock()


def cast_dir(story_id, cast_id):
    return os.path.join(OUT, story_id, cast_id)


def image_path(story_id, cast_id, shot_id):
    return os.path.join(cast_dir(story_id, cast_id), shot_id + ".png")


def load_state(story_id, cast_id):
    try:
        with open(os.path.join(cast_dir(story_id, cast_id), "state.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _save_state(story_id, cast_id, state):
    d = cast_dir(story_id, cast_id)
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "state.json.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, os.path.join(d, "state.json"))


def set_status(story_id, cast_id, shot_id, status, note=None):
    if status not in STATES:
        raise ValueError("status must be one of %s" % ", ".join(STATES))
    with _state_lock:
        st = load_state(story_id, cast_id)
        if shot_id not in st and not os.path.isfile(image_path(story_id, cast_id, shot_id)):
            raise ValueError("shot has not been rendered yet")
        entry = st.setdefault(shot_id, {})
        entry.update(status=status, updated=int(time.time()))
        if note is not None:
            entry["note"] = note
        _save_state(story_id, cast_id, st)
        return entry


def _post(path, body=None, timeout=60):
    req = urllib.request.Request(PF_URL + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _get(base, path, timeout=60):
    with urllib.request.urlopen(base + path, timeout=timeout) as r:
        return r.read()


def _outfit(slug):
    """A character's default outfit (PromptForge's gender/genre/subgenre/key selection), looked up in
    CharacterForge. Without it a body-only character renders undressed. {} if there is none or CF is down."""
    try:
        d = json.loads(_get(CF_URL, "/api/characters/" + slug, timeout=10)).get("default_outfit")
    except Exception:
        return {}
    return dict(zip(("gender", "genre", "subgenre", "key"), d)) if isinstance(d, list) and len(d) == 4 else {}


def spec_for(story, shot, outfit_lookup=_outfit):
    st = story.get("style") or {}
    spec = {"characters": [{"source": "preset", "name": c["character"], "condition": c["condition"],
                            "expression": shot.get("expression") or "flat", "weight": 1,
                            "outfit": outfit_lookup(c["character"]), "colors": {}} for c in shot["characters"]],
            "theme": "none", "style": st.get("style", "none"), "setting": shot["setting"], "seed": int(shot["seed"]),
            "batch": 1, "cfg": st.get("cfg", 4.5), "negative": st.get("negative", ""),
            "width": st.get("width", 1344), "height": st.get("height", 768)}
    if len(shot["characters"]) == 1 and not shot.get("extras"):
        # a lone character stays alone: models like to add a companion animal or a child
        spec["negative"] = ", ".join(x for x in (spec["negative"], "multiple people, extra characters, "
                                                 "(animal on all fours:1.2), pet, companion animal, background figures") if x)
        spec["setting"] = spec["setting"] + ", solo, (only one character in the scene:1.2)"
    if st.get("model"):
        spec["model"] = st["model"]
    if shot.get("pose"):
        # ControlNet guidance: where each person stands (A left, B right = the shot's role order)
        spec["skeleton"] = {"people": poses.people(shot["pose"])}
        # per-shot override, then the story's style, then PromptForge's defaults
        spec["cn_strength"] = shot.get("cn_strength", st.get("cn_strength", 0.9))
        spec["cn_end"] = shot.get("cn_end", st.get("cn_end", 0.8))
    return spec


def _sidecar(story, shot, spec, result):
    links = ", ".join("[[%s]]" % c["character"].replace("_", " ") for c in shot["characters"]) or "(scene only)"
    return ("---\n" + json.dumps({"story": story["id"], "cast": shot["cast"], "shot": shot["id"], "day": shot["day"],
                                  "beat": shot["beat"], "seed": spec["seed"], "model": spec.get("model"),
                                  "style": spec["style"], "characters": shot["characters"]}, indent=2) + "\n---\n"
            "# %s\n\nCharacters: %s\n\n## Prompt\n\n%s\n\n## Negative\n\n%s\n" % (
                shot["id"], links, (result.get("prompt_used") or {}).get("positive", ""),
                (result.get("prompt_used") or {}).get("negative", "")))


def render_shot(story, shot):
    """Render one shot synchronously; returns the sidecar path. Raises RuntimeError on failure."""
    spec = spec_for(story, shot)
    j = _post("/api/generate", spec)
    pid = j.get("job_id") or j.get("id")
    if not pid:
        raise RuntimeError(j.get("error") or "PromptForge did not accept the job")
    while True:
        r = json.loads(_get(PF_URL, "/api/job/" + pid))
        if r.get("status") == "done":
            break
        if r.get("status") in ("error", "failed") or r.get("error"):
            raise RuntimeError(r.get("error") or "generation failed")
        time.sleep(3)
    name = (r.get("images") or [None])[0]
    if not name:
        raise RuntimeError("PromptForge returned no image")
    d = cast_dir(story["id"], shot["cast"])
    os.makedirs(d, exist_ok=True)
    with open(image_path(story["id"], shot["cast"], shot["id"]), "wb") as fh:
        fh.write(_get(PF_URL, "/api/image/" + name))
    sidecar = os.path.join(d, shot["id"] + ".md")
    with open(sidecar, "w", encoding="utf-8") as fh:
        fh.write(_sidecar(story, shot, spec, r))
    with _state_lock:
        st = load_state(story["id"], shot["cast"])
        st[shot["id"]] = {"status": "rendered", "updated": int(time.time()), "seed": spec["seed"], "gallery_file": name}
        _save_state(story["id"], shot["cast"], st)
    return sidecar


def start_render(story, shots, only_missing=True):
    """Render `shots` in order on a background thread; returns the job id. A failed shot is recorded
    and the batch continues, unless PromptForge itself is unreachable (then it stops)."""
    st = load_state(story["id"], shots[0]["cast"]) if shots else {}
    todo = [s for s in shots if not (only_missing and s["id"] in st)]
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "story": story["id"], "status": "running", "queued": [s["id"] for s in todo], "done": [],
           "failed": {}, "current": None, "started": int(time.time())}
    with _lock:
        _jobs[jid] = job

    def go():
        for shot in todo:
            job["current"] = shot["id"]
            try:
                render_shot(story, shot)
                job["done"].append(shot["id"])
            except Exception as e:  # PromptForge/ComfyUI down, bad character, timeout...
                job["failed"][shot["id"]] = str(e) or e.__class__.__name__
                if "refused" in job["failed"][shot["id"]].lower():
                    break
        job.update(status="done", current=None)

    threading.Thread(target=go, daemon=True).start()
    return jid


def job(jid):
    return _jobs.get(jid)
