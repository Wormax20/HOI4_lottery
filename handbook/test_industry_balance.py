"""Disposable source-driven checks; this models script arithmetic, not HOI4 runtime."""
from pathlib import Path
import math
import operator
import re

ROOT = Path(__file__).resolve().parents[1]
NAME = "YJ_update_industry_balance_effect"
VARS = ("YJ_military_industry_bonus", "YJ_naval_industry_bonus")
MODS = ("YJ_MIL_BAL_ideas", "YJ_NAVAL_BAL_ideas")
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
    def __init__(self, globals_, date="1938.6.1"):
        self.globals = globals_
        self.date = tuple(map(int, date.split(".")))
        self.countries = [{"tag": tag, "faction": faction, "vars": {}, "mods": set(), "flags": set(), "refresh": 0}
                          for tag, faction in (("GER", "axis"), ("ITA", "axis"),
                                               ("SOV", "allie"), ("ENG", "allie"),
                                               ("USA", None))]

    def value(self, name, country):
        try:
            return float(name)
        except ValueError:
            name = name.removeprefix("var:").removeprefix("THIS.")
            return self.globals[name] if name.startswith("global.") else country["vars"].get(name, 0)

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
            elif key in ("set_variable", "add_to_variable", "subtract_from_variable", "divide_variable", "multiply_variable"):
                args = fields(value)
                variable, rhs = (args["var"], args["value"]) if "var" in args else next(iter(args.items()))
                target = self.globals if variable.startswith("global.") else country["vars"]
                if variable.startswith("PREV."):
                    variable = variable.removeprefix("PREV.")
                    target = country["parent"]["vars"]
                rhs = self.value(rhs, country)
                operation = {"set_variable": lambda a, b: b, "add_to_variable": operator.add,
                             "subtract_from_variable": operator.sub, "divide_variable": operator.truediv,
                             "multiply_variable": operator.mul}[key]
                target[variable] = operation(target.get(variable, 0), rhs)
            elif key == "clamp_variable":
                args = fields(value)
                variable = args["var"]
                country["vars"][variable] = max(self.value(args.get("min", "-inf"), country),
                                                min(self.value(args.get("max", "inf"), country), self.value(variable, country)))
            elif key in ("add_dynamic_modifier", "remove_dynamic_modifier"):
                modifier = fields(value)["modifier"] if isinstance(value, list) else value
                getattr(country["mods"], "add" if key.startswith("add") else "discard")(modifier)
            elif key == "force_update_dynamic_modifier":
                country["refresh"] += 1
            elif key in ("set_country_flag", "clr_country_flag"):
                getattr(country["flags"], "add" if key.startswith("set") else "discard")(value)
            elif key == "DGL_count_factories":
                helper = fields(parse(ROOT / "common/scripted_effects/DGL_factory_scripted_effects.txt"))[key]
                self.execute(helper, country)
            elif key == "every_controlled_state":
                for state in country.get("states", []):
                    self.execute(value, {"vars": state, "parent": country})
            elif key == "hidden_effect":
                self.execute(value, country)
            else:
                raise AssertionError(f"Unsupported effect: {key}")


def main():
    effects = fields(parse(ROOT / "common/scripted_effects/YJ_count_scripted_effects.txt"))
    assert NAME in effects, f"Missing effect: {NAME}"
    effect = effects[NAME]
    scenarios = 0
    for deficit in (0, 50, 100, 150, 1000):
        for direction in (1, -1):
            for category in (0, 1, 2):
                military = deficit * direction if category != 1 else 0
                naval = deficit * -direction if category != 0 else 0
                counts = {"global.YJ_axis_arms_factory": 2000, "global.YJ_allie_arms_factory": 2000 + military,
                          "global.YJ_axis_dockyard": 2000, "global.YJ_allie_dockyard": 2000 + naval}
                model = Model(counts)
                for country in model.countries:
                    country["vars"] = dict.fromkeys(VARS, 0.9)
                    country["mods"] = set(MODS)
                model.execute(effect)
                for country in model.countries:
                    side = {"axis": 1, "allie": -1, None: 0}[country["faction"]]
                    for variable, modifier, difference in zip(VARS, MODS, (military, naval)):
                        expected = max(difference * side, 0) / 10000
                        assert math.isclose(country["vars"][variable], expected), (deficit, direction, category, country)
                        assert (modifier in country["mods"]) == (expected > 0), country
                    if country["mods"]:
                        assert country["refresh"] > 0, "Dynamic modifiers must refresh after variable changes"
                # Repeat in same world after switching faction / leaving: no stale flags or bonuses.
                model.countries[1]["faction"] = "allie"
                model.countries[3]["faction"] = None
                model.execute(effect)
                for country in (model.countries[1], model.countries[3]):
                    side = -1 if country["faction"] == "allie" else 0
                    for variable, modifier, difference in zip(VARS, MODS, (military, naval)):
                        expected = max(difference * side, 0) / 10000
                        assert math.isclose(country["vars"][variable], expected), country
                        assert (modifier in country["mods"]) == (expected > 0), country
                model.date = (1938, 5, 31)
                model.execute(effect)
                assert all(all(c["vars"][v] == 0 for v in VARS) and not c["mods"] for c in model.countries)
                scenarios += 1
    weekly = parse(ROOT / "common/on_actions/YJ_count_on_actions.txt")
    weekly_effects = [fields(block)["effect"] for key, _, block in fields(weekly)["on_actions"] if key == "on_weekly"]
    assert any(NAME in fields(effect_) for effect_ in weekly_effects), "Weekly update is not wired"
    totals = {f"global.YJ_{side}_{kind}": 0 for side in ("axis", "allie")
              for kind in ("all_factory", "arms_factory", "industrial_complex", "dockyard")}
    model = Model(totals)
    for index, country in enumerate(model.countries, 1):
        country["flags"] = {"YJ_axis", "YJ_allie"}
        country["states"] = [{"industrial_complex_level": index * 100, "arms_factory_level": index * 10, "building_level@dockyard": index}]
        country["vars"].update(DGL_offsite_industrial_complex=2, DGL_offsite_arms_factory=3, DGL_offsite_dockyard=4,
                               num_of_available_civilian_factories=0, num_of_available_military_factories=0, num_of_available_naval_factories=0)
    model.execute(effects["YJ_count_all_factory"])
    assert totals["global.YJ_axis_arms_factory"] == 36 and totals["global.YJ_allie_arms_factory"] == 76, totals
    assert totals["global.YJ_axis_dockyard"] == 11 and totals["global.YJ_allie_dockyard"] == 15, totals
    assert totals["global.YJ_axis_industrial_complex"] == 304 and totals["global.YJ_allie_industrial_complex"] == 704, totals
    assert totals["global.YJ_axis_all_factory"] == 351 and totals["global.YJ_allie_all_factory"] == 795, totals
    dynamic = fields(parse(ROOT / "common/dynamic_modifiers/YJ_dynamic_modifiers.txt"))
    mappings = (("production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor",
                 "line_change_production_efficiency_factor", "industrial_capacity_factory"),
                ("industrial_capacity_dockyard", "refit_speed", "repair_speed_factor"))
    for modifier, variable, keys in zip(MODS, VARS, mappings):
        assert modifier in dynamic, f"Missing dynamic modifier: {modifier}"
        for key in keys:
            assert fields(dynamic[modifier]).get(key) == variable, (modifier, key)
    print(f"PASS: {scenarios} numeric scenarios; date gate, reset, faction changes, refresh, weekly hook, membership totals, 7 modifier mappings")


if __name__ == "__main__":
    main()
