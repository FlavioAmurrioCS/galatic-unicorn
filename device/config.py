# Non-secret settings. Wi-Fi credentials and the ntfy topic live in secrets.py.

NTFY_SERVER = "ntfy.sh"  # host only; HTTPS on port 443
NTFY_PORT = 443

BRIGHTNESS = 0.5  # 0.0 - 1.0, used when AUTO_BRIGHTNESS is off

# Auto brightness from the light sensor (gu.light()), sampled only while the
# screen is idle so the display's own light can't feed back. Readings at or
# below LIGHT_DARK give BRIGHTNESS_MIN, at or above LIGHT_BRIGHT give
# BRIGHTNESS_MAX, on a log scale in between. The board logs readings
# ("light: ...") so these can be tuned. LUX +/- scale the result.
AUTO_BRIGHTNESS: bool = True
LIGHT_DARK = 5
LIGHT_BRIGHT = 400
BRIGHTNESS_MIN = 0.05
BRIGHTNESS_MAX = 0.6
VOLUME = 0.5  # 0.0 - 1.0

SCROLL_SPEED = 0.5  # pixels per frame (~50 fps)
SCROLL_REPEATS = 2  # times each message scrolls before going idle

# Seconds without any data (ntfy sends a keepalive every ~45s) before reconnecting.
STREAM_TIMEOUT = 120

# Reboot the board if the ntfy stream hasn't been healthy for this many seconds
# (covers Wi-Fi outages too). Rebooting is quick and clears any stuck state.
OFFLINE_RESET_S = 600

WIFI_COUNTRY = "US"  # 2-letter regulatory domain for the Wi-Fi radio

# SLEEP button turns the display off. Messages keep arriving and are shown
# (without a chime) on wake; urgent ones still show and chime while asleep.
URGENT_PRIORITY = 5

# Temporary: show the static GitHub contribution graph (contrib.py) on the idle
# screen instead of a blank one. Set to False to go back to a dark idle screen.
CONTRIB_IDLE: bool = True
