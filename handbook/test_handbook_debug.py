"""Generated-script checks; these do not execute HOI4 or award any prizes."""
from copy import deepcopy
from decimal import Decimal
import re
import unittest

from generate_handbook import ROOT, build, event_data
from handbook_effects import definitions, field, localisation, read, script


def matches(nodes, state):
    def one(key, op, value):
        if key == "NOT":
            return not matches(value, state)
        if key == "is_debug":
            return state["debug"] == (value == "yes")
        if key == "is_ai":
            return state["ai"] == (value == "yes")
        if key == "has_country_flag":
            return value in state["flags"]
        if key == "original_tag":
            return state["tag"] == value
        if key == "check_variable":
            name, compare, number = value[0]
            assert compare == "="
            return state["vars"].get(name, 0) == int(number)
        raise AssertionError((key, op, value))
    return all(one(*node) for node in nodes)


def click(nodes, state):
    fired = []
    for key, _, value in nodes:
        if key == "if":
            if matches(field(value, "limit"), state):
                fired.extend(click([n for n in value if n[0] != "limit"], state))
        elif key == "set_country_flag":
            state["flags"].add(value)
        elif key == "add_to_variable":
            name, _, number = value[0]
            state["vars"][name] = state["vars"].get(name, 0) + int(number)
        elif key == "country_event":
            fired.append(field(value, "id"))
        else:
            raise AssertionError(key)
    return fired


class HandbookDebugTests(unittest.TestCase):
    def test_cuf_detail_includes_gameplay_tooltip_after_costume_tooltip(self):
        text = self.files["localisation/simp_chinese/DGL_handbook_l_simp_chinese.yml"]
        detail, = re.findall(r'^ DGL_HB_DETAIL_\d+:0 "§Y醋饭§!(.*)"$', text, re.M)
        labels = localisation((ROOT,))
        for line in labels["CUF_traits_mechanics_tt"].split("\\n"):
            self.assertIn(line, detail)
        self.assertNotIn(labels["DGL_cuf_costume_tt"], detail)
        decisions = script(read(ROOT / "common/decisions/DGL_cuf.txt"))
        cost = f'{int(field(decisions, "@DGL_CUF_COPY_COST")):,}'
        for key in ("DGL_cuf_copy_cost", "DGL_cuf_copy_cost_blocked", "DGL_cuf_copy_cost_tooltip"):
            self.assertIn(cost, labels[key])

    def test_cuf_copies_every_permanent_army_trait(self):
        traits = definitions("unit_leader", ("leader_traits",))
        army_traits = set()
        for name, trait in traits.items():
            kind = field(trait, "type")
            kinds = {k for k, _, _ in kind} if isinstance(kind, list) else {kind}
            if kinds & {"all", "land", "corps_commander", "field_marshal"} and field(trait, "trait_type") != "status_trait":
                army_traits.add(name)
        effects = script(read(ROOT / "common/scripted_effects/DGL_cuf_commander_effects.txt"))
        copied = []
        for _, _, branch in field(effects, "DGL_cuf_copy_commander_traits"):
            source = field(field(branch, "limit"), "has_trait")
            target = field(field(branch, "event_target:DGL_cuf_copy_new"), "add_unit_leader_trait")
            self.assertEqual(source, target)
            copied.append(source)
        permanent_statuses = {"hidden_sympathies", "substance_abuser", "substance_addict", "INS_secret_commander", "trait_SOV_determined"}
        self.assertCountEqual(army_traits | permanent_statuses, copied)

    def test_japan_guide_and_reward_distinguish_monthly_industry_from_one_time_research(self):
        guides = self.files["localisation/simp_chinese/DGL_handbook_guides_l_simp_chinese.yml"]
        guide, = re.findall(r'^ DGL_HB_GUIDE_JAP:0 "(.*)"$', guides, re.M)
        source = (ROOT / "common/on_actions/YJ_JAP_on_actions.txt").read_text(encoding="utf-8-sig")
        monthly = field(field(field(script(source), "on_actions"), "on_monthly_JAP"), "effect")
        self.assertIsNone(field(monthly, "add_to_variable"))  # Japan no longer gets monthly dockyards
        self.assertNotIn("逢敌必战", guide)
        for phrase in ("完全控制的核心地区", "民用工厂、军用工厂和海军船坞",
                       "均降低10%", "均为15%"):
            self.assertIn(phrase, guide)
        for kind, _, action in monthly:
            state = field(action, "random_core_state")
            if state:
                self.assertIn(("is_fully_controlled_by", "=", "ROOT"), field(state, "limit"))
                amount = field(field(state, "remove_building"), "level")
                self.assertIn(("同一地区搬" if kind == "if" else "就搬") + amount + "座", guide)
        loc = self.files["localisation/simp_chinese/DGL_handbook_l_simp_chinese.yml"]
        detail, = re.findall(r'^ DGL_HB_DETAIL_\d+:0 "§Y大东亚共荣圈§!(.*)"$', loc, re.M)
        immediate, navy, air = detail.split("§H月初科研奖励（仅一次）§!")
        self.assertNotIn("超重型战列舰", immediate)
        for section, date in ((navy, "1936.12.1"), (air, "1937.12.31")):
            self.assertIn("已拥有「大东亚共荣圈」 且 日期晚于" + date, section)
        fixed, *ships = navy.split("随机分支（25.00%）")
        self.assertIn("完成特别项目：超重型战列舰", fixed)
        self.assertIn(f'{fixed.count("科技解锁：")}项通用海军科技', guide)
        self.assertIn("各占25%", guide)
        self.assertEqual(fixed.count("科技解锁："), 24)
        self.assertEqual([branch.count("科技解锁：") for branch in ships], [8, 6, 3, 3])
        for branch, ship in zip(ships, ("改良型驱逐舰", "改良型巡洋舰", "改良型重型战舰", "改良航空母舰")):
            self.assertIn(ship, branch)
        self.assertNotRegex(navy, r'(ship_hull_|Beta_JAP_|sp_naval_)')
        self.assertIn("改进型小型机身", air)
        self.assertIn("火箭炮支援连", air)

    def test_german_first_draw_is_a_choice_and_followups_use_probabilities(self):
        german = [row for row in self.data["rows"] if row["pool"] == "GER_YJ_scripted_effects"]
        self.assertEqual([row["event"] for row in german],
                         [f"KoKi_YJ_GER_event.{i}" for i in (1011, 104, 103, 101, 102, 103)])
        self.assertEqual({row["weight"] for row in german}, {"20"})
        text = self.files["localisation/simp_chinese/DGL_handbook_l_simp_chinese.yml"]
        overview, = re.findall(r'^ DGL_HB_COUNTRY_GER:0 "(.*)"$', text, re.M)
        first, later = overview.split("§H之后的抽奖§!")
        self.assertEqual(first.count("由玩家选择"), 3)
        self.assertNotIn("当前概率", first)
        self.assertEqual(later.count("当前概率"), 3)
        self.assertNotIn("德意志帝国研发", overview)

    def test_page_47_rows_fit_the_scrollable_content(self):
        roots = field(script(self.files["interface/DGL_handbook.gui"]), "guiTypes")
        content, = (nodes for kind, _, nodes in roots if kind == "containerWindowType"
                    and field(nodes, "name") == "DGL_handbook_detail_47_content")
        rows = [nodes for kind, _, nodes in content if kind == "instantTextBoxType"]
        self.assertTrue(rows)
        loc = self.files["localisation/simp_chinese/DGL_handbook_l_simp_chinese.yml"]
        text = dict(re.findall(r'^ (DGL_HB_LINE_detail_47_\d+):0 "(.*)"$', loc, re.M))
        wrapped = {"国家为德国 或 与德国同阵营": 2}
        bottom = 0
        for row in rows:
            y = int(field(field(row, "position"), "y"))
            self.assertGreaterEqual(y, bottom, field(row, "name"))
            height = int(field(row, "maxHeight"))
            for phrase in tuple(wrapped):
                if phrase in text[field(row, "text")]:
                    self.assertGreaterEqual(height, 24 * wrapped.pop(phrase))
            bottom = y + height
        self.assertFalse(wrapped)
        self.assertLessEqual(bottom, int(field(field(content, "size"), "height")))

    def test_german_rewards_show_both_routes_with_their_own_bonuses(self):
        loc = self.files["localisation/simp_chinese/DGL_handbook_l_simp_chinese.yml"]
        rewards = ((1, "为了没有眼泪的明天", "王牌飞行员加成：§Y+50%", ("+20%", "-30%", "+30%", "-10%")),
                   (2, "捕风的异乡人", "恶劣天气惩罚：§Y-20%", ("-30%", "+10%")),
                   (3, "四风守护", "空军燃料消耗：§Y-30%", ("+5§", "+5000§", "+100%")))
        for reward, blue_spirit, blue_bonus, amounts in rewards:
            row = next(row for row in self.data["rows"] if row["event"] == f"KoKi_YJ_GER_event.10{reward}")
            title = re.escape(row["title"])
            detail = re.search(rf'^ DGL_HB_DETAIL_\d+:0 "§Y{title}§!(.*)"$', loc, re.M)[1]
            self.assertIn("事件出现时立即获得", detail)
            blue, army = detail.split("否则：")
            self.assertIn("若拥有巨龙与自由之歌", blue)
            self.assertIn(f"民族精神：§H{blue_spirit}§!", blue)
            self.assertIn(blue_bonus, blue)
            self.assertNotIn(blue_bonus, army)
            for rate in ("1/12", "1/48", "300%", "对苏"):
                self.assertNotIn(rate, detail)
            for amount in amounts:
                self.assertIn(amount, army)
        overview = re.search(r'^ DGL_HB_COUNTRY_GER:0 "(.*)"$', loc, re.M)[1]
        self.assertNotIn("DGL_LA_", overview)
        self.assertNotIn("1936.1.15", overview)
        self.assertIn("第一抽由玩家三选一", overview)

    def test_disabled_stockpile_reward_is_absent_and_its_tooltip_matches_the_rates(self):
        text = self.files["localisation/simp_chinese/DGL_handbook_l_simp_chinese.yml"]
        panel = "\n".join(re.findall(r'^\s*DGL_HB_LINE_body_4_\d+:0 "(.*)"$', text, re.M))
        self.assertNotIn("KoKi_YJ.112", {row["event"] for row in self.data["rows"]})
        self.assertNotIn("每月按仓库中的装备数量发放利息", panel)
        reward = localisation((ROOT,))["YJ_12_ideas_tt"]
        self.assertIn("每月按仓库中的装备数量发放利息", reward)
        self.assertIn("军用工厂产出降低相同比例", reward)

        source = (ROOT / "common/scripted_effects/YJ_scripted_effects.txt").read_text(encoding="utf-8-sig")
        branches = field(script(source), "YJ_update_stockpile_rate")
        schedule = []
        for key, _, branch in branches:
            if key in ("if", "else_if", "else"):
                last = key == "else"
                if last:
                    year = int(schedule[-1][0]) + 1
                else:
                    cutoff = field(field(branch, "limit"), "date")
                    year = int(cutoff.split(".")[0]) - 1
                output = Decimal(field(field(branch, "set_variable"), "YJ_stockpile_output"))
                schedule.append((str(year), "起" if last else "", -100 * output))
        displayed = re.findall(r"(\d{4})年(起?)：(\d+(?:\.\d+)?)%", reward)
        self.assertEqual([(year, suffix, Decimal(rate)) for year, suffix, rate in displayed], schedule)

    @classmethod
    def setUpClass(cls):
        cls.files, cls.data = build()
        cls.definitions = dict((k, v) for k, _, v in field(
            script(cls.files["common/scripted_guis/DGL_handbook.txt"]), "scripted_gui"))
        cls.rows = {str(row["id"]): row for row in cls.data["rows"] if row["event"]}
        cls.expected = {key: row["event"] for key, row in cls.rows.items()}
        cls.expected.update((f"pp_{rid}", f"KoKi_YJ_pp.{rid}") for rid in cls.data["pp_ids"])
        cls.expected.update((f"jl_{row['id']}", row["event"]) for row in cls.data["generals"])
        cls.expected.update((f"resource_{rid}", f"KoKi_YJ_pp_resource.{rid}")
                            for _, rid in cls.data["resource_ranges"])
        cls.handlers = []
        for panel, nodes in cls.definitions.items():
            for name, _, body in field(nodes, "effects", []):
                match = re.fullmatch(r"debug_event_(\w+)_click", name)
                if match:
                    cls.handlers.append((panel, name, match[1], body))

    def state(self, panel):
        state = dict(debug=True, ai=False, flags=set(), tag="GER", vars={})
        for key, _, value in field(self.definitions[panel], "visible"):
            if key == "original_tag":
                state["tag"] = value
            elif key == "check_variable":
                name, _, number = value[0]
                state["vars"][name] = int(number)
        return state

    def test_every_lottery_reward_has_one_debug_button(self):
        self.assertEqual(len(self.handlers), len(self.expected))
        self.assertEqual({rid for _, _, rid, _ in self.handlers}, set(self.expected))
        generic = {rid for rid, row in self.rows.items() if row["pool"] == "YJ_TY_scripted_effects"}
        self.assertEqual({rid for panel, _, rid, _ in self.handlers if panel == "DGL_handbook_body_4"}, generic)
        for panel, _, rid, _ in self.handlers:
            if rid.startswith("pp_"):
                self.assertEqual(panel, "DGL_handbook_lottery_body_0")
            elif rid.startswith("resource_"):
                self.assertEqual(panel, "DGL_handbook_lottery_body_2")
            elif rid.startswith("jl_"):
                self.assertTrue(panel.startswith("DGL_handbook_detail_"))
                self.assertEqual(self.state(panel)["vars"]["DGL_handbook_lottery_page"], 1)
            elif self.rows[rid]["pool"] != "YJ_TY_scripted_effects":
                self.assertTrue(panel.startswith("DGL_handbook_detail_"))

    def test_debug_click_fires_exact_event_and_keeps_current_page_open(self):
        self.assertTrue(self.handlers)
        events = event_data()
        for panel, name, rid, body in self.handlers:
            with self.subTest(row=rid):
                state = self.state(panel)
                page_state = dict(state["vars"])
                expected = self.expected[rid]
                triggers = field(self.definitions[panel], "triggers")
                self.assertTrue(matches(field(triggers, name.removesuffix("_click") + "_visible"), state))
                self.assertTrue(matches(field(triggers, name + "_enabled"), state))
                self.assertIn(expected, events)
                self.assertEqual(click(body, state), [expected])
                self.assertNotIn("DGL_handbook_closed", state["flags"])
                self.assertTrue(matches(field(self.definitions[panel], "visible"), state))
                for variable, number in page_state.items():
                    self.assertEqual(state["vars"][variable], number)
                self.assertEqual(state["vars"]["DGL_handbook_revision"], 1)
                self.assertEqual(click(body, state), [] if rid.startswith("resource_") else [expected])

    def test_visibility_and_backend_reject_non_debug_ai_and_closed_ui(self):
        self.assertTrue(self.handlers)
        for panel, name, rid, body in self.handlers:
            triggers = dict((k, v) for k, _, v in field(self.definitions[panel], "triggers"))
            for change in ("non_debug", "ai", "closed"):
                with self.subTest(row=rid, change=change):
                    state = self.state(panel)
                    if change == "non_debug":
                        state["debug"] = False
                    elif change == "ai":
                        state["ai"] = True
                    else:
                        state["flags"].add("DGL_handbook_closed")
                    before = deepcopy(state)
                    self.assertFalse(matches(triggers[name.removesuffix("_click") + "_visible"], state))
                    self.assertFalse(matches(triggers[name + "_enabled"], state))
                    self.assertEqual(click(body, state), [])
                    self.assertEqual(state, before)

    def test_wrong_page_detail_and_country_cannot_trigger_event(self):
        self.assertTrue(self.handlers)
        for panel, _, rid, body in self.handlers:
            for key, value in (("DGL_handbook_page", 0), ("DGL_handbook_detail", 9999)):
                state = self.state(panel)
                state["vars"][key] = value
                self.assertEqual(click(body, state), [], (rid, key))
            if "DGL_handbook_lottery_page" in self.state(panel)["vars"]:
                state = self.state(panel)
                state["vars"]["DGL_handbook_lottery_page"] = 9999
                self.assertEqual(click(body, state), [], rid)
            if field(field(self.definitions[panel], "visible"), "original_tag") is not None:
                state = self.state(panel)
                state["tag"] = "XXX"
                self.assertEqual(click(body, state), [], rid)

    def test_no_debug_events_on_empty_redirect_or_navigation_pages(self):
        controls = self.files["common/scripted_guis/DGL_handbook.txt"]
        for row in self.data["rows"]:
            if row["event"] is None:
                self.assertNotIn(f'debug_event_{row["id"]}_click', controls)
        for name, nodes in self.definitions.items():
            if name in ("DGL_handbook_body_0", "DGL_handbook_body_1", "DGL_handbook_body_2",
                        "DGL_handbook_lottery_body_1") or name.startswith("DGL_handbook_body_3"):
                self.assertNotIn("country_event", str(nodes))
        self.assertNotIn("country_event", str(self.definitions["DGL_handbook"]))

    def test_resource_debug_does_not_overwrite_pending_reward(self):
        resources = [item for item in self.handlers if item[2].startswith("resource_")]
        self.assertEqual(len(resources), len(self.data["resource_ranges"]))
        events = event_data()
        for panel, name, rid, body in resources:
            for flag in ("DGL_resource_lottery_pending", "DGL_resource_lottery_claim_pending",
                         "YJ_resource_get_flag"):
                with self.subTest(row=rid, flag=flag):
                    state = self.state(panel)
                    state["flags"].add(flag)
                    before = deepcopy(state)
                    triggers = field(self.definitions[panel], "triggers")
                    self.assertFalse(matches(field(triggers, name + "_enabled"), state))
                    self.assertEqual(click(body, state), [])
                    self.assertEqual(state, before)
            state = self.state(panel)
            self.assertEqual(click(body, state), [self.expected[rid]])
            self.assertIn("YJ_resource_get_flag", state["flags"])
            event = events[self.expected[rid]]["source"]
            self.assertRegex(event, r"clr_country_flag\s*=\s*YJ_resource_get_flag")

    def test_pp_and_general_events_match_actual_confirmation_dispatch(self):
        for kind in ("pp", "jl"):
            source = (ROOT / f"common/scripted_effects/DGL_{kind}_lottery_effects.txt").read_text(encoding="utf-8-sig")
            confirm = field(field(script(source), f"DGL_{kind}_lottery_confirm_effect"), "if")
            dispatched = {}
            for key, _, branch in confirm:
                if key not in ("if", "else_if"):
                    continue
                rid = field(field(field(branch, "limit"), "check_variable"), f"DGL_{kind}_reward_id")
                event = field(branch, "country_event")
                dispatched[f"{kind}_{rid}"] = field(event, "id") if isinstance(event, list) else event
            expected = {key: event for key, event in self.expected.items() if key.startswith(kind + "_")}
            self.assertEqual(dispatched, expected)

    def test_button_does_not_overlap_its_line_and_has_localised_warning(self):
        roots = field(script(self.files["interface/DGL_handbook.gui"]), "guiTypes")
        loc = self.files["localisation/simp_chinese/DGL_handbook_l_simp_chinese.yml"]
        found = set()
        for _, _, container in roots:
            if not isinstance(container, list):
                continue
            for kind, _, button in container:
                name = field(button, "name") if isinstance(button, list) else None
                if kind != "buttonType" or not name.startswith("debug_event_"):
                    continue
                found.add(name)
                bx = int(field(field(button, "position"), "x"))
                by = int(field(field(button, "position"), "y"))
                text = next(v for k, _, v in container if k == "instantTextBoxType"
                            and int(field(field(v, "position"), "y")) == by)
                self.assertLess(int(field(field(text, "position"), "x")) + int(field(text, "maxWidth")), bx)
                self.assertLessEqual(bx + 148, 700)
                self.assertGreaterEqual(int(field(text, "maxHeight")), 34)
                tooltip = field(button, "pdx_tooltip")
                line = next(line for line in loc.splitlines() if line.startswith(" " + tooltip + ":"))
                self.assertIn("实际", line)
                self.assertIn(self.expected[name.removeprefix("debug_event_")], line)
        self.assertEqual(len(found), len(self.expected))
        self.assertNotRegex(loc, r"@debug_\w+@")

    def test_generator_leaves_merged_decision_in_place(self):
        self.assertNotIn("common/decisions/DGL_handbook.txt", self.files)
        self.assertFalse(any(name.startswith("common/decisions/") for name in self.files))
        locations = [path.relative_to(ROOT).as_posix() for path in (ROOT / "common/decisions").rglob("*.txt")
                     if re.search(r"(?m)^\s*DGL_handbook_toggle\s*=", path.read_text(encoding="utf-8-sig"))]
        self.assertEqual(locations, ["common/decisions/KoKi_decisions_control.txt"])
        categories = script((ROOT / locations[0]).read_text(encoding="utf-8-sig"))
        decision = field(field(categories, "KoKi_YJ_decisions_categories"), "DGL_handbook_toggle")
        self.assertEqual(field(decision, "cost"), "0")
        self.assertIn("DGL_handbook_refresh_effect", str(decision))

    def test_generated_runtime_files_match(self):
        for name, content in self.files.items():
            with self.subTest(file=name):
                self.assertEqual((ROOT / name).read_text(encoding="utf-8"), content)


if __name__ == "__main__":
    unittest.main()
