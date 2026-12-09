from pathlib import Path
import argparse
import json
import math
import re
import subprocess

from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[1]
GAME = Path('F:/Program Files (x86)/Steam/steamapps/common/Hearts of Iron IV')
OUTPUT = ROOT / 'gfx/interface/DGL_jl_lottery'
WIDTH, HEIGHT, TILE, FPS = 640, 360, 80, 30
CLIPS = {'blue': (0, 182), 'purple': (182, 359), 'gold': (359, 534)}
COLORS = {'blue': (101, 190, 255), 'purple': (196, 141, 255), 'gold': (255, 205, 111)}
FONT = 'C:/Windows/Fonts/msjh.ttc'


def block(source, key):
    match = re.search(r'\b' + re.escape(key) + r'\s*=\s*\{', source)
    if not match:
        return ''
    start = match.end()
    depth = 1
    for token in re.finditer(r'"(?:[^"\\]|\\.)*"|#[^\n]*|[{}]', source[start:]):
        if token.group() == '{':
            depth += 1
        elif token.group() == '}':
            depth -= 1
        if depth == 0:
            return source[start:start + token.start()]
    raise ValueError(f'Unclosed block: {key}')


def value(source, key):
    match = re.search(r'\b' + re.escape(key) + r'\s*=\s*(?:"([^"]*)"|([^\s{}]+))', source)
    return (match.group(1) if match.group(1) is not None else match.group(2)) if match else ''


def expand_character_templates(source):
    def expand(match):
        token = match.group(1)
        path = ROOT / 'history/general' / f'{token}.txt'
        if not path.is_file():
            return match.group(0)
        template = block(path.read_text(encoding='utf-8-sig'), 'generate_character')
        if value(template, 'token_base') != token:
            raise ValueError(f'Character template does not match its filename: {path}')
        return 'generate_character = {' + template + '}'

    return re.sub(r'\bgenerate_character\s*=\s*\{\s*token_base\s*=\s*(\w+)\s*\}', expand, source)


def inventory():
    trait_text = (GAME / 'common/unit_leader/00_traits.txt').read_text(encoding='utf-8-sig')
    assignable = set()
    for name in re.findall(r'^\t(\w+)\s*=\s*\{', trait_text, re.M):
        trait = block(trait_text, name)
        if value(trait, 'type') in ('land', 'corps_commander') and value(trait, 'trait_type') in ('assignable_trait', 'assignable_terrain_trait'):
            assignable.add(name)
    terrain = {'desert_fox', 'swamp_fox', 'trait_mountaineer', 'hill_fighter',
               'jungle_rat', 'ranger', 'urban_assault_specialist', 'winter_specialist'}
    sprites = {}
    for path in ROOT.glob('interface/*.gfx'):
        text = path.read_text(encoding='utf-8-sig')
        for sprite in re.split(r'\bspriteType\s*=\s*\{', text)[1:]:
            name, texture = value(sprite, 'name'), value(sprite, 'texturefile') or value(sprite, 'textureFile')
            if name and texture:
                sprites[name] = texture
    rows = []
    for filename in ('YJ_event_character.txt', 'YJ_event_DG_character.txt'):
        text = expand_character_templates((ROOT / 'events' / filename).read_text(encoding='utf-8-sig'))
        for event in re.split(r'(?m)^country_event\s*=\s*\{', text)[1:]:
            event_id = value(event, 'id')
            number = int(event_id.split('.')[-1])
            reward_id = number + 32 if event_id.startswith('DOG_') else number - (number > 20)
            if event_id == 'KoKi_YJ_JL_event.20':
                continue
            army = block(event, 'create_corps_commander')
            navy = block(event, 'create_navy_leader')
            character = army or navy or block(event, 'generate_character')
            army = army or block(character, 'corps_commander')
            navy = navy or block(character, 'navy_leader')
            commander = army or navy
            traits = set(block(commander, 'traits').split())
            slots = set(re.findall(r'\bslot\s*=\s*(\w+)', event))
            needs = {'combined_arms_expert', 'expert_improviser', 'adaptable'} - traits
            prerequisites = (
                ('combined_arms_expert' not in needs or bool(traits & {'cavalry_leader', 'panzer_leader'}))
                and not bool(traits & {'panzer_expert', 'cavalry_expert'})
                and ('expert_improviser' not in needs or ('trickster' in traits and bool(traits & terrain)))
                and ('adaptable' not in needs or len(traits & terrain) >= 2)
            )
            free_slots = int(float(value(commander, 'skill') or 0) * .5) - len(traits & assignable)
            triple = bool(army) and prerequisites and free_slots >= len(needs)
            if slots & {'political_advisor', 'theorist'} or reward_id == 59:
                rarity = 'gold'
            elif slots & {'army_chief', 'navy_chief', 'air_chief', 'high_command'} or triple:
                rarity = 'purple'
            else:
                rarity = 'blue'
            large = value(block(block(character, 'portraits'), 'navy' if navy else 'army'), 'large')
            portrait = value(character, 'portrait_path') or sprites.get(large, large) or sprites.get(value(character, 'small'))
            if not portrait or not (ROOT / portrait).is_file():
                raise ValueError(f'Missing portrait for {event_id}: {portrait}')
            rows.append(dict(id=reward_id, event=event_id, name=value(character, 'name'),
                             portrait=portrait, slots=sorted(slots), triple=triple,
                             skill=value(commander, 'skill'), rarity=rarity))
    rows.sort(key=lambda row: row['id'])
    assert [row['id'] for row in rows] == list(range(1, 70))
    return rows


def card(row):
    color = COLORS[row['rarity']]
    im = Image.new('RGBA', (WIDTH, HEIGHT), (18, 22, 36, 255))
    draw = ImageDraw.Draw(im)
    for x in range(WIDTH):
        strength = .11 + .25 * math.exp(-((x - 152) / 180) ** 2)
        draw.line((x, 0, x, HEIGHT), fill=tuple(int(c * strength) for c in color) + (255,))
    draw.line((30, 28, WIDTH - 30, 28), fill=color, width=1)
    draw.line((30, HEIGHT - 28, WIDTH - 30, HEIGHT - 28), fill=color, width=1)
    for radius in (103, 118, 130):
        draw.ellipse((162 - radius, 180 - radius, 162 + radius, 180 + radius), outline=color + (90,), width=1)
    portrait = Image.open(ROOT / row['portrait']).convert('RGBA')
    portrait = ImageOps.contain(portrait, (202, 254), Image.Resampling.LANCZOS)
    im.alpha_composite(portrait, (162 - portrait.width // 2, 180 - portrait.height // 2))
    draw = ImageDraw.Draw(im)
    stars = {'blue': 3, 'purple': 4, 'gold': 5}[row['rarity']]
    for index in range(stars):
        cx, cy = 332 + index * 29, 234
        points = [(cx + (12 if k % 2 == 0 else 5) * math.cos(-math.pi / 2 + k * math.pi / 5),
                   cy + (12 if k % 2 == 0 else 5) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)]
        draw.polygon(points, fill=color)
    return im


def panel():
    im = Image.new('RGBA', (680, 472), (17, 22, 33, 250))
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 0, 679, 471), outline=(188, 172, 138), width=2)
    draw.line((20, 49, 660, 49), fill=(81, 89, 105), width=1)
    return im


def frames(source, rarity):
    start, end = CLIPS[rarity]
    command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(source),
               '-vf', f'trim=start_frame={start}:end_frame={end},crop=1664:936:128:104,scale={WIDTH}:{HEIGHT}:flags=lanczos',
               '-fps_mode', 'passthrough', '-an', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-']
    data = subprocess.run(command, capture_output=True, check=True).stdout
    stride = WIDTH * HEIGHT * 4
    assert len(data) == (end - start) * stride, (rarity, len(data) // stride, end - start)
    for index in range(end - start):
        yield Image.frombytes('RGBA', (WIDTH, HEIGHT), data[index * stride:(index + 1) * stride])
    yield Image.new('RGBA', (WIDTH, HEIGHT))


def generate(source, preview):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    sounds = ROOT / 'sound/DGL_jl_lottery'
    sounds.mkdir(parents=True, exist_ok=True)
    preview.mkdir(parents=True, exist_ok=True)
    rows = inventory()
    panel().save(OUTPUT / 'panel.dds', pixel_format='DXT5')
    for row in rows:
        card(row).save(OUTPUT / f"reward_{row['id']}.dds", pixel_format='DXT5')
    for rarity, (start, end) in CLIPS.items():
        count = end - start + 1
        strips = [Image.new('RGBA', (count * TILE, HEIGHT)) for _ in range(WIDTH // TILE)]
        frames_out = list(frames(source, rarity))
        for index, frame in enumerate(frames_out):
            for tile, strip in enumerate(strips):
                strip.paste(frame.crop((tile * TILE, 0, (tile + 1) * TILE, HEIGHT)), (index * TILE, 0))
        for tile, strip in enumerate(strips):
            strip.save(OUTPUT / f'wish_{rarity}_{tile}.dds', pixel_format='DXT5')
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', str(start / FPS),
                        '-i', str(source), '-t', str((end - start) / FPS), '-vn', '-ac', '1', '-ar', '44100',
                        '-c:a', 'pcm_s16le', str(sounds / f'wish_{rarity}.wav')], check=True)
        sample = next(row for row in rows if row['id'] == {'blue': 2, 'purple': 7, 'gold': 59}[rarity])
        result = card(sample)
        draw = ImageDraw.Draw(result)
        label = {'blue': '将星初现', 'purple': '群星璀璨', 'gold': '金色传说'}[rarity]
        draw.text((320, 83), label, fill=COLORS[rarity], font=ImageFont.truetype(FONT, 24))
        draw.text((320, 129), sample['name'], fill='white', font=ImageFont.truetype(FONT, 22))
        result.save(preview / f'{rarity}-result.png')
        with subprocess.Popen(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo',
                               '-pix_fmt', 'rgba', '-s', f'{WIDTH}x{HEIGHT}', '-r', str(FPS), '-i', '-',
                               '-i', str(sounds / f'wish_{rarity}.wav'), '-c:v', 'libx264', '-preset', 'fast',
                               '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                               str(preview / f'{rarity}-preview.mp4')], stdin=subprocess.PIPE) as encoder:
            for frame in frames_out[:-1]:
                encoder.stdin.write(frame.tobytes())
            for _ in range(FPS * 2):
                encoder.stdin.write(result.tobytes())
            encoder.stdin.close()
            assert encoder.wait() == 0
        sheet = Image.new('RGB', (WIDTH * 3, HEIGHT * 2))
        for slot, index in enumerate((0, 45, 80, 110, end - start - 1)):
            sheet.paste(frames_out[index], ((slot % 3) * WIDTH, (slot // 3) * HEIGHT))
        sheet.paste(result, (WIDTH * 2, HEIGHT))
        sheet.save(preview / f'{rarity}-stages.png')
        print(f'{rarity}: {count} frames, {(end - start) / FPS:.3f}s, 8 DDS tiles', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--inventory', action='store_true')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--preview', type=Path)
    args = parser.parse_args()
    if args.inventory:
        print(json.dumps(inventory(), ensure_ascii=True))
    elif args.source and args.preview:
        generate(args.source, args.preview)
