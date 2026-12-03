"""The tone library (silkline/library.py): adding tones, duplicates and name clashes,
free names, renaming and removing into the bin.

Every test uses its own temporary folder, never the real library.
"""
import tempfile
import unittest
from pathlib import Path

from silkline.library import BIN, Library, NameTaken, ToneExists, file_name
from silkline.protocol.tone import Tone, read_tone, write_tone


def sound(bass):
    """Sections for a small tone; a different `bass` makes a different sound."""
    return {"amp": {"@model": "BritPlexiJumpLead", "Bass": bass}, "global": {"@tempo": 120.0}}


class Temp(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.folder = Path(self._dir.name) / "tones"
        self.library = Library(self.folder)

    def add(self, name, bass):
        tone = Tone(name, sound(bass))
        self.library.add(tone)
        return tone

    def names(self):
        return [t.name for t in self.library.tones()]

    def files(self, folder=None):
        return sorted(p.name for p in (folder or self.folder).glob("*.svl6p"))


class TestEmpty(Temp):
    def test_no_folder_yet(self):
        self.assertEqual(self.library.tones(), [])
        self.assertIsNone(self.library.get("Crunch"))

    def test_add_makes_the_folder(self):
        self.add("Crunch", 0.5)
        self.assertEqual(self.files(), ["Crunch.svl6p"])

    def test_home_is_expanded(self):
        self.assertNotIn("~", str(Library("~/tones").folder))


class TestAdd(Temp):
    def test_added_tones_read_back(self):
        self.add("Crunch", 0.5)
        tone = self.library.get("Crunch")
        self.assertEqual((tone.name, tone.sections), ("Crunch", sound(0.5)))

    def test_sorted_by_name_any_case(self):
        for i, name in enumerate(["lead", "Crunch", "ambient", "Bass"]):
            self.add(name, i)
        self.assertEqual(self.names(), ["ambient", "Bass", "Crunch", "lead"])

    def test_get_any_case(self):
        self.add("Crunch", 0.5)
        self.assertEqual(self.library.get("cRUNCH").name, "Crunch")

    def test_the_same_sound_twice(self):
        self.add("Crunch", 0.5)
        with self.assertRaises(ToneExists) as caught:
            self.add("My Crunch", 0.5)
        self.assertEqual(caught.exception.existing, "Crunch")
        self.assertEqual(self.names(), ["Crunch"])

    def test_the_same_name_twice(self):
        self.add("Crunch", 0.5)
        with self.assertRaises(NameTaken):
            self.add("crunch", 0.9)
        self.assertEqual(self.library.get("Crunch").sections, sound(0.5))   # not overwritten

    def test_clashes_are_value_errors(self):
        # So the prompt's onecmd prints them as a red message, not a crash.
        self.assertTrue(issubclass(ToneExists, ValueError))
        self.assertTrue(issubclass(NameTaken, ValueError))


class TestFileNames(Temp):
    def test_unsafe_characters(self):
        self.assertEqual(file_name('AC/DC: "Back"?'), "AC_DC_ _Back__.svl6p")

    def test_a_name_with_a_slash_stays_in_the_folder(self):
        self.add("AC/DC", 0.5)
        self.assertEqual(self.files(), ["AC_DC.svl6p"])
        self.assertEqual(self.names(), ["AC/DC"])          # the name itself is kept

    def test_files_that_are_not_tones_are_skipped(self):
        self.add("Crunch", 0.5)
        (self.folder / "broken.svl6p").write_text("not json", encoding="utf-8")
        (self.folder / "notes.txt").write_text("hello", encoding="utf-8")
        self.assertEqual(self.names(), ["Crunch"])

    def test_a_file_dropped_in_by_hand(self):
        # Any file name works; the tone's own name is what counts.
        self.folder.mkdir(parents=True)
        write_tone(Tone("Lead", sound(0.7)), self.folder / "x.svl6p")
        self.assertEqual(self.library.get("lead").name, "Lead")


class TestFreeName(Temp):
    def test_a_free_name_is_kept(self):
        self.assertEqual(self.library.free_name("Crunch"), "Crunch")

    def test_counts_from_2(self):
        self.add("Crunch", 0.1)
        self.assertEqual(self.library.free_name("Crunch"), "Crunch (2)")
        self.add("Crunch (2)", 0.2)
        self.assertEqual(self.library.free_name("crunch"), "crunch (3)")


class TestRename(Temp):
    def test_rename(self):
        self.add("Crunch", 0.5)
        self.library.rename("crunch", "Heavy")
        self.assertEqual(self.names(), ["Heavy"])
        self.assertEqual(self.files(), ["Heavy.svl6p"])     # the old file is gone
        self.assertEqual(self.library.get("Heavy").sections, sound(0.5))

    def test_only_the_capitals(self):
        self.add("crunch", 0.5)
        self.library.rename("crunch", "Crunch")
        self.assertEqual(self.names(), ["Crunch"])
        self.assertEqual(len(self.files()), 1)

    def test_the_same_name(self):
        self.add("Crunch", 0.5)
        self.library.rename("Crunch", "Crunch")
        self.assertEqual(self.names(), ["Crunch"])         # not lost

    def test_a_name_in_use(self):
        self.add("Crunch", 0.5)
        self.add("Lead", 0.9)
        with self.assertRaises(NameTaken):
            self.library.rename("Crunch", "lead")
        self.assertEqual(self.names(), ["Crunch", "Lead"])
        self.assertEqual(self.library.get("Lead").sections, sound(0.9))

    def test_no_such_tone(self):
        with self.assertRaises(KeyError):
            self.library.rename("Nothing", "Something")

    def test_a_hand_named_file(self):
        self.folder.mkdir(parents=True)
        write_tone(Tone("Lead", sound(0.7)), self.folder / "x.svl6p")
        self.library.rename("Lead", "Solo")
        self.assertEqual(self.files(), ["Solo.svl6p"])


class TestRemove(Temp):
    def test_goes_to_the_bin(self):
        self.add("Crunch", 0.5)
        self.add("Lead", 0.9)
        self.library.remove("crunch")
        self.assertEqual(self.names(), ["Lead"])
        self.assertEqual(self.files(self.folder / BIN), ["Crunch.svl6p"])
        self.assertEqual(read_tone(self.folder / BIN / "Crunch.svl6p").sections, sound(0.5))

    def test_removed_twice_keeps_both(self):
        self.add("Crunch", 0.5)
        self.library.remove("Crunch")
        self.add("Crunch", 0.6)
        self.library.remove("Crunch")
        self.assertEqual(self.files(self.folder / BIN), ["Crunch (2).svl6p", "Crunch.svl6p"])

    def test_a_removed_tone_can_be_added_again(self):
        self.add("Crunch", 0.5)
        self.library.remove("Crunch")
        self.add("Crunch", 0.5)                             # the bin doesn't count as a duplicate
        self.assertEqual(self.names(), ["Crunch"])

    def test_no_such_tone(self):
        with self.assertRaises(KeyError):
            self.library.remove("Nothing")


if __name__ == "__main__":
    unittest.main()
