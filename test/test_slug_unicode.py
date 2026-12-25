"""Unicode normalization in name-to-key slugs: the same name typed in NFC and NFD form must key the same.

Run: python3 test/test_slug_unicode.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
from core import story  # noqa: E402

NFC = "caf\u00e9"    # precomposed e-acute
NFD = "cafe\u0301"   # e + combining acute accent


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

    def test_ascii_names_keep_their_existing_keys(self):
        self.assertEqual(story.slugify("sample character"), "barbarian_goat")
        self.assertEqual(story.slugify_char("Peasant_A goat"), "Peasant_A_goat")
        self.assertEqual(story.slugify_char("sample character"), "Barbarian_goat")


if __name__ == "__main__":
    unittest.main()
