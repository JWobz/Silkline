# Changelog

What changed in each version of Silkline. The newest is at the top; dates are when the
version was tagged.

## Unreleased (1.1)

### Added
- Line 6 tone files (`.svl6p`): `silkline.protocol.tone` reads, checks and writes them.
- The tone library, your tones on this computer (`~/.local/share/silkline/tones`), and
  its commands: `tones [text]`, `import tone <file>`, `rename tone <name> to <new name>`
  and `remove tone <name> [-y]` (into a `.bin` folder, not deleted). The same sound is
  never stored twice; a name clash asks before keeping both as "Crunch (2)". Also
  `silkline.library` for programs.
- `silkline --offline`: start without the amp, for the tone library.
- `silkline.protocol.convert.dump_to_tone`: the preset in a dump as a tone (every
  stage's model and knobs, the panel's settings, the cab's mic, the tempo and the FX
  knob), ready to save as a tone file. Uses the Line 6 symbol table.
- `save tone [name]` at the prompt, and `AmpService.current_tone()`: the current sound,
  unsaved changes included, into your tones. The same sound isn't stored twice; a tone
  of the same name is replaced only after asking (the old one goes to the bin).
- `silkline names`: finds the Line 6 app's files (in `~/Downloads`, a Wine install, a
  Windows drive) and asks before copying the ones Silkline uses, for model names, into
  `~/.config/silkline/app_data`. Or give it a folder. Spots duplicates (the same folder
  twice, identical copies, files already imported) and asks before replacing different
  ones. Also `silkline.app_files` for programs.
- A short reminder at start-up, and under `models`, when there are no model names.
- `silkline --version` and `silkline --help`.
- A GitHub Actions workflow that runs the tests on Python 3.10 to 3.13 on every push.
- This changelog.

### Changed
- Clearer words: "√ loaded preset 8: Jungle $lash", "preset number" instead of "slot",
  and a Words section in the README (tone, preset, current sound).
- No yellow "Resource folder not found" warning while connecting (the reminder says it).
- `preset <name>` prints one line when it loads a preset, not two.

## 1.0.0 (2026-11-12)

The first release.

### The library (`AmpService`)
- Connects over USB, reads the amp at start-up, and with `keep_connected()` reconnects by
  itself after an unplug or a power-cycle.
- Every knob and switch by name: `get`, `set`, and `set_latest` for sliders.
- Presets: the list of names, `select_preset`, and `save` (overwrites the loaded preset).
- Each stage's model, named from the Line 6 app's own files when they're installed.
- The preset's tempo, from every preset dump and the tap button.
- The preset knob: which slot (0 to 15) each position loads, worked out from the loaded
  preset's name, so `preset_number` and `knob_position` are known after a knob turn and at
  start-up.
- Events for every change: connection, preset, parameter, knob, tap, save.

### The `silkline` command
- Connects straight away, then a prompt with `status`, `presets`, `preset`,
  `preset_knob`, `get`, `set`, `on`, `off`, `params`, `models`, `save`, `watch`, `log`
  and `help`.
- Tab completion, did-you-mean for typos, and quiet usage hints.
- A red title with a new waveform each start, colours that switch off outside a
  terminal or with `NO_COLOR`, and symbols that work in most terminal fonts.

### Project
- 551 tests, no dependencies, Python 3.10 or newer, MIT licence.
