"""
convert.py

Turning a preset dump into a tone: the amp's records, named by the Line 6 symbol table,
become a tone file's sections (protocol.md section 10, "Tone files and the dump").

Each stage block becomes a section ("amp", "cab", "fx1"...): "@model" is the symbol
name of its model, and each record "<Knob>State" is the knob. The panel's records
(74:3) become the stages' "@enabled", "@mix", "@post" and "@mixtype" and the amp's
"@volume"; the cab's mic is split off its model ID into "@mic", and its "Level" is the
21:3 block's; the header records become "global" (the tempo and the FX knob). Records
nobody understands yet are left out. Turning a tone back into the amp's records comes
next in 1.1.
"""
import struct

from silkline.protocol.dump import STAGES, _find_blocks
from silkline.protocol.models import _CAB_MICS
from silkline.protocol.tone import Tone

# The tone file's name for each stage, where it differs from STAGES'
FILE_NAMES = {
    "comp": "compressor",
    "vol": "volume",
    "stomp": "fx1",
    "mod": "fx2",
    "delay": "fx3",
}
PANEL = (0x74, 3)
REFLECTIONS = (0x21, 3)
PANEL_SECTIONS = {
    "FX1": "fx1",
    "FX2": "fx2",
    "FX3": "fx3",
    "FX4": "reverb",
    "Amp": "amp",
    "Cab": "cab",
    "Gate": "gate",
    "Wah": "wah",
    "Volume": "volume",
    "VolumePedal": "volume",
    "PostComp": "compressor",
    "PostEQ": "eq",
}

_ENDINGS = (
    ("MixType", "@mixtype"),
    ("Mix", "@mix"),
    ("Enable", "@enabled"),
    ("Post", "@post"),
)


def _header(dump):
    """The header records (protocol.md section 10) as {record id: 10 bytes}."""
    data, name = dump.data(), dump.name()
    at = data.find(name.encode()) if name else -1
    if at < 0:
        return {}
    head, o = {}, at + len(name) + 1
    while data[o + 1 : o + 4] == b"\0\0\0":
        head[data[o]] = data[o : o + 10]
        o += 10
    return head


def _panel_setting(name):
    """The (section, setting) a panel record sets: "FX2MixType" is ("fx2", "@mixtype"). None if unknown."""
    if name == "ChannelVolume":
        return (PANEL_SECTIONS["Amp"], "@volume")
    for ending, setting in _ENDINGS:
        front = name[: -len(ending)]
        if name.endswith(ending) and front in PANEL_SECTIONS:
            return (PANEL_SECTIONS[front], setting)
    return None


def _knobs(data, o, count, symbols):
    """One block's records as {knob name: value}: "BassState" is "Bass"."""
    knobs = {}
    for _ in range(count):
        r = data[o : o + 10]
        if len(r) < 10 or r[4] not in (1, 2, 3):
            break
        o += 10
        symbol = r[1] << 8 | r[0]
        name = symbols[symbol]
        if not name.endswith("State") or name == "State":
            continue
        name = name[: -len("State")]
        value = (
            round(struct.unpack("<f", r[6:10])[0], 6)
            if r[4] == 3
            else int.from_bytes(r[6:10], "little")
        )
        knobs[name] = value
    return knobs


def _section(block, sub):
    """The tone file's section for a block, "compressor" for 23:3, or None."""
    stage = STAGES.get((block, sub))
    return FILE_NAMES.get(stage, stage) if stage else None


def _global(dump, symbols):
    """The tone file's global section from the header records: the tempo and the FX knob."""
    head = _header(dump)
    out = {}
    if 3 in head:
        out["@tempo"] = round(struct.unpack("<f", head[3][6:10])[0], 6)
    if 4 in head and 5 in head:
        word = int.from_bytes(head[4][6:10], "little")
        block, sub = word & 0xFF, word >> 8
        param = symbols[int.from_bytes(head[5][6:10], "little")]
        if (block, sub) == PANEL:
            where = _panel_setting(param)
        else:
            where = (_section(block, sub), param)
        if where and where[0]:
            out["@tweakgroup"], out["@tweakparam"] = where
    if 7 in head:
        out["@tweakmin"] = round(struct.unpack("<f", head[7][6:10])[0], 6)
    if 8 in head:
        out["@tweakmax"] = round(struct.unpack("<f", head[8][6:10])[0], 6)
    return out


def dump_to_tone(dump, symbols):
    """The tone in a preset dump, as a Tone with the tone file's sections."""
    data = dump.data()
    sections, panel, level = {}, {}, None
    for block, sub, model, count, o in _find_blocks(data):
        knobs = _knobs(data, o, count, symbols)
        if (block, sub) in STAGES:
            section = _section(block, sub)
            if section:
                sections[section] = {"@model": symbols[model], **knobs}
        elif (block, sub) == PANEL:
            panel = knobs
        elif (block, sub) == REFLECTIONS:
            level = knobs.get("Level")

    cab = sections.get("cab")
    if cab:
        for number, mic in enumerate(_CAB_MICS):
            if cab["@model"].endswith(mic):
                cab["@model"] = cab["@model"][: -len(mic)]
                cab["@mic"] = number
                break
        if level is not None:
            cab["Level"] = level

    for name, value in panel.items():
        where = _panel_setting(name)
        if where and where[0] in sections:
            sections[where[0]][where[1]] = value
    sections["global"] = _global(dump, symbols)
    return Tone(dump.name(), sections)
