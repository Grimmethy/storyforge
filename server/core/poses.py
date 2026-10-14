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


def _seated_profile(cx, facing):
    """Seated in profile at a table, facing right (facing=+1) or left (-1): upright torso, thigh
    forward, shin down, near forearm reaching toward the middle of the table. A front-on seated
    skeleton is indistinguishable from a standing one to ControlNet; the side view is not."""
    f = facing
    x = lambda dx: cx + f * dx  # noqa: E731  (offset along the facing direction)
    nose = (x(0.040), 0.30)
    p = {"nose": nose, "neck": (x(0.0), 0.38),
         "r_sho": (x(-0.012), 0.40), "l_sho": (x(0.012), 0.40),
         "r_elb": (x(0.020), 0.52), "l_elb": (x(0.055), 0.50),
         "r_wri": (x(0.075), 0.58), "l_wri": (x(0.115), 0.58),
         "r_hip": (x(-0.020), 0.65), "l_hip": (x(0.005), 0.65),
         "r_knee": (x(0.095), 0.67), "l_knee": (x(0.115), 0.67),
         "r_ank": (x(0.100), 0.88), "l_ank": (x(0.120), 0.88),
         "r_eye": (x(0.020), 0.285), "l_eye": (x(0.042), 0.285), "r_ear": (x(-0.010), 0.30), "l_ear": (x(0.000), 0.30)}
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


def _lying_side(head_x=0.20, y=0.56):
    """One person lying on their side across the lower middle of the frame, head left, knees bent,
    both hands drawn up under the chin (pulling a blanket over themselves). Both shoulders and both
    hips are listed (one above the other) so ControlNet reads a body on its side, not a standing one."""
    nose = (head_x, y - 0.06)
    p = {"nose": nose, "neck": (head_x + 0.09, y - 0.01),
         "r_sho": (head_x + 0.10, y - 0.09), "l_sho": (head_x + 0.11, y + 0.07),
         "r_elb": (head_x + 0.19, y + 0.00), "l_elb": (head_x + 0.20, y + 0.11),
         "r_wri": (head_x + 0.07, y + 0.02), "l_wri": (head_x + 0.08, y + 0.07),
         "r_hip": (head_x + 0.35, y - 0.05), "l_hip": (head_x + 0.36, y + 0.08),
         "r_knee": (head_x + 0.50, y - 0.07), "l_knee": (head_x + 0.52, y + 0.06),
         "r_ank": (head_x + 0.64, y - 0.01), "l_ank": (head_x + 0.66, y + 0.10),
         "r_eye": (head_x - 0.01, y - 0.09), "l_eye": (head_x - 0.01, y - 0.03),
         "r_ear": (head_x + 0.04, y - 0.09), "l_ear": (head_x + 0.04, y - 0.01)}
    return p


def _headbutt_ko():
    """Two people, A (left) reeling back off their feet and B (right) lunging head-first into them, hand dragging a whip.
    A: torso tilted well back (head behind the hips), one arm flung back, the other grasping at air where the whip was.
    B: torso pitched forward and low, head down and ahead of the hips, one arm braced forward, the other hauling the whip back."""
    a = {"nose": (0.22, 0.34), "neck": (0.27, 0.42), "r_sho": (0.24, 0.45), "l_sho": (0.30, 0.40),
         "r_elb": (0.17, 0.52), "r_wri": (0.12, 0.44), "l_elb": (0.36, 0.34), "l_wri": (0.40, 0.26),
         "r_hip": (0.34, 0.64), "l_hip": (0.38, 0.60), "r_knee": (0.30, 0.80), "l_knee": (0.40, 0.78),
         "r_ank": (0.27, 0.94), "l_ank": (0.44, 0.92),
         "r_eye": (0.205, 0.325), "l_eye": (0.225, 0.325), "r_ear": (0.19, 0.34), "l_ear": (0.25, 0.335)}
    b = {"nose": (0.36, 0.40), "neck": (0.44, 0.42), "r_sho": (0.43, 0.45), "l_sho": (0.47, 0.40),
         "r_elb": (0.40, 0.53), "r_wri": (0.35, 0.60), "l_elb": (0.58, 0.40), "l_wri": (0.72, 0.46),
         "r_hip": (0.60, 0.56), "l_hip": (0.64, 0.53), "r_knee": (0.60, 0.74), "l_knee": (0.72, 0.70),
         "r_ank": (0.58, 0.92), "l_ank": (0.78, 0.88),
         "r_eye": (0.345, 0.385), "l_eye": (0.375, 0.38), "r_ear": (0.335, 0.40), "l_ear": (0.405, 0.395)}
    return [a, b]


POSES = {
    # A (left) is down on the ground cowering with both arms over their head; B (right) swings a club down at them from the right
    # (the mirror of whip_over_cower, so a beating does not repeat the whipping's composition). Role order: [victim, enforcer].
    "club_beating": [_cowering(0.34),
                     _standing(0.70, r_elb=(0.58, 0.18), r_wri=(0.48, 0.07))],
    # A (left, the overseer) brings a whip down; B (right, the goat) snaps a hand up and catches it mid-strike: the two wrists meet.
    "whip_catch": [_standing(0.30, l_elb=(0.40, 0.22), l_wri=(0.49, 0.14)),
                   _standing(0.70, r_elb=(0.60, 0.24), r_wri=(0.55, 0.14))],
    # A reels backward knocked off their feet while B drives their head into them (the headbutt) and hauls the whip back.
    "headbutt_ko": _headbutt_ko(),
    # One person standing, front-facing, one hand raised to the face (wiping a snout), the other arm hanging.
    "wipe_snout": [_standing(0.5, r_elb=(0.435, 0.25), r_wri=(0.485, 0.15))],
    # One person asleep on their side, head left, hands at the chin (the sleep card).
    "lying_side": [_lying_side()],
    # One person, front-facing, centred: pins a lone sprite to a single body (no companions).
    "stand": [_standing(0.5)],
    "cower": [_cowering(0.5)],
    # standing with one arm raised high (a whip, a torch)
    "arm_up": [_standing(0.5, l_elb=(0.61, 0.20), l_wri=(0.65, 0.08))],
    # A (left) stands over B (right) with an arm raised high, B crouched shielding their head.
    "whip_over_cower": [_standing(0.30, l_elb=(0.41, 0.20), l_wri=(0.47, 0.08), r_elb=(0.245, 0.37), r_wri=(0.25, 0.49)),
                        _cowering(0.70)],
    # Two people side by side, facing the camera.
    "standing_pair": [_standing(0.32), _standing(0.68)],
    # Two people seated facing each other in profile across a small table (sharing a meal).
    "seated_pair": [_seated_profile(0.30, +1), _seated_profile(0.70, -1)],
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
