"""Read-only, source-derived descriptions for the DGL lottery catalogue."""
from collections import Counter
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
GAME = Path('F:/Program Files (x86)/Steam/steamapps/common/Hearts of Iron IV')


def script(source):
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|#[^\n]*|[{}]|[<>=!]+|[^\s{}<>=!"#]+', source)
    tokens = [t for t in tokens if not t.startswith('#')]
    index = 0

    def group():
        nonlocal index
        result = []
        while index < len(tokens):
            key = tokens[index]
            index += 1
            if key == '}':
                return result
            if index < len(tokens) and tokens[index] in ('=', '<', '>', '<=', '>=', '!=', '=='):
                op, val = tokens[index:index + 2]
                index += 2
                result.append((key, op, group() if val == '{' else val.strip('"')))
            else:
                result.append((key.strip('"'), '', None))
        return result
    return group()


def field(nodes, key, default=None):
    return next((v for k, _, v in nodes if k == key), default)


def read(path):
    return path.read_text(encoding='utf-8-sig')


def definitions(folder, wrappers=()):
    result = {}
    for base in (GAME, ROOT):
        for path in sorted((base / 'common' / folder).glob('*.txt')):
            nodes = script(read(path))
            for wrapper in wrappers:
                nodes = field(nodes, wrapper, [])
            result.update((k, v) for k, _, v in nodes if isinstance(v, list))
    return result


def localisation(bases=(GAME, ROOT)):
    result = {}
    for base in bases:
        folder = base / 'localisation/simp_chinese'
        paths = sorted(folder.rglob('*.yml'), key=lambda p: ('replace' in p.relative_to(folder).parts[:-1], p))
        for path in paths:
            if path.name.startswith('DGL_handbook'):
                continue
            for key, text in re.findall(r'^\s*([^\s:#]+):\d*\s*"(.*)"\s*(?:#.*)?$', read(path), re.M):
                result[key] = text
    return result


class Descriptions:
    def __init__(self):
        self.loc = localisation()
        self.ideas = definitions('ideas', ('ideas', 'country'))
        self.hidden_ideas = definitions('ideas', ('ideas', 'hidden_ideas'))
        self.economy_laws = definitions('ideas', ('ideas', 'economy'))
        self.dynamic = definitions('dynamic_modifiers')
        self.effects = definitions('scripted_effects')
        self.traits = definitions('country_leader', ('leader_traits',))
        self.characters = definitions('characters', ('characters',))
        self.abilities = definitions('abilities', ('ability',))
        self.unit_traits = definitions('unit_leader', ('leader_traits',))
        self.unknown = Counter()
        self.missing_traits = set()
        self.buff_metadata = {'type', 'ai_will_do', 'gain_xp', 'gui_row', 'cost', 'trait_type', 'allowed',
                              'new_commander_weight', 'custom_gain_xp_trigger_tooltip', 'slot',
                              'specialist_advisor_trait', 'expert_advisor_trait', 'genius_advisor_trait',
                              'allowed_civil_war', 'picture', 'removal_cost', 'random', 'sprite',
                              'unit_trigger', 'gui_column', 'any_parent', 'leader_default_proximity_offset',
                              'enable', 'icon', 'mutually_exclusive', 'prerequisites', 'gain_xp_on_spotting',
                              'custom_effect_tooltip', 'custom_modifier_tooltip'}
        self.dynamic_variables = {v: k for nodes in self.dynamic.values() for k, _, v in nodes
                                  if k not in self.buff_metadata and isinstance(v, str) and v not in ('yes', 'no') and re.fullmatch(r'[A-Za-z_]\w*', v)}

    def label(self, key):
        fallback = {'bread': '面包', 'coal': '煤炭'}.get(key, self.loc.get('PRODUCTION_MATERIALS_' + key.upper(), key))
        if re.fullmatch('[A-Z]{3}', key) and key not in self.loc:
            fallback = '[' + key + '.GetName]'
        text = self.loc.get(key, fallback)
        for _ in range(8):
            changed = re.sub(r'\$([^$|]+)(?:\|[^$]+)?\$', lambda m: self.loc.get(m[1], m[1]), text)
            if changed == text:
                break
            text = changed
        return re.sub('§.', '', text).replace('\\n', ' ').replace('\\"', '"').strip().rstrip(':：')

    def number(self, raw, percent=False, signed=True):
        if raw in ('yes', 'no'):
            return '是' if raw == 'yes' else '否'
        try:
            val = float(raw) * (100 if percent else 1)
            return ('+' if signed and val > 0 else '') + f'{val:.6f}'.rstrip('0').rstrip('.') + ('%' if percent else '')
        except (ValueError, TypeError):
            return '[?' + str(raw) + ('|%2' if percent else '|2') + ']（当前值）'

    def modifier(self, key, val, variables, percent=None):
        if key == 'custom_modifier_tooltip':
            return []
        flat = {'political_power_gain', 'command_power_gain', 'max_command_power', 'operative_slot',
                'offmap_buildings', 'weekly_manpower', 'supply_node_range',
                'army_org', 'navy_org', 'naval_invasion_plan_cap', 'max_dig_in',
                'experience_gain_army', 'experience_gain_navy', 'experience_gain_air',
                'research_slots', 'max_army_group_size', 'max_commander_army_size', 'naval_invasion_prep_days',
                'attack_skill', 'defense_skill', 'planning_skill', 'logistics_skill', 'fascism_acceptance', 'democratic_acceptance',
                'nuclear_production', 'extra_marine_supply_grace', 'supply_grace',
                'special_forces_cap_flat', 'special_forces_min', 'num_tech_sharing_groups',
                'local_building_slots', 'local_factories', 'local_supplies',
                'army_leader_start_level', 'army_leader_start_attack_level', 'army_leader_start_defense_level',
                'army_leader_start_planning_level', 'army_leader_start_logistics_level',
                'navy_leader_start_level', 'navy_leader_start_attack_level', 'navy_leader_start_defense_level',
                'navy_leader_start_maneuvering_level', 'navy_leader_start_coordination_level'}
        if percent is None:
            percent = key not in flat and not key.endswith('_drift')
        aliases = {'conscription': '适役人口', 'industrial_capacity_factory': '工厂产出', 'industrial_capacity_dockyard': '船坞产出',
                   'army_attack_factor': '陆军攻击', 'army_defence_factor': '陆军防御', 'army_strength_factor': '陆军生命值',
                   'army_core_attack_factor': '核心领土陆军攻击', 'army_core_defence_factor': '核心领土陆军防御',
                   'army_non_core_attack_factor': '非核心领土陆军攻击', 'army_non_core_defence_factor': '非核心领土陆军防御',
                   'attack_bonus_against': '攻击加成', 'defense_bonus_against': '防御加成', 'breakthrough_bonus_against': '突破加成',
                   'breakthrough_factor': '突破', 'min_export': '出口资源比例', 'monthly_population': '每月人口增长',
                   'trade_cost_for_target_factor': '目标国贸易成本', 'sortie_efficiency': '舰载机出击效率',
                   'air_ace_bonuses_factor': '王牌飞行员加成', 'air_ground_attack': '对地攻击', 'air_maximum_speed_factor': '飞机最大速度',
                   'ap_attack': '穿甲能力', 'army_attack_against_major_factor': '对主要国家攻击', 'army_defence_against_major_factor': '对主要国家防御',
                   'compliance_gain': '每日顺从度增长', 'critical_receive_chance': '受到致命一击概率',
                   'dont_lose_dig_in_on_attack': '进攻时保留堑壕', 'experience_gain_army_factor': '陆军经验获取',
                   'experience_gain_army_unit': '陆军单位经验获取', 'experience_gain_factor': '经验获取', 'experience_gain_navy_factor': '海军经验获取',
                   'invasion_preparation': '登陆准备时间', 'max_army_group_size': '集团军上限', 'max_commander_army_size': '将领指挥上限',
                   'military_industrial_organization_funds_gain': '军工机构资金获取', 'naval_invasion_prep_days': '登陆准备天数',
                   'naval_invasion_prep_speed': '登陆准备速度', 'naval_range': '海军航程', 'navy_carrier_air_attack_factor': '舰载机攻击',
                   'extra_marine_supply_grace': self.label('MODIFIER_MARINE_EXTRA_SUPPLY_GRACE'),
                   'navy_carrier_air_targetting_factor': self.label('MODIFIER_NAVAL_CARRIER_AIR_TARGETTING_FACTOR'),
                   'non_core_manpower': '非核心人力',
                   'party_popularity_stability_factor': '执政党支持度带来的稳定度', 'promote_cost_factor': '晋升花费',
                   'request_lease_tension': '请求租借所需紧张度', 'ships_at_battle_start': '战斗开始时参战舰船',
                   'shore_bombardment_bonus': '岸炮支援加成', 'skill_bonus_factor': '将领技能加成',
                   'attack_skill': '攻击技能', 'defense_skill': '防御技能', 'planning_skill': '计划技能', 'logistics_skill': '后勤技能',
                   'attack_skill_factor': '升级时攻击技能增长概率', 'defense_skill_factor': '升级时防御技能增长概率',
                   'planning_skill_factor': '升级时计划技能增长概率', 'logistics_skill_factor': '升级时后勤技能增长概率',
                   'attack': '攻击', 'defence': '防御', 'defense': '防御', 'movement': '移动速度',
                   'operation_risk': '行动风险',
                   'specialization_air_speed_factor': '航空专项研究速度', 'specialization_land_speed_factor': '陆战专项研究速度',
                   'specialization_naval_speed_factor': '海军专项研究速度', 'unit_cavalry_design_cost_factor': '骑兵编制设计花费',
                   'armor_value': '装甲厚度'}
        if key.startswith('production_speed_') and key.endswith('_factor') and key != 'production_speed_buildings_factor':
            aliases[key] = self.label(key[len('production_speed_'):-len('_factor')]) + '建造速度'
        if key.startswith('local_resources_') and key.endswith('_factor') and key != 'local_resources_factor':
            aliases[key] = self.label(key[len('local_resources_'):-len('_factor')]) + '产量'
        label_key = next((k for k in ('MODIFIER_' + key.upper(), 'STAT_COMMON_' + key.upper(), 'STAT_ARMY_' + key.upper(), 'STAT_NAVY_' + key.upper(), 'STAT_AIR_' + key.upper(), key) if k in self.loc), key)
        resolved = variables.get(val, val)
        if val not in variables and isinstance(val, str) and val in self.dynamic_variables and variables.get('_scope'):
            resolved = variables['_scope'] + '.' + val
        unit = '小时' if key == 'extra_marine_supply_grace' else ''
        return [aliases.get(key, self.label(label_key)) + '：§Y' + self.number(resolved, percent) + unit + '§!']

    def buffs(self, nodes, variables):
        lines = []
        for key, _, val in nodes:
            if key in self.buff_metadata:
                continue
            if key in ('modifier', 'country_modifier', 'trait_modifier', 'hidden_modifier', 'non_shared_modifier', 'corps_commander_modifier', 'field_marshal_modifier'):
                lines += self.buffs(val, variables)
            elif key in ('on_add', 'on_remove'):
                lines += [('获得时：' if key == 'on_add' else '失去时：') + s for s in self.describe(val, variables)]
            elif key == 'targeted_modifier':
                lines += ['对' + self.label(field(val, 'tag')) + '：' + text for text in self.buffs([n for n in val if n[0] != 'tag'], variables)]
            elif key == 'equipment_bonus':
                for category, _, bonuses in val:
                    for stat, _, amount in bonuses:
                        if stat != 'instant':
                            lines += [self.label(category) + '／' + s for s in self.modifier(stat, amount, variables, True)]
            elif key == 'research_bonus':
                lines += [self.label(k) + '科研速度：§Y' + self.number(v, True) + '§!' for k, _, v in val]
            elif key == 'trait_xp_factor':
                lines += ['特质经验／' + self.label(k) + '：' + self.number(v, True) for k, _, v in val]
            elif key == 'enable_ability':
                ability = self.abilities.get(val, [])
                lines.append('解锁将领技能：' + self.label(field(ability, 'name', val)))
            elif key == 'unit_type':
                lines.append('适用兵种：' + '、'.join(self.label(k) for k, _, _ in val))
            else:
                if isinstance(val, list):
                    lines += [self.label(key) + '／' + s for s in self.buffs(val, variables)]
                else:
                    lines += self.modifier(key, val, variables)
        return lines

    def idea(self, name, variables, dynamic=False):
        source = (self.dynamic if dynamic else self.ideas).get(name)
        if source is None and name in self.economy_laws:
            permanent = field(self.economy_laws[name], 'removal_cost') == '-1'
            return ['改用经济法案：' + self.label(name) + ('（不可更改）' if permanent else '')]
        if source is None:
            self.unknown['idea:' + name] += 1
            return ['民族精神：' + self.label(name)]
        return ['民族精神：§H' + self.label(name) + '§!'] + ['  ' + s for s in self.buffs(source, variables)]

    def trait(self, name, variables, unit=False):
        source = (self.unit_traits if unit else self.traits).get(name)
        if source is None:
            self.missing_traits.add(name)
            return ['特质：' + self.label(name) + '（源文件未定义，无法读取加成）']
        lines = self.buffs(source, variables)
        tooltip = field(source, 'custom_modifier_tooltip')
        if tooltip == name + '_mechanics_tt':
            lines.extend(self.loc[tooltip].split('\\n'))
        return ['特质：' + self.label(name)] + ['  ' + s for s in lines]

    def character(self, nodes, variables, unit=False):
        stats = {'skill': '等级', 'attack_skill': '攻击', 'defense_skill': '防御',
                 'planning_skill': '计划', 'logistics_skill': '后勤', 'maneuvering_skill': '机动', 'coordination_skill': '协调'}
        commander = nodes if unit else field(nodes, 'corps_commander') or field(nodes, 'navy_leader')
        lines = []
        if commander is not None:
            lines.append('获得将领：' + self.label(field(nodes, 'name', '将领')))
            lines.append('／'.join(label + str(field(commander, key)) for key, label in stats.items() if field(commander, key) is not None))
            for trait, _, _ in field(commander, 'traits', []):
                lines += self.trait(trait, variables, True)
        for key, _, val in nodes:
            if key in ('advisor', 'country_leader'):
                lines.append(('解锁顾问：' + self.label(field(val, 'slot', 'political_advisor'))) if key == 'advisor' else '国家领导人特质：')
                if field(val, 'cost'):
                    lines.append('任命花费：' + field(val, 'cost') + '政治点数')
                for trait, _, _ in field(val, 'traits', []):
                    lines += self.trait(trait, variables)
        return lines

    def condition(self, nodes):
        parts = []
        for key, op, val in nodes:
            if key in ('OR', 'AND', 'NOT'):
                inner = self.condition(val)
                parts.append(('不满足' if key == 'NOT' else '') + '（' + (inner.replace(' 且 ', ' 或 ') if key == 'OR' else inner) + '）')
            elif re.fullmatch('[A-Z]{3}', key):
                parts.append(self.label(key) + '：' + self.condition(val))
            elif key in ('has_idea', 'has_dynamic_modifier'):
                parts.append('拥有' + self.label(field(val, 'modifier') if isinstance(val, list) else val))
            elif key == 'is_ai':
                parts.append('AI控制' if val == 'yes' else '真人控制')
            elif key == 'is_subject':
                parts.append('是附属国' if val == 'yes' else '不是附属国')
            elif key == 'is_core_of':
                parts.append('属于' + self.label(val) + '核心')
            elif key == 'is_in_faction_with':
                parts.append('与' + self.label(val) + '同阵营')
            elif key == 'is_in_tech_sharing_group':
                parts.append('已加入科研共享组织「' + self.label(val + '_name' if val + '_name' in self.loc else val) + '」')
            elif key in ('has_trait', 'has_character'):
                parts.append(('拥有特质' if key == 'has_trait' else '拥有角色') + self.label(val))
            elif key == 'has_country_flag' and val == 'YJ_pp_29_target@ROOT':
                parts.append('属于本次奖励指定的目标')
            elif key == 'has_country_flag' and val in self.loc:
                parts.append(self.label(val))
            elif key == 'any_controlled_state':
                parts.append('任一控制地区：' + self.condition(val))
            elif key in ('tag', 'original_tag'):
                parts.append('国家为' + self.label(val))
            elif key == 'exists':
                parts.append('国家存在' if val in ('yes', 'no') else self.label(val) + '存在')
            elif key == 'has_completed_focus':
                parts.append('已完成国策「' + self.label(val) + '」')
            elif key == 'has_active_mission':
                parts.append('任务进行中：' + self.label(val))
            elif key == 'has_dlc':
                parts.append('已启用 ' + val)
            elif key == 'is_on_continent':
                parts.append('位于' + self.label(val))
            elif key == 'is_fully_controlled_by' and val == 'ROOT':
                parts.append('由本国完全控制')
            elif key == 'has_tech':
                parts.append('已研究' + self.label(val))
            elif key == 'date':
                parts.append('日期' + op + val)
            else:
                parts.append(self.label(key) + ({'>': '大于', '<': '小于', '=': '为'}.get(op, op) if not isinstance(val, list) else '：') + (self.condition(val) if isinstance(val, list) else self.label(val)))
        return ' 且 '.join(parts)

    def event(self, event):
        nodes = script(event['source'])
        options = [v for k, _, v in nodes if k == 'option']
        immediate = field(nodes, 'immediate')
        if immediate and len(options) == 1 and 'effect_tooltip' in event['source'] and self.only_tooltips(options[0]):
            return '\\n'.join(['事件出现时立即获得：', *self.describe(immediate)])
        lines = []
        for option in options:
            if len(options) > 1:
                lines.append('§H选项：' + self.label(field(option, 'name')) + '（择一）§!')
            lines += self.describe(option)
        return '\\n'.join(lines) or '无直接奖励。'

    def only_tooltips(self, nodes):
        for key, _, value in nodes:
            if key in ('if', 'else_if', 'else'):
                if not self.only_tooltips(value):
                    return False
            elif key not in ('name', 'ai_chance', 'trigger', 'limit', 'effect_tooltip', 'custom_effect_tooltip'):
                return False
        return True

    def describe(self, nodes, variables=None, depth=0):
        variables = dict(variables or {})
        for key, _, val in nodes:
            if key == 'set_variable':
                for name, _, amount in val:
                    variables[name] = amount
        lines = []
        skip = {'name', 'ai_chance', 'trigger', 'limit', 'set_country_flag', 'clr_country_flag',
                'set_global_flag', 'clr_global_flag',
                'clr_variable', 'clear_variable', 'log', 'mark_focus_tree_layout_dirty', 'custom_effect_tooltip'}
        simple = {'add_stability': ('稳定度', True), 'add_war_support': ('战争支持度', True),
                  'add_manpower': ('人力', False), 'add_political_power': ('政治点数', False),
                  'add_command_power': ('指挥点数', False), 'add_research_slot': ('科研槽', False),
                  'army_experience': ('陆军经验', False), 'navy_experience': ('海军经验', False),
                  'air_experience': ('空军经验', False), 'add_nuclear_bombs': ('核弹', False),
                  'add_extra_state_shared_building_slots': ('额外建筑槽', False), 'add_compliance': ('顺从度', False),
                  'add_mio_size': ('军工机构规模', False)}
        skip_else = False
        for index, (key, _, val) in enumerate(nodes):
            lower = key.lower()
            if skip_else:
                skip_else = False
                continue
            if lower == 'if' and index + 1 < len(nodes) and nodes[index + 1][0].lower() == 'else':
                extension = field(val, 'modify_timed_idea')
                addition = field(nodes[index + 1][2], 'add_timed_idea')
                if extension and addition and len(val) == 2 and len(nodes[index + 1][2]) == 1:
                    idea = field(addition, 'idea')
                    if field(extension, 'idea') == idea and field(val, 'limit') == [('has_idea', '=', idea)]:
                        lines.append('持续' + field(addition, 'days') + '天；已拥有时延长' + field(extension, 'days') + '天。')
                        lines += self.idea(idea, variables)
                        skip_else = True
                        continue
            if lower == 'set_country_flag' and val == 'YJ_light_tank_MIO_ON':
                lines.append('解锁军工机构：' + self.label('generic_YJ_light_tank_organization'))
            if lower in skip:
                continue
            if lower in ('set_variable', 'add_to_variable'):
                for name, _, amount in val:
                    if name in self.dynamic_variables:
                        lines += [('动态加成设为：' if lower == 'set_variable' else '动态加成增加：') + s for s in self.modifier(self.dynamic_variables[name], amount, {})]
                continue
            if lower in simple:
                label, percent = simple[lower]
                lines.append(label + '：§Y' + self.number(val, percent) + '§!')
            elif lower in ('if', 'else_if', 'else'):
                body = self.describe([n for n in val if n[0] != 'limit'], variables, depth + 1)
                if body:
                    prefix = {'if': '若', 'else_if': '否则，若', 'else': '否则'}[lower]
                    lines.append(prefix + self.condition(field(val, 'limit', [])) + '：')
                    lines += ['  ' + s for s in body]
            elif lower == 'meta_effect':
                lines += self.describe(field(val, 'text', []), variables, depth + 1)
            elif lower in ('hidden_effect', 'effect', 'text'):
                lines += self.describe(val, variables, depth + 1)
            elif lower in ('add_ideas', 'remove_ideas'):
                for name in ([k for k, _, _ in val] if isinstance(val, list) else [val]):
                    lines += self.idea(name, variables) if lower == 'add_ideas' else ['移除民族精神：' + self.label(name)]
            elif lower in ('add_timed_idea', 'modify_timed_idea'):
                lines.append(('延长' if lower == 'modify_timed_idea' else '持续') + str(field(val, 'days')) + '天：')
                lines += self.idea(field(val, 'idea'), variables)
            elif lower == 'add_dynamic_modifier':
                lines += self.idea(field(val, 'modifier'), variables, True)
                if field(val, 'days'):
                    lines.append('持续' + field(val, 'days') + '天')
            elif lower in ('add_offsite_building', 'add_building_construction', 'remove_building'):
                lines.append(('地图外' if lower == 'add_offsite_building' else '') + self.label(field(val, 'type')) + '：§Y' + ('-' if lower == 'remove_building' else '') + self.number(field(val, 'level'), signed=lower != 'remove_building') + '§!')
            elif lower in ('complete_national_focus', 'unlock_national_focus'):
                lines.append(('完成国策：' if lower == 'complete_national_focus' else '解锁国策：') + self.label(field(val, 'focus') if isinstance(val, list) else val))
            elif lower == 'set_technology':
                lines += ['科技' + ('解锁：' if v == '1' else '移除：') + self.label(k) for k, _, v in val if k != 'popup']
            elif lower == 'add_tech_bonus':
                bonus = []
                for k, _, v in val:
                    if k in ('category', 'technology'):
                        bonus.append(self.label(v))
                lines.append('科研加成：' + '、'.join(bonus))
                lines.append('  ' + str(field(val, 'uses', '1')) + '次；速度' + self.number(field(val, 'bonus', '0'), True) + '；超前年份减少' + str(field(val, 'ahead_reduction', '0')) + '年')
            elif lower == 'annex_country':
                lines.append('吞并' + self.label(field(val, 'target')) + ('（接收部队）' if field(val, 'transfer_troops') == 'yes' else ''))
            elif lower in ('transfer_state', 'add_state_core'):
                lines.append(('获得地区：' if lower == 'transfer_state' else '获得核心：') + self.label('STATE_' + val))
            elif lower == 'add_core_of':
                lines.append('成为' + ('本国' if val.lower() == 'root' else self.label(val)) + '核心')
            elif re.fullmatch(r'\d+|[A-Z]{3}|ROOT|PREV|FROM', key):
                scope = self.label('STATE_' + key) if key.isdigit() else self.label(key)
                scoped_variables = dict(variables, _scope=key)
                lines += [scope + '：' + s for s in self.describe(val, scoped_variables, depth + 1)]
            elif lower in ('generate_character', 'create_corps_commander', 'create_navy_leader'):
                lines += self.character(val, variables, lower != 'generate_character')
            elif lower == 'add_country_leader_role':
                lines.append('任命国家领导人：' + self.label(field(val, 'character', '本角色')))
                lines += self.character(val, variables)
            elif lower == 'show_ideas_tooltip':
                if val in self.ideas:
                    lines += self.idea(val, variables)
                else:
                    matches=[(name,advisor) for name,character in self.characters.items()
                             for key,_,advisor in character if key=='advisor'
                             and field(advisor,'idea_token',name)==val]
                    if matches:
                        for name,advisor in matches:
                            lines.append('可任命顾问：' + self.label(name))
                            lines += self.character([('advisor','=',advisor)],variables)
                    else:
                        self.unknown['advisor:' + val] += 1
            elif lower in ('add_trait', 'remove_trait'):
                name = field(val, 'trait') if isinstance(val, list) else val
                lines += self.trait(name, variables) if lower == 'add_trait' else ['移除特质：' + self.label(name)]
            elif lower in ('every_state', 'every_core_state', 'every_owned_state', 'every_controlled_state', 'random_controlled_state', 'random_core_state', 'every_country', 'every_unit_leader'):
                scopes = {'every_state': '所有地区', 'every_core_state': '所有核心地区', 'every_owned_state': '所有拥有地区',
                          'every_controlled_state': '所有控制地区', 'random_controlled_state': '随机控制地区',
                          'random_core_state': '随机核心地区', 'every_country': '所有国家', 'every_unit_leader': '所有将领'}
                condition = field(val, 'limit', [])
                lines.append(scopes[lower] + ('（' + self.condition(condition) + '）' if condition else '') + '：')
                lines += ['  ' + s for s in self.describe(val, variables, depth + 1)]
            elif lower == 'set_nationality':
                lines.append('转入' + ('本国' if val.upper() == 'ROOT' else self.label(val)))
            elif lower in ('set_stability', 'set_war_support'):
                lines.append(('稳定度' if lower == 'set_stability' else '战争支持度') + '设为：' + self.number(val, True, False))
            elif lower == 'set_capital':
                lines.append('迁都：' + self.label('STATE_' + (field(val, 'state') if isinstance(val, list) else val)))
            elif lower == 'set_cosmetic_tag':
                lines.append('国家外观：' + self.label(val))
            elif lower == 'remove_core_of':
                lines.append('移除' + self.label(val) + '核心')
            elif lower == 'set_autonomy':
                lines.append(self.label(field(val, 'target')) + '：' + self.label(field(val, 'autonomy_state')))
            elif lower == 'complete_special_project':
                lines.append('完成特别项目：' + self.label(field(val, 'project').removeprefix('sp:')))
            elif lower == 'add_resource':
                lines.append(self.label(field(val, 'type')) + '产量：' + self.number(field(val, 'amount')))
            elif lower == 'add_equipment_to_stockpile':
                lines.append(self.label(field(val, 'type')) + '库存：' + self.number(field(val, 'amount')))
            elif lower == 'random_list':
                weighted = [(float(k), v) for k, _, v in val if k.replace('.', '').isdigit()]
                for weight, branch in weighted:
                    if field(branch, 'modifier') is not None:
                        self.unknown['conditional_random_weight'] += 1
                    lines.append(f'随机分支（{weight / sum(w for w, _ in weighted) * 100:.2f}%）：')
                    lines += ['  ' + s for s in self.describe(branch, variables, depth + 1)]
            elif lower == 'while_loop_effect':
                limit = field(val, 'limit', [])
                counter = field(limit, 'check_variable')
                if counter and field(counter, 'compare') == 'less_than' and len(counter) == 2:
                    lines.append('累计次数少于' + counter[0][2] + '时重复：')
                else:
                    lines.append('当' + self.condition(limit) + '时重复：')
                lines += ['  ' + s for s in self.describe([n for n in val if n[0] != 'limit'], variables, depth + 1)]
            elif lower == 'add_to_temp_variable':
                for name, _, amount in val:
                    label = '累计次数' if name == 'YJ_SOV_8_idea_Eevent' else self.label(name)
                    lines.append(label + '：' + self.number(amount))
            elif lower == 'for_loop_effect':
                lines.append('重复' + field(val, 'end') + '次：')
                lines += ['  ' + s for s in self.describe([n for n in val if n[0] not in ('end', 'value', 'start')], variables, depth + 1)]
            elif lower == 'country_event':
                event_id = field(val, 'id') if isinstance(val, list) else val
                lines.append('触发：' + self.label(event_id + '.title') + ('（' + field(val, 'days') + '天后）' if isinstance(val, list) and field(val, 'days') else ''))
            elif lower in ('create_intelligence_agency', 'kill_country_leader', 'retire_country_leader', 'gain_random_agency_upgrade'):
                lines.append({'create_intelligence_agency': '建立情报机构', 'kill_country_leader': '现任国家领导人死亡',
                              'retire_country_leader': '现任国家领导人退休', 'gain_random_agency_upgrade': '随机情报机构升级'}[lower])
            elif lower == 'recruit_character':
                lines.append('招募：' + self.label(val))
            elif lower == 'set_state_category':
                lines.append('地区类别：' + self.label(val))
            elif lower == 'set_popularities':
                shares = [self.label(party) + ' ' + amount + '%' for party, _, amount in val]
                lines.append('政党支持率：' + '、'.join(shares))
            elif lower in ('promote_character', 'retire_character'):
                lines.append(('成为国家领导人：' if lower == 'promote_character' else '退役：') + self.label(val))
            elif lower == 'remove_advisor_role':
                character = self.label(field(val, 'character'))
                slot = self.label(field(val, 'slot'))
                lines.append('移除顾问职位：' + character + '（' + slot + '）')
            elif lower == 'set_demilitarized_zone':
                lines.append('设为非军事区' if val == 'yes' else '解除非军事区限制')
            elif lower == 'add_named_threat':
                lines.append('全球紧张度：' + self.number(field(val, 'threat')) + '%')
            elif lower == 'add_ai_strategy' and field(val, 'type') == 'alliance':
                lines.append('AI结盟意愿：对' + self.label(field(val, 'id')) + ' ' + self.number(field(val, 'value')))
            elif lower == 'add_days_mission_timeout':
                lines.append(self.label(field(val, 'mission')) + '的期限延长' + field(val, 'days') + '天')
            elif lower == 'set_politics':
                lines.append('执政党：' + self.label(field(val, 'ruling_party')))
            elif lower == 'set_party_name':
                lines.append(self.label(field(val, 'ideology')) + '政党名称：' + self.label(field(val, 'name')))
            elif lower == 'change_tag_from':
                lines.append('切换操控国家：' + self.label(val))
            elif lower == 'add_popularity':
                lines.append(self.label(field(val, 'ideology')) + '支持率：' + self.number(field(val, 'popularity'), True))
            elif lower in ('add_victory_points', 'set_victory_points'):
                lines.append('省份' + field(val, 'province') + '胜利点' + ('设为：' if lower.startswith('set') else '：') + self.number(field(val, 'value'), signed=lower.startswith('add')))
            elif lower == 'set_province_name':
                lines.append('省份' + field(val, 'id') + '更名：' + field(val, 'name'))
            elif lower == 'set_can_be_fired_in_advisor_role':
                lines.append(self.label(field(val, 'character')) + ('可以解雇' if field(val, 'value') == 'yes' else '不可解雇'))
            elif lower == 'set_rule':
                rules = {'can_join_factions': '可加入阵营', 'can_create_factions': '可创建阵营'}
                for k, _, v in val:
                    lines.append(rules.get(k, self.label(k)) + '：' + ('是' if v == 'yes' else '否'))
            elif lower == 'launch_nuke':
                target = field(val, 'state', 'capital')
                target = '首都' if target == 'capital' else self.label('STATE_' + target)
                lines.append('§R' + target + '遭受' + self.label(field(val, 'nuke_type', 'atomic_bomb')) + '轰炸§!')
            elif lower == 'add_power_balance_value':
                lines.append(self.label(field(val, 'id')) + '：' + self.number(field(val, 'value'), True))
            elif lower == 'remove_dynamic_modifier':
                lines.append('移除动态修正：' + self.label(field(val, 'modifier') if isinstance(val, list) else val))
            elif lower in ('add_to_tech_sharing_group', 'remove_from_tech_sharing_group'):
                lines.append(('加入' if lower.startswith('add') else '退出') + '科研共享：' + self.label(val + '_name' if val + '_name' in self.loc else val))
            elif lower.startswith('mio:') or key == 'GER_victoria':
                lines += [self.label(key.removeprefix('mio:')) + '：' + s for s in self.describe(val, variables, depth + 1)]
            elif key == 'DGL_EU_refresh':
                lines.append('重新计算欧洲一体化及风花节经济的当前加成。')
            elif key == 'DGL_LA_refresh':
                award = re.fullmatch(r'DGL_LA_YJ_GER_([123])_held', field(nodes, 'set_country_flag', ''))
                if award:
                    reward = award[1]
                    lines.append(self.label(f'DGL_LA_award_{reward}_desc'))
                    lines.append('成长效果以下方普通民族精神的数值为基准。')
                    lines.extend(self.loc['DGL_LA_growth_tt'].split('\\n'))
                    spirit = self.dynamic[f'DGL_LA_YJ_GER_{reward}']
                    fixed = [node for node in spirit if node[0] not in self.buff_metadata
                             and isinstance(node[2], str) and re.fullmatch(r'-?\d+(?:\.\d+)?', node[2])]
                    if reward == '1':
                        fixed += [node for node in self.hidden_ideas['DGL_LA_research']
                                  if node[0] in ('research_bonus', 'equipment_bonus')]
                    elif reward == '3':
                        fixed += [node for node in self.ideas['YJ_GER_3_ideas'] if node[0] == 'targeted_modifier']
                    if fixed:
                        lines.append('以下加成从获得时起固定生效：')
                        lines.extend('  ' + text for text in self.buffs(fixed, variables))
                else:
                    lines.append('按对苏交战月数更新已获得的陆军民族精神。')
            elif key == 'YJ_ZY_scripted_effects_1':
                lines.append('获得一次资源抽奖奖励（范围及概率见资源抽奖页）。')
            elif key in self.effects and depth < 16:
                lines += self.describe(self.effects[key], variables, depth + 1)
            else:
                self.unknown[key] += 1
                lines.append('§R未解析效果：' + key + '§!')
        return lines
