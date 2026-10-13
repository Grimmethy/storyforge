"""Pose library: normalised COCO-18 skeletons that PromptForge turns into ControlNet guidance.

Without a skeleton PromptForge's two-character mode (regional prompts, A left / B right) lets the
two figures fuse into one. A pose names where each person stands, so a shot with `pose: "whip_over_cower"`
sends PromptForge `skeleton.people` and the two roles keep their own bodies. People are listed LEFT
to RIGHT on screen: the first role of the shot is person A (left), the second person B (right).

Coordinates are fractions of the canvas (0..1), y down, in COCO-18 order (OpenPose naming: the
person's own right/left, so "r_" points sit on the viewer's left for a figure facing the camera).
"""

ORDER = ["nose", "neck", "r_sho", "r_elb", "r_wri", "l_sho", "l_elb", "l_wri", "r_hip", "r_knee", "r_ank",
         "l_hip", "l_knee", "l_ank", "r_eye", "l_eye", "r_ear", "l_ear"]


def _person(**pts):
    missing = [k for k in ORDER if k not in pts]
    if missing:
        raise ValueError("pose person is missing joints: %s" % ", ".join(missing))
    flat = []
    for k in ORDER:
        x, y = pts[k]
        flat += [round(x, 4), round(y, 4), 1.0]
    return flat


def _face(nose, dx=0.012, dy=0.012):
    """Eyes and ears around a nose point (a head seen from the front)."""
    x, y = nose
    return {"r_eye": (x - dx, y - dy), "l_eye": (x + dx, y - dy), "r_ear": (x - 2.2 * dx, y), "l_ear": (x + 2.2 * dx, y)}


def _standing(cx, scale=1.0, **over):
    """A relaxed front-facing standing figure centred on x=cx, ~0.76 of the canvas high."""
    s = scale
    top = 0.12
    nose = (cx, top + 0.02)
    p = {"nose": nose, "neck": (cx, top + 0.12 * s),
         "r_sho": (cx - 0.045 * s, top + 0.13 * s), "r_elb": (cx - 0.06 * s, top + 0.26 * s), "r_wri": (cx - 0.055 * s, top + 0.38 * s),
         "l_sho": (cx + 0.045 * s, top + 0.13 * s), "l_elb": (cx + 0.06 * s, top + 0.26 * s), "l_wri": (cx + 0.055 * s, top + 0.38 * s),
         "r_hip": (cx - 0.03 * s, top + 0.38 * s), "r_knee": (cx - 0.035 * s, top + 0.56 * s), "r_ank": (cx - 0.04 * s, top + 0.76 * s),
         "l_hip": (cx + 0.03 * s, top + 0.38 * s), "l_knee": (cx + 0.035 * s, top + 0.56 * s), "l_ank": (cx + 0.04 * s, top + 0.76 * s)}
    p.update(_face(nose))
    p.update(over)
    return p


def _seated(cx):
    """Seated at a table, facing the camera: a SHORT torso (the legs are hidden behind the table),
    forearms resting forward on the table, hips only a little above the knees."""
    nose = (cx, 0.34)
    p = {"nose": nose, "neck": (cx, 0.44), "r_sho": (cx - 0.055, 0.45), "r_elb": (cx - 0.075, 0.56), "r_wri": (cx - 0.035, 0.63),
         "l_sho": (cx + 0.055, 0.45), "l_elb": (cx + 0.075, 0.56), "l_wri": (cx + 0.035, 0.63),
         "r_hip": (cx - 0.04, 0.68), "r_knee": (cx - 0.06, 0.76), "r_ank": (cx - 0.055, 0.91),
         "l_hip": (cx + 0.04, 0.68), "l_knee": (cx + 0.06, 0.76), "l_ank": (cx + 0.055, 0.91)}
    p.update(_face(nose))
    return p


def _cowering(cx):
    """Crouched with both arms raised to shield the head."""
    nose = (cx, 0.50)
    p = {"nose": nose, "neck": (cx, 0.57), "r_sho": (cx - 0.05, 0.58), "r_elb": (cx - 0.075, 0.50), "r_wri": (cx - 0.045, 0.40),
         "l_sho": (cx + 0.05, 0.58), "l_elb": (cx + 0.075, 0.50), "l_wri": (cx + 0.045, 0.40),
         "r_hip": (cx - 0.035, 0.74), "r_knee": (cx - 0.075, 0.82), "r_ank": (cx - 0.05, 0.92),
         "l_hip": (cx + 0.035, 0.74), "l_knee": (cx + 0.075, 0.82), "l_ank": (cx + 0.05, 0.92)}
    p.update(_face(nose, 0.010, 0.010))
    return p


POSES = {
    # A (left) stands over B (right) with an arm raised high, B crouched shielding their head.
    "whip_over_cower": [_standing(0.30, l_elb=(0.41, 0.20), l_wri=(0.47, 0.08), r_elb=(0.245, 0.37), r_wri=(0.25, 0.49)),
                        _cowering(0.70)],
    # Two people side by side, facing the camera.
    "standing_pair": [_standing(0.32), _standing(0.68)],
    # Two people seated close together at a table (sharing a meal).
    "seated_pair": [_seated(0.36), _seated(0.64)],
}


def names():
    return sorted(POSES)


def people(name):
    """`skeleton.people` for PromptForge: one {pose_keypoints_2d} per person, left to right."""
    if name not in POSES:
        raise KeyError(name)
    return [{"pose_keypoints_2d": _person(**p)} for p in POSES[name]]


def count(name):
    return len(POSES[name])
