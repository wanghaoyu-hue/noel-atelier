"""Prepare the synthetic soundtrack, icons, and demonstration photo crops."""

import argparse
import math
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from storage import ASSETS, SAMPLES


def soundtrack():
    rate = 44100
    beat = 0.70
    duration = 32 * beat
    track = np.zeros((round(duration * rate), 2))

    def note(start, midi, gain, pan, length=3.8, bell=True):
        time = np.arange(round(length * rate)) / rate
        f = 440 * 2 ** ((midi - 69) / 12)
        partials = [(1, 1), (2.01, 0.38), (3, 0.19), (4.13, 0.08)] if bell else [(1, 1), (2, 0.12)]
        shape = sum(a * np.sin(2 * np.pi * f * k * time) * np.exp(-time * (1.25 + k * 0.38)) for k, a in partials)
        shape *= np.minimum(1, time / (0.014 if bell else 0.22)) * np.clip((length - time) / 0.20, 0, 1)
        index = (round(start * rate) + np.arange(len(time))) % len(track)
        track[index] += gain * shape[:, None] * np.array([math.sqrt(1 - pan), math.sqrt(pan)])

    chords = [(50, 57, 61, 66), (47, 54, 57, 62), (43, 50, 54, 59), (45, 52, 57, 61),
              (50, 57, 61, 66), (47, 54, 59, 62), (43, 55, 57, 62), (45, 52, 59, 64)]
    melody = [(0, 78), (1.5, 81), (2.5, 76), (4, 74), (6, 78), (8, 71), (9, 74), (11, 78),
              (12, 76), (14.5, 73), (16, 74), (17.5, 81), (20, 83), (21, 81), (22.5, 78),
              (24, 74), (25.5, 71), (27, 69), (28, 73), (29.5, 76), (31, 81)]
    for measure, chord in enumerate(chords):
        for offset, voice in enumerate((0, 2, 1, 3)):
            note((measure * 4 + offset) * beat, chord[voice], 0.19, 0.26 + 0.14 * offset, bell=offset > 0)
        note(measure * 4 * beat, chord[0] - 12, 0.16, 0.51, 3.5, False)
    for index, (when, pitch) in enumerate(melody):
        note(when * beat, pitch, 0.24, 0.36 + (index % 3) * 0.15)
        note(when * beat + 0.28, pitch, 0.050, 0.8)
        note(when * beat + 0.49, pitch, 0.024, 0.19)
    track *= 0.56 / np.max(np.abs(track))
    with wave.open(str(ASSETS / "winter-wish.wav"), "wb") as output:
        output.setparams((2, 2, rate, 0, "NONE", "not compressed"))
        output.writeframes((track * 32767).astype("<i2").tobytes())


def icon():
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((10, 10, 246, 246), 54, fill="#130e24", outline="#513657", width=4)
    glow = Image.new("RGBA", image.size)
    light = ImageDraw.Draw(glow)
    for offset in (0, 46, 95):
        light.line((128, 55 + offset, 165 + offset//4, 109 + offset, 91 - offset//4, 109 + offset, 128, 55 + offset), fill="#ed7fae", width=10)
    image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(13)))
    draw = ImageDraw.Draw(image)
    draw.line((89, 107, 128, 52, 168, 107), fill="#ffedd5", width=8, joint="curve")
    draw.line((71, 152, 122, 89, 184, 152, 87, 164), fill="#ffc5d8", width=8, joint="curve")
    draw.line((60, 199, 105, 144, 196, 193, 76, 211), fill="#f3a4c3", width=8, joint="curve")
    draw.polygon([(128, 29), (133, 42), (146, 47), (133, 52), (128, 65), (123, 52), (110, 47), (123, 42)], fill="#fff0c6")
    image.save(ASSETS / "icon.png")
    image.save(ASSETS / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def sample_crops(contact_sheet):
    with Image.open(contact_sheet) as sheet:
        width, height = sheet.size
        for index, (name, _) in enumerate(SAMPLES):
            x, y = index % 2 * width // 2, index // 2 * height // 2
            photo = sheet.crop((x + 3, y + 3, x + width // 2 - 3, y + height // 2 - 3)).convert("RGB")
            ImageOps.fit(photo, (600, 600), Image.Resampling.LANCZOS).save(ASSETS / name, "JPEG", quality=92)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--contact-sheet")
    args = parser.parse_args()
    ASSETS.mkdir(exist_ok=True)
    soundtrack()
    icon()
    if args.contact_sheet:
        sample_crops(args.contact_sheet)
