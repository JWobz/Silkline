"""
app_files.py

Copies the Line 6 Spider V Remote app's files that Silkline uses into
APP_DATA_FOLDER (~/.config/silkline/app_data), for model names: what
"silkline import <folder>" runs (cli.py), and what a program can call itself.

The files are Line 6's, so they are never in git (protocol.md section 10). Only
WANTED is copied: the Spider V MkII's symbol table, the .models files, and the
default preset (for tone files in 1.1); the other amps' tables are left behind.
After copying, the folder is loaded the way the service loads it (ModelNames),
so the counts it returns show the names will work.
"""

import filecmp
import glob
import os
import shutil
from pathlib import Path

from silkline.protocol.models import ModelNames

TABLE = "defaultSymbolTable_Parker.bin"  # Spider V MkII's symbol table
WANTED = (TABLE, "*.models", "default_preset_parker.json")

INSTALLED = "Program Files (x86)/Line6/Spider V Remote/res"
PLACES = (
    "~/.wine/drive_c/" + INSTALLED,
    "/mnt/c/" + INSTALLED,
    "/media/*/*/" + INSTALLED,
    "~/Downloads/res",
    "~/Downloads/Spider V Remote",
    "~/res",
)
DOWNLOAD_PAGE = "https://line6.com/software/"


def has_app_files(dest):
    """True if dest has the symbol table, so model names will work."""
    return (Path(dest).expanduser() / TABLE).is_file()


def counts(res):
    """(symbols, models) in a res folder, loaded the way the service loads them."""
    names = ModelNames(res)
    return len(names.symbols), len(names.names)


def same_files(a, b):
    """True if folder b has every wanted file from folder a, byte for byte."""
    for pattern in WANTED:
        for path in Path(a).glob(pattern):
            other = Path(b).expanduser() / path.name
            if not other.is_file() or not filecmp.cmp(path, other, shallow=False):
                return False
    return True


def find_candidates(dest):
    """Every res folder in PLACES, each once: not dest, not the same folder twice,
    not a second copy with the same files."""
    dest = Path(dest).expanduser().resolve()
    found = []
    for place in PLACES:
        for folder in glob.glob(os.path.expanduser(place)):
            try:
                res = find_res(folder).resolve()
            except FileNotFoundError:
                continue
            if res == dest or res in found:
                continue
            if any(same_files(res, f) for f in found):
                continue
            found.append(res)
    return found


def find_res(folder):
    """The folder holding TABLE: `folder` itself or its res subfolder."""
    folder = Path(folder).expanduser()
    for candidate in (folder, folder / "res"):
        if (candidate / TABLE).is_file():
            return candidate
    raise FileNotFoundError(
        f"no {TABLE} in {folder} or {folder / 'res'}: is it the app's res folder?"
    )


def import_app_files(source, dest):
    """Copy the Line 6 app's files Silkline uses from `source` to `dest`.

    Returns (files copied, symbols, models), checked by loading dest the way the
    service does. Raises FileNotFoundError if source isn't the app's res folder.
    """
    res = find_res(source)
    dest = Path(dest).expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    copied = 0
    for pattern in WANTED:
        for path in res.glob(pattern):
            shutil.copy2(path, dest / path.name)
            copied += 1
    return copied, *counts(dest)
