"""Notification chimes using the Galactic Unicorn's built-in synth."""

import time

from galactic import Channel

# (frequency Hz, duration ms) per note
CHIME = [(784, 120), (1047, 220)]  # G5 -> C6
URGENT = [(1047, 100), (784, 100), (1047, 100), (784, 100), (1047, 250)]


def play(gu, priority=3):
    notes = URGENT if priority >= 5 else CHIME
    ch = gu.synth_channel(0)
    ch.configure(
        waveforms=Channel.SINE | Channel.TRIANGLE,
        attack=0.005,
        decay=0.15,
        sustain=0,
        release=0.1,
        volume=1.0,
    )
    gu.play_synth()
    for freq, dur in notes:
        ch.frequency(freq)
        ch.trigger_attack()
        time.sleep_ms(dur)
        ch.trigger_release()
    time.sleep_ms(150)
    gu.stop_playing()
