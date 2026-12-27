"""A shot can start from a reference picture (2026-11-09, friction item 28): `reference` {gallery, denoise?, background?, prompt?} on a shot makes StoryForge render it
through PromptForge's image-to-image route (/api/regenerate with `from_gallery`) instead of building a character-preset request for /api/generate, so an
approved look (Fox in his nightgown, Owl in the cartoon style) can be pinned. Validation names the act and shot, a referenced shot has one role and
no scene, and every other kind of shot renders exactly as before. PromptForge is faked by a local server of this file's own (the existing FakePF decodes
every POST as JSON, and this route is form-encoded): no PromptForge, no ComfyUI, no GPU (python3 -m unittest discover -s test -p 'test_*.py')."""
import copy
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import render, story  # noqa: E402

KREA = "krea2:krea2_turbo_int8_convrot.safetensors"
REF = {"gallery": "2026-11/a58c15f2_0.png", "denoise": 0.7, "prompt": "he wears the same purple silk nightgown and floppy nightcap"}
STORY = {
    "id": "reftest", "title": "Reference test",
    "roles": {"fox": {"archetype": "Example_Fox", "label": "Fox"}, "owl": {"archetype": "Owl", "label": "Owl"}},
    "casts": {"film": {"form": "animal", "bindings": {"fox": "Example_Fox", "owl": "Owl"}}},
    "style": {"style": "none", "model": KREA, "width": 768, "height": 1152, "negative": ""},
    "locations": {"bath": "a cozy bathroom with a closed toilet seat"},
    "acts": [{"id": "bath", "shots": [
        {"id": "brush", "roles": ["fox"], "location": "bath", "camera": "medium shot, locked-off camera", "duration_s": 3,
         "action": "Fox sits on the closed toilet seat brushing his teeth over a huge book", "reference": REF},
        {"id": "wave", "roles": ["owl"], "location": "bath", "action": "Owl waves", "duration_s": 2},
    ]}],
}


class FakePromptForge(BaseHTTPRequestHandler):
    """Records every request (method, path, content type, raw body) and answers like PromptForge: a job id, a finished job, an image."""
    SEEN = []

    def log_message(self, *a):
        pass

    def _send(self, body, ctype="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        FakePromptForge.SEEN.append({"method": "POST", "path": self.path, "ctype": self.headers.get("Content-Type"), "raw": raw})
        self._send({"job_id": "job%d" % len(FakePromptForge.SEEN)})

    def do_GET(self):
        if self.path.startswith("/api/job/"):
            self._send({"status": "done", "images": ["2026-11/out_0.png"], "prompt_used": {"positive": "POS", "negative": "NEG"}})
        elif self.path.startswith("/api/image/"):
            self._send(b"\x89PNG\r\n\x1a\nfake", "image/png")
        else:
            self.send_error(404)


def posts():
    return [r for r in FakePromptForge.SEEN if r["method"] == "POST"]


def form(raw):
    return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode()).items()}


def with_ref(**changes):
    s = copy.deepcopy(STORY)
    s["acts"][0]["shots"][0]["reference"] = dict(REF, **changes)
    return s


def without(key):
    s = copy.deepcopy(STORY)
    del s["acts"][0]["shots"][0]["reference"][key]
    return s


class ValidateTest(unittest.TestCase):
    def test_a_good_reference_is_accepted_and_the_optional_parts_may_be_left_out(self):
        story.validate(STORY)
        story.validate(with_ref(background="#f4e8cd"))
        story.validate(with_ref(background="f4e8cd", denoise=1))
        s = copy.deepcopy(STORY)
        s["acts"][0]["shots"][0]["reference"] = {"gallery": "2026-11/a58c15f2_0.png"}
        story.validate(s)

    def test_each_bad_part_is_refused_with_an_error_that_names_the_act_and_shot(self):
        bad = [({"gallery": "../x/y.png"}, "gallery"), ({"gallery": "/etc/a.png"}, "gallery"), ({"gallery": "nofolder.png"}, "gallery"),
               ({"gallery": "2026-11/a.txt"}, "gallery"), ({"gallery": "a/b/c.png"}, "gallery"), ({"gallery": ""}, "gallery"), ({"gallery": 5}, "gallery"),
               ({"denoise": 0.1}, "denoise"), ({"denoise": 1.5}, "denoise"), ({"denoise": "x"}, "denoise"), ({"denoise": True}, "denoise"),
               ({"background": "zz"}, "background"), ({"background": "#12345"}, "background"), ({"prompt": 5}, "prompt")]
        for change, word in bad:
            with self.assertRaises(story.StoryError, msg=str(change)) as cm:
                story.validate(with_ref(**change))
            self.assertIn("act bath/brush: reference", str(cm.exception), change)
            self.assertIn(word, str(cm.exception), change)

    def test_a_missing_gallery_a_non_object_and_an_unknown_key_are_refused(self):
        with self.assertRaises(story.StoryError) as cm:
            story.validate(without("gallery"))
        self.assertIn("gallery", str(cm.exception))
        s = copy.deepcopy(STORY)
        s["acts"][0]["shots"][0]["reference"] = "2026-11/a58c15f2_0.png"
        with self.assertRaises(story.StoryError) as cm:
            story.validate(s)
        self.assertIn("must be an object", str(cm.exception))
        with self.assertRaises(story.StoryError) as cm:
            story.validate(with_ref(denoize=0.5))                            # a typo is named, not silently ignored
        self.assertIn("denoize", str(cm.exception))

    def test_a_reference_needs_one_role_and_cannot_be_combined_with_a_scene(self):
        two = copy.deepcopy(STORY)
        two["acts"][0]["shots"][0]["roles"] = ["fox", "owl"]
        two["acts"][0]["shots"][0]["pose"] = ""
        with self.assertRaises(story.StoryError) as cm:
            story.validate(two)
        self.assertIn("one character", str(cm.exception))
        scene = copy.deepcopy(STORY)
        scene["acts"][0]["shots"][0]["scene"] = "sample-scene"
        with self.assertRaises(story.StoryError) as cm:
            story.validate(scene)
        self.assertIn("scene", str(cm.exception))


class ExpandTest(unittest.TestCase):
    def test_the_reference_rides_on_the_expanded_shot_and_other_shots_have_none(self):
        shots = {s["id"]: s for s in story.expand(STORY, "film")}
        self.assertEqual(shots["bath_brush"]["reference"], REF)
        self.assertEqual(shots["bath_wave"]["reference"], {})

    def test_the_expanded_reference_is_a_copy_not_the_storys_own_dict(self):
        shots = {s["id"]: s for s in story.expand(STORY, "film")}
        shots["bath_brush"]["reference"]["denoise"] = 0.99
        self.assertEqual(STORY["acts"][0]["shots"][0]["reference"]["denoise"], 0.7)

    def test_a_referenced_shot_is_never_drawn_as_layers_but_a_plain_one_still_can_be(self):
        shots = {s["id"]: s for s in story.expand(STORY, "film-layered")}
        self.assertFalse(shots["bath_brush"]["layered"])
        self.assertTrue(shots["bath_wave"]["layered"])


class RenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), FakePromptForge)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.tmp = tempfile.mkdtemp(prefix="sf-ref-")

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        FakePromptForge.SEEN.clear()
        self.saved = (render.PF_URL, render.CF_URL, render.OUT)
        render.PF_URL = "http://127.0.0.1:%d" % self.srv.server_port
        render.CF_URL = "http://127.0.0.1:1"                     # unreachable: the outfit lookup degrades to {}
        render.OUT = self.tmp
        self.shots = {s["id"]: s for s in story.expand(STORY, "film")}

    def tearDown(self):
        render.PF_URL, render.CF_URL, render.OUT = self.saved

    def test_the_request_is_the_scene_sentence_then_the_references_own_text_with_the_shots_seed_and_model(self):
        req = render.reference_request(STORY, self.shots["bath_brush"])
        self.assertEqual(req["from_gallery"], "2026-11/a58c15f2_0.png")
        self.assertEqual(req["prompt"], "Fox sits on the closed toilet seat brushing his teeth over a huge book. Setting: a cozy bathroom with a closed toilet seat. "
                                        "medium shot, locked-off camera. he wears the same purple silk nightgown and floppy nightcap")
        self.assertEqual((req["denoise"], req["seed"], req["model"]), (0.7, int(self.shots["bath_brush"]["seed"]), KREA))
        self.assertNotIn("background", req)

    def test_denoise_defaults_to_065_and_a_background_colour_is_passed_when_given(self):
        s = copy.deepcopy(STORY)
        s["acts"][0]["shots"][0]["reference"] = {"gallery": "2026-11/a58c15f2_0.png", "background": "#f4e8cd"}
        shot = {x["id"]: x for x in story.expand(s, "film")}["bath_brush"]
        req = render.reference_request(s, shot)
        self.assertEqual((req["denoise"], req["background"]), (0.65, "#f4e8cd"))
        self.assertTrue(req["prompt"].endswith("medium shot, locked-off camera"))        # no trailing text when the reference has none

    def test_a_shots_own_model_wins_over_the_storys(self):
        shot = dict(self.shots["bath_brush"], model="novaFurryXL_ilV140.safetensors")
        self.assertEqual(render.reference_request(STORY, shot)["model"], "novaFurryXL_ilV140.safetensors")

    def test_pf_regenerate_posts_a_urlencoded_form_to_the_regenerate_route_and_returns_the_polled_image(self):
        req = render.reference_request(STORY, self.shots["bath_brush"])
        png, result = render.pf_regenerate(req)
        sent = posts()
        self.assertEqual(len(sent), 1)
        self.assertEqual((sent[0]["path"], sent[0]["ctype"]), ("/api/regenerate", "application/x-www-form-urlencoded"))
        f = form(sent[0]["raw"])
        self.assertEqual((f["from_gallery"], f["denoise"], f["model"], f["seed"]), ("2026-11/a58c15f2_0.png", "0.7", KREA, str(req["seed"])))
        self.assertEqual(f["prompt"], req["prompt"])
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertEqual(result["gallery_file"], "2026-11/out_0.png")

    def test_a_job_that_is_not_accepted_is_a_runtime_error(self):
        with self.assertRaises(RuntimeError) as cm:
            render._wait_for_job({"error": "image and prompt are required"})
        self.assertIn("image and prompt are required", str(cm.exception))

    def test_a_referenced_shot_renders_through_regenerate_never_generate_and_records_the_reference(self):
        sidecar = render.render_shot(STORY, self.shots["bath_brush"])
        self.assertEqual([r["path"] for r in posts()], ["/api/regenerate"])
        md = open(sidecar, encoding="utf-8").read()
        self.assertIn('"mode": "reference"', md)
        self.assertIn("2026-11/a58c15f2_0.png", md)
        self.assertIn("denoise 0.7", md)
        self.assertIn("purple silk nightgown", md)
        self.assertTrue(os.path.isfile(render.image_path("reftest", "film", "bath_brush")))
        st = render.load_state("reftest", "film")["bath_brush"]
        self.assertEqual((st["status"], st["gallery_file"]), ("rendered", "2026-11/out_0.png"))

    def test_a_plain_shot_in_the_same_story_still_goes_through_generate_with_the_same_sentence_as_before(self):
        render.render_shot(STORY, self.shots["bath_wave"])
        sent = posts()
        self.assertEqual([r["path"] for r in sent], ["/api/generate"])
        self.assertEqual(sent[0]["ctype"], "application/json")
        spec = json.loads(sent[0]["raw"])
        self.assertEqual(spec["prompt_lead"], "Owl waves. Setting: a cozy bathroom with a closed toilet seat. only one character in the scene")
        self.assertEqual(spec["characters"][0]["name"], "Owl")


if __name__ == "__main__":
    unittest.main()
