"""Synthesize the optional hospital interior sound used in the teaching scene."""
from array import array
from math import pi, sin
from pathlib import Path
from random import Random
import sys
import wave


def samples(rate, duration):
    random = Random(27)
    phases = [(random.uniform(0, 2*pi), random.uniform(.25, 1)) for _ in range(26)]
    frames = array("h")
    for index in range(rate * duration):
        seconds = index / rate
        # Integer cycles over one loop keep the value and slope continuous.
        air = sum(level * sin(2*pi*(36 + band*17)*seconds/duration + phase)
                  for band, (phase, level) in enumerate(phases)) / len(phases)
        vent = (0.37 + 0.03 * sin(2*pi*seconds/duration)) * sin(2*pi*47*seconds)
        frames.append(round(32767 * (.18 * air + .052 * vent)))
    if sys.byteorder == "big":
        frames.byteswap()
    return frames.tobytes()


if __name__ == "__main__":
    project = Path(__file__).resolve().parents[3]
    target = Path(__file__).resolve().parents[1] / "web/assets/teaching/hospital-ambience-simulated.wav"
    assert target.resolve().is_relative_to(project)
    assert not any(path.is_symlink() or path.is_junction() for path in (target, *target.parents) if path.is_relative_to(project))
    with wave.open(str(target), "wb") as output:
        output.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        output.writeframes(samples(16000, 8))
