# AGENTS.md

This file provides guidance to AI coding agents working with code in this
repository.

## What this is

MicroPython firmware app for a Pimoroni **Galactic Unicorn** (53×11 LED matrix,
Raspberry Pi Pico W / RP2040, speaker, light sensor). It subscribes to an
ntfy.sh topic, scrolls each message and plays a synth chime. The code in
`device/` runs **on the board**, not on the host; everything else is host
tooling.

## Commands

All tasks are mise tasks in `.config/mise.toml` (`mise tasks` lists them). They
use `uvx mpremote connect auto`, so the board must be plugged in over USB.

```sh
mise run deploy      # copy device/*.py to the board and reset it
mise run logs        # soft-reset and follow print output (Ctrl-] quits)
mise run send "msg" -t Title -p 5   # post to the topic in device/secrets.py
mise run info        # firmware version on the board
mise run backup      # copy the board's filesystem to ./backup
mise run flash       # download, verify (sha256) and flash firmware; WIPES the board

mise run stubs       # uv sync + stub fix-up (needed before type checking)
mise run typecheck   # pyrefly check && ty check
mise run lint        # ruff check + ruff format --check
mise run check       # every pre-commit hook on all files
mise run hooks       # install the pre-commit hook (and the stubs it needs)
```

`device/secrets.py` (gitignored, template `secrets.py.example`) holds Wi-Fi
credentials and `NTFY_TOPIC`; `deploy` refuses to run without it.

## Testing on the board

There is no host test suite: behaviour is verified on the real board.

- `main.py` only starts its loop under `if __name__ == "__main__":` (true when
  the board boots it), so a test script can `import main` and call
  `main.connect_wifi()`, `main.main()` and friends, then run with
  `uvx mpremote connect auto run <script>.py`.
- To fake hardware, replace the module global: `main.gu = Wrapper()` where the
  wrapper delegates through `__getattr__` to the real `GalacticUnicorn` and
  overrides `light()`, `is_pressed()`, `update()` or `play_synth()`. Every
  function in `main` and `chime.play(gu)` uses that global.
- To test message delivery, have the script print a marker and let a host loop
  watch the output and run `mise run send` at that moment (for example, to
  send while the board is deliberately offline).
- Any `mpremote` command interrupts the running `main.py` and leaves the board
  at the REPL. Run `uvx mpremote connect auto reset` afterwards. To watch a
  normal run without interrupting it, read the serial port passively (pyserial,
  no writes). Right after a reset the USB port disappears for a few seconds.
- Wi-Fi at the board's location is weak: a first connection attempt failing
  with status -1/-2/-3 is normal and retried.

## MicroPython constraints

- MicroPython v1.29 reports Python 3.4 but supports roughly 3.8 syntax, **minus
  positional-only parameters**. No `match`, no `X | Y` at runtime, no `typing`
  module (guard any `typing` import). ruff, ty, pyrefly and Pylance all target
  3.8 for this reason.
- Use the MicroPython APIs: `time.ticks_ms()` / `ticks_diff()` / `ticks_add()`
  for timing (wraparound-safe), `time.sleep_ms()`, `sys.print_exception()`.
- TLS goes through the built-in `tls` module (`tls.SSLContext(...)`), not
  `ssl.wrap_socket`. Certificates aren't verified (no CA bundle on the board).
- `ctx.verify_mode` and `sys.print_exception` work on the board but are missing
  from some stubs: they carry `# pyrefly: ignore[...]` / `# ty: ignore[...]`
  comments. Keep those rather than "fixing" the code.
- Memory is tight (~130 KB free): a TLS handshake needs a large free block,
  hence the `gc.collect()` calls.

## Architecture (device/)

- **`main.py`**: one cooperative loop, no threads. Each tick it checks Wi-Fi,
  runs the offline watchdog, polls the stream, reads buttons, then either
  scrolls the current message (20 ms tick) or idles (100 ms tick, redrawing only
  when the `(asleep, online)` state changes, and sampling the light sensor).
  Queue items are `(text, priority, quiet)`; `quiet` skips the chime for
  messages that arrived while the display was asleep.
- **`ntfy.py`** (`NtfyStream`): a non-blocking client for ntfy's JSON stream
  (`GET /<topic>/json`). It sends **HTTP/1.0** on purpose, so the server doesn't
  use chunked encoding and the body is plain newline-delimited JSON. `poll()`
  must be called often and never blocks once connected; `_connect()` does block
  (DNS, TCP with a 15 s timeout, TLS handshake).
- **Reconnect and resume**: on any error, `_fail()` reconnects with backoff
  (1 → 60 s). On reconnect it resumes with `?since=<last message id>`, or
  `?since=<unix time of the last event>` before any message has arrived, so
  messages sent during an outage are delivered. With no data for
  `STREAM_TIMEOUT`, it reconnects.
- **Watchdog**: `stream.last_ok` only advances on parsed ntfy events. If it is
  older than `config.OFFLINE_RESET_S`, `check_offline()` reboots the board; it
  runs both in the main loop and inside `connect_wifi()`'s retry loop. Unhandled
  exceptions show "ERR" and reboot after 10 s.
- **Brightness** (`Brightness` class): it maps the smoothed light reading onto
  `BRIGHTNESS_MIN..MAX` on a log scale between `LIGHT_DARK` and `LIGHT_BRIGHT`,
  times a LUX-button scale. The sensor is sampled only while the screen is
  blank, so the display can't feed back into the reading.
- **Sleep**: the SLEEP button blanks the display, status pixel included.
  Non-urgent messages are held; priority ≥ `URGENT_PRIORITY` still shows and
  chimes.
- **`config.py`** has the tunables; `chime.py` plays notes on synth channel 0
  (envelope times are in **seconds**, not ms).

## Type checking setup (why it looks unusual)

- The stubs (`micropython-rp2-rpi_pico_w-stubs`, `pimoroni-pico-stubs`) are a
  `dev` dependency group installed into `.venv`. That brings MicroPython's
  stdlib as a typeshed-style `stdlib/` folder in site-packages.
- **ty** uses that folder as its typeshed
  (`typeshed = ".venv/lib/python3.12/site-packages"`). The custom typeshed must
  not be inside a first-party root or `extra-paths`, or ty 1.2.0 panics.
  site-packages is safe because ty searches it after the stdlib. This is also
  why `[tool.ty.environment] root = ["device"]`.
- **pyrefly** crashes with MicroPython's stdlib as its typeshed, so it puts
  site-packages on its `search-path` instead. It warns that its bundled typeshed
  starts at Python 3.10; that warning is expected.
- `mise run stubs` copies top-level stubs that MicroPython's `stdlib/VERSIONS`
  claims (e.g. `time`, `gc`, `socket`) into `stdlib/`. Without that step ty and
  Pylance can't resolve `import time`.
- The site-packages path in `pyproject.toml` includes `python3.12`, matching
  `.python-version`; change both together.
- The ty pre-commit hook is a local `mise exec ty -- ty check`. The
  system-hooks `mise-ty` hook runs `uv check`, which fails on this virtual
  (`package = false`) project.

## Firmware

The firmware is Pimoroni `pimoroni/unicorn` releases (Galactic builds moved
there from `pimoroni-pico` in v1.25). The version and sha256 are pinned in
`[env]` of `.config/mise.toml`. The `-with-filesystem` build erases the board's
files, so run `mise run backup` first. `flash` enters the bootloader by itself;
if that fails, hold BOOTSEL and tap RESET.
