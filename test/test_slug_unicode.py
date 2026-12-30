"""Unicode normalization in name-to-key slugs (server/core/story.py, module core.story): the same name typed in NFC and NFD form must key the same.

Covers slugify, slugify_char, character_for and expand (the entry point that binds roles to characters).

Run: python3 test/test_slug_unicode.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import story  # noqa: E402

NFC = "caf\u00e9"    # precomposed e-acute
NFD = "cafe\u0301"   # e + combining acute accent


def minimal_story(archetype):
    return {"id": "s", "title": "t",
            "roles": {"r": {"archetype": archetype}},
            "casts": {"goat": {"form": "goat"}},
            "ladder": ["fresh", "worn"],
            "style": {"style": "watercolor", "cfg": 4.5},
            "locations": {"yard": "a yard"},
            "loop": {"days": 1, "ramp": {"from": "fresh", "to": "fresh"},
                     "beats": [{"id": "work", "location": "yard", "action": "digging",
                                "roles": ["r"], "duration_s": 4}]}}


class TestSlugUnicode(unittest.TestCase):
    def test_slugify_nfc_and_nfd_give_the_same_key(self):
        self.assertEqual(story.slugify(NFC), story.slugify(NFD))

    def test_slugify_char_nfc_and_nfd_give_the_same_key(self):
        self.assertEqual(story.slugify_char(NFC), story.slugify_char(NFD))

    def test_character_for_nfc_and_nfd_archetype_give_the_same_character(self):
        def build(archetype):
            return {"casts": {"goat": {"form": "goat"}},
                    "roles": {"r": {"archetype": archetype}}}
        self.assertEqual(story.character_for(build(NFC), "goat", "r"),
                         story.character_for(build(NFD), "goat", "r"))

    def test_expand_binds_nfc_and_nfd_archetype_to_the_same_character(self):
        shots_nfc = story.expand(minimal_story(NFC), "goat")
        shots_nfd = story.expand(minimal_story(NFD), "goat")
        self.assertTrue(shots_nfc)
        self.assertEqual([s["id"] for s in shots_nfc], [s["id"] for s in shots_nfd])
        self.assertEqual([s["characters"][0]["character"] for s in shots_nfc],
                         [s["characters"][0]["character"] for s in shots_nfd])

    def test_ascii_names_keep_their_existing_keys(self):
        self.assertEqual(story.slugify("Barbarian Goat"), "barbarian_goat")
        self.assertEqual(story.slugify_char("Peasant_A goat"), "Peasant_A_goat")
        self.assertEqual(story.slugify_char("Barbarian goat"), "Barbarian_goat")


if __name__ == "__main__":
    unittest.main()
