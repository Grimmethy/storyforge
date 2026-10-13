"""Layered shots: a background and one sprite per character, generated separately and composited.

A single-pass image makes the model guess who is where (it adds stray goats, fuses two characters,
drifts species). Layering instead draws

    <OUT>/<story>/_layers/bg_<location>.png        one backdrop per location, reused by every day
    <OUT>/<story>/_layers/<shot>_<role>.png        a character on a plain ground, cut out (RGBA)

and pastes the sprites onto the backdrop like clip art: feet on a ground line, a soft contact shadow,
and a gentle pull of the sprite's colours toward the backdrop. Every layer is cached, so re-placing
a character (layout) never re-renders anything.

Cut-out uses rembg's `isnet-anime` model (U2NET_HOME, default <repo>/.models).
"""

import hashlib
import io
import os

from PIL import Image, ImageDraw, ImageFilter

SPRITE_SIZE = (896, 1152)
SPRITE_SETTING = ("full body, standing, simple background, plain flat pale background, "
                  "no ground, no scenery, no props on the ground, centered")
SPRITE_NEGATIVE = ("scenery, landscape, ground, floor, pedestal, platform, plinth, stone, grass, furniture, "
                   "text, caption, border, frame, multiple people, extra characters")
BG_SETTING = "empty scene, no people, no characters, no animals, wide establishing shot"
BG_NEGATIVE = "picture frame, framed painting, paper border, white margin, torn edges, table, person, people, character, animal, goat, pig, figure, silhouette, crowd, text"

_session = None


def layers_dir(out, story_id):
    return os.path.join(out, story_id, "_layers")


def _h(*parts):
    return hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:8]


def cut_out(img):
    """RGB image on a plain ground -> RGBA with the character alone."""
    global _session
    from rembg import new_session, remove
    if _session is None:
        os.environ.setdefault("U2NET_HOME", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), ".models"))
        _session = new_session("isnet-anime")
    return remove(img.convert("RGB"), session=_session)


def keep_main_figure(rgba, reach=8):
    """Drop everything that is not the character: companions, stones and paper scraps the model adds.
    Keeps the largest blob plus any blob within `reach` px of it (a held whip or torch)."""
    import numpy as np
    from scipy import ndimage
    a = np.array(rgba.split()[3])
    lab, n = ndimage.label(a > 24)
    if n <= 1:
        return rgba
    sizes = ndimage.sum(np.ones_like(a), lab, range(1, n + 1))
    main = lab == (int(np.argmax(sizes)) + 1)
    near = ndimage.binary_dilation(main, iterations=reach)
    keep = main.copy()
    for i in range(1, n + 1):
        if i != int(np.argmax(sizes)) + 1 and (near & (lab == i)).sum() > 0.5 * sizes[i - 1] and sizes[i - 1] < 0.15 * sizes.max():
            keep |= lab == i
    out = rgba.copy()
    out.putalpha(Image.fromarray((a * keep).astype("uint8")))
    return out


def trim_margin(img, frac=0.04):
    """Cut the painted-paper border off a backdrop and scale back to full size."""
    W, H = img.size
    box = (int(W * frac), int(H * frac), W - int(W * frac), H - int(H * frac))
    return img.crop(box).resize((W, H), Image.LANCZOS)


def crop_to_content(rgba, pad=0):
    box = rgba.split()[3].point(lambda a: 255 if a > 24 else 0).getbbox()
    if not box:
        raise RuntimeError("cut-out came back empty")
    return rgba.crop((max(0, box[0] - pad), max(0, box[1] - pad), min(rgba.width, box[2] + pad), min(rgba.height, box[3] + pad)))


def default_layout(n):
    """Left-to-right placement for `n` characters: x = centre (0..1), h = height as a fraction of the frame."""
    h = 0.82 if n == 1 else 0.74
    return [{"x": (i + 1) / (n + 1), "y": 0.97, "h": h, "flip": False} for i in range(n)]


def placements(shot):
    base = default_layout(len(shot["characters"]))
    given = shot.get("layout") or {}
    out = []
    for p, c in zip(base, shot["characters"]):
        p = dict(p)
        p.update(given.get(c["role"]) or {})
        out.append(p)
    return out


def _shadow(size, cx, cy, w):
    sh = Image.new("L", size, 0)
    ew, eh = int(w * 0.5), max(6, int(w * 0.07))
    ImageDraw.Draw(sh).ellipse((cx - ew, cy - eh, cx + ew, cy + eh), fill=110)
    return sh.filter(ImageFilter.GaussianBlur(max(4, eh)))


def _tint(sprite, bg, amount=0.14):
    """Pull the sprite's colours a little toward the backdrop's average so it sits in the light."""
    avg = bg.resize((1, 1), Image.LANCZOS).getpixel((0, 0))[:3]
    wash = Image.new("RGB", sprite.size, avg)
    rgb = Image.blend(sprite.convert("RGB"), wash, amount)
    out = rgb.convert("RGBA")
    out.putalpha(sprite.split()[3])
    return out


def composite(bg, sprites, places):
    """`sprites` are cropped RGBA images in left-to-right order; returns the finished RGB frame."""
    frame = bg.convert("RGB").copy()
    W, H = frame.size
    # far-to-near: lower feet are nearer, drawn last
    order = sorted(range(len(sprites)), key=lambda i: places[i]["y"])
    for i in order:
        p, spr = places[i], sprites[i]
        sc = (p["h"] * H) / spr.height
        spr = spr.resize((max(1, int(spr.width * sc)), max(1, int(p["h"] * H))), Image.LANCZOS)
        if p.get("flip"):
            spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
        x = int(p["x"] * W - spr.width / 2)
        y = int(p["y"] * H - spr.height)
        region = frame.crop((max(0, x), max(0, y), min(W, x + spr.width), min(H, y + spr.height)))
        spr = _tint(spr, region if region.width and region.height else frame)
        shadow = _shadow((W, H), int(p["x"] * W), int(p["y"] * H) - 2, spr.width * 0.8)
        dark = Image.new("RGB", (W, H), (30, 24, 20))
        frame.paste(dark, (0, 0), shadow)
        frame.paste(spr, (x, y), spr)
    return frame


def sprite_key(spec):
    return _h(spec["characters"][0]["name"], spec["characters"][0].get("condition"), spec["characters"][0].get("expression"),
              spec["setting"], spec["seed"], spec.get("model"), "v2", (spec.get("skeleton") or {}).get("people") is not None)


def build_sprite_spec(story, shot, char, part_text, seed, spec_base, pose="stand"):
    st = story.get("style") or {}
    spec = dict(spec_base)
    spec.update(characters=[char], setting=(part_text + ", " if part_text else "") + SPRITE_SETTING, seed=int(seed),
                width=SPRITE_SIZE[0], height=SPRITE_SIZE[1],
                negative=", ".join(x for x in (st.get("negative", ""), SPRITE_NEGATIVE) if x))
    from . import poses
    if pose != "none":
        spec["skeleton"] = {"people": poses.people(pose)}
        spec["cn_strength"] = st.get("cn_strength", 0.9)
        spec["cn_end"] = st.get("cn_end", 0.8)
    return spec


def build_bg_spec(story, shot, seed, spec_base):
    st = story.get("style") or {}
    loc = (story.get("locations") or {}).get(shot["location"]) or shot["setting"]
    spec = dict(spec_base)
    spec.update(characters=[], setting=loc + ", " + BG_SETTING, seed=int(seed),
                negative=", ".join(x for x in (st.get("negative", ""), BG_NEGATIVE) if x))
    spec.pop("skeleton", None)
    return spec


def load_image(data):
    return Image.open(io.BytesIO(data))
