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

import io
import json
import logging
import os
import urllib.error
import threading
import time
import urllib.parse
import urllib.request
import uuid

from PIL import Image

from . import layers, poses

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("STORYFORGE_OUT") or os.path.join(ROOT, "StoryImages")
PF_URL = (os.environ.get("PROMPTFORGE_URL") or "http://localhost:7430").rstrip("/")
CF_URL = (os.environ.get("CHARACTERFORGE_URL") or "http://localhost:7433").rstrip("/")
SCENEFORGE_URL = (os.environ.get("SCENEFORGE_URL") or "http://localhost:7439").rstrip("/")
STATES = ("rendered", "approved", "rejected")
JOB_DEADLINE_S = 900          # longest a PromptForge job may stay unfinished before the wait gives up (owner to confirm)
JOB_HEARTBEAT_S = 60          # how often a still-running job is logged at INFO
log = logging.getLogger(__name__)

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


def _post_form(path, fields, timeout=60):
    """POST urlencoded form fields to PromptForge (its image-to-image route reads request.form); the reply is JSON."""
    req = urllib.request.Request(PF_URL + path, data=urllib.parse.urlencode(fields).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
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
    if shot.get("negative"):                                  # a beat's own "not this" (e.g. sleep: no wooden box), after the story-wide one
        spec["negative"] = ", ".join(x for x in (spec["negative"], shot["negative"]) if x)
    if len(shot["characters"]) == 1 and not shot.get("extras"):
        # a lone character stays alone: models like to add a companion animal or a child
        spec["negative"] = ", ".join(x for x in (spec["negative"], "multiple people, extra characters, "
                                                 "(animal on all fours:1.2), pet, companion animal, background figures") if x)
        spec["setting"] = spec["setting"] + ", solo, (only one character in the scene:1.2)"
    model = shot.get("model") or st.get("model")
    if model:
        spec["model"] = model
    if str(model or "").startswith("krea2:"):
        return _krea2_spec(story, shot, spec)
    if shot.get("pose"):
        # ControlNet guidance: where each person stands (A left, B right = the shot's role order)
        spec["skeleton"] = {"people": poses.people(shot["pose"])}
        # per-shot override, then the story's style, then PromptForge's defaults
        spec["cn_strength"] = shot.get("cn_strength", st.get("cn_strength", 0.9))
        spec["cn_end"] = shot.get("cn_end", st.get("cn_end", 0.8))
    return spec


def _scene_sentence(story, shot):
    """The parts of a shot's prompt sentence, in order: what is HAPPENING first (a static "two figures stand there" picture is what a prompt that
    leads with the location and the characters' props gives), then where and how it is framed, then the per-role part text."""
    action = (shot.get("action") or "").strip().rstrip(".")
    place = ((story.get("locations") or {}).get(shot.get("location")) or "").strip(" ,")
    return ([action[:1].upper() + action[1:]] if action else []) + (["Setting: " + place] if place else []) + \
        ([shot["camera"]] if shot.get("camera") else []) + [t for t in (shot.get("parts") or {}).values() if t]


def _krea2_spec(story, shot, spec):
    """A shot rendered with Krea 2 Turbo (PromptForge's `krea2:` engine). Krea 2 reads natural language, has no ControlNet and no negative
    prompt (cfg 1, a zeroed negative), so: no skeleton and no SDXL cfg (PromptForge applies the turbo defaults), the scene goes in as a
    SENTENCE (`prompt_lead`: the action first, then the setting and camera, then per-role part text) that PromptForge joins with the characters' descriptions and the
    style, and the "not this" guardrails are said in words."""
    spec.pop("cfg", None)
    spec["setting"] = "none"                    # the tag setting would be repeated after the sentence; the lead already holds the scene
    lead = _scene_sentence(story, shot)
    if len(shot["characters"]) == 1 and not shot.get("extras"):
        lead.append("only one character in the scene")           # a lone character stays alone, said in words (no negative prompt)
    if "gore" in (shot.get("negative") or "").lower():
        lead.append("a gentle, non-graphic storybook illustration, no gore")
    spec["prompt_lead"] = ". ".join(lead)
    return spec


def _sidecar(story, shot, spec, result):
    links = ", ".join("[[%s]]" % c["character"].replace("_", " ") for c in shot["characters"]) or "(scene only)"
    return ("---\n" + json.dumps({"story": story["id"], "cast": shot["cast"], "shot": shot["id"], "day": shot["day"],
                                  "beat": shot["beat"], "seed": spec["seed"], "model": spec.get("model"),
                                  "style": spec["style"], "characters": shot["characters"]}, indent=2) + "\n---\n"
            "# %s\n\nCharacters: %s\n\n## Prompt\n\n%s\n\n## Negative\n\n%s\n" % (
                shot["id"], links, (result.get("prompt_used") or {}).get("positive", ""),
                (result.get("prompt_used") or {}).get("negative", "")))


def pf_generate(spec):
    """One PromptForge generation, synchronously: (png bytes, PromptForge result). Raises RuntimeError."""
    return _wait_for_job(_post("/api/generate", spec))


def _wait_for_job(accepted):
    """Follow a PromptForge job that was just accepted (the reply of /api/generate or /api/regenerate) until it is done:
    (png bytes, PromptForge result with `gallery_file`). Raises RuntimeError."""
    pid = accepted.get("job_id") or accepted.get("id")
    if not pid:
        raise RuntimeError(accepted.get("error") or "PromptForge did not accept the job")
    start = last_beat = time.monotonic()
    # poll-ok: PromptForge exposes no completion event to this client (verify); loop runs only while a job is in flight; one GET per 3 s, now bounded by the deadline; pre-existing.
    while True:
        r = json.loads(_get(PF_URL, "/api/job/" + pid))
        if r.get("status") == "done":
            break
        if r.get("status") in ("error", "failed") or r.get("error"):
            raise RuntimeError(r.get("error") or "generation failed")
        elapsed = time.monotonic() - start
        if elapsed > JOB_DEADLINE_S:
            log.error("PromptForge job %s not done after %.0f s (status %s)", pid, elapsed, r.get("status"))
            raise RuntimeError("PromptForge job %s did not finish within %d s" % (pid, JOB_DEADLINE_S))
        if time.monotonic() - last_beat >= JOB_HEARTBEAT_S:
            log.info("PromptForge job %s still %s after %.0f s", pid, r.get("status"), elapsed)
            last_beat = time.monotonic()
        time.sleep(3)
    name = (r.get("images") or [None])[0]
    if not name:
        raise RuntimeError("PromptForge returned no image")
    r["gallery_file"] = name
    return _get(PF_URL, "/api/image/" + name), r


REFERENCE_DENOISE = 0.65      # keeps the picture's likeness and layout; 0.8 to 0.9 restyles it (PromptForge's own default for /api/regenerate)


def reference_request(story, shot):
    """The PromptForge /api/regenerate request for a shot that starts from a reference picture: the picture (a gallery path read on
    PromptForge's side), a natural-language prompt (the scene sentence, then the reference's own text), the shot's seed and model, the
    denoise and, when given, the background colour for transparent pictures."""
    ref = shot["reference"]
    prompt = ". ".join(x for x in _scene_sentence(story, shot) + [(ref.get("prompt") or "").strip()] if x)
    req = {"from_gallery": ref["gallery"], "prompt": prompt, "denoise": ref.get("denoise", REFERENCE_DENOISE), "seed": int(shot["seed"])}
    model = shot.get("model") or (story.get("style") or {}).get("model")
    if model:
        req["model"] = model
    if ref.get("background"):
        req["background"] = ref["background"]
    return req


def pf_regenerate(request):
    """One PromptForge image-to-image render, synchronously: (png bytes, PromptForge result). Raises RuntimeError."""
    return _wait_for_job(_post_form("/api/regenerate", request))


def _reference_sidecar(story, shot, request, result):
    links = ", ".join("[[%s]]" % c["character"].replace("_", " ") for c in shot["characters"]) or "(scene only)"
    return ("---\n" + json.dumps({"story": story["id"], "cast": shot["cast"], "shot": shot["id"], "day": shot["day"], "beat": shot["beat"],
                                  "mode": "reference", "reference": shot["reference"], "seed": request["seed"], "model": request.get("model"),
                                  "denoise": request["denoise"], "background": request.get("background"), "characters": shot["characters"]},
                                 indent=2) + "\n---\n"
            "# %s\n\nCharacters: %s\n\n## Reference\n\nPromptForge gallery picture: %s (denoise %s)\n\n## Prompt\n\n%s\n" % (
                shot["id"], links, request["from_gallery"], request["denoise"], request["prompt"]))


def _record(story, shot, png, sidecar_text, seed, gallery_file):
    d = cast_dir(story["id"], shot["cast"])
    os.makedirs(d, exist_ok=True)
    with open(image_path(story["id"], shot["cast"], shot["id"]), "wb") as fh:
        fh.write(png)
    sidecar = os.path.join(d, shot["id"] + ".md")
    with open(sidecar, "w", encoding="utf-8") as fh:
        fh.write(sidecar_text)
    with _state_lock:
        st = load_state(story["id"], shot["cast"])
        st[shot["id"]] = {"status": "rendered", "updated": int(time.time()), "seed": seed, "gallery_file": gallery_file}
        _save_state(story["id"], shot["cast"], st)
    return sidecar


def _export_scene(scene_id):
    """Fetch one SceneForge scene's export (a PNG). Raises RuntimeError with a clear message."""
    url = SCENEFORGE_URL + "/api/scenes/%s/export" % scene_id
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            code, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError("SceneForge answered %d for scene %r at %s" % (e.code, scene_id, url))
    except Exception as e:
        # name the error class, not its text: a connection-refused SceneForge must fail this shot
        # only, and "refused" in the message would stop the whole job (see start_render).
        raise RuntimeError("cannot reach SceneForge at %s (%s)" % (url, e.__class__.__name__))
    if code != 200:
        raise RuntimeError("SceneForge answered %d for scene %r at %s" % (code, scene_id, url))
    try:
        return Image.open(io.BytesIO(body)).convert("RGB")
    except Exception as e:
        raise RuntimeError("SceneForge returned something that is not an image for scene %r: %s" % (scene_id, e))


def _scene_sidecar(story, shot, original, resized_to):
    links = ", ".join("[[%s]]" % c["character"].replace("_", " ") for c in shot["characters"]) or "(scene only)"
    note = ("  (resized from %dx%d to %dx%d)" % (original[0], original[1], resized_to[0], resized_to[1])) if original != resized_to else ""
    return ("---\n" + json.dumps({"story": story["id"], "cast": shot["cast"], "shot": shot["id"],
                                   "day": shot["day"], "beat": shot["beat"], "mode": "scene", "characters": shot["characters"]},
                                  indent=2) + "\n---\n"
            "# %s\n\nCharacters: %s\n\n## Scene\n\nSceneForge scene: %s\nSource: %s\nSize: %dx%d%s\n"
            % (shot["id"], links, shot["scene"], SCENEFORGE_URL, resized_to[0], resized_to[1], note))


def render_scene(story, shot):
    """A shot that names a SceneForge scene: export it and save it as the shot's image.

    PromptForge is not called at all. The image is resized to the story's style size when it
    differs; the sidecar records the scene id and URL in place of a prompt. Raises RuntimeError."""
    img = _export_scene(shot["scene"])
    original = img.size
    w, h = int((story.get("style") or {}).get("width", 1344)), int((story.get("style") or {}).get("height", 768))
    if original != (w, h):
        img = img.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return _record(story, shot, buf.getvalue(), _scene_sidecar(story, shot, original, (w, h)), 0, "")


def render_shot(story, shot):
    """Render one shot synchronously; returns the sidecar path. Raises RuntimeError on failure."""
    if shot.get("scene"):
        return render_scene(story, shot)
    if shot.get("reference"):
        request = reference_request(story, shot)
        png, r = pf_regenerate(request)
        return _record(story, shot, png, _reference_sidecar(story, shot, request, r), request["seed"], r["gallery_file"])
    if shot.get("layered"):
        return render_layered(story, shot)
    spec = spec_for(story, shot)
    png, r = pf_generate(spec)
    return _record(story, shot, png, _sidecar(story, shot, spec, r), spec["seed"], r["gallery_file"])


def _cached_layer(path, make):
    """Layer files are the cache: reuse one if it exists, else build and write it."""
    if os.path.isfile(path):
        return layers.Image.open(path)
    img = make()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    return img


def render_layered(story, shot, outfit_lookup=_outfit):
    """Backdrop (cached per location) + one cut-out sprite per character, composited."""
    base = spec_for(story, dict(shot, pose=""), outfit_lookup)
    ld = layers.layers_dir(OUT, story["id"])
    notes = []

    bg_seed = _stable_seed(story["id"], "bg:" + (shot["location"] or shot["id"]))
    bg_spec = layers.build_bg_spec(story, shot, bg_seed, base)

    def make_bg():
        png, r = pf_generate(bg_spec)
        notes.append("backdrop: " + (r.get("prompt_used") or {}).get("positive", ""))
        return layers.trim_margin(layers.load_image(png).convert("RGB"))
    bg = _cached_layer(os.path.join(ld, "bg_%s_%s.png" % (shot["location"] or shot["id"], layers._h(bg_spec["setting"], bg_seed, "v2"))), make_bg)

    sprites = []
    parts = shot.get("parts") or {}
    for c in shot["characters"]:
        char = base["characters"][len(sprites)]
        text = parts.get(c["role"]) or shot["action"]
        seed = _stable_seed(story["id"], "%s:%s" % (shot["id"], c["role"]))
        spec = layers.build_sprite_spec(story, shot, char, text, seed, base, (shot.get("part_poses") or {}).get(c["role"], "stand"))

        def make_sprite(spec=spec, role=c["role"]):
            png, r = pf_generate(spec)
            notes.append("%s: %s" % (role, (r.get("prompt_used") or {}).get("positive", "")))
            return layers.crop_to_content(layers.keep_main_figure(layers.cut_out(layers.load_image(png))))
        sprites.append(_cached_layer(os.path.join(ld, "%s_%s_%s.png" % (shot["id"], c["role"], layers.sprite_key(spec))), make_sprite))

    frame = layers.composite(bg, sprites, layers.placements(shot))
    buf = layers.io.BytesIO()
    frame.save(buf, "PNG")
    links = ", ".join("[[%s]]" % c["character"].replace("_", " ") for c in shot["characters"]) or "(scene only)"
    side = ("---\n" + json.dumps({"story": story["id"], "cast": shot["cast"], "shot": shot["id"], "day": shot["day"], "beat": shot["beat"],
                                  "mode": "layered", "layout": layers.placements(shot), "characters": shot["characters"]}, indent=2)
            + "\n---\n# %s\n\nCharacters: %s\n\n## Layers\n\n%s\n" % (shot["id"], links, "\n\n".join(notes) or "(all layers cached)"))
    return _record(story, shot, buf.getvalue(), side, base["seed"], "")


def _stable_seed(story_id, key):
    import hashlib
    return int(hashlib.sha1(("%s:%s" % (story_id, key)).encode()).hexdigest()[:8], 16) % (2 ** 31)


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
