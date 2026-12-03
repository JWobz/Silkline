"""Dump to tone (silkline/protocol/convert.py): the 13 captured presets
(preset_select_2.txt) turned into tone file sections.

The Line 6 symbol table isn't in the repo, so these tests use a stand-in: the names
protocol.md section 10 documents at their numbers, and "Knob<number>State" for every
other number. One test uses the real table when the app's files are installed.
"""
import tempfile
import unittest
from pathlib import Path

from silkline.protocol.convert import _panel_setting, _section, dump_to_tone
from silkline.protocol.dump import DumpCollector, block_models
from silkline.protocol.symbols import load_symbols
from silkline.protocol.tone import read_tone, write_tone
from silkline.service import APP_DATA_FOLDER
from tests.helpers import preset_select_section

PANEL_NAMES = ["FX1Mix", "FX1Post", "FX1Enable", "FX1MixType",
               "FX2Mix", "FX2Post", "FX2Enable", "FX2MixType",
               "FX3Mix", "FX3Post", "FX3Enable", "FX3MixType",
               "FX4Mix", "FX4Post", "FX4Enable", "AmpEnable", "CabEnable", "CabPost",
               "GateEnable", "VolumePost", "VolumePedalEnable", "WahEnable",
               "ChannelVolume", "PostCompEnable", "PostEQEnable"]

KNOWN = {
    **{0x326 + i: name + "State" for i, name in enumerate(PANEL_NAMES)},   # the panel, 74:3
    0x31C: "FX2Mix", 0x31E: "FX3Mix", 0x1A8: "Sens",                     # the FX knob's targets
    0x1C: "BassState", 0x1D: "MidState", 0x1E: "TrebleState", 0x33: "DriveState",
    0x20: "PresenceState", 0x01: "LevelState", 0x21A: "State",
}

NAMES = ["Bass", "Acoustic", "Clean 1: US Double", "Clean 2: Jazz Chorus", "Chime 1: Class-A",
         "Chime 2: Echoes", "Sugar Skull", "Crunch 2: Pasadena", "Jungle $lash",
         "Chunk 2: Phat Chunk", "Insane 1: Lunatic", "Insane 2: Criminal", "Vibe 1: Auto Wah"]

SECTIONS = ["amp", "cab", "compressor", "eq", "fx1", "fx2", "fx3", "gate", "global",
            "reverb", "volume", "wah"]


class StandIn:
    """ symbols[n] for the tests: KNOWN, `extra`, or "Knob<n>State". """

    def __init__(self, extra=None):
        self.names = {**KNOWN, **(extra or {})}

    def __getitem__(self, n):
        return self.names.get(n, f"Knob{n:X}State")


def dump(n):
    collector = DumpCollector()
    for message in preset_select_section("preset_select_2.txt", n):
        collector.offer(message)
    return collector


def tone(n, symbols=None):
    return dump_to_tone(dump(n), symbols or StandIn())


class TestEveryPreset(unittest.TestCase):
    def test_all_13_have_every_section(self):
        for n, name in enumerate(NAMES):
            with self.subTest(preset=name):
                t = tone(n)
                self.assertEqual(t.name, name)
                self.assertEqual(sorted(t.sections), SECTIONS)

    def test_every_stage_has_its_model(self):
        for n in range(13):
            for section, settings in tone(n).sections.items():
                if section != "global":
                    with self.subTest(preset=n, section=section):
                        self.assertIn("@model", settings)

    def test_written_and_read_back_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            for n in range(13):
                t = tone(n)
                path = Path(folder) / f"{n}.svl6p"
                write_tone(t, path)
                back = read_tone(path)
                self.assertEqual((back.name, back.sections), (t.name, t.sections))


class TestKnobs(unittest.TestCase):
    def test_the_amp(self):
        amp = tone(0).sections["amp"]
        self.assertEqual(amp["@model"], StandIn()[block_models(dump(0).data())[(0x2A, 0)]])
        expected = {"Bass": 0.50533, "Mid": 0.413648, "Treble": 0.248592,
                    "Drive": 0.622607, "Presence": 0.523777}
        self.assertEqual({k: amp[k] for k in expected}, expected)

    def test_floats_are_rounded_to_6_places(self):
        for value in tone(0).sections["amp"].values():
            if isinstance(value, float):
                self.assertEqual(value, round(value, 6))

    def test_whole_numbers_stay_whole(self):
        self.assertIsInstance(tone(0).sections["fx2"]["@mixtype"], int)

    def test_the_plain_state_record_is_left_out(self):
        fx1 = tone(0).sections["fx1"]                       # BassOverdrive has one
        self.assertNotIn("", fx1)
        self.assertEqual({k: fx1[k] for k in ("Bass", "Treble", "Drive")},
                         {"Bass": 0.445333, "Treble": 0.445333, "Drive": 0.796604})


class TestPanel(unittest.TestCase):
    def test_settings_land_in_their_sections(self):
        s = tone(0).sections
        self.assertEqual({k: s["fx2"][k] for k in ("@mix", "@post", "@enabled", "@mixtype")},
                         {"@mix": 0.401324, "@post": 0, "@enabled": 0, "@mixtype": 1})
        self.assertEqual(s["reverb"]["@mix"], 0.500762)
        self.assertEqual(s["amp"]["@volume"], 0.702241)
        self.assertEqual(s["amp"]["@enabled"], 1)
        self.assertEqual((s["volume"]["@enabled"], s["volume"]["@post"]), (1, 1))
        self.assertEqual(s["compressor"]["@enabled"], 1)
        self.assertEqual(s["eq"]["@enabled"], 0)

    def test_no_panel_names_left_as_knobs(self):
        for section in tone(0).sections.values():
            self.assertFalse(set(section) & set(PANEL_NAMES))

    def test_panel_setting(self):
        for name, expected in [("FX2MixType", ("fx2", "@mixtype")), ("FX4Mix", ("reverb", "@mix")),
                               ("FX1Enable", ("fx1", "@enabled")), ("CabPost", ("cab", "@post")),
                               ("VolumePedalEnable", ("volume", "@enabled")),
                               ("VolumePost", ("volume", "@post")),
                               ("PostCompEnable", ("compressor", "@enabled")),
                               ("PostEQEnable", ("eq", "@enabled")),
                               ("ChannelVolume", ("amp", "@volume")),
                               ("Banjo", None), ("FX9Mix", None), ("Mix", None)]:
            with self.subTest(name=name):
                self.assertEqual(_panel_setting(name), expected)

    def test_section(self):
        self.assertEqual(_section(0x23, 3), "compressor")
        self.assertEqual(_section(0x2A, 0), "amp")
        self.assertIsNone(_section(0x74, 3))


class TestCab(unittest.TestCase):
    def cab(self, n, model_id):
        number = block_models(dump(n).data())[(0x22, 3)]
        return tone(n, StandIn({number: model_id})).sections["cab"]

    def test_the_mic_is_split_off(self):
        for mic, number in [("57OnAxis", 0), ("57OffAxis", 1), ("421", 2), ("U67", 3)]:
            with self.subTest(mic=mic):
                cab = self.cab(0, "4x12Green25sStudio" + mic)
                self.assertEqual((cab["@model"], cab["@mic"]), ("4x12Green25sStudio", number))

    def test_no_mic_on_the_end(self):
        cab = self.cab(0, "SomeCab")
        self.assertEqual(cab["@model"], "SomeCab")
        self.assertNotIn("@mic", cab)

    def test_its_level_comes_from_the_reflections_block(self):
        self.assertEqual(self.cab(0, "SomeCab57OnAxis")["Level"], 0.0)

    def test_on_and_post_from_the_panel(self):
        cab = self.cab(2, "SomeCab57OnAxis")
        self.assertEqual((cab["@enabled"], cab["@post"]), (1, 1))


class TestGlobal(unittest.TestCase):
    def test_tempo_and_the_fx_knob(self):
        self.assertEqual(tone(0).sections["global"],
                         {"@tempo": 120.0, "@tweakgroup": "fx3", "@tweakparam": "@mix",
                          "@tweakmin": 0.0, "@tweakmax": 1.0})

    def test_a_tempo_with_a_fraction(self):
        self.assertEqual(tone(4).sections["global"]["@tempo"], 139.348007)

    def test_the_fx_knob_on_fx2(self):
        self.assertEqual(tone(3).sections["global"]["@tweakgroup"], "fx2")

    def test_a_smaller_range(self):
        self.assertEqual(tone(5).sections["global"]["@tweakmax"], 0.335609)

    def test_the_fx_knob_on_a_stage_knob(self):
        g = tone(12).sections["global"]                     # the auto-wah preset: mod's Sens
        self.assertEqual((g["@tweakgroup"], g["@tweakparam"]), ("fx2", "Sens"))


@unittest.skipUnless((APP_DATA_FOLDER / "defaultSymbolTable_Parker.bin").exists(),
                     "the Line 6 app's files aren't installed (silkline names)")
class TestWithTheRealTable(unittest.TestCase):
    def test_names_from_the_real_table(self):
        symbols = load_symbols(APP_DATA_FOLDER / "defaultSymbolTable_Parker.bin")
        s = dump_to_tone(dump(0), symbols).sections
        self.assertEqual(s["amp"]["@model"], "L6TubePreamp")
        self.assertEqual((s["cab"]["@model"], s["cab"]["@mic"]), ("2x12Line6Studio", 0))
        self.assertEqual(s["fx2"]["@model"], "AnalogChorus")
        self.assertEqual(s["fx2"]["SyncSelect"], 3)
        self.assertEqual(s["compressor"]["Thresh/G"], 0.859341)


if __name__ == "__main__":
    unittest.main()
