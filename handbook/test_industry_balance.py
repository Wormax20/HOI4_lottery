"""Exercise the weekly industrial balance scripts and their modifier bindings."""
from pathlib import Path
import operator
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
OPS = {"=": operator.eq, "==": operator.eq, ">": operator.gt,
       "<": operator.lt, ">=": operator.ge, "<=": operator.le, "!=": operator.ne}


def parse(path):
    tokens = iter(re.findall(r'"[^"\\]*(?:\\.[^"\\]*)*"|[{}]|[<>=!]+|[^\s{}<>=!]+',
                            re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8-sig"))))
    def block():
        nodes = []
        for key in tokens:
            if key == "}":
                return nodes
            op, value = next(tokens), next(tokens)
            nodes.append((key, op, block() if value == "{" else value.strip('"')))
        return nodes
    return block()


def fields(nodes):
    return {key: value for key, _, value in nodes}


class Model:
    def __init__(self, scripts, date="1938.6.1", enabled=True):
        self.globals = {}
        self.scripts = scripts
        self.enabled = enabled
        self.date = tuple(map(int, date.split(".")))
        self.countries = [{"tag": tag, "faction": faction, "vars": {}, "mods": set(), "flags": set()}
                          for tag, faction in (("GER", "axis"), ("ITA", "axis"),
                                               ("SOV", "allie"), ("ENG", "allie"),
                                               ("USA", None))]

    def value(self, name, country):
        try:
            return float(name)
        except ValueError:
            name = name.removeprefix("var:").removeprefix("THIS.")
            return self.globals.get(name, 0) if name.startswith("global.") else country["vars"].get(name, 0)

    def condition(self, nodes, country):
        def one(node):
            key, op, value = node
            if key in ("AND", "limit"):
                return self.condition(value, country)
            if key == "OR":
                return any(one(n) for n in value)
            if key == "NOT":
                return not self.condition(value, country)
            if key == "date":
                return OPS[op](self.date, tuple(map(int, value.split("."))))
            if key == "tag":
                return country["tag"] == value
            if key == "is_in_faction_with":
                other = next(c for c in self.countries if c["tag"] == value)
                return country is not other and country["faction"] is not None and country["faction"] == other["faction"]
            if key == "has_game_rule":
                assert fields(value) == {"rule": "YJ_FACTORY_BALANCE_RULE", "option": "YJ_FACTORY_BALANCE_ON"}
                return self.enabled
            if key == "has_dynamic_modifier":
                return (fields(value)["modifier"] if isinstance(value, list) else value) in country["mods"]
            if key == "has_country_flag":
                return value in country["flags"]
            if key == "check_variable":
                if "var" in fields(value):
                    args = fields(value)
                    return OPS[args.get("compare", "=")](self.value(args["var"], country), self.value(args["value"], country))
                left, comparison, right = value[0]
                return OPS[comparison](self.value(left, country), self.value(right, country))
            raise AssertionError(f"Unsupported trigger: {key}")
        return all(one(n) for n in nodes)

    def execute(self, nodes, country=None):
        branch_taken = False
        for key, _, value in nodes:
            if key == "limit":
                continue
            if key == "every_country":
                for current in self.countries:
                    if "limit" not in fields(value) or self.condition(fields(value)["limit"], current):
                        self.execute(value, current)
            elif key in ("if", "else_if", "else"):
                condition = key == "else" or self.condition(fields(value)["limit"], country)
                take = condition and (key == "if" or not branch_taken)
                if key == "if":
                    branch_taken = False
                if take:
                    self.execute(value, country)
                    branch_taken = True
            elif key in ("set_temp_variable", "subtract_from_temp_variable", "add_to_temp_variable", "set_variable", "add_to_variable", "subtract_from_variable", "divide_variable", "multiply_variable"):
                args = fields(value)
                variable, rhs = (args["var"], args["value"]) if "var" in args else next(iter(args.items()))
                target = self.globals if variable.startswith("global.") else country["vars"]
                key = key.replace("_temp_variable", "_variable")
                rhs = self.value(rhs, country)
                operation = {"set_variable": lambda a, b: b, "add_to_variable": operator.add,
                             "subtract_from_variable": operator.sub, "divide_variable": operator.truediv,
                             "multiply_variable": operator.mul}[key]
                target[variable] = operation(target.get(variable, 0), rhs)
            elif key == "clamp_variable":
                args = fields(value)
                variable = args["var"]
                target = self.globals if variable.startswith("global.") else country["vars"]
                target[variable] = max(self.value(args.get("min", "-inf"), country),
                                       min(self.value(args.get("max", "inf"), country), self.value(variable, country)))
            elif key in ("add_dynamic_modifier", "remove_dynamic_modifier"):
                modifier = fields(value)["modifier"] if isinstance(value, list) else value
                getattr(country["mods"], "add" if key.startswith("add") else "discard")(modifier)
            elif key in ("set_country_flag", "clr_country_flag"):
                getattr(country["flags"], "add" if key.startswith("set") else "discard")(value)
            elif key in self.scripts:
                self.execute(self.scripts[key], country)
            elif key == "hidden_effect":
                self.execute(value, country)
            else:
                raise AssertionError(f"Unsupported effect: {key}")


class IndustryBalanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scripts = fields(parse(ROOT / "common/scripted_effects/YJ_count_scripted_effects.txt"))
        actions = fields(parse(ROOT / "common/on_actions/YJ_count_on_actions.txt"))["on_actions"]
        cls.weekly, = [fields(block)["effect"] for key, _, block in actions if key == "on_weekly"
                       and "YJ_count_all_factory" in fields(fields(block)["effect"])]

    def check_advantages(self, model, total, arms, docks):
        for side, sign in (("axis", 1), ("allie", -1)):
            expected = {
                "advantage": min(0.5, max(0, sign * total) / 1000),
                "arms_advantage": max(0, sign * arms) / 10000,
                "dockyard_advantage": max(0, sign * docks) / 10000,
                "refit_cost": -max(0, sign * docks) / 10000,
            }
            for key, value in expected.items():
                self.assertAlmostEqual(model.globals[f"global.YJ_{side}_{key}"], value)

    def test_weekly_advantages(self):
        for gap in (0, 50, 100, 150, 1000):
            for sign in (-1, 1):
                for arms, docks in ((gap, 0), (0, gap), (gap, -gap)):
                    with self.subTest(gap=gap, sign=sign, arms=arms, docks=docks):
                        model = Model(self.scripts)
                        for c in model.countries:
                            change = sign if c["tag"] == "SOV" else 0
                            c["vars"].update(num_of_controlled_factories=4500 + (arms + docks) * change,
                                             num_of_military_factories=1200 + arms * change,
                                             num_of_naval_factories=1200 + docks * change)
                        model.execute(self.weekly)
                        self.check_advantages(model, (arms + docks) * sign, arms * sign, docks * sign)
                        model.date = (1938, 5, 31)
                        model.execute(self.weekly)
                        self.check_advantages(model, 0, 0, 0)

    def test_membership_and_factory_counts(self):
        for enabled in (True, False):
            model = Model(self.scripts, enabled=enabled)
            for i, c in enumerate(model.countries, 1):
                c["vars"].update(num_of_controlled_factories=100*i, num_of_military_factories=10*i,
                                 num_of_naval_factories=i)
                c["vars"]["modifier@industrial_factory_donations"] = 2
            for switch in (False, True):
                if switch:
                    model.countries[1]["faction"] = "allie"
                model.execute(self.weekly)
                for side in ("axis", "allie"):
                    members = [i for i, c in enumerate(model.countries, 1) if c["faction"] == side]
                    total = sum(members)
                    donations = 2 * len(members)
                    for key, expected in (("all_factory", 100*total + donations), ("arms_factory", 10*total),
                                          ("dockyard", total), ("industrial_complex", 89*total + donations)):
                        self.assertEqual(model.globals[f"global.YJ_{side}_{key}"], expected)
                for c in model.countries:
                    side = c["faction"]
                    expected = {f"YJ_{side.upper()}_BAL_ideas"} if side and enabled else set()
                    self.assertEqual(c["mods"], expected)

    def test_modifier_bindings(self):
        modifiers = fields(parse(ROOT / "common/dynamic_modifiers/YJ_dynamic_modifiers.txt"))
        for side in ("axis", "allie"):
            modifier = fields(modifiers[f"YJ_{side.upper()}_BAL_ideas"])
            for key, source in (("production_speed_buildings_factor", "advantage"),
                                ("industrial_capacity_factory", "arms_advantage"),
                                ("production_factory_efficiency_gain_factor", "arms_advantage"),
                                ("production_factory_max_efficiency_factor", "arms_advantage"),
                                ("industrial_capacity_dockyard", "dockyard_advantage"),
                                ("refit_speed", "dockyard_advantage"), ("refit_ic_cost", "refit_cost")):
                self.assertEqual(modifier[key], f"global.YJ_{side}_{source}")


if __name__ == "__main__":
    unittest.main()
