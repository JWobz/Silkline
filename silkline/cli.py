"""
cli.py

The silkline command: a prompt for using the amp from a terminal (README).

main() connects straight away (logging each try, retrying until the amp is
there), then runs Shell until exit. Shell is a cmd.Cmd: each do_<name> method is
a command, and its docstring is what "help <name>" prints. It only uses
AmpService's public API, so a test can give it a fake service.
"""

import argparse
import cmd
import difflib
import readline
import shutil
import threading
import time
from pathlib import Path

import silkline
from silkline import AmpService, ConnectionState, EventType, style
from silkline.app_files import (
    DOWNLOAD_PAGE,
    counts,
    find_candidates,
    find_res,
    has_app_files,
    import_app_files,
    same_files,
)
from silkline.errors import AmpError
from silkline.library import Library, NameTaken, ToneExists
from silkline.logger import Logger
from silkline.protocol.parameters import PARAMETERS
from silkline.protocol.tone import Tone, read_tone
from silkline.service import APP_DATA_FOLDER


class UsageError(ValueError):
    """A command typed without what it needs: shown as a quiet hint, not an error."""


STATE_COLOURS = {
    ConnectionState.CONNECTED: style.good,
    ConnectionState.CONNECTING: style.busy,
    ConnectionState.DISCONNECTED: style.bad,
}

NO_NAMES_HINT = "  showing model numbers: run 'silkline names' to show their names"


def _noun(arg, noun, usage):
    """What follows `noun` in `arg` ('tone crunch' -> 'crunch'); UsageError if it isn't there."""
    word, _, rest = arg.partition(" ")
    if word.lower() != noun or not rest.strip():
        raise UsageError(usage)
    return rest.strip()


class Shell(cmd.Cmd):
    """The silkline> prompt, on a connected AmpService."""

    prompt = "silkline> "

    def __init__(self, service, library=None):
        super().__init__()
        self.watching = False
        self.prompt = style.prompt_paint(style.ACCENT, "silkline") + style.prompt_paint(
            style.DIM, "> "
        )
        self.service = service
        self.library = library or Library()
        service.on_change(self._show_change)

    def _say(self, text):
        """Print a line from the reader thread over the prompt, then redraw the prompt
        and whatever was half typed (readline's buffer) underneath."""
        print(
            f"\r{text}\n{self.prompt}{readline.get_line_buffer()}", end="", flush=True
        )

    def _complete(self, names, line, begidx, endidx):
        """Tab-completion for names with spaces and dashes.

        readline only hands over the last word (from begidx), so this matches on
        everything typed after the command and returns the rest of each name from
        where that word starts. "get eq lo" + Tab: typed "eq lo", the word starts 3
        in, so "EQ Low Gain" gives "Low Gain"."""
        start = line.index(" ") + 1
        typed = line[start:endidx].lower()
        return [n[begidx - start :] for n in names if n.lower().startswith(typed)]

    def complete_get(self, text, line, begidx, endidx):
        """Tab after get, set and params: parameter names."""
        return self._complete([p.name for p in PARAMETERS], line, begidx, endidx)

    def complete_set(self, text, line, begidx, endidx):
        return self._complete([p.name for p in PARAMETERS], line, begidx, endidx)

    def complete_params(self, text, line, begidx, endidx):
        return self._complete([p.name for p in PARAMETERS], line, begidx, endidx)

    def complete_preset(self, text, line, begidx, endidx):
        """Tab after preset: preset names."""
        return self._complete(self.service.presets().values(), line, begidx, endidx)

    def get_names(self):
        """The method names cmd looks through, without do_EOF, so help and
        did-you-mean don't list it. Ctrl-D still works."""
        return [n for n in super().get_names() if n != "do_EOF"]

    def default(self, line):
        """An unknown command: suggest the closest one (difflib), or point at help."""
        word = line.split()[0]
        commands = [n[3:] for n in self.get_names() if n.startswith("do_")]
        close = difflib.get_close_matches(word, commands, n=1)
        if close:
            print(f"unknown command, {word}:" + style.dim(f"did you mean {close[0]}"))
        else:
            print(f"unknown command {word}: type help")

    def emptyline(self):
        """An empty line does nothing (cmd would repeat the last command)."""

    def onecmd(self, line):
        """Run one command; a bad value or an amp error is printed, not a crash."""
        try:
            return super().onecmd(line)
        except UsageError as e:
            print(style.dim(f"  {e}"))
        except (ValueError, AmpError) as e:
            print(style.bad(f"{style.BAD_MARK} {e}"))

    def do_exit(self, arg):
        """exit
        Disconnect from the amp and leave. (Ctrl-D and Ctrl-C work too.)"""
        return True

    def do_quit(self, arg):
        """quit
        The same as exit."""
        return True

    def do_EOF(self, arg):
        """Ctrl-D: leave, like exit."""
        print()
        return True

    def do_import(self, arg):
        """import tone <file>
        Add a Line 6 tone file (.svl6p) to your tones: "import tone ~/Downloads/crunch.svl6p"."""
        path = _noun(arg, "tone", "usage: import tone <file>")
        tone = read_tone(Path(path).expanduser())
        try:
            self.library.add(tone)
        except ToneExists as e:
            print(style.dim(f"  already in your tones as {e.existing}"))
            return
        except NameTaken:
            name = self.library.free_name(tone.name)
            if not _ask(
                f"You already have a tone called {tone.name}. Keep both, as {name}?"
            ):
                print(style.dim("  not imported"))
                return
            tone = Tone(name, tone.sections, tone.device)
            self.library.add(tone)
        print(f"{style.OK_MARK} added to your tones: {tone.name}")

    def do_status(self, arg):
        """status
        Show the connection, the loaded preset (name, number, knob position) and
        the tap tempo. "-" means not known yet (the number after a knob move)."""
        state = self.service.state()
        number, name, knob_pos = (
            state.preset_number,
            state.preset_name,
            state.knob_position,
        )
        bpm = state.bpm

        if name is None:
            name = "not known"
        if knob_pos is None:
            knob_pos = "-"
        if bpm is None:
            bpm = "-"

        if number is None:
            shown = f"{name} " + style.dim(
                "(preset number not known: load it with preset <number>)"
            )
        else:
            shown = style.dim(f"#{number}") + f" {name}"

        print(
            " "
            + style.label("connection")
            + STATE_COLOURS[state.connection](state.connection.value)
        )
        print(" " + style.label("preset") + shown)
        print(" " + style.label("knob") + str(knob_pos))
        print(" " + style.label("tempo") + (f"{bpm} bpm" if bpm != "-" else "-"))

    def do_preset(self, arg):
        """preset <number or name>
        Load a preset: "preset 8", or part of its name, any case: "preset jungle".
        If the name matches more than one, they are listed and none is loaded.
        Nothing is saved on the amp."""
        if not arg:
            raise UsageError("usage: preset <number or name>")
        elif arg.isdigit():
            n = int(arg)
            name = self.service.select_preset(n)
            print(style.good(f"{style.OK_MARK} loaded") + f" preset {n}: {name}")
        else:
            matches = []
            for number, preset in self.service.presets().items():
                if arg.lower() in preset.lower():
                    matches.append((number, preset))
            if len(matches) == 0:
                print(f"no preset called {arg!r}")
            else:
                if len(matches) == 1:
                    n = matches[0][0]
                    name = self.service.select_preset(n)
                    print(
                        style.good(f"{style.OK_MARK} loaded") + f" preset {n}: {name}"
                    )
                else:
                    preset_string = "Found multiple presets: \n"
                    for match in matches:
                        preset_string += f"{match[0]} {match[1]}\n"
                    print(preset_string)

    def do_tones(self, arg):
        """tones [text]
        List your tones. With text, only names that contain it, any case: "tones crunch"."""
        given_tone = arg.lower() if arg else None
        names = [t.name for t in self.library.tones()]

        if given_tone:
            names = [name for name in names if given_tone in name.lower()]
        if not names:
            if given_tone:
                print(style.dim("  no tones match"))
            else:
                print(style.dim("  no tones yet: add one with import tone <file>"))
            return
        width = max(len(name) for name in names) + 4
        columns = max(1, shutil.get_terminal_size().columns // width)
        rows = -(-len(names) // columns)
        for r in range(rows):
            line = ""
            for c in range(columns):
                i = c * rows + r
                if i < len(names):
                    name = names[i]
                    line += "  " + name.ljust(width - 2)
            print(line)

    def do_presets(self, arg):
        """presets [text]
        List the presets with their numbers. With text, only names that
        contain it, any case: "presets chime"."""
        given_preset = arg.lower() if arg else None
        presets = sorted(self.service.presets().items())
        if given_preset:
            presets = [(n, name) for n, name in presets if given_preset in name.lower()]
        if not presets:
            print(style.dim("  no presets match"))
            return
        current = self.service.state().preset_number
        width = max(len(name) for _, name in presets) + 10
        columns = max(1, shutil.get_terminal_size().columns // width)
        rows = -(-len(presets) // columns)
        for r in range(rows):
            line = ""
            for c in range(columns):
                i = c * rows + r
                if i < len(presets):
                    n, name = presets[i]
                    if n == current:
                        line += style.accent(
                            f"{style.HERE_MARK} #{n:<4} {name}".ljust(width)
                        )
                    else:
                        line += (
                            "  " + style.dim(f"#{n:<4}") + f" {name}".ljust(width - 7)
                        )

            print(line)

    def do_preset_knob(self, arg):
        """preset_knob
        The 16 presets on the amp's preset knob, by marking (1 to 16), with their
        preset numbers; "▶" marks where the knob is now. Marking m loads preset
        (m + 8) % 16, so saving into presets 0 to 15 changes what the knob loads.
        Names are from the connect (a rename in the app shows after a reconnect)."""
        presets = self.service.presets()
        position = self.service.state().knob_position
        for marking in range(1, 17):
            slot = (marking + 8) % 16
            name = presets.get(slot, "?")
            row = f"{marking:>2}  #{slot:<3} {name}"
            if marking % 16 == position:
                print(style.accent(f" {style.HERE_MARK} {row}"))
            else:
                print("   " + f"{marking:>2}  " + style.dim(f"#{slot:<3}") + f" {name}")

    def do_get(self, arg):
        """get <name>
        Show one parameter's value: "get bass", "get eq low gain". Names are any
        case; "params" lists them. Most are 0 to 1; switches are 0 (off) or 1 (on)."""
        if not arg:
            raise UsageError("usage: get <name>")
        value = self.service.get(arg)
        if value is None:
            print(f"{arg} not known yet")
        else:
            print(f"{arg}: {value:.2f}")

    def do_set(self, arg):
        """set <name> <value>
        Change a parameter on the amp: "set bass 0.3", "set eq low-mid gain 0.7".
        The value is the last word. Most are 0 to 1 (Gate Threshold is 14 to 77).
        Nothing is saved until "save"."""
        name, _, text = arg.rpartition(" ")
        if not name:
            raise UsageError("usage: set <name> <value>")
        self.service.set(name, float(text))
        print(f"{name}: {float(text)}")

    def do_on(self, arg):
        """on <stage>
        Turn a stage on: "on reverb" (the same as "set reverb on 1"). Stages: gate,
        vol, wah, stomp, mod, delay, reverb, comp, eq."""
        self._switch(arg, 1)

    def do_off(self, arg):
        """off <stage>
        Turn a stage off: "off delay". See "help on"."""
        self._switch(arg, 0)

    def do_params(self, arg):
        """params [text]
        List the parameters and their values ("-" is not known yet). With text, only
        names that contain it, any case: "params eq". Gain and Drive are the same
        knob, so they show the same value."""
        given_param = arg.lower() if arg else None
        param_string = "Parameters: \n"
        for param in PARAMETERS:
            if param.record is None:
                continue
            if given_param is None or given_param in param.name.lower():
                value = self.service.get(param.name)
                if value is None:
                    shown = style.dim("-")
                elif param.kind == "switch":
                    shown = style.good("on") if value else style.dim("off")
                else:
                    fraction = (value - param.low) / (param.high - param.low)
                    shown = style.meter(fraction) + f" {value:.2f}"
                param_string += " " + style.label(param.name) + shown + "\n"
        bpm = self.service.state().bpm
        param_string += (
            " "
            + style.label("Tempo")
            + (f"{bpm} bpm" if bpm else style.dim("-"))
            + "\n"
        )
        print(param_string)

    def do_models(self, arg):
        """models
        Show each stage's model in the loaded preset. Names need the Line 6 app's
        files in ~/.config/silkline/app_data (README); without them it shows ids
        or numbers."""
        models = self.service.state().models
        if not models:
            print("No models yet")
            return
        for stage, model in models.items():
            shown = model["name"] or model["id"] or model["number"]
            print(f"{stage:<8} {shown}")

        if not has_app_files(APP_DATA_FOLDER):
            print(style.dim(NO_NAMES_HINT))

    def do_save(self, arg):
        """save  /  save tone [name]
        save: overwrite the loaded preset on the amp with how it is now (every set
        included). Asks first; only "y" saves. It can't be undone. Load the preset
        with "preset" first if Silkline can't tell its number (after some knob moves).
        save tone: keep the current sound in your tones, named after the preset or
        [name]: "save tone Dark Jungle". The preset on the amp isn't changed. Asks
        before replacing a tone of that name (the old one goes to the bin)."""
        word, _, name = arg.partition(" ")
        if word.lower() == "tone":
            return self._save_tone(name.strip())
        if arg.strip():
            raise UsageError("usage: save, or save tone [name]")

        state = self.service.state()
        number, name = state.preset_number, state.preset_name
        if number is None:
            raise ValueError(
                "load a preset with 'preset <number>' first: Silkline can't tell which preset this is"
            )
        answer = input(f'Overwrite preset {number} "{name}" on the amp? (y/n) ')
        if answer.strip().lower() != "y":
            print("Not saved")
            return
        print(style.busy(f"{style.BUSY_MARK} saving…"))
        name = self.service.save()
        print(style.good(f"{style.OK_MARK} saved") + f" preset {number}: {name}")

    def do_rename(self, arg):
        """rename tone <name> to <new name>
        Give one of your tones a new name, any case: "rename tone crunch to Heavy Crunch"."""
        usage = "usage: rename tone <name> to <new name>"
        names = _noun(arg, "tone", usage)
        old, sep, new = names.partition(" to ")
        if not sep or not new.strip():
            raise UsageError(usage)
        tone = self.library.get(old.strip())
        if tone is None:
            raise ValueError(f"tone {old.strip()} not found in your tones")
        old, new = tone.name, new.strip()
        self.library.rename(old, new)
        print(f"{style.OK_MARK} renamed {old} to {new}")

    def do_remove(self, arg):
        """remove tone <name> [-y]
        Move a tone out of your tones into the .bin folder inside your tones folder, so
        it isn't lost. Asks first; -y doesn't ask."""
        name = _noun(arg, "tone", "usage: remove tone <name> [-y]")
        skip = name.endswith(" -y")
        if skip:
            name = name[:-3].strip()
        tone = self.library.get(name)
        if tone is None:
            raise ValueError(f"tone {name} not found in your tones")
        name = tone.name
        if not skip and not _ask(
            f"Remove {name} from your tones? (it goes to the bin)"
        ):
            print(style.dim("  not removed"))
            return
        self.library.remove(name)
        print(f"{style.OK_MARK} removed {name} from your tones")

    def do_watch(self, arg):
        """watch on | off
        Show changes made on the amp as they happen: knob turns, the preset knob,
        the tap button. They print over the prompt; you can still type."""
        if arg == "on":
            print("watching, turn a knob")
            self.watching = True
        elif arg == "off":
            self.watching = False
        else:
            raise UsageError("usage: watch <on> / <off>")

    def do_log(self, arg):
        """log on | off
        Show or hide the library's log lines (connecting, retries, warnings).
        Connection and preset changes are always shown."""
        if arg == "on":
            Logger.enabled = True
        elif arg == "off":
            Logger.enabled = False
        else:
            raise UsageError("usage: log <on>/<off>")

    def _switch(self, arg, value):
        """on / off: set a switch, adding " on" to the name if it isn't there."""
        if not arg:
            raise UsageError("usage: on <name> / off <name>")
        name = arg if arg.lower().endswith(" on") else arg + " on"
        self.service.set(name, value)
        print(f"{name} " + (style.good("on") if value else style.dim("off")))

    def _show_change(self, event):
        """While watching: print knob turns, preset-knob clicks and taps (reader thread)."""
        if not self.watching:
            return
        if event.event_type == EventType.PARAMETER_CHANGED:
            name = event.data["name"] or event.data["key"]
            self._say(f"{name} = {event.data['value']:.2f}")
        elif event.event_type == EventType.KNOB_MOVED:
            self._say(f"knob: {event.data['position']}")
        elif event.event_type == EventType.TAP:
            self._say(f"tap: {event.data['bpm']} bpm")

    def _save_tone(self, name):
        tone = self.service.current_tone()
        if name:
            tone = Tone(name, tone.sections, tone.device)
        try:
            self.library.add(tone)
        except ToneExists as e:
            print(style.dim(f"  already in your tones as {e.existing}"))
            return
        except NameTaken:
            if not _ask(
                f"You already have a tone called {tone.name}. Replace it? (the old one goes to the bin)"
            ):
                print(style.dim("  not saved"))
                return
            self.library.remove(tone.name)
            self.library.add(tone)
        print(f"{style.OK_MARK} saved to your tones: {tone.name}")


def _names(folder):
    """silkline names: find or use the app's files, check for duplicates, copy. Returns the exit code."""
    if folder is None:
        found = find_candidates(APP_DATA_FOLDER)
        if not found:
            if has_app_files(APP_DATA_FOLDER):
                _, models = counts(APP_DATA_FOLDER)
                print(
                    style.dim(
                        f"  no other copies found: model names are already on ({models} models)"
                    )
                )
                return 0
            print(style.bad(f"{style.BAD_MARK} no model names found"))
            print(
                style.dim(
                    f"  They come from the free Spider V Remote app: install it ({DOWNLOAD_PAGE}),"
                )
            )
            print(
                style.dim(
                    "  then run silkline names, or give its folder: silkline names <folder>"
                )
            )
            return 1
        res = _choose(found)
        if res is None:
            print(style.dim("  model names not changed"))
            return 0
    else:
        try:
            res = find_res(folder)
        except FileNotFoundError as e:
            print(style.bad(f"{style.BAD_MARK} {e}"))
            return 1
    if same_files(res, APP_DATA_FOLDER):
        print(style.dim("  model names are already set up: nothing to do"))
        return 0
    if has_app_files(APP_DATA_FOLDER):
        symbols, models = counts(res)
        if not _ask(f"Replace the model names you have with these ({models} models)?"):
            print(style.dim("  model names not changed"))
            return 0
    copied, symbols, models = import_app_files(res, APP_DATA_FOLDER)
    print(style.good(f"{style.OK_MARK} model names are on ({models} models)"))
    print(style.dim(f"  copied {copied} files to {APP_DATA_FOLDER}"))
    return 0


def _ask(question):
    """True only for y, like save."""
    return input(question + " (y/n) ").strip().lower() == "y"


def _choose(found):
    """The folder to import from `found`, or None: y/n for one, a number for several."""
    if len(found) == 1:
        symbols, models = counts(found[0])
        question = f"Found model names in {found[0]} ({models} models). Use them?"
        return found[0] if _ask(question) else None
    print("Found model names in more than one place:")
    for i, res in enumerate(found, 1):
        symbols, models = counts(res)
        print(f"  {i}. {res} " + style.dim(f"({models} models)"))
    answer = input("Which one? (number, or Enter for none) ").strip()
    if answer.isdigit() and 1 <= int(answer) <= len(found):
        return found[int(answer) - 1]
    return None


def main(argv=None):
    """The silkline command: connect, log what happens, then run the prompt.

    Connection changes and preset changes are printed as they happen, from the
    service's reader thread. The prompt appears once the amp is connected; Ctrl-C
    while waiting leaves. The amp is always disconnected at the end.
    """
    parser = argparse.ArgumentParser(
        prog="silkline", description="Control a Line 6 Spider V MkII over USB."
    )
    parser.add_argument(
        "--version", action="version", version=f"silkline {silkline.__version__}"
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="start without the amp: tone library only",
    )
    commands = parser.add_subparsers(dest="command")
    names = commands.add_parser(
        "names",
        help="show model names instead of numbers (uses the Line 6 app's files)",
    )
    names.add_argument(
        "folder",
        nargs="?",
        help="the app's res folder, or the folder it's in (searched for if left out)",
    )
    args = parser.parse_args(argv)
    if args.command == "names":
        return _names(args.folder)
    print(style.banner(silkline.__version__))

    if not has_app_files(APP_DATA_FOLDER):
        print(style.dim(NO_NAMES_HINT))

    service = AmpService()
    connected = threading.Event()

    if args.offline:
        print(style.dim("  offline: the tone library works, amp commands don't"))
        Shell(service).cmdloop()  # no keep_connected(), no connected.wait()
        return

    def show(event):
        now = time.strftime("%H:%M:%S")
        if event.event_type == EventType.CONNECTION_CHANGED:
            state = event.data["state"]
            print(f"{style.dim(now)} {STATE_COLOURS[state](state.value)}")
            error = event.data.get("error")
            if error:
                print(error)
            if state == ConnectionState.CONNECTED:
                connected.set()
        elif event.event_type == EventType.PRESET_CHANGED:
            number = event.data["number"]
            tag = style.dim(f"#{number}") + " " if number is not None else ""
            print(f"{style.dim(now)} {tag}{event.data['name']}")

    service.on_change(show)
    service.keep_connected()
    try:
        connected.wait()
        Logger.enabled = False
        print(
            'connected. log lines hidden: "log on" shows them. "help" lists the commands.'
        )
        Shell(service).cmdloop()
    except KeyboardInterrupt:
        print()
    finally:
        service.stop()
