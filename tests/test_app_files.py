"""Copying the Line 6 app's files (silkline/app_files.py, and `silkline import` in cli.py).

The tests build a fake res folder in a temporary directory: a small symbol table in the
app's layout (test_symbols.make_table), two .models files, the preset file Silkline will
use in 1.1, and files it doesn't want (other amps' tables, an unrelated file).
"""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from silkline import app_files, cli
from tests.test_symbols import make_table

AMPS = [{"symbolicID": "ClassA30TopBoost", "name": "1967 Class A-30 Top Boost"},
        {"symbolicID": "DoubleVerb", "name": "1965 Double Verb"}]
REVERBS = [{"symbolicID": "ClassicSpring", "name": "Spring"}]


def fake_res(folder):
    """ A res folder like the app's, in `folder`. """
    folder.mkdir(parents=True, exist_ok=True)
    (folder / app_files.TABLE).write_bytes(make_table(["Level", "ClassA30TopBoost", "DoubleVerb"]))
    (folder / "amps.models").write_text(json.dumps(AMPS), encoding="utf-8")
    (folder / "reverbs.models").write_text(json.dumps(REVERBS), encoding="utf-8")
    (folder / "default_preset_parker.json").write_text("{}", encoding="utf-8")
    (folder / "defaultSymbolTable_AEON.bin").write_bytes(make_table(["Other"]))   # another amp
    (folder / "readme.txt").write_text("not wanted")
    return folder


class Temp(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name)


class TestFindRes(Temp):
    def test_the_res_folder_itself(self):
        res = fake_res(self.root / "res")
        self.assertEqual(app_files.find_res(res), res)

    def test_the_folder_it_is_in(self):
        res = fake_res(self.root / "Spider V Remote" / "res")
        self.assertEqual(app_files.find_res(self.root / "Spider V Remote"), res)

    def test_text_works_too(self):
        res = fake_res(self.root / "res")
        self.assertEqual(app_files.find_res(str(res)), res)

    def test_a_tilde_means_home(self):
        res = fake_res(self.root / "res")
        with mock.patch.dict("os.environ", {"HOME": str(self.root)}):
            self.assertEqual(app_files.find_res("~/res"), res)

    def test_a_wrong_folder_says_what_to_give(self):
        (self.root / "empty").mkdir()
        with self.assertRaises(FileNotFoundError) as caught:
            app_files.find_res(self.root / "empty")
        message = str(caught.exception)
        self.assertIn(app_files.TABLE, message)
        self.assertIn(str(self.root / "empty"), message)        # the folder, not the word "folder"


class TestImport(Temp):
    def test_copies_only_the_wanted_files(self):
        res = fake_res(self.root / "res")
        dest = self.root / "app_data"
        copied, _, _ = app_files.import_app_files(res, dest)
        names = sorted(p.name for p in dest.iterdir())
        self.assertEqual(names, sorted([app_files.TABLE, "amps.models", "reverbs.models",
                                        "default_preset_parker.json"]))
        self.assertEqual(copied, 4)

    def test_counts_from_the_copied_files(self):
        res = fake_res(self.root / "res")
        _, symbols, models = app_files.import_app_files(res, self.root / "app_data")
        self.assertEqual((symbols, models), (3, 3))

    def test_makes_the_folder(self):
        res = fake_res(self.root / "res")
        dest = self.root / "a" / "b" / "app_data"
        app_files.import_app_files(res, dest)
        self.assertTrue((dest / app_files.TABLE).is_file())

    def test_again_replaces_the_files(self):
        res = fake_res(self.root / "res")
        dest = self.root / "app_data"
        app_files.import_app_files(res, dest)
        (res / "amps.models").write_text(json.dumps(AMPS[:1]), encoding="utf-8")
        _, _, models = app_files.import_app_files(res, dest)
        self.assertEqual(models, 2)

    def test_a_wrong_folder_copies_nothing(self):
        (self.root / "empty").mkdir()
        dest = self.root / "app_data"
        with self.assertRaises(FileNotFoundError):
            app_files.import_app_files(self.root / "empty", dest)
        self.assertFalse(dest.exists())


class TestHasAppFiles(Temp):
    def test_yes_and_no(self):
        self.assertFalse(app_files.has_app_files(self.root / "app_data"))
        app_files.import_app_files(fake_res(self.root / "res"), self.root / "app_data")
        self.assertTrue(app_files.has_app_files(self.root / "app_data"))


class TestSameFiles(Temp):
    def test_a_copy_is_the_same(self):
        a = fake_res(self.root / "a")
        app_files.import_app_files(a, self.root / "b")
        self.assertTrue(app_files.same_files(a, self.root / "b"))

    def test_a_changed_file_is_not(self):
        a = fake_res(self.root / "a")
        app_files.import_app_files(a, self.root / "b")
        (self.root / "b" / "amps.models").write_text(json.dumps(AMPS[:1]), encoding="utf-8")
        self.assertFalse(app_files.same_files(a, self.root / "b"))

    def test_a_missing_file_is_not(self):
        a = fake_res(self.root / "a")
        app_files.import_app_files(a, self.root / "b")
        (self.root / "b" / "reverbs.models").unlink()
        self.assertFalse(app_files.same_files(a, self.root / "b"))

    def test_an_empty_folder_is_not(self):
        self.assertFalse(app_files.same_files(fake_res(self.root / "a"), self.root / "nothing"))


class Places(Temp):
    """ PLACES pointed at folders under the temporary directory. """
    def places(self, *names):
        paths = tuple(str(self.root / n) for n in names)
        patcher = mock.patch.object(app_files, "PLACES", paths)
        patcher.start()
        self.addCleanup(patcher.stop)


class TestFindCandidates(Places):
    def test_nothing_anywhere(self):
        self.places("wine", "downloads")
        self.assertEqual(app_files.find_candidates(self.root / "app_data"), [])

    def test_the_res_folder_or_the_folder_it_is_in(self):
        self.places("wine/Spider V Remote", "downloads/res")
        fake_res(self.root / "wine" / "Spider V Remote" / "res")
        AMPS_B = AMPS + [{"symbolicID": "Extra", "name": "Extra"}]
        b = fake_res(self.root / "downloads" / "res")
        (b / "amps.models").write_text(json.dumps(AMPS_B), encoding="utf-8")   # a different version
        found = app_files.find_candidates(self.root / "app_data")
        self.assertEqual(found, [(self.root / "wine" / "Spider V Remote" / "res").resolve(), b.resolve()])

    def test_a_star_matches_every_drive(self):
        self.places("media/*/drive")
        one = fake_res(self.root / "media" / "usb1" / "drive")
        two = fake_res(self.root / "media" / "usb2" / "drive")
        (two / "amps.models").write_text("[]", encoding="utf-8")              # not identical
        self.assertEqual(sorted(app_files.find_candidates(self.root / "app_data")),
                         sorted([one.resolve(), two.resolve()]))

    def test_the_same_folder_twice_is_listed_once(self):
        res = fake_res(self.root / "x" / "res")
        self.places("x", "x/res")                                              # two routes to it
        self.assertEqual(app_files.find_candidates(self.root / "app_data"), [res.resolve()])

    def test_an_identical_copy_elsewhere_is_listed_once(self):
        first = fake_res(self.root / "wine")
        fake_res(self.root / "downloads")                                     # the same files
        self.places("wine", "downloads")
        self.assertEqual(app_files.find_candidates(self.root / "app_data"), [first.resolve()])

    def test_silklines_own_copy_is_never_offered(self):
        app_files.import_app_files(fake_res(self.root / "res"), self.root / "app_data")
        (self.root / "res" / "amps.models").write_text("[]", encoding="utf-8")
        self.places("app_data")
        self.assertEqual(app_files.find_candidates(self.root / "app_data"), [])


class TestImportCommand(Places):
    def run_cli(self, argv, dest, answers=""):
        out = io.StringIO()
        with mock.patch.object(cli, "APP_DATA_FOLDER", dest), mock.patch("sys.stdout", out), \
                mock.patch("sys.stdin", io.StringIO(answers)):
            code = cli.main(argv)
        return code, out.getvalue()

    # silkline import (no folder): the search

    def test_nothing_found_says_how_to_get_it(self):
        self.places("nowhere")
        code, out = self.run_cli(["import"], self.root / "app_data")
        self.assertEqual(code, 1)
        self.assertIn(app_files.DOWNLOAD_PAGE, out)
        self.assertIn("silkline import <folder>", out)

    def test_nothing_else_found_but_names_already_there(self):
        app_files.import_app_files(fake_res(self.root / "res"), self.root / "app_data")
        self.places("nowhere")
        code, out = self.run_cli(["import"], self.root / "app_data")
        self.assertEqual(code, 0)
        self.assertIn("already have model names (3 models)", out)
        self.assertNotIn(app_files.DOWNLOAD_PAGE, out)

    def test_one_found_yes(self):
        self.places("wine")
        fake_res(self.root / "wine")
        code, out = self.run_cli(["import"], self.root / "app_data", "y\n")
        self.assertEqual(code, 0)
        self.assertIn("3 symbols, 3 models", out)                 # in the question, before copying
        self.assertTrue(app_files.has_app_files(self.root / "app_data"))

    def test_one_found_no_or_enter(self):
        self.places("wine")
        fake_res(self.root / "wine")
        for answer in ("n\n", "\n"):
            with self.subTest(answer=answer):
                code, out = self.run_cli(["import"], self.root / "app_data", answer)
                self.assertEqual(code, 0)
                self.assertFalse((self.root / "app_data").exists())

    def test_several_found_pick_by_number(self):
        self.places("a", "b")
        fake_res(self.root / "a")
        b = fake_res(self.root / "b")
        (b / "amps.models").write_text(json.dumps(AMPS[:1]), encoding="utf-8")
        code, out = self.run_cli(["import"], self.root / "app_data", "2\n")
        self.assertEqual(code, 0)
        self.assertIn("1.", out)
        self.assertIn("2.", out)
        self.assertIn("2 models", out)                            # b's count, in the list
        self.assertTrue(app_files.same_files(b, self.root / "app_data"))

    def test_several_found_anything_else_is_none(self):
        self.places("a", "b")
        fake_res(self.root / "a")
        (fake_res(self.root / "b") / "amps.models").write_text("[]", encoding="utf-8")
        for answer in ("\n", "x\n", "9\n", "0\n"):
            with self.subTest(answer=answer):
                code, _ = self.run_cli(["import"], self.root / "app_data", answer)
                self.assertEqual(code, 0)
                self.assertFalse((self.root / "app_data").exists())

    # silkline import <folder>

    def test_import(self):
        res = fake_res(self.root / "res")
        dest = self.root / "app_data"
        code, out = self.run_cli(["import", str(res)], dest)
        self.assertEqual(code, 0)
        self.assertIn("4", out)                                   # files copied
        self.assertIn(str(dest), out)                             # where they went
        self.assertIn("3 symbols", out)
        self.assertIn("3 models", out)
        self.assertTrue((dest / app_files.TABLE).is_file())

    def test_a_given_folder_asks_nothing_the_first_time(self):
        res = fake_res(self.root / "res")
        code, _ = self.run_cli(["import", str(res)], self.root / "app_data", "")   # no answers
        self.assertEqual(code, 0)

    # duplicates

    def test_already_imported(self):
        res = fake_res(self.root / "res")
        dest = self.root / "app_data"
        self.run_cli(["import", str(res)], dest)
        code, out = self.run_cli(["import", str(res)], dest)
        self.assertEqual(code, 0)
        self.assertIn("already imported", out)

    def test_different_files_ask_before_replacing(self):
        res = fake_res(self.root / "res")
        dest = self.root / "app_data"
        self.run_cli(["import", str(res)], dest)
        (res / "amps.models").write_text(json.dumps(AMPS[:1]), encoding="utf-8")
        code, out = self.run_cli(["import", str(res)], dest, "n\n")
        self.assertEqual(code, 0)
        self.assertIn("Replace", out)
        self.assertFalse(app_files.same_files(res, dest))         # kept the old ones
        code, out = self.run_cli(["import", str(res)], dest, "y\n")
        self.assertTrue(app_files.same_files(res, dest))          # now replaced

    def test_import(self):
        res = fake_res(self.root / "res")
        dest = self.root / "app_data"
        code, out = self.run_cli(["import", str(res)], dest)
        self.assertEqual(code, 0)
        self.assertIn("4", out)                                   # files copied
        self.assertIn(str(dest), out)                             # where they went
        self.assertIn("3 symbols", out)
        self.assertIn("3 models", out)
        self.assertTrue((dest / app_files.TABLE).is_file())

    def test_a_wrong_folder(self):
        (self.root / "empty").mkdir()
        code, out = self.run_cli(["import", str(self.root / "empty")], self.root / "app_data")
        self.assertEqual(code, 1)
        self.assertIn(app_files.TABLE, out)

    def test_import_does_not_connect(self):
        res = fake_res(self.root / "res")
        with mock.patch.object(cli, "AmpService") as service:
            self.run_cli(["import", str(res)], self.root / "app_data")
        service.assert_not_called()

    def test_version(self):
        out = io.StringIO()
        with mock.patch("sys.stdout", out), self.assertRaises(SystemExit) as caught:
            cli.main(["--version"])
        self.assertEqual(caught.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), f"silkline {cli.silkline.__version__}")

    def test_help_mentions_import(self):
        out = io.StringIO()
        with mock.patch("sys.stdout", out), self.assertRaises(SystemExit):
            cli.main(["--help"])
        self.assertIn("import", out.getvalue())


class TestHints(Temp):
    """ The quiet hint when there are no app files: at launch and under 'models'. """

    def launch(self, dest):
        from tests.test_cli import run
        with mock.patch.object(cli, "APP_DATA_FOLDER", dest):
            out, _, _ = run(["exit"])
        return out

    def test_at_launch_without_files(self):
        self.assertIn("silkline import", self.launch(self.root / "app_data"))

    def test_not_at_launch_with_files(self):
        app_files.import_app_files(fake_res(self.root / "res"), self.root / "app_data")
        self.assertNotIn("silkline import", self.launch(self.root / "app_data"))

    def models(self, dest):
        from tests.test_cli import FakeService, say
        service = FakeService()
        service._state.models = {"amp": {"number": 220, "id": None, "name": None}}
        with mock.patch.object(cli, "APP_DATA_FOLDER", dest):
            out, _ = say("models", service)
        return out

    def test_under_models_without_files(self):
        out = self.models(self.root / "app_data")
        self.assertIn("220", out)                                 # the numbers still show
        self.assertIn("silkline import", out)

    def test_not_under_models_with_files(self):
        app_files.import_app_files(fake_res(self.root / "res"), self.root / "app_data")
        self.assertNotIn("silkline import", self.models(self.root / "app_data"))


if __name__ == "__main__":
    unittest.main()
