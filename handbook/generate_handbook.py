"""Build the handbook and debug-only event controls from the existing lottery scripts."""
from collections import Counter
from pathlib import Path
import argparse
import json
import math
import re
import unicodedata
from opencc import OpenCC

from test_industry_balance import parse, fields
from generate_jl_lottery import block, value, inventory, expand_character_templates
from handbook_effects import Descriptions, localisation

ROOT = Path(__file__).resolve().parents[1]
CONVERTER = OpenCC('t2s')
FOLLOWUP_PREVIEWS = {'KoKi_YJ_ENG_event.108': ('KoKi_YJ_ENG_event.109',)}


def read(path):
    return (ROOT / path).read_text(encoding='utf-8-sig')


def render(nodes):
    return ' '.join(f'{k} {op} {{ {render(v)} }}' if isinstance(v, list) else f'{k} {op} {v}' for k, op, v in nodes)


def negate(nodes):
    return [('NOT', '=', [('AND', '=', nodes)])]


def routes(nodes, conditions=(), *, for_events=False):
    previous = []
    for key, _, val in nodes:
        if key in ('if', 'else_if', 'else'):
            if key == 'if':
                previous = []
            condition = fields(val).get('limit', [])
            exclusions = [n for prior in previous for n in negate(prior)]
            yield from routes([n for n in val if n[0] != 'limit'], list(conditions) + exclusions + condition, for_events=for_events)
            previous.append(condition)
        elif key == 'hidden_effect':
            yield from routes(val, conditions, for_events=for_events)
        elif for_events and key == 'country_event':
            yield val, list(conditions)
        elif not for_events and key.endswith('_scripted_effects'):
            yield key, list(conditions)


def localisations():
    return localisation((ROOT,))


def clean(text):
    return re.sub(r'§.', '', text).replace('\\n', ' ').strip()


def simplified(text):
    return CONVERTER.convert(text).replace('\u3000', '  ')


def rounded_probability(lower, upper, minimum, maximum):
    return max(0, min(upper - .5, maximum) - max(lower - .5, minimum)) / (maximum - minimum) * 100


def top_value(source, key):
    depth = 0
    top = []
    for match in re.finditer(r'"(?:[^"\\]|\\.)*"|#[^\n]*|[{}]|[^{}"#]+', source):
        token = match[0]
        if token == '{':
            depth += 1
        elif token == '}':
            depth -= 1
        elif depth == 0 and not token.startswith('#'):
            top.append(token)
    return value(' '.join(top), key)


def event_data():
    result = {}
    for path in sorted((ROOT / 'events').glob('YJ*.txt')):
        for event in re.split(r'(?m)^country_event\s*=\s*\{', path.read_text(encoding='utf-8-sig'))[1:]:
            row = {key: top_value(event, key) for key in ('title', 'desc')}
            # 條件式標題／描述（title = { text = X trigger = {...} }）：德國首抽固定藍德，取觸發條件不含 NOT 的那個（藍線版）
            for key in ('title', 'desc'):
                variants = [(m[1], m[2]) for m in re.finditer(r'(?m)^\t' + key + r'\s*=\s*\{\s*text\s*=\s*(\S+)\s*trigger\s*=\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}\s*\}', event)]
                if variants:
                    row[key] = next((text for text, trig in variants if 'NOT' not in trig), variants[0][0])
                    if key == 'title':
                        # 原版標題（觸發條件含 NOT 的那個），手冊上與藍線版並列
                        row['title_plain'] = next((text for text, trig in variants if 'NOT' in trig), None)
            row['options'] = [top_value(block(event[m.start():], 'option'), 'name')
                              for m in re.finditer(r'(?m)^[ \t]*option\s*=\s*\{', event)]
            row['source'] = expand_character_templates(event)
            row['file'] = path.relative_to(ROOT).as_posix()
            result[top_value(event, 'id')] = row
    return result


def highlight(source):
    paragraphs = []
    for line in source.splitlines():
        if not line.strip():
            paragraphs.append('')
            continue
        if len(line) < 42 and (line.rstrip().endswith(('：', ':')) or line.startswith('狗窩')):
            line = '§Y' + line + '§!'
        else:
            line = re.sub(r'禁止|嚴禁|不得|不可|務必|懲罰', lambda m: '§R' + m[0] + '§!', line)
            line = re.sub(r'[０-９0-9]+(?:[年月日號寬個百／/～.－-][０-９0-9]*)*', lambda m: '§Y' + m[0] + '§!', line)
        paragraphs.append(line)
    return '\\n'.join(paragraphs)


def build():
    decisions = fields(parse(ROOT / 'common/decisions/KoKi_decisions_control.txt'))['KoKi_YJ_decisions_categories']
    assert 'DGL_handbook_toggle' in fields(decisions), 'Keep the handbook toggle in KoKi_decisions_control.txt'
    loc = localisations()
    events = event_data()
    effects = fields(parse(ROOT / 'common/scripted_effects/YJ_scripted_effects.txt'))
    dispatch = list(routes(effects['KoKi_YJ_TAG_decisions_0_scripted_effects']))
    output_loc = {}
    output_loc['KoKi_YJ_pp.6.a'] = '$KoKi_YJ_pp.2.a$'
    output_loc['KoKi_YJ_pp.7.a'] = '$KoKi_YJ_pp.2.a$'
    scripted = []
    rows = []
    previews = {}
    details = []
    debug_events = {}
    descriptions = Descriptions()

    def put(key, text):
        output_loc[key] = simplified(text)
        return key

    def defined(name, choices):
        scripted.append('defined_text = {\n\tname = ' + name + '\n' + ''.join(
            '\ttext = { trigger = { ' + render(trigger) + ' } localization_key = ' + key + ' }\n'
            for trigger, key in choices) + '}\n')

    def label(key):
        return clean(loc.get(key, key))

    def preview(event):
        if event not in previews:
            previews[event] = f'hb_reward_{len(previews) + 1}'
        assert events[event]['options'] and all(events[event]['options']), event
        if event == 'KoKi_YJ.112':
            return loc['YJ_12_ideas_tt']
        body = descriptions.event(events[event])
        if event == 'KoKi_YJ_JAP_event.103':
            actions = fields(parse(ROOT / 'common/on_actions/YJ_JAP_on_actions.txt'))['on_actions']
            monthly = fields(fields(actions)['on_monthly_JAP'])['effect']
            for kind, _, reward in monthly:
                if kind.lower() != 'if':
                    continue
                rule = fields(reward)
                if ('has_idea', '=', 'YJ_JAP_3_ideas') not in rule['limit']:
                    continue
                claimed = ('NOT', '=', [('has_global_flag', '=', rule.get('set_global_flag'))])
                once = claimed in rule['limit']
                conditions = [node for node in rule['limit'] if node != claimed]
                lines = ['§H月初科研奖励' + ('（仅一次）' if once else '') + '§!', condition_text(conditions)]
                lines += descriptions.describe([node for node in reward if node[0] != 'random_list'])
                if 'random_list' in rule:
                    lines += ['§H额外获得以下一组舰种科技§!']
                    lines += descriptions.describe([('random_list', '=', rule['random_list'])])
                body += '\\n\\n' + '\\n'.join(lines)
        if event == 'KoKi_YJ.109':
            body += '\\n' + loc['YJ_9_ideas_tt']
        if event == 'KoKi_YJ_GER_event.105':
            body += '\\n\\n' + loc['YJ_GER_imperial_research_tt']
        if event == 'KoKi_YJ_GER_event.104':
            body += '\\n\\n' + loc['DGL_mondstadt_handbook_notes']
            body += '\\n\\n§H完成「欧洲联盟」后可启用的一体化决议§!'
            for area in ('political', 'economic', 'military'):
                body += '\\n' + loc[f'DGL_EU_{area}_integration_tt']
        for followup in FOLLOWUP_PREVIEWS.get(event, ()):
            assert followup in events and followup in events[event]['source'], (event, followup)
            body += '\\n\\n§Y后续事件：' + label(events[followup]['title']) + '§!\\n'
            body += descriptions.event(events[followup])
        return body

    def debug_marker(key, event):
        key = str(key)
        assert event in events, event
        assert key not in debug_events, key
        debug_events[key] = event
        put(f'DGL_HB_DEBUG_EVENT_{key}_TT',
            f'仅 -debug 模式可用。直接向本国调用 {event}，不经过随机抽奖或奖池排除条件。'
            '§R会实际改变游戏状态，事件中的即时效果和选项照常执行。§!\\n'
            '点击后保留手册当前页面；领取后可点击「更新条件状态」刷新条件。'
            + ('\\n请先领取当前资源抽奖奖励，避免覆盖。资源数量由原事件随机生成。'
               if key.startswith('resource_') else ''))
        return f'@debug_{key}@'

    def detail_link(title, body, trigger, debug=''):
        detail_id = len(details) + 1
        key = put(f'DGL_HB_DETAIL_{detail_id}', debug + '§Y' + title + '§!\\n\\n' + body)
        details.append(dict(id=detail_id, body=key, trigger=trigger))
        return f'@detail_{detail_id}'

    def condition_text(nodes, join=' 且 '):
        parts = []
        for key, op, val in nodes:
            if key in ('AND', 'OR'):
                parts.append('（' + condition_text(val, ' 或 ' if key == 'OR' else ' 且 ') + '）')
            elif key == 'NOT':
                parts.append('不符合' + '（' + condition_text(val, ' 或 ') + '）')
            elif key in ('has_idea', 'has_dynamic_modifier'):
                parts.append('已擁有「' + label(fields(val)['modifier'] if isinstance(val, list) else val) + '」')
            elif key == 'has_completed_focus':
                parts.append('已完成國策「' + descriptions.label(val) + '」')
            elif key == 'original_tag':
                continue
            elif key == 'is_ai':
                parts.append('由AI控制' if val == 'yes' else '由真人控制')
            elif key == 'always':
                parts.append('始終成立' if val == 'yes' else '永不成立')
            elif re.fullmatch('[A-Z]{3}', key):
                parts.append(f'[{key}.GetName]：' + condition_text(val))
            elif key == 'date':
                parts.append('日期' + {'>': '晚於', '<': '早於', '=': '為'}[op] + val)
            elif key == 'has_country_flag' and (award := re.fullmatch(r'DGL_LA_YJ_GER_([123])_held', val)):
                parts.append('已获得动态民族精神「' + label(f'YJ_GER_{award[1]}_ideas') + '」')
            elif key in ('has_country_flag', 'has_global_flag'):
                flag_labels = {'KoKi_YJ_TAG_decisions_YJ_1': '第一次國家抽獎完成', 'KoKi_YJ_TAG_decisions_YJ_2': '第二次國家抽獎完成', 'CHI_YJ_event_105_done': '已領取中國雙真人首獎', 'DGL_GER_first_draw_done': '德國第一抽已完成'}
                parts.append(('本國標記' if key == 'has_country_flag' else '全局標記') + '「' + flag_labels.get(val, val) + '」已設置')
            else:
                raise ValueError(f'Untranslated condition: {key} {op} {val}')
        return join.join(parts) or '無額外條件'

    put('DGL_HB_ELIGIBLE', '§G符合獎池條件§!')
    put('DGL_HB_BLOCKED', '§R目前不符合獎池條件§!')
    put('DGL_HB_CHOOSE_ONE', '§Y此事件有多個選項，以下效果為擇一領取：§!')

    def reward_entry(pool, weight, nodes, route_condition, *, player_choice=False):
        conditions = list(route_condition)
        disabled = []
        for key, _, val in nodes:
            if key == 'modifier':
                assert fields(val)['factor'] == '0', (pool, val)
                excluded = [n for n in val if n[0] != 'factor']
                disabled.append(excluded)
                conditions += negate(excluded)
        event = fields(nodes).get('country_event')
        if isinstance(event, list):
            event = fields(event)['id']
        generic = fields(nodes).get('YJ_TY_scripted_effects') == 'yes'
        title = label(events[event]['title']) if event else ('轉入通用抽獎' if generic else '空獎項（不發放獎勵）')
        title = re.sub(r'^奖品\s*[:：]\s*', '', title)
        if event and events[event].get('title_plain'):
            plain = re.sub(r'^奖品\s*[:：]\s*', '', label(events[event]['title_plain']))
            title = f'{plain}（蓝线：{title}）'
        desc = preview(event) if event else ''
        row_id = len(rows) + 1
        debug = debug_marker(row_id, event) if event else ''
        status = f'GetDGLHBReward{row_id}'
        defined(status, [(conditions, 'DGL_HB_ELIGIBLE'), ([('always', '=', 'yes')], 'DGL_HB_BLOCKED')])
        rows.append(dict(id=row_id, pool=pool, event=event, weight=weight, conditions=conditions, disabled=disabled, title=title))
        text = f'§Y{title}§!  [Root.{status}]\\n'
        if pool != 'YJ_TY_scripted_effects':
            tag = fields(route_condition)['original_tag']
            text += detail_link(title, desc or ('转入通用抽奖，效果请查看「通用抽奖」页。' if generic else '不发放奖励。'),
                                'check_variable = { DGL_handbook_page = 3 } original_tag = ' + tag,
                                debug=debug) + '\\n'
        elif desc:
            text += desc + '\\n'
        if pool == 'YJ_TY_scripted_effects' and event:
            text += debug
        text += '由玩家选择' if player_choice else f'当前概率：§Y[?DGL_handbook_chance_{row_id}|2]%§!'
        text += '\\n排除條件：' + ('；或 '.join(condition_text(c) for c in disabled) if disabled else '無')
        return text

    country_choices = []
    country_tags = sorted({fields(c)['original_tag'] for _, c in dispatch})
    for tag in country_tags:
        lines = ['§Y[Root.GetName]／國家抽獎完整概覽§!',
                 '概率按当前可用奖池计算；不符合条件的奖项为0%。']
        for pool, route_condition in dispatch:
            if fields(route_condition).get('original_tag') != tag:
                continue
            lines += ['', '§H獎池分流條件§!：' + condition_text(route_condition)]
            data = effects[pool]
            # 獎池分段：(標題, random_list, 額外條件)
            sections = None
            first_is_choice = False
            top = fields(data)
            if 'random_list' not in top and 'random_list' in fields(top.get('else', [])):
                first = fields(top['if'])
                first_limit = first.get('limit', [])
                inner = first
                if 'random_list' not in first and 'random_list' in fields(first.get('else', [])):
                    # 第一抽獎池外又包一層「測試用固定」的 if/else
                    forced = fields(first['if'])
                    if 'country_event' in forced:
                        lines += ['', '§H首抽固定（測試用）§!：目前第一抽固定觸發 ' + label(events[forced['country_event']]['title'])
                                  + '；拔掉後改為下面的「第一抽」獎池。']
                    elif 'DGL_GER_first_pick_effect' in forced:
                        # 例如德國：真人玩家的第一抽改為跳出事件自選（DGL_GER_first_pick_effect），random_list 只是獎池定義
                        lines += ['', '§H第一抽由玩家三選一§!　從首抽事件提供的獎品中選擇一項。']
                        first_is_choice = True
                    inner = fields(first['else'])
                if 'random_list' in inner:
                    # 第一抽和之後的抽獎各有自己的 random_list（例如德國）
                    if len(first_limit) == 1 and first_limit[0][0] == 'NOT' and len(first_limit[0][2]) == 1:
                        later_limit = list(first_limit[0][2])
                    else:
                        later_limit = negate(first_limit)
                    sections = [('§H第一抽§!', inner['random_list'], list(first_limit), first_is_choice),
                                ('§H之後的抽獎§!', fields(top['else'])['random_list'], later_limit, False)]
                else:
                    # 獎池外包一層「首抽固定」的 if/else 時，else 裡才是原本的 random_list
                    lines += ['', '§H首抽固定§!：觸發 ' + label(events[first['country_event']]['title']) + '，之後照常走以下獎池。']
                    data = top['else']
            if sections is None and 'random_list' in fields(data):
                sections = [(None, fields(data)['random_list'], [], False)]
            if sections:
                for heading, random_list, extra, player_choice in sections:
                    if heading:
                        lines += ['', heading]
                    pool_condition = route_condition + extra
                    for weight, _, nodes in random_list:
                        if weight == 'seed':
                            continue
                        if any(key == 'if' for key, _, _ in nodes):
                            modifiers = [node for node in nodes if node[0] == 'modifier']
                            for event, branch in routes(nodes, for_events=True):
                                reward = modifiers + [('country_event', '=', event)]
                                lines += ['', '觸發條件：' + condition_text(branch),
                                          reward_entry(pool, weight, reward, pool_condition + branch,
                                                       player_choice=player_choice)]
                        else:
                            lines += ['', reward_entry(pool, weight, nodes, pool_condition,
                                                       player_choice=player_choice)]
            else:
                assert pool == 'CHI_YJ_1_scripted_effects'
                for key, _, nodes in data:
                    extra = fields(nodes).get('limit', [('has_country_flag', '=', 'CHI_YJ_event_105_done')])
                    lines += ['', '觸發條件：' + condition_text(extra), reward_entry(pool, None, nodes, route_condition + extra)]
        if tag == 'HUN':
            lines += ['', '§R既有分流缺口§!：奧地利由AI控制且捷克由真人控制時，現有腳本未呼叫任何匈牙利國家獎池。本手冊僅如實標示，未修改抽獎。']
        key = put('DGL_HB_COUNTRY_' + tag, '\\n'.join(lines))
        country_choices.append(([('original_tag', '=', tag)], key))
    fallback = put('DGL_HB_COUNTRY_NONE', '§Y[Root.GetName]／國家抽獎§!\\n\\n目前的國家抽獎分派腳本沒有為本國設定獎池。模組簡介提及的製作中／特殊國家，不代表已接入國家抽獎。\\n\\n仍可查看通用、PP、將領與資源抽獎總覽。')
    defined('GetDGLHandbookCountry', country_choices + [([('always', '=', 'yes')], fallback)])

    generic_rewards = fields(effects['YJ_TY_scripted_effects'])['random_list']
    generic_lines = [f'§Y通用抽獎／全部{len(generic_rewards)}項§!',
                     '概率按当前可用奖池计算；已拥有及互斥项目不参与。']
    for weight, _, nodes in generic_rewards:
        generic_lines += ['', reward_entry('YJ_TY_scripted_effects', weight, nodes, [])]
    put('DGL_HB_GENERIC_BODY', '\\n'.join(generic_lines))

    pp_source = read('common/scripted_effects/YJ_PP_scripted_effects.txt')
    pp_ids = sorted(set(map(int, re.findall(r'DGL_pp_reward_id\s*=\s*(\d+)', block(pp_source, 'KoKi_YJ_decisions_pp')))))
    pp_rolls = dict((int(rid), int(roll)) for roll, rid in re.findall(
        r'check_variable = \{ YJ_rng = (\d+) \}.*?DGL_pp_reward_id = (\d+)',
        block(pp_source, 'KoKi_YJ_decisions_pp'), re.S))
    pp_random = re.search(r'set_variable_to_random = \{ var = YJ_rng min = (\d+) max = (\d+) \}', pp_source)
    pp_min, pp_max = map(int, pp_random.groups())
    pp_period = fields(fields(decisions)['KoKi_YJ_decisions_pp'])['days_mission_timeout']
    pp_lines = ['§YPP抽獎§!',
                f'啟動連續抽獎後，每{pp_period}天開獎一次。',
                '普通獎池每週隨機更新。',
                '下列百分比為普通獎池各獎項的基礎機率。已開出的獎品會保留到領取。',
                '「賭徒的代價」扣除2座民用工廠和2座軍用工廠。「工廠外流？」各扣5座；若還有其他玩家，其中一國會收到工廠。兩類工廠分開扣，先從控制地區扣除，不足的部分從地圖外扣。']
    for rid in pp_ids:
        event = events[f'KoKi_YJ_pp.{rid}']
        title = re.sub(r'^奖品\s*[:：]\s*', '', label(event['title']))
        color = 'R' if rid in (6, 7, 8, 20, 29) else 'Y'
        probability = rounded_probability(pp_rolls[rid], pp_rolls[rid] + 1, pp_min, pp_max)
        pp_lines += ['', debug_marker(f'pp_{rid}', f'KoKi_YJ_pp.{rid}') +
                     f'§{color}{title}§!　§Y{probability:.2f}%§!\\n' + preview(f'KoKi_YJ_pp.{rid}')]
    put('DGL_HB_PP_BODY', '\\n'.join(pp_lines))

    generals = inventory()
    lottery = fields(parse(ROOT / 'common/scripted_effects/DGL_jl_lottery_effects.txt'))
    start = fields(lottery['DGL_jl_lottery_start_effect'])['if']
    limit = fields(start)['limit']
    draw_cap, = [int(value) for key, _, body in limit if key == 'check_variable'
                 for variable, op, value in body if variable == 'KoKi_YJ_decisions_JL' and op == '<']
    counts = Counter(row['rarity'] for row in generals)
    jl_lines = [f'§Y將領抽獎／全部{len(generals)}位§!',
                f'每抽25指揮點數；每國上限{draw_cap}抽。同一國家抽中後從自己的獎池移除，不會重複抽到。',
                f'已抽：[?KoKi_YJ_decisions_JL|0]／{draw_cap}。§G绿色：已抽到§!；白色：未抽到。',
                '3星：初始非顧問且不能立即點滿指定三特質。4星：三軍部長／總司令，或可立即點滿指定三特質。5星：政治顧問／理論家。']
    slots = dict(political_advisor='政治顧問', theorist='理論家', army_chief='陸軍部長', navy_chief='海軍部長', air_chief='空軍部長', high_command='總司令')
    for rarity, heading in [('blue', '§B3星／藍光'), ('purple', '§O4星／紫光'), ('gold', '§Y5星／金光')]:
        jl_lines += ['', f'{heading}：{counts[rarity]}位§!']
        for row in generals:
            if row['rarity'] == rarity:
                roles = '、'.join(slots[s] for s in row['slots'] if s in slots) or '無初始顧問職位'
                acquired = re.findall(r'set_country_flag\s*=\s*(\w+)', block(events[row['event']]['source'], 'immediate'))
                obtained = [('OR', '=', [('has_country_flag', '=', flag) for flag in acquired] + [
                    ('AND', '=', [('has_country_flag', '=', 'YJ_pool_initialized'),
                                  ('NOT', '=', [('is_in_array', '=', [('YJ_event_pool', '=', str(row['id']))])])])])]
                name = label(row['name'])
                defined(f'GetDGLHBGeneral{row["id"]}', [(obtained, put(f'DGL_HB_JL_{row["id"]}_OWNED', '§G' + name + '（已抽到）§!')),
                    ([('always', '=', 'yes')], put(f'DGL_HB_JL_{row["id"]}_AVAILABLE', name))])
                jl_lines.append(f'• [Root.GetDGLHBGeneral{row["id"]}]｜{roles}' + ('｜可點滿三特質' if row['triple'] else ''))
                jl_lines += [detail_link(name, descriptions.event(events[row['event']]),
                                         'check_variable = { DGL_handbook_page = 5 } check_variable = { DGL_handbook_lottery_page = 1 }',
                                         debug=debug_marker(f'jl_{row["id"]}', row['event'])), '']
    put('DGL_HB_JL_BODY', '\\n'.join(jl_lines))

    resource_source = read('common/scripted_effects/DGL_resource_lottery_effects.txt')
    ranges = re.findall(r'YJ_rng1 < (\d+).*?DGL_resource_draw_id = (\d+)', block(resource_source, 'DGL_resource_lottery_enqueue_effect'))
    resource_random = re.search(r'set_variable_to_random\s*=\s*\{\s*var\s*=\s*YJ_rng1\s+min\s*=\s*(\d+)\s+max\s*=\s*(\d+)', read('common/on_actions/YJ_on_startup.txt'))
    resource_min, resource_max = map(int, resource_random.groups())
    amount = re.search(r'var = DGL_resource_draw_amount min = (\d+) max = (\d+)', resource_source)
    quantity = '～'.join(amount.groups())
    resource_lines = ['§Y資源抽獎§!',
                      '資源獎池每天隨機更新。下列百分比是每日隨機更新時抽中各獎項的機率。',
                      '領獎事件會先選定一個本國擁有並控制、且有鐵路連到首都的核心地區。沒有合適地區時，資源加在首都。']
    claims = re.split(r'limit = \{ ROOT = \{ check_variable = \{ DGL_resource_reward_id = (\d+) \} \} \}',
                      block(resource_source, 'DGL_resource_lottery_claim_effect'))
    resource_rewards = {}
    for index in range(1, len(claims), 2):
        rewards = re.findall(r'add_resource = \{ type = (\w+) amount = ([\w.]+) \}', claims[index + 1])
        assert rewards and all(amount == 'ROOT.DGL_resource_reward_amount' for _, amount in rewards), claims[index]
        resource_rewards[int(claims[index])] = [resource for resource, _ in rewards]
    lower = 1
    for upper, rid in ranges:
        upper, rid = int(upper), int(rid)
        title = re.sub(r'^奖品\s*[:：]\s*', '', label(events[f'KoKi_YJ_pp_resource.{rid}']['title']))
        probability = rounded_probability(lower, upper, resource_min, resource_max)
        resources = '、'.join(descriptions.label(resource) for resource in resource_rewards[rid])
        resource_lines += ['', debug_marker(f'resource_{rid}', f'KoKi_YJ_pp_resource.{rid}') +
                           f'§Y{title}§!　§Y{probability:.2f}%§!\\n' + f'{resources}产量' + ('各' if len(resource_rewards[rid]) > 1 else '') + f'增加{quantity}。']
        lower = upper
    put('DGL_HB_RESOURCE_BODY', '\\n'.join(resource_lines))

    put('DGL_HB_INFO_BODY', highlight(read('docs/info.txt')))
    put('DGL_HB_RULES_BODY', highlight(read('docs/rule.txt')))
    tag_files = (ROOT / 'common/country_tags').glob('*.txt')
    tag_source = '\n'.join(path.read_text(encoding='utf-8-sig') for path in tag_files)
    tags = sorted(set(re.findall(r'^\s*([A-Z0-9]{3})\s*=', tag_source, re.M)) - {'YBK'})
    guide_loc = {}
    for tag in tags:
        guide_loc[f'DGL_HB_GUIDE_{tag}'] = f'§Y[Root.GetName]／本国攻略§!\\n\\n§g内容待添加§!\\n\\n国家代码：{tag}\\n\\n此处预留开局发展、国策顺序、科研生产、军队编制与抽奖搭配建议。'
    guide_loc['DGL_HB_GUIDE_DEFAULT'] = '§Y[Root.GetName]／本国攻略§!\\n\\n§g内容待添加§!'
    defined('GetDGLHandbookGuide', [([('original_tag', '=', tag)], f'DGL_HB_GUIDE_{tag}') for tag in tags] + [([('always', '=', 'yes')], 'DGL_HB_GUIDE_DEFAULT')])

    titles = ['模組說明', '遊戲規則', '本國攻略', '本國國家抽獎', '通用抽獎', '抽獎總覽']
    for index, title in enumerate(titles):
        put(f'DGL_HB_TAB_{index}', title)
    for key, text in {'DGL_HB_TITLE': '狗窩抽獎局｜玩家手冊', 'DGL_HB_SUBTITLE': '[Root.GetName]',
                      'DGL_HB_CLOSE': '關閉玩家手冊', 'DGL_HB_REFRESH': '更新條件狀態',
                      'DGL_HB_VIEW_EFFECT': '查看效果', 'DGL_HB_BACK': '返回列表',
                      'DGL_HB_DEBUG_EVENT': '调试：触发事件',
                      'DGL_HB_REFRESH_TT': '重新檢查本國獎池條件；不抽獎、不消耗任何資源。',
                      'DGL_HB_PP': 'PP抽獎', 'DGL_HB_JL': '將領抽獎', 'DGL_HB_RESOURCE': '資源抽獎',
                      'DGL_handbook_toggle': '開啟／關閉玩家手冊', 'DGL_handbook_toggle_desc': '免費開關手冊。可查看規則、攻略與抽獎條件，不會進行抽獎或改變任何獎池。'}.items():
        put(key, text)

    gui = ['guiTypes = {', '\tcontainerWindowType = {', '\t\tname = "DGL_handbook_window"',
           '\t\tsize = { width = 960 height = 650 }', '\t\torientation = center', '\t\torigo = center',
           '\t\tmoveable = yes', '\t\tclick_to_front = yes',
           '\t\tbackground = { name = "background" quadTextureSprite = "GFX_tiled_window2_1b_border" }']

    def text_box(name, x, y, width, height, text, font='hoi_16mbs', scroll=False):
        gui.append(f'\t\tinstantTextBoxType = {{ name = "{name}" position = {{ x = {x} y = {y} }} font = "{font}" text = "{text}" maxWidth = {width} maxHeight = {height} format = left ' +
                   ('scrollbartype = "standardtext_slider"' if scroll else 'fixedsize = yes alwaystransparent = yes') + ' }')

    def button(name, x, y, text, tooltip=''):
        gui.append(f'\t\tbuttonType = {{ name = "{name}" position = {{ x = {x} y = {y} }} quadTextureSprite = "GFX_button_148x34" buttonText = "{text}" buttonFont = "hoi_16mbs" clicksound = click_default' + (f' pdx_tooltip = "{tooltip}"' if tooltip else '') + ' }')

    text_box('title', 24, 17, 860, 34, 'DGL_HB_TITLE', 'hoi_24header')
    text_box('subtitle', 24, 54, 880, 26, 'DGL_HB_SUBTITLE')
    gui.append('\t\tbuttonType = { name = "close" position = { x = 914 y = 17 } quadTextureSprite = "GFX_closebutton" clicksound = click_close pdx_tooltip = "DGL_HB_CLOSE" }')
    for i in range(6):
        button(f'tab_{i}', 22, 100 + i * 48, f'DGL_HB_TAB_{i}')
    button('refresh', 22, 452, 'DGL_HB_REFRESH', 'DGL_HB_REFRESH_TT')
    button('back', 22, 500, 'DGL_HB_BACK')
    panels = []
    panel_gui = []
    panel_actions = {}
    panel_debug_actions = {}

    def panel(name, body, trigger, overview=False, detail=False):
        if not detail:
            trigger += ' check_variable = { DGL_handbook_detail = 0 }'
        panels.append((name, trigger))
        panel_actions[name] = []
        panel_debug_actions[name] = []
        start = len(gui)
        y = 150 if overview else 103
        gui.append(f'\t\tcontainerWindowType = {{ name = "DGL_handbook_{name}_window" position = {{ x = 194 y = {y} }} size = {{ width = 732 height = {589 - y} }} clipping = yes')
        gui.append('\t\tbackground = { name = "paper" quadTextureSprite = "GFX_tiled_window_thin_border2" }')
        gui.append(f'\t\tcontainerWindowType = {{ name = "{name}_viewport" position = {{ x = 0 y = 0 }} size = {{ width = 732 height = {589 - y} }} verticalScrollbar = "right_vertical_slider" scroll_wheel_factor = 40 smooth_scrolling = yes')
        gui.append('\t\tbackground = { name = "scroll_input_background" quadTextureSprite = "GFX_tiled_window_thin_border2" }')
        grid_index = len(gui)
        gui.append('')
        gui.extend(['\t\t}', '\t\t}'])
        content_index = len(gui)
        gui.append('')
        cursor = 12
        lines = output_loc[body].split('\\n') if body in output_loc else [body]
        for i, line in enumerate(lines):
            if not line.strip():
                cursor += 10
                continue
            action = re.fullmatch(r'@detail_(\d+)', line)
            if action:
                detail_id = int(action[1])
                button(f'view_effect_{detail_id}', 12, cursor, 'DGL_HB_VIEW_EFFECT')
                panel_actions[name].append(detail_id)
                cursor += 42
                continue
            debug_action = re.match(r'@debug_(\w+)@', line)
            width = 684
            if debug_action:
                reward_id = debug_action[1]
                button(f'debug_event_{reward_id}', 536, cursor, 'DGL_HB_DEBUG_EVENT',
                       f'DGL_HB_DEBUG_EVENT_{reward_id}_TT')
                panel_debug_actions[name].append(reward_id)
                line = line[debug_action.end():]
                width = 500
            key = put(f'DGL_HB_LINE_{name}_{i}', line)
            measured = re.sub(r'\[[^\]]+\]', '国家名称或当前状态文字', clean(line))
            units = sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in measured)
            # 百分號等西文字元比半形空格寬，行末也要留出一個全形字的換行空間。
            units_per_line = (width - 20) // 11
            height = 24 * max(1, math.ceil(units / units_per_line)) + 8
            if debug_action:
                height = max(42, height)
            if body.startswith('[Root.GetDGLHandbookGuide]'):
                height = 420
            text_box(f'{name}_line_{i}', 12, cursor, width, height, key, 'hoi_20b')
            cursor += height
        height = cursor + 12
        gui[grid_index] = f'\t\tgridBoxType = {{ name = "{name}_list" position = {{ x = 0 y = 0 }} size = {{ width = 700 height = 100%% }} slotsize = {{ width = 700 height = {height} }} max_slots_horizontal = 1 add_horizontal = no }}'
        gui[content_index] = f'\t\tcontainerWindowType = {{ name = "DGL_handbook_{name}_content" position = {{ x = 0 y = 0 }} size = {{ width = 700 height = {height} }}'
        gui.append('\t\t}')
        panel_gui.extend(gui[start:])
        del gui[start:]

    page_trigger = lambda page: f'check_variable = {{ DGL_handbook_page = {page} }}'
    panel('body_0', 'DGL_HB_INFO_BODY', page_trigger(0))
    panel('body_1', 'DGL_HB_RULES_BODY', page_trigger(1))
    panel('body_2', '[Root.GetDGLHandbookGuide]', page_trigger(2))
    for tag in country_tags:
        panel('body_3_' + tag, 'DGL_HB_COUNTRY_' + tag, page_trigger(3) + ' original_tag = ' + tag)
    panel('body_3_default', 'DGL_HB_COUNTRY_NONE', page_trigger(3) + ' NOT = { OR = { ' + ' '.join('original_tag = ' + tag for tag in country_tags) + ' } }')
    panel('body_4', 'DGL_HB_GENERIC_BODY', page_trigger(4))
    for i, (title, body) in enumerate([('DGL_HB_PP', 'DGL_HB_PP_BODY'), ('DGL_HB_JL', 'DGL_HB_JL_BODY'), ('DGL_HB_RESOURCE', 'DGL_HB_RESOURCE_BODY')]):
        button(f'lottery_{i}', 194 + i * 164, 98, title)
        panel(f'lottery_body_{i}', body, page_trigger(5) + f' check_variable = {{ DGL_handbook_lottery_page = {i} }}', overview=True)
    for row in details:
        panel(f'detail_{row["id"]}', row['body'], row['trigger'] + f' check_variable = {{ DGL_handbook_detail = {row["id"]} }}',
              overview='DGL_handbook_lottery_page' in row['trigger'], detail=True)
    gui += ['\t}'] + panel_gui + ['}']
    logic = ['scripted_gui = {', '\tDGL_handbook = {', '\t\tcontext_type = player_context', '\t\twindow_name = "DGL_handbook_window"',
             '\t\tdirty = DGL_handbook_revision', '\t\tai_enabled = { always = no }',
             '\t\tvisible = { is_ai = no NOT = { has_country_flag = DGL_handbook_closed } }', '\t\teffects = {',
             '\t\t\tclose_click = { set_country_flag = DGL_handbook_closed set_variable = { DGL_handbook_detail = 0 } add_to_variable = { DGL_handbook_revision = 1 } }',
             '\t\t\tback_click = { set_variable = { DGL_handbook_detail = 0 } add_to_variable = { DGL_handbook_revision = 1 } }',
             '\t\t\trefresh_click = { DGL_handbook_refresh_effect = yes }']
    for i in range(6):
        logic.append(f'\t\t\ttab_{i}_click = {{ set_variable = {{ DGL_handbook_page = {i} }} set_variable = {{ DGL_handbook_detail = 0 }} DGL_handbook_refresh_effect = yes }}')
    for i in range(3):
        logic.append(f'\t\t\tlottery_{i}_click = {{ set_variable = {{ DGL_handbook_lottery_page = {i} }} set_variable = {{ DGL_handbook_detail = 0 }} DGL_handbook_refresh_effect = yes }}')
    logic += ['\t\t}', '\t\ttriggers = {']
    logic.append('\t\t\tback_visible = { check_variable = { DGL_handbook_detail > 0 } }')
    for i in range(6):
        logic.append(f'\t\t\ttab_{i}_click_enabled = {{ NOT = {{ check_variable = {{ DGL_handbook_page = {i} }} }} }}')
    for i in range(3):
        logic += [f'\t\t\tlottery_{i}_visible = {{ check_variable = {{ DGL_handbook_page = 5 }} }}',
                  f'\t\t\tlottery_{i}_click_enabled = {{ NOT = {{ check_variable = {{ DGL_handbook_lottery_page = {i} }} }} }}']
    logic += ['\t\t}', '\t}']
    resource_guard = ' '.join('NOT = { has_country_flag = ' + flag + ' }' for flag in
                              ('DGL_resource_lottery_pending', 'DGL_resource_lottery_claim_pending', 'YJ_resource_get_flag'))
    for name, trigger in panels:
        logic += [f'\tDGL_handbook_{name} = {{', '\t\tcontext_type = player_context',
                  '\t\tparent_scripted_gui = DGL_handbook', f'\t\twindow_name = "DGL_handbook_{name}_window"',
                  '\t\tdirty = DGL_handbook_revision', '\t\tai_enabled = { always = no }',
                  '\t\tvisible = { is_ai = no NOT = { has_country_flag = DGL_handbook_closed } ' + trigger + ' }',
                  f'\t\tdynamic_lists = {{ {name}_list = {{ array = DGL_handbook_content change_scope = no entry_container = "DGL_handbook_{name}_content" }} }}']
        debug_guard = 'is_debug = yes is_ai = no NOT = { has_country_flag = DGL_handbook_closed } ' + trigger
        if panel_actions[name] or panel_debug_actions[name]:
            logic.append('\t\teffects = {')
            for detail_id in panel_actions[name]:
                logic.append(f'\t\t\tview_effect_{detail_id}_click = {{ set_variable = {{ DGL_handbook_detail = {detail_id} }} add_to_variable = {{ DGL_handbook_revision = 1 }} }}')
            for reward_id in panel_debug_actions[name]:
                guard = debug_guard + (' ' + resource_guard if reward_id.startswith('resource_') else '')
                prepare = 'set_country_flag = YJ_resource_get_flag ' if reward_id.startswith('resource_') else ''
                logic.append(f'\t\t\tdebug_event_{reward_id}_click = {{ if = {{ limit = {{ {guard} }} '
                             'add_to_variable = { DGL_handbook_revision = 1 } '
                             f'{prepare}country_event = {{ id = {debug_events[reward_id]} }} }} }}')
            logic.append('\t\t}')
        if panel_debug_actions[name]:
            logic.append('\t\ttriggers = {')
            for reward_id in panel_debug_actions[name]:
                for suffix in ('visible', 'click_enabled'):
                    guard = debug_guard + (' ' + resource_guard if suffix == 'click_enabled' and reward_id.startswith('resource_') else '')
                    logic.append(f'\t\t\tdebug_event_{reward_id}_{suffix} = {{ {guard} }}')
            logic.append('\t\t}')
        logic.append('\t}')
    logic += ['}']

    refresh = ['DGL_handbook_refresh_effect = {', '\tclear_array = DGL_handbook_content', '\tadd_to_array = { DGL_handbook_content = 1 }']
    for pool in dict.fromkeys(row['pool'] for row in rows):
        pool_rows = [row for row in rows if row['pool'] == pool]
        total = 'DGL_handbook_total'
        refresh.append(f'\tset_variable = {{ {total} = 0 }}')
        for row in pool_rows:
            chance = 'DGL_handbook_chance_' + str(row['id'])
            weight = row['weight'] or '1'
            refresh += [f'\tset_variable = {{ {chance} = 0 }}',
                        f'\tif = {{ limit = {{ {render(row["conditions"])} }} set_variable = {{ {chance} = {weight} }} add_to_variable = {{ {total} = {weight} }} }}']
        refresh.append(f'\tif = {{ limit = {{ check_variable = {{ {total} > 0 }} }}')
        for row in pool_rows:
            chance = 'DGL_handbook_chance_' + str(row['id'])
            refresh += [f'\t\tmultiply_variable = {{ {chance} = 100 }}', f'\t\tdivide_variable = {{ {chance} = {total} }}']
        refresh.append('\t}')
    refresh += ['\tclear_variable = DGL_handbook_total', '\tadd_to_variable = { DGL_handbook_revision = 1 }', '}']

    def yaml(data):
        data = {key: re.sub(r'@detail_\d+', '查看效果', text) for key, text in data.items()}
        data = {key: re.sub(r'@debug_\w+@', '', text) for key, text in data.items()}
        return '\ufeffl_simp_chinese:\n' + ''.join(f' {key}:0 "{text.replace(chr(34), chr(92) + chr(34))}"\n' for key, text in data.items())

    guide_path = ROOT / 'localisation/simp_chinese/DGL_handbook_guides_l_simp_chinese.yml'
    guide_source = simplified(guide_path.read_text(encoding='utf-8')) if guide_path.exists() else yaml(guide_loc)
    files = {
        'interface/DGL_handbook.gui': '\n'.join(gui) + '\n',
        'common/scripted_guis/DGL_handbook.txt': '\n'.join(logic) + '\n',
        'common/scripted_localisation/DGL_handbook.txt': '\n'.join(scripted),
        'common/scripted_effects/DGL_handbook.txt': '\n'.join(refresh) + '\n',
        'localisation/simp_chinese/DGL_handbook_l_simp_chinese.yml': yaml(output_loc),
        'localisation/simp_chinese/DGL_handbook_guides_l_simp_chinese.yml': guide_source,
    }
    if descriptions.unknown:
        raise ValueError('Untranslated handbook effects: ' + str(descriptions.unknown))
    return files, dict(rows=rows, country_tags=country_tags, guide_tags=tags, pp_ids=pp_ids, generals=generals, resource_ranges=ranges, previews=previews, panels=panels, details=details, missing_traits=sorted(descriptions.missing_traits))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--patch', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--write', action='store_true', help='Regenerate the handbook after editing rewards or buffs')
    parser.add_argument('--file', help='Only emit the patch for this path')
    args = parser.parse_args()
    if sum((args.patch, args.check, args.write)) > 1:
        parser.error('Choose only one of --patch, --check or --write')
    files, data = build()
    if args.patch:
        print('*** Begin Patch')
        for name, content in files.items():
            if args.file and name != args.file:
                continue
            path = ROOT / name
            if path.exists():
                original = path.read_text(encoding='utf-8')
                if original == content:
                    continue
                print('*** Update File: ' + name + '\n@@')
                print('\n'.join('-' + line for line in original.splitlines()))
            else:
                print('*** Add File: ' + name)
            print('\n'.join('+' + line for line in content.splitlines()))
        print('*** End Patch')
    elif args.write:
        changed = 0
        for name, content in files.items():
            path = ROOT / name
            if path.exists() and path.read_text(encoding='utf-8') == content:
                continue
            path.write_text(content, encoding='utf-8', newline='\n')
            changed += 1
        print(f'Handbook updated: {changed} generated files. Restart HOI4 to reload the GUI and localisation.')
        if data['missing_traits']:
            print('Existing undefined traits (shown as unavailable): ' + ', '.join(data['missing_traits']))
    elif args.check:
        for name, content in files.items():
            assert (ROOT / name).read_text(encoding='utf-8') == content, name
        print('Generated handbook files match source data.')
    else:
        print(json.dumps({key: len(val) for key, val in data.items()}, ensure_ascii=False))


if __name__ == '__main__':
    main()
