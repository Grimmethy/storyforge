"""Story and shot data model.

A STORY is authored once against ROLES (peasant_a, overseer, bourgeois...), never against named
characters, and is rendered once per CAST (goat, human...): `expand(story, cast)` binds every role
to a CharacterForge character (`<archetype>_<form>`, or an explicit binding) and returns the
ordered SHOT list with every character condition resolved.

    {
      "id": "enough", "title": "...",
      "roles":   {"peasant_a": {"archetype": "Peasant_A", "label": "Peasant A"}, ...},
      "casts":   {"goat": {"form": "goat", "bindings": {}}, "human": {"form": "human"}},
      "ladder":  ["hopeful", "tired", ...],          # condition ids, mildest first (CharacterForge's)
      "style":   {"style": "watercolor", "model": ..., "cfg": 4.5, "negative": ..., "width": .., "height": ..},
      "locations": {"quarry": "stone quarry at dawn", ...},
      "loop":    {"days": 7, "ramp": {"from": "hopeful", "to": "bruised"},
                  "beats": [{"id": "bell", "location": "village", "action": "...", "roles": ["peasant_a"],
                             "duration_s": 3, "camera": "wide shot"}, ...],
                  "day_plan": {"5": {"beats": ["bell", "labour"], "duration_scale": 0.6}}},
      "acts":    [{"id": "break", "shots": [{"id": "torch", "roles": {"peasant_a": "resolved"}, ...}]}]
    }

The LOOP repeats every beat each day with a SEED fixed per beat, so the composition repeats and
only the character's condition (a linear ramp over the ladder) changes: the story's point. A
`day_plan` entry can drop beats or scale durations for a day (the accelerating montage). ACT shots
are written out explicitly and name each role's condition.

An act or a shot may carry `model` (a non-empty image-model name, e.g. "krea2:krea2_turbo_int8_convrot.safetensors"): those shots render
with that model instead of the story style's (a Krea 2 sequence inside an SDXL story; a shot's own wins over its act's).

An act or a shot may carry `casts` (a list of cast ids): it exists only in those casts' films, so a sequence built for
the goat cast need not appear in the human one. No `casts` means every cast.

PromptForge renders at most TWO characters per image, so a shot may have at most two roles. A
two-role shot should name a `pose` (core/poses.py): without a skeleton PromptForge's regional
mode lets the two figures fuse into one. People in a pose are listed left to right, so the first
role of the shot is person A (left) and the second is person B (right).
"""

import hashlib
import re
import unicodedata

from . import poses

MAX_ROLES_PER_SHOT = 2
NO_CONDITION = "none"  # a role that has no condition ladder (the overseer): render the base look
DEFAULT_LADDER = ["hopeful", "tired", "hollow", "bruised", "gaunt", "resolved"]
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
# a shot's `reference`: a picture in PromptForge's gallery (one folder, one image file, e.g. 2026-11/a58c15f2_0.png), so no '..' and no leading '/'
REF_GALLERY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_.-]*\.(?:png|jpg|jpeg|webp)$")
REF_BG_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")
REF_KEYS = ("gallery", "denoise", "background", "prompt")


class StoryError(ValueError):
    pass


def check_reference(where, sid, shot, n_roles):
    """A shot may start from a picture of the character: reference {gallery, denoise?, background?, prompt?} (rendered through PromptForge's
    image-to-image instead of from a character preset). One character only, and not together with a SceneForge scene."""
    ref = shot.get("reference")
    if ref is None:
        return
    at = "%s/%s: reference" % (where, sid)
    if not isinstance(ref, dict):
        raise StoryError("%s must be an object {gallery, denoise, background, prompt}" % at)
    unknown = sorted(set(ref) - set(REF_KEYS))
    if unknown:
        raise StoryError("%s has unknown key(s) %s (have: %s)" % (at, ", ".join(unknown), ", ".join(REF_KEYS)))
    gallery = ref.get("gallery")
    if not isinstance(gallery, str) or not REF_GALLERY_RE.match(gallery):
        raise StoryError("%s.gallery must be a PromptForge gallery path like 2026-11/abcd1234_0.png (one folder, one image file)" % at)
    denoise = ref.get("denoise")
    if denoise is not None and (isinstance(denoise, bool) or not isinstance(denoise, (int, float)) or not 0.3 <= denoise <= 1.0):
        raise StoryError("%s.denoise must be a number from 0.3 to 1.0" % at)
    background = ref.get("background")
    if background is not None and not (isinstance(background, str) and REF_BG_RE.match(background)):
        raise StoryError("%s.background must be a colour like #f4e8cd" % at)
    if ref.get("prompt") is not None and not isinstance(ref["prompt"], str):
        raise StoryError("%s.prompt must be text" % at)
    if n_roles > 1:
        raise StoryError("%s: a reference picture shows one character, but the shot has %d roles" % (at, n_roles))
    if shot.get("scene"):
        raise StoryError("%s cannot be combined with scene (a scene shot is drawn by SceneForge)" % at)


def slugify(text):
    # NFC first: a name typed as e + combining accent (NFD) must key the same as the precomposed form (NFC)
    return re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFC", str(text or "")).lower()).strip("_")[:60]


def validate(story):
    """Raise StoryError on the first structural problem; returns the story unchanged."""
    if not isinstance(story, dict):
        raise StoryError("story must be an object")
    if not SLUG_RE.match(str(story.get("id") or "")):
        raise StoryError("story id must be lowercase letters, digits, - or _")
    roles = story.get("roles") or {}
    if not roles or not all(isinstance(v, dict) and v.get("archetype") for v in roles.values()):
        raise StoryError("roles must map each role id to {archetype}")
    casts = story.get("casts") or {}
    if not casts or not all(isinstance(v, dict) and v.get("form") for v in casts.values()):
        raise StoryError("casts must map each cast id to {form}")
    ladder = story.get("ladder") or DEFAULT_LADDER
    seen = set()

    def check_casts(where, item):
        c = item.get("casts")
        if c is None:
            return
        if not isinstance(c, list) or not c or not all(isinstance(x, str) and x in (story.get("casts") or {}) for x in c):
            raise StoryError("%s: casts must be a non-empty list of cast ids (have: %s)" % (where, ", ".join(story.get("casts") or {})))

    def check_model(where, item):
        m = item.get("model")
        if m is not None and (not isinstance(m, str) or not m.strip()):
            raise StoryError("%s: model must be a non-empty model name" % where)

    def check_shot(where, shot):
        sid = str(shot.get("id") or "")
        if not SLUG_RE.match(sid):
            raise StoryError("%s: shot id %r is not a valid slug" % (where, sid))
        rs = shot.get("roles")
        names = list(rs.keys()) if isinstance(rs, dict) else list(rs or [])
        if rs is None:
            raise StoryError("%s/%s: roles is required (use [] for a scene-only shot)" % (where, sid))
        if len(names) > MAX_ROLES_PER_SHOT:
            raise StoryError("%s/%s: %d roles, PromptForge renders at most %d characters per image" % (where, sid, len(names), MAX_ROLES_PER_SHOT))
        for r in names:
            if r not in roles:
                raise StoryError("%s/%s: unknown role %r" % (where, sid, r))
        if isinstance(rs, dict):
            for r, cond in rs.items():
                if cond and cond != NO_CONDITION and cond not in ladder:
                    raise StoryError("%s/%s: condition %r is not in the ladder" % (where, sid, cond))
        for key in ("parts", "layout", "part_poses"):
            for r in shot.get(key) or {}:
                if r not in names:
                    raise StoryError("%s/%s: %s names role %r that is not in the shot" % (where, sid, key, r))
        pose = shot.get("pose")
        if pose:
            if pose not in poses.POSES:
                raise StoryError("%s/%s: unknown pose %r (have: %s)" % (where, sid, pose, ", ".join(poses.names())))
            if poses.count(pose) != len(names):
                raise StoryError("%s/%s: pose %r has %d people but the shot has %d roles" % (where, sid, pose, poses.count(pose), len(names)))
        scene = shot.get("scene")
        if isinstance(scene, str):
            if not scene:
                raise StoryError("%s/%s: scene must be a non-empty string (a SceneForge scene id)" % (where, sid))
        elif isinstance(scene, dict):
            for cast_id, value in scene.items():
                if not isinstance(value, str) or not value:
                    raise StoryError("%s/%s: scene for cast %r must be a non-empty string (a SceneForge scene id)" % (where, sid, cast_id))
        elif scene is not None:
            raise StoryError("%s/%s: scene must be a string or an object of strings keyed by cast id" % (where, sid))
        check_reference(where, sid, shot, len(names))
        check_casts("%s/%s" % (where, sid), shot)
        check_model("%s/%s" % (where, sid), shot)
        if shot.get("location") and shot["location"] not in (story.get("locations") or {}):
            raise StoryError("%s/%s: unknown location %r" % (where, sid, shot["location"]))

    loop = story.get("loop")
    if loop:
        days = int(loop.get("days") or 0)
        if days < 1:
            raise StoryError("loop.days must be at least 1")
        ramp = loop.get("ramp") or {}
        for end in ("from", "to"):
            if ramp.get(end) and ramp[end] not in ladder:
                raise StoryError("loop.ramp.%s %r is not in the ladder" % (end, ramp[end]))
        beat_ids = []
        for b in loop.get("beats") or []:
            check_shot("loop", b)
            beat_ids.append(b["id"])
        if len(set(beat_ids)) != len(beat_ids):
            raise StoryError("loop beat ids must be unique")
        for day, plan in (loop.get("day_plan") or {}).items():
            if not str(day).isdigit() or not 1 <= int(day) <= days:
                raise StoryError("day_plan key %r is not a day of the loop" % day)
            for b in plan.get("beats") or []:
                if b not in beat_ids:
                    raise StoryError("day_plan %s: unknown beat %r" % (day, b))
    for act in story.get("acts") or []:
        if not SLUG_RE.match(str(act.get("id") or "")):
            raise StoryError("act id %r is not a valid slug" % act.get("id"))
        check_casts("act " + act["id"], act)
        check_model("act " + act["id"], act)
        for s in act.get("shots") or []:
            check_shot("act " + act["id"], s)
    return story


def _seed(story_id, shot_id):
    """Stable per shot, never per day: the same beat keeps the same composition every day."""
    return int(hashlib.sha1(("%s:%s" % (story_id, shot_id)).encode()).hexdigest()[:8], 16) % (2 ** 31)


def character_for(story, cast_id, role):
    """CharacterForge slug a role is bound to in a cast: explicit binding, else <archetype>_<form>."""
    cast = story["casts"][cast_id]
    explicit = (cast.get("bindings") or {}).get(role)
    if explicit:
        return explicit
    return slugify_char("%s %s" % (story["roles"][role]["archetype"], cast["form"]))


def slugify_char(text):
    """CharacterForge's own slug rule (case kept): runs of non-alphanumerics become one underscore."""
    # NFC first: the same name in NFC and NFD form must give the same CharacterForge slug
    return re.sub(r"[^A-Za-z0-9]+", "_", unicodedata.normalize("NFC", str(text or ""))).strip("_")[:60]


def ramp_condition(ladder, ramp, day, days):
    """Ladder rung for `day` of `days`: a linear ramp from ramp.from to ramp.to (day 1 = from)."""
    a = ladder.index(ramp.get("from") or ladder[0])
    b = ladder.index(ramp.get("to") or ladder[-1])
    t = 0.0 if days <= 1 else (day - 1) / (days - 1)
    return ladder[int(round(a + (b - a) * t))]


def _shot(story, cast_id, sid, act, day, beat, roles, extra):
    ladder = story.get("ladder") or DEFAULT_LADDER
    chars = [{"role": r, "character": character_for(story, cast_id, r), "condition": roles[r] or ""} for r in roles]
    loc = (story.get("locations") or {}).get(beat.get("location"), "")
    setting = ", ".join(x for x in (loc, beat.get("action"), beat.get("camera"),
                                    "slightly more worn and weary than the day before" if extra.get("repeat") else "") if x)
    seed = beat.get("seed") if beat.get("seed") is not None else _seed(story["id"], beat["id"])
    if extra.get("repeat"):
        seed = _seed(story["id"], "%s:day%d" % (beat["id"], extra["day"]))
    scene = beat.get("scene")
    scene_id = scene.get(cast_id, "") if isinstance(scene, dict) else (scene if isinstance(scene, str) else "")
    return {"id": sid, "act": act, "day": day, "beat": beat["id"], "cast": cast_id, "characters": chars,
            "scene": scene_id, "model": (beat.get("model") or extra.get("model") or "").strip(), "extras": bool(beat.get("extras")),
            "reference": dict(beat.get("reference") or {}),
            "setting": setting, "location": beat.get("location") or "", "action": beat.get("action") or "",
            "camera": beat.get("camera") or "", "duration_s": round(float(beat.get("duration_s", 3)) * extra.get("scale", 1.0), 2),
            "overlay": ("DAY %d" % day) if day else "", "expression": beat.get("expression") or "flat",
            "seed": seed,
            "logo": beat.get("logo"), "pose": beat.get("pose") or "", "negative": beat.get("negative") or "",
            "parts": beat.get("parts") or {}, "layout": beat.get("layout") or {}, "part_poses": beat.get("part_poses") or {},
            **{k: beat[k] for k in ("cn_strength", "cn_end") if k in beat}}


LAYERED_SUFFIX = "-layered"


def split_cast(story, cast_id):
    """`goat` -> ("goat", False); `goat-layered` -> ("goat", True): the same cast drawn as layers."""
    if cast_id.endswith(LAYERED_SUFFIX) and cast_id not in story["casts"]:
        return cast_id[:-len(LAYERED_SUFFIX)], True
    return cast_id, False


def layerable(shot):
    """Layers can draw a shot when every character has its own action (one character always does). A shot that starts from a reference picture
    is drawn whole from that picture, never as layers."""
    if shot.get("reference"):
        return False
    roles = [c["role"] for c in shot["characters"]]
    return len(roles) <= 1 or all(r in (shot.get("parts") or {}) for r in roles)


def expand(story, cast_id):
    """Ordered shots of `story` rendered with cast `cast_id` (a list of plain dicts)."""
    validate(story)
    full_id = cast_id
    cast_id, layered = split_cast(story, cast_id)
    if cast_id not in story["casts"]:
        raise StoryError("unknown cast %r (have: %s)" % (cast_id, ", ".join(story["casts"])))
    ladder = story.get("ladder") or DEFAULT_LADDER
    shots = []
    loop = story.get("loop")
    if loop:
        days = int(loop["days"])
        beats = {b["id"]: b for b in loop.get("beats") or []}
        for day in range(1, days + 1):
            plan = (loop.get("day_plan") or {}).get(str(day)) or {}
            order = plan.get("beats") or list(beats)
            cond = ramp_condition(ladder, loop.get("ramp") or {}, day, days)
            # more days than rungs: a repeated rung gets its own seed and a "slightly worse" cue,
            # so consecutive days never render the same picture.
            repeat = day > 1 and cond == ramp_condition(ladder, loop.get("ramp") or {}, day - 1, days)
            for bid in order:
                b = beats[bid]
                names = list(b["roles"].keys()) if isinstance(b["roles"], dict) else list(b["roles"])
                given = b["roles"] if isinstance(b["roles"], dict) else {}
                roles = {r: ("" if given.get(r) == NO_CONDITION else given.get(r) or cond) for r in names}
                shots.append(_shot(story, cast_id, "d%02d_%s" % (day, bid), "loop", day, b, roles,
                                   {"scale": float(plan.get("duration_scale", 1.0)), "repeat": repeat, "day": day}))
    in_cast = lambda item: not item.get("casts") or cast_id in item["casts"]  # noqa: E731  (no `casts` = every cast)
    for act in story.get("acts") or []:
        if not in_cast(act):
            continue
        for s in act.get("shots") or []:
            if not in_cast(s):
                continue
            given = s["roles"] if isinstance(s["roles"], dict) else {r: "" for r in s["roles"]}
            roles = {r: ("" if c == NO_CONDITION else c) for r, c in given.items()}
            shots.append(_shot(story, cast_id, "%s_%s" % (act["id"], s["id"]), act["id"], 0, s, roles, {"model": act.get("model")}))
    for sh in shots:
        sh["cast"] = full_id
        sh["layered"] = layered and layerable(sh)
    ids = [s["id"] for s in shots]
    if len(set(ids)) != len(ids):
        raise StoryError("shot ids collide after expansion: %s" % sorted({i for i in ids if ids.count(i) > 1}))
    return shots


def total_duration(shots):
    return round(sum(s["duration_s"] for s in shots), 2)


MOTION_CYCLE = ("zoom_in", "pan_right", "zoom_out", "pan_left")


def timeline_from(story, shots, state, image_path, include=("approved", "rendered"), preview_base=""):
    """CutForge timeline for the shots that have a picture: `state` is the per-shot review state,
    `image_path(shot_id)` the file on disk. Shots whose status is not in `include` (rejected, or not
    rendered at all) are listed under `skipped`, never silently dropped. The first shot of each loop day
    carries its 'DAY n' overlay; camera moves rotate so neighbouring shots do not repeat one."""
    import os
    out, skipped, last_day = [], [], None
    for sh in shots:
        status = (state.get(sh["id"]) or {}).get("status") or "pending"
        path = image_path(sh["id"])
        if status not in include or not os.path.isfile(path):
            skipped.append({"id": sh["id"], "reason": "no image" if not os.path.isfile(path) else status})
            continue
        item = {"id": sh["id"], "image": path, "duration_s": sh["duration_s"], "status": status,
                "motion": "zoom_in" if sh.get("beat") == "blow" else MOTION_CYCLE[len(out) % len(MOTION_CYCLE)]}
        if preview_base:
            item["preview_url"] = "%s/api/stories/%s/shots/%s/%s/image" % (preview_base, story["id"], sh["cast"], sh["id"])
        if sh.get("overlay") and sh["day"] != last_day:
            item["overlay"] = {"text": sh["overlay"], "from_s": 0.0, "to_s": min(1.6, sh["duration_s"]), "position": "top_left"}
        last_day = sh["day"] if sh.get("overlay") else last_day
        out.append(item)
    return {"title": story.get("title") or story["id"], "slug": story["id"], "crossfade_s": 0.35, "shots": out, "skipped": skipped,
            "counts": {s: sum(1 for x in out if x["status"] == s) for s in ("approved", "rendered")}}
