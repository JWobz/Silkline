"""
library.py

The tone library: your tones on the computer, as Line 6 tone files (.svl6p), one file
per tone in ~/.local/share/silkline/tones (README, Words). Names are unique, ignoring
capitals, and the same sound is never stored twice. Removing a tone moves its file into
the .bin folder inside the library rather than deleting it.

Library(folder) reads the folder each time it's asked, so files added or removed by
hand show up straight away; files that aren't tones are skipped. None of this needs
the amp.
"""
import re
import shutil
from pathlib import Path

from silkline.protocol.tone import Tone, ToneError, read_tone, same_tone, write_tone

LIBRARY_FOLDER = Path.home() / ".local" / "share" / "silkline" / "tones"
BIN = ".bin"
_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


class ToneExists(ValueError):
    """The same sound is already in the library (under `existing`)."""

    def __init__(self, existing):
        super().__init__(f"already in your tones as {existing}")
        self.existing = existing


class NameTaken(ValueError):
    """A different tone already has that name."""


def file_name(name):
    """A safe file name for a tone: unsafe characters become _, plus .svl6p."""
    return _UNSAFE.sub("_", name).strip() + ".svl6p"


class Library:
    """The tone library: one Line 6 tone file per tone, in `folder`, unique by name."""

    def __init__(self, folder=LIBRARY_FOLDER):
        self.folder = Path(folder).expanduser()

    def _find(self, name):
        """(path, tone) for the tone called `name` (any case), or (None, None)."""
        for path in self.folder.glob("*.svl6p"):
            try:
                tone = read_tone(path)
            except ToneError:
                continue
            if tone.name.lower() == name.lower():
                return path, tone
        return None, None

    def tones(self):
        """Every tone, sorted by name (any case). Files that aren't tones are skipped."""
        found = []
        for path in self.folder.glob("*.svl6p"):
            try:
                found.append(read_tone(path))
            except ToneError:
                continue
        return sorted(found, key=lambda t: t.name.lower())

    def get(self, name):
        """The tone called `name` (any case), or None."""
        for tone in self.tones():
            if tone.name.lower() == name.lower():
                return tone

    def add(self, tone):
        """Put a tone in the library. ToneExists if the same sound is already there,
        NameTaken if another tone has its name."""
        for other in self.tones():
            if same_tone(tone, other):
                raise ToneExists(other.name)
        if self.get(tone.name):
            raise NameTaken(f"you already have a tone called {tone.name}")
        self.folder.mkdir(parents=True, exist_ok=True)
        write_tone(tone, self.folder / file_name(tone.name))

    def free_name(self, name):
        """`name`, or 'name (2)', 'name (3)'... whichever isn't taken."""
        n = 2
        candidate = name
        while self.get(candidate):
            candidate = f"{name} ({n})"
            n += 1
        return candidate

    def rename(self, old, new):
        """Give a tone a new name. KeyError if there's no `old`, NameTaken if `new` is in use."""
        path, tone = self._find(old)
        if tone is None:
            raise KeyError(old)
        if self.get(new) and new.lower() != old.lower():
            raise NameTaken(f"you already have a tone called {new}")
        write_tone(Tone(new, tone.sections, tone.device), self.folder / file_name(new))
        if path != self.folder / file_name(new):
            path.unlink()

    def remove(self, name):
        """Move a tone into the bin (BIN, inside the library). KeyError if there's no such tone."""
        path, tone = self._find(name)
        if tone is None:
            raise KeyError(name)
        bin_folder = self.folder / BIN
        bin_folder.mkdir(exist_ok=True)
        target = bin_folder / path.name
        n = 2
        while target.exists():
            target = bin_folder / f"{path.stem} ({n}){path.suffix}"
            n += 1
        shutil.move(str(path), str(target))
