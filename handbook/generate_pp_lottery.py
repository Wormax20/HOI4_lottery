from pathlib import Path
import argparse
import re
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from generate_pp_click_animation import symbol


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "gfx/interface/DGL_pp_lottery_case"
WIDTH, HEIGHT, CARD_HEIGHT, FRAMES, FPS, STOP_FRAME = 576, 164, 128, 85, 12, 84
TILE_WIDTH, ITEM_WIDTH, ITEM_HEIGHT, PITCH, TARGET_SLOT = 192, 132, 104, 144, 24
TILES = (("_left", 0), ("", TILE_WIDTH), ("_right", TILE_WIDTH * 2))
REWARD_IDS = (*range(1, 10), *range(18, 36))
GOLD = (226, 193, 117, 255)
FONT = "C:/Windows/Fonts/msjh.ttc"


@lru_cache(maxsize=1)
def reward_names():
    source = (ROOT / "localisation/simp_chinese/YJ_misc_l_simp_chinese.yml").read_text(encoding="utf-8-sig")
    titles = dict(re.findall(r'KoKi_YJ_pp\.(\d+)\.title:\d*\s+"([^"]*)"', source))
    return {reward: re.sub(r"§.", "", titles[str(reward)]).split(":", 1)[-1].strip()
            for reward in REWARD_IDS}


def reward_card(reward, title):
    card = Image.new("RGBA", (ITEM_WIDTH, ITEM_HEIGHT), (22, 28, 38, 255))
    draw = ImageDraw.Draw(card)
    color = (103, 145, 224, 255)
    kind = 3 if reward in (1, 2, 19, 21, 23, 24, 28, 29) else 1
    if reward in (18, 20):
        kind = 0
    elif reward in (30, 31, 32, 33, 34):
        kind = 2
    if kind == 3:
        color = (174, 117, 225, 255)
    elif reward in (3, 9, 35):
        color = (88, 190, 176, 255)
    elif reward == 18:
        color = GOLD
    if reward in (6, 7, 8, 20, 29):
        color = (219, 117, 112, 255)
    for y in range(ITEM_HEIGHT):
        weight = 0.16 * (1 - y / ITEM_HEIGHT)
        shade = tuple(round(base + (channel - base) * weight)
                      for base, channel in zip((20, 26, 35), color[:3]))
        draw.line((0, y, ITEM_WIDTH - 1, y), fill=(*shade, 255))
    draw.rectangle((0, 0, ITEM_WIDTH - 1, ITEM_HEIGHT - 1), outline=(61, 70, 84, 255))
    draw.rectangle((1, ITEM_HEIGHT - 5, ITEM_WIDTH - 2, ITEM_HEIGHT - 2), fill=color)
    draw.ellipse((42, 8, 90, 56), fill=(35, 44, 57, 255))
    card.alpha_composite(symbol(kind), (42, 8))
    draw.line((12, 65, ITEM_WIDTH - 13, 65), fill=(53, 62, 76, 255))
    font = ImageFont.truetype(FONT, 14)
    while draw.textlength(title, font=font) > ITEM_WIDTH - 12:
        font = ImageFont.truetype(FONT, font.size - 1)
    draw.text((ITEM_WIDTH / 2, 78), title, font=font, anchor="mm", fill=(226, 231, 238, 255))
    return card


@lru_cache(maxsize=1)
def labels():
    source = (ROOT / "localisation/simp_chinese/DGL_pp_lottery_l_simp_chinese.yml").read_text(encoding="utf-8-sig")
    return dict(re.findall(r'^\s*(\w+):\d*\s+"([^"]*)"', source, re.M))


@lru_cache(maxsize=len(REWARD_IDS))
def reel_order(reward):
    order = list(REWARD_IDS)
    random.Random(719 + reward).shuffle(order)
    target = order.index(reward)
    order[target], order[TARGET_SLOT] = order[TARGET_SLOT], order[target]
    return order


def reel_travel(index):
    progress = max(0, min(index / STOP_FRAME, 1))
    return TARGET_SLOT * PITCH * (1 - (1 - progress) ** 3)


@lru_cache(maxsize=1)
def edge_shadow():
    shadow = Image.new("RGBA", (WIDTH, CARD_HEIGHT))
    draw = ImageDraw.Draw(shadow)
    for x in range(64):
        opacity = round(210 * (1 - x / 64) ** 2)
        draw.line((x, 0, x, CARD_HEIGHT - 1), fill=(10, 14, 20, opacity))
        draw.line((WIDTH - x - 1, 0, WIDTH - x - 1, CARD_HEIGHT - 1), fill=(10, 14, 20, opacity))
    return shadow


def make_frame(index, reward, cards):
    order = reel_order(reward)
    travel = reel_travel(index)
    step = int(travel // PITCH)
    reel = Image.new("RGBA", (WIDTH, CARD_HEIGHT), (10, 14, 20, 255))
    for slot in range(step - 3, step + 4):
        left = round(WIDTH / 2 - ITEM_WIDTH / 2 + slot * PITCH - travel)
        reel.alpha_composite(cards[order[slot % len(order)]], (left, 12))
    reel.alpha_composite(edge_shadow())
    draw = ImageDraw.Draw(reel)
    draw.line((0, 0, WIDTH - 1, 0), fill=(74, 82, 96, 255))
    draw.line((0, CARD_HEIGHT - 1, WIDTH - 1, CARD_HEIGHT - 1), fill=(74, 82, 96, 255))
    center = WIDTH // 2
    draw.polygon(((center - 7, 0), (center + 7, 0), (center, 11)), fill=GOLD)
    draw.polygon(((center - 7, 127), (center + 7, 127), (center, 117)), fill=GOLD)
    if index >= STOP_FRAME:
        left = (WIDTH - ITEM_WIDTH) // 2
        draw.rectangle((left - 2, 10, left + ITEM_WIDTH + 1, 117), outline=GOLD, width=2)
    frame = Image.new("RGBA", (WIDTH, HEIGHT))
    frame.alpha_composite(reel)
    if index >= STOP_FRAME:
        draw = ImageDraw.Draw(frame)
        text = labels()["DGL_pp_lottery_reward_prefix"] + reward_names()[reward]
        font = ImageFont.truetype(FONT, 16)
        while draw.textlength(text, font=font) > WIDTH - 4:
            font = ImageFont.truetype(FONT, font.size - 1)
        draw.text((WIDTH / 2, 150), text, font=font, fill=GOLD, anchor="mm")
    return frame


def confirm_frame(index):
    frame = Image.new("RGBA", (148, 36))
    draw = ImageDraw.Draw(frame)
    draw.rounded_rectangle((0, 0, 147, 35), radius=4, fill=(49, 62, 63, 255), outline=GOLD, width=2)
    draw.text((74, 18), labels()["DGL_pp_lottery_confirm"], font=ImageFont.truetype(FONT, 18), fill=GOLD, anchor="mm")
    return frame


def idle_card():
    card = Image.new("RGBA", (192, 96))
    draw = ImageDraw.Draw(card)
    draw.line((60, 12, 132, 84), fill=(219, 139, 121, 255), width=16)
    draw.line((132, 12, 60, 84), fill=(219, 139, 121, 255), width=16)
    return card


def case_panel():
    panel = Image.new("RGBA", (640, 344), (21, 27, 35, 255))
    draw = ImageDraw.Draw(panel)
    draw.rectangle((0, 0, 639, 343), outline=(76, 85, 98, 255), width=2)
    draw.rectangle((2, 2, 637, 53), fill=(28, 35, 45, 255))
    draw.line((32, 54, 607, 54), fill=(71, 80, 94, 255))
    draw.rectangle((32, 53, 111, 55), fill=GOLD)
    draw.rectangle((26, 66, 613, 205), fill=(10, 14, 20, 255), outline=(48, 58, 72, 255))
    draw.line((32, 250, 607, 250), fill=(48, 58, 72, 255))
    return panel


def preview_window(index, reward, cards):
    window = case_panel()
    draw = ImageDraw.Draw(window)
    draw.text((320, 28), labels()["DGL_pp_lottery_title"], anchor="mm",
              font=ImageFont.truetype(FONT, 24), fill=(226, 231, 238, 255))
    window.alpha_composite(make_frame(index, reward, cards), (32, 72))
    window.alpha_composite(confirm_frame(index), (246, 262))
    draw.text((320, 318), labels()["DGL_pp_lottery_timeout"], anchor="mm",
              font=ImageFont.truetype(FONT, 16), fill=(158, 169, 184, 255))
    return window


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview-dir", type=Path)
    args = parser.parse_args()
    names = reward_names()
    cards = {reward: reward_card(reward, names[reward]) for reward in REWARD_IDS}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for reward in REWARD_IDS:
        strips = [Image.new("RGBA", (TILE_WIDTH * FRAMES, HEIGHT)) for _ in TILES]
        for index in range(FRAMES):
            frame = make_frame(index, reward, cards)
            for strip, (_, x) in zip(strips, TILES):
                strip.paste(frame.crop((x, 0, x + TILE_WIDTH, HEIGHT)), (index * TILE_WIDTH, 0))
        for strip, (suffix, _) in zip(strips, TILES):
            strip.save(OUTPUT / f"reward_{reward}{suffix}.dds", pixel_format="DXT5")
        print(f"Generated reward {reward}", flush=True)
    case_panel().save(OUTPUT / "panel.dds", pixel_format="DXT5")
    print(f"Generated {len(REWARD_IDS)} reels: {WIDTH}x{HEIGHT}, {FRAMES} frames at {FPS} fps, three {TILE_WIDTH}px tiles")
    if args.preview_dir:
        args.preview_dir.mkdir(parents=True, exist_ok=True)
        sheet = Image.new("RGB", (WIDTH * 3, HEIGHT * 9), (21, 27, 35))
        for index, reward in enumerate(REWARD_IDS):
            sheet.paste(make_frame(FRAMES - 1, reward, cards),
                        ((index % 3) * WIDTH, (index // 3) * HEIGHT))
        sheet.save(args.preview_dir / "reward-final-frames.png")
        idle_card().save(args.preview_dir / "idle.png")
        stages = Image.new("RGBA", (640, 344 * 3))
        for row, index in enumerate((0, 60, 84)):
            stages.alpha_composite(preview_window(index, 30, cards), (0, row * 344))
        stages.save(args.preview_dir / "reveal-stages.png")
        preview_window(STOP_FRAME, 30, cards).save(args.preview_dir / "case-opening.png")
        frames = [preview_window(index, 30, cards) for index in range(FRAMES)]
        frames.extend([frames[-1]] * 36)
        durations = [10 * (round((index + 1) * 100 / FPS) - round(index * 100 / FPS))
                     for index in range(len(frames))]
        frames[0].save(args.preview_dir / "reward-30.gif", save_all=True,
                       append_images=frames[1:], duration=durations, loop=0)


if __name__ == "__main__":
    main()
