"""Story model, expansion, rendering and review (python3 -m unittest discover -s test -p 'test_*.py')."""
import copy
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

TMP = tempfile.mkdtemp(prefix="sf-")
os.environ["STORYFORGE_OUT"] = os.path.join(TMP, "out")
os.environ["STORYFORGE_STORIES"] = os.path.join(TMP, "stories")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
from core import render, stories, story  # noqa: E402
import app as forge  # noqa: E402

# test_app imports the same modules first, so the env vars above may be too late: point them explicitly.
stories.DIR = os.environ["STORYFORGE_STORIES"]
render.OUT = os.environ["STORYFORGE_OUT"]

REPO = os.path.join(os.path.dirname(__file__), "..")
SAMPLE = json.load(open(os.path.join(REPO, "stories", "sample.json")))

MINI = {
    "id": "mini", "title": "Mini",
    "roles": {"worker": {"archetype": "Peasant_A"}, "boss": {"archetype": "Overseer"}},
    "casts": {"goat": {"form": "goat", "bindings": {"boss": "Overseer_pig"}}, "human": {"form": "human"}},
    "ladder": ["fresh", "worn", "wrecked"],
    "style": {"style": "watercolor", "cfg": 4.5},
    "locations": {"yard": "a yard"},
    "loop": {"days": 3, "ramp": {"from": "fresh", "to": "wrecked"},
             "beats": [{"id": "work", "location": "yard", "action": "digging", "roles": ["worker"], "duration_s": 4},
                       {"id": "hit", "location": "yard", "action": "whipped", "roles": {"boss": "none", "worker": ""}, "duration_s": 2}],
             "day_plan": {"3": {"beats": ["hit"], "duration_scale": 0.5}}},
    "acts": [{"id": "end", "shots": [{"id": "fire", "location": "yard", "roles": {"worker": "wrecked"}, "duration_s": 3}]}],
}


class Expand(unittest.TestCase):
    def test_roles_bind_to_each_cast(self):
        goat = {s["id"]: s for s in story.expand(MINI, "goat")}
        human = {s["id"]: s for s in story.expand(MINI, "human")}
        self.assertEqual(goat["d01_hit"]["characters"][0]["character"], "Overseer_pig")  # explicit binding
        self.assertEqual(goat["d01_work"]["characters"][0]["character"], "Peasant_A_goat")  # archetype + form
        self.assertEqual(human["d01_hit"]["characters"][0]["character"], "Overseer_human")
        self.assertEqual(list(goat), list(human))  # one shot list, two casts

    def test_condition_ramps_across_days_and_none_means_base_look(self):
        by = {s["id"]: s for s in story.expand(MINI, "goat")}
        self.assertEqual([by["d%02d_work" % d]["characters"][0]["condition"] for d in (1, 2)], ["fresh", "worn"])
        self.assertEqual(by["d03_hit"]["characters"][1]["condition"], "wrecked")
        self.assertEqual(by["d01_hit"]["characters"][0]["condition"], "")  # overseer: "none"

    def test_day_plan_drops_beats_and_scales_duration(self):
        ids = [s["id"] for s in story.expand(MINI, "goat")]
        self.assertEqual(ids, ["d01_work", "d01_hit", "d02_work", "d02_hit", "d03_hit", "end_fire"])
        self.assertEqual({s["id"]: s["duration_s"] for s in story.expand(MINI, "goat")}["d03_hit"], 1.0)

    def test_seed_is_fixed_per_beat_so_the_composition_repeats(self):
        by = {s["id"]: s for s in story.expand(MINI, "goat")}
        self.assertEqual(by["d01_work"]["seed"], by["d02_work"]["seed"])
        self.assertNotEqual(by["d01_work"]["seed"], by["d01_hit"]["seed"])

    def test_setting_joins_location_action_camera_and_overlay_names_the_day(self):
        s = story.expand(MINI, "goat")[0]
        self.assertEqual(s["setting"], "a yard, digging")
        self.assertEqual((s["overlay"], s["day"]), ("DAY 1", 1))
        self.assertEqual(story.expand(MINI, "goat")[-1]["overlay"], "")

    def test_unknown_cast(self):
        with self.assertRaisesRegex(story.StoryError, "unknown cast"):
            story.expand(MINI, "lizard")

    def test_the_shipped_story_expands(self):
        for cast in SAMPLE["casts"]:
            shots = story.expand(SAMPLE, cast)
            self.assertEqual(len(shots), 7)
            self.assertTrue(all(len(s["characters"]) <= 2 for s in shots))
        self.assertEqual(len({s["id"] for s in story.expand(SAMPLE, "animal")}), len(story.expand(SAMPLE, "animal")))


class Validate(unittest.TestCase):
    def bad(self, fn, msg):
        s = copy.deepcopy(MINI)
        fn(s)
        with self.assertRaisesRegex(story.StoryError, msg):
            story.validate(s)

    def test_rejects_structural_problems(self):
        self.bad(lambda s: s.update(id="Bad Id"), "story id")
        self.bad(lambda s: s["loop"]["beats"][0].update(roles=["worker", "boss", "worker2"]), "at most 2")
        self.bad(lambda s: s["loop"]["beats"][0].update(roles=["nobody"]), "unknown role")
        self.bad(lambda s: s["loop"]["beats"][0].update(location="moon"), "unknown location")
        self.bad(lambda s: s["loop"]["ramp"].update(to="dead"), "not in the ladder")
        self.bad(lambda s: s["loop"]["beats"][1].update(id="work"), "unique")
        self.bad(lambda s: s["loop"]["day_plan"].update({"9": {}}), "not a day")
        self.bad(lambda s: s["acts"][0]["shots"][0]["roles"].update(worker="dead"), "not in the ladder")
        self.bad(lambda s: s["loop"]["beats"][0].pop("roles"), "roles is required")

    def test_pose_must_exist_and_match_the_role_count(self):
        self.bad(lambda s: s["loop"]["beats"][1].update(pose="moonwalk"), "unknown pose")
        self.bad(lambda s: s["loop"]["beats"][0].update(pose="standing_pair"), "has 2 people but the shot has 1")
        s = copy.deepcopy(MINI)
        s["loop"]["beats"][1]["pose"] = "whip_over_cower"
        story.validate(s)
        self.assertEqual(story.expand(s, "goat")[1]["pose"], "whip_over_cower")

    def test_scene_only_shot_is_allowed(self):
        s = copy.deepcopy(MINI)
        s["acts"][0]["shots"][0]["roles"] = []
        story.validate(s)

    def test_the_shipped_story_is_valid(self):
        story.validate(SAMPLE)


class FakePF(BaseHTTPRequestHandler):
    SEEN = []

    def log_message(self, *a):
        pass

    def _send(self, body, ctype="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    def do_POST(self):
        FakePF.SEEN.append(json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}"))
        self._send({"job_id": "j%d" % len(FakePF.SEEN)})

    def do_GET(self):
        if self.path.startswith("/api/job/"):
            self._send({"status": "done", "images": ["2026-10/x_0.png"], "prompt_used": {"positive": "POS", "negative": "NEG"}})
        elif self.path.startswith("/api/image/"):
            self._send(b"\x89PNG\r\n\x1a\nfake", "image/png")
        else:
            self.send_error(404)


SRV = HTTPServer(("127.0.0.1", 0), FakePF)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
render.PF_URL = "http://127.0.0.1:%d" % SRV.server_port
render.CF_URL = "http://127.0.0.1:1"  # unreachable: outfit lookup must degrade to {}


def wait(jid):
    for _ in range(200):
        j = render.job(jid)
        if j["status"] != "running":
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stories.save(MINI)
        cls.c = forge.app.test_client()

    def test_list_get_and_shots(self):
        self.assertIn("mini", [s["id"] for s in self.c.get("/api/stories").get_json()])
        self.assertEqual(self.c.get("/api/stories/mini").get_json()["title"], "Mini")
        j = self.c.get("/api/stories/mini/shots?cast=human").get_json()
        self.assertEqual(len(j["shots"]), 6)
        self.assertEqual(j["total_duration_s"], 4 + 2 + 4 + 2 + 1 + 3)
        self.assertEqual(j["counts"], {"pending": 6})
        self.assertEqual(self.c.get("/api/stories/nope").status_code, 404)
        self.assertEqual(self.c.get("/api/stories/mini/shots?cast=lizard").status_code, 400)
        self.assertEqual(self.c.get("/api/stories/..%2Fx").status_code, 404)

    def test_save_validates(self):
        r = self.c.post("/api/stories", json=dict(MINI, id="Bad Id"))
        self.assertEqual(r.status_code, 400)

    def test_render_then_review_gate(self):
        FakePF.SEEN.clear()
        r = self.c.post("/api/stories/mini/render", json={"cast": "goat", "shots": ["d01_work", "d01_hit"]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["queued"], ["d01_work", "d01_hit"])
        j = wait(r.get_json()["job_id"])
        self.assertEqual((j["done"], j["failed"]), (["d01_work", "d01_hit"], {}))
        spec = FakePF.SEEN[0]
        self.assertEqual(spec["characters"][0]["name"], "Peasant_A_goat")
        self.assertEqual(spec["characters"][0]["condition"], "fresh")
        self.assertEqual(spec["characters"][0]["outfit"], {})  # CF unreachable: no crash, no outfit
        self.assertEqual(spec["style"], "watercolor")
        self.assertEqual(spec["seed"], story.expand(MINI, "goat")[0]["seed"])
        self.assertEqual(set(c["name"] for c in FakePF.SEEN[1]["characters"]), {"Overseer_pig", "Peasant_A_goat"})
        # image, sidecar and state exist
        self.assertEqual(self.c.get("/api/stories/mini/shots/goat/d01_work/image").status_code, 200)
        md = open(os.path.join(render.cast_dir("mini", "goat"), "d01_work.md"), encoding="utf-8").read()
        self.assertIn("[[Peasant A goat]]", md)
        self.assertIn("POS", md)
        shots = {s["id"]: s for s in self.c.get("/api/stories/mini/shots?cast=goat").get_json()["shots"]}
        self.assertEqual((shots["d01_work"]["status"], shots["d01_work"]["image"]), ("rendered", True))
        self.assertEqual(shots["d02_work"]["status"], "pending")
        # re-render skips what exists unless redo
        self.assertEqual(self.c.post("/api/stories/mini/render", json={"cast": "goat", "shots": ["d01_work"]}).get_json()["queued"], [])
        self.assertEqual(self.c.post("/api/stories/mini/render", json={"cast": "goat", "shots": ["d01_work"], "redo": True}).get_json()["queued"], ["d01_work"])
        wait(self.c.post("/api/stories/mini/render", json={"cast": "goat", "shots": ["d01_work"], "redo": True}).get_json()["job_id"])
        # only a human approve moves a shot on; unrendered shots cannot be approved
        self.assertEqual(self.c.post("/api/stories/mini/shots/goat/d01_work/approve", json={"note": "good"}).get_json()["status"], "approved")
        self.assertEqual(self.c.post("/api/stories/mini/shots/goat/d02_work/approve").status_code, 409)
        self.assertEqual(self.c.post("/api/stories/mini/shots/goat/d01_work/explode").status_code, 400)
        self.assertEqual(self.c.post("/api/stories/mini/shots/goat/d01_work/reset").get_json()["status"], "rendered")

    def test_a_posed_shot_sends_a_two_person_skeleton_in_role_order(self):
        s = copy.deepcopy(MINI)
        s["loop"]["beats"][1]["pose"] = "whip_over_cower"
        shot = story.expand(s, "goat")[1]
        spec = render.spec_for(s, shot, outfit_lookup=lambda slug: {})
        people = spec["skeleton"]["people"]
        self.assertEqual(len(people), 2)
        self.assertEqual(len(people[0]["pose_keypoints_2d"]), 54)  # 18 joints x (x, y, confidence)
        self.assertLess(people[0]["pose_keypoints_2d"][0], people[1]["pose_keypoints_2d"][0])  # A is left of B
        self.assertEqual(spec["characters"][0]["name"], "Overseer_pig")  # first role = person A
        self.assertNotIn("skeleton", render.spec_for(s, story.expand(s, "goat")[0], outfit_lookup=lambda slug: {}))

    def test_lying_side_pose_is_one_person_lying_horizontally_head_left(self):
        from core import poses
        self.assertEqual(poses.count("lying_side"), 1)
        k = poses.people("lying_side")[0]["pose_keypoints_2d"]
        self.assertEqual(len(k), 54)
        pt = lambda name: (k[poses.ORDER.index(name) * 3], k[poses.ORDER.index(name) * 3 + 1])  # noqa: E731
        self.assertLess(pt("nose")[0], pt("r_hip")[0])           # head left of the hips
        xs = [k[i] for i in range(0, 54, 3)]
        ys = [k[i] for i in range(1, 54, 3)]
        self.assertGreater(max(xs) - min(xs), 2 * (max(ys) - min(ys)))   # lying: wider than tall
        self.assertTrue(all(0 <= v <= 1 for v in xs + ys))

    def test_whip_catch_pose_two_people_the_wrists_meet_on_the_whip(self):
        from core import poses
        self.assertEqual(poses.count("whip_catch"), 2)
        a, b = [p["pose_keypoints_2d"] for p in poses.people("whip_catch")]
        for k in (a, b):
            self.assertEqual(len(k), 54)
            self.assertTrue(all(0 <= v <= 1 for v in k))
        pt = lambda k, name: (k[poses.ORDER.index(name) * 3], k[poses.ORDER.index(name) * 3 + 1])  # noqa: E731
        self.assertLess(pt(a, "nose")[0], pt(b, "nose")[0])                       # overseer (A) is left of the goat (B)
        # the overseer's whip hand and the goat's catching hand are close together (the whip is held between them), both raised
        wa, wb = pt(a, "l_wri"), pt(b, "r_wri")
        self.assertLess(abs(wa[0] - wb[0]), 0.12)
        self.assertLess(abs(wa[1] - wb[1]), 0.12)
        self.assertLess(wa[1], pt(a, "nose")[1] + 0.05)                            # raised to about head height or above

    def test_wipe_snout_pose_one_person_a_hand_up_at_the_face(self):
        from core import poses
        self.assertEqual(poses.count("wipe_snout"), 1)
        k = poses.people("wipe_snout")[0]["pose_keypoints_2d"]
        self.assertEqual(len(k), 54)
        self.assertTrue(all(0 <= v <= 1 for v in k))
        pt = lambda name: (k[poses.ORDER.index(name) * 3], k[poses.ORDER.index(name) * 3 + 1])  # noqa: E731
        nose, wri = pt("nose"), pt("r_wri")
        self.assertLess(abs(wri[0] - nose[0]), 0.08)                  # the wiping hand is at the face...
        self.assertLess(abs(wri[1] - nose[1]), 0.08)
        self.assertGreater(pt("l_wri")[1], pt("l_hip")[1] - 0.12)     # ...while the other hand hangs at the side

    def test_headbutt_ko_pose_goat_lunges_in_overseer_reels_back(self):
        from core import poses
        self.assertEqual(poses.count("headbutt_ko"), 2)
        a, b = [p["pose_keypoints_2d"] for p in poses.people("headbutt_ko")]
        pt = lambda k, name: (k[poses.ORDER.index(name) * 3], k[poses.ORDER.index(name) * 3 + 1])  # noqa: E731
        for k in (a, b):
            self.assertEqual(len(k), 54)
            self.assertTrue(all(0 <= v <= 1 for v in k))
        self.assertLess(pt(a, "nose")[0], pt(b, "nose")[0])                       # overseer left, goat right
        self.assertLess(abs(pt(a, "nose")[0] - pt(b, "nose")[0]), 0.22)           # the heads are in contact range
        self.assertLess(pt(a, "nose")[0], pt(a, "r_hip")[0] - 0.08)               # the overseer leans BACK (head well behind the hips)
        self.assertGreater(pt(b, "nose")[0], 0.25)
        self.assertLess(pt(b, "nose")[0], pt(b, "r_hip")[0] - 0.12)               # the goat leans FORWARD into it (head ahead of the hips)

    def test_story_actions_are_cast_neutral(self):
        # one action text serves every cast: the goat cast and the human cast get their species from the CHARACTER, never from the words
        words = ("goat", "pig", "horn", "hoof", "snout", "tusk")
        one_cast = lambda item: len(item.get("casts") or []) == 1  # noqa: E731  (a sequence built for ONE cast may name its species)
        for act in SAMPLE["acts"]:
            if one_cast(act):
                continue
            for sh in act["shots"]:
                if one_cast(sh):
                    continue
                low = (sh.get("action") or "").lower()
                for w in words:
                    self.assertNotIn(w, low, "%s/%s action names a species: %r" % (act["id"], sh["id"], sh.get("action")))
        for b in SAMPLE["loop"]["beats"]:
            low = (b.get("action") or "").lower()
            for w in words:
                self.assertNotIn(w, low, "loop beat %s action names a species" % b["id"])

    def test_club_beating_pose_two_people_victim_down_left_enforcer_swings_from_the_right(self):
        from core import poses
        self.assertEqual(poses.count("club_beating"), 2)          # PromptForge renders at most 2 characters per image
        v, e = [p["pose_keypoints_2d"] for p in poses.people("club_beating")]
        pt = lambda k, name: (k[poses.ORDER.index(name) * 3], k[poses.ORDER.index(name) * 3 + 1])  # noqa: E731
        for k in (v, e):
            self.assertEqual(len(k), 54)
            self.assertTrue(all(0 <= x <= 1 for x in k))
        self.assertLess(pt(v, "nose")[0], pt(e, "nose")[0])                       # victim (A) left, enforcer (B) right
        self.assertGreater(pt(v, "nose")[1], pt(e, "nose")[1] + 0.2)               # the victim is much lower: down on the ground
        self.assertLess(pt(e, "r_wri")[1], pt(e, "nose")[1])                       # the enforcer's near arm is raised above the head
        self.assertLess(abs(pt(e, "r_wri")[0] - pt(v, "nose")[0]), 0.3)            # and the club hand is out over the victim

    def test_a_beat_can_add_its_own_negative_and_other_beats_do_not_get_it(self):
        s = copy.deepcopy(MINI)
        s["loop"]["beats"][0]["negative"] = "wooden box, crate, coffin"
        shots = story.expand(s, "goat")
        spec = render.spec_for(s, shots[0], outfit_lookup=lambda slug: {})
        self.assertIn("wooden box, crate, coffin", spec["negative"])
        self.assertTrue(spec["negative"].startswith(s["style"].get("negative", "")))   # story-wide negative kept, beat's appended
        other = render.spec_for(s, shots[1], outfit_lookup=lambda slug: {})
        self.assertNotIn("coffin", other["negative"])

    def test_render_rejects_unknown_shots_and_casts(self):
        self.assertEqual(self.c.post("/api/stories/mini/render", json={"cast": "goat", "shots": ["zzz"]}).status_code, 400)
        self.assertEqual(self.c.post("/api/stories/mini/render", json={"cast": "lizard"}).status_code, 400)

    def test_promptforge_down_is_reported_per_job_not_a_crash(self):
        old = render.PF_URL
        render.PF_URL = "http://127.0.0.1:1"
        try:
            j = wait(self.c.post("/api/stories/mini/render", json={"cast": "human", "shots": ["d01_work", "d02_work"]}).get_json()["job_id"])
            self.assertEqual(j["done"], [])
            self.assertEqual(list(j["failed"]), ["d01_work"])  # stopped after the first connection refusal
        finally:
            render.PF_URL = old


SCENE_MINI = copy.deepcopy(MINI)
SCENE_MINI["id"] = "scenemini"
SCENE_MINI["style"]["width"] = 100
SCENE_MINI["style"]["height"] = 50
SCENE_MINI["acts"][0]["shots"][0]["scene"] = {"goat": "beating-scene"}


class FakeSF(BaseHTTPRequestHandler):
    """A tiny SceneForge: a red 300x200 PNG at /api/scenes/beating-scene/export, a non-image body
    at /api/scenes/badbody/export, and a 404 for everything else."""
    HITS = 0

    def log_message(self, *a):
        pass

    def do_GET(self):
        FakeSF.HITS += 1
        if self.path == "/api/scenes/beating-scene/export":
            from io import BytesIO
            from PIL import Image
            img = Image.new("RGB", (300, 200), (255, 0, 0))
            buf = BytesIO(); img.save(buf, "PNG")
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.end_headers()
            self.wfile.write(buf.getvalue())
        elif self.path == "/api/scenes/badbody/export":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"not an image")
        else:
            self.send_error(404)


SFSRV = HTTPServer(("127.0.0.1", 0), FakeSF)
threading.Thread(target=SFSRV.serve_forever, daemon=True).start()
render.SCENEFORGE_URL = "http://127.0.0.1:%d" % SFSRV.server_port


KREA = "krea2:krea2_turbo_int8_convrot.safetensors"


class ModelOverrideTest(unittest.TestCase):
    """`model` on an act or a shot picks the image engine for those shots (a Krea 2 sequence inside an SDXL story)."""

    def story(self, act_model=None, shot_model=None):
        s = copy.deepcopy(MINI)
        s["acts"] = [{"id": "gran", "shots": [{"id": "a", "location": "yard", "roles": {"worker": "wrecked"}, "duration_s": 3},
                                               {"id": "b", "location": "yard", "roles": {"worker": "wrecked"}, "duration_s": 3}]}]
        if act_model is not None:
            s["acts"][0]["model"] = act_model
        if shot_model is not None:
            s["acts"][0]["shots"][1]["model"] = shot_model
        return s

    def models(self, s):
        return {x["id"]: x["model"] for x in story.expand(s, "goat") if x["act"] == "gran"}

    def test_default_is_no_override(self):
        self.assertEqual(self.models(self.story()), {"gran_a": "", "gran_b": ""})

    def test_an_act_model_applies_to_all_its_shots_and_a_shot_model_wins(self):
        self.assertEqual(self.models(self.story(act_model=KREA)), {"gran_a": KREA, "gran_b": KREA})
        self.assertEqual(self.models(self.story(act_model=KREA, shot_model="other.safetensors")), {"gran_a": KREA, "gran_b": "other.safetensors"})
        self.assertEqual(self.models(self.story(shot_model=KREA)), {"gran_a": "", "gran_b": KREA})

    def test_validate_rejects_a_model_that_is_not_a_non_empty_string(self):
        for bad in ("", "  ", 5, ["x"], {"a": 1}):
            for where in ("act", "shot"):
                s = self.story(act_model=bad if where == "act" else None, shot_model=bad if where == "shot" else None)
                with self.assertRaisesRegex(story.StoryError, "model"):
                    story.validate(s)
        story.validate(self.story(act_model=KREA, shot_model="x.safetensors"))

    def sf(self, **shot):
        st = copy.deepcopy(MINI)
        sh = [x for x in story.expand(st, "goat") if x["id"] == "end_fire"][0]
        sh.update(shot)
        return st, sh

    def test_a_krea2_shot_goes_to_promptforge_with_a_sentence_lead_and_without_sdxl_controls(self):
        st, sh = self.sf(model=KREA, pose="whip_over_cower", parts={"worker": "flinching away"}, negative="gore, graphic injury",
                         action="the worker flinches as a whip cracks", camera="wide shot")
        sh["characters"] = sh["characters"][:1]
        spec = render.spec_for(st, sh, outfit_lookup=lambda slug: {})
        self.assertEqual(spec["model"], KREA)
        self.assertNotIn("cfg", spec)                                   # PromptForge applies Krea's turbo defaults
        self.assertNotIn("skeleton", spec)                              # no ControlNet for Krea 2
        self.assertEqual(spec["setting"], "none")                       # the sentence carries the scene, not the tag setting
        lead = spec["prompt_lead"]
        action = sh["action"][0].upper() + sh["action"][1:].rstrip(".")
        self.assertTrue(lead.startswith(action), lead)                   # what is HAPPENING comes first
        self.assertLess(lead.index(action), lead.index("Setting:"))
        self.assertIn("Setting: " + st["locations"][sh["location"]].strip(" ,"), lead)
        self.assertIn(sh["camera"], lead)
        self.assertIn("flinching away", lead)                           # the per-role part text
        self.assertIn("only one character", lead.lower())              # a lone character stays alone, said in words
        self.assertIn("no gore", lead.lower())                          # Krea has no negative prompt: the guardrail is in the sentence

    def test_a_shot_that_allows_extras_is_not_told_it_is_alone(self):
        st, sh = self.sf(model=KREA, extras=True)
        sh["characters"] = sh["characters"][:1]
        self.assertNotIn("only one character", render.spec_for(st, sh, outfit_lookup=lambda slug: {})["prompt_lead"].lower())

    def test_extras_comes_through_expansion_from_the_beat(self):
        s = copy.deepcopy(MINI)
        s["acts"][0]["shots"][0]["extras"] = True
        shots = {x["id"]: x for x in story.expand(s, "goat")}
        self.assertTrue(shots["end_fire"]["extras"])
        self.assertFalse(any(x["extras"] for i, x in shots.items() if i != "end_fire"))

    def test_an_sdxl_shot_is_unchanged(self):
        st, sh = self.sf(pose="whip_over_cower")
        sh["characters"] = sh["characters"][:2] if len(sh["characters"]) >= 2 else sh["characters"]
        spec = render.spec_for(st, sh, outfit_lookup=lambda slug: {})
        self.assertNotIn("prompt_lead", spec)
        self.assertIn("cfg", spec)
        self.assertIn("skeleton", spec)
        self.assertNotEqual(spec["setting"], "none")

    def test_the_story_style_model_still_applies_when_the_shot_names_none(self):
        st, sh = self.sf()
        st["style"]["model"] = "divingIllustrious_nijiMutedColorVAE.safetensors"
        self.assertEqual(render.spec_for(st, sh, outfit_lookup=lambda slug: {})["model"], "divingIllustrious_nijiMutedColorVAE.safetensors")


class CastFilterTest(unittest.TestCase):
    """`casts` on an act or a shot limits it to those casts: the goat film can have shots the human film does not."""

    def story(self, act_casts=None, shot_casts=None):
        s = copy.deepcopy(MINI)
        s["acts"] = [{"id": "gran", "shots": [{"id": "only", "location": "yard", "roles": {"worker": "wrecked"}, "duration_s": 3}]},
                     {"id": "end", "shots": [{"id": "fire", "location": "yard", "roles": {"worker": "wrecked"}, "duration_s": 3}]}]
        if act_casts is not None:
            s["acts"][0]["casts"] = act_casts
        if shot_casts is not None:
            s["acts"][0]["shots"][0]["casts"] = shot_casts
        return s

    def ids(self, s, cast):
        return [x["id"] for x in story.expand(s, cast) if x["act"] != "loop"]

    def test_no_casts_field_means_every_cast_as_before(self):
        s = self.story()
        self.assertEqual(self.ids(s, "goat"), ["gran_only", "end_fire"])
        self.assertEqual(self.ids(s, "human"), ["gran_only", "end_fire"])

    def test_a_shot_can_be_limited_to_one_cast(self):
        s = self.story(shot_casts=["goat"])
        self.assertEqual(self.ids(s, "goat"), ["gran_only", "end_fire"])
        self.assertEqual(self.ids(s, "human"), ["end_fire"])

    def test_an_act_can_be_limited_to_one_cast_and_order_is_kept(self):
        s = self.story(act_casts=["human"])
        self.assertEqual(self.ids(s, "human"), ["gran_only", "end_fire"])
        self.assertEqual(self.ids(s, "goat"), ["end_fire"])

    def test_the_layered_cast_follows_its_base_cast(self):
        s = self.story(shot_casts=["goat"])
        s["casts"]["goat"]["layered"] = True
        self.assertEqual([x["id"] for x in story.expand(s, "goat-layered") if x["act"] != "loop"], ["gran_only", "end_fire"])
        self.assertEqual([x["id"] for x in story.expand(s, "human") if x["act"] != "loop"], ["end_fire"])

    def test_validate_rejects_bad_casts_values(self):
        for bad in ([], "goat", ["nobody"], [3], ["goat", ""], {"goat": True}):
            for where in ("act", "shot"):
                s = self.story(act_casts=bad if where == "act" else None, shot_casts=bad if where == "shot" else None)
                with self.assertRaisesRegex(story.StoryError, "casts"):
                    story.validate(s)

    def test_validate_accepts_known_casts(self):
        story.validate(self.story(act_casts=["goat", "human"], shot_casts=["goat"]))


class SceneValidate(unittest.TestCase):
    def check(self, scene):
        s = copy.deepcopy(SCENE_MINI)
        s["acts"][0]["shots"][0]["scene"] = scene
        story.validate(s)

    def test_accepts_a_string_scene(self):
        self.check("beating-scene")

    def test_accepts_a_per_cast_scene_object(self):
        self.check({"goat": "beating-goat-1a2b3c"})

    def test_rejects_empty_string_number_list_and_bad_per_cast_values(self):
        for bad in ("", 42, ["x"], {"goat": 99}, {"goat": ""}):
            with self.assertRaisesRegex(story.StoryError, "scene"):
                self.check(bad)


class SceneExpand(unittest.TestCase):
    def test_the_cast_that_named_the_scene_gets_it_and_others_get_none(self):
        goat = {s["id"]: s for s in story.expand(SCENE_MINI, "goat")}
        human = {s["id"]: s for s in story.expand(SCENE_MINI, "human")}
        self.assertEqual(goat["end_fire"]["scene"], "beating-scene")
        self.assertEqual(human["end_fire"]["scene"], "")
        self.assertTrue(all("scene" in s for s in story.expand(SCENE_MINI, "goat")))

    def test_a_string_scene_goes_to_every_cast(self):
        s = copy.deepcopy(SCENE_MINI)
        s["acts"][0]["shots"][0]["scene"] = "beating-scene"
        self.assertEqual({x["id"]: x["scene"] for x in story.expand(s, "human")}["end_fire"], "beating-scene")


class SceneRender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stories.save(copy.deepcopy(SCENE_MINI))
        cls.c = forge.app.test_client()

    def shot(self, sid):
        return {s["id"]: s for s in self.c.get("/api/stories/scenemini/shots?cast=goat").get_json()["shots"]}[sid]

    def test_redo_re_exports_from_sceneforge(self):
        stories.save(copy.deepcopy(SCENE_MINI))
        FakeSF.HITS = 0
        j = wait(self.c.post("/api/stories/scenemini/render",
                            json={"cast": "goat", "shots": ["end_fire"], "redo": True}).get_json()["job_id"])
        self.assertEqual(j["done"], ["end_fire"])
        self.assertEqual(FakeSF.HITS, 1)

    def test_scene_failures_are_isolated_per_shot(self):
        for scene_id in ("missing-scene", "badbody"):
            stories.save(dict(copy.deepcopy(SCENE_MINI), **{"acts": [{"id": "end",
                "shots": [{"id": "fire", "location": "yard", "roles": {"worker": "wrecked"},
                            "duration_s": 3, "scene": scene_id}]}]}))
            FakePF.SEEN.clear()
            j = wait(self.c.post("/api/stories/scenemini/render",
                                json={"cast": "goat", "shots": ["end_fire", "d01_work"], "redo": True}).get_json()["job_id"])
            self.assertEqual(j["done"], ["d01_work"], scene_id)          # the ordinary shot still renders
            self.assertIn("end_fire", j["failed"], scene_id)             # only the scene shot fails
            self.assertIn("404" if scene_id == "missing-scene" else "not an image", j["failed"]["end_fire"])
        old = render.SCENEFORGE_URL
        render.SCENEFORGE_URL = "http://127.0.0.1:1"                     # unreachable
        try:
            stories.save(copy.deepcopy(SCENE_MINI))
            j = wait(self.c.post("/api/stories/scenemini/render",
                                json={"cast": "goat", "shots": ["end_fire", "d01_work"], "redo": True}).get_json()["job_id"])
            self.assertEqual(j["done"], ["d01_work"])
            self.assertIn("cannot reach SceneForge", j["failed"]["end_fire"])
        finally:
            render.SCENEFORGE_URL = old

    def test_a_job_with_a_scene_shot_and_an_ordinary_shot_renders_each_by_its_own_route(self):
        stories.save(copy.deepcopy(SCENE_MINI))
        FakePF.SEEN.clear()
        FakeSF.HITS = 0
        j = wait(self.c.post("/api/stories/scenemini/render",
                            json={"cast": "goat", "shots": ["end_fire", "d01_work"], "redo": True}).get_json()["job_id"])
        self.assertEqual((sorted(j["done"]), j["failed"]), (["d01_work", "end_fire"], {}))
        self.assertEqual(FakeSF.HITS, 1)                                  # SceneForge: the scene shot only
        self.assertEqual(len(FakePF.SEEN), 1)                             # PromptForge: the ordinary shot only
        self.assertEqual({k: self.shot(k)["status"] for k in ("end_fire", "d01_work")}, {"end_fire": "rendered", "d01_work": "rendered"})

    def test_scene_shot_never_calls_promptforge_and_writes_image_and_sidecar(self):
        stories.save(copy.deepcopy(SCENE_MINI))
        FakePF.SEEN.clear()
        FakeSF.HITS = 0
        r = self.c.post("/api/stories/scenemini/render", json={"cast": "goat", "shots": ["end_fire"], "redo": True})
        self.assertEqual(r.status_code, 200)
        j = wait(r.get_json()["job_id"])
        self.assertEqual((j["done"], j["failed"]), (["end_fire"], {}))
        self.assertEqual(len(FakePF.SEEN), 0)                            # PromptForge was never called
        self.assertEqual(FakeSF.HITS, 1)
        from PIL import Image
        img = Image.open(render.image_path("scenemini", "goat", "end_fire"))
        self.assertEqual(img.size, (100, 50))                            # the story's style size, from 300x200
        self.assertEqual(img.getpixel((50, 25)), (255, 0, 0))
        md = open(os.path.join(render.cast_dir("scenemini", "goat"), "end_fire.md"), encoding="utf-8").read()
        self.assertIn("beating-scene", md)                               # the scene id
        self.assertIn(render.SCENEFORGE_URL, md)                         # and its URL
        self.assertIn("300x200", md)                                     # the original size
        self.assertEqual(self.shot("end_fire")["status"], "rendered")


class SceneTimeline(unittest.TestCase):
    def test_timeline_includes_a_rendered_scene_shot(self):
        import tempfile
        shots = story.expand(SCENE_MINI, "goat")
        d = tempfile.mkdtemp()
        for i in (shots[0]["id"], "end_fire"):                           # one ordinary + the scene shot
            open(os.path.join(d, i + ".png"), "wb").write(b"x")
        state = {i: {"status": "rendered"} for i in (shots[0]["id"], "end_fire")}
        tl = story.timeline_from(SCENE_MINI, shots, state, lambda i: os.path.join(d, i + ".png"))
        self.assertIn("end_fire", [x["id"] for x in tl["shots"]])
        self.assertEqual(tl["counts"]["rendered"], 2)


if __name__ == "__main__":
    unittest.main()


class RepeatedRungTest(unittest.TestCase):
    def test_no_two_consecutive_days_share_a_seed_or_prompt(self):
        s = copy.deepcopy(SAMPLE)
        s["loop"]["days"] = 7                                  # more days than ladder rungs, so rungs repeat
        shots = story.expand(s, "animal")
        for beat in ("search", "rest"):
            days = [x for x in shots if x["beat"] == beat]
            keys = [(x["seed"], x["setting"], x["characters"][0]["condition"]) for x in days]
            self.assertEqual(len(keys), 7)
            self.assertEqual(len(keys), len(set(keys)), beat)


class LoneCharacterTest(unittest.TestCase):
    def test_single_character_shot_negates_companions(self):
        from server.core import render
        shot = {"characters": [{"character": "Peasant_A_goat", "condition": ""}], "setting": "x", "seed": 1}
        neg = render.spec_for({"style": {"negative": "blurry"}}, shot, outfit_lookup=lambda s: {})["negative"]
        self.assertIn("extra characters", neg)
        shot["extras"] = True
        self.assertNotIn("extra characters", render.spec_for({}, shot, outfit_lookup=lambda s: {})["negative"])


class LayerTest(unittest.TestCase):
    def test_layered_cast_and_eligibility(self):
        s = copy.deepcopy(SAMPLE)
        s["loop"]["beats"][0]["parts"] = {"hero": {"pose": "stand", "x": 0.5, "y": 0.9, "h": 0.6}}
        shots = {x["id"]: x for x in story.expand(s, "animal-layered")}
        self.assertTrue(shots["d01_search"]["layered"])
        self.assertEqual(shots["d01_search"]["cast"], "animal-layered")
        self.assertFalse(shots["d01_rest"]["layered"])       # two roles, no parts: single pass
        self.assertFalse(any(x["layered"] for x in story.expand(s, "animal")))

    def test_composite_places_feet_on_the_ground_line_and_keeps_main_figure(self):
        from PIL import Image
        from server.core import layers
        bg = Image.new("RGB", (400, 200), (200, 200, 255))
        spr = Image.new("RGBA", (40, 100), (200, 0, 0, 255))
        out = layers.composite(bg, [spr], [{"x": 0.5, "y": 0.9, "h": 0.5, "flip": False}])
        self.assertEqual(out.size, (400, 200))
        self.assertNotEqual(out.getpixel((200, 150)), (200, 200, 255))   # sprite body
        self.assertEqual(out.getpixel((10, 10)), (200, 200, 255))        # untouched sky
        two = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        two.paste((0, 0, 0, 255), (10, 10, 110, 190))                    # the figure
        two.paste((0, 0, 0, 255), (160, 150, 190, 190))                  # a far-off stray
        self.assertEqual(layers.keep_main_figure(two).split()[3].getpixel((175, 170)), 0)


class TimelineTest(unittest.TestCase):
    def test_timeline_includes_unapproved_skips_rejected_and_missing(self):
        import tempfile
        from server.core import story as st
        s = copy.deepcopy(SAMPLE)
        s["loop"]["days"] = 6
        shots = st.expand(s, "animal")
        d = tempfile.mkdtemp()
        have = [x["id"] for x in shots[:6]]
        for i in have:
            open(os.path.join(d, i + ".png"), "wb").write(b"x")
        state = {have[0]: {"status": "approved"}, have[1]: {"status": "rendered"}, have[2]: {"status": "rejected"},
                 have[3]: {"status": "rendered"}, have[4]: {"status": "rendered"}, have[5]: {"status": "rendered"}}
        tl = st.timeline_from(s, shots, state, lambda i: os.path.join(d, i + ".png"))
        self.assertEqual([x["id"] for x in tl["shots"]], [have[0], have[1], have[3], have[4], have[5]])
        reasons = {x["id"]: x["reason"] for x in tl["skipped"]}
        self.assertEqual(reasons[have[2]], "rejected")
        self.assertEqual(reasons[shots[10]["id"]], "no image")
        self.assertEqual(tl["shots"][0]["overlay"]["text"], "DAY 1")
        self.assertNotIn("overlay", tl["shots"][1])           # same day: one overlay per day
        self.assertEqual(tl["counts"], {"approved": 1, "rendered": 4})
