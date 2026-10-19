from math import cos, sin, pi
from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "gfx/interface/DGL_pp_click_animation.dds"
WIDTH, HEIGHT, FRAMES = 256, 112, 48
GOLD = (226, 193, 117, 255)


def symbol(kind):
    image = Image.new("RGBA", (48, 48))
    draw = ImageDraw.Draw(image)
    if kind == 0:
        draw.ellipse((9, 9, 39, 39), fill=(90, 73, 39, 255), outline=GOLD, width=2)
        draw.ellipse((13, 13, 35, 35), outline=(172, 145, 85, 255))
        draw.line((21, 32, 21, 17, 28, 17, 30, 19, 30, 23, 28, 25, 21, 25), fill=GOLD, width=2)
    elif kind == 1:
        points = []
        for index in range(10):
            angle = -pi / 2 + index * pi / 5
            radius = 17 if index % 2 == 0 else 8
            points.append((24 + radius * cos(angle), 24 + radius * sin(angle)))
        draw.polygon(points, fill=(149, 124, 67, 255), outline=GOLD, width=2)
    elif kind == 2:
        draw.rectangle((10, 13, 38, 36), fill=(69, 66, 53, 255), outline=GOLD, width=2)
        draw.line((10, 19, 38, 19), fill=GOLD, width=2)
        draw.line((22, 13, 22, 36), fill=GOLD, width=2)
        draw.line((27, 13, 27, 36), fill=GOLD, width=2)
    else:
        draw.polygon(((9, 36), (9, 23), (19, 17), (19, 23), (29, 17), (29, 23), (39, 23), (39, 36)),
                     fill=(68, 75, 73, 255), outline=GOLD, width=2)
        draw.rectangle((33, 10, 38, 23), fill=(68, 75, 73, 255), outline=GOLD, width=2)
        for left in (14, 23, 32):
            draw.rectangle((left, 28, left + 3, 31), fill=GOLD)
    return image


def make_frame(index, symbols):
    image = Image.new("RGBA", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((6, 7, 251, 107), radius=9, fill=(0, 0, 0, 90))
    draw.rounded_rectangle((3, 3, 248, 102), radius=8, fill=(24, 30, 32, 245),
                           outline=(118, 107, 75, 255), width=2)
    draw.line((18, 17, 235, 17), fill=(95, 88, 66, 255))
    highlight = 20 + (index * 11) % 188
    draw.line((highlight, 17, min(highlight + 24, 235), 17), fill=GOLD, width=2)
    for reel, left in enumerate((25, 99, 173)):
        draw.rounded_rectangle((left - 4, 27, left + 56, 89), radius=4,
                               fill=(12, 18, 20, 255), outline=(155, 133, 85, 255))
        window = Image.new("RGBA", (52, 54))
        travel = index * (11 - reel) + reel * 19
        step, offset = divmod(travel, 48)
        for row in range(3):
            window.alpha_composite(symbols[(step + row + reel) % len(symbols)], (2, row * 48 - offset))
        image.alpha_composite(window, (left, 31))
        draw.line((left, 30, left + 52, 30), fill=(219, 191, 123, 255))
    draw.polygon(((13, 54), (19, 58), (13, 62)), fill=GOLD)
    draw.polygon(((239, 54), (233, 58), (239, 62)), fill=GOLD)
    opacity = max(0, min(1, (index + 1) / 6, (FRAMES - 1 - index) / 8))
    image.putalpha(image.getchannel("A").point(lambda alpha: round(alpha * opacity)))
    return image


def main():
    symbols = [symbol(index) for index in range(4)]
    strip = Image.new("RGBA", (WIDTH * FRAMES, HEIGHT))
    for index in range(FRAMES):
        strip.paste(make_frame(index, symbols), (index * WIDTH, 0))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    strip.save(OUTPUT, pixel_format="DXT5")
    print(f"Generated {OUTPUT}: {WIDTH}x{HEIGHT}, {FRAMES} frames at 24 fps")


if __name__ == "__main__":
    main()
