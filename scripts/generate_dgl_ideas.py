"""產生閃擊戰法的裝甲裝備等級運算。"""

import argparse
from decimal import Decimal
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / 'common/scripted_effects/DGL_LA_tiers.txt'


def generate_la_tiers():
    # 原裝備表先以等級除以 48，再乘 0.1 並取四位小數。
    # 以萬分位運算，只對原表恰好向下取整的半數扣回一單位。
    corrections = []
    for tier in range(145):
        table_units = Decimal(f'{0.1 * (tier / 48):.4f}') * 10000
        rounded_units = (tier * 125 + 3) // 6
        if rounded_units != table_units:
            assert rounded_units - table_units == 1
            corrections.append(f'\t\t\tcheck_variable = {{ DGL_LA_n = {tier} }}')
    return '\n'.join([
        '# 由 scripts/generate_dgl_ideas.py 產生。裝甲裝備沿用原表的四位小數。',
        'DGL_LA_set_armor_units = {',
        '\tset_temp_variable = { DGL_LA_armor_units = DGL_LA_n }',
        '\tmultiply_temp_variable = { DGL_LA_armor_units = 125 }',
        '\tdivide_temp_variable = { DGL_LA_armor_units = 6 }',
        '\tadd_to_temp_variable = { DGL_LA_armor_units = 0.01 }',
        '\tround_temp_variable = DGL_LA_armor_units',
        '\tif = {', '\t\tlimit = { OR = {', *corrections, '\t\t} }',
        '\t\tsubtract_from_temp_variable = { DGL_LA_armor_units = 1 }',
        '\t}', '}', '',
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='只比對，不寫入')
    args = parser.parse_args()
    content = generate_la_tiers()
    if OUTPUT.exists() and OUTPUT.read_text(encoding='utf-8') == content:
        return
    if args.check:
        parser.exit(1, f'{OUTPUT.name} 與產生器不一致\n')
    OUTPUT.write_text(content, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
