"""2026 activity hotfix regressions (pure config and state tests; do not touch live player saves)."""
from __future__ import annotations
import copy, json, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import config_loader, proto_schema, player_state
from handlers import world_init_handlers as wh

class Official2026ActivityTests(unittest.TestCase):
    def test_01_variant_selected_not_legacy(self):
        rows = config_loader.get_table("activityConfig")
        row = config_loader.get_activity_variant(rows["9000301"])
        self.assertEqual(row["server_default"], "server_tag_default")
        selected = row.get("day") or row.get("label") or {}
        self.assertTrue(selected["1"]["1"]["task"])
        self.assertEqual(len(selected["1"]), 4)
        self.assertEqual(len(selected["7"]), 4)  # current source has day 7; base 2020 has day 6
        # No server_tag_default branch should fall back to stale top-level label.
        seven = config_loader.get_activity_variant(rows["9000004"])
        self.assertIn("sign_day", seven)
        self.assertEqual(len(seven["sign_day"]), 10)
        self.assertEqual(seven["label"], rows["9000004"]["server_tag_default"])

    def test_02_seven_day_infos_have_all_real_days(self):
        st = player_state._build_initial_state("__activity_static_test__")
        player_state.ensure_welfare_period_resets(st)
        infos = wh._build_seven_day_infos(st)
        d = {x["key"]: x["value"] for x in infos}
        self.assertEqual(set(d), {"schedule", "done", "day", "1", "2", "3", "4", "5", "6", "7"})
        for i in range(1, 8):
            rows = [x.split("#") for x in d[str(i)].split("_")]
            self.assertGreaterEqual(len(rows), 18)
            self.assertTrue(all(len(a) == 4 for a in rows))
        # Signed integer progress join remains valid after roundtrip.
        body = proto_schema.encode_by_id(31102, {"id": 9000301, "left_time": 604800, "infos": infos, "parms":"", "award":""})
        self.assertGreater(len(body), 1200)
        out = proto_schema.decode_by_id(31102, body)
        self.assertEqual(out["id"], 9000301)
        self.assertEqual(out["infos"], infos)

    def test_03_signin_reward_table_not_dropped(self):
        rows = config_loader.get_table("activityConfig")
        s1 = config_loader.get_activity_variant(rows["9000004"])
        self.assertEqual(len(s1["sign_day"]["1"]["award"]), 1)
        st_sign = player_state._build_initial_state("__activity_static_test__")
        player_state.ensure_welfare_period_resets(st_sign)
        self.assertGreater(len(wh._build_seven_signin_str(st_sign)), 8)

    def test_04_seven_day_reward_reply_protocol(self):
        # 2026 SevenGoalWindow.updateAward parses StringUtils.strToArray("10101#2") => [['10101','2']].
        body = proto_schema.encode_by_id(31103, {"id": 9000301, "success": 1, "infos": [{"key":"get", "value":"10101#2"}]})
        out = proto_schema.decode_by_id(31103, body)
        self.assertEqual(out["infos"][0]["value"], "10101#2")
        src = ROOT.joinpath('handlers', 'world_init_handlers.py').read_text('utf-8')
        self.assertIn('value": f"{val}#2"', src)
        self.assertNotIn('f"get#{val}#2"', src)

    def test_05_runtime_assets_resolver_and_guards(self):
        # Validate the static resolver alternative is configured by live official map keys.
        rm = json.loads(ROOT.parent.joinpath('tools/gfsync/official_2026/resmap.json').read_bytes())
        self.assertTrue(any(k.endswith('/hf_9900106.png') for k in rm))
        self.assertFalse(any(k.endswith('/hf_9900106.jpg') for k in rm))
        # The bridge must not mistake EventCentrer.bind for addEventListener.bind in
        # the non-DOM dispatcher.  The 2026 client requires a truthy caller object.
        js = ROOT.joinpath('official_2026_compat.js').read_text('utf-8')
        self.assertIn("EventCentrer.addEventListener('MSG_31102',capturedActivity,Object.freeze({}))", js)
        self.assertIn('window.__shj2026InstallSevenDayRuntime', js)
        self.assertIn('installActivityUrlGuard', js)

if __name__ == '__main__':
    unittest.main(verbosity=2)
