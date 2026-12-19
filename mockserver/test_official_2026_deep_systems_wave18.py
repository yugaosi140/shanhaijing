"""2026 Wave 18 deep-system & second-batch config tests (`persist=False`, isolated UID).

Covers:
1. formationConfig (6 rows) integrated into partner_handlers.py (20101..20104).
   - Seeds all 6 formations from formationConfig
   - Enforces unlock_lv gating (e.g. id=6 Ten-Absolute requires level 75)
   - Upgrade, stage->star progression, team deployment (20102), feijie (20103), break refund (20104).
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
import handlers
import player_state
import proto_schema


def _bag_count(state: dict, cid: int) -> int:
    return sum(int(it.get("count", 0) or 0) for it in (state.get("bag") or []) if int(it.get("cid", 0) or 0) == cid)


def _decode(packets: list[tuple[str, int, bytes]]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for _kind, mid, body in packets:
        out.setdefault(mid, []).append(proto_schema.decode_by_id(mid, body) if body else {})
    return out


class Official2026DeepSystemsWave18Tests(unittest.TestCase):
    TEST_UID = "__wave18_deep_systems_test__"

    def setUp(self) -> None:
        self.hmap: dict = {}
        handlers.register_all(self.hmap)
        self.json_store: dict[str, str] = {}
        base = player_state._build_initial_state(self.TEST_UID)
        player_state.ensure_welfare_period_resets(base)
        base["role"]["level"] = 40
        base["role"]["open_day"] = 60
        base["role"]["server_id"] = 1
        base["currencies"]["200000002"] = 500000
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
        for p in self._patches:
            p.stop()
        self.json_store.clear()

    def _call(self, mid: int, payload: dict) -> dict[int, list[dict]]:
        fn = self.hmap[mid]
        raw = proto_schema.encode_by_id(mid, payload) if payload else b""
        return _decode(fn(self.sess, raw))

    def test_01_formation_config_20101_to_20104(self) -> None:
        f_cfg = config_loader.get_table("formationConfig") or {}
        expected_ids = sorted(int(k) for k in f_cfg.keys() if str(k).isdigit())
        self.assertEqual(expected_ids, [1, 2, 3, 4, 5, 6])

        # Query 20101(type=0) returns all 6 formations from formationConfig
        r_q = self._call(20101, {"type": 0, "id": 0, "num": 1, "add": ""})
        got_ids = sorted(int(x["id"]) for x in r_q[40101][0]["infos"])
        self.assertEqual(got_ids, expected_ids)

        # Verify explicit role["domain_level"]=104 is preserved by player_state.get_role_kv (open_dlc=104 unlock)
        st_dl = player_state.load_player(self.TEST_UID)
        st_dl["role"]["domain_level"] = 104
        kv_map = {
            str(kv["key"] if isinstance(kv, dict) else kv[0]): str(kv["value"] if isinstance(kv, dict) else kv[1])
            for kv in player_state.get_role_kv(st_dl)
        }
        self.assertEqual(kv_map.get("domain_level"), "104")

        # Formation 6 requires unlock_lv=75; role level 40 must be blocked
        r_blk = self._call(20101, {"type": 1, "id": 6, "num": 1, "add": ""})
        self.assertEqual(r_blk[50022][0]["success"], 0)

        # Formation 3 requires unlock_lv=30; role level 40 can activate and upgrade
        st = player_state.load_player(self.TEST_UID)
        player_state.add_item(st, 201000017, 20)
        player_state.save_player(self.TEST_UID, st)

        r_act3 = self._call(20101, {"type": 1, "id": 3, "num": 1, "add": ""})
        self.assertEqual(r_act3[40101][0]["infos"][0]["id"], 3)
        self.assertEqual(r_act3[40101][0]["infos"][0]["activation"], 1)
        st = player_state.load_player(self.TEST_UID)
        self.assertEqual(_bag_count(st, 201000017), 15)  # -5 activation orbs

        # Upgrade formation 3 lv1 -> lv2 (-2 orbs), deploy team 1, feijie, then break refunds +2 orbs only
        r_up3 = self._call(20101, {"type": 2, "id": 3, "num": 1, "add": ""})
        self.assertEqual(r_up3[40101][0]["infos"][0]["lv"], 2)
        r_tm = self._call(20102, {"team": "3#0#0#0#0", "type": 1})
        self.assertEqual(r_tm[40102][0]["suc"], 1)
        r_fj = self._call(20103, {"uid": "p_1001", "skill": 301900101})
        self.assertEqual(r_fj[40103][0]["suc"], 1)
        r_brk = self._call(20104, {"id": 3})
        self.assertEqual(r_brk[40101][0]["infos"][0]["lv"], 1)
        st2 = player_state.load_player(self.TEST_UID)
        self.assertEqual(_bag_count(st2, 201000017), 15)  # 15 - 2 + 2 == 15

    def test_02_couple_godevil_skill_config_17118_to_17127(self) -> None:
        cg_cfg = config_loader.get_table("coupleGodevilSkillConfig") or {}
        first_key = next((k for k in sorted(cg_cfg.keys()) if str(k).isdigit()), "430010101")
        row = cg_cfg.get(first_key) or {}
        self.assertTrue(isinstance(row, dict) and row)

        # 17118 query -> 37118 always emits all 4 base attribute keys 1001..1004
        r_info = self._call(17118, {"skin_id": 1, "sm_type": "1", "type": 1})
        self.assertIn(37118, r_info)
        props1 = r_info[37118][0]["props"]
        self.assertEqual(len(props1), 4)
        self.assertEqual({kv["key"] for kv in props1}, {"1001", "1002", "1003", "1004"})

        # 17119 unlock/assign xianfa slot -> 37119
        r_xf = self._call(17119, {"skin_id": 1, "sm_type": "1", "solt": 1, "type": 1, "xf_key": first_key})
        self.assertIn(37119, r_xf)
        self.assertEqual(r_xf[37119][0]["skin_id"], 1)

        # 17121 practice/upgrade with real coupleGodevilSkillConfig ID -> 37121
        r_xl = self._call(17121, {"skin_id": 1, "sm_type": "1", "xf_id": int(first_key), "score": 100, "type": 1, "miss": 0})
        self.assertIn(37121, r_xl)

        # 17118 re-query reflects attribute aggregation from coupleGodevilSkillConfig
        r_info2 = self._call(17118, {"skin_id": 1, "sm_type": "1", "type": 1})
        props2 = {kv["key"]: int(kv["value"]) for kv in r_info2[37118][0]["props"]}
        self.assertGreater(sum(props2.values()), 0)

        # 17126 & 17127 CoupleEclosion yuhua query/upgrade
        r_yh_sk = self._call(17126, {"type": 0, "skill_id": 0, "idx": 0})
        self.assertIn(37126, r_yh_sk)
        r_yh_lv = self._call(17127, {"type": 0, "skin_id": 1, "item_list": []})
        self.assertIn(37127, r_yh_lv)

    def test_03_godbattlefield_configs_18101_to_18106(self) -> None:
        gb_base = config_loader.get_table("godbattlefieldConfig") or {}
        gb_build = config_loader.get_table("godbattlefieldbulidConfig") or {}
        gb_assoc = config_loader.get_table("godbattlefieldbulidassociatedConfig") or {}
        self.assertTrue(gb_base and gb_build and gb_assoc)

        r_info = self._call(18101, {"msg": 1})
        self.assertIn(38101, r_info)
        self.assertGreater(r_info[38101][0]["energy"], 0)
        valid_area_types = set((gb_base.get("area_set") or {}).keys()) or {"0", "300", "600", "900"}
        self.assertIn(str(r_info[38101][0]["area_type"]), valid_area_types)

        r_area = self._call(18102, {"id_list": ["1_1", "1_2", "1_44"]})
        self.assertIn(38102, r_area)
        city_map = {c["id"]: c for c in r_area[38102][0]["city_list"]}
        self.assertIn("1_1", city_map)
        self.assertEqual(city_map["1_1"]["node_num"], 4)  # matches godbattlefieldbulidassociatedConfig 1_1 links

        r_act = self._call(18103, {"id": "1_2", "type": 1})
        self.assertIn(38103, r_act)
        self.assertEqual(r_act[38103][0]["suc"], 1)

        r_buy = self._call(18105, {"type": 1})
        self.assertIn(38105, r_buy)
        self.assertIn("energy", r_buy[38105][0])

        r_map = self._call(18106, {"area": 1})
        self.assertIn(38106, r_map)
        self.assertTrue(len(r_map[38106][0]["id_list"]) >= 5)

    def test_04_shanhai_newshanhai_configs_18401_to_18902(self) -> None:
        self.assertTrue(config_loader.get_table("shanhaiBascicConfig"))
        self.assertTrue(config_loader.get_table("shanhaiachievementConfig"))
        self.assertTrue(config_loader.get_table("shanhaieventConfig"))

        r_b = self._call(18401, {"build_list": [1, 2], "type": 0})
        self.assertIn(38401, r_b)
        self.assertTrue(len(r_b[38401][0]["build_Infos"]) >= 1)

        r_cave = self._call(18406, {"type": 1, "id": 1})
        self.assertIn(38406, r_cave)

        r_intro = self._call(18407, {"type": 1})
        self.assertIn(38407, r_intro)
        intro_s = str(r_intro[38407][0]["info"])
        self.assertIn("巫妖大战", intro_s)
        segs_intro = intro_s.split("_")
        self.assertGreaterEqual(len(segs_intro), 9)
        for seg in segs_intro[:9]:
            parts = seg.split("#")
            self.assertGreaterEqual(len(parts), 7)
            self.assertEqual(len(parts[1].split("-")), 3)
            self.assertEqual(len(parts[2].split("-")), 3)
            self.assertEqual(parts[3], "2")
            self.assertEqual(parts[6], "1")

        r_ann = self._call(18113, {"msg": 1})
        self.assertIn(38113, r_ann)
        segs_ann = str(r_ann[38113][0]["infos"]).split("_")
        self.assertGreaterEqual(len(segs_ann), 9)
        self.assertEqual(segs_ann[0].split("#")[3], "2")
        self.assertEqual(segs_ann[0].split("#")[6], "1")

        sh_theme = config_loader.get_table("shanhaiNewThemeConfig") or {}
        r_add = self._call(18421, {"msg": 1})
        self.assertIn(38421, r_add)
        add_payload = r_add[38421][0]
        self.assertIn(str(add_payload["dlc"]), set((sh_theme.get("season") or {}).keys()))
        add_str = str(add_payload["addtition"])
        self.assertTrue(add_str and "#" not in add_str)
        add_ids = add_str.split("_")
        prob_keys = set((sh_theme.get("prob") or {}).keys())
        self.assertTrue(all(aid.isdigit() and aid in prob_keys for aid in add_ids))

        r_bk = self._call(18601, {"msg": 1})
        self.assertIn(38601, r_bk)

        sh_events = config_loader.get_table("shanhaieventConfig") or {}
        r_chr = self._call(18901, {"msg": 1})
        self.assertIn(38901, r_chr)
        chr_infos = r_chr[38901][0]["infos"]
        chr_ev_infos = r_chr[38901][0]["event_infos"]
        self.assertTrue(len(chr_infos) >= 1)
        self.assertTrue(all(str(kv["key"]) in sh_events for kv in chr_infos))
        self.assertTrue(all(str(kv["key"]) in sh_events for kv in chr_ev_infos))

        r_ev = self._call(18902, {"msg": 1})
        self.assertIn(38902, r_ev)


if __name__ == "__main__":
    unittest.main(verbosity=2)
