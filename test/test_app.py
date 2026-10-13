import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))
import app as forge


class StubTests(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()

    def test_health(self):
        r = self.c.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["app"], "storyforge")

    def test_config_lists_the_contract(self):
        j = self.c.get("/api/storyforge/config").get_json()
        self.assertFalse(j["stub"])
        self.assertGreaterEqual(len(j["routes"]), 1)

    def test_backlog_parsed(self):
        sections = {s["section"]: s["items"] for s in self.c.get("/api/backlog").get_json()}
        self.assertTrue(sections["Next build"])
        self.assertTrue(all(i["done"] for i in sections["Done"]))

    def test_unknown_api_is_404_json(self):
        r = self.c.get("/api/nope")
        self.assertEqual(r.status_code, 404)

    def test_index_served(self):
        self.assertEqual(self.c.get("/").status_code, 200)


if __name__ == "__main__":
    unittest.main()
