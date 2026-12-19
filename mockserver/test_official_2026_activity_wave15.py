"""2026 Wave 15 regression tests: 27 same-template variants, standalone protocols, and Wave 15 20+1 open_list.

All tests run strictly in-memory with ``persist=False`` and isolated test UIDs;
``save_shjtest.json`` is never read or written.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config_loader
import player_state
import proto_schema
from handlers import mail_welfare_handlers as mw
from handlers import recruit_handlers as rc
from handlers import synth_handlers as sy
from handlers import world_init_handlers as wh


def _bag_count(state: dict, cid: int) -> int:
    return sum(int(it.get("count", 0) or 0) for it in (state.get("bag") or []) if int(it.get("cid", 0) or 0) == cid)


def _currency(state: dict, cid: int) -> int:
    return int((state.get("currencies") or {}).get(str(cid), 0) or 0)


def _decode_packets(packets: list[tuple[str, int, bytes]]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for _kind, mid, body in packets:
        out.setdefault(mid, []).append(proto_schema.decode_by_id(mid, body) if body else {})
    return out


class Official2026Wave15Tests(unittest.TestCase):
    TEST_UID = "__activity_wave15_test__"

    def setUp(self) -> None:
        self.json_store: dict[str, str] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 60
        base["role"]["open_day"] = 7
        self.json_store[self.TEST_UID] = json.dumps(base, ensure_ascii=False)
        self.sess = SimpleNamespace(uid=self.TEST_UID)

        def _fake_load(uid: str) -> dict:
            if uid not in self.json_store:
                st = player_state._build_initial_state(uid)
                player_state.ensure_welfare_period_resets(st)
                self.json_store[uid] = json.dumps(st, ensure_ascii=False)
            return json.loads(self.json_store[uid])

        def _fake_save(uid: str, st: dict) -> None:
            self.json_store[uid] = json.dumps(st, ensure_ascii=False)

        def _fake_load_resets(uid: str, *, persist: bool = True) -> dict:
            st = _fake_load(uid)
            player_state.ensure_welfare_period_resets(st)
            return st

        self._patches = [
            mock.patch.object(player_state, "load_player", side_effect=_fake_load),
            mock.patch.object(player_state, "save_player", side_effect=_fake_save),
            mock.patch.object(player_state, "load_player_with_resets", side_effect=_fake_load_resets),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()

    def _call(self, handler_fn, req_id: int, payload: dict) -> tuple[dict[int, list[dict]], dict]:
        raw = proto_schema.encode_by_id(req_id, payload)
        pkts = handler_fn(self.sess, raw)
        return _decode_packets(pkts), json.loads(self.json_store[self.TEST_UID])

    def test_01_wave15_27_template_variants_11102_and_rep_claims(self) -> None:
        expected_27 = {
            3000203: {"shop"},
            3000204: {"shop"},
            3300102: {"state"},
            4013912: {"curRaffleVal", "barList", "awardsList"},
            4097764: {"stage", "id", "help", "imgAdd", "btnGet"},
            4097765: {"stage", "id", "help", "imgAdd", "btnGet"},
            4098167: {"num", "stage"},
            4098168: {"num", "stage"},
            4098169: {"num", "stage"},
            4108499: {"day", "get_num", "type", "awards"},
            4110102: {"diamond_cost_times", "free_num", "big_prize", "num", "dlc"},
            4110103: {"diamond_cost_times", "free_num", "big_prize", "num", "dlc"},
            4110104: {"diamond_cost_times", "free_num", "big_prize", "num", "dlc"},
            4200302: {"boss", "open_time", "count", "award", "stage"},
            7130202: {"get_award", "get_num", "award"},
            7130302: {"item", "gift_state"},
            7130402: {"item", "gift_state"},
            8014303: {"state", "buy", "times"},
            8014304: {"state", "buy", "times"},
            8014805: {"level", "money_time"},
            8014810: {"get_num", "energy", "integral", "buy_num", "sj_award", "sj_id", "hd_award"},
            8014894: {"level", "money_time"},
            8015207: {"lv", "exp", "award"},
            9000036: {"state"},
            9000037: {"state"},
            9020055: {"state", "day", "gift", "buy_day"},
            9030055: {"state", "day", "gift", "buy_day"},
        }
        self.assertEqual(len(expected_27), 27)
        for aid, req_keys in expected_27.items():
            d_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": aid})
            infos = d_i[31102][0]["infos"]
            self.assertGreater(len(infos), 0, f"11102 empty for variant {aid}")
            kv = {x["key"]: x["value"] for x in infos}
            self.assertTrue(req_keys.issubset(kv.keys()), f"{aid} missing keys: {req_keys - set(kv.keys())}")

        # Representative interactive 11103 & duplicate guard checks across variant families:
        # 1) 4098167: free="1" succeeds once, advances num="1", dup blocked
        d_yl, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4098167, "infos": [{"key": "free", "value": "1"}]})
        self.assertEqual(d_yl[31103][0]["success"], 1)
        self.assertEqual({x["key"]: x["value"] for x in d_yl[31103][0]["infos"]}["num"], "1")
        d_yl_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4098167, "infos": [{"key": "free", "value": "1"}]})
        self.assertEqual(d_yl_dup[31103][0]["success"], 0)

        # 2) 4200302: get_award="1" claims once, dup blocked
        d_42, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4200302, "infos": [{"key": "get_award", "value": "1"}]})
        self.assertEqual(d_42[31103][0]["success"], 1)
        d_42_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4200302, "infos": [{"key": "get_award", "value": "1"}]})
        self.assertEqual(d_42_dup[31103][0]["success"], 0)

        # 3) 7130202: ten="1" returns 10 valid PartnerConfig CIDs delimited by "_"
        d_bl, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 7130202, "infos": [{"key": "ten", "value": "1"}]})
        self.assertEqual(d_bl[31103][0]["success"], 1)
        kv_bl = {x["key"]: x["value"] for x in d_bl[31103][0]["infos"]}
        self.assertEqual(kv_bl["get_num"], "10")
        cids_bl = kv_bl["get_award"].split("_")
        self.assertEqual(len(cids_bl), 10)
        pc = config_loader.get_table("partnerConfig") or {}
        for cid_s in cids_bl:
            self.assertIn(cid_s, pc)

        # 4) 8015207: progress_private "0" (pop="0") claims once, dup blocked
        d_ow, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8015207, "infos": [{"key": "pop", "value": "0"}]})
        self.assertEqual(d_ow[31103][0]["success"], 1)
        self.assertIn("0#2", {x["key"]: x["value"] for x in d_ow[31103][0]["infos"]}["award"])
        d_ow_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8015207, "infos": [{"key": "pop", "value": "0"}]})
        self.assertEqual(d_ow_dup[31103][0]["success"], 0)

        # 5) 9000036: desktop gift claims once ("0"->"1") & blocks dup
        d_dk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000036, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_dk[31103][0]["success"], 1)
        self.assertEqual({x["key"]: x["value"] for x in d_dk[31103][0]["infos"]}["state"], "1")
        d_dk_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 9000036, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_dk_dup[31103][0]["success"], 0)

    def test_02_wave15_standalone_protocols_9900107_and_6013001(self) -> None:
        # 1) 9900107 (Day_bag_view): 11003 exposes cycle_grade first, 11004 type=1 claims meirili once & blocks dup
        d_i, _ = self._call(mw._handle_11003_charge_gift_info, 11003, {"msg": 1})
        self.assertEqual(d_i[31003][0]["infos"][0]["key"], "cycle_grade")
        self.assertEqual({x["key"]: x["value"] for x in d_i[31003][0]["infos"]}["meirili"], "1")

        d_get, st_get = self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 1})
        self.assertEqual(d_get[31004][0]["success"], 1)
        self.assertEqual(st_get["welfare"]["gift_daily_rem"], 0)
        d_dup, _ = self._call(mw._handle_11004_charge_gift_get, 11004, {"type": 1})
        self.assertEqual(d_dup[31004][0]["success"], 0)

        # 2) 6013001 (Greek FeiSheng Notice): 18818 reqFeiShengDay query + day 1 claim + dup idempotency
        d_fs0, _ = self._call(sy._handle_18818_feisheng_day_info, 18818, {"get": 0})
        self.assertEqual(d_fs0[38818][0]["state"], "1#1_2#0_3#0")
        j0 = _currency(json.loads(self.json_store[self.TEST_UID]), 200000003)
        d_fs1, st_fs1 = self._call(sy._handle_18818_feisheng_day_info, 18818, {"get": 1})
        self.assertEqual(d_fs1[38818][0]["state"], "1#2_2#0_3#0")
        self.assertEqual(_currency(st_fs1, 200000003) - j0, 30)
        d_fs_dup, st_fs_dup = self._call(sy._handle_18818_feisheng_day_info, 18818, {"get": 1})
        self.assertEqual(d_fs_dup[38818][0]["state"], "1#2_2#0_3#0")
        self.assertEqual(_currency(st_fs_dup, 200000003), _currency(st_fs1, 200000003))

        # 3) 9022101 (ZhaoHuanActWindow): 10601 recruit info & 11120 theme selection cleanly respond
        d_rec, _ = self._call(rc._handle_10601_recruit_info, 10601, {})
        self.assertIn(30601, d_rec)
        d_th, _ = self._call(rc._handle_11120_chose_theme, 11120, {"id": 9022101, "infos": [{"key": "theme", "value": "1#1"}]})
        self.assertIn(31120, d_th)
        self.assertEqual(d_th[31120][0]["id"], 9022101)

    def test_03_wave15_open_list_20_plus_1_mounts_and_contracts(self) -> None:
        d_open, _ = self._call(wh._handle_11101_activity_info, 11101, {})
        ol = d_open[31101][0]["open_list"]
        main_ids = [int(g["key"]) for g in ol]
        self.assertEqual(len(main_ids), len(set(main_ids)), "duplicate main_id in 31101 open_list")

        ol_map = {int(g["key"]): [str(it["key"]) for it in (g.get("value") or [])] for g in ol}
        for mid, subs in ol_map.items():
            self.assertEqual(len(subs), len(set(subs)), f"duplicate child in main_id={mid}")

        expected_mounts = {
            990000: ["9900107"],
            900000: ["4100068", "4110068", "4280001", "8091001", "8999993", "9000035", "9010055", "9022101", "6013001", "9000034", "9000086"],
            9001200: ["4200301", "4098467", "8014662", "8014699", "8014885", "8014905", "8240402", "9001254"],
            4100068: ["4100068"],
            4110068: ["4110068"],
            4200100: ["4200301"],
            4200301: ["4200301"],
            8091001: ["8091001"],
            8999993: ["8999993"],
            9022100: ["9022101"],
            6013001: ["6013001"],
        }
        for mid, subs in expected_mounts.items():
            self.assertIn(mid, ol_map, f"missing main_id={mid} in 31101 open_list")
            for s in subs:
                self.assertIn(s, ol_map[mid], f"{s} missing from open_list[{mid}]")

        # None of the standalone Wave 15 main_ids may sit in activity_left_bottom (prevent boot 404)
        left_bottom = config_loader.get_table("activity_left_bottom") or {}
        if isinstance(left_bottom, dict):
            lb_str = json.dumps(left_bottom, ensure_ascii=False)
            for sa in ("4100068", "4110068", "4200100", "4200301", "8091001", "8999993", "9022100", "6013001"):
                self.assertNotIn(sa, lb_str, f"standalone {sa} must not appear in activity_left_bottom")

        wave15_11102_ids = (
            4100068, 4110068, 4200301, 4280001, 4098467, 8014662, 8014699,
            8014885, 8014905, 8091001, 8240402, 8899996, 8999993, 9000034,
            9000035, 9000086, 9001254, 9010055,
        )
        for aid in wave15_11102_ids:
            d_i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": aid})
            self.assertGreater(len(d_i[31102][0]["infos"]), 0, f"11102 infos empty for {aid}")

        # 1) 4110068 (宗族灾厄): family_boss="1", count/help 2-seg, role_1 6-seg, award_1 3-seg
        d_411, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4110068})
        kv_411 = {x["key"]: x["value"] for x in d_411[31102][0]["infos"]}
        self.assertEqual(kv_411["family_boss"], "1")
        self.assertEqual(len(kv_411["count"].split("_")), 2)
        self.assertEqual(len(kv_411["help"].split("_")), 2)
        self.assertEqual(len(kv_411["role_1"].split("#")), 6)
        self.assertEqual(len(kv_411["award_1"].split("_")[0].split("#")), 3)

        # 2) 4200301 (神启挑战): 4-part boss + 10-tier award + get_award="1" & dup block
        d_420, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 4200301})
        kv_420 = {x["key"]: x["value"] for x in d_420[31102][0]["infos"]}
        self.assertEqual(len(kv_420["boss"].split("#")), 4)
        self.assertTrue(kv_420["boss"].startswith("602000001#"))
        self.assertEqual(len([s for s in kv_420["award"].split("_") if s]), 10)
        d_420_g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4200301, "infos": [{"key": "get_award", "value": "1"}]})
        self.assertEqual(d_420_g[31103][0]["success"], 1)
        d_420_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 4200301, "infos": [{"key": "get_award", "value": "1"}]})
        self.assertEqual(d_420_dup[31103][0]["success"], 0)

        # 3) 8240402 & 8999993: day1 claim ("1#1"->"1#2") + dup block; login PUSH also carries 31149 + label_state/tequan
        d_login_push = _decode_packets(wh.build_open_main_act_list_packets(player_state.load_player(self.TEST_UID)))
        self.assertIn(31149, d_login_push)
        self.assertEqual(d_login_push[31149][0]["status"], 1)
        self.assertEqual(d_login_push[31149][0]["default_ad"], "1")

        d_824, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8240402, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_824[31103][0]["success"], 1)
        self.assertIn("1#2", {x["key"]: x["value"] for x in d_824[31103][0]["infos"]}["state"])
        d_824_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8240402, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_824_dup[31103][0]["success"], 0)

        d_89i, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8999993})
        kv_89i = {x["key"]: x["value"] for x in d_89i[31102][0]["infos"]}
        self.assertEqual(len(kv_89i["label_state"].split("_")), 9)
        self.assertIn("1#0#1", kv_89i["label_state"])
        self.assertEqual(kv_89i["tequan"], "0")
        d_89g, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8999993, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_89g[31103][0]["success"], 1)
        kv_89g = {x["key"]: x["value"] for x in d_89g[31103][0]["infos"]}
        self.assertIn("1#1#2", kv_89g["label_state"])
        self.assertIn("1#2", kv_89g["state"])
        d_89_dup, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8999993, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_89_dup[31103][0]["success"], 0)

        # 4) 8014905 (秘林探宝): 30 slots ("1#0_..._30#0") + flip slot 1 writes 3-part slot#cid#cnt
        d_ml, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8014905})
        kv_ml = {x["key"]: x["value"] for x in d_ml[31102][0]["infos"]}
        ml_slots = [s for s in kv_ml["item"].split("_") if s]
        self.assertEqual(len(ml_slots), 30)
        self.assertEqual(ml_slots[0], "1#0")
        self.assertEqual(ml_slots[-1], "30#0")
        act_ml = config_loader.get_activity_variant((config_loader.get_table("activityConfig") or {}).get("8014905") or {})
        flip_c = act_ml.get("item_flip") or [203001064, 1]
        d_ml_blk, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8014905, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_ml_blk[31103][0]["success"], 0)
        player_state.mutate_player(self.TEST_UID, lambda st: player_state.add_item(st, int(flip_c[0]), int(flip_c[1])))
        d_ml_f, _ = self._call(wh._handle_11103_get_activity_award, 11103, {"id": 8014905, "infos": [{"key": "get", "value": "1"}]})
        self.assertEqual(d_ml_f[31103][0]["success"], 1)
        kv_ml_f = {x["key"]: x["value"] for x in d_ml_f[31103][0]["infos"]}
        ml_f0 = kv_ml_f["item"].split("_")[0].split("#")
        self.assertEqual(len(ml_f0), 3)
        self.assertEqual(ml_f0[0], "1")
        self.assertTrue(ml_f0[1].isdigit() and int(ml_f0[1]) > 0 and ml_f0[2].isdigit())

        # 5) 9000086 (KaiFuTeHuiView): day="6" (open_day=7), item="0_0_0", state="1"
        d_kf, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 9000086})
        kv_kf = {x["key"]: x["value"] for x in d_kf[31102][0]["infos"]}
        self.assertEqual(kv_kf["day"], "6")
        self.assertEqual(kv_kf["item"], "0_0_0")
        self.assertEqual(kv_kf["state"], "1")

        # 6) 8899996 (WanJieEntranceWindow): server_list + wjzc_server_list + is_show="0" + state
        d_wj, _ = self._call(wh._handle_11102_single_activity_info, 11102, {"id": 8899996})
        kv_wj = {x["key"]: x["value"] for x in d_wj[31102][0]["infos"]}
        self.assertEqual(kv_wj["state"], "1#1#604800")
        self.assertEqual(kv_wj["is_show"], "0")
        self.assertIn("#", kv_wj["server_list"])
        self.assertIn("#", kv_wj["wjzc_server_list"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
