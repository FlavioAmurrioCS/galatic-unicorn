"""Galactic Unicorn ntfy.sh notifier: scroll incoming messages and play a chime."""

import gc
import math
import time

import machine
import network
import rp2
from galactic import GalacticUnicorn
from picographics import DISPLAY_GALACTIC_UNICORN, PicoGraphics

import chime
import config
import contrib
import secrets
from ntfy import NtfyStream

gu = GalacticUnicorn()
gfx = PicoGraphics(display=DISPLAY_GALACTIC_UNICORN)
gfx.set_font("bitmap8")
W, H = GalacticUnicorn.WIDTH, GalacticUnicorn.HEIGHT

BLACK = gfx.create_pen(0, 0, 0)
YELLOW = gfx.create_pen(255, 180, 0)
GREEN = gfx.create_pen(0, 120, 0)
RED = gfx.create_pen(255, 0, 0)
# ntfy priority 1..5 -> text colour
PRIO_PENS = {
    1: gfx.create_pen(40, 60, 160),
    2: gfx.create_pen(40, 60, 160),
    3: gfx.create_pen(255, 255, 255),
    4: gfx.create_pen(255, 120, 0),
    5: gfx.create_pen(255, 0, 0),
}

QUEUE_MAX = 5
TICK_ACTIVE_MS = 20  # ~50 fps while a message scrolls
TICK_IDLE_MS = 100  # idle: still quick enough for button taps and new messages
LIGHT_SAMPLE_MS = 1000

asleep = False  # SLEEP button: display off


def status_pixel(pen):
    if not asleep:
        gfx.set_pen(pen)
        gfx.pixel(W - 1, H - 1)


def show_status_only(pen):
    gfx.set_pen(BLACK)
    gfx.clear()
    if config.CONTRIB_IDLE and not asleep:
        contrib.draw(gfx)
    status_pixel(pen)
    gu.update(gfx)


class Brightness:
    """Brightness from the light sensor (or the fixed setting), times a LUX +/- scale."""

    def __init__(self):
        self.scale = 1.0
        self.light = None  # smoothed sensor reading
        self.next_sample = time.ticks_ms()
        self.applied = -1.0

    def target(self):
        if not config.AUTO_BRIGHTNESS or self.light is None:
            base = config.BRIGHTNESS
        else:
            lo = math.log(max(config.LIGHT_DARK, 1))
            hi = math.log(max(config.LIGHT_BRIGHT, config.LIGHT_DARK + 1))
            f = (math.log(max(self.light, 1)) - lo) / (hi - lo)
            f = min(max(f, 0.0), 1.0)
            base = config.BRIGHTNESS_MIN + f * (config.BRIGHTNESS_MAX - config.BRIGHTNESS_MIN)
        return min(max(base * self.scale, 0.01), 1.0)

    def adjust(self, factor):
        self.scale = min(max(self.scale * factor, 0.2), 4.0)
        self.apply()

    def sample(self):
        """Call only while the screen is idle (blank)."""
        if not config.AUTO_BRIGHTNESS:
            return
        now = time.ticks_ms()
        if time.ticks_diff(now, self.next_sample) < 0:
            return
        self.next_sample = time.ticks_add(now, LIGHT_SAMPLE_MS)
        reading = gu.light()
        self.light = reading if self.light is None else 0.8 * self.light + 0.2 * reading
        self.apply()

    def apply(self):
        b = self.target()
        if abs(b - self.applied) >= 0.01:
            print("light: %.1f -> brightness %.2f (scale %.2f)" % (self.light or -1, b, self.scale))
            gu.set_brightness(b)
            self.applied = b


def check_offline(stream):
    """Last resort: reboot if the ntfy stream hasn't been healthy for too long.

    Covers failure loops that retrying alone can't fix, such as a fragmented heap
    (no room for a TLS handshake) or a stuck Wi-Fi driver.
    """
    if stream is None:
        return
    offline_ms = time.ticks_diff(time.ticks_ms(), stream.last_ok)
    if offline_ms > config.OFFLINE_RESET_S * 1000:
        print("offline for %ds, rebooting" % (offline_ms // 1000))
        show_status_only(RED)
        time.sleep(1)
        machine.reset()


def connect_wifi(stream=None):
    """Block until connected, retrying with a status pixel (see check_offline)."""
    rp2.country(getattr(config, "WIFI_COUNTRY", "US"))
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    attempt = 0
    while not wlan.isconnected():
        attempt += 1
        print("wifi: connecting to", secrets.WIFI_SSID, "attempt", attempt)
        wlan.disconnect()
        wlan.connect(secrets.WIFI_SSID, secrets.WIFI_PASSWORD)
        for _ in range(40):
            st = wlan.status()
            if st == network.STAT_GOT_IP or st < 0:
                break
            show_status_only(YELLOW)
            time.sleep(0.5)
        if not wlan.isconnected():
            print("wifi: failed, status", wlan.status())
            show_status_only(RED)
            check_offline(stream)
            time.sleep(min(2 * attempt, 30))
    print("wifi: connected", wlan.ifconfig()[0])
    return wlan


def format_msg(ev):
    title = ev.get("title")
    text = ev.get("message", "")
    s = "%s: %s" % (title, text) if title else text
    # bitmap8 has no glyphs outside ASCII
    return "".join(c if 32 <= ord(c) < 127 else "?" for c in s.replace("\n", "  "))


class Buttons:
    """Edge-triggered button reads."""

    def __init__(self):
        self.prev = {}

    def pressed(self, sw):
        now = gu.is_pressed(sw)
        was = self.prev.get(sw, False)
        self.prev[sw] = now
        return now and not was


def next_message(queue):
    """Pop the next message to show; while asleep only urgent ones."""
    for i, item in enumerate(queue):
        if not asleep or item[1] >= config.URGENT_PRIORITY:
            return queue.pop(i)
    return None


def main():
    global asleep
    brightness = Brightness()
    brightness.apply()
    gu.set_volume(config.VOLUME)
    show_status_only(YELLOW)

    wlan = connect_wifi()
    stream = NtfyStream(
        config.NTFY_SERVER,
        config.NTFY_PORT,
        secrets.NTFY_TOPIC,
        getattr(secrets, "NTFY_TOKEN", None),
        config.STREAM_TIMEOUT,
    )
    buttons = Buttons()

    queue = []  # (text, priority, quiet)
    last = None  # most recent message shown
    current = None  # message being scrolled
    scroll = 0.0
    width = 0
    repeats = 0
    drawn = None  # what the idle screen last showed, to skip redundant redraws

    while True:
        if not wlan.isconnected():
            print("wifi: lost connection")
            stream.close()
            wlan = connect_wifi(stream)
        check_offline(stream)

        for ev in stream.poll():
            prio = ev.get("priority", 3)
            print("msg:", prio, ev.get("title"), ev.get("message"))
            # Shown without a chime on wake if it arrives while asleep.
            queue.append((format_msg(ev), prio, asleep and prio < config.URGENT_PRIORITY))
            if len(queue) > QUEUE_MAX:
                queue.pop(0)

        # buttons
        if buttons.pressed(GalacticUnicorn.SWITCH_BRIGHTNESS_UP):
            brightness.adjust(1.25)
        if buttons.pressed(GalacticUnicorn.SWITCH_BRIGHTNESS_DOWN):
            brightness.adjust(1 / 1.25)
        if buttons.pressed(GalacticUnicorn.SWITCH_SLEEP):
            asleep = not asleep
            print("display", "off" if asleep else "on")
            if asleep and current and current[1] < config.URGENT_PRIORITY:
                current = None
        if buttons.pressed(GalacticUnicorn.SWITCH_VOLUME_UP):
            gu.adjust_volume(0.1)
            chime.play(gu)
        if buttons.pressed(GalacticUnicorn.SWITCH_VOLUME_DOWN):
            gu.adjust_volume(-0.1)
            chime.play(gu)
        if (
            buttons.pressed(GalacticUnicorn.SWITCH_A)
            and last is not None
            and current is None
            and not asleep
        ):
            queue.append((last[0], last[1], False))
        if buttons.pressed(GalacticUnicorn.SWITCH_D):
            queue = []
            current = None

        # start next message
        if current is None and queue:
            current = next_message(queue)
            if current:
                last = current
                width = gfx.measure_text(current[0], 1)
                scroll = -float(W)
                repeats = 0
                drawn = None
                if not current[2]:
                    chime.play(gu, current[1])

        online = stream.connected and wlan.isconnected()
        if current:
            gfx.set_pen(BLACK)
            gfx.clear()
            gfx.set_pen(PRIO_PENS.get(current[1], PRIO_PENS[3]))
            gfx.text(current[0], round(-scroll), 2, -1, 1)
            scroll += config.SCROLL_SPEED
            if scroll > width:
                repeats += 1
                scroll = -float(W)
                if repeats >= config.SCROLL_REPEATS:
                    current = None
                    gc.collect()
            status_pixel(GREEN if online else RED)
            gu.update(gfx)
            time.sleep_ms(TICK_ACTIVE_MS)
        else:
            # Idle: the screen is blank, so sample the light sensor, and only
            # redraw when the status pixel or sleep state actually changes.
            brightness.sample()
            state = (asleep, online)
            if state != drawn:
                show_status_only(GREEN if online else RED)
                drawn = state
            time.sleep_ms(TICK_IDLE_MS)


def run():
    try:
        main()
    except KeyboardInterrupt:
        raise
    except Exception as e:
        import sys

        sys.print_exception(e)  # pyrefly: ignore[missing-attribute]  # MicroPython-only
        gfx.set_pen(BLACK)
        gfx.clear()
        gfx.set_pen(RED)
        gfx.text("ERR", 15, 2, -1, 1)
        gu.update(gfx)
        time.sleep(10)
        machine.reset()


# The board runs main.py as __main__; importing it (e.g. from a test) doesn't start the loop.
if __name__ == "__main__":
    run()
