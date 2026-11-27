"""
tone.py

Tones as files: reading, checking and writing Line 6 tone files (.svl6p), the format
the Spider V Remote app imports and exports, and telling whether two tones are the
same (protocol.md section 10, "Tone files and the dump").

A Tone is a name and one section per stage ({"amp": {"@model": ..., "Bass": ...}, ...,
"global": {...}}), kept exactly as the file has it. Turning a tone into the amp's
records and back comes later in 1.1; this part needs neither the amp nor the Line 6
app's files.
"""

import json
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA, VERSION = "L6Preset", 5
DEVICE = 2228229  # Spider V MkII


class ToneError(ValueError):
    """A file that isn't a usable tone."""


@dataclass
class Tone:
    """A complete sound: its name, and one section per stage, as in a Line 6 tone file
    ({"amp": {"@model": "BritPlexiJumpLead", "Bass": 0.57, ...}, ..., "global": {...}})."""

    name: str
    sections: dict
    device: int = DEVICE


def read_tone(path):
    """The Tone in a Line 6 tone file. ToneError if it isn't one."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ToneError(f"{path.name}: not a tone file ({e})")
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ToneError(f"{path.name}: not a Line 6 tone file")
    data = raw.get("data", {})
    if not isinstance(data, dict):
        raise ToneError(f"{path.name}: not a Line 6 tone file")
    sections = data.get("tone")
    if not isinstance(sections, dict) or "amp" not in sections:
        raise ToneError(f"{path.name}: no tone in it")
    name = data.get("meta", {}).get("name") or path.stem
    return Tone(name, sections, data.get("device", DEVICE))


def write_tone(tone, path):
    """Save a Tone as a Line 6 tone file, which the Remote app can open too."""
    raw = {
        "schema": SCHEMA,
        "version": VERSION,
        "data": {
            "meta": {
                "name": tone.name,
                "application": "Silkline",
                "modifieddate": int(time.time()),
            },
            "device": tone.device,
            "tone": tone.sections,
        },
    }
    Path(path).write_text(json.dumps(raw, indent=2), encoding="utf-8")


def same_tone(a, b):
    """True if two tones sound the same: every section equal; the name and dates don't count."""
    return a.sections == b.sections
