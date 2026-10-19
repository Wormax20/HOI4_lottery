from array import array
from math import exp, floor, pi, sin
from pathlib import Path
import random
import wave

from generate_pp_lottery import FPS, FRAMES, STOP_FRAME, PITCH, reel_travel


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "sound/DGL_pp_lottery/case_roll.wav"
SAMPLE_RATE = 44100
CLICK_SECONDS = 0.032


def tick_frames():
    return [frame for frame in range(1, FRAMES)
            if floor(reel_travel(frame) / PITCH + 0.5)
            > floor(reel_travel(frame - 1) / PITCH + 0.5)]


def render_audio():
    samples = [0.0] * round(STOP_FRAME / FPS * SAMPLE_RATE)
    noise = random.Random(719)
    for frame in tick_frames():
        start = round(frame / FPS * SAMPLE_RATE)
        previous = 0.0
        for offset in range(round(CLICK_SECONDS * SAMPLE_RATE)):
            t = offset / SAMPLE_RATE
            white = noise.uniform(-1, 1)
            transient = (white - previous) * 0.18
            previous = white
            tone = 0.38 * sin(2 * pi * 2300 * t) + 0.18 * sin(2 * pi * 740 * t)
            envelope = min(1, t / 0.0008) * exp(-t * 190)
            samples[start + offset] += (tone + transient) * envelope
    return array("h", (round(max(-0.95, min(0.95, value)) * 32767) for value in samples))


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUTPUT), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(render_audio().tobytes())
    print(f"Generated {OUTPUT}: 7 seconds, {len(tick_frames())} pointer crossings, mono 44.1 kHz PCM16")
    print("Tick frames:", tick_frames())


if __name__ == "__main__":
    main()
