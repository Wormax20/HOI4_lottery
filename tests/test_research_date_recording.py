"""Technology completion coverage and compatibility with the installed game's rewards."""
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'handbook'))
from handbook_effects import GAME, field, script

MOD_TECHS = ROOT / 'common/technologies'
BASE_TECHS = Path(os.environ.get('HOI4_GAME_PATH', GAME)) / 'common/technologies'
CALLBACK = 'on_research_complete'
LIMIT = 'on_research_complete_limit'


def technologies(path):
    return field(script(path.read_text(encoding='utf-8-sig')), 'technologies')


def stamp(key):
    name = 'DGL_researched_' + key
    # A native date is hours encoded in a variable's 1/100000 units.
    # Remainder zero is the first hour on the same calendar day.
    day = [('value', '=', 'global.date'),
           ('subtract', '=', [('value', '=', 'global.date'), ('mod', '=', '0.00024')])]
    return ('hidden_effect', '=', [('if', '=', [
        ('limit', '=', [('NOT', '=', [('has_variable', '=', name)])]),
        ('set_variable', '=', [(name, '=', day)]),
        ('add_to_variable', '=', [('DGL_research_revision', '=', '1')]),
    ])])


def other_properties(body):
    return [entry for entry in body if entry[0] not in (CALLBACK, LIMIT)]


class ResearchDateTests(unittest.TestCase):
    def test_all_research_tree_nodes_and_subtechnologies_record_their_own_date(self):
        files = {p.name: p for folder in (BASE_TECHS, MOD_TECHS) for p in folder.glob('*.txt')}
        bodies = {k: v for path in files.values() for k, _, v in technologies(path) if isinstance(v, list)}
        subtechs = {key for body in bodies.values() for key, _, _ in field(body, 'sub_technologies', [])}
        self.assertFalse(subtechs - bodies.keys(), 'A sub-technology definition is missing')
        self.assertIn('basic_machine_tools', bodies)
        for key, body in bodies.items():
            if field(body, 'folder') is None and key not in subtechs:
                continue
            with self.subTest(technology=key):
                self.assertIsNone(field(body, LIMIT), 'A reward condition would suppress the timestamp')
                callbacks = [v for k, _, v in body if k == CALLBACK]
                self.assertTrue(callbacks)
                for callback in callbacks:
                    self.assertEqual(callback.count(stamp(key)), 1)

    def test_dgl_tank_template_condition_and_independent_equipment_bonus(self):
        armor = technologies(MOD_TECHS / 'NSB_armor.txt')
        gw_tank = field(field(armor, 'gwtank_chassis'), CALLBACK)
        expected_limit = [('NOT', '=', [('has_template_containing_unit', '=', unit)])
                          for unit in ('light_armor', 'heavy_armor', 'medium_armor')]
        self.assertEqual(field(field(gw_tank, 'if'), 'limit'), expected_limit)
        self.assertIsNotNone(field(field(gw_tank, 'if'), 'hidden_effect'))
        light_tank = field(field(armor, 'basic_light_tank_chassis'), CALLBACK)
        self.assertEqual(field(field(light_tank, 'add_equipment_bonus'), 'name'),
                         'DGL_light_tank_generation_1')

    @unittest.skipUnless(BASE_TECHS.is_dir(), 'Point HOI4_GAME_PATH at the installed game for the vanilla comparison')
    def test_vanilla_technology_properties_and_reward_conditions(self):
        for path in MOD_TECHS.glob('*.txt'):
            original = BASE_TECHS / path.name
            # DGL already had its own industry and NSB tank balance.
            if not original.is_file() or path.name in ('industry.txt', 'NSB_armor.txt'):
                continue
            old = technologies(original)
            new = technologies(path)
            self.assertEqual([k for k, _, _ in new], [k for k, _, _ in old], path.name)
            for (key, _, before), (_, _, after) in zip(old, new):
                with self.subTest(file=path.name, technology=key):
                    if before == after:  # Script constants and hidden grant-only technologies.
                        continue
                    self.assertIsInstance(before, list)
                    self.assertEqual(other_properties(before), other_properties(after))
                    rewards = [v for k, _, v in before if k == CALLBACK] or [[]]
                    guard = field(before, LIMIT)
                    if guard is not None:
                        rewards = [[('if', '=', [('limit', '=', guard)] + reward)] for reward in rewards]
                    expected = [[stamp(key)] + reward for reward in rewards]
                    self.assertEqual([v for k, _, v in after if k == CALLBACK], expected)


if __name__ == '__main__':
    unittest.main()
