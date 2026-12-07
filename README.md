# Galactic Unicorn ntfy notifier

Scrolls messages from an [ntfy](https://ntfy.sh) topic across a Pimoroni
Galactic Unicorn (Pico W) and plays a chime.

- Firmware: [pimoroni/unicorn](https://github.com/pimoroni/unicorn/releases)
  `v1.29.0` (`pico_w_galactic-…-with-filesystem.uf2`)
- Text colour follows ntfy priority: 1–2 blue, 3 white, 4 orange, 5 red (with an
  urgent chime)
- Bottom-right pixel: yellow = joining Wi-Fi, green = connected to ntfy, red =
  offline/retrying

## Setup

Requires [mise](https://mise.jdx.dev) (installs the pinned `uv`, used for
`uvx mpremote`). Run `mise tasks` to list everything.

```sh
cp device/secrets.py.example device/secrets.py   # Wi-Fi + ntfy topic
mise run backup # copy board files to ./backup (flashing wipes them)
mise run flash  # download + verify + flash firmware (enters bootloader automatically)
mise run deploy # upload device/*.py and restart
```

If `mise run flash` can't enter the bootloader, hold **BOOTSEL** on the back,
tap **RESET**, and run it again.

## Use

```sh
mise run send "Hello"                     # priority 3
mise run send "Door open" -t Alarm -p 5
mise run logs                              # watch device output (Ctrl-] to exit)
```

or from anywhere: `curl -d "hi" ntfy.sh/<topic>`.

Buttons: **A** replays the last message, **D** clears the queue, **VOL +/-**
adjusts volume (plays a chime), **LUX +/-** makes the display brighter or
dimmer. **SLEEP** turns the display off: messages are held and shown silently
when you press it again, but urgent ones (priority 5) still show and chime.

## Power saving

- Brightness follows the light sensor (dim in the dark, brighter in daylight).
  Tune `LIGHT_DARK`, `LIGHT_BRIGHT`, `BRIGHTNESS_MIN` and `BRIGHTNESS_MAX` in
  `device/config.py`; the board logs readings as `light: ...` (`mise run logs`).
  Set `AUTO_BRIGHTNESS: bool = False` to use the fixed `BRIGHTNESS` instead.
- Between messages the screen is blank and only redrawn when something changes.

## Development (types / LSP)

```sh
mise run stubs      # uv sync: MicroPython 1.29 rp2 + Pimoroni stubs into .venv
mise run typecheck  # pyrefly + ty
mise run lint       # ruff
mise run hooks      # install the pre-commit hook (and the stubs it needs)
```

The board runs MicroPython v1.29. It reports Python 3.4 but supports roughly 3.8
syntax (no positional-only parameters, no `typing` module), so ruff, ty and
pyrefly all target Python 3.8. Pylance/pyright pick up `[tool.pyright]` in
`pyproject.toml`; run **Developer: Reload Window** after installing stubs.

## Notes

- The Pico W only supports 2.4 GHz Wi-Fi. Weak signal shows up as repeated
  `wifi: failed, status -1/-3` in the logs.
- Public ntfy.sh topics are readable by anyone who knows the name, so use an
  unguessable one.
- Future: text-to-speech through a small bridge on the Mac (macOS `say` → PCM
  streamed to `gu.play_sample`).
