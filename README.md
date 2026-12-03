# Silkline

[![tests](https://github.com/JWobz/silkline/actions/workflows/tests.yml/badge.svg)](https://github.com/JWobz/silkline/actions/workflows/tests.yml)

A Python library and command for controlling a **Line 6 Spider V MkII** amp over USB: read and set
every knob and switch, load and save presets, see each stage's model, and follow what
happens on the amp itself (knob turns, the preset knob, the tap button), with automatic
reconnecting when the amp is unplugged or switched off.

![Silkline: the pixel title and waveform from its start-up screen](docs/images/silkline-1920x1080.svg)

It talks to the amp the way Line 6's own Spider V Remote app does, worked out from USB
captures (see [docs/protocol.md](docs/protocol.md)). It was built and tested on a
Raspberry Pi with a Spider V 20 MkII.

> Not affiliated with or endorsed by Line 6. "Line 6" and "Spider V" are Line 6's
> trademarks, used here only to say which amp this works with.

## What it needs

- **Any Linux computer** (a desktop, a laptop or a Raspberry Pi), with **Python 3.10 or newer**. Nothing else to
  install: Silkline only uses Python's own modules.
- The amp connected by **USB** and switched on.
- Permission to use the amp's MIDI device (`/dev/snd/midiC*D0`). On most systems that
  means being in the `audio` group: `sudo usermod -aG audio $USER`, then log in again.

## Install

From a copy of this repo:

```bash
pip install -e ~/silkline
```

`-e` (editable) means a project using Silkline uses this folder directly, so changes
here are picked up without reinstalling. Leave it out for a normal install. Straight
from GitHub, at a fixed version:

```bash
pip install "git+https://github.com/JWobz/silkline.git@v1.0"
```

### Model names (optional)

The amp only says which model each stage uses as a number. To show names like "1965
Double Verb", Silkline reads the **free Spider V Remote app's own files**. They're Line
6's, so they aren't part of this repo. Get the app's `res` folder onto the computer
that runs Silkline (a USB stick works, or from a Windows PC with the app installed,
replacing `you@your-linux-pc` with that computer's login):

```bash
scp -r "/c/Program Files (x86)/Line6/Spider V Remote/res" you@your-linux-pc:~/Downloads/
```

then import it:

```bash
silkline names
```

On its own, `silkline names` looks in the usual places (`~/Downloads`, a Wine install,
a Windows drive under `/media` or `/mnt/c`), says what it found and how many models
that is, and asks before copying. Give it a folder to skip the search:
`silkline names ~/Downloads/res` (the app's install folder works too). It copies only
the files Silkline uses into `~/.config/silkline/app_data`, says so if you already
have the same files, and asks before replacing different ones. Until then, `silkline`
shows a short reminder at start-up.

Without them everything still works; models just have numbers instead of names.

## Words

Silkline uses three words for where a sound lives:

| Word | Means |
|---|---|
| **tone** | a complete sound: the amp model, every knob, the effects |
| **preset** | one of the amp's 128 numbered places for a tone (0 to 127). The amp's PRESET knob reaches presets 0 to 15: `preset_knob` shows which marking loads which |
| **current sound** | the tone the amp is playing now, with any changes you've made since loading it |

`preset 8` loads the tone in preset 8 into the current sound; `save` puts the current
sound back into the preset it came from. Changes you make (`set`, `on`, `off`) stay in
the current sound until you save them.

**Your tones** (the tone library) are tones kept on this computer, as many as you like,
each with its own name, in `~/.local/share/silkline/tones`. Each is a Line 6 tone file
(`.svl6p`), the same files the Spider V Remote app imports and exports, so tones
shared online can be imported. (Coming in 1.1: moving tones between your tones and the
presets.)

## The silkline command

Installing also gives you a `silkline` command (or `python3 -m silkline`). It connects
straight away, logging each try until the amp answers, then gives you a prompt:

```
$ silkline
(the SILKLINE title and a waveform, in red)
16:02:11 connecting
16:02:26 connected
connected. log lines hidden: "log on" shows them. "help" lists the commands.
silkline> preset jungle
√ loaded preset 8: Jungle $lash
silkline> set bass 0.3
bass: 0.3
silkline> off reverb
reverb on off
```

| Command | What it does |
|---|---|
| `status` | the connection, the loaded preset and knob position, the tap tempo |
| `presets [text]` | list the presets, or only those whose name contains `text` |
| `preset <number or name>` | load a preset: `preset 8`, `preset jungle` (nothing is saved) |
| `preset_knob` | the 16 presets on the amp's preset knob, and where the knob is now |
| `get <name>` / `set <name> <value>` | read or change a parameter: `set eq low-mid gain 0.7` |
| `on <stage>` / `off <stage>` | switch a stage on or off: `off delay` |
| `params [text]` | every parameter and its value, or only matching ones: `params eq` |
| `models` | each stage's model in the loaded preset |
| `save` | overwrite the loaded preset on the amp (asks first; can't be undone) |
| `save tone [name]` | keep the current sound in your tones, named after the preset or `name` (needs `silkline names`) |
| `watch on` / `watch off` | show knob turns, the preset knob and taps as they happen |
| `log on` / `log off` | show or hide the library's log lines |
| `help [command]` | the commands, or one command's help |
| `tones [text]` | list your tones, or only those whose name contains `text` |
| `import tone <file>` | add a Line 6 tone file to your tones: `import tone ~/Downloads/crunch.svl6p` |
| `rename tone <name> to <new name>` | rename one of your tones |
| `remove tone <name> [-y]` | move a tone into the `.bin` folder in your tones folder (asks first; `-y` doesn't) |
| `exit` / `quit` | disconnect and leave (Ctrl-D and Ctrl-C work too) |

Names are any case, Tab completes commands and parameter and preset names, and a
mistyped command gets a suggestion.

Importing a tone you already have (the same sound) says so and adds nothing; a
different tone with a name you already use asks before keeping both, as
"Crunch (2)". `silkline --offline` starts without the amp, for working on your tones:
amp commands then say `× not connected`.

## A first example

```python
from silkline import AmpService, EventType

amp = AmpService()

def on_change(event):
    # Runs on Silkline's reader thread: keep it quick, and don't call commands from it.
    if event.event_type == EventType.PARAMETER_CHANGED:
        print(f"{event.data['name']} -> {event.data['value']:.2f}")
    elif event.event_type == EventType.PRESET_CHANGED:
        print("preset:", event.data["name"])

amp.on_change(on_change)
amp.start()                                  # connect and read the amp (about 15 s)

state = amp.state()
print(state.preset_name, "-", state.models["amp"]["name"])

amp.set("gain", 0.8)                         # any parameter by name, any case
amp.set("reverb on", 1)                      # on/off switches take 0 or 1
amp.select_preset(4)                         # load a preset (nothing is saved)
print(amp.get("volume"))

amp.stop()
```

For a long-running program (a server, say), use `amp.keep_connected()` instead of
`start()`: it connects in the background and reconnects by itself after an unplug or a
power-cycle. For sliders, use `amp.set_latest(name, value)`, which keeps up with fast
moves without flooding the amp.

## What you can control

- **Amp:** Gain or Drive (whichever the amp model has), Bass, Mid, Treble, Presence
- **Panel:** Volume, Reverb, the Stomp, Mod and Delay knobs
- **Every stage on or off:** gate, wah, stomp, mod, comp, EQ, volume pedal, delay, reverb
- **Noise gate, volume pedal, compressor, the 4-band EQ, reverb** controls
- **Presets:** the list of names, loading one, and saving the current one into its slot
- **Each stage's model**, read from every preset

The full list of names and ranges, the events, the state and the threading rules are
in [docs/api.md](docs/api.md).

## Not yet (planned for 1.1)

Changing a stage's model, moving stages in the chain, saving to a different slot, the
chain order, the knobs that depend on a stage's model, and moving tones between your
tones and the amp's presets.

## Working on Silkline

```bash
python3 -m unittest          # the tests: no amp needed, they use real captures
```

- [docs/images](docs/images): the artwork (a 16:9 image and a square icon, as SVG), in
  the same pixel font, reds and waveform as the start-up title.
- [docs/protocol.md](docs/protocol.md): everything known about the amp's USB messages,
  and how it was found.
- [docs/windows_capture.md](docs/windows_capture.md): recording the app with Wireshark,
  to work out more.
- `tools/`: the scripts used to work out the protocol and check it on a real amp
  (`finish_check`, `dump_params`, `send`, `console`, `watch`, `pcap_to_text`).
- `captures/`: the recordings the tests and the protocol notes rely on.
- [CHANGELOG.md](CHANGELOG.md): what changed in each version.

## Licence

MIT: see [LICENSE](LICENSE). Use it, change it and share it, keeping the copyright
notice. The Line 6 app's files that give model names are Line 6's, not part of
Silkline, and aren't covered by this licence (see Model names above).
