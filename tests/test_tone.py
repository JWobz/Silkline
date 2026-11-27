"""Tone files (silkline/protocol/tone.py): reading and checking Line 6 tone files
(.svl6p), writing them, and telling whether two tones are the same.

The tone files here are made in the tests, in the Line 6 layout (protocol.md section
10, "Tone files and the dump"); the app's own files aren't in the repo.
"""
import json
import tempfile
import unittest
from pathlib import Path

from silkline.protocol.tone import DEVICE, SCHEMA, Tone, ToneError, read_tone, same_tone, write_tone

SECTIONS = {
    "amp": {"@model": "BritPlexiJumpLead", "Bass": 0.57, "Drive": 0.795276, "@volume": 0.52},
    "cab": {"@model": "4x12Green25sStudio", "@mic": 2, "Level": 0},
    "fx1": {"@model": "ClassicDistortion", "Drive": 0.51, "@enabled": 1, "@mix": 1},
    "reverb": {"@model": "RichChamber2", "Decay": 0.28, "@enabled": 0},
    "global": {"@tempo": 142.563},
}


def line6_file(name="Crunch", sections=None, device=2228229, **extra):
    """ The JSON of a tone file the way the Line 6 app writes it. """
    raw = {"version": 5, "schema": SCHEMA,
           "data": {"meta": {"name": name, "application": "Spider Remote", "author": "Line 6"},
                    "device": device, "device_version": 16778081,
                    "tone": SECTIONS if sections is None else sections}}
    raw.update(extra)
    return raw


class Temp(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)

    def file(self, content, name="crunch.svl6p"):
        path = self.root / name
        if isinstance(content, (dict, list)):
            content = json.dumps(content)
        if isinstance(content, str):
            path.write_text(content, encoding="utf-8")
        else:
            path.write_bytes(content)
        return path


class TestReadTone(Temp):
    def test_a_line6_file(self):
        tone = read_tone(self.file(line6_file()))
        self.assertEqual(tone.name, "Crunch")
        self.assertEqual(tone.sections, SECTIONS)
        self.assertEqual(tone.device, 2228229)

    def test_text_paths_work(self):
        self.assertEqual(read_tone(str(self.file(line6_file()))).name, "Crunch")

    def test_a_mki_tone_keeps_its_device(self):
        self.assertEqual(read_tone(self.file(line6_file(device=2228226))).device, 2228226)

    def test_no_name_uses_the_file_name(self):
        raw = line6_file()
        del raw["data"]["meta"]["name"]
        self.assertEqual(read_tone(self.file(raw, "My Tone.svl6p")).name, "My Tone")

    def test_no_device_means_this_amp(self):
        raw = line6_file()
        del raw["data"]["device"]
        self.assertEqual(read_tone(self.file(raw)).device, DEVICE)

    def bad(self, content, name="crunch.svl6p"):
        with self.assertRaises(ToneError) as caught:
            read_tone(self.file(content, name))
        return str(caught.exception)

    def test_not_json(self):
        self.assertIn("crunch.svl6p", self.bad("this is not json"))

    def test_not_text(self):
        self.bad(b"\xff\xd8\xff\xe0 a jpeg")

    def test_a_missing_file(self):
        with self.assertRaises(ToneError):
            read_tone(self.root / "nowhere.svl6p")

    def test_the_wrong_schema(self):
        self.assertIn("not a Line 6 tone file", self.bad(line6_file(schema="L6Setlist")))

    def test_json_that_is_not_an_object(self):
        self.bad([1, 2, 3])

    def test_no_tone(self):
        raw = line6_file()
        del raw["data"]["tone"]
        self.assertIn("no tone", self.bad(raw))

    def test_a_tone_without_an_amp(self):
        sections = {k: v for k, v in SECTIONS.items() if k != "amp"}
        self.assertIn("no tone", self.bad(line6_file(sections=sections)))

    def test_bad_files_are_value_errors(self):
        # So the prompt's onecmd prints them as a red message, not a crash.
        self.assertTrue(issubclass(ToneError, ValueError))


class TestWriteTone(Temp):
    def test_round_trip(self):
        path = self.root / "out.svl6p"
        write_tone(Tone("Crunch", SECTIONS), path)
        back = read_tone(path)
        self.assertEqual((back.name, back.sections, back.device), ("Crunch", SECTIONS, DEVICE))

    def test_the_line6_layout(self):
        path = self.root / "out.svl6p"
        write_tone(Tone("Crunch", SECTIONS), path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((raw["schema"], raw["version"]), (SCHEMA, 5))
        self.assertEqual(raw["data"]["meta"]["name"], "Crunch")
        self.assertEqual(raw["data"]["meta"]["application"], "Silkline")
        self.assertIsInstance(raw["data"]["meta"]["modifieddate"], int)
        self.assertEqual(raw["data"]["tone"], SECTIONS)

    def test_keeps_the_device(self):
        path = self.root / "out.svl6p"
        write_tone(Tone("Old", SECTIONS, 2228226), path)
        self.assertEqual(read_tone(path).device, 2228226)

    def test_readable_text(self):
        path = self.root / "out.svl6p"
        write_tone(Tone("Crunch", SECTIONS), path)
        self.assertGreater(len(path.read_text(encoding="utf-8").splitlines()), 5)   # indented, not one line


class TestSameTone(unittest.TestCase):
    def test_the_name_does_not_count(self):
        self.assertTrue(same_tone(Tone("A", SECTIONS), Tone("B", json.loads(json.dumps(SECTIONS)))))

    def test_one_knob_differs(self):
        changed = json.loads(json.dumps(SECTIONS))
        changed["amp"]["Bass"] = 0.6
        self.assertFalse(same_tone(Tone("A", SECTIONS), Tone("A", changed)))

    def test_a_missing_stage_differs(self):
        fewer = {k: v for k, v in SECTIONS.items() if k != "reverb"}
        self.assertFalse(same_tone(Tone("A", SECTIONS), Tone("A", fewer)))


if __name__ == "__main__":
    unittest.main()
